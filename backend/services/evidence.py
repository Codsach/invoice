"""Independent source-text verification and InvoiceData construction."""

import re
from dataclasses import dataclass
from datetime import date, datetime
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

_ISO_DATE_SHAPE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_NUMERIC_DMY_SHAPE_RE = re.compile(r"^(\d{1,2})([/\-.])(\d{1,2})\2(\d{2,4})$")
_MONTH_NAME_SHAPE_RE = re.compile(r"^(\d{1,2})[-/\s]+([A-Za-z]{3,9})[-/\s]+(\d{4})$")
_OTHER_NAMED_FORMATS = ("%b %d, %Y", "%B %d, %Y")


@dataclass(frozen=True)
class DateParseResult:
    iso_date: Optional[str]
    status: Literal["valid", "ambiguous", "invalid_calendar_date", "unsupported_format"]
    reason: Optional[str] = None


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


def _find_source_snippet(
    raw_text: str,
    candidate: Optional[str],
    expected_labels: tuple[str, ...] = (),
) -> Optional[str]:
    """
    Locate candidate within a single line of raw_text (never crossing newlines
    into neighbouring fields). When expected_labels are given, prefer a line
    that contains both a matching label and the candidate value.
    """
    if not candidate or not candidate.strip():
        return None
    needle = _collapse_ws(candidate)
    needle_lower = needle.lower()

    lines = [_collapse_ws(ln) for ln in raw_text.splitlines() if ln.strip()]
    ordered_lines = lines
    if expected_labels:
        labeled = [
            ln for ln in lines if any(lbl in ln.lower() for lbl in expected_labels)
        ]
        unlabeled = [ln for ln in lines if ln not in labeled]
        ordered_lines = labeled + unlabeled

    for line in ordered_lines:
        idx = line.lower().find(needle_lower)
        if idx != -1:
            if len(line) <= 90:
                return line
            start = max(0, idx - 25)
            end = min(len(line), idx + len(needle) + 25)
            return line[start:end].strip()

    return None


def _has_label_in_source(source: Optional[str], expected_labels: tuple[str, ...]) -> bool:
    if not source or not expected_labels:
        return False
    lower = source.lower()
    return any(lbl in lower for lbl in expected_labels)


def _parse_decimal(raw_val: Optional[str]) -> Optional[Decimal]:
    if not raw_val or not raw_val.strip():
        return None
    cleaned = re.sub(r"[£€$¥₹,\s]", "", raw_val.strip())
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _find_decimal_source(
    raw_text: str,
    dec_val: Decimal,
    raw_val: str,
    expected_labels: tuple[str, ...] = (),
) -> Optional[str]:
    """Match formatted numbers (e.g., 1,250.00 vs 1250.00) on a single line of raw_text."""
    snippet = _find_source_snippet(raw_text, raw_val, expected_labels=expected_labels)
    if snippet:
        return snippet
    plain = format(dec_val, "f")
    snippet = _find_source_snippet(raw_text, plain, expected_labels=expected_labels)
    if snippet:
        return snippet
    # Try comma-grouped integer part
    if "." in plain:
        int_part, frac_part = plain.split(".", 1)
        if int_part.lstrip("-").isdigit():
            grouped = f"{int(int_part):,}.{frac_part}"
            return _find_source_snippet(raw_text, grouped, expected_labels=expected_labels)
    elif plain.lstrip("-").isdigit():
        return _find_source_snippet(raw_text, f"{int(plain):,}", expected_labels=expected_labels)
    return None


