"""SmartDocs Invoice Verification Backend."""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

from fastapi import Depends, FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import settings
from backend.duplicate_detection.matcher import detect_duplicates
from backend.duplicate_detection.normalize import build_normalized_keys
from backend.schemas.checks import Outcome
from backend.schemas.invoice import FieldState, FieldValue, InvoiceData, LineItem
from backend.schemas.responses import (
    CorrectedFieldsInput,
    ErrorResponse,
    InvoiceProcessResponse,
    VerifyRequest,
)
from backend.services.evidence import build_verified_invoice, parse_date_detailed
from backend.services.extraction_provider import (
    ExtractionProvider,
    ExtractionProviderError,
    GeminiExtractionProvider,
)
from backend.services.file_validator import (
    FileValidationError,
    read_and_validate_upload,
)
from backend.services.regex_fallback import extract_with_regex
from backend.services.tempfiles import managed_temp_file
from backend.services.text_extractor import (
    TextExtractionError,
    extract_document_text,
)
from backend.storage.registry_base import RegistryRecord, RegistryRepository
from backend.storage.registry_memory import InMemoryRegistryRepository
from backend.storage.registry_sqlite import SQLiteRegistryRepository
from backend.validators.currencies import normalize_currency_code
from backend.validators.financial import determine_outcome, run_financial_checks

logger = logging.getLogger("smartdocs")

