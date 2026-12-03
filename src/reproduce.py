#!/usr/bin/env python3
"""Adapter entry point: run the skill on a case without an agent in the loop.

The skill is normally invoked by an agent (see SKILL.md).  This adapter exists so
the same code can be run by a harness or a person:

    python src/reproduce.py --case /input/case.json --out /app/output
    python src/reproduce.py --pdf paper.pdf --out out

It parses the PDF, honours the case's output_contract, and exits 0 for
success/partial (partial is a real outcome), 2 when the file cannot be read.
It does not answer free-text contract fields — an agent does that with
`document.md`, `find` and `verify`, then records them with `finalize`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL_ROOT, "scripts"))

from pdflens import cli  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="parse a case PDF with the paper-pdf-reader skill")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--pdf", default=None, help="defaults to the PDF named by the case, else the only PDF in /input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--max-pages", type=int, default=0)
    args = ap.parse_args(argv)

    pdf = args.pdf
    case = {}
    if os.path.exists(args.case):
        try:
            with open(args.case, encoding="utf-8") as fh:
                case = json.load(fh)
        except Exception:
            case = {}
        pdf = pdf or (case.get("material") or {}).get("pdf")
        if pdf and not os.path.isabs(pdf):
            pdf = os.path.join(os.path.dirname(os.path.abspath(args.case)), pdf)
    if not pdf or not os.path.exists(pdf):
        candidates = [os.path.join("/input", f) for f in sorted(os.listdir("/input"))
                      if f.lower().endswith(".pdf")] if os.path.isdir("/input") else []
        pdf = candidates[0] if candidates else pdf
    if not pdf or not os.path.exists(pdf):
        sys.stderr.write("no PDF to parse (pass --pdf)\n")
        return 2

    argv_out = ["parse", pdf, "-o", args.out]
    if os.path.exists(args.case):
        argv_out += ["--case", args.case]
    if args.max_pages:
        argv_out += ["--max-pages", str(args.max_pages)]
    return cli.main(argv_out)


if __name__ == "__main__":
    raise SystemExit(main())