def parse_date_detailed(raw_val: Optional[str]) -> DateParseResult:
    """
    Parse supported date formats into ISO YYYY-MM-DD while distinguishing:
    - valid (unambiguous)
    - ambiguous (numeric DD/MM vs MM/DD where both <= 12; assumes DD/MM/YYYY)
    - invalid_calendar_date (matches a date shape but invalid calendar day/month)
    - unsupported_format (does not match any supported format)
    """
    if not raw_val or not raw_val.strip():
        return DateParseResult(iso_date=None, status="unsupported_format", reason="Date is empty.")

    cleaned = " ".join(raw_val.strip().split())

    iso_m = _ISO_DATE_SHAPE_RE.match(cleaned)
    if iso_m:
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        try:
            return DateParseResult(iso_date=date(y, m, d).isoformat(), status="valid")
        except ValueError:
            return DateParseResult(
                iso_date=None,
                status="invalid_calendar_date",
                reason=f"'{cleaned}' is not a valid calendar date.",
            )

    num_m = _NUMERIC_DMY_SHAPE_RE.match(cleaned)
    if num_m:
        first = int(num_m.group(1))
        second = int(num_m.group(3))
        year_raw = num_m.group(4)
        year = int(year_raw) + (2000 if len(year_raw) == 2 else 0)
        try:
            parsed = date(year, second, first)
        except ValueError:
            return DateParseResult(
                iso_date=None,
                status="invalid_calendar_date",
                reason=f"'{cleaned}' is not a valid calendar date.",
            )
        iso = parsed.isoformat()
        if 1 <= first <= 12 and 1 <= second <= 12 and first != second:
            return DateParseResult(
                iso_date=iso,
                status="ambiguous",
                reason=(
                    f"Numeric date '{cleaned}' is ambiguous (DD/MM vs MM/DD); "
                    f"assumed DD/MM/YYYY ({iso}). Please verify."
                ),
            )
        return DateParseResult(iso_date=iso, status="valid")

    mon_m = _MONTH_NAME_SHAPE_RE.match(cleaned)
    if mon_m:
        day_str, month_str, year_str = mon_m.group(1), mon_m.group(2), mon_m.group(3)
        normalized_str = f"{int(day_str):02d}-{month_str}-{year_str}"
        for fmt in ("%d-%b-%Y", "%d-%B-%Y"):
            try:
                iso = datetime.strptime(normalized_str, fmt).strftime("%Y-%m-%d")
                return DateParseResult(iso_date=iso, status="valid")
            except ValueError:
                continue
        return DateParseResult(
            iso_date=None,
            status="invalid_calendar_date",
            reason=f"'{cleaned}' is not a valid calendar date.",
        )

    for fmt in _OTHER_NAMED_FORMATS:
        try:
            iso = datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
            return DateParseResult(iso_date=iso, status="valid")
        except ValueError:
            continue

    return DateParseResult(
        iso_date=None,
        status="unsupported_format",
        reason=(
            f"'{cleaned}' is in an unsupported date format "
            "(expected YYYY-MM-DD, DD-MMM-YYYY, DD/MM/YYYY, or DD-MM-YYYY)."
        ),
    )


def parse_date_iso(raw_val: Optional[str]) -> Optional[str]:
    """Parse supported date formats into ISO YYYY-MM-DD."""
    return parse_date_detailed(raw_val).iso_date


def _build_string_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    regex_val: Optional[str] = None,
    cross_check: bool = False,
    expected_labels: tuple[str, ...] = (),
) -> FieldValue[str]:
    if not raw_val or not raw_val.strip():
        return FieldValue[str](value=None, state=FieldState.MISSING)

    cleaned = _collapse_ws(raw_val)
    source = _find_source_snippet(raw_text, cleaned, expected_labels=expected_labels)

    if source is None:
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Value could not be matched in extracted document text.",
        )

    if extraction_mode == "regex_fallback":
        if expected_labels and _has_label_in_source(source, expected_labels):
            return FieldValue[str](value=cleaned, state=FieldState.EXTRACTED, source_text=source)
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason="Extracted via heuristic fallback without an explicit label; please verify.",
        )

    if cross_check and regex_val and regex_val.strip().casefold() != cleaned.casefold():
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason=f"LLM value differs from regex heuristic ('{regex_val.strip()}').",
        )

    return FieldValue[str](value=cleaned, state=FieldState.EXTRACTED, source_text=source)


