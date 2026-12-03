#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_result.py - result.json lifecycle for the reader skill.

Subcommands:
    init     --case CASE_JSON --out RESULT_JSON
    finalize --case C --work WORK_DIR --out RESULT_JSON [--answers A] [--verify V]
    validate --case C --result RESULT_JSON

`init` writes a `partial` skeleton immediately so a timeout still leaves a
graded deliverable. `finalize` merges the parser's mechanical output
(`/app/work` = the `pdfread.py parse` directory) with the agent's answers into a
flat result.json: every output_contract field becomes a TOP-LEVEL key carrying a
direct value (machine-derived fields are filled from the parse; fields the
parser cannot derive must be answered in answers.json or listed in
not_reported). The honest state machine never promotes status to `success`
without a passing verify report.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

VALID_STATUSES = {"success", "partial", "undeterminable", "refused", "failed"}
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|PLACEHOLDER|INSERT_HERE)\b", re.I)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def contract_keys(case: dict) -> list:
    """Normalise any output_contract shape into a flat key list."""
    oc = case.get("output_contract")
    if oc is None:
        return []
    if isinstance(oc, list):
        out = []
        for it in oc:
            if isinstance(it, str):
                out.append(it)
            elif isinstance(it, dict):
                k = it.get("name") or it.get("field") or it.get("key")
                if k:
                    out.append(str(k))
        return out
    if isinstance(oc, dict):
        if isinstance(oc.get("properties"), dict):
            return list(oc["properties"].keys())
        if isinstance(oc.get("required_fields"), list):
            return [str(x) for x in oc["required_fields"]]
        if isinstance(oc.get("fields"), list):
            return contract_keys({"output_contract": oc["fields"]})
        if isinstance(oc.get("fields"), dict):
            return list(oc["fields"].keys())
        meta = {"schema", "description", "version", "format"}
        return [k for k in oc.keys() if k not in meta]
    return []


def case_id_of(case: dict) -> str:
    return str(case.get("case_id") or case.get("id") or "unknown_case")


def skeleton(case: dict) -> dict:
    res = {
        "case_id": case_id_of(case),
        "status": "partial",
        "status_reason": "initialized partial skeleton before parsing/reading completes",
        "sources": [],
        "evidence": [],
        "uncertainty": [],
        "not_reported": [],
        "conflicts": [],
        "parser_report": {},
        "evidence_verification": {},
        "artifacts": {},
        "change_log": [],
    }
    for k in contract_keys(case):
        res.setdefault(k, None)
    return res


def derived_values(work: str) -> tuple[dict, dict, dict]:
    """Open the parser's own result.json and split its nested contract block.

    Returns (parser_result, derived{field: value}, parser_artifacts).
    """
    pr_path = os.path.join(work, "result.json")
    parser_result = {}
    if os.path.exists(pr_path):
        parser_result = load_json(pr_path)
    derived, artifacts = {}, {}
    for name, entry in (parser_result.get("contract") or {}).items():
        if isinstance(entry, dict) and entry.get("status") == "provided":
            derived[name] = entry.get("value")
    for k, rel in (parser_result.get("artifacts") or {}).items():
        if rel:
            p = os.path.join(work, rel)
            artifacts[k] = rel if os.path.exists(p) else None
    return parser_result, derived, artifacts


def parser_report_of(parser_result: dict, work: str) -> dict:
    inp = parser_result.get("input") or {}
    doc = parser_result.get("document") or {}
    cov = parser_result.get("coverage") or {}
    return {
        "engine": (parser_result.get("run") or {}).get("engine", "pdflens"),
        "input_file": inp.get("file"),
        "sha256": inp.get("sha256"),
        "pages": inp.get("pages_in_file"),
        "modality": inp.get("modality"),
        "title": doc.get("title"),
        "sections": doc.get("sections"),
        "tables": doc.get("tables"),
        "figures": doc.get("figures"),
        "formulas": doc.get("formulas"),
        "references": doc.get("references"),
        "chars_emitted_ratio": cov.get("chars_emitted_ratio"),
        "scanned_pages": [u.get("page") for u in (parser_result.get("uncertainty") or []) if u.get("page")],
        "doc_json": "doc.json" if os.path.exists(os.path.join(work, "doc.json")) else None,
        "document_md": "document.md" if os.path.exists(os.path.join(work, "document.md")) else None,
        "quality_json": "quality.json" if os.path.exists(os.path.join(work, "quality.json")) else None,
    }


