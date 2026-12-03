# paper-pdf-reader — 科研 PDF 精读与取证解析

A Skill an agent can load to read a scientific PDF the way a careful reader does:
in the original reading order, with the structure intact, and with a page number
attached to every paragraph it produces.

Two claims are central, and both are checkable inside the output directory:

1. **Nothing is invented.** Characters are copied, never rewritten. Anything the
   parser could not read (a glyph without a Unicode map, a page with no text
   layer) is reported as unreadable *with its location*, not filled in.
2. **Every result points home.** Each block carries `page` (1-based), `bbox`
   (PDF points), `reading_order` and `method`. `evidence.jsonl` is one row per
   block; `find` / `verify` answer "where does this string appear".

## What it does

| Capability | What you get | Where |
|---|---|---|
| Text extraction, verbatim | paragraph text + per-line text with bbox | `blocks.jsonl`, `raw/pages/pNNN.txt` |
| Reading order | 1/2/3-column detection, full-width bands, front-matter handling | `blocks.jsonl.order`, `document.md` |
| Running header/footer removal | re-tagged as `furniture`, still listed with bbox | `blocks.jsonl`, `metadata.json` |
| Section hierarchy | numbered/un-numbered headings, levels, parent links, TOC cross-check | `sections.json` |
| Tables | grid + Markdown + HTML with rowspan/colspan + per-cell bbox | `tables.json`, `tables/*.md|.html` |
| Cross-page tables | continuation stitched, pages recorded | `tables.json.continued_on_pages` |
| Formulas | region, printed line structure, `^{}/_{}` linear form, equation number, PNG crop | `formulas.json`, `formulas/*.png` |
| Figures | region, caption link, 170 dpi crop | `figures.json`, `figures/*.png` |
| References | entry-level split (numbered **and** author-year styles), year | `sections.json`, `result.json` |
| Scanned pages | triage, 300 dpi page image, OCR backend ladder, honest "unavailable" | `ocr/`, `result.json.uncertainty` |
| Self-check | 9 checks with metrics: completeness, order, structure, grid, evidence | `qa/qa_report.json` |

## Install

```bash
python -m pip install -r requirements.txt      # pymupdf (PyMuPDF) only
```

Optional, detected at run time and recorded when used:

* `pytesseract` + `tesseract` binary, or a `tesseract` on PATH — for scanned pages;
* `PDFLENS_OCR_CMD` — an operator-supplied OCR command template, e.g.
  `PDFLENS_OCR_CMD="myocr --image {image} --lang {lang} --out {out}"`.
  This is the hook for a platform's own OCR tool. `{image}` is a 300 dpi PNG.

Nothing else is required: `find`, `verify` and `selfcheck` run on the standard
library alone.

## Run

```bash
python scripts/pdfread.py info  paper.pdf
python scripts/pdfread.py parse paper.pdf -o out --case case.json
python scripts/pdfread.py find  out --query "dropout rate"
python scripts/pdfread.py verify out --quote "we use a dropout rate of 0.1"
python scripts/pdfread.py finalize out --answer hypothesis="..." --evidence hypothesis="[p4 bbox ...]"
python scripts/pdfread.py selfcheck out
```

`parse` prints a JSON summary; the exit code is 0 for `success`/`partial`
(`partial` is a real outcome, not an error) and non-zero when the file cannot be
read at all.

## Output directory

```
out/
  result.json          status, counts, contract fields, uncertainty, artifacts
  document.md          reading view: [pN] per paragraph, tables, figure crops
  blocks.jsonl         one row per block: page, bbox, role, order, text
  evidence.jsonl       one row per block: locator + method + confidence
  sections.json        heading tree + section content ranges
  metadata.json        title/authors/abstract, text profile, triage, TOC
  tables.json          grids, spans, method, cross-page stitching
  tables/table-NN.*    Markdown + HTML per table
  formulas.json        raw (printed line breaks), linear, number, confidence
  formulas/*.png       crop per equation
  figures.json         regions, caption links, crops
  figures/*.png        crop per figure
  raw/pages.jsonl      line-level truth per page (bbox, size, font, weight)
  raw/pages/pNNN.txt   plain text per page, original line order
  qa/qa_report.json    the self-check, per check with metric and detail
  run.log              what the run did, page by page
```

## Method in one page

Full detail in [`docs/METHOD.md`](docs/METHOD.md). The pipeline is:

1. **Triage** — characters, images, unreadable glyphs per page → `digital`,
   `scanned`, `mixed`.
2. **Span extraction** — PyMuPDF `dict` mode: font, size, weight, origin and the
   vertical offset from the line baseline for every fragment. Spans of one visual
   line are re-sorted by x (producers do emit them unordered).
3. **Furniture** — text in the top/bottom 9.5% that repeats across ≥30% of pages,
   plus bare page numbers, is re-tagged (never deleted).