app = FastAPI(
    title="SmartDocs Invoice Verification API",
    version="0.1.0",
    description="Prototype API for invoice extraction, deterministic validation, and duplicate detection.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class AppError(Exception):
    """Structured domain error mapped to consistent { code, message } responses."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    payload = ErrorResponse(code=exc.code, message=exc.message)
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())


_registry_instance: Optional[RegistryRepository] = None


def get_registry() -> RegistryRepository:
    global _registry_instance
    if _registry_instance is None:
        if settings.registry_mode == "sqlite":
            _registry_instance = SQLiteRegistryRepository(settings.sqlite_path)
        else:
            _registry_instance = InMemoryRegistryRepository()
    return _registry_instance


def get_extraction_provider() -> ExtractionProvider:
    return GeminiExtractionProvider()


def _apply_str_correction(existing: FieldValue[str], new_raw: Optional[str]) -> FieldValue[str]:
    if new_raw is None:
        return existing
    cleaned = " ".join(new_raw.strip().split())
    if not cleaned:
        if existing.value is None:
            return existing
        return FieldValue[str](
            value=None,
            state=FieldState.MISSING,
            source_text=existing.source_text,
            reason="Cleared by clerk during review.",
        )
    if existing.value == cleaned:
        return existing
    return FieldValue[str](
        value=cleaned,
        state=FieldState.CORRECTED,
        source_text=existing.source_text,
        reason="Corrected by clerk during review.",
    )


def _apply_date_correction(existing: FieldValue[str], new_raw: Optional[str]) -> FieldValue[str]:
    if new_raw is None:
        return existing
    cleaned = " ".join(new_raw.strip().split())
    if not cleaned:
        if existing.value is None:
            return existing
        return FieldValue[str](
            value=None,
            state=FieldState.MISSING,
            source_text=existing.source_text,
            reason="Cleared by clerk during review.",
        )
    parsed = parse_date_detailed(cleaned)
    if parsed.iso_date is None:
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=existing.source_text,
            reason=parsed.reason or "Date could not be parsed.",
        )
    iso = parsed.iso_date
    if existing.value == iso and existing.state != FieldState.UNCERTAIN:
        return existing
    return FieldValue[str](
        value=iso,
        state=FieldState.CORRECTED,
        source_text=existing.source_text,
        reason="Corrected by clerk during review.",
    )


def _apply_currency_correction(existing: FieldValue[str], new_raw: Optional[str]) -> FieldValue[str]:
    if new_raw is None:
        return existing
    cleaned = new_raw.strip()
    if not cleaned:
        if existing.value is None:
            return existing
        return FieldValue[str](
            value=None,
            state=FieldState.MISSING,
            source_text=existing.source_text,
            reason="Cleared by clerk during review.",
        )
    normalized, reason = normalize_currency_code(cleaned)
    if reason:
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=existing.source_text,
            reason=reason,
        )
    if existing.value == normalized and existing.state != FieldState.UNCERTAIN:
        return existing
    return FieldValue[str](
        value=normalized,
        state=FieldState.CORRECTED,
        source_text=existing.source_text,
        reason="Corrected by clerk during review.",
    )


def _apply_decimal_correction(
    existing: FieldValue[Decimal],
    new_raw: Optional[str],
) -> FieldValue[Decimal]:
    if new_raw is None:
        return existing
    cleaned = new_raw.strip().replace(",", "")
    if not cleaned:
        if existing.value is None:
            return existing
        return FieldValue[Decimal](
            value=None,
            state=FieldState.MISSING,
            source_text=existing.source_text,
            reason="Cleared by clerk during review.",
        )
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return FieldValue[Decimal](
            value=None,
            state=FieldState.UNCERTAIN,
            source_text=existing.source_text,
            reason=f"Could not parse '{cleaned}' as a decimal number.",
        )
    if existing.value == dec and existing.state != FieldState.UNCERTAIN:
        return existing
    return FieldValue[Decimal](
        value=dec,
        state=FieldState.CORRECTED,
        source_text=existing.source_text,
        reason="Corrected by clerk during review.",
    )


def _apply_corrections(invoice: InvoiceData, edits: CorrectedFieldsInput) -> InvoiceData:
    updated_items = invoice.line_items
    if edits.line_items is not None:
        updated_items = []
        for idx, item_edit in enumerate(edits.line_items):
            prev = (
                invoice.line_items[idx]
                if idx < len(invoice.line_items)
                else LineItem(
                    description=FieldValue[str](value=None, state=FieldState.MISSING),
                    quantity=FieldValue[Decimal](value=None, state=FieldState.MISSING),
                    unit_price=FieldValue[Decimal](value=None, state=FieldState.MISSING),
                    line_total=FieldValue[Decimal](value=None, state=FieldState.MISSING),
                )
            )
            updated_items.append(
                LineItem(
                    description=_apply_str_correction(prev.description, item_edit.description),
                    quantity=_apply_decimal_correction(prev.quantity, item_edit.quantity),
                    unit_price=_apply_decimal_correction(prev.unit_price, item_edit.unit_price),
                    line_total=_apply_decimal_correction(prev.line_total, item_edit.line_total),
                )
            )

    return InvoiceData(
        vendor_name=_apply_str_correction(invoice.vendor_name, edits.vendor_name),
        invoice_number=_apply_str_correction(invoice.invoice_number, edits.invoice_number),
        invoice_date=_apply_date_correction(invoice.invoice_date, edits.invoice_date),
        due_date=_apply_date_correction(invoice.due_date, edits.due_date),
        po_number=_apply_str_correction(invoice.po_number, edits.po_number),
        currency=_apply_currency_correction(invoice.currency, edits.currency),
        line_items=updated_items,
        subtotal=_apply_decimal_correction(invoice.subtotal, edits.subtotal),
        tax_amount=_apply_decimal_correction(invoice.tax_amount, edits.tax_amount),
        discount=_apply_decimal_correction(invoice.discount, edits.discount),
        grand_total=_apply_decimal_correction(invoice.grand_total, edits.grand_total),
    )


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness endpoint used by the frontend to wake a sleeping free-tier host."""
    return {
        "status": "ok",
        "registry_mode": settings.registry_mode,
    }


@app.post("/api/invoices/process", response_model=InvoiceProcessResponse)
async def process_invoice(
    file: UploadFile = File(...),
    registry: RegistryRepository = Depends(get_registry),
    provider: ExtractionProvider = Depends(get_extraction_provider),
) -> InvoiceProcessResponse:
    """Process an uploaded invoice (PDF/PNG/JPG), validate, check duplicates, and register."""
    try:
        validated = await read_and_validate_upload(file)
    except FileValidationError as exc:
        raise AppError(exc.status_code, exc.code, exc.message) from exc

    suffix = ".pdf" if validated.file_kind == "pdf" else f".{validated.file_kind}"

    async def _run_pipeline() -> InvoiceProcessResponse:
        with managed_temp_file(validated.data, suffix=suffix) as temp_path:
            try:
                doc_text = await asyncio.to_thread(
                    extract_document_text, temp_path, validated.file_kind
                )
            except TextExtractionError as exc:
                raise AppError(exc.status_code, exc.code, exc.message) from exc

        raw_text = doc_text.raw_text
        regex_result = extract_with_regex(raw_text)
        extraction_mode = "llm"
        notice: Optional[str] = None

        try:
            raw_extraction = await provider.extract(raw_text)
        except ExtractionProviderError as exc:
            raw_extraction = regex_result
            extraction_mode = "regex_fallback"
            logger.warning(
                "AI extraction failed (reason=%s); falling back to regex.",
                exc.reason_code,
            )
            notice = (
                f"AI extraction unavailable ({exc}); regex fallback was used. "
                "Please verify all extracted fields carefully."
            )

        invoice = build_verified_invoice(
            raw=raw_extraction,
            raw_text=raw_text,
            extraction_mode=extraction_mode,
            regex_reference=regex_result if extraction_mode == "llm" else None,
        )
        checks = run_financial_checks(invoice)

        invoice_id = str(uuid.uuid4())
        keys = build_normalized_keys(invoice)
        other_records = registry.list_other(exclude_id=invoice_id)
        duplicate_result = detect_duplicates(keys, validated.sha256, other_records)
        outcome = determine_outcome(invoice, checks, duplicate_result)

        now = datetime.now(timezone.utc)
        record = RegistryRecord(
            id=invoice_id,
            created_at=now,
            updated_at=now,
            status="checks_passed" if outcome == Outcome.CHECKS_PASSED else "needs_review",
            file_sha256=validated.sha256,
            extraction_mode=extraction_mode,
            notice=notice,
            invoice=invoice,
            keys=keys,
        )
        registry.insert(record)
        logger.info("Processed invoice id=%s mode=%s outcome=%s", invoice_id, extraction_mode, outcome.value)

        return InvoiceProcessResponse(
            id=invoice_id,
            extraction_mode=extraction_mode,
            notice=notice,
            invoice=invoice,
            checks=checks,
            duplicate_result=duplicate_result,
            outcome=outcome,
        )

    try:
        return await asyncio.wait_for(_run_pipeline(), timeout=settings.processing_timeout_seconds)
    except asyncio.TimeoutError as exc:
        raise AppError(
            504,
            "PROCESSING_TIMEOUT",
            "Invoice processing exceeded the maximum allowed time limit.",
        ) from exc


@app.post("/api/invoices/verify", response_model=InvoiceProcessResponse)
async def verify_invoice(
    payload: VerifyRequest,
    registry: RegistryRepository = Depends(get_registry),
) -> InvoiceProcessResponse:
    """Apply clerk corrections to an existing invoice record and re-run validation/duplicates."""
    record = registry.get(payload.id)
    if record is None:
        raise AppError(404, "INVOICE_NOT_FOUND", "Invoice record was not found in the registry.")

    updated_invoice = _apply_corrections(record.invoice, payload.corrected_fields)
    updated_keys = build_normalized_keys(updated_invoice)
    checks = run_financial_checks(updated_invoice)
    other_records = registry.list_other(exclude_id=record.id)
    duplicate_result = detect_duplicates(updated_keys, record.file_sha256, other_records)
    outcome = determine_outcome(updated_invoice, checks, duplicate_result)

    updated_record = record.model_copy(
        update={
            "updated_at": datetime.now(timezone.utc),
            "status": "checks_passed" if outcome == Outcome.CHECKS_PASSED else "needs_review",
            "invoice": updated_invoice,
            "keys": updated_keys,
        }
    )
    registry.update(updated_record)
    logger.info("Verified invoice id=%s outcome=%s", record.id, outcome.value)

    return InvoiceProcessResponse(
        id=record.id,
        extraction_mode=record.extraction_mode,
        notice=record.notice,
        invoice=updated_invoice,
        checks=checks,
        duplicate_result=duplicate_result,
        outcome=outcome,
    )


@app.delete("/api/registry")
async def reset_registry(
    registry: RegistryRepository = Depends(get_registry),
) -> dict[str, str]:
    """Clear all records from the registry for testing/demo resets."""
    if not settings.enable_registry_reset:
        raise AppError(
            403,
            "REGISTRY_RESET_DISABLED",
            "Registry reset is disabled in this environment.",
        )
    registry.clear()
    return {"status": "cleared"}
