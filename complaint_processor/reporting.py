"""Write per-document outputs and the consolidated final_report.csv."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from .models import ProcessingResult

logger = logging.getLogger(__name__)

CSV_COLUMNS = [
    "document_id", "source_file", "processing_status", "customer_name", "email", "phone",
    "complaint_category", "is_complaint", "escalation_required", "supporting_document_available",
    "case_status", "issue_description", "resolution_provided", "recommended_next_action",
    "structured_data_file", "customer_email_file", "case_summary_file", "errors", "processing_seconds",
]


def _yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def ensure_output_dirs(output_dir: Path) -> dict[str, Path]:
    dirs = {
        "structured": output_dir / "structured_data",
        "emails": output_dir / "customer_emails",
        "summaries": output_dir / "case_summaries",
    }
    for directory in dirs.values():
        directory.mkdir(parents=True, exist_ok=True)
    return dirs


def clear_previous_outputs(output_dir: Path) -> None:
    """Remove files from an earlier run so stale results never mix with new ones."""
    for directory in ensure_output_dirs(output_dir).values():
        for old in directory.iterdir():
            if old.is_file():
                old.unlink()


def format_email(result: ProcessingResult) -> str:
    return f"Subject: {result.email.subject}\n\n{result.email.body}\n"


def format_summary(result: ProcessingResult) -> str:
    s = result.summary
    return (
        f"# Case Summary - {result.doc_id}\n\n"
        f"**Source document:** {result.source_file}\n\n"
        f"## Case overview\n{s.case_overview}\n\n"
        f"## Key issue\n{s.key_issue}\n\n"
        f"## Action taken\n{s.action_taken}\n\n"
        f"## Current status\n{s.current_status}\n\n"
        f"## Recommended next action\n{s.recommended_next_action}\n"
    )


def write_document_outputs(result: ProcessingResult, output_dir: Path) -> dict[str, str]:
    """Write the files for one document; returns relative paths keyed by kind."""
    dirs = ensure_output_dirs(output_dir)
    written: dict[str, str] = {}
    if result.extraction:
        path = dirs["structured"] / f"{result.doc_id}.json"
        path.write_text(result.extraction.model_dump_json(indent=2), encoding="utf-8")
        written["structured"] = path.relative_to(output_dir).as_posix()
    if result.email:
        path = dirs["emails"] / f"{result.doc_id}.txt"
        path.write_text(format_email(result), encoding="utf-8")
        written["email"] = path.relative_to(output_dir).as_posix()
    if result.summary:
        path = dirs["summaries"] / f"{result.doc_id}.md"
        path.write_text(format_summary(result), encoding="utf-8")
        written["summary"] = path.relative_to(output_dir).as_posix()
    return written


def write_final_report(results: list[ProcessingResult], files: dict[str, dict[str, str]], output_dir: Path) -> Path:
    report_path = output_dir / "final_report.csv"
    output_dir.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for r in results:
            e, s, f = r.extraction, r.summary, files.get(r.doc_id, {})
            writer.writerow({
                "document_id": r.doc_id,
                "source_file": r.source_file,
                "processing_status": r.status,
                "customer_name": (e.customer_name or "") if e else "",
                "email": (e.email or "") if e else "",
                "phone": (e.phone or "") if e else "",
                "complaint_category": e.complaint_category.value if e else "",
                "is_complaint": _yes_no(e.is_complaint) if e else "",
                "escalation_required": _yes_no(e.escalation_required) if e else "",
                "supporting_document_available": _yes_no(e.supporting_document_available) if e else "",
                "case_status": e.case_status.value if e else "",
                "issue_description": e.issue_description if e else "",
                "resolution_provided": (e.resolution_provided or "") if e else "",
                "recommended_next_action": s.recommended_next_action if s else "",
                "structured_data_file": f.get("structured", ""),
                "customer_email_file": f.get("email", ""),
                "case_summary_file": f.get("summary", ""),
                "errors": " || ".join(r.errors),
                "processing_seconds": r.duration_seconds,
            })
    logger.info("Final report written to %s", report_path)
    return report_path