4. **Columns** — x-occupancy over the body height; a gutter is a ≥5 pt strip with
   <12% coverage. Columns that would hold <6% of the page's characters are merged
   back.
5. **Bands** — any block crossing a gutter cuts the page horizontally. Order =
   band → column → baseline → x. Front matter above the column flow gets column
   `-1` so an author row laid across both columns reads as one line, not two.
6. **Paragraphs** — split on column change, baseline jump, style change, bullet,
   first-line indent against the block's own left edge, and a sentence end on a
   line that reaches the column's right text edge. Hyphen joins keep the hyphen
   for compounds (`self-`, `non-`, `English-to-German`), drop it for line breaks.
7. **Structure** — heading = size ≥ body×1.08, or bold short line, or known
   section word, cross-checked with the embedded TOC. Section numbers printed on
   their own line are re-joined; a title split over three lines is re-joined.
8. **Tables** — line-grid finder → whitespace finder → **horizontal-rule +
   whitespace rebuild** (booktabs tables have rules but no grid). Every candidate
   passes a plausibility gate: ≥2×2, fill ≥30%, median cell length > 2, not
   covering half the page, not sitting inside a figure region.
9. **Formulas** — math-font/italic/operator scoring, regions grown by proximity,
   printed line breaks kept (`⏎`), `^{}`/`_{}` from span baseline offsets,
   equation number from the `(N)` tag, plus a crop.
10. **QA** — characters emitted vs characters in the file (figure-region text
    excluded and reported separately), gutter crossings, duplicate blocks, grid
    coverage, evidence share.

## Measured behaviour (reproducible)

`python scripts/selftest.py attention.pdf bert.pdf resnet.pdf scanned_demo.pdf`
re-runs the sample documents and prints the table below. Numbers are from this
repository's own run, not from the platform.

| sample | pages | modality | blocks | headings | tables | formulas | refs | order warn | completeness |
|---|---|---|---|---|---|---|---|---|---|
| attention.pdf (single column, wide) | 15 | digital | 158 | 11 | 4 | 6 | 40 | 0 | 0.988 |
| bert.pdf (two column, booktabs) | 16 | digital | 375 | 14 | 5 | 1 | 77 | 1 | 1.005 |
| resnet.pdf (two column, 13 tables) | 12 | digital | 290 | 15 | 13 | 0 | 50 | 0 | 1.002 |
| scanned_demo.pdf (raster only) | 2 | scanned | 0 | 0 | 0 | 0 | 0 | 0 | n/a |

The exact commands, the full run output and the manual checks behind these rows are
in [`docs/VALIDATION.md`](docs/VALIDATION.md).

What those numbers do and do not mean:

* `completeness` slightly above 1.0 happens when table text is both in the cell
  grid and in the Markdown render; the denominator is prose characters only.
* `bert.pdf` keeps one reported gutter crossing (p15, appendix table region) and
  still ends `success`: a single warning is treated as a property of the input,
  two independent ones downgrade the run to `partial`. The crossing is listed by
  block id and rectangle in `qa_report.order.warnings`, not hidden.
* `resnet.pdf` ends `partial` on purpose: its Type1 fonts leave 48 characters
  without a Unicode mapping (0.105% of the text) and one table header row is
  printed twice. Both are located and reported; neither is silently repaired.
* the scanned sample has no text layer and no OCR backend in this environment, so
  its output is the page images plus an explicit `ocr: unavailable` entry. With a
  backend configured, the same pages go through `ocr/` and become blocks with
  `confidence` and `source: ocr`.

## Limits

See [`docs/LIMITS.md`](docs/LIMITS.md). The short version:

* text is read from the **text layer**; a scan without OCR yields images, not text;
* a formula printed as a 2-D layout is kept with its printed line breaks, not
  converted to LaTeX; the linear form is best-effort and labelled as such;
* merged table cells are recovered when the PDF carries a real grid, otherwise the
  HTML is approximate and says so;
* vertical writing, right-to-left scripts and vertical+Kai layouts are detected
  as rotated and skipped rather than misread;
* presentation slides, forms and vector-only figures are outside the target;
* PDFs that need a password are refused, with the reason recorded.

## Reuse

* The package is importable: `from pdflens import pipeline; pipeline.run(pdf, out)`.
* Thresholds are arguments/constants at the top of each module, not magic numbers
  buried in the code; `layout.detect_columns`, `tables.plausible_table` and
  `quality.build_report` are the three places to tune for a new corpus.
* `blocks.jsonl` + `evidence.jsonl` are a stable interface: any downstream tool
  (summariser, QA, table QA, benchmark) can consume them without re-parsing.
* The `docs/` method and limits pages are written so a new maintainer can decide
  whether a change is a bug fix or a policy change.

## Repository

Public repository: **<https://github.com/zyx2796/paper-pdf-reader>**

The submission root also carries `GITHUB_URL.txt` with the same link on its first
line, as the task requires. The repository is public, so the work can be read
without signing in, with `SKILL.md` at its root.
