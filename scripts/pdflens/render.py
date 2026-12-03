"""Artifact writers: Markdown reading view plus machine-readable companions.

Design rule: the Markdown is for humans and LLM readers, the JSONL is for
verification.  Every visible paragraph in the Markdown carries a ``[pN]`` page
marker, and the same paragraph exists in ``blocks.jsonl`` with its bbox, so a
claim can always be walked back to a rectangle on a page.
"""
from __future__ import annotations

import os
import re

from .util import (bbox_list, ensure_dir, write_json, write_jsonl, write_text)


def _anchor(block_id: str) -> str:
    return f"<a id=\"{block_id}\"></a>"


def _md_escape(s: str) -> str:
    return s.replace("\u00a0", " ")


def render_document_md(model: dict, report: dict, title: str | None = None) -> str:
    meta = model["metadata"]
    out = []
    out.append("---")
    out.append(f"source: {os.path.basename(model['pdf_path'])}")
    out.append(f"sha256: {model['sha256']}")
    out.append(f"pages: {model['n_pages']}")
    out.append(f"engine: pdflens 1.0 (PyMuPDF text layer, layout reconstruction)")
    out.append(f"generated: {model.get('generated_at', '')}")
    out.append("---")
    out.append("")
    out.append(f"# {title or meta.get('title') or os.path.basename(model['pdf_path'])}")
    out.append("")
    banners = [b for b in model["blocks"] if b.get("role") == "banner"]
    for b in banners[:2]:
        out.append(f"> **Banner (as printed above the title)** `[{b['id']}]` {_md_escape(b['text'].strip())}")
        out.append("")
    if meta.get("authors"):
        out.append("**Authors (as printed):** " + "; ".join(_md_escape(a) for a in meta["authors"][:4]))
        out.append("")
    if meta.get("affiliations"):
        out.append("**Affiliations:** " + "; ".join(_md_escape(a) for a in meta["affiliations"][:4]))
        out.append("")
    if meta.get("emails"):
        out.append("**Contact:** " + ", ".join(meta["emails"][:6]))
        out.append("")
    if meta.get("abstract"):
        abs_id = meta["abstract"].get("block") or f"p{meta['abstract']['page']}"
        out.append("> **Abstract** `[%s]`" % abs_id)
        out.append(">")
        for line in _wrap(meta["abstract"]["text"], 96):
            out.append("> " + line)
        out.append("")
    if meta.get("keywords"):
        out.append("**Keywords:** " + ", ".join(meta["keywords"]))
        out.append("")

    struct = report["structure"]
    out.append("## Structure recovered")
    out.append("")
    out.append(f"- pages parsed: **{model['n_pages']}**")
    out.append(f"- headings: **{struct['headings']}** (numbered: {struct['numbered_sections']}, levels: {struct['levels']})")
    out.append(f"- tables: **{struct['tables']}** · figures: **{struct['figures']}** · display formulas: **{struct['formulas']}** (numbered {struct['formulas_numbered']})")
    out.append(f"- references: **{struct['references']}** · captions linked to floats: **{struct['captions_linked']}**")
    out.append(f"- reading-order warnings: **{report['order']['warning_count']}** · unreadable glyphs: **{report['unicode']['unreadable_total']}**")
    out.append("")
    if model["sections"]:
        out.append("### Table of contents (reconstructed)")
        out.append("")
        for s in model["sections"]:
            indent = "  " * max(0, s["level"] - 1)
            num = (s["number"] + " ") if s.get("number") else ""
            out.append(f"{indent}- {num}{s['title']} `[p{s['page']}]`")
        out.append("")

    if model.get("scanned_pages"):
        out.append("## Pages without a text layer")
        out.append("")
        out.append("These pages carry no extractable text. The rendered page image is the evidence; "
                   "any text below comes from OCR and is marked as such.")
        out.append("")
        for sp in model["scanned_pages"]:
            out.append(f"### page {sp['page']} ({sp['kind']})")
            out.append("")
            img = (sp.get("ocr") or {}).get("image")
            if img:
                rel = os.path.relpath(img, os.path.dirname(os.path.dirname(img))).replace("\\", "/")
                out.append(f"![page {sp['page']}]({rel})")
                out.append("")
            ocr = sp.get("ocr") or {}
            if ocr.get("status") == "ok":
                out.append(f"`ocr backend: {ocr.get('method')} · confidence {ocr.get('confidence')}`")
            else:
                out.append(f"`ocr: {ocr.get('status')} - {ocr.get('reason')}`")
            out.append("")

    # ---- reading view -----------------------------------------------------
    blocks = [b for b in model["blocks"] if b.get("role") != "furniture"]
    blocks.sort(key=lambda b: (b["page"], b.get("order") or 0))
    cur_page = None
    cur_section = None
    table_map = {t["id"]: t for t in model["tables"]}
    fig_map = {f["id"]: f for f in model["figures"]}
    for b in blocks:
        if b["page"] != cur_page:
            out.append("")
            out.append(f"<!-- page {b['page']} -->")
            out.append("")
            cur_page = b["page"]
        role = b.get("role")
        if role == "heading":
            level = min(6, max(2, int(b.get("level") or 1) + 1))
            num = (b.get("number") + " ") if b.get("number") else ""
            out.append(f"{'#' * level} {num}{_md_escape(b['text'].strip())} `[{b['id']}]`")
            out.append("")
            out.append(f"{_anchor(b['id'])}")
            out.append("")
        elif role == "table":
            t = table_map.get(b.get("table_id"))
            cap = _caption_for(b, model)
            out.append(_anchor(b["id"]))
            if cap:
                out.append(f"**{cap.strip()}** `[p{b['page']}]`")
                out.append("")
            if b.get("n_rows") and b.get("n_cols"):
                out.append(f"<!-- table {b.get('table_id')} {b['n_rows']}x{b['n_cols']} p{b['page']} bbox={b['bbox']} -->")
            out.append(t["markdown"] if t else b.get("text", ""))
            out.append("")
            out.append(f"`[{b['id']}]` · table {b.get('table_id')} · page {b['page']} · bbox {b['bbox']}")
            out.append("")
        elif role == "figure":
            f = fig_map.get(b.get("figure_id"))
            cap = _caption_for(b, model)
            out.append(_anchor(b["id"]))
            if f and f.get("png"):
                rel = os.path.relpath(f["png"], os.path.dirname(os.path.dirname(f["png"])))
                rel = rel.replace("\\", "/")
                out.append(f"![{cap or f['id']}]({rel})")
            else:
                out.append(f"<!-- figure region p{b['page']} bbox={b['bbox']} (image not rendered) -->")
            out.append("")
            if cap:
                out.append(f"**{cap.strip()}** `[p{b['page']}]`")
            out.append("")
            out.append(f"`[{b['id']}]` · figure {b.get('figure_id')} · page {b['page']} · bbox {b['bbox']}")
            out.append("")
        elif role == "formula":
            num = b.get("formula_number")
            eq = next((e for e in model["formulas"] if b["id"] in (e.get("blocks") or [e.get("block")])), None)
            out.append(_anchor(b["id"]))
            if eq and eq.get("png"):
                rel = os.path.relpath(eq["png"], os.path.dirname(os.path.dirname(eq["png"]))).replace("\\", "/")
                out.append(f"![equation {num or eq['id']}]({rel})")
                out.append("")
            out.append("```math")
            out.append((eq or {}).get("raw") or b["text"])
            out.append("```")
            tail = f" · eq. ({num})" if num else ""
            conf = f" · confidence {eq['confidence']}" if eq and eq.get("confidence") else ""
            out.append(f"`[{b['id']}] · page {b['page']} · bbox {b['bbox']}{tail}{conf}`")
            out.append("")
        elif role == "footnote":
            out.append(f"> {_md_escape(b['text'])} `[{b['id']} p{b['page']}]`")
            out.append("")
        elif role in ("formula_part", "furniture", "merged_into_title", "figure_label"):
            # figure-internal labels live in blocks.jsonl; the reading view stays prose
            continue
        elif role == "reference":
            out.append(f"- {_md_escape(b['text'])} `[{b['id']}]`")
        else:
            marker = f"`[{b['id']}]` "
            out.append(_anchor(b["id"]))
            out.append(marker + _md_escape(b["text"]))
            out.append("")
    out.append("")
    return "\n".join(out)


