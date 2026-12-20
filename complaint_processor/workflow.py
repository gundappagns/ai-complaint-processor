"""Per-document workflow orchestration.

    read file ──► Task 1: structured extraction ──┬──► Task 2: customer email   (parallel)
                                                  └──► Task 3: internal summary (parallel)

Task 1 must finish first because Tasks 2 and 3 are grounded on its output.
Tasks 2 and 3 are independent, so they run in parallel threads.
A failure in Task 2 or 3 does not discard the other results (status PARTIAL).
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import tasks
from .config import Settings
from .exceptions import DocumentReadError, ProcessingError
from .ingestion import read_document
from .llm.base import LLMClient
from .models import ProcessingResult

logger = logging.getLogger(__name__)


class DocumentWorkflow:
    def __init__(self, client: LLMClient, settings: Settings):
        self.client = client
        self.settings = settings

    def run(self, path: Path, doc_id: str) -> ProcessingResult:
        """Process one file from disk."""
        return self._run(doc_id, path.name, lambda: read_document(path, self.settings.max_document_chars))

    def run_text(self, text: str, doc_id: str, source_name: str = "pasted_text") -> ProcessingResult:
        """Process text that is already in memory (used by the API and the web apps)."""

        def load() -> str:
            cleaned = text.strip()
            if not cleaned:
                raise DocumentReadError(f"{source_name}: no text to process")
            return cleaned[: self.settings.max_document_chars]

        return self._run(doc_id, source_name, load)

    def _run(self, doc_id: str, source_name: str, load_text) -> ProcessingResult:
        started = time.perf_counter()
        result = ProcessingResult(doc_id=doc_id, source_file=source_name, status="FAILED")
        try:
            logger.info("[%s] reading %s", doc_id, source_name)
            text = load_text()

            logger.info("[%s] task 1/3: structured extraction", doc_id)
            result.extraction = tasks.extract_case(self.client, text, self.settings.max_output_attempts)
            extraction = result.extraction

            logger.info("[%s] tasks 2-3/3: email + summary in parallel", doc_id)
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"{doc_id}-gen") as pool:
                email_future = (
                    pool.submit(
                        tasks.generate_customer_email,
                        self.client, text, extraction, self.settings.company_name,
                        self.settings.max_output_attempts,
                    )
                    if extraction.is_complaint
                    else None
                )
                summary_future = pool.submit(
                    tasks.generate_case_summary, self.client, text, extraction, self.settings.max_output_attempts
                )

                if email_future is not None:
                    try:
                        result.email = email_future.result()
                    except ProcessingError as exc:
                        result.errors.append(f"email: {exc}")
                else:
                    logger.info("[%s] not a complaint - customer email skipped", doc_id)
                try:
                    result.summary = summary_future.result()
                except ProcessingError as exc:
                    result.errors.append(f"summary: {exc}")

            result.status = "SUCCESS" if not result.errors else "PARTIAL"
        except ProcessingError as exc:
            logger.error("[%s] failed: %s", doc_id, exc)
            result.errors.append(str(exc))
            result.status = "FAILED"
        except Exception as exc:  # last-resort guard so one bad file never stops the batch
            logger.exception("[%s] unexpected error", doc_id)
            result.errors.append(f"unexpected error: {exc}")
            result.status = "FAILED"
        finally:
            result.duration_seconds = round(time.perf_counter() - started, 2)
        logger.info("[%s] %s in %.2fs", doc_id, result.status, result.duration_seconds)
        return result
