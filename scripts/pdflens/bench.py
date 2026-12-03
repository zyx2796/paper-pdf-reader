"""A/B benchmark: this skill against the plain PDF text layer.

The point of the skill is that its output is *usable prose with provenance*, and
the plain text layer is the thing it is trying to beat.  So the comparison has to
be made against that baseline, on axes where a difference is countable rather than
asserted:

    coverage            alphanumeric characters kept, skill / baseline
    short_unit_share    share of text units under 40 chars.  The baseline emits
                        layout lines, so on a two-column page half of them are
                        fragments; the skill emits paragraphs
    median_unit         chars per unit, same story
    running_head_leak   occurrences of the most repeated short line (the running
                        head) inside the body.  The baseline cannot remove it
    hyphen_breaks       ``word- word`` patterns left over from line breaks
    anchors             share of prose units carrying page + bbox
    tables / headings / references   structured yield

Two kinds of input are supported:

* a real PDF — the numbers are *yield*, not accuracy: there is no ground truth for
  an arbitrary paper, and the report says so.
* ``--oracle`` — a synthetic two-column fixture whose sentence order is known, so
  reading order and sentence integrity can be scored exactly.  This is the only
  place the benchmark claims accuracy.

Everything here is local and deterministic; no model call is involved.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
import time
import unicodedata

from .util import ensure_dir, median, write_json

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(SCRIPTS, "pdfread.py")


def run_cli(pdf_path: str, out_dir: str) -> float:
    """Run the real command a user would run, and time the wall clock.

    Timing the CLI rather than an in-process call keeps the number honest: it
    includes interpreter start-up and artifact writing, which is what a container
    actually pays for.
    """
    ensure_dir(out_dir)
    t0 = time.perf_counter()
    proc = subprocess.run([sys.executable, CLI, "parse", pdf_path, "-o", out_dir],
                          capture_output=True, text=True)
    elapsed = time.perf_counter() - t0
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"parse failed ({proc.returncode}): {proc.stdout[-300:]}{proc.stderr[-300:]}")
    return elapsed


def _alnum(text: str) -> int:
    return sum(1 for c in text if c.isalnum())


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


# --------------------------------------------------------------------------- #
# baseline: the plain text layer
# --------------------------------------------------------------------------- #

def baseline_pages(pdf_path: str) -> list:
    """One string per page from ``page.get_text("text")`` — the thing to beat."""
    try:
        import pymupdf as fitz
    except Exception:  # pragma: no cover
        import fitz  # type: ignore
    doc = fitz.open(pdf_path)
    try:
        return [doc[i].get_text("text") for i in range(doc.page_count)]
    finally:
        doc.close()


def _units_baseline(pages: list) -> list:
    out = []
    for p in pages:
        for line in p.splitlines():
            t = line.strip()
            if t:
                out.append(t)
    return out


def _running_head(pages: list) -> str | None:
    """The top or bottom line that repeats across pages — a running head.

    Only the first and last non-empty line of a page are considered, otherwise a
    short line that happens to repeat inside the body (a table header, a figure
    label) would be mistaken for a header and the leak count would be noise.
    """
    counts = {}
    for p in pages:
        lines = [x.strip() for x in p.splitlines() if x.strip()]
        if not lines:
            continue
        for cand in {lines[0], lines[-1]}:
            if 2 <= len(cand) <= 90:
                counts[cand] = counts.get(cand, 0) + 1
    if not counts:
        return None
    best = max(counts.items(), key=lambda kv: kv[1])
    return best[0] if best[1] >= max(3, len(pages) // 4) else None


def _metrics_from_units(units: list, body_text: str, running_head: str | None) -> dict:
    lens = sorted(len(u) for u in units) or [0]
    short = sum(1 for u in units if len(u) < 40)
    hyphen = len(re.findall(r"[A-Za-z]{2,}-\s+[a-z]{2,}", body_text))
    leak = body_text.count(running_head) if running_head else 0
    return {
        "units": len(units),
        "chars": _alnum(body_text),
        "short_unit_share": round(short / max(1, len(units)), 4),
        "median_unit": median(lens, 0),
        "p90_unit": lens[min(len(lens) - 1, int(len(lens) * 0.9))],
        "hyphen_breaks": hyphen,
        "running_head_leak": leak,
    }


# --------------------------------------------------------------------------- #
# skill side
# --------------------------------------------------------------------------- #

def skill_units(parse_dir: str) -> list:
    """Prose units the reading view actually emits (one per body paragraph)."""
    path = os.path.join(parse_dir, "blocks.jsonl")
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
    keep_roles = {"title", "heading", "body", "caption", "footnote", "reference", "contact",
                  "authors", "affiliation", "banner"}
    return [r["text"].strip() for r in rows
            if r.get("role") in keep_roles and (r.get("text") or "").strip()]


def skill_anchors(parse_dir: str) -> dict:
    path = os.path.join(parse_dir, "blocks.jsonl")
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
    prose = [r for r in rows if r.get("role") in ("body", "heading", "caption", "reference")]
    with_box = [r for r in prose
                if r.get("page") and isinstance(r.get("bbox"), list) and len(r["bbox"]) == 4]
    return {"prose_blocks": len(prose), "with_page_and_bbox": len(with_box),
            "share": round(len(with_box) / max(1, len(prose)), 4)}


def _columns_in(parse_dir: str) -> int:
    """How many column indices page 1 actually uses — the parser's own answer."""
    path = os.path.join(parse_dir, "blocks.jsonl")
    if not os.path.exists(path):
        return 0
    cols = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            b = json.loads(line)
            if b.get("page") == 1 and b.get("role") in ("body", "heading")                     and isinstance(b.get("column"), int) and b["column"] >= 0:
                cols.add(b["column"])
    return (max(cols) + 1) if cols else 0


