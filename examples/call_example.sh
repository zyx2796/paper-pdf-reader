#!/usr/bin/env bash
# Minimal end-to-end example. Replace paper.pdf with any scientific PDF.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PDF="${1:-paper.pdf}"
OUT="${2:-out}"

python "$SKILL_DIR/scripts/pdfread.py" info  "$PDF"
python "$SKILL_DIR/scripts/pdfread.py" parse "$PDF" -o "$OUT" --case "$SKILL_DIR/examples/case.example.json"

# grounded lookup while writing the answer
python "$SKILL_DIR/scripts/pdfread.py" find   "$OUT" --query "optimizer Adam beta"
python "$SKILL_DIR/scripts/pdfread.py" verify "$OUT" --quote "We used the Adam optimizer"

# record the answers, then close the run
python "$SKILL_DIR/scripts/pdfread.py" finalize "$OUT" \
  --answer  lr_schedule="inverse square-root decay after linear warmup" \
  --evidence lr_schedule="[p7 bbox 107.7,641.3,505.2,675.1]"

python "$SKILL_DIR/scripts/pdfread.py" selfcheck "$OUT"
