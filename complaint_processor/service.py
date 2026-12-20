"""Application service: one object that the REST API, Streamlit app and Gradio app all share.

Keeping this layer separate means the UIs contain no business logic - they only call these methods.
"""

from __future__ import annotations

import csv
import re
import tempfile
from pathlib import Path
from typing import Optional

from .batch import process_batch
from .config import Settings
from .evaluation import EvaluationResult, evaluate
from .exceptions import DocumentReadError, FileTooLargeError, UnsupportedFormatError
from .ingestion import SUPPORTED_EXTENSIONS
from .llm import create_llm_client
from .llm.base import LLMClient
from .models import ProcessingResult
from .workflow import DocumentWorkflow

DOC_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


def is_valid_doc_id(doc_id: str) -> bool:
    """True for plain file-stem style ids; blocks path traversal such as '../x'."""
    return bool(DOC_ID_RE.match(doc_id)) and ".." not in doc_id


def _safe_stem(filename: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(filename).stem).strip("._") or "upload"
    return stem[:60]


class ComplaintService:
    def __init__(self, settings: Optional[Settings] = None, client: Optional[LLMClient] = None):
        self.settings = settings or Settings.from_env()
        self.client = client or create_llm_client(self.settings)
        self.workflow = DocumentWorkflow(self.client, self.settings)

    # ------------------------------------------------------------------ info
    @property
    def provider(self) -> str:
        return self.client.name

    @property
    def is_offline_mock(self) -> bool:
        return self.client.name == "mock"

    # ------------------------------------------------------ single documents
    def process_text(self, text: str, source_name: str = "pasted_text") -> ProcessingResult:
        return self.workflow.run_text(text, _safe_stem(source_name), source_name)

    def process_upload(self, filename: str, data: bytes) -> ProcessingResult:
        """Process an uploaded file held in memory. Raises for unsupported type or oversize files."""
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise UnsupportedFormatError(
                f"'{suffix or filename}' is not supported. Use: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
            )
        limit = self.settings.max_upload_mb * 1024 * 1024
        if len(data) > limit:
            raise FileTooLargeError(f"file is {len(data) / 1024 / 1024:.1f} MB; the limit is {self.settings.max_upload_mb} MB")
        if not data:
            raise DocumentReadError(f"{filename}: the file is empty")
        doc_id = _safe_stem(filename)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{doc_id}{suffix}"  # never use the client-supplied path
            path.write_bytes(data)
            result = self.workflow.run(path, doc_id)
        result.source_file = Path(filename).name
        return result

    # ----------------------------------------------------------------- batch
    def run_batch(self) -> list[ProcessingResult]:
        """Process every file in the configured data folder and rewrite the output folder."""
        return process_batch(self.settings, self.client)

    def report_path(self) -> Path:
        return self.settings.output_dir / "final_report.csv"

    def load_report(self) -> list[dict]:
        path = self.report_path()
        if not path.is_file():
            return []
        with path.open(encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))

    def read_case_files(self, doc_id: str) -> dict[str, Optional[str]]:
        """Return the saved JSON / email / summary text for one processed document."""
        if not is_valid_doc_id(doc_id):
            raise ValueError("invalid document id")
        out = self.settings.output_dir
        files = {
            "structured": out / "structured_data" / f"{doc_id}.json",
            "email": out / "customer_emails" / f"{doc_id}.txt",
            "summary": out / "case_summaries" / f"{doc_id}.md",
        }
        return {key: (p.read_text(encoding="utf-8") if p.is_file() else None) for key, p in files.items()}

    # ------------------------------------------------------------ evaluation
    def truth_path(self) -> Path:
        data_dir = self.settings.data_dir  # same naming the data generator uses: <folder>_ground_truth.csv
        return data_dir.parent / f"{data_dir.name}_ground_truth.csv"

    def evaluate(self) -> EvaluationResult:
        """Score the current final_report.csv against the ground truth (raises FileNotFoundError if absent)."""
        report, truth = self.report_path(), self.truth_path()
        if not report.is_file():
            raise FileNotFoundError("final_report.csv not found - run the batch first")
        if not truth.is_file():
            raise FileNotFoundError(f"ground truth file not found: {truth}")
        return evaluate(report, truth)
