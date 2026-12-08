"""Independent source-text verification and InvoiceData construction."""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional

from backend.schemas.invoice import (
    FieldState,
    FieldValue,
    InvoiceData,
    LineItem,
    RawInvoiceExtraction,
)
from backend.validators.currencies import normalize_currency_code

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _find_source_snippet(raw_text: str, candidate: Optional[str]) -> Optional[str]:
    """Locate candidate in raw_text (exact or whitespace-normalized) and return evidence snippet."""
    if not candidate or not candidate.strip():
        return None
    needle = candidate.strip()

    idx = raw_text.lower().find(needle.lower())
    if idx != -1:
        start = max(0, idx - 15)
        end = min(len(raw_text), idx + len(needle) + 15)
        return _collapse_ws(raw_text[start:end])

    collapsed_raw = _collapse_ws(raw_text)
    collapsed_needle = _collapse_ws(needle)
    idx2 = collapsed_raw.lower().find(collapsed_needle.lower())
    if idx2 != -1:
        start = max(0, idx2 - 15)
        end = min(len(collapsed_raw), idx2 + len(collapsed_needle) + 15)
        return collapsed_raw[start:end]

    return None


def _parse_decimal(raw_val: Optional[str]) -> Optional[Decimal]:
    if not raw_val or not raw_val.strip():
        return None
    cleaned = re.sub(r"[£€$¥,\s]", "", raw_val.strip())
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _find_decimal_source(raw_text: str, dec_val: Decimal, raw_val: str) -> Optional[str]:
    """Match formatted numbers (e.g., 1,250.00 vs 1250.00) in raw_text."""
    snippet = _find_source_snippet(raw_text, raw_val)
    if snippet:
        return snippet
    plain = format(dec_val, "f")
    snippet = _find_source_snippet(raw_text, plain)
    if snippet:
        return snippet
    # Try comma-grouped integer part
    if "." in plain:
        int_part, frac_part = plain.split(".", 1)
        if int_part.lstrip("-").isdigit():
            grouped = f"{int(int_part):,}.{frac_part}"
            return _find_source_snippet(raw_text, grouped)
    elif plain.lstrip("-").isdigit():
        return _find_source_snippet(raw_text, f"{int(plain):,}")
    return None


def parse_date_iso(raw_val: Optional[str]) -> Optional[str]:
    """Parse common date formats into ISO YYYY-MM-DD."""
    if not raw_val or not raw_val.strip():
        return None
    cleaned = " ".join(raw_val.strip().split())
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _build_string_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    regex_val: Optional[str] = None,
    cross_check: bool = False,
) -> FieldValue[str]:
    if not raw_val or not raw_val.strip():
        return FieldValue[str](value=None, state=FieldState.MISSING)

    cleaned = _collapse_ws(raw_val)
    source = _find_source_snippet(raw_text, cleaned)

    if extraction_mode == "regex_fallback":
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason="Extracted using regex fallback; please verify.",
        )

    if source is None:
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Value could not be matched in extracted document text.",
        )

    if cross_check and regex_val and regex_val.strip().casefold() != cleaned.casefold():
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason=f"LLM value differs from regex heuristic ('{regex_val.strip()}').",
        )

    return FieldValue[str](value=cleaned, state=FieldState.EXTRACTED, source_text=source)


def _find_date_source(raw_text: str, iso_date: str, raw_val: str) -> Optional[str]:
    """Locate a date in raw_text across common formatting variants of iso_date."""
    for candidate in (raw_val, iso_date):
        snippet = _find_source_snippet(raw_text, candidate)
        if snippet:
            return snippet
    try:
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
    except ValueError:
        return None

    variants = (
        dt.strftime("%d/%m/%Y"),
        dt.strftime("%d-%m-%Y"),
        dt.strftime("%d.%m.%Y"),
        dt.strftime("%d/%m/%y"),
        dt.strftime("%d %b %Y"),
        dt.strftime("%d %B %Y"),
        dt.strftime("%b %d, %Y"),
        dt.strftime("%B %d, %Y"),
    )
    for variant in variants:
        snippet = _find_source_snippet(raw_text, variant)
        if snippet:
            return snippet
    return None


def _build_date_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
) -> FieldValue[str]:
    if not raw_val or not raw_val.strip():
        return FieldValue[str](value=None, state=FieldState.MISSING)

    cleaned = _collapse_ws(raw_val)
    iso = parse_date_iso(cleaned)

    if iso is None:
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=_find_source_snippet(raw_text, cleaned),
            reason="Date format could not be parsed unambiguously.",
        )

    evidence = _find_date_source(raw_text, iso, cleaned)

    if extraction_mode == "regex_fallback":
        return FieldValue[str](
            value=iso,
            state=FieldState.UNCERTAIN,
            source_text=evidence,
            reason="Extracted using regex fallback; please verify.",
        )

    if evidence is None:
        return FieldValue[str](
            value=iso,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Date could not be matched in extracted document text.",
        )

    return FieldValue[str](value=iso, state=FieldState.EXTRACTED, source_text=evidence)


