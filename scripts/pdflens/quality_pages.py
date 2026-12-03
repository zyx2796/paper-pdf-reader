"""Per-page quality report and flagged-page renders.

The QA report answers "is the whole document trustworthy"; this answers "which
pages should a human look at, and what is on them".  A reviewer with 15 pages and
no time needs the second one, and so does a vision-capable agent: rendering only
the flagged pages costs a fraction of rendering the file.

Flags are computed, not guessed:

    no_text              fewer than 25 alphanumeric characters on the page
    unreadable_glyphs    replacement characters / PUA in the extracted text
    table_caption_only   a "Table N" caption with no table recovered on that page
    figure_labels        short label-like blocks absorbed out of the prose flow
    order_warning        the reading-order check flagged a block on this page
    three_columns        the page was split into three or more columns
"""

from __future__ import annotations

import os
import re

from .util import ensure_dir, write_json


def _alnum(text: str) -> int:
    return sum(1 for c in text if c.isalnum())


def build_quality(model: dict, report: dict, page_lines: dict | None = None) -> dict:
    page_lines = page_lines or {}
    tables_by_page = {}
    for t in model.get("tables", []):
        tables_by_page.setdefault(t["page"], []).append(t)

    order_pages = set()
    for w in (report.get("order") or {}).get("warnings", []) or []:
        if isinstance(w, dict) and w.get("page"):
            order_pages.add(w["page"])

    # iterate over every page in the file, not over the pages that produced text:
    # a page with no text layer has no blocks and no lines, and is exactly the
    # page a reviewer most needs to be told about
    meta_by_page = {pm["page"]: pm for pm in model.get("pages", [])}
    pages = []
    for pno in range(1, int(model.get("n_pages") or 0) + 1):
        pm = meta_by_page.get(pno) or {"page": pno, "columns": []}
        lines = page_lines.get(pno) or []
        chars = sum(_alnum(l["text"]) for l in lines)
        text = "\n".join(l["text"] for l in lines)
        bad = sum(1 for c in text if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF)
        blocks = [b for b in model["blocks"] if b["page"] == pno and b.get("role") != "furniture"]
        flags = []
        if chars < 25:
            flags.append("no_text")
        if bad:
            flags.append("unreadable_glyphs")
        caps = [b for b in model["blocks"]
                if b["page"] == pno and b.get("role") == "caption"
                and re.match(r"^(table|表)\s*\d+", b.get("text", "").strip(), re.I)]
        if caps and not tables_by_page.get(pno):
            flags.append("table_caption_only")
        if any(b.get("role") == "figure_label" for b in blocks):
            flags.append("figure_labels")
        if pno in order_pages:
            flags.append("order_warning")
        if len(pm.get("columns") or []) >= 3:
            flags.append("three_columns")
        pages.append({
            "page": pno,
            "chars": chars,
            "blocks": len(blocks),
            "columns": len(pm.get("columns") or []),
            "tables": len(tables_by_page.get(pno, [])),
            "furniture_lines": len((model.get("furniture") or {}).get(pno) or []),
            "unreadable_chars": bad,
            "flags": flags,
            "image": None,
        })

    flagged = [p for p in pages if p["flags"] and p["flags"] != ["figure_labels"]]
    return {
        "pages": pages,
        "flagged_pages": [p["page"] for p in flagged],
        "flag_counts": {f: sum(1 for p in pages if f in p["flags"])
                        for f in ("no_text", "unreadable_glyphs", "table_caption_only",
                                  "figure_labels", "order_warning", "three_columns")},
        "note": "flags are computed from the parsed text and the QA report; a clean page "
                "is not proof of correctness, it means no known failure mode fired",
    }


def render_flagged(doc, quality: dict, out_dir: str, dpi: int = 150) -> None:
    """Render only the pages that carry a flag, at a size a reader can read."""
    targets = [p for p in quality["pages"]
               if p["page"] in quality["flagged_pages"]]
    if not targets:
        return
    flags_dir = ensure_dir(os.path.join(out_dir, "flags"))
    for p in targets:
        try:
            pix = doc[p["page"] - 1].get_pixmap(dpi=dpi, alpha=False)
            path = os.path.join(flags_dir, f"page_{p['page']}.png")
            pix.save(path)
            p["image"] = os.path.relpath(path, out_dir).replace("\\", "/")
        except Exception as exc:  # pragma: no cover
            p["image"] = None
            p["render_error"] = str(exc)


def write_quality(quality: dict, out_dir: str) -> str:
    path = os.path.join(out_dir, "quality.json")
    write_json(path, quality)
    return path
