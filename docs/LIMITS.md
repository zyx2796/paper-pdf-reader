# Limits — what this skill will not do, and what it does instead

These are observed behaviours, not disclaimers. Each entry says what the output
looks like when the limit is hit, so a reviewer can tell a limit from a bug.

## Text

* **A scan without OCR has no text.** The page is triaged `scanned`, a 300 dpi PNG
  is written to `ocr/`, `result.json.uncertainty` gets one entry per page, and
  `document.md` shows the image. It never fills the page with guessed words.
* **A glyph without a Unicode mapping** becomes `U+FFFD` or is dropped by the
  producer before this skill ever sees it. Those characters are counted and
  located (`qa_report.unicode.samples`); they are not silently removed.
* **Ligatures and typographic quotes are preserved as printed** (`ﬁ`, `“ ”`).
  Searching for `fine-tuning` will not match `ﬁne-tuning`; `verify` normalises
  NFKC before comparing, so the check still works.
* **Rotated text** (90°/270° tables, margin stamps) is detected per line and
  excluded from the flow instead of being mixed in.

## Reading order

* Two columns are handled robustly; three columns work when gutters are ≥5 pt and
  reach <12% coverage. A layout where one column is a narrow sidebar carrying 40%
  of the text can be mis-split; `qa_report.order.warnings` shows it.
* A block that genuinely crosses a gutter but is *not* wider than 1.25 columns is
  reported as `block_crosses_gutter` and left in place — reported, not "fixed" by
  guessing.
* Text inside a figure (axis labels) is excluded from the flow and reported as
  `chars_inside_figure_regions`. It is not part of the prose and not part of the
  reading order.

## Tables

* A table with neither rules nor whitespace gaps (dense numeric block set in a
  monospaced grid with no separation) cannot be segmented. The candidate is
  rejected with a reason and the words stay in the body flow — readable, just not
  tabular.
* Merged cells are only recovered where the PDF carries real cell rectangles.
  With the rule+whitespace rebuild, `rowspan/colspan` are absent and the HTML says
  so via `method: h_rules_whitespace`.
* A table whose header spans multiple text lines may come out with the header
  split across rows; the grid is still complete, the header semantics are not.
* Cross-page stitching is conservative: it requires matching column counts and the
  geometric signature of a continuation. A table that changes column count between
  pages stays two tables.

## Formulas

* A printed fraction, matrix or multi-line derivation is **not** converted to
  LaTeX. It keeps its printed line breaks (separator `⏎`) plus a best-effort
  linear form, and a crop is rendered.
* Superscript/subscript detection relies on baseline offset and font size. A
  producer that draws `x^2` with the same size and baseline yields `x2` in the
  raw text — visible, not correct. The linear form will then be wrong too, which
  is why `confidence` is `low` whenever the region spans several lines.
* Inline math inside a paragraph is left verbatim in the paragraph; superscript
  runs are additionally listed in `formulas.json.inline_math`.

## Scans and OCR

* OCR engines make mistakes. OCR text is tagged `source: ocr`, gets
  `confidence` from the engine when the engine reports per-word confidence, and
  carries `notes: ["ocr_text_no_glyph_geometry"]` because pixel word boxes are not
  PDF points.
* Numbers read from a scan should be treated as low-confidence: re-check them on
  the rendered page image.
* Handwriting and non-Latin scripts depend entirely on the configured backend and
  language (`--ocr-lang`).

## Inputs

* Password-protected PDFs are refused unless the user password is empty.
* Corrupt files: the library's repair is attempted; if the file cannot be opened,
  the run fails with the reason and no artifacts pretend otherwise.
* Very large files: `--max-pages` caps the run and the cap is recorded
  (`page_cap_applied`) — a partial parse that says it is partial.

## Not attempted

* Understanding science: no claim extraction, no result interpretation, no
  cross-paper comparison of numbers. The rubric for this topic says figures and
  formulas are recognised as structural elements, not interpreted, and that is
  what the code does.
* Re-typesetting, translation, DOCX/LaTeX export.
* Vector-only figures with no raster and no bounding box are still cropped by
  clustering drawing paths, but a figure drawn as a single path spanning the page
  may be cropped too generously.

## How to tell a limit from a bug

1. `qa_report.checks` — a failing check with a metric means the pipeline saw the
   problem.
2. `result.json.uncertainty` — anything the run could not resolve.
3. `run.log` — per page: columns, block/table/figure counts, and every rejected
   table candidate with its reason.
4. `raw/pages/pNNN.txt` — the line-level ground truth. If the text is right here
   and wrong in `document.md`, the bug is in layout/ordering, not extraction.
