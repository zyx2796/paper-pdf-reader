---
name: paper-pdf-reader
description: >
  Grounded scientific-PDF reading for agents: turn a paper into structured text,
  sections, tables, formulas and figure crops in which every paragraph carries its
  page number and bounding box, then answer questions and quote evidence from it.
  Use when a task supplies a PDF (paper, preprint, scan) and asks for 文献解析/精读/
  全文提取/章节结构/表格提取/公式对照/双栏顺序/扫描件识别/回答问题并给出依据/引用核对,
  or when you must cite a page of a PDF. Also use before summarising or comparing
  papers, so the summary is built on page-anchored text instead of a guess.
---

# paper-pdf-reader

Reading a PDF with an agent fails in four predictable ways: lines from two columns
get interleaved, running headers leak into the body, tables collapse into
whitespace, and every claim loses its page number. This skill fixes those four
things and refuses to pretend about the rest.

Its contract with you is short:

* **text is verbatim** — characters are never rewritten or "corrected";
* **order is geometric** — columns are detected, full-width elements cut bands;
* **structure is explicit** — headings carry levels, tables carry grids, formulas
  carry numbers;
* **every block points home** — page (1-based) + bbox in PDF points + reading order.

## When to use

* the input is a PDF and the task needs its content: full text, a section, a table,
  a formula, a figure, a reference list;
* the task asks a question whose answer must be justified from the document;
* the task asks you to check whether a quote/citation really appears in the paper;
* the PDF is a scan or has a broken text layer and OCR has to be handled explicitly.

Do **not** use it for EPUB/HTML/DOCX, and do not use it to re-typeset a paper.

## Quick start

```bash
# 0. one-time dependency (the only hard one)
python3 -m pip install -r requirements.txt          # pymupdf; use `python` on Windows

# 1. triage: is there a text layer? is it a scan? how many columns?
python3 scripts/pdfread.py info INPUT.pdf

# 2. parse -> artifacts (add --case when the case ships a contract)
python3 scripts/pdfread.py parse INPUT.pdf -o out --case /input/case.json

# 3. grounded lookup while you write the answer
python3 scripts/pdfread.py find   out --query "learning rate warmup"
python3 scripts/pdfread.py verify out --quote "exactly the words you intend to cite"

# 4. self-check before you claim success
python3 scripts/pdfread.py selfcheck out
```

`parse` prints a one-screen JSON summary (status, counts, ratios). Read
`out/qa/qa_report.json` before you trust the numbers in your answer.

## Inside an execution container

The platform hands you `/input/case.json` and `/input/task.md`, the material at
`/input/<file>.pdf`, and expects real output under `/app/output`. Then:

```bash
python3 scripts/pdfread.py parse /input/<file>.pdf -o /app/output --case /input/case.json
# ... answer the contract fields, then:
python3 scripts/pdfread.py finalize /app/output --answer FIELD="..." --evidence FIELD="[pN bbox ...]"
python3 scripts/pdfread.py selfcheck /app/output
```

`/app/output` then holds `result.json` (with `case_id` and every declared contract
field), `document.md`, `blocks.jsonl`, `evidence.jsonl`, the structured extras and
`qa/`. Keep scratch work in `/app/work`; nothing in this skill writes outside the
output directory except the optional OCR PNGs, which go to `<out>/ocr/`.

If `import pymupdf` fails: `python3 -m pip install "pymupdf>=1.23,<2"`. If it still
fails, do not fake the parse — write `result.json` with
`{"status": "failed", "error": {"stage": "dependency", "reason": "..."}}`, keep the
rendered/raw material you do have, and say so in the reply.

## Workflow A — parse a document

1. `info` first. If `totals.scanned_like > 0`, expect OCR pages and read
   `out/metadata.json → scanned_pages`.
2. `parse`. Defaults are safe: all pages, 170 dpi figure crops, no OCR backend.
3. Read, in this order:
   * `out/result.json` — status, counts, contract fields, uncertainty;
   * `out/document.md` — the reading view, `[pN]` before every paragraph;
   * `out/qa/qa_report.json` — the self-check, per check;
   * `out/tables.json`, `out/formulas.json`, `out/figures.json` — structured extras.
4. If a check fails, fix the *reading*, not the report: see "When it goes wrong".

Large files: `--max-pages N` keeps a run inside a time budget. It is recorded as
`page_cap_applied` in the result, never hidden.

## Workflow B — answer a question and give the evidence

This is the part that matters for reading tasks. Never answer from memory of the
document; answer from a located block.

1. `find --query "<the terms of the question>"` → matches with `page`, `bbox`,
   `snippet`, `cite`.
