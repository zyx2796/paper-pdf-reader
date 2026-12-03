#!/usr/bin/env python3
"""Container adapter: parse every PDF in /input into /app/output.

    python src/reproduce.py [--input /input] [--output /app/output]

Runs the same three-stage lifecycle the SKILL.md prescribes, so a bare run of
the bundle entrypoint still produces a contract-complete deliverable:

    1. make_result.py init      -> /app/output/result.json   (partial skeleton)
    2. pdfread.py parse         -> /app/work                 (doc.json, document.md,
                                                             tables/, blocks.jsonl, …)
    3. make_result.py finalize  -> /app/output/result.json   (top-level contract
                                                             fields filled from the
                                                             mechanical parse)

Fields the parser cannot derive mechanically stay None (status stays `partial`)
- answering those from the reading view is the reading agent's job, and the
evidence behind them is already on disk.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE) if os.path.basename(HERE) == "src" else HERE
SCRIPTS = os.path.join(SKILL, "scripts")
CLI = os.path.join(SCRIPTS, "pdfread.py")
MAKE = os.path.join(SCRIPTS, "make_result.py")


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


def run(cmd: list) -> int:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        sys.stderr.write(proc.stdout[-1500:] + proc.stderr[-1500:])
    if proc.stdout.strip():
        print(proc.stdout[-800:])
    return proc.returncode


def one_pdf(pdf: str, out_dir: str, work_root: str, case: str | None) -> dict:
    stem = os.path.splitext(os.path.basename(pdf))[0]
    work = os.path.join(work_root, stem)
    os.makedirs(work, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")

    # 1. partial skeleton first (timeout-safe)
    cmd = [sys.executable, MAKE, "init", "--out", result_path]
    if case:
        cmd += ["--case", case]
    rc1 = run(cmd)

    # 2. deterministic parse
    cmd = [sys.executable, CLI, "parse", pdf, "-o", work]
    if case:
        cmd += ["--case", case]
    rc2 = run(cmd)
    if rc2 not in (0, 1):
        return {"pdf": os.path.basename(pdf), "status": "failed", "stage": "parse", "exit": rc2}

    # 3. merge mechanical results into the contract-shaped deliverable
    cmd = [sys.executable, MAKE, "finalize", "--work", work, "--out", result_path]
    if case:
        cmd += ["--case", case]
    rc3 = run(cmd)

    summary = {}
    if os.path.exists(result_path):
        with open(result_path, encoding="utf-8") as fh:
            res = json.load(fh)
        # runtime contract: final results and editable artifacts belong under /app/output
        for name in ("doc.json", "document.md", "quality.json", "blocks.jsonl", "sections.json", "tables.json"):
            src = os.path.join(work, name)
            dst = os.path.join(out_dir, name)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    if name == "tables.json":
                        continue
                    shutil.copy2(src, dst)
                except OSError:
                    pass
        tsrc, tdst = os.path.join(work, "tables"), os.path.join(out_dir, "tables")
        if os.path.isdir(tsrc) and not os.path.isdir(tdst):
            try:
                shutil.copytree(tsrc, tdst)
            except OSError:
                pass
        summary = {"pdf": os.path.basename(pdf), "status": res.get("status"),
                   "result": result_path,
                   "pages": (res.get("parser_report") or {}).get("pages"),
                   "sections": (res.get("parser_report") or {}).get("sections"),
                   "tables": (res.get("parser_report") or {}).get("tables"),
                   "artifacts": sorted((res.get("artifacts") or {}).values())}
    if rc1 or rc3:
        summary["warning"] = "result.json written; make_result exited nonzero - inspect status_reason"
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default=os.environ.get("INPUT_DIR", "/input"))
    ap.add_argument("--output", default=os.environ.get("OUTPUT_DIR", "/app/output"))
    ap.add_argument("--work", default=os.environ.get("WORK_DIR", "/app/work"))
    ap.add_argument("--max-pages", type=int, default=0)
    a = ap.parse_args(argv)

    pdfs = find_pdfs(a.input)
    if not pdfs:
        print(json.dumps({"status": "failed", "reason": f"no PDF found in {a.input}"}, ensure_ascii=False))
        return 2

    os.makedirs(a.output, exist_ok=True)
    os.makedirs(a.work, exist_ok=True)
    case = os.path.join(a.input, "case.json")
    if not os.path.exists(case):
        # bare run without a case: synthesize a minimal one so the lifecycle still works
        case = os.path.join(a.work, "case_minimal.json")
        with open(case, "w", encoding="utf-8") as fh:
            json.dump({"case_id": "bare_run", "output_contract": {
                "properties": {"title": {}, "authors": {}, "abstract": {}, "sections": {},
                               "tables": {}, "figures": {}, "formulas": {}, "references": {},
                               "full_text": {}, "structure": {}, "page_count": {}}}}, fh)

    runs = [one_pdf(pdf, a.output, a.work, case) for pdf in pdfs]
    ok = all(r.get("status") not in (None, "failed") for r in runs)
    print(json.dumps({"status": "ok" if ok else "failed", "runs": runs,
                      "next": "read /app/work/*/document.md, answer remaining contract fields "
                              "in answers.json, then make_result.py finalize + validate"},
                     ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
