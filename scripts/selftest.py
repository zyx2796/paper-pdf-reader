#!/usr/bin/env python3
"""Self-test: build fixtures, break them on purpose, and check the skill notices.

Run with no arguments to generate everything from scratch (no PDFs needed):

    python scripts/selftest.py

or point it at real papers to add the A/B comparison:

    python scripts/selftest.py ../papers/*.pdf

Two kinds of assertion:

* **structural** — anchors, quality flags, contract validation, exit codes;
* **adversarial** — three fabricated claims (a number that is not in the paper, a
  real quote cited from the wrong page, a quote that was never printed) are fed to
  ``verify`` and must all be rejected.  A checker that only ever says "found" is
  worthless, so the test proves it can say no.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pdflens import bench  # noqa: E402

CLI = os.path.join(HERE, "pdfread.py")
PY = sys.executable


def run(args: list, expect: int | None = 0) -> dict:
    proc = subprocess.run([PY, CLI] + args, capture_output=True, text=True)
    if expect is not None and proc.returncode != expect:
        raise AssertionError(f"{' '.join(args)} -> {proc.returncode}\n{proc.stdout[-800:]}{proc.stderr[-800:]}")
    try:
        return json.loads(proc.stdout[proc.stdout.find("{"):]) if "{" in proc.stdout else {}
    except Exception:
        return {}


def make_fixture(work: str) -> dict:
    """A two-column page with known sentence order, plus a table and a scan page."""
    try:
        import pymupdf as fitz
    except Exception:  # pragma: no cover
        import fitz  # type: ignore

    two_col = os.path.join(work, "fixture_two_column.pdf")
    truth = bench.make_oracle_pdf(two_col)

    table_pdf = os.path.join(work, "fixture_table.pdf")
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 70), "Table Fixture", fontsize=15)
    page.insert_text((50, 100), "Table 1: accuracy by model.", fontsize=9)
    rows = [("model", "params", "accuracy"),
            ("resnet18", "11.7M", "69.8"),
            ("resnet34", "21.8M", "73.3"),
            ("resnet50", "25.6M", "76.1")]
    y = 120
    for r in rows:
        page.insert_text((60, y), r[0], fontsize=9)
        page.insert_text((180, y), r[1], fontsize=9)
        page.insert_text((280, y), r[2], fontsize=9)
        y += 14
    for yy in (112, 128 + 3 * 14):
        page.draw_line(fitz.Point(55, yy), fitz.Point(340, yy))
    doc.save(table_pdf)
    doc.close()

    scan_pdf = os.path.join(work, "fixture_scan.pdf")
    src = fitz.open(two_col)
    out = fitz.open()
    p = src[0]
    pix = p.get_pixmap(dpi=150)
    np_ = out.new_page(width=p.rect.width, height=p.rect.height)
    np_.insert_image(np_.rect, pixmap=pix)
    out.save(scan_pdf)
    out.close()
    src.close()

    return {"two_column": two_col, "table": table_pdf, "scan": scan_pdf, "truth": truth}


def check(label: str, ok: bool, detail: str = "") -> dict:
    return {"check": label, "ok": bool(ok), "detail": detail}


def main(argv: list) -> int:
    work = tempfile.mkdtemp(prefix="pdflens-selftest-")
    fx = make_fixture(work)
    results = []

    # ---- 1. reading order, with ground truth ------------------------------
    out_two = os.path.join(work, "two")
    run(["parse", fx["two_column"], "-o", out_two])
    units = bench.skill_units(out_two)
    acc = bench._order_accuracy(fx["truth"], units)
    base_units = bench._units_baseline(bench.baseline_pages(fx["two_column"]))
    base_acc = bench._order_accuracy(fx["truth"], base_units)
    results.append(check("two-column order accuracy = 1.0", acc["order_accuracy"] >= 0.999,
                         f"skill {acc['order_accuracy']} vs baseline {base_acc['order_accuracy']}"))
    results.append(check("skill beats the text layer on order",
                         acc["order_accuracy"] > base_acc["order_accuracy"],
                         f"{acc['order_accuracy']} > {base_acc['order_accuracy']}"))
    results.append(check("every sentence found intact", acc["integrity"] >= 0.999,
                         f"{acc['integrity']} of {acc.get('expected')}"))

    # ---- 2. anchors present in the reading view ---------------------------
    md = open(os.path.join(out_two, "document.md"), encoding="utf-8").read()
    rows = [json.loads(l) for l in open(os.path.join(out_two, "blocks.jsonl"), encoding="utf-8") if l.strip()]
    prose = [b for b in rows if b.get("role") in ("body", "heading", "caption", "reference")]
    anchored = [b for b in prose if f"[{b['block_id']}]" in md]
    results.append(check("prose blocks carry a [pN-bM] anchor in document.md",
                         len(anchored) == len(prose) and prose,
                         f"{len(anchored)}/{len(prose)}"))
    results.append(check("every block has page + bbox",
                         all(b.get("page") and isinstance(b.get("bbox"), list) for b in rows),
                         f"{len(rows)} blocks"))

    # ---- 3. table fixture -------------------------------------------------
    out_tbl = os.path.join(work, "tbl")
    run(["parse", fx["table"], "-o", out_tbl])
    tj = json.load(open(os.path.join(out_tbl, "tables.json"), encoding="utf-8"))
    tables = tj.get("tables") or []
    grid_ok = any("resnet50" in " ".join(" ".join(r) for r in t["grid"]) for t in tables)
    results.append(check("table grid recovered", bool(tables) and grid_ok,
                         f"{len(tables)} table(s), cells intact: {grid_ok}"))

    # ---- 4. scanned page without a text layer ----------------------------
    out_scan = os.path.join(work, "scan")
    run(["parse", fx["scan"], "-o", out_scan])
    q = json.load(open(os.path.join(out_scan, "quality.json"), encoding="utf-8"))
    results.append(check("no-text page is flagged, not silently empty",
                         "no_text" in q["flag_counts"] and q["flag_counts"]["no_text"] >= 1,
                         f"flags {q['flag_counts']}"))
    results.append(check("flagged page got a rendered image",
                         any(p.get("image") for p in q["pages"]),
                         str([p.get("image") for p in q["pages"]][:2])))

    # ---- 5. adversarial verification -------------------------------------
    good_quote = "the encoder maps the input to a hidden state"
    v_ok = run(["verify", out_two, "--quote", good_quote, "--page", "1"], expect=0)
    results.append(check("real quote is accepted", v_ok.get("found") is True,
                         v_ok.get("status", "")))

    v_page = run(["verify", out_two, "--quote", good_quote, "--page", "9"], expect=1)
    results.append(check("right words, wrong page -> page_mismatch",
                         v_page.get("status") == "page_mismatch" and v_page.get("suggested_block"),
                         f"{v_page.get('status')} -> {v_page.get('suggested_block')}"))

    v_fake = run(["verify", out_two, "--quote",
                  "the model reaches 91.4 BLEU after training for two hours"], expect=1)
    results.append(check("fabricated claim -> not_found",
                         v_fake.get("status") == "not_found",
                         f"best {v_fake.get('best_score')}"))

    # ---- 6. contract validation -----------------------------------------
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump({"case_id": "selftest-001",
                   "output_contract": {"title": "paper title",
                                       "mask_ratio": "fraction of tokens masked"}}, fh)
    out_case = os.path.join(work, "case")
    run(["parse", fx["two_column"], "-o", out_case, "--case", case_path])
    # title is derivable, mask_ratio is not: the run must not call itself finished
    v1 = run(["validate", out_case, "--case", case_path], expect=1)
    results.append(check("underivable contract field blocks validate",
                         v1.get("valid") is False and "mask_ratio" in (v1.get("unanswered") or []),
                         json.dumps(v1.get("unanswered"), ensure_ascii=False)))
    run(["finalize", out_case, "--answer", "mask_ratio=15% of WordPiece tokens"], expect=0)
    v2 = run(["validate", out_case, "--case", case_path], expect=0)
    results.append(check("answered field + derived field -> validate passes",
                         v2.get("valid") is True, json.dumps(v2.get("unanswered"), ensure_ascii=False)))

    # ---- 7. broken input -------------------------------------------------
    not_pdf = os.path.join(work, "broken.pdf")
    open(not_pdf, "wb").write(b"this is not a pdf\n")
    out_bad = os.path.join(work, "bad")
    proc = subprocess.run([PY, CLI, "parse", not_pdf, "-o", out_bad], capture_output=True, text=True)
    wrote = os.path.exists(os.path.join(out_bad, "result.json"))
    results.append(check("broken file -> exit 2 and a result.json that says failed",
                         proc.returncode == 2 and wrote, f"exit {proc.returncode}, result.json {wrote}"))

    # ---- 8. optional A/B on real papers ---------------------------------
    if argv:
        report = bench.run(argv, oracle=False, repeats=1, out_dir=os.path.join(work, "bench"))
        rows = [r for r in report["papers"] if "error" not in r]
        results.append(check("A/B runs on the supplied papers", len(rows) == len(argv),
                             f"{len(rows)}/{len(argv)}"))
        for r in rows:
            results.append(check(f"{r['pdf']}: anchors on every prose block",
                                 r["skill"]["anchors"]["share"] >= 0.999,
                                 str(r["skill"]["anchors"])))

    ok = all(r["ok"] for r in results)
    print(json.dumps({"ok": ok, "passed": sum(1 for r in results if r["ok"]),
                      "total": len(results), "results": results}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
