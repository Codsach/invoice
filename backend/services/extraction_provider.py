"""Swappable ExtractionProvider interface and Gemini implementation."""

import asyncio
from abc import ABC, abstractmethod

from google import genai
from google.genai import types

from backend.config import settings
from backend.schemas.invoice import RawInvoiceExtraction

_EXTRACTION_PROMPT = """You are an invoice data extraction assistant.
Extract structured fields from the provided invoice text into the JSON schema.
Rules:
- Return null for any field not clearly present in the text. Do not guess or calculate missing totals.
- Preserve dates as written or in YYYY-MM-DD format.
- Preserve currency as an ISO 4217 code if written (e.g., GBP, EUR, USD, JPY) or the exact symbol shown.
- Preserve monetary amounts as plain numeric strings without currency symbols (e.g., "1250.00").
- Only include line items that appear in the invoice text.
"""


class ExtractionProviderError(Exception):
    """Raised when an AI extraction provider is unavailable, times out, or returns invalid output."""


class ExtractionProvider(ABC):
    """Abstract interface for structured invoice extraction."""

    @abstractmethod
    async def extract(self, raw_text: str) -> RawInvoiceExtraction:
        """Extract raw unverified invoice fields from document text."""


class GeminiExtractionProvider(ExtractionProvider):
    """Initial AI provider backed by Google Gemini structured JSON output."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._model = model if model is not None else settings.gemini_model

    def _call_gemini_sync(self, raw_text: str) -> RawInvoiceExtraction:
        client = genai.Client(api_key=self._api_key)
        response = client.models.generate_content(
            model=self._model,
            contents=f"{_EXTRACTION_PROMPT}\n\n--- INVOICE TEXT ---\n{raw_text}",
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=RawInvoiceExtraction,
            ),
        )
        if not response.text:
            raise ExtractionProviderError("Gemini returned an empty response.")
        return RawInvoiceExtraction.model_validate_json(response.text)

    async def extract(self, raw_text: str) -> RawInvoiceExtraction:
        if not self._api_key:
            raise ExtractionProviderError("GEMINI_API_KEY is not configured.")
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._call_gemini_sync, raw_text),
                timeout=settings.llm_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise ExtractionProviderError("Gemini extraction timed out.") from exc
        except ExtractionProviderError:
            raise
        except Exception as exc:
            raise ExtractionProviderError(f"Gemini extraction failed: {type(exc).__name__}") from exc
