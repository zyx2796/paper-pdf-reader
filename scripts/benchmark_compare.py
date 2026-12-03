#!/usr/bin/env python3
"""A/B benchmark entry point: this skill vs the plain PDF text layer.

    python scripts/benchmark_compare.py ../papers/*.pdf -o bench
    python scripts/benchmark_compare.py --oracle-only -o bench

Writes ``bench/bench.json`` and ``bench/bench.md``.  Deterministic, no model call,
so the numbers can be reproduced by anyone who has the same PDFs.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pdflens import bench  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A/B benchmark: skill vs plain text layer")
    ap.add_argument("pdfs", nargs="*", help="PDF files to compare")
    ap.add_argument("-o", "--out", default="bench")
    ap.add_argument("--repeats", type=int, default=3, help="runs per PDF, median reported")
    ap.add_argument("--no-oracle", action="store_true", help="skip the synthetic fixture")
    ap.add_argument("--oracle-only", action="store_true")
    a = ap.parse_args(argv)

    report = bench.run([] if a.oracle_only else a.pdfs,
                       oracle=not a.no_oracle, repeats=a.repeats, out_dir=a.out)
    print(bench.to_markdown(report))
    print(json.dumps({"json": os.path.join(a.out, "bench.json"),
                      "md": os.path.join(a.out, "bench.md"),
                      "papers": len(report["papers"]),
                      "oracle_cases": len(report["oracle"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
