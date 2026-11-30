import asyncio
from typing import Any

from google import genai
from google.genai import types

from app.core.config import get_settings


class GeminiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing from environment configuration."""


class GeminiClient:
    """Wrapper around the official google-genai SDK."""

    def is_configured(self) -> bool:
        return bool(get_settings().GEMINI_API_KEY.strip())

    def _client(self) -> genai.Client:
        settings = get_settings()
        api_key = settings.GEMINI_API_KEY.strip()
        if not api_key:
            raise GeminiNotConfiguredError(
                "GEMINI_API_KEY is not configured. Add it to .env to enable AI generation."
            )
        return genai.Client(api_key=api_key)

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
    ) -> str:
        settings = get_settings()
        client = self._client()

        def _call() -> str:
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
            return (response.text or "").strip()

        return await asyncio.to_thread(_call)

    async def analyze_media(
        self,
        *,
        prompt: str,
        data: bytes,
        mime_type: str,
    ) -> str:
        """Transcribe audio or understand images/documents using Gemini multimodal."""
        settings = get_settings()
        client = self._client()

        def _call() -> str:
            part = types.Part.from_bytes(data=data, mime_type=mime_type)
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=[part, prompt],
            )
            return (response.text or "").strip()

        return await asyncio.to_thread(_call)

    async def embed_text(self, text: str) -> list[float]:
        """Generate a 768-dimension embedding vector via Gemini Embeddings API."""
        settings = get_settings()
        client = self._client()

        def _call() -> list[float]:
            response = client.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=text,
            )
            if response.embeddings:
                return list(response.embeddings[0].values)
            return []

        return await asyncio.to_thread(_call)


gemini_client = GeminiClient()