def collect_answers_evidence(answers: dict) -> list:
    evs = list(answers.get("evidence") or [])
    for k, v in answers.items():
        if k in ("status", "status_reason", "evidence", "not_reported", "uncertainty", "conflicts"):
            continue
        if isinstance(v, dict) and v.get("evidence"):
            for e in v["evidence"]:
                if isinstance(e, dict):
                    evs.append({"field": k, **e})
    return evs


def cmd_init(case_path, out_path) -> int:
    case = load_json(case_path)
    sk = skeleton(case)
    sk["change_log"].append({"at": utc_now(), "action": "init", "detail": "partial skeleton written"})
    save_json(out_path, sk)
    print(json.dumps({"action": "init", "out": os.path.abspath(out_path), "case_id": sk["case_id"],
                      "contract_keys": contract_keys(case)}, ensure_ascii=False, indent=1))
    return 0


def cmd_finalize(a) -> int:
    case = load_json(a.case)
    work = os.path.abspath(a.work)
    prev = load_json(a.out) if os.path.exists(a.out) else skeleton(case)
    res = skeleton(case)
    if isinstance(prev.get("change_log"), list):
        res["change_log"] = list(prev["change_log"])

    parser_result, derived, artifacts = derived_values(work)
    answers = load_json(a.answers) if a.answers and os.path.exists(a.answers) else {}
    verify = load_json(a.verify) if a.verify and os.path.exists(a.verify) else None

    # 1. mechanical fields first, agent answers override
    for k in contract_keys(case):
        lk = k.lower().strip().replace(" ", "_")
        v = answers.get(k)
        if v is None and lk in derived:
            v = derived[lk]
        if v is None:
            # common aliases: full text / markdown / structure / sections
            for alias in ({"full_text": ["text", "markdown"], "text": ["full_text", "markdown"],
                           "markdown": ["full_text", "text"], "sections": ["section_titles"],
                           "pages": ["page_count"], "equations": ["formulas"]}.get(lk) or []):
                if alias in derived:
                    v = derived[alias]
                    break
        res[k] = v
    # top-level extras the agent may answer
    for k, v in answers.items():
        if k in ("status", "status_reason", "evidence", "not_reported", "uncertainty", "conflicts"):
            continue
        if k not in res or res.get(k) is None:
            res[k] = v
    res["case_id"] = case_id_of(case)

    # 2. honest fields
    res["sources"] = list(dict.fromkeys(
        (res.get("sources") or []) + [x for x in (answers.get("sources") or [])] +
        ([parser_result.get("input", {}).get("file")] if parser_result.get("input", {}).get("file") else [])))
    res["evidence"] = collect_answers_evidence(answers) or (res.get("evidence") or [])
    for k in ("uncertainty", "not_reported", "conflicts"):
        have = res.get(k) or []
        add = answers.get(k) or []
        res[k] = have + [x for x in add if x not in have]
    # parser uncertainty (scanned pages, glyph gaps, page caps) flows through
    for u in (parser_result.get("uncertainty") or []):
        item = {"source": "parser", **u}
        if item not in res["uncertainty"]:
            res["uncertainty"].append(item)

    # 3. parser_report / verification / artifacts
    res["parser_report"] = parser_report_of(parser_result, work)
    if verify is not None:
        stats = verify.get("stats") or verify
        res["evidence_verification"] = stats if isinstance(stats, dict) else {"result": str(stats)[:200]}
        if verify.get("errors"):
            res["evidence_verification"]["errors"] = verify["errors"][:20]
    res["artifacts"] = {k: v for k, v in (artifacts or {}).items() if v}
    for name in ("doc.json", "document.md", "quality.json", "blocks.jsonl", "sections.json", "tables.json"):
        if os.path.exists(os.path.join(work, name)) and name not in res["artifacts"]:
            res["artifacts"][os.path.splitext(name)[0] + ("_json" if name.endswith(".json") else "")] = name

    # 4. honest state machine
    explicit = answers.get("status")
    if explicit in VALID_STATUSES:
        res["status"] = explicit
        if answers.get("status_reason"):
            res["status_reason"] = answers["status_reason"]
    if verify is not None and verify.get("errors"):
        res["status"] = "partial"
        res["status_reason"] = f"evidence verification reported {len(verify['errors'])} error(s); see evidence_verification.errors"
    elif verify is None:
        res["status"] = res["status"] if res["status"] in ("refused", "failed", "undeterminable") else "partial"
        if res["status"] == "partial":
            res["status_reason"] = res.get("status_reason") or "finalized without an evidence verification pass (--verify not provided)"

    res["change_log"].append({"at": utc_now(), "action": "finalize",
                              "contract_filled": sum(1 for k in contract_keys(case) if res.get(k) is not None),
                              "contract_total": len(contract_keys(case))})
    save_json(a.out, res)
    missing = [k for k in contract_keys(case) if res.get(k) is None]
    print(json.dumps({"action": "finalize", "out": os.path.abspath(a.out), "status": res["status"],
                      "contract_missing": missing}, ensure_ascii=False, indent=1))
    return 0