def _caption_for(block: dict, model: dict) -> str:
    caps = block.get("captions") or []
    if not caps:
        return ""
    by_id = {b["id"]: b for b in model["blocks"]}
    parts = [by_id[c]["text"] for c in caps if c in by_id]
    return " ".join(parts)


def _wrap(text: str, width: int) -> list:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def render_raw_pages(model: dict, page_lines: dict) -> list:
    rows = []
    for pno in sorted(page_lines):
        rows.append({
            "page": pno,
            "size": model["pages"][pno - 1]["size"] if pno - 1 < len(model["pages"]) else None,
            "lines": [
                {"text": l["text"], "bbox": l["bbox"], "size": l["size"], "font": l["font"],
                 "bold": l["bold"], "italic": l["italic"]}
                for l in page_lines[pno]
            ],
        })
    return rows


def render_evidence(model: dict) -> list:
    rows = []
    for b in model["blocks"]:
        if b.get("role") == "furniture":
            continue
        rows.append({
            "block_id": b["id"],
            "page": b["page"],
            "bbox": b["bbox"],
            "role": b.get("role"),
            "section": b.get("section"),
            "column": b.get("col"),
            "reading_order": b.get("order"),
            "confidence": b.get("confidence", 1.0),
            "method": "text_layer" if b.get("source") != "ocr" else "ocr",
            "chars": len(b.get("text", "")),
            "quote": re.sub(r"\s+", " ", b.get("text", ""))[:120],
            "notes": b.get("notes", []),
        })
    return rows


