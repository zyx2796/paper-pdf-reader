# Example

Everything here is an **example**. `example-output/` was produced by running this
skill on a public arXiv paper (*Attention Is All You Need*, pages 1–3) so a reviewer
can see the shapes without running anything. It is **not** a pre-made answer: the
skill parses whatever PDF it is given at execution time.

| file | what it is |
|---|---|
| `case.example.json` | a case with an `output_contract`, showing how task questions map onto `result.json → contract` |
| `call_example.sh` | the whole flow in one script: info → parse → find → verify → finalize → validate |
| `example-output/document.example.md` | the reading view: one `[pN-bM]` anchor per paragraph, tables inline, page markers |
| `example-output/quality.example.json` | per-page flags — which pages to look at, and why |
| `example-output/qa_report.example.json` | the QA checks with the character accounting |

## Run it yourself

```bash
pip install -r ../requirements.txt
curl -L https://arxiv.org/pdf/1706.03762v7 -o attention.pdf

python3 ../scripts/pdfread.py info attention.pdf
python3 ../scripts/pdfread.py parse attention.pdf -o out --case case.example.json
python3 ../scripts/pdfread.py find   out --query "scaled dot-product attention" --top-k 3
python3 ../scripts/pdfread.py verify out --quote "We trained on one machine with 8 NVIDIA P100 GPUs" --page 7
python3 ../scripts/pdfread.py finalize out --answer optimizer="Adam with warmup"
python3 ../scripts/pdfread.py validate out --case case.example.json
```

## What the example demonstrates

1. **One command in, structured output out.** `parse` needs a path; it produces the
   reading view, the blocks, the quality report and a `result.json` skeleton.
2. **Anchors are real.** `` `[p3-b07]` `` in `document.example.md` is the same id as
   the block in `blocks.jsonl`, with `page: 3` and a bbox — `verify --page 3` will
   accept or reject a quote against it.
3. **A wrong page is caught, not argued about.** `--page 3` for a sentence on page 7
   returns `page_mismatch` plus `suggested_block: p7-b06`.
4. **Honest status.** `attention.pdf` parses to `success` with one warning (the
   abstract is one block); `resnet.pdf` parses to `partial` because 48 characters
   have no Unicode mapping. The status is the QA verdict, not the parser's mood.