def skill_structure(parse_dir: str) -> dict:
    qa = os.path.join(parse_dir, "qa", "qa_report.json")
    if not os.path.exists(qa):
        qa = os.path.join(parse_dir, "qa_report.json")
    if not os.path.exists(qa):
        return {"tables": 0, "headings": 0, "references": 0, "order_warnings": 0}
    with open(qa, encoding="utf-8") as fh:
        rep = json.load(fh)
    st = rep.get("structure", {})
    return {"tables": st.get("tables", 0), "headings": st.get("headings", 0),
            "references": st.get("references", 0),
            "formulas": st.get("formulas", 0), "figures": st.get("figures", 0),
            "order_warnings": (rep.get("order") or {}).get("warning_count", 0),
            "status": rep.get("status")}


# --------------------------------------------------------------------------- #
# oracle: a two-column fixture with known sentence order
# --------------------------------------------------------------------------- #

ORACLE_SENTENCES = [
    "Alpha01 the encoder maps the input to a hidden state.",
    "Alpha02 each layer contains six identical sub layers.",
    "Alpha03 we apply dropout to every sub layer output.",
    "Alpha04 the decoder attends to the encoder output.",
    "Alpha05 training uses the adam optimiser with warmup.",
    "Alpha06 the model is trained on eight gpus for days.",
    "Alpha07 results improve with a larger hidden size.",
    "Alpha08 we report bleu scores on two test sets.",
    "Alpha09 attention weights are averaged over heads.",
    "Alpha10 the architecture has no recurrence at all.",
    "Alpha11 positional encoding adds order information.",
    "Alpha12 beam search keeps the best five candidates.",
]


def make_oracle_pdf(path: str, sentences: list | None = None) -> list:
    """One two-column page, one known sentence per line, ground truth known."""
    try:
        import pymupdf as fitz
    except Exception:  # pragma: no cover
        import fitz  # type: ignore
    sentences = sentences or ORACLE_SENTENCES
    half = len(sentences) // 2
    cols = [sentences[:half], sentences[half:]]
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 62), "Oracle Fixture: Two Column Sentence Order", fontsize=13)
    # the two columns share baselines on purpose: that is the layout the plain
    # text layer reads left-then-right per line, interleaving the two columns
    for i in range(half):
        y = 96 + i * 15
        page.insert_text((50, y), cols[0][i], fontsize=9.5)
        page.insert_text((305, y), cols[1][i], fontsize=9.5)
    doc.save(path)
    doc.close()
    return sentences


