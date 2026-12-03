# Example — one complete run

Everything in this directory is an **example**. The output files were produced by
running the skill on a public arXiv paper (*Attention Is All You Need*) so that a
reviewer can see the shapes without running anything. They are **not** official
case results and **not** pre-written answers: the skill parses whatever PDF it is
given at execution time.

## Files

| file | what it is |
|---|---|
| `case.example.json` | a case file with an `output_contract`, showing how a task's questions map onto `result.json → contract` |
| `call_example.sh` | the whole flow in five commands: info → parse → find → verify → finalize → selfcheck |
| `example-output/result.example.json` | `result.json` from that run (contract fields trimmed for size) |
| `example-output/document.example.md` | the first ~70 lines of `document.md` plus one table excerpt |
| `example-output/qa_report.example.json` | the self-check report from that run |

## Run it on your own PDF

```bash
pip install -r ../requirements.txt
./call_example.sh /path/to/paper.pdf /tmp/out
```

## What the example shows

1. **Invocation is one command.** `parse` needs a path and an output directory.
2. **The contract is filled where it can be.** `title` comes back `provided`
   (derived from the page-1 layout); `lr_schedule` is `requires_reading` until the
   agent answers it; `optimizer` / `reported_bleu` / `uncertainty` stay missing
   after the single answer in the script — so `finalize` reports `partial` with
   `contract_fields_missing: ["optimizer", "reported_bleu", "uncertainty"]`.
   That is the intended behaviour: an unanswered question never looks answered.
3. **Every paragraph carries `[pN]`.** Look at `document.example.md`: the heading
   tree, the abstract quote block, the table with its `bbox`, the formula with its
   number and confidence, the references list.
4. **The QA report is readable by a machine.** `checks[]` each have `id`,
   `status`, `metric`, `detail`; `accounting` says how many characters went in and
   came out; `traceability.share` says how many blocks have a bbox.

## Excerpt of the output shape

```json
{
 "case_id": "example-reading-001",
 "status": "partial",
 "input": {"file": "attention.pdf", "pages_in_file": 15, "modality": "digital_text"},
 "contract": {
   "title":       {"status": "provided",  "source": "metadata.json", "value": "Attention Is All You Need"},
   "lr_schedule": {"status": "answered",  "value": "inverse square-root decay after linear warmup",
                   "evidence": "[p7 bbox 107.7,641.3,505.2,675.1]"},
   "optimizer":   {"status": "requires_reading", "value": null,
                   "why": "not a field this parser derives mechanically; answer it from document.md ..."}
 },
 "evidence": {"policy": "every block carries page (1-based) + bbox in PDF points + reading order"},
 "uncertainty": [{"check": "reading_order", "status": "warn", "detail": "..."}],
 "finalize": {"qa_status": "success", "contract_fields_missing": ["optimizer", "reported_bleu", "uncertainty"]}
}
```