2. Read the snippet in context in `document.md` (anchors are the block ids).
3. Re-quote the exact words you intend to use: `verify --quote "<words>"`.
   * `verbatim` → safe to quote, cite `[pN bbox …]`.
   * `near_match` → **do not** present it as a quotation; either fix the wording
     or state it as a paraphrase.
   * `not_found` → the paper does not say it, or says it on a page whose text
     could not be read. Say which one.
4. Write the answer as: `答案 → 依据（页码 + 原文）→ 边界（未报告／不确定）`.
5. Fill the case contract (below) and run `finalize`.

Answer shape that survives review:

```
Q: What learning-rate schedule was used?
A: Inverse-square-root decay after a linear warmup (Vaswani et al. style).
Evidence: p7 "increasing the learning rate linearly for the first warmup_steps
training steps, and decreasing it thereafter proportionally to the inverse square
root of the step number" [p7 bbox 107.7,641.3,505.2,675.1]
Boundary: the warmup length itself is not reported in this section.
```

## Output contract

`/input/case.json` may declare `output_contract` (also accepted:
`outputContract`, `outputs`, `required_fields`, `answer_schema`). `parse` emits one
entry per declared field in `result.json → contract`:

```json
"contract": {
  "title":      {"status": "provided", "source": "metadata.json", "value": "..."},
  "key_result": {"status": "requires_reading", "value": null,
                 "why": "...", "cite_with": ["document.md page markers", "blocks.jsonl"]}
}
```

* `provided` — the parser derived it mechanically (title, authors, sections,
  tables, formulas, references, counts, QA).
* `requires_reading` — a free-text question. **You** answer it from
  `document.md`, then record it:

```bash
python scripts/pdfread.py finalize out --answer key_result="The answer text" \
    --evidence key_result="[p6 bbox 108,120,505,180]"
```

`finalize` refuses to call a run successful while a contract field is still
`requires_reading`, and it re-checks the QA report. Whatever it says, copy that
status into your reply: a partial parse reported honestly scores; a fabricated
"complete" does not.

## Fidelity rules (do not break these)

1. Never paraphrase inside a quoted field. Quotes come from `verify verbatim`.
2. Never normalise characters in `blocks.jsonl` / `raw/` — the original bytes win
   over prettiness. `document.md` is a *view*, the JSONL is the record.
3. `[pN]` markers are page numbers of the original file, not of the print.
4. A figure crop is evidence for a picture, not for numbers inside it: if the task
   needs a value that is only printed inside a figure, say it was read from an
   image and give the crop path.
5. If `qa_report.status` is `partial`, the answer must say which check failed.

## When it goes wrong

| Symptom | Meaning | Action |
|---|---|---|
| `order_warnings > 0` | a block crosses a gutter | open `blocks.jsonl`, check that block's `page`/`bbox` against `raw/pages/pNNN.txt`; cite only blocks that read cleanly |
| `text_completeness` warn/fail | characters present in the PDF are missing from the output | read `qa_report.accounting.worst_pages`; for those pages use `raw/pages/pNNN.txt` (line-level truth) |
| `unreadable_glyphs > 0` | font has no Unicode map | never guess the character; mark the span as unreadable with its page/bbox |
| `scanned_pages` non-empty and OCR unavailable | no text layer and no backend | report `ocr: unavailable`, keep the rendered page image as the evidence, and say the text could not be read |
| `status = failed` | the file could not be opened (corrupt / password) | report the reason; do not invent content |
| table cells look merged | narrow columns with no whitespace gap | prefer `tables/<n>.html` (has rowspan/colspan) and say the grid is approximate |

Encrypted PDFs with an empty user password are opened automatically; a real
password is not something this skill can supply.

## Layout

```
SKILL.md                  this file
README.md                 method, limits, measured behaviour, reuse notes
docs/METHOD.md            algorithm: columns, bands, paragraphs, tables, formulas
docs/LIMITS.md            failure modes and what is deliberately not attempted
docs/VALIDATION.md        the runs behind the numbers in README
scripts/pdfread.py        CLI entry point (info/parse/find/verify/finalize/selfcheck)
scripts/selftest.py       re-runs the sample documents, prints one table
scripts/pdflens/          layout, order, structure, tables, formulas, figures, OCR, QA
examples/                 one runnable example + sample output (marked as example)
requirements.txt          pymupdf (only hard dependency)
```

No sample PDFs are bundled: the fixed cases come from the evaluation platform, and
`samples/` is only read by `selftest.py` when you put PDFs there yourself.
