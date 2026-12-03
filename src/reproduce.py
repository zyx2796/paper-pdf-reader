#!/usr/bin/env python3
"""Container adapter: parse every PDF in /input into /app/output.

The skill's own entry point is ``scripts/pdfread.py parse``; this adapter exists
because the bundle's manifest names ``src/reproduce.py`` as the entrypoint, and a
placeholder that says "the outputs were produced elsewhere" is a worse answer than
a script that actually reproduces them.

    python src/reproduce.py [--input /input] [--output /app/output] [--case case.json]

It finds the material (as named in case.json, or the only PDF in the input dir),
parses it, and leaves ``result.json`` plus the reading view in the output dir. If
the case declares an ``output_contract``, ``result.json`` carries one entry per
field, with the ones the tool cannot derive marked ``requires_reading`` — the
answer's prose is the agent's job, the evidence behind it is this script's.
"""

import argparse
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE) if os.path.basename(HERE) == "src" else HERE
CLI = os.path.join(SKILL, "scripts", "pdfread.py")


def find_pdfs(input_dir: str) -> list:
    case = os.path.join(input_dir, "case.json")
    named = None
    if os.path.exists(case):
        try:
            with open(case, encoding="utf-8") as fh:
                data = json.load(fh)
            material = data.get("material") or {}
            named = material.get("pdf") or material.get("file") or data.get("pdf")
        except Exception:
            named = None
    if named:
        for cand in (named, os.path.join(input_dir, os.path.basename(named))):
            if os.path.exists(cand):
                return [cand]
    return sorted(glob.glob(os.path.join(input_dir, "*.pdf")))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default=os.environ.get("INPUT_DIR", "/input"))
    ap.add_argument("--output", default=os.environ.get("OUTPUT_DIR", "/app/output"))
    ap.add_argument("--case", default=None)
    ap.add_argument("--max-pages", type=int, default=0)
    a = ap.parse_args(argv)

    pdfs = find_pdfs(a.input)
    if not pdfs:
        print(json.dumps({"status": "failed", "reason": f"no PDF found in {a.input}"}, ensure_ascii=False))
        return 2

    os.makedirs(a.output, exist_ok=True)
    case = a.case or os.path.join(a.input, "case.json")
    case = case if os.path.exists(case) else None

    statuses = []
    for pdf in pdfs:
        out = a.output if len(pdfs) == 1 else os.path.join(a.output, os.path.splitext(os.path.basename(pdf))[0])
        cmd = [sys.executable, CLI, "parse", pdf, "-o", out]
        if case:
            cmd += ["--case", case]
        if a.max_pages:
            cmd += ["--max-pages", str(a.max_pages)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode not in (0, 1):
            sys.stderr.write(proc.stdout[-1500:] + proc.stderr[-1500:])
            print(json.dumps({"status": "failed", "stage": "parse", "pdf": os.path.basename(pdf),
                              "exit": proc.returncode}, ensure_ascii=False))
            return proc.returncode
        result_path = os.path.join(out, "result.json")
        result = {}
        if os.path.exists(result_path):
            with open(result_path, encoding="utf-8") as fh:
                result = json.load(fh)
        statuses.append({"pdf": os.path.basename(pdf), "status": result.get("status"),
                         "result": result_path,
                         "pages": (result.get("input") or {}).get("pages_in_file"),
                         "blocks": (result.get("structure") or {}).get("blocks")})

    print(json.dumps({"status": "ok" if statuses else "failed", "runs": statuses,
                      "next": "read document.md, answer the contract fields, then "
                              "pdfread.py finalize + validate"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
