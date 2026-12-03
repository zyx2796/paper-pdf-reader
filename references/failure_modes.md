# Failure modes

Every row is a failure the parser can hit, the signal it leaves, and what to do.
"If it is silent" is the column that matters: a failure nobody can see is worse
than an honest gap.

| # | failure | how it shows up | what to do |
|---|---|---|---|
| 1 | No text layer (scan) | `quality.json → flags: ["no_text"]`, `qa: partial`, page PNG in `flags/` | set `PDFLENS_OCR_CMD`; without a backend the page stays untranslated and says so |
| 2 | Fonts without a Unicode map | `U+FFFD` characters, `qa.unicode.samples` with page+bbox, `unreadable_glyphs` flag | read the flagged page image; the surrounding text is intact, do not guess the glyphs |
| 3 | Encrypted PDF | exit code `2`, `result.json → status: failed`, `error.stage: open` | supply an unlocked copy or the password; nothing is produced rather than an empty file |
| 4 | Not a PDF | exit code `2`, same shape as (3) | fix the input path |
| 5 | Two columns sharing baselines | would look like one column; the oracle fixture in `scripts/benchmark_compare.py` checks order accuracy = 1.0 | if order looks interleaved, run the benchmark on that file and check `columns found` |
| 6 | Column gap narrower than 12 pt | `columns: 1` on a page that is clearly two columns | parse with `--max-pages` and inspect `raw/page-NNN.txt`; the diagnosis is in `gutter_candidates` when `--debug-layout` is on |
| 7 | Booktabs table missed | `rejected_tables` entry with reason `prose_cells` / `covers_page`, or `table_caption_only` flag | the caption is still translated and the page PNG is rendered; read the grid from the image |
| 8 | Table text counted twice | completeness ratio slightly above 1.0 | expected: cells appear in the grid and in the Markdown render; the accounting note says so |
| 9 | Formula linearised wrongly | `formulas.json → confidence: low`, `raw` keeps the printed line breaks | trust the `⏎` raw form and the crop; do not quote the linear form of a fraction |
| 10 | Repeated table header flagged as duplicate | `qa.order.duplicate_pairs` names the two block ids | normal for tables that repeat a header per page; the pair is listed so it can be checked in one look |
| 11 | Running head inside a table | `order_warning` on that page | the block is named; the header is not removed because removing it would drop real content |
| 12 | Front matter without an `Abstract` heading | title/authors still detected; banner tagged `banner` | if authors look like prose, the page has no title-sized line: pass `--title` and treat page 1 as body |
| 13 | More than three columns | `three_columns` flag, order may interleave | split the page range with `--pages` and parse the columns separately |
| 14 | Rotated text (margin notes) | tag `rotated`, excluded from the prose flow | present in `blocks.jsonl` with `rotated: true`, so nothing is lost |

## What the skill will not do

* **Guess a glyph it cannot read.** `U+FFFD` stays `U+FFFD` and is located.
* **Recover a table that has no rules and no aligned columns.** It says
  `rejected_tables` with a reason and renders the page.
* **Translate or interpret.** This skill returns text and structure; meaning is the
  caller's job.
* **Claim a clean run it cannot back up.** Nine checks decide the status, and two
  independent warnings are enough to make it `partial`.
