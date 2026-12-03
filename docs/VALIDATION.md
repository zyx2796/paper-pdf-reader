# Validation record

Everything here is reproducible with the commands shown. The numbers are from
runs of this repository's code on public arXiv PDFs, not from the platform and not
from any official case.

## How the numbers were produced

```bash
python -m pip install "pymupdf>=1.23,<2"

# 1. attention: single-column, wide margins, equations, tables, 40 references
curl -L https://arxiv.org/pdf/1706.03762v7 -o attention.pdf

# 2. bert: two columns, booktabs tables, 77 references, appendix
curl -L https://arxiv.org/pdf/1810.04805v2 -o bert.pdf

# 3. resnet: two columns, 13 tables (some spanning), CM fonts with missing ToUnicode
curl -L https://arxiv.org/pdf/1512.03385v1 -o resnet.pdf

# 4. scanned: attention.pdf pages 1-2 rasterised at 200 dpi, no text layer
python - <<'EOF'
import pymupdf
src = pymupdf.open("attention.pdf"); out = pymupdf.open()
for i in (0, 1):
    p = src[i]
    page = out.new_page(width=p.rect.width, height=p.rect.height)
    page.insert_image(page.rect, pixmap=p.get_pixmap(dpi=200))
out.save("scanned_demo.pdf")
EOF

python scripts/selftest.py attention.pdf bert.pdf resnet.pdf scanned_demo.pdf
```

## Result of that run

```
file             | pages | modality | blocks | headings | tables | formulas | refs | order_warn | complete | evidence | status
-----------------+-------+----------+--------+----------+--------+----------+------+------------+----------+----------+---------
attention.pdf    | 15    | digital  | 158    | 11       | 4      | 6        | 40   | 0          | 0.9881   | 1.0      | success
bert.pdf         | 16    | digital  | 375    | 14       | 5      | 1        | 77   | 1          | 1.0054   | 1.0      | success
resnet.pdf       | 12    | digital  | 290    | 15       | 13     | 0        | 50   | 0          | 1.0022   | 1.0      | partial
scanned_demo.pdf | 2     | scanned  | 0      | 0        | 0      | 0        | 0    | 0          | 0.0      | 1.0      | partial
```

`complete` = emitted prose characters / (characters in the file − characters drawn
inside figure regions). `evidence` = share of blocks that carry an in-page bbox.
Status rule: any `fail`, or two or more independent `warn`, gives `partial`.

## Reading the status column honestly

* `attention.pdf → success` — every check passes.
* `bert.pdf → success` — one warning remains: a block crosses the gutter on p15
  (appendix table region). It is listed with its block id and the PDF rectangle in
  `qa_report.order.warnings`; everything else passes, including the booktabs
  `Table 1` grid and the 77 reference entries.
* `resnet.pdf → partial` — the PDF's Type1 fonts leave 48 characters without a
  Unicode mapping (0.105% of the text), located in `qa.unicode.samples`, and one
  table header row is printed twice (a real duplication in the file, reported with
  both block ids). `partial` is the honest verdict: the output is usable, but a
  reader should look at those two spots.
* `scanned_demo.pdf → partial` — no text layer and no OCR backend in this
  environment: the pages come out as images with an `ocr: unavailable` entry per
  page. With `PDFLENS_OCR_CMD` set, the same pages produce OCR blocks (verified
  with a stub backend: `method: ocr_cmd`, `source: ocr`, `confidence` present).

## What was checked by hand

| what | how | outcome |
|---|---|---|
| two-column order | read `document.md` of bert.pdf against the PDF | no column interleaving; abstract → Introduction → right column continues |
| front matter | bert.pdf p1 | title assembled from 2 printed lines, 4 authors, affiliation, emails |
| booktabs table | bert.pdf p6 `Table 1: GLUE Test results` | 7×10 grid, values `80.6/80.1 … 74.0` match the page |
| wide table | resnet.pdf p5 | 4×4 grid recovered by the line finder |
| figure crop | attention.pdf p3 Figure 1 | crop matches the printed figure (`figures/fig-3-1.png`) |
| equation tag | attention.pdf (1) and (3) | number extracted, printed line structure kept, crop written |
| reference split | bert.pdf (author-year, no numbering) | 77 entries; attention.pdf (numbered) | 40 entries |
| scanned page | scanned_demo.pdf | page image written, status partial, per-page uncertainty |
| encrypted | a password-protected sample | refused with `password protected PDF and no password supplied` |

## Cost and determinism

* No network access at parse time; no model calls. The same PDF produces the same
  blocks (only timestamps differ).
* Runtime on this machine: attention 2.4 s, bert 7 s, resnet 6 s for the full
  document at default settings (figure crops at 170 dpi dominate).
* Output size per document: 0.5–3 MB, dominated by figure crops.
