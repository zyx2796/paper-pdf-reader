# paper-pdf-reader

A layout-aware scientific PDF parser that produces prose with provenance: every
paragraph carries a page, a bbox and a reading-order anchor, and every part it could
not read is named rather than filled in.

Built for agent use: parsing is deterministic and costs **0 model calls**, so the
whole request budget is left for reading the paper.

```
PDF ──► lines ──► columns ──► bands ──► blocks ──► sections ──► tables/formulas/figures
                                     │                                │
                                     └────────► anchors [pN-bM] ◄──────┘
                                                     │
                          document.md · blocks.jsonl · quality.json · qa_report.json · result.json
```

## Install

```bash
python3 -m pip install -r requirements.txt      # pymupdf — the only hard dependency
python3 scripts/pdfread.py probe                # says what this environment can do
```

Optional: `PDFLENS_OCR_CMD` (any command that turns a PNG into text) for pages with
no text layer. Without it those pages are flagged, rendered and reported — never
silently empty.

## Use

```bash
python3 scripts/pdfread.py info  paper.pdf                       # triage
python3 scripts/pdfread.py parse paper.pdf -o out --case case.json
python3 scripts/pdfread.py find  out --query "learning rate warmup"
python3 scripts/pdfread.py verify out --quote "warmup steps" --page 7
python3 scripts/pdfread.py finalize out --answer field=value
python3 scripts/pdfread.py validate out --case case.json
python3 scripts/pdfread.py selfcheck out
```

Output:

```
out/
  result.json          status, structure, coverage, contract fields, uncertainty
  document.md          reading view, one anchor per paragraph
  blocks.jsonl         one object per block: page, bbox, role, order, size, text
  evidence.jsonl       block → cite string, ready to paste into an answer
  quality.json         per-page flags + PNG of the flagged pages
  qa/qa_report.json    the nine checks, with per-page accounting
  tables/  figures/  formulas/  raw/         the underlying evidence
```

## Measured behaviour

`scripts/benchmark_compare.py` compares this skill against `page.get_text("text")`
on the same PDF. Numbers below are from `bench/bench.md` in this repository
(3 runs, median), reproducible with `python scripts/benchmark_compare.py *.pdf -o bench`.

| paper | pages | chars kept | short-unit share | median unit | hyphen breaks | tables |
|---|---|---|---|---|---|---|
| attention.pdf (1 column) | 15 | 0.905 | 0.649 → **0.138** | 11 → **107** | 15 → **1** | 4 |
| bert.pdf (2 columns) | 16 | 0.964 | 0.487 → **0.233** | 41 → **87** | 323 → **8** | 5 |
| resnet.pdf (2 columns, 13 tables) | 12 | 0.911 | 0.514 → **0.166** | 34.5 → **114** | 156 → **6** | 13 |

On a fixture whose printed sentence order is known — two columns sharing baselines —
reading-order accuracy is **1.00** against **0.583** for the text layer, with every
sentence intact on both sides: the text layer has the words and the wrong order.

`chars kept` is below 1.0 on purpose: running heads, page numbers, the arXiv banner
and text inside figures are preserved in `blocks.jsonl` with their role and excluded
from the prose view. The arithmetic is in `qa_report.accounting`.

`resnet.pdf` still ends `partial`, and that is the honest result: 48 characters have
no Unicode mapping and one table header repeats. Both are located in
`qa_report.json`.

## Design notes

* **A gutter is a band no line crosses, not a low average.** On a short page a
  full-width title alone can cover 14% of the sampled rows; the first pass then says
  "one column" and the reading order is silently destroyed. A second pass looks for
  the widest band that *nothing* crosses — which a full-width table row cannot
  satisfy, so tables are not split by it. This rule came out of the oracle fixture,
  not out of reading the source.
* **Same-baseline merging is bounded.** Joining `"1"` + `"Introduction"` is right;
  joining the left and right column of one visual line is catastrophic, so a merge
  requires horizontal adjacency inside one column.
* **Table rejection is recorded.** `rejected_tables` keeps the grid and the reason
  (`prose_cells`, `split_words`, `covers_page`, `overlaps_figure_region`…). A table
  that is missing from the output is visible as a rejection, not as silence.
* **Formulas are regions, not blocks.** A seeded region grows to swallow the
  numerator, denominator, radical and `(N)` tag; the linear form is marked
  best-effort and a crop is written, because a fraction cannot be linearised without
  losing structure.
* **Verification can say no.** `verify --page N` distinguishes
  `verbatim` / `near_match` / `page_mismatch` / `not_found`, and the self-test asserts
  that three fabricated claims are all rejected. A checker that only ever says
  "found" is worthless.

## Limits

See `references/failure_modes.md` (14 modes with signal and action). The short list:
scans need an OCR backend; glyphs without a Unicode map stay `U+FFFD` and are
located; a table with neither rules nor aligned columns is rejected with a reason and
its page is rendered; `zh → en` terminology is not handled here (this skill does not
translate).

## Reuse

* `scripts/pdflens/` is a plain package — `from pdflens import pipeline;
  pipeline.run(pdf, out_dir, {})` returns the model without writing anything.
* The A/B harness is the part worth copying: `benchmark_compare.py` measures any
  parser against `get_text`, and `selftest.py` shows the adversarial pattern
  (fabricate a claim, assert the checker rejects it).
* Glossary/terminology work is a separate skill; this one deliberately stops at
  text + structure.

## Repository

<https://github.com/zyx2796/paper-pdf-reader>
