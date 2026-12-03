# Method

Every stage below exists because of one concrete failure mode observed on real
papers. Thresholds are the defaults in the code; each can be changed per corpus.

## 0. Data model

```
Page   {page, size, columns[], gutters[], bands[], blocks[], stats}
Block  {id, page, bbox, role, text, lines[], col, band, order, size, bold, notes[], confidence}
Line   {text, bbox, size, font, bold, italic, dir, spans[]}
Span   {text, bbox, size, font, italic, bold, sup, origin_y, dy}
```

`dy` is the span's baseline offset from the line's dominant baseline. It is the
only signal that survives when a PDF has no math fonts, and it is what
superscript/subscript recovery and formula regions are built on.

Roles: `title`, `authors`, `affiliation`, `contact`, `heading`, `body`,
`caption`, `footnote`, `table`, `figure`, `formula`, `formula_part`,
`figure_label`, `reference`, `furniture`.

## 1. Triage

Per page: printable characters, line count, replacement/private-use characters,
image coverage. `digital` if ≥60 characters; `scanned` if <60 characters and image
coverage >40%; `scanned_partial` if few characters *and* mostly image (a text
layer over a scan). Only `digital` pages go through layout analysis.

## 2. Span extraction

`page.get_text("dict")`. Two repairs happen here:

* **span order** — when the x positions of a line's spans are not monotonic, they
  are sorted by x. Some producers emit the article's tail before its head
  ("Encoder Representations *Transformers. from*").
* **bold** — a line counts as bold only when >60% of its characters are bold. Using
  "any span bold" turns every citation-heavy line into a heading candidate.

## 3. Running headers and footers

Candidates are lines inside the top/bottom 9.5% of the page. A candidate is
`furniture` when its digit-normalised text repeats on ≥30% of pages, or when it is
a bare page number (`12`, `xiv`). They are re-tagged, kept in `blocks.jsonl`, and
listed in `metadata.json` — a reviewer can always confirm what was excluded.

## 4. Columns

Over the body height (2–98% percentile of line extents) the page is sampled every
6 pt; for each x bin we record how many sampled rows have text. A **gutter** is a
≥5 pt run with <12% coverage inside the 13–87% x-range. The 12% allowance is what
lets a title, a wide float or a banner cross the gutter without destroying it.

Column slices holding <6% of the page's characters are merged back, then a support
check runs: each remaining column must hold text that is fully inside it.

## 5. Bands and reading order

A block is **full width** when it is ≥1.25× the widest column *and* crosses a
gutter with >1.5 pt of margin on both sides. Full-width blocks cut the page into
horizontal bands. Sort key:

```
(band asc, column asc, baseline bucket asc, x asc)
```

The baseline bucket (2 pt) makes fragments of one visual line sort together even
when their y differs by 0.4 pt.

**Front matter** (`flow_top`): the first y where ≥8 consecutive sampled rows have
text in ≥2 columns. Everything above it is laid out across the page even in a
two-column paper — an author row with four names on one baseline — so those blocks
get column `-1` and sort by y only. Without this, "Jacob Devlin" reads before the
title and "Kenton Lee" lands in the other column.

## 6. Paragraph assembly

Blocks are maximal runs of lines in one column that are not separated by:

| Split when | Why |
|---|---|
| column change | different text flow |
| baseline gap > 0.95 line height | paragraph spacing |
| size change > 0.6 pt | style boundary (heading / caption) |
| previous block is heading-like, or this line is | headings are their own block |
| bullet/numbered list marker starts the line | list item |
| indent > 0.75 × size **and** previous line reached the column's right text edge | first line of a paragraph |
| previous line ends in `.!?:` on a full line and this one starts uppercase/CJK | new sentence-paragraph |
| line starts above the previous line's bottom − 0.6 line height | out-of-order fragment |

"Full line" is measured against the column's own right text edge (95th percentile
of x1 in that column), not the page edge — a justified column rarely touches it.

Joining: hyphen at line end → drop it (`representa-` + `tion`), except when the
left token is a known compound prefix (`self`, `non`, `pre`, `multi`, …) or the
right fragment is itself hyphenated with a capital (`to-German`). CJK joins
without a space. Every join decision is recorded in `block.notes`.