def _order_accuracy(truth: list, recovered: list) -> dict:
    """LCS over sentence ids: 1.0 means the order is exactly as printed."""
    def ids(seq):
        # one unit can hold several sentences (a merged paragraph), so every id in
        # the unit counts, in the order it appears
        out = []
        for s in seq:
            out.extend(re.findall(r"Alpha(\d\d)", s))
        return out

    a, b = ids(truth), ids(recovered)
    if not a:
        return {"order_accuracy": 0.0, "integrity": 0.0, "found": 0}
    # longest common subsequence
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) - 1, -1, -1):
        for j in range(len(b) - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if a[i] == b[j] else max(dp[i + 1][j], dp[i][j + 1])
    lcs = dp[0][0]
    joined = _norm(" ".join(recovered))
    intact = sum(1 for s in truth if _norm(s) in joined)
    return {"order_accuracy": round(lcs / len(a), 4),
            "integrity": round(intact / len(truth), 4),
            "found": len(b), "expected": len(a)}


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #

def compare_pdf(pdf_path: str, repeats: int = 3, keep_dir: str | None = None) -> dict:
    pages = baseline_pages(pdf_path)
    base_units = _units_baseline(pages)
    base_text = "\n".join(pages)
    rh = _running_head(pages)
    base = _metrics_from_units(base_units, base_text, rh)
    base["anchors"] = {"share": 0.0, "note": "the text layer carries no block identity"}

    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    out_dir = keep_dir or os.path.join(os.path.dirname(pdf_path) or ".", "_bench_parse", stem)
    ensure_dir(out_dir)
    times = [run_cli(pdf_path, out_dir) for _ in range(max(1, repeats))]

    units = skill_units(out_dir)
    # the skill's own body text: units joined, so hyphen/leak counts are comparable
    skill_text = "\n".join(units)
    skill = _metrics_from_units(units, skill_text, rh)
    skill["anchors"] = skill_anchors(out_dir)
    skill["structure"] = skill_structure(out_dir)
    skill["seconds_median"] = round(statistics.median(times), 2)
    skill["seconds_runs"] = [round(t, 2) for t in times]
    base["seconds_median"] = None

    return {
        "pdf": os.path.basename(pdf_path),
        "pages": len(pages),
        "running_head": rh,
        "baseline": base,
        "skill": skill,
        "delta": {
            "chars_kept": round(skill["chars"] / max(1, base["chars"]), 4),
            "short_unit_share": round(base["short_unit_share"] - skill["short_unit_share"], 4),
            "median_unit_x": round(skill["median_unit"] / max(1, base["median_unit"]), 2),
            "hyphen_breaks_removed": base["hyphen_breaks"] - skill["hyphen_breaks"],
            "running_head_leak_removed": base["running_head_leak"] - skill["running_head_leak"],
            "anchors": skill["anchors"]["share"],
        },
    }


def oracle_case(work_dir: str, repeats: int = 2) -> dict:
    pdf = os.path.join(work_dir, "oracle_two_column.pdf")
    truth = make_oracle_pdf(pdf)
    pages = baseline_pages(pdf)
    base_order = _order_accuracy(truth, _units_baseline(pages))
    base_order["units"] = _units_baseline(pages)[:14]

    out_dir = os.path.join(work_dir, "_oracle_parse")
    times = [run_cli(pdf, out_dir) for _ in range(max(1, repeats))]
    elapsed = round(statistics.median(times), 2)
    units = skill_units(out_dir)
    skill_order = _order_accuracy(truth, units)
    skill_order["units"] = units[:14]
    cols = _columns_in(out_dir)
    return {
        "case": "oracle_two_column",
        "sentences": len(truth),
        "columns_detected_by_skill": cols,
        "baseline": {k: base_order[k] for k in ("order_accuracy", "integrity", "found")},
        "skill": {k: skill_order[k] for k in ("order_accuracy", "integrity", "found")},
        "baseline_sample": base_order["units"],
        "skill_sample": skill_order["units"],
        "seconds": elapsed,
    }


def run(paths: list, oracle: bool = True, repeats: int = 3, out_dir: str = "bench") -> dict:
    ensure_dir(out_dir)
    rows = []
    for p in paths:
        if not os.path.exists(p):
            rows.append({"pdf": p, "error": "not found"})
            continue
        try:
            rows.append(compare_pdf(p, repeats=repeats))
        except Exception as exc:  # pragma: no cover
            rows.append({"pdf": os.path.basename(p), "error": f"{type(exc).__name__}: {exc}"})
    cases = []
    if oracle:
        try:
            cases.append(oracle_case(out_dir))
        except Exception as exc:  # pragma: no cover
            cases.append({"case": "oracle_two_column", "error": f"{type(exc).__name__}: {exc}"})

    report = {
        "kind": "local A/B benchmark, deterministic, no model call",
        "claim": "real PDFs: yield, not accuracy (no ground truth exists for an arbitrary paper). "
                 "oracle fixture: accuracy, because the printed sentence order is known.",
        "repeats": repeats,
        "papers": rows,
        "oracle": cases,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    write_json(os.path.join(out_dir, "bench.json"), report)
    with open(os.path.join(out_dir, "bench.md"), "w", encoding="utf-8") as fh:
        fh.write(to_markdown(report))
    return report


def to_markdown(report: dict) -> str:
    out = ["# A/B benchmark — this skill vs the plain text layer", ""]
    out.append("Generated by `scripts/benchmark_compare.py`. Deterministic, no model call.")
    out.append("")
    out.append("`chars_kept` = skill alphanumeric characters / baseline alphanumeric characters.")
    out.append("`short_unit_share` = share of text units under 40 characters — the baseline emits")
    out.append("layout lines, the skill emits paragraphs, so this is where column interleaving shows up.")
    out.append("")
    out.append("## Real papers (yield, not accuracy)")
    out.append("")
    out.append("| paper | pages | baseline chars | skill chars | chars kept | short-unit share (base→skill) "
               "| median unit (base→skill) | hyphen breaks (base→skill) | running head leak (base→skill) | anchors | tables |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in report.get("papers", []):
        if "error" in r:
            out.append(f"| {r['pdf']} | — | — | — | — | — | — | — | — | — | {r['error']} |")
            continue
        b, s, d = r["baseline"], r["skill"], r["delta"]
        out.append(
            f"| {r['pdf']} | {r['pages']} | {b['chars']} | {s['chars']} | {d['chars_kept']} "
            f"| {b['short_unit_share']} → {s['short_unit_share']} "
            f"| {b['median_unit']} → {s['median_unit']} ({d['median_unit_x']}×) "
            f"| {b['hyphen_breaks']} → {s['hyphen_breaks']} "
            f"| {b['running_head_leak']} → {s['running_head_leak']} "
            f"| {s['anchors']['share']} | {s['structure'].get('tables', 0)} |")
    out.append("")
    if report.get("oracle"):
        out.append("## Oracle fixture (accuracy, ground truth known)")
        out.append("")
        out.append("| fixture | sentences | columns found | order accuracy (base → skill) | sentence integrity (base → skill) |")
        out.append("|---|---|---|---|---|")
        for c in report["oracle"]:
            if "error" in c:
                out.append(f"| {c['case']} | — | — | — | {c['error']} |")
                continue
            out.append(f"| {c['case']} | {c['sentences']} | {c['columns_detected_by_skill']} "
                       f"| {c['baseline']['order_accuracy']} → {c['skill']['order_accuracy']} "
                       f"| {c['baseline']['integrity']} → {c['skill']['integrity']} |")
        out.append("")
        for c in report["oracle"]:
            if "error" in c:
                continue
            out.append("Baseline order as the text layer returns it:")
            out.append("")
            for u in c["baseline_sample"][:8]:
                out.append(f"    {u[:88]}")
            out.append("")
            out.append("Skill order:")
            out.append("")
            for u in c["skill_sample"][:8]:
                out.append(f"    {u[:88]}")
            out.append("")
    return "\n".join(out) + "\n"
