# Method

What the parser actually does, in the order it does it. Every step names the
failure it exists to prevent, because that is the only reason to have it.

## 1. Lines, not characters

`page.get_text("dict")` gives spans with font, size, weight, origin and a
direction. A span record keeps the vertical offset from its line baseline
(`dy`), which is what superscripts and subscripts are recovered from later.

Two corrections happen at this level:

* **Span order.** Some producers emit the spans of one visual line out of x
  order ("Transformers. from" instead of "from Transformers."). Spans are sorted
  by x before joining.
* **Column gap inside one line.** Two columns that share baselines arrive as one
  line: left text then right text with a 30–70 pt hole between them. Joined, the
  gutter disappears and the page looks single-column. A gap wider than four
  average characters (and at least 12 pt) splits the line, so the gutter survives
  to the next step.

## 2. Columns: two rules, one of them for short pages

Occupancy over x is sampled every 6 pt down the body region. A strip qualifies as
a gutter when it is empty for a continuous run of at least half the page height
**and** either

* is covered by ≤12% of sampled rows, or
* was found by the fallback below.

The 12% rule handles ordinary papers. A full-width title crosses the gutter, so on
a page with only 20 sampled rows it alone is 14% and the real two-column layout is
missed — that is not hypothetical, it is what the oracle fixture in
`scripts/benchmark_compare.py` exposed. When the first pass returns a single
column, a second pass looks for the widest band that **no line crosses**
(tolerating up to 15% of lines, which a title accounts for), requires both sides to
carry ≥4 long lines and ≥15% of the characters each, and splits there.

A slice that carries only characters and no long line is not a column: that is a
figure legend ("3x3, 64", "x3") sitting in the margin.

## 3. Bands and reading order

Full-width elements (title, abstract, wide tables and figures) are cut out first;
the rest of the page is ordered by `(band, column, baseline, x)`. Within a column,
lines are grouped by quantised baseline so that fragments of one visual line
(`"1"` + `"Introduction"`) do not become two blocks, and a block is broken at a
style change, an indent, a bullet, or a sentence end followed by a capital.

Fragment merging is bounded on purpose: two lines on the same baseline are joined
only if they are horizontally adjacent in the same column, otherwise a two-column
page would be stitched back together at exactly this step.

## 4. Blocks, sections, references

A block is a run of lines with the same size, weight and column, broken by the
rules above. Sections come from three signals — numbering (`3.2.1`), size, and a
table of contents if the PDF has one — and an orphan number block (`"3"`) is
re-attached to the heading that follows it.

Page-1 front matter is handled separately: the largest-font block is the title,
anything printed **above** it is a licence banner (kept, with its bbox, but out of
the prose flow), and stop conditions differ for papers with and without an
`Abstract` heading. Without that distinction, a paper with no abstract heading has
its whole first page reclassified as authors.

References are split at the numbering when the bibliography is numbered, and at
paragraph gaps when it is not — the two cases need different splitters, and using
one for the other produces either one giant entry or one entry per line.

## 5. Tables: three attempts, in order of evidence

| attempt | evidence used | when it wins |
|---|---|---|
| `find_tables:lines` | drawn cell borders | ruled tables |
| `find_tables:text` | whitespace alignment | borderless tables with regular columns |
| `h_rules_whitespace` | horizontal rules + whitespace | booktabs (three rules, no vertical lines) |

The booktabs case is the one that matters in science papers: PyMuPDF's line
strategy finds nothing (no vertical lines), and the whitespace strategy returns the
whole text column as one grid. The reconstruction takes the row extent from the
rules, the column boundaries from strips that no word covers, and the row content
from word boxes.

Every grid then passes through `plausible_table`, which rejects the shapes that are
not tables: a grid covering half the page, prose cells, sentence-like cells,
alternating empty rows, words cut across a cell boundary, grids inside a figure
region. Each rejection is recorded with its reason in `rejected_tables`, so a
missing table is visible rather than absent.

## 6. Formulas and figures

Display equations are found as **regions**, not blocks: a seed block with high math
score (or an `(N)` tag) grows to swallow the numerator, denominator, radical and
the tag that belong to the same equation. Superscripts and subscripts are
linearised from span origin offsets (`x^{2}`, `h_{t}`), the printed line breaks are
kept as `⏎`, and a PNG crop is written for visual checking. A region is rejected if
it is mostly function words — a sentence containing symbols is not an equation.

Figures come from image blocks plus dense vector clusters, merged when they belong
to one panel group, and rendered at 170 dpi. Text printed inside a figure region is
tagged `figure_label` and kept out of the prose: axis ticks are not sentences.

## 7. Furniture

A header or footer is a line that repeats on at least a quarter of the pages
(normalised: digits → `#`) and sits within the top or bottom 8% of the page.
Those lines are re-tagged `furniture`, not deleted: they stay in `blocks.jsonl`
with their bbox, are excluded from the prose flow, and are excluded from the
character-accounting budget so the completeness number means something.

## 8. Anchors and verification

Every block gets `pN-bM` from its page and its position in reading order, and that
string is what the reading view prints next to the text. `verify --page N` then
answers the question an answer actually stands on: *does page N say this?* — not
"does this string appear somewhere in the file". A wrong page returns
`page_mismatch` with the block that does contain the quote.

## 9. What the QA stage refuses to hide

Nine checks run on every parse, and the run's status is `partial` if any of them
fails or if two independent ones warn. They cover: character accounting against
the file (with figure-internal text subtracted, not ignored), reading-order
warnings, duplicate blocks, table coverage of printed `Table N` captions, anchor
presence, unreadable glyph rate, and the share of prose that came from OCR.

`quality.json` is the per-page projection of the same information: flags
(`no_text`, `unreadable_glyphs`, `table_caption_only`, `figure_labels`,
`order_warning`, `three_columns`) and a 150 dpi PNG of exactly the flagged pages,
so a reviewer with 15 pages and no time knows where to look.