def _find_date_source(
    raw_text: str,
    iso_date: str,
    raw_val: str,
    expected_labels: tuple[str, ...] = (),
) -> Optional[str]:
    """Locate a date in raw_text across common formatting variants of iso_date."""
    for candidate in (raw_val, iso_date):
        snippet = _find_source_snippet(raw_text, candidate, expected_labels=expected_labels)
        if snippet:
            return snippet
    try:
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
    except ValueError:
        return None

    variants = (
        dt.strftime("%d-%b-%Y"),
        dt.strftime("%d-%B-%Y"),
        dt.strftime("%d/%b/%Y"),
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
        snippet = _find_source_snippet(raw_text, variant, expected_labels=expected_labels)
        if snippet:
            return snippet
    return None


def _build_date_field(
    raw_val: Optional[str],
    raw_text: str,
    extraction_mode: Literal["llm", "regex_fallback"],
    expected_labels: tuple[str, ...] = (),
) -> FieldValue[str]:
    if not raw_val or not raw_val.strip():
        return FieldValue[str](value=None, state=FieldState.MISSING)

    cleaned = _collapse_ws(raw_val)
    parsed = parse_date_detailed(cleaned)

    if parsed.iso_date is None:
        return FieldValue[str](
            value=cleaned,
            state=FieldState.UNCERTAIN,
            source_text=_find_source_snippet(raw_text, cleaned, expected_labels=expected_labels),
            reason=parsed.reason,
        )

    iso = parsed.iso_date
    evidence = _find_date_source(raw_text, iso, cleaned, expected_labels=expected_labels)

    if parsed.status == "ambiguous":
        return FieldValue[str](
            value=iso,
            state=FieldState.UNCERTAIN,
            source_text=evidence,
            reason=parsed.reason,
        )

    if evidence is None:
        return FieldValue[str](
            value=iso,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Date could not be matched in extracted document text.",
        )

    if extraction_mode == "regex_fallback":
        if expected_labels and _has_label_in_source(evidence, expected_labels):
            return FieldValue[str](value=iso, state=FieldState.EXTRACTED, source_text=evidence)
        return FieldValue[str](
            value=iso,
            state=FieldState.UNCERTAIN,
            source_text=evidence,
            reason="Extracted via fallback without an explicit label; please verify.",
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

    currency_labels = ("currency", "inr", "gbp", "eur", "usd", "jpy", "total")
    normalized, currency_reason = normalize_currency_code(raw_val)
    source = _find_source_snippet(raw_text, raw_val, expected_labels=currency_labels) or (
        _find_source_snippet(raw_text, normalized, expected_labels=currency_labels)
        if normalized
        else None
    )

    if currency_reason:
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason=currency_reason,
        )

    if source is None:
        return FieldValue[str](
            value=normalized,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Currency could not be matched in extracted document text.",
        )

    if extraction_mode == "regex_fallback":
        return FieldValue[str](value=normalized, state=FieldState.EXTRACTED, source_text=source)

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
    expected_labels: tuple[str, ...] = (),
    allow_unlabeled_row_evidence: bool = False,
) -> FieldValue[Decimal]:
    if not raw_val or not raw_val.strip():
        return FieldValue[Decimal](value=None, state=FieldState.MISSING)

    dec_val = _parse_decimal(raw_val)
    if dec_val is None:
        return FieldValue[Decimal](
            value=None,
            state=FieldState.UNCERTAIN,
            source_text=_find_source_snippet(raw_text, raw_val, expected_labels=expected_labels),
            reason=f"Could not parse '{raw_val.strip()}' as a decimal number.",
        )

    source = _find_decimal_source(raw_text, dec_val, raw_val, expected_labels=expected_labels)

    if source is None:
        return FieldValue[Decimal](
            value=dec_val,
            state=FieldState.UNCERTAIN,
            source_text=None,
            reason="Numeric value could not be matched in extracted document text.",
        )

    if extraction_mode == "regex_fallback":
        if (expected_labels and _has_label_in_source(source, expected_labels)) or allow_unlabeled_row_evidence:
            return FieldValue[Decimal](value=dec_val, state=FieldState.EXTRACTED, source_text=source)
        return FieldValue[Decimal](
            value=dec_val,
            state=FieldState.UNCERTAIN,
            source_text=source,
            reason="Extracted via fallback without strong labeled evidence; please verify.",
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
                quantity=_build_decimal_field(
                    item.quantity, raw_text, extraction_mode, allow_unlabeled_row_evidence=True
                ),
                unit_price=_build_decimal_field(
                    item.unit_price, raw_text, extraction_mode, allow_unlabeled_row_evidence=True
                ),
                line_total=_build_decimal_field(
                    item.line_total, raw_text, extraction_mode, allow_unlabeled_row_evidence=True
                ),
            )
        )

    return InvoiceData(
        vendor_name=_build_string_field(
            raw.vendor_name,
            raw_text,
            extraction_mode,
            expected_labels=("vendor", "supplier", "from:", "billed by", "seller"),
        ),
        invoice_number=_build_string_field(
            raw.invoice_number,
            raw_text,
            extraction_mode,
            regex_val=ref.invoice_number if ref else None,
            cross_check=True,
            expected_labels=("invoice", "inv", "bill no", "bill number", "document"),
        ),
        invoice_date=_build_date_field(
            raw.invoice_date,
            raw_text,
            extraction_mode,
            expected_labels=("invoice date", "date of issue", "issue date", "dated"),
        ),
        due_date=_build_date_field(
            raw.due_date,
            raw_text,
            extraction_mode,
            expected_labels=("due date", "payment due", "pay by"),
        ),
        po_number=_build_string_field(
            raw.po_number,
            raw_text,
            extraction_mode,
            expected_labels=("p.o", "po ", "purchase order"),
        ),
        currency=_build_currency_field(
            raw.currency,
            raw_text,
            extraction_mode,
            regex_val=ref.currency if ref else None,
        ),
        line_items=line_items,
        subtotal=_build_decimal_field(
            raw.subtotal,
            raw_text,
            extraction_mode,
            expected_labels=("subtotal", "sub total", "sub-total", "taxable amount", "net amount"),
        ),
        tax_amount=_build_decimal_field(
            raw.tax_amount,
            raw_text,
            extraction_mode,
            expected_labels=("gst", "cgst", "sgst", "igst", "vat", "tax"),
        ),
        discount=_build_decimal_field(
            raw.discount,
            raw_text,
            extraction_mode,
            expected_labels=("discount",),
        ),
        grand_total=_build_decimal_field(
            raw.grand_total,
            raw_text,
            extraction_mode,
            regex_val=ref.grand_total if ref else None,
            cross_check=True,
            expected_labels=(
                "grand total",
                "total payable",
                "total amount",
                "amount due",
                "total due",
                "net payable",
                "balance due",
                "invoice total",
                "total",
            ),
        ),
    )
