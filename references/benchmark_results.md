# Measured behaviour (A/B, local, reproducible)

Two claims are made in this package, and both are measured rather than asserted:

1. **On a two-column page the plain text layer gets the order wrong; this does not.**
   Measured on a fixture whose printed sentence order is known.
2. **The output is prose with provenance rather than layout lines.**
   Measured against `page.get_text("text")` on three real papers.

Run it yourself — it is deterministic and needs no model call:

```bash
python scripts/benchmark_compare.py ../papers/*.pdf -o bench     # ~1 min
python scripts/selftest.py ../papers/*.pdf                        # 14 + 4 checks
```

`bench/bench.json` and `bench/bench.md` in this repository are the output of the
run below (`PyMuPDF 1.24.14`, Python 3.13, Windows, `--repeats 3`).

## 1. Accuracy, where ground truth exists

The fixture is one page, two columns, twelve sentences, **columns sharing
baselines** — the layout where a text layer reads left-then-right and interleaves
the two columns. The printed order is sentences 01→12.

| | order accuracy | sentences intact | columns found |
|---|---|---|---|
| `get_text("text")` | **0.583** | 1.00 | 1 (interleaved) |
| this skill | **1.000** | 1.00 | 2 |

What the text layer returns, verbatim:

```
Alpha01 the encoder maps the input to a hidden state.
Alpha07 results improve with a larger hidden size.
Alpha02 each layer contains six identical sub layers.
Alpha08 we report bleu scores on two test sets.
```

Every sentence is intact and every sentence is in the wrong place. That is the
failure this skill exists to prevent, and it is invisible unless the order is
checked against a known ground truth — which is why the fixture is shipped.

## 2. Yield on real papers

| paper | pages | baseline chars | skill chars | kept | short-unit share | median unit | hyphen breaks | tables |
|---|---|---|---|---|---|---|---|---|
| `attention.pdf` (single column) | 15 | 31 566 | 28 572 | 0.905 | 0.649 → **0.138** | 11 → **107** (9.7×) | 15 → **1** | 4 |
| `bert.pdf` (two column) | 16 | 50 463 | 48 619 | 0.964 | 0.487 → **0.233** | 41 → **87** (2.1×) | 323 → **8** | 5 |
| `resnet.pdf` (two column, 13 tables) | 12 | 45 631 | 41 577 | 0.911 | 0.514 → **0.166** | 34.5 → **114** (3.3×) | 156 → **6** | 13 |

* `short-unit share` — the share of text units under 40 characters. The baseline
  emits layout lines, so on a two-column page roughly half of them are fragments;
  the skill emits paragraphs, so its units are 2–10× longer.
* `hyphen breaks` — `word- word` patterns left over from line breaks. 323 → 8 on
  `bert.pdf` is the difference between readable prose and text that has to be
  repaired by the reader.
* `kept` is below 1.0 on purpose. The missing 4–10% is running heads, page
  numbers, the arXiv licence banner and text drawn inside figures — each is
  preserved in `blocks.jsonl` with its role and bbox, and each is excluded from the
  prose view. The arithmetic is in `qa_report.accounting`:
  `pdf_alnum_chars − chars_inside_figure_regions ≈ output_alnum_chars`.

## 3. What these numbers are not

* Not a score on the challenge's private cases — the three PDFs are public arXiv
  papers, and the fixture is synthetic.
* Not a claim that the text layer is useless. It is 20× faster (0.08 s vs 2–4 s
  for 15 pages) and it is the right tool when all you need is a word count.
* Not a claim of 100% fidelity. `resnet.pdf` still ends `partial`: 48 characters
  have no Unicode mapping and one table header repeats. Both are located in
  `qa_report.json` and rendered in `quality.json → flagged_pages`.

## 4. Where the time goes

15 pages in 2–4 s, 0 model calls. Parsing is CPU-bound and single-pass; the
largest cost is table reconstruction on pages with many rules. That leaves the
whole request budget for the part that needs a model: reading the text.

## 5. Regression suite

`scripts/selftest.py` builds its own fixtures (two-column page, ruled table, a
raster-only page) and asserts 14 things, including three adversarial ones:

| check | expected |
|---|---|
| two-column order accuracy | 1.0, and strictly better than the text layer |
| every prose block carries `[pN-bM]` in `document.md` | all |
| table grid recovered from rules | cells intact |
| no-text page | flagged `no_text` **and** rendered to `flags/page_1.png` |
| real quote on the claimed page | accepted |
| right words, wrong page | `page_mismatch` + `suggested_block` |
| fabricated claim | `not_found` |
| underivable contract field | `validate` fails, exit 1 |
| broken file | exit 2 and a `result.json` that says `failed` |

3/3 fabricated claims are rejected. A verifier that only ever says "found" would
pass the first two of those and be worthless.