def _build_currency_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    regex_val: Optional[str] = None,
) -> FieldValue[str]:
    if not raw_val or not raw_val.strip():
        return FieldValue[str](value=None, state=FieldState.MISSING)

    normalized, currency_reason = normalize_currency_code(raw_val)
    source = _find_source_snippet(raw_text, raw_val) or (
        _find_source_snippet(raw_text, normalized) if normalized else None
    )

    if currency_reason:
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason=currency_reason,
        )

    if extraction_mode == "regex_fallback":
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason="Extracted using regex fallback; please verify.",
        )

    if source is None:
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Currency could not be matched in extracted document text.",
        )

    if regex_val:
        regex_norm, _ = normalize_currency_code(regex_val)
        if regex_norm and normalized and regex_norm != normalized:
            return FieldValue[str](
                value=normalized,
                state=FieldState.UNCERTAIN,
                source_text=source,
                reason=f"LLM currency differs from regex heuristic ('{regex_norm}').",
            )

    return FieldValue[str](value=normalized, state=FieldState.EXTRACTED, source_text=source)


def _build_decimal_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    regex_val: Optional[str] = None,
    cross_check: bool = False,
) -> FieldValue[Decimal]:
    if not raw_val or not raw_val.strip():
        return FieldValue[Decimal](value=None, state=FieldState.MISSING)

    dec_val = _parse_decimal(raw_val)
    if dec_val is None:
        return FieldValue[Decimal](
            value=None,
            state=FieldState.UNCERTAIN,
            source_text=_find_source_snippet(raw_text, raw_val),
            reason=f"Could not parse '{raw_val.strip()}' as a decimal number.",
        )

    source = _find_decimal_source(raw_text, dec_val, raw_val)

    if extraction_mode == "regex_fallback":
        return FieldValue[Decimal](
            value=dec_val,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason="Extracted using regex fallback; please verify.",
        )

    if source is None:
        return FieldValue[Decimal](
            value=dec_val,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Numeric value could not be matched in extracted document text.",
        )

    if cross_check and regex_val:
        regex_dec = _parse_decimal(regex_val)
        if regex_dec is not None and regex_dec != dec_val:
            return FieldValue[Decimal](
                value=dec_val,
                state=FieldState.UNCERTAIN,
                source_text=source,
                reason=f"LLM amount differs from regex heuristic ('{regex_dec}').",
            )

    return FieldValue[Decimal](value=dec_val, state=FieldState.EXTRACTED, source_text=source)


def build_verified_invoice(
    raw: RawInvoiceExtraction,
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    regex_reference: Optional[RawInvoiceExtraction] = None,
) -> InvoiceData:
    """
    Independently verify RawInvoiceExtraction against raw_text and construct
    the wrapped InvoiceData with deterministic FieldState and source_text evidence.
    """
    ref = regex_reference

    line_items: list[LineItem] = []
    for item in raw.line_items:
        line_items.append(
            LineItem(
                description=_build_string_field(item.description, raw_text, extraction_mode),
                quantity=_build_decimal_field(item.quantity, raw_text, extraction_mode),
                unit_price=_build_decimal_field(item.unit_price, raw_text, extraction_mode),
                line_total=_build_decimal_field(item.line_total, raw_text, extraction_mode),
            )
        )

    return InvoiceData(
        vendor_name=_build_string_field(raw.vendor_name, raw_text, extraction_mode),
        invoice_number=_build_string_field(
            raw.invoice_number,
            raw_text,
            extraction_mode,
            regex_val=ref.invoice_number if ref else None,
            cross_check=True,
        ),
        invoice_date=_build_date_field(raw.invoice_date, raw_text, extraction_mode),
        due_date=_build_date_field(raw.due_date, raw_text, extraction_mode),
        po_number=_build_string_field(raw.po_number, raw_text, extraction_mode),
        currency=_build_currency_field(
            raw.currency,
            raw_text,
            extraction_mode,
            regex_val=ref.currency if ref else None,
        ),
        line_items=line_items,
        subtotal=_build_decimal_field(raw.subtotal, raw_text, extraction_mode),
        tax_amount=_build_decimal_field(raw.tax_amount, raw_text, extraction_mode),
        discount=_build_decimal_field(raw.discount, raw_text, extraction_mode),
        grand_total=_build_decimal_field(
            raw.grand_total,
            raw_text,
            extraction_mode,
            regex_val=ref.grand_total if ref else None,
            cross_check=True,
        ),
    )
