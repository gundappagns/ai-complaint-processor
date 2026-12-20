"""Score a final_report.csv against a ground-truth CSV (shared by the CLI and the web apps)."""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

FIELD_NAMES = (
    "customer_name", "email", "phone", "complaint_category", "is_complaint",
    "escalation_required", "supporting_document_available", "case_status",
)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _yn(value: str) -> str:
    return "Yes" if str(value).strip().lower() in ("yes", "true") else "No"


MATCHERS = {
    "customer_name": lambda p, t: (p or "").strip().lower() == t.strip().lower(),
    "email": lambda p, t: (p or "").strip().lower() == t.strip().lower(),
    "phone": lambda p, t: _digits(p) == _digits(t),
    "complaint_category": lambda p, t: p == t,
    "is_complaint": lambda p, t: _yn(p) == _yn(t),
    "escalation_required": lambda p, t: _yn(p) == _yn(t),
    "supporting_document_available": lambda p, t: _yn(p) == _yn(t),
    "case_status": lambda p, t: p == t,
}


def _load(path: Path) -> dict[str, dict]:
    with Path(path).open(encoding="utf-8-sig") as handle:
        return {row["document_id"]: row for row in csv.DictReader(handle)}


@dataclass
class EvaluationResult:
    documents_total: int
    documents_scored: int
    field_accuracy: dict[str, float]
    all_fields_accuracy: float
    mistakes: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)  # field -> (doc, got, want)
    accuracy_by_format: dict[str, float] = field(default_factory=dict)

    def to_text(self) -> str:
        """Plain-text report; this is what `python scripts/evaluate.py` prints."""
        lines = [f"Documents scored: {self.documents_scored} / {self.documents_total}", "",
                 f"{'FIELD':<32}{'ACCURACY':>9}"]
        lines += [f"{name:<32}{self.field_accuracy[name]:>9.1%}" for name in FIELD_NAMES]
        lines += ["", f"All 8 fields correct in a document: {self.all_fields_accuracy:.1%}", "",
                  "Most common mistakes:"]
        for name in ("complaint_category", "case_status", "customer_name", "phone", "escalation_required"):
            wrong = self.mistakes.get(name, [])
            if wrong:
                pairs = Counter((got, want) for _, got, want in wrong if name not in ("customer_name", "phone"))
                detail = f"top (predicted vs true): {pairs.most_common(3)}" if pairs else f"e.g. {wrong[:2]}"
                lines.append(f"- {name}: {len(wrong)} wrong. {detail}")
        formats = {k: f"{v:.1%}" for k, v in sorted(self.accuracy_by_format.items())}
        lines += ["", f"Fully-correct rate by file format: {formats}"]
        return "\n".join(lines)


def evaluate(report_path: Path, truth_path: Path) -> EvaluationResult:
    report, truth = _load(report_path), _load(truth_path)
    correct: Counter = Counter()
    mistakes: dict[str, list] = defaultdict(list)
    by_format = defaultdict(lambda: [0, 0])
    scored = fully_correct = 0
    for doc_id, expected in truth.items():
        row = report.get(doc_id)
        if not row or row["processing_status"] != "SUCCESS":
            continue
        scored += 1
        doc_ok = True
        for name, matches in MATCHERS.items():
            if matches(row[name], expected[name]):
                correct[name] += 1
            else:
                doc_ok = False
                mistakes[name].append((doc_id, row[name], expected[name]))
        fully_correct += doc_ok
        by_format[expected["format"]][0] += doc_ok
        by_format[expected["format"]][1] += 1
    if scored == 0:
        raise ValueError("No successfully processed documents match the ground truth.")
    return EvaluationResult(
        documents_total=len(truth),
        documents_scored=scored,
        field_accuracy={name: correct[name] / scored for name in FIELD_NAMES},
        all_fields_accuracy=fully_correct / scored,
        mistakes=dict(mistakes),
        accuracy_by_format={k: a / b for k, (a, b) in by_format.items()},
    )
