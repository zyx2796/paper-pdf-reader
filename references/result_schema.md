# Data contract

Four files carry the result. Everything else is evidence.

## `result.json` — what the caller reads

```json
{
  "case_id": "case-01",
  "status": "success | partial | failed",
  "status_reason": "one sentence a reviewer can check",
  "input": {"file": "paper.pdf", "sha256": "…", "pages_in_file": 16, "pages_parsed": 16},
  "document": {"title": "…", "authors": ["…"], "affiliations": ["…"], "emails": ["…"]},
  "structure": {"headings": 14, "tables": 5, "figures": 3, "formulas": 1, "references": 77},
  "coverage": {"pages": 16, "pages_with_text": 16, "chars_emitted_ratio": 0.964},
  "contract": {"<field>": {"status": "provided | answered | requires_reading", "value": …,
                           "evidence": "document.md#p3-b02"}},
  "evidence": {"policy": "every block carries page + bbox + reading order"},
  "uncertainty": [{"issue": "…", "page": 12, "block": "p12-b04", "resolved": false}],
  "artifacts": {"document_md": "document.md", "blocks": "blocks.jsonl", "quality": "quality.json"},
  "run": {"engine": "pdflens 1.0", "started": "…", "finished": "…", "elapsed_s": 3.2}
}
```

`status` is decided by the nine QA checks, not by the parser's optimism:
`success` needs every major check to pass or warn once; two independent warnings, or
any failure, give `partial`; an unreadable input gives `failed` **with a result.json
that says so** (a missing file is a different signal from "we could not open it").

## `blocks.jsonl` — one JSON object per block

```json
{"block_id": "p3-b02", "page": 3, "bbox": [107.5, 63.7, 505.2, 141.0],
 "role": "body", "column": 0, "band": 0, "reading_order": 12, "global_order": 41,
 "size": 9.5, "bold": false, "confidence": 1.0, "section": "sec-3",
 "text": "…", "notes": []}
```

| role | meaning | in the prose view |
|---|---|---|
| `title`, `authors`, `affiliation`, `contact` | page-1 front matter | yes (header) |
| `banner` | licence note / journal header above the title | yes, labelled |
| `heading` | section heading, `level` 1–6 | yes |
| `body` | paragraph | yes |
| `caption` | float caption, linked via `captions` | yes |
| `table`, `figure`, `formula` | structural element, with `table_id` / `figure_id` / `formula_id` | yes |
| `formula_part` | second block of a multi-line equation | no (joined into the formula) |
| `reference` | bibliography entry | yes |
| `footnote` | footnote | yes |
| `banner`, `figure_label`, `furniture`, `merged_into_title` | kept, with bbox, out of the prose flow | no |

`bbox` is `[x0, y0, x1, y1]` in PDF points, origin top-left: the same coordinate
space `fitz.Rect` uses, so a crop can be made without conversion.

## `quality.json` — where to look

```json
{"pages": [{"page": 12, "chars": 2140, "blocks": 9, "columns": 2, "tables": 1,
            "flags": ["unreadable_glyphs"], "image": "flags/page_12.png"}],
 "flagged_pages": [12],
 "flag_counts": {"no_text": 0, "unreadable_glyphs": 1, "table_caption_only": 0,
                 "figure_labels": 2, "order_warning": 1, "three_columns": 0}}
```

A page with an empty `flags` list means no known failure mode fired, not that the
page is correct. The images are 150 dpi and only exist for flagged pages.

## `qa/qa_report.json` — the nine checks

```json
{"status": "success",
 "checks": [{"id": "text_completeness", "weight": "major", "status": "pass",
             "metric": 0.964, "detail": "45631 of 47355 prose characters emitted"}],
 "accounting": {"pdf_alnum_chars": 45631, "chars_inside_figure_regions": 1266,
                "output_alnum_chars": 41577, "ratio": 0.911},
 "order": {"warning_count": 1, "warnings": [{"page": 11, "block": "p11-b07", "kind": "gutter_crossing"}]},
 "table_coverage": [{"caption": "Table 3", "page": 11, "table": "tbl-11-2", "coverage": true}],
 "unicode": {"unreadable_total": 48, "samples": [{"page": 5, "char": "\\ufffd"}]},
 "structure": {"headings": 15, "tables": 13, "figures": 6, "formulas": 0, "references": 50}}
```

## CLI surface

```
pdfread.py info     paper.pdf                      triage: text layer? scan? columns?
pdfread.py parse    paper.pdf -o out [--case c.json] [--pages 1-5,8]
pdfread.py find     out --query "learning rate warmup" --top-k 5
pdfread.py verify   out --quote "…" [--page 7]
pdfread.py finalize out --answer field=value --evidence field="[p7 bbox …]"
pdfread.py validate out --case c.json
pdfread.py selfcheck out
```

Exit codes: `0` ok, `1` partial / not found / invalid, `2` unreadable input.

## `doc.json` — unified parse contract (added v2.1)

One JSON file that merges every structural product of the parser, so downstream
tools need exactly one file:

```json
{
  "meta":     {"source_pdf", "sha256", "pages", "total_pages", "backend",
               "body_font_size", "title_guess", "ocr_pages", "scanned_pages",
               "page_cap_applied", "elapsed_s", "stats": {"cross_page_continuations"}},
  "sections": [{"id": "sec-1", "level": 1, "title": "1 Introduction", "page": 1, "parent": null}],
  "blocks":   [{"id": "p1-b05", "page": 1, "type": "paragraph|heading|caption|table|figure|furniture",
                "bbox": [x0,y0,x1,y1], "column": 0, "text": "…", "section": "1 Introduction",
                "reading_order": 12, "continues_to": "p2-b01", "continued_from": null}],
  "tables":   [{"id": "T1", "page": 4, "n_rows", "n_cols", "rows": [[…]], "method",
                "quality", "caption", "continued_from"}],
  "equations": [{"id", "page", "number", "text"}],
  "figures":  [{"id", "page", "bbox", "caption"}],
  "captions": [{"anchor", "page", "text"}],
  "references": [{"id", "label", "page", "text"}],
  "quality":  {"status", "chars_emitted_ratio", "warnings": []}
}
```

Per-table exports live in `tables/table-NN.{md,html,csv}`.

## Final `result.json` — top-level contract fields (make_result.py lifecycle)

The graded deliverable is built by `make_result.py init → finalize → validate`:

- every `output_contract` field becomes a **top-level key with a direct value**;
  machine-derivable fields (title/authors/abstract/sections/tables/figures/
  formulas/references/full_text/structure/page_count) are filled from the parse,
  reading-answer fields come from `answers.json` and override;
- common honest fields always present: `status`, `status_reason`, `sources`,
  `evidence[]`, `uncertainty[]`, `not_reported[]`, `conflicts[]`,
  `parser_report` (engine/pages/modality/titles/sections/tables/…),
  `evidence_verification` (locate/verify stats), `artifacts`, `change_log`;
- `validate` rejects: null contract fields not listed in `not_reported`,
  fields still `requires_reading`, placeholder tokens, `success` without evidence;
- the honest state machine never upgrades `status` to `success` without a
  passing verify report.
