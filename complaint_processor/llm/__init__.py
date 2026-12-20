"""LLM provider factory."""

from __future__ import annotations

import logging

from ..config import Settings
from .base import LLMClient
from .mock_client import MockClient

logger = logging.getLogger(__name__)


def create_llm_client(settings: Settings) -> LLMClient:
    provider = settings.resolved_provider()
    common = {"max_retries": settings.max_retries, "retry_delay_seconds": settings.retry_delay_seconds}

    if provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("LLM_PROVIDER=openai but OPENAI_API_KEY is not set")
        from .openai_client import OpenAIClient

        logger.info("Using OpenAI model %s", settings.openai_model)
        return OpenAIClient(settings.openai_api_key, settings.openai_model, **common)

    if provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("LLM_PROVIDER=gemini but GEMINI_API_KEY is not set")
        from .gemini_client import GeminiClient

        logger.info("Using Gemini model %s", settings.gemini_model)
        return GeminiClient(settings.gemini_api_key, settings.gemini_model, **common)

    if provider == "ollama":
        from .ollama_client import OllamaClient

        logger.info("Using local Ollama model %s at %s", settings.ollama_model, settings.ollama_host)
        return OllamaClient(settings.ollama_host, settings.ollama_model, **common)

    if provider == "mock":
        logger.warning(
            "Using the offline MOCK provider (rule-based, not a real LLM). "
            "Set OPENAI_API_KEY or GEMINI_API_KEY for real LLM output."
        )
        return MockClient(company_name=settings.company_name, **common)

    raise ValueError(f"Unknown LLM_PROVIDER '{provider}'")
