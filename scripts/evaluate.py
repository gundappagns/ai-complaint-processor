"""Score final_report.csv against a ground-truth CSV.

Run: python scripts/evaluate.py            (defaults: output/final_report.csv vs data_ground_truth.csv)
     python scripts/evaluate.py <report.csv> <ground_truth.csv>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from complaint_processor.evaluation import evaluate  # noqa: E402

if __name__ == "__main__":
    report_arg = sys.argv[1] if len(sys.argv) > 1 else "output/final_report.csv"
    truth_arg = sys.argv[2] if len(sys.argv) > 2 else "data_ground_truth.csv"
    print(evaluate(Path(report_arg), Path(truth_arg)).to_text())
