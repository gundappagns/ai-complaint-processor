"""The three AI tasks. Each is a small, independently testable function.

All tasks share `_structured_call`, which parses the LLM output as JSON,
validates it with Pydantic and, if that fails, re-asks the model once more
with the exact error message (up to `max_attempts` times).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Callable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from . import prompts
from .exceptions import StructuredOutputError
from .llm.base import LLMClient
from .models import CaseExtraction, CaseSummary, CustomerEmail

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)
_PLACEHOLDER_RE = re.compile(r"\[[A-Za-z][A-Za-z _-]{1,30}\]")
_EMAIL_IN_TEXT_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def parse_json_object(raw: str) -> dict:
    """Parse model output into a dict, tolerating markdown code fences."""
    cleaned = _FENCE_RE.sub("", raw.strip()).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM output is JSON but not an object")
    return data


def _structured_call(
    client: LLMClient,
    *,
    task: str,
    system: str,
    user: str,
    model_cls: Type[T],
    max_attempts: int = 3,
    post_validate: Optional[Callable[[T], None]] = None,
) -> T:
    prompt = user
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        raw = client.complete(task=task, system=system, user=prompt, json_mode=True)
        try:
            obj = model_cls.model_validate(parse_json_object(raw))
            if post_validate:
                post_validate(obj)
            return obj
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = str(exc)
            logger.warning("%s output invalid (attempt %d/%d): %s", task, attempt, max_attempts, last_error[:300])
            prompt = (
                f"{user}\n\nYour previous answer was rejected:\n{last_error[:800]}\n"
                "Return corrected raw JSON only."
            )
    raise StructuredOutputError(f"'{task}' did not produce valid output after {max_attempts} attempts: {last_error[:300]}")


def extract_case(client: LLMClient, document_text: str, max_attempts: int = 3) -> CaseExtraction:
    return _structured_call(
        client,
        task="extraction",
        system=prompts.EXTRACTION_SYSTEM,
        user=prompts.extraction_user_prompt(document_text),
        model_cls=CaseExtraction,
        max_attempts=max_attempts,
    )


def _check_email_is_grounded(document_text: str, extraction: CaseExtraction):
    """Guardrail: reject emails with placeholders or contact details not in the source."""
    known = document_text.lower() + " " + (extraction.email or "").lower()

    def check(email: CustomerEmail) -> None:
        if _PLACEHOLDER_RE.search(email.body) or _PLACEHOLDER_RE.search(email.subject):
            raise ValueError("Email contains an unfilled placeholder like [Name]; remove all placeholders.")
        for address in _EMAIL_IN_TEXT_RE.findall(email.body):
            if address.lower() not in known:
                raise ValueError(f"Email mentions '{address}', which is not in the source document; remove it.")

    return check


def generate_customer_email(
    client: LLMClient,
    document_text: str,
    extraction: CaseExtraction,
    company_name: str,
    max_attempts: int = 3,
) -> CustomerEmail:
    return _structured_call(
        client,
        task="email",
        system=prompts.email_system(company_name),
        user=prompts.email_user_prompt(document_text, extraction),
        model_cls=CustomerEmail,
        max_attempts=max_attempts,
        post_validate=_check_email_is_grounded(document_text, extraction),
    )


def generate_case_summary(
    client: LLMClient, document_text: str, extraction: CaseExtraction, max_attempts: int = 3
) -> CaseSummary:
    return _structured_call(
        client,
        task="summary",
        system=prompts.SUMMARY_SYSTEM,
        user=prompts.summary_user_prompt(document_text, extraction),
        model_cls=CaseSummary,
        max_attempts=max_attempts,
    )
