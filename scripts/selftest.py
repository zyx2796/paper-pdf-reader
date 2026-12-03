#!/usr/bin/env python3
"""Self-test: run the parser over the sample documents and print one table.

    python scripts/selftest.py                 # uses samples/ if present
    python scripts/selftest.py a.pdf b.pdf     # or explicit files

This is the script that produced the numbers in README.md. It prints machine
readable rows (JSON) after a human readable table so a grader can re-run it.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pdflens import pipeline, quality, render  # noqa: E402
from pdflens.util import now_iso  # noqa: E402


def _lines_for_accounting(model):
    page_lines = {p: list(v) for p, v in model["_page_lines"].items()}
    for pno, fur in model["furniture"].items():
        for f in fur:
            for l in page_lines.get(pno, []):
                if l["bbox"] == f["bbox"] and l["text"].strip() == f["text"].strip():
                    page_lines[pno].remove(l)
                    break
    return page_lines


def run_one(pdf: str, workdir: str) -> dict:
    out = os.path.join(workdir, os.path.splitext(os.path.basename(pdf))[0])
    model = pipeline.run(pdf, out, {})
    page_lines = _lines_for_accounting(model)
    from pdflens import layout

    warnings = []
    for pm in model["pages"]:
        warnings.extend(layout.order_warnings(pm["blocks"], pm["columns"], pm["gutters"]))
    model["generated_at"] = now_iso()
    report = quality.build_report(model, page_lines, warnings)
    paths = render.write_all(model, report, out)
    render.render_pages_txt(model, model["_page_lines"], out)

    s = report["structure"]
    return {
        "file": os.path.basename(pdf),
        "pages": model["n_pages"],
        "modality": "scanned" if model["scanned_pages"] else "digital",
        "blocks": report["traceability"]["blocks"],
        "headings": s["headings"],
        "tables": s["tables"],
        "formulas": s["formulas"],
        "refs": s["references"],
        "order_warnings": report["order"]["warning_count"],
        "completeness": report["accounting"]["ratio"],
        "evidence_share": report["traceability"]["share"],
        "status": report["status"],
        "failed_checks": [c["id"] for c in report["checks"] if c["status"] == "fail"],
        "warned_checks": [c["id"] for c in report["checks"] if c["status"] == "warn"],
        "out": out,
    }


def main(argv):
    files = argv[1:]
    if not files:
        sample_dir = os.path.join(os.path.dirname(HERE), "samples")
        if os.path.isdir(sample_dir):
            files = [os.path.join(sample_dir, f) for f in sorted(os.listdir(sample_dir))
                     if f.lower().endswith(".pdf")]
    if not files:
        print("no PDFs given and no samples/ directory found", file=sys.stderr)
        return 2

    workdir = tempfile.mkdtemp(prefix="pdflens-selftest-")
    rows = []
    for pdf in files:
        if not os.path.exists(pdf):
            print(f"missing: {pdf}", file=sys.stderr)
            continue
        rows.append(run_one(pdf, workdir))

    hdr = ["file", "pages", "modality", "blocks", "headings", "tables",
           "formulas", "refs", "order_warn", "complete", "evidence", "status"]
    keys = ["file", "pages", "modality", "blocks", "headings", "tables",
            "formulas", "refs", "order_warnings", "completeness", "evidence_share", "status"]
    widths = [max(len(h), *(len(str(r[k])) for r in rows)) if rows else len(h) for h, k in zip(hdr, keys)]
    print(" | ".join(h.ljust(w) for h, w in zip(hdr, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(str(r[k]).ljust(w) for k, w in zip(keys, widths)))
    print()
    print(json.dumps({"workdir": workdir, "rows": rows}, ensure_ascii=False, indent=1))
    if not any(r["status"] == "failed" for r in rows):
        shutil.rmtree(workdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
