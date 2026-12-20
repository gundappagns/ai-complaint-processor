"""Central configuration. All tunables come from environment variables / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

PROVIDERS = ("auto", "openai", "gemini", "ollama", "mock")


@dataclass(frozen=True)
class Settings:
    provider: str = "auto"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    data_dir: Path = Path("data")
    output_dir: Path = Path("output")
    max_workers: int = 4
    max_retries: int = 3  # API-level retries (network/rate limit)
    max_output_attempts: int = 3  # re-asks when JSON/schema validation fails
    retry_delay_seconds: float = 1.0
    max_document_chars: int = 20000
    log_level: str = "INFO"
    company_name: str = "Acme Customer Care"
    max_upload_mb: int = 5  # largest file accepted by the API / web apps
    api_token: str = ""  # if set, the REST API requires this in an X-API-Key header

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        env = os.environ.get
        return cls(
            provider=env("LLM_PROVIDER", "auto").strip().lower(),
            openai_api_key=env("OPENAI_API_KEY", "").strip(),
            openai_model=env("OPENAI_MODEL", cls.openai_model),
            gemini_api_key=env("GEMINI_API_KEY", "").strip(),
            gemini_model=env("GEMINI_MODEL", cls.gemini_model),
            ollama_host=env("OLLAMA_HOST", cls.ollama_host).strip().rstrip("/"),
            ollama_model=env("OLLAMA_MODEL", cls.ollama_model).strip(),
            data_dir=Path(env("DATA_DIR", "data")),
            output_dir=Path(env("OUTPUT_DIR", "output")),
            max_workers=max(1, int(env("MAX_WORKERS", "4"))),
            max_retries=int(env("MAX_RETRIES", "3")),
            max_document_chars=int(env("MAX_DOCUMENT_CHARS", "20000")),
            log_level=env("LOG_LEVEL", "INFO").upper(),
            company_name=env("COMPANY_NAME", cls.company_name),
            max_upload_mb=max(1, int(env("MAX_UPLOAD_MB", "5"))),
            api_token=env("API_TOKEN", "").strip(),
        )

    def with_overrides(self, **kwargs) -> "Settings":
        """Return a copy with non-None overrides applied (used by the CLI)."""
        return replace(self, **{k: v for k, v in kwargs.items() if v is not None})

    def resolved_provider(self) -> str:
        """Resolve 'auto' to a concrete provider based on available API keys."""
        if self.provider != "auto":
            return self.provider
        if self.openai_api_key:
            return "openai"
        if self.gemini_api_key:
            return "gemini"
        return "mock"
