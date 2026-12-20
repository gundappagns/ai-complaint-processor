"""Batch processing: run the workflow over every eligible file in the data folder."""

from __future__ import annotations

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import Settings
from .ingestion import discover_documents
from .llm.base import LLMClient
from .models import ProcessingResult
from .reporting import clear_previous_outputs, write_document_outputs, write_final_report
from .workflow import DocumentWorkflow

logger = logging.getLogger(__name__)


def assign_doc_ids(paths: list[Path]) -> dict[Path, str]:
    """Use the file stem as ID; add the extension if two files share a stem."""
    stems = Counter(p.stem for p in paths)
    return {p: (p.stem if stems[p.stem] == 1 else f"{p.stem}_{p.suffix.lstrip('.').lower()}") for p in paths}


def process_batch(settings: Settings, client: LLMClient) -> list[ProcessingResult]:
    supported, skipped = discover_documents(settings.data_dir)
    for path in skipped:
        logger.warning("Skipping unsupported file: %s", path.name)
    if not supported:
        logger.error("No supported documents (.txt/.pdf/.docx) found in %s", settings.data_dir)
        return []

    clear_previous_outputs(settings.output_dir)
    ids = assign_doc_ids(supported)
    logger.info("Processing %d document(s) with %d worker(s)", len(supported), settings.max_workers)

    workflow = DocumentWorkflow(client, settings)
    with ThreadPoolExecutor(max_workers=settings.max_workers, thread_name_prefix="doc") as pool:
        futures = [pool.submit(workflow.run, path, ids[path]) for path in supported]
        results = [future.result() for future in futures]  # keeps input order

    files = {r.doc_id: write_document_outputs(r, settings.output_dir) for r in results}
    write_final_report(results, files, settings.output_dir)
    return results