def cmd_validate(case_path, result_path) -> int:
    case = load_json(case_path)
    res = load_json(result_path)
    errors, warnings = [], []
    if res.get("case_id") != case_id_of(case):
        errors.append(f"case_id mismatch: got {res.get('case_id')!r}")
    not_rep = {str(x.get("field", x) if isinstance(x, dict) else x) for x in (res.get("not_reported") or [])}
    for k in contract_keys(case):
        if k not in res:
            errors.append(f"missing output_contract field: {k}")
        elif res[k] is None and res.get("status") not in ("refused", "failed") and k not in not_rep:
            errors.append(f"output_contract field '{k}' is null and not listed in not_reported")
        elif isinstance(res.get(k), dict) and res[k].get("status") == "requires_reading":
            errors.append(f"contract field '{k}' still requires_reading - answer it in finalize --answers")
    if res.get("status") not in VALID_STATUSES:
        errors.append(f"invalid status: {res.get('status')!r}")
    if res.get("status") == "success" and not res.get("evidence"):
        errors.append("status=='success' but evidence list is empty")
    if PLACEHOLDER_RE.search(json.dumps(res, ensure_ascii=False)):
        errors.append("TODO/TBD/PLACEHOLDER found in result.json")
    base = os.path.dirname(os.path.abspath(result_path))
    for name, rel in (res.get("artifacts") or {}).items():
        if rel and not os.path.exists(os.path.join(base, rel)) and not os.path.exists(os.path.join(base, "..", rel)):
            warnings.append(f"artifact {name} -> {rel} not found")
    print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=1))
    return 0 if not errors else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init")
    pi.add_argument("--case", required=True); pi.add_argument("--out", required=True)
    pf = sub.add_parser("finalize")
    pf.add_argument("--case", required=True); pf.add_argument("--work", required=True)
    pf.add_argument("--out", required=True)
    pf.add_argument("--answers", default=None); pf.add_argument("--verify", default=None)
    pv = sub.add_parser("validate")
    pv.add_argument("--case", required=True); pv.add_argument("--result", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "init":
        return cmd_init(a.case, a.out)
    if a.cmd == "finalize":
        return cmd_finalize(a)
    return cmd_validate(a.case, a.result)


if __name__ == "__main__":
    sys.exit(main())