def write_all(model: dict, report: dict, out_dir: str, title: str | None = None) -> dict:
    ensure_dir(out_dir)
    paths = {}

    md = render_document_md(model, report, title)
    paths["document_md"] = os.path.join(out_dir, "document.md")
    write_text(paths["document_md"], md)

    paths["blocks_jsonl"] = os.path.join(out_dir, "blocks.jsonl")
    write_jsonl(paths["blocks_jsonl"], [
        {
            "block_id": b["id"], "page": b["page"], "bbox": b["bbox"], "role": b.get("role"),
            "section": b.get("section"), "column": b.get("col"), "band": b.get("band"),
            "reading_order": b.get("order"), "global_order": b.get("global_order"),
            "spanning": b.get("spanning"), "lines": b.get("n_lines"), "size": b.get("size"),
            "bold": b.get("bold"), "confidence": b.get("confidence", 1.0),
            "notes": b.get("notes", []), "text": b.get("text", ""),
        }
        for b in model["blocks"] if b.get("role") != "furniture"
    ])

    paths["sections_json"] = os.path.join(out_dir, "sections.json")
    write_json(paths["sections_json"], {
        "tree_note": "flat list; parent points at the enclosing section id",
        "sections": model["sections"],
        "headings": model["headings"],
    })

    paths["metadata_json"] = os.path.join(out_dir, "metadata.json")
    write_json(paths["metadata_json"], {
        "file": os.path.basename(model["pdf_path"]),
        "sha256": model["sha256"],
        "pages": model["n_pages"],
        "text_profile": model["profile"],
        "metadata": model["metadata"],
        "toc": model["toc"],
        "triage": model["triage"],
        "scanned_pages": model["scanned_pages"],
    })

    paths["tables_json"] = os.path.join(out_dir, "tables.json")
    write_json(paths["tables_json"], {"tables": model["tables"]})
    tdir = ensure_dir(os.path.join(out_dir, "tables"))
    for i, t in enumerate(model["tables"], 1):
        write_text(os.path.join(tdir, f"table-{i:02d}.md"),
                   f"<!-- {t['id']} page {t['page']} bbox {t['bbox']} grid {t['n_rows']}x{t['n_cols']} -->\n\n{t['markdown']}\n")
        write_text(os.path.join(tdir, f"table-{i:02d}.html"), t["html"] + "\n")

    paths["formulas_json"] = os.path.join(out_dir, "formulas.json")
    write_json(paths["formulas_json"], {
        "formulas": model["formulas"],
        "inline_math": model["inline_math"],
        "note": "raw keeps the extracted characters untouched; linear encodes "
                "superscript/subscript runs as ^{...}/_{...}",
    })

    paths["figures_json"] = os.path.join(out_dir, "figures.json")
    write_json(paths["figures_json"], {"figures": model["figures"]})

    paths["evidence_jsonl"] = os.path.join(out_dir, "evidence.jsonl")
    write_jsonl(paths["evidence_jsonl"], render_evidence(model))

    paths["raw_pages_jsonl"] = os.path.join(out_dir, "raw", "pages.jsonl")
    write_jsonl(paths["raw_pages_jsonl"], render_raw_pages(model, model["_page_lines"]))

    paths["qa_report"] = os.path.join(out_dir, "qa", "qa_report.json")
    write_json(paths["qa_report"], report)

    paths["run_log"] = os.path.join(out_dir, "run.log")
    write_text(paths["run_log"], "\n".join(model["log"]) + "\n")

    paths["doc_json"] = os.path.join(out_dir, "doc.json")
    write_json(paths["doc_json"], build_doc_json(model, report))
    write_tables_csv(model["tables"], out_dir)

    return paths


# --------------------------------------------------------------------------
# unified doc.json contract (meta/sections/blocks/tables/equations/figures/
# captions/references/quality) and per-table CSV exports
# --------------------------------------------------------------------------
def _grid_rows(t: dict) -> list:
    grid = t.get("grid")
    if isinstance(grid, list) and grid and isinstance(grid[0], (list, tuple)):
        return [[("" if c is None else str(c)) for c in row] for row in grid]
    md = t.get("markdown") or ""
    rows = [r.strip() for r in md.splitlines() if r.strip() and not set(r.strip()) <= set("|:- ")]
    return [[c.strip() for c in r.strip("|").split("|")] for r in rows]


