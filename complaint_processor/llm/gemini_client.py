"""Google Gemini provider (google-genai SDK)."""

from __future__ import annotations

from .base import LLMClient


class GeminiClient(LLMClient):
    name = "gemini"

    def __init__(self, api_key: str, model: str, **kwargs):
        super().__init__(**kwargs)
        from google import genai  # imported lazily so the package is optional
        from google.genai import types

        self._client = genai.Client(api_key=api_key)
        self._types = types
        self._model = model

    def _complete(self, *, task: str, system: str, user: str, json_mode: bool) -> str:
        config = self._types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        response = self._client.models.generate_content(model=self._model, contents=user, config=config)
        return response.text or ""
