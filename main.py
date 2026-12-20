"""Command-line entry point.

Examples:
    python main.py                       # auto-select provider from .env (falls back to offline mock)
    python main.py --provider mock       # force the offline rule-based provider
    python main.py --provider openai --workers 2
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from complaint_processor.batch import process_batch
from complaint_processor.config import PROVIDERS, Settings
from complaint_processor.exceptions import ProcessingError
from complaint_processor.llm import create_llm_client
from complaint_processor.logging_setup import setup_logging

logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Customer Complaint & Case Processing System")
    parser.add_argument("--data-dir", type=Path, help="Folder with input documents (default: data)")
    parser.add_argument("--output-dir", type=Path, help="Folder for results (default: output)")
    parser.add_argument("--provider", choices=PROVIDERS, help="LLM provider (default from .env / auto)")
    parser.add_argument("--workers", type=int, help="Documents processed in parallel (default: 4)")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args()


def print_summary(results) -> None:
    print("\n" + "=" * 78)
    print(f"{'DOCUMENT':<24}{'STATUS':<10}{'CATEGORY':<18}{'CASE STATUS':<20}{'ESC':<4}")
    print("-" * 78)
    for r in results:
        e = r.extraction
        print(
            f"{r.source_file[:23]:<24}{r.status:<10}"
            f"{(e.complaint_category.value if e else '-'):<18}"
            f"{(e.case_status.value if e else '-'):<20}"
            f"{('Y' if e and e.escalation_required else 'N') if e else '-':<4}"
        )
        for error in r.errors:
            print(f"    ! {error[:120]}")
    ok = sum(r.status == "SUCCESS" for r in results)
    partial = sum(r.status == "PARTIAL" for r in results)
    failed = sum(r.status == "FAILED" for r in results)
    print("=" * 78)
    print(f"Total: {len(results)} | Success: {ok} | Partial: {partial} | Failed: {failed}")


def main() -> int:
    args = parse_args()
    settings = Settings.from_env().with_overrides(
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        provider=args.provider,
        max_workers=args.workers,
        log_level=args.log_level,
    )
    setup_logging(settings.log_level, settings.output_dir / "logs")

    try:
        client = create_llm_client(settings)
        results = process_batch(settings, client)
    except (ProcessingError, ValueError) as exc:
        logger.error("%s", exc)
        return 2
    if not results:
        return 2

    print_summary(results)
    print(f"\nOutputs written to: {settings.output_dir.resolve()}")
    return 0 if all(r.status != "FAILED" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
