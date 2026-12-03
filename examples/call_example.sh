#!/usr/bin/env bash
# Minimal end-to-end run. Replace paper.pdf with any scientific PDF.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PDF="${1:-paper.pdf}"
OUT="${2:-out}"

python3 "$SKILL_DIR/scripts/pdfread.py" info   "$PDF"
python3 "$SKILL_DIR/scripts/pdfread.py" parse  "$PDF" -o "$OUT" --case "$SKILL_DIR/examples/case.example.json"

# what needs a human look
python3 - <<'PY' "$OUT"
import json, sys
q = json.load(open(sys.argv[1] + "/quality.json"))
print("flagged pages:", q["flagged_pages"], q["flag_counts"])
PY

# grounded lookup while writing the answer
python3 "$SKILL_DIR/scripts/pdfread.py" find   "$OUT" --query "optimizer Adam beta"
python3 "$SKILL_DIR/scripts/pdfread.py" verify "$OUT" --quote "We used the Adam optimizer" --page 7

# record the answer, then close the run
python3 "$SKILL_DIR/scripts/pdfread.py" finalize "$OUT" \
  --answer  optimizer="Adam, beta1=0.9, beta2=0.98, eps=1e-9" \
  --evidence optimizer="[p7-b06]"

python3 "$SKILL_DIR/scripts/pdfread.py" validate "$OUT" --case "$SKILL_DIR/examples/case.example.json"
python3 "$SKILL_DIR/scripts/pdfread.py" selfcheck "$OUT"
