#!/usr/bin/env python3
"""Single entry point for the skill.

    python scripts/pdfread.py info   paper.pdf
    python scripts/pdfread.py parse  paper.pdf -o out/ --case case.json
    python scripts/pdfread.py find   out/ --query "..."
    python scripts/pdfread.py verify out/ --quote "..."
    python scripts/pdfread.py selfcheck out/

Only ``parse`` needs PyMuPDF; ``find``, ``verify`` and ``selfcheck`` read the
JSON artifacts and run on the standard library alone.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pdflens.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
