"""Provider-agnostic LLM interface with retry/backoff around the raw API call."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

from ..exceptions import LLMError

logger = logging.getLogger(__name__)


class LLMClient(ABC):
    """Every provider implements `_complete`; `complete` adds retries."""

    name: str = "base"

    def __init__(self, max_retries: int = 3, retry_delay_seconds: float = 1.0):
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

    @abstractmethod
    def _complete(self, *, task: str, system: str, user: str, json_mode: bool) -> str:
        """Single raw call to the provider. May raise any exception."""

    def complete(self, *, task: str, system: str, user: str, json_mode: bool = False) -> str:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return self._complete(task=task, system=system, user=user, json_mode=json_mode)
            except Exception as exc:  # provider SDKs raise many exception types
                last_error = exc
                logger.warning(
                    "[%s] %s call failed (attempt %d/%d): %s", self.name, task, attempt, self.max_retries, exc
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds * (2 ** (attempt - 1)))
        raise LLMError(f"{self.name} failed for task '{task}' after {self.max_retries} attempts: {last_error}")