def build_doc_json(model: dict, report: dict) -> dict:
    sec_title = {s["id"]: (s.get("title") or "") for s in model["sections"]}
    type_map = {"heading": "heading", "caption": "caption", "table": "table",
                "figure": "figure", "figure_label": "figure", "furniture": "furniture"}
    blocks = []
    for b in model["blocks"]:
        role = b.get("role") or "body"
        blocks.append({
            "id": b["id"], "page": b["page"], "type": type_map.get(role, "paragraph"),
            "bbox": [round(x, 1) for x in (b.get("bbox") or [])],
            "column": b.get("col"), "text": b.get("text", ""),
            "section": sec_title.get(b.get("section") or "", "") if b.get("section") else "",
            "reading_order": b.get("global_order"),
            "continues_to": b.get("continues_to"),
            "continued_from": b.get("continued_from"),
        })
    # cross-page paragraph continuation links (pipeline sets these in place)
    tables = []
    for i, t in enumerate(model["tables"], 1):
        tables.append({
            "id": t.get("id") or f"T{i}", "block": t.get("id"), "page": t.get("page"),
            "bbox": [round(x, 1) for x in (t.get("bbox") or [])],
            "n_rows": t.get("n_rows"), "n_cols": t.get("n_cols"),
            "rows": _grid_rows(t),
            "method": t.get("method") or t.get("strategy") or "",
            "quality": t.get("quality") or "",
            "caption": t.get("caption") or "",
            "continued_from": t.get("continued_from"),
        })
    equations = []
    for e in model["formulas"]:
        equations.append({
            "id": e.get("id"), "page": e.get("page"),
            "number": e.get("number"),
            "text": (e.get("linear") or e.get("raw") or "")[:300],
        })
    figures = []
    for i, f in enumerate(model["figures"], 1):
        figures.append({
            "id": f.get("id") or f"F{i}", "page": f.get("page"),
            "bbox": [round(x, 1) for x in (f.get("bbox") or [])],
            "caption": f.get("caption") or "",
        })
    captions = [{"anchor": b["id"], "page": b["page"], "text": b["text"]}
                for b in blocks if b["type"] == "caption"]
    meta = {
        "source_pdf": os.path.basename(model["pdf_path"]),
        "sha256": model.get("sha256"),
        "pages": model.get("n_pages"),
        "total_pages": model.get("total_pages"),
        "backend": "pymupdf+pdflens",
        "body_font_size": (model.get("profile") or {}).get("body_size"),
        "title_guess": (model.get("metadata") or {}).get("title") or "",
        "ocr_pages": [p.get("page") for p in (model.get("scanned_pages") or []) if p.get("ocr", {}).get("status") == "ok"],
        "scanned_pages": [p.get("page") for p in (model.get("scanned_pages") or [])],
        "page_cap_applied": model.get("page_cap_applied", False),
        "elapsed_s": model.get("elapsed_s"),
        "stats": {
            "dehyphenated": (model.get("open_notes") or []),
            "cross_page_continuations": sum(1 for b in blocks if b.get("continues_to")),
        },
    }
    quality = {
        "status": report.get("status"),
        "chars_emitted_ratio": (report.get("accounting") or {}).get("ratio"),
        "warnings": [c.get("detail") for c in (report.get("checks") or []) if c.get("status") in ("warn", "fail")][:30],
    }
    return {"meta": meta, "sections": [
                {"id": s["id"], "level": s.get("level"), "title": s.get("title") or "",
                 "page": s.get("page"), "parent": s.get("parent")}
                for s in model["sections"]],
            "blocks": blocks, "tables": tables, "equations": equations,
            "figures": figures, "captions": captions,
            "references": [{"id": r.get("id"), "label": r.get("label"), "page": r.get("page"),
                            "text": (r.get("text") or "")[:200]} for r in model["references"]],
            "quality": quality}


def write_tables_csv(tables: list, out_dir: str) -> None:
    import csv as _csv
    tdir = ensure_dir(os.path.join(out_dir, "tables"))
    for i, t in enumerate(tables, 1):
        rows = _grid_rows(t)
        with open(os.path.join(tdir, f"table-{i:02d}.csv"), "w", encoding="utf-8", newline="") as f:
            _csv.writer(f).writerows(rows)


def render_pages_txt(model: dict, page_lines: dict, out_dir: str) -> str:
    """One plain-text file per page with the raw line order preserved."""
    d = ensure_dir(os.path.join(out_dir, "raw", "pages"))
    for pno in sorted(page_lines):
        body = "\n".join(l["text"] for l in page_lines[pno])
        write_text(os.path.join(d, f"p{pno:03d}.txt"), body + "\n")
    return d
