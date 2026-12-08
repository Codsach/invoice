"""Swappable ExtractionProvider interface and Gemini implementation."""

import asyncio
from abc import ABC, abstractmethod

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from backend.config import settings
from backend.schemas.invoice import RawInvoiceExtraction

_EXTRACTION_PROMPT = """You are an invoice data extraction assistant.
Extract structured fields from the provided invoice text into the JSON schema.

Header fields to extract:
- vendor_name
- invoice_number
- invoice_date
- due_date
- po_number
- currency
- subtotal
- discount
- tax_amount
- grand_total

Line items to extract (for every visible row in the line-item table, preserving row relationships):
- description
- quantity
- unit_price
- line_total

Common label variations (use only to recognize labels that are present, never to invent missing values):
- Grand total: "Grand Total", "Total", "Total Amount", "Total Payable", "Amount Due", "Net Payable", "Invoice Total"
- Subtotal: "Subtotal", "Sub Total", "Taxable Amount"
- Tax (tax_amount): "GST", "CGST", "SGST", "IGST", "VAT", "Tax Amount"
- Line-item headings: Description / Particulars / Item Description; Qty / Quantity / Units; Unit Price / Rate / Price; Amount / Line Total / Total

Rules:
- Return null for any field not clearly present in the text. Do not guess, infer, or calculate missing totals.
- Keep each line item's description, quantity, unit_price, and line_total strictly aligned to its own table row.
- Preserve dates as written or in YYYY-MM-DD format.
- Preserve currency as an ISO 4217 code if written (e.g., INR, GBP, EUR, USD, JPY) or the exact symbol shown.
- Preserve monetary amounts as plain numeric strings without currency symbols or ISO prefixes (e.g., "6395.60").
"""


class ExtractionProviderError(Exception):
    """Raised when an AI extraction provider is unavailable, times out, or returns invalid output."""

    def __init__(self, message: str, reason_code: str = "AI_ERROR") -> None:
        self.reason_code = reason_code
        super().__init__(message)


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
            raise ExtractionProviderError("GEMINI_API_KEY is not configured.", reason_code="NOT_CONFIGURED")

        last_exc: Exception | None = None
        backoff_seconds = (0.5, 1.5)
        for attempt in range(3):
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(self._call_gemini_sync, raw_text),
                    timeout=settings.llm_timeout_seconds,
                )
            except genai_errors.ServerError as exc:
                last_exc = exc
                code = getattr(exc, "code", 503)
                status = getattr(exc, "status", "SERVER_ERROR")
                if attempt < len(backoff_seconds):
                    await asyncio.sleep(backoff_seconds[attempt])
                    continue
                raise ExtractionProviderError(
                    f"Gemini returned {code} {status}.",
                    reason_code=f"GEMINI_{code}_{status}",
                ) from exc
            except genai_errors.ClientError as exc:
                code = getattr(exc, "code", 400)
                status = getattr(exc, "status", "CLIENT_ERROR")
                raise ExtractionProviderError(
                    f"Gemini rejected the request ({code} {status}).",
                    reason_code=f"GEMINI_{code}_{status}",
                ) from exc
            except ValidationError as exc:
                raise ExtractionProviderError(
                    "Gemini response failed Pydantic schema validation.",
                    reason_code="SCHEMA_VALIDATION_ERROR",
                ) from exc
            except asyncio.TimeoutError as exc:
                last_exc = exc
                if attempt == 0:
                    continue
                raise ExtractionProviderError(
                    f"Gemini timed out after {settings.llm_timeout_seconds}s.",
                    reason_code="GEMINI_TIMEOUT",
                ) from exc
            except ExtractionProviderError:
                raise
            except Exception as exc:
                raise ExtractionProviderError(
                    f"Gemini extraction failed ({type(exc).__name__}).",
                    reason_code=f"GEMINI_{type(exc).__name__}",
                ) from exc

        raise ExtractionProviderError(
            f"Gemini extraction failed ({type(last_exc).__name__ if last_exc else 'Unknown'}).",
            reason_code="GEMINI_UNKNOWN",
        )