## 7. Structure

Heading if any of: known section word (`abstract`, `introduction`, `references`,
…); number pattern `3`, `3.2`, `III.`, `A.1` **and** (bigger than body, bold-short,
or all caps); bigger than body×1.08 with a clean ending; all-caps bold short line.
Level = numbering depth, else size class. The embedded TOC, when present, overrides
the level only.

Two repairs run before this:

* **orphan numbers** — a block that is exactly `3` followed immediately by a
  same-page block starting with a capital is joined into `3 Model` (PDF producers
  love to set the number as its own text object).
* **split titles** — a big-font line ending on `of/for/and/the/“/…` is joined with
  the next big-font block at the same size. Otherwise a three-line appendix title
  becomes three chapters.

Captions are matched by `^(Figure|Fig.|Table|Algorithm|Scheme|Chart)\s*([0-9]+|IVX)`.
Footnotes are small-font blocks in the lower half starting with a marker. On a page
whose figure area exceeds 35%, big text is demoted to `figure_label` (axis and
panel titles, not chapters).

## 8. Tables

Three finders, in order, each validated by the same gate:

1. **line grid** — the library's table finder with `strategy="lines"`;
2. **whitespace** — `strategy="text"`, then prose rows removed if the candidate
   covers the page;
3. **horizontal rules + whitespace** — for booktabs tables (top/mid/bottom rule
   only). Rules give the vertical extent and the row band; columns come from
   vertical strips of the band that no word covers; every visual row of words
   becomes one grid row. This is the path that recovers a GLUE-style results
   table that both other finders miss.

Gate (any failure rejects the candidate, and the rejection reason is logged in
`run.log` and `qa`): ≥2 rows × ≥2 columns; ≥30% filled; ≥4 filled cells; median
cell length > 2; not >50% of the page; not >35% overlapped by a figure region.

Merged cells are recovered from repeated cell rectangles (`rowspan`/`colspan`
in the HTML). A table continuing on the next page is stitched when column counts
match, the previous table ends low and the next starts high; both pages are kept
in `continued_on_pages`.

## 9. Formulas

Seeds: blocks with a math score ≥0.55 (math fonts, operator density, italics) or
an `(N)` tag. Seeds grow to neighbours within 18 pt of vertical gap and 30 pt of
horizontal overlap, which assembles numerator + denominator + radical + tag into
one region. Everything printed inside the region belongs to the equation.

Output keeps the printed line structure (`a ⏎ b ⏎ (1)`) and adds a linear form
built from `dy` offsets (`x^{2}`, `d_{model}`). A crop is rendered so the shape
can be checked. Confidence is `high` only for a single-line equation with a
number; a fraction is always at most `medium`, and that is deliberate.

## 10. Self-check

| check | passes when | why it is checked |
|---|---|---|
| `text_completeness` | emitted alphanumerics / prose budget ∈ [0.97, 1.06] | catches silently dropped lines |
| `page_coverage` | every page produced ≥1 block | catches a page that fell out |
| `unreadable_glyphs` | 0, else located | catches broken ToUnicode |
| `reading_order` | 0 gutter crossings, no column back-jump | catches interleaved columns |
| `duplicate_text` | no long duplicate block | catches double emission |
| `section_hierarchy` | ≥3 headings or ≥1 numbered | catches a flat document |
| `table_grid` | worst region→cell coverage ≥0.85 | catches lost cells |
| `formula_fidelity` | ≥1 numbered formula if any formulas | catches fragmented equations |
| `evidence_locators` | ≥99.9% blocks have an in-page bbox | catches blocks without a home |

Two or more `fail` or three or more `warn` → `partial`. The status is copied into
`result.json`, never upgraded by hand.

## Tuning for a new corpus

* narrow gutters (two dense columns) → `layout.detect_columns` `empty_threshold`
  0.12 → 0.18;
* thin-body journals with heavy headers → `extract.detect_furniture` band 9.5% →
  12%;
* CJK documents → `extract.build_blocks` indent rule is size-relative and works,
  but check `util.join_text` (CJK joins without a space);
* tables with many merged cells → prefer the line-grid finder and raise
  `tables.plausible_table` `min fill` to 0.45.
