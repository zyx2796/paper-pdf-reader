---
name: paper-pdf-reader
description: Layout-aware scientific PDF reader. Use whenever a task needs an academic PDF parsed or read with evidence — multi-column reading order, booktabs/merged tables, section hierarchy, formulas and super/subscripts, footnotes, references, scanned pages — or an answer that must be traceable to a page and a bbox. Deterministic, no model calls for parsing.
---

# 文献文档解析（layout-aware, evidence-anchored）

Reads a scientific PDF into structured text where **every paragraph can be pointed
back at a page and a box**, and where the parts it could not read are named instead
of filled in.

Four properties, each with the mechanism that produces it:

| property | mechanism |
|---|---|
| **提得全** completeness | span-level extraction; headers/footers re-tagged by cross-page repetition (not deleted); character accounting against the file with figure-internal text subtracted and reported separately |
| **排得对** reading order | x-occupancy gutter detection with a band fallback for short pages; a column gap inside one line is split before columns are decided; full-width elements cut into bands; `(band, column, baseline, x)` ordering |
| **拆得清** structure | section levels from numbering + size + TOC; three table strategies (ruled → whitespace → booktabs rules+whitespace) with explicit rejection reasons; formulas as regions with superscript recovery and a crop |
| **核得回** traceability | `pN-bM` anchor on every block; `verify --page N` returns `page_mismatch` when the words are real but the page is wrong |

## Paths

```
skill     ${SKILL_DIR:-/skills/weekly-skill}
input     /input/case.json  /input/task.md  /input/*.pdf
work      /app/work
output    /app/output        (result.json is the answer; everything else is evidence)
```

## Budget

64 requests / 900 s. Parsing is local and costs **0 requests** — 15 pages in 2–4 s.
Spend the budget on reading the text, not on converting it.

## The six steps

### 1. Triage and a skeleton first (≤3 requests)

```bash
python3 "$SKILL_DIR/scripts/pdfread.py" info /input/paper.pdf
python3 "$SKILL_DIR/scripts/pdfread.py" parse /input/paper.pdf -o /app/output \
        --case /input/case.json
```

`parse` writes a complete `result.json` immediately — if the run is cut short, the
deliverable still exists with `status: partial` rather than nothing.

Read the printed summary: `status`, `pages`, `blocks`, `tables`, `chars_ratio`,
`order_warnings`. Exit code `2` means the file could not be opened; `result.json`
then says `failed` with `error.stage: open`.

### 2. Look at the pages that need looking at (≤2 requests)

```bash
python3 -c "import json;q=json.load(open('/app/output/quality.json'));\
print(q['flagged_pages'], q['flag_counts'])"
```

`flags/page_N.png` exists for exactly those pages. `no_text` means a scan without a
text layer: set `PDFLENS_OCR_CMD` (see `references/failure_modes.md`) or say in the
answer that the page could not be read.

### 3. Read by section, not by document (≤12 requests)

```bash
python3 "$SKILL_DIR/scripts/pdfread.py" find /app/output --query "mask ratio 15%" --top-k 5
python3 "$SKILL_DIR/scripts/pdfread.py" find /app/output --query "Table 3 ablation" --role table
```

The reading view is `/app/output/document.md`; each paragraph starts with its
anchor, e.g. `` `[p3-b07]` ``. Do not paste the whole file into the context — search,
then read the section you need.

### 4. Answer with evidence (≤15 requests)

Write `/app/work/answers.json`:

```json
{"mask_ratio": {"value": "15% of WordPiece tokens",
                "evidence": [{"page": 4, "block": "p4-b10", "quote": "mask 15% of all WordPiece tokens"}]}}
```

`quote` must be copied from the page text, digits and units included. Anything the
paper does not report goes in `not_reported`; a contradiction inside the paper goes
in `conflicts`.

### 5. Verify before you quote (≤10 requests)

```bash
python3 "$SKILL_DIR/scripts/pdfread.py" verify /app/output \
        --quote "mask 15% of all WordPiece tokens" --page 4
```

`verbatim` → cite it. `near_match` → the words differ; fix the quote.
`page_mismatch` → the quote is real but on another page; `suggested_block` says
where. `not_found` → do not cite it; the claim is not in the text.

### 6. Close the run (≤4 requests)

```bash
python3 "$SKILL_DIR/scripts/pdfread.py" finalize /app/output \
  --answer mask_ratio="15% of WordPiece tokens" \
  --evidence mask_ratio="[p4-b10]"

python3 "$SKILL_DIR/scripts/pdfread.py" validate /app/output --case /input/case.json
```

`validate` exits `1` while a contract field is still `requires_reading`, an artifact
path does not exist, or a `TODO` is left. A run that fails `validate` is not done,
whatever its own status says.

## Rules that are not negotiable

1. **Never invent page numbers, numbers, table cells or formula content.** If the
   text is not in `blocks.jsonl`, it is not in the paper as far as the answer goes.
2. **`not_reported` is a valid answer.** An empty field beats a guessed one.
3. **A warning is part of the answer.** If `quality.json` flags the page you are
   quoting, say so next to the quote.
4. **One block, one claim.** Two claims from one paragraph need one anchor each, or
   the second one is unverified.
5. **Do not re-typeset.** The output is evidence plus a reading view, not a
   reproduction of the layout.

## Commands

```
info     paper.pdf                     triage: text layer, scan, columns, pages
parse    paper.pdf -o out [--case c] [--pages 1-5,8] [--max-pages N]
find     out --query "…" [--top-k 8] [--role body|table|heading|caption]
verify   out --quote "…" [--page N]     quoted evidence, page-exact
finalize out --answer f=v --evidence f="[pN-bM]"
validate out --case case.json          contract + artifacts + placeholders
selfcheck out                          the nine QA checks, condensed
```

`scripts/benchmark_compare.py` → A/B against the raw text layer.
`scripts/selftest.py` → 14 checks on self-built fixtures (3 adversarial), 18 with papers.

## Files

```
SKILL.md                    this file
README.md                   what it does, measured behaviour, how to reuse it
references/method.md        the algorithm, step by step, with the failure each step prevents
references/failure_modes.md 14 failure modes: signal, cause, action
references/benchmark_results.md  A/B numbers and how to reproduce them
references/result_schema.md result.json / blocks.jsonl / quality.json contract
scripts/pdfread.py          CLI
scripts/benchmark_compare.py A/B harness (skill vs get_text)
scripts/selftest.py         regression + adversarial suite
scripts/pdflens/            extract, layout, structure, tables, formulas, figures, quality, ocr
bench/bench.md, bench.json  the recorded run of the A/B harness
examples/                   one runnable case + a sample output
requirements.txt            pymupdf (the only hard dependency)
```
