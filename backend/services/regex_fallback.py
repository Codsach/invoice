"""Deterministic regex/heuristic fallback extractor for invoice text."""

import re
from typing import Optional

from backend.schemas.invoice import RawInvoiceExtraction

_INVOICE_NUM_RE = re.compile(
    r"(?:invoice\s*(?:no\.?|number|#)\s*[:#\-]?\s*)([A-Z0-9][A-Z0-9\-/]{1,30})",
    re.IGNORECASE,
)
_PO_NUM_RE = re.compile(
    r"(?:p\.?o\.?\s*(?:no\.?|number|#)?\s*[:#\-]?\s*)([A-Z0-9][A-Z0-9\-/]{1,30})",
    re.IGNORECASE,
)
_INVOICE_DATE_RE = re.compile(
    r"(?:invoice\s*date|date\s*of\s*issue|issue\s*date|dated?)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
    re.IGNORECASE,
)
_DUE_DATE_RE = re.compile(
    r"(?:due\s*date|payment\s*due|pay\s*by)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
    re.IGNORECASE,
)
_ISO_CURRENCY_RE = re.compile(
    r"\b(GBP|EUR|USD|CAD|AUD|NZD|CHF|JPY|KRW)\b",
    re.IGNORECASE,
)
_AMOUNT_PATTERN = r"([£€$¥]?\s*-?\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?|[£€$¥]?\s*-?\d+(?:\.\d{1,4})?)"
_SUBTOTAL_RE = re.compile(rf"(?:sub\s*-?\s*total|net\s*amount)\s*[:\-]?\s*{_AMOUNT_PATTERN}", re.IGNORECASE)
_TAX_RE = re.compile(rf"(?:vat|tax|gst)(?:\s*\([^)]+\))?\s*[:\-]?\s*{_AMOUNT_PATTERN}", re.IGNORECASE)
_DISCOUNT_RE = re.compile(rf"(?:discount)\s*[:\-]?\s*{_AMOUNT_PATTERN}", re.IGNORECASE)
_TOTAL_RE = re.compile(
    rf"(?:grand\s*total|total\s*due|amount\s*due|balance\s*due|total)\s*[:\-]?\s*{_AMOUNT_PATTERN}",
    re.IGNORECASE,
)

_SKIP_VENDOR_WORDS = ("invoice", "tax invoice", "bill to", "ship to", "page ", "date", "receipt")


def _clean_amount(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    cleaned = re.sub(r"[£€$¥,\s]", "", token.strip())
    return cleaned or None


def _detect_currency(raw_text: str) -> Optional[str]:
    iso_match = _ISO_CURRENCY_RE.search(raw_text)
    if iso_match:
        return iso_match.group(1).upper()
    for sym in ("£", "€", "$", "¥"):
        if sym in raw_text:
            return sym
    return None


def _guess_vendor(raw_text: str) -> Optional[str]:
    for line in raw_text.splitlines()[:10]:
        candidate = " ".join(line.strip().split())
        if len(candidate) < 3:
            continue
        lower = candidate.lower()
        if any(lower.startswith(prefix) or lower == prefix for prefix in _SKIP_VENDOR_WORDS):
            continue
        if re.fullmatch(r"[\d\s\-/.,:]+", candidate):
            continue
        return candidate
    return None


def extract_with_regex(raw_text: str) -> RawInvoiceExtraction:
    """Extract basic invoice fields deterministically using regex heuristics."""
    inv_match = _INVOICE_NUM_RE.search(raw_text)
    po_match = _PO_NUM_RE.search(raw_text)
    inv_date_match = _INVOICE_DATE_RE.search(raw_text)
    due_date_match = _DUE_DATE_RE.search(raw_text)
    sub_match = _SUBTOTAL_RE.search(raw_text)
    tax_match = _TAX_RE.search(raw_text)
    disc_match = _DISCOUNT_RE.search(raw_text)

    total_matches = list(_TOTAL_RE.finditer(raw_text))
    grand_total = _clean_amount(total_matches[-1].group(1)) if total_matches else None

    return RawInvoiceExtraction(
        vendor_name=_guess_vendor(raw_text),
        invoice_number=inv_match.group(1).strip() if inv_match else None,
        invoice_date=inv_date_match.group(1).strip() if inv_date_match else None,
        due_date=due_date_match.group(1).strip() if due_date_match else None,
        po_number=po_match.group(1).strip() if po_match else None,
        currency=_detect_currency(raw_text),
        line_items=[],
        subtotal=_clean_amount(sub_match.group(1)) if sub_match else None,
        tax_amount=_clean_amount(tax_match.group(1)) if tax_match else None,
        discount=_clean_amount(disc_match.group(1)) if disc_match else None,
        grand_total=grand_total,
    )
