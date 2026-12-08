"""Deterministic regex/heuristic fallback extractor for invoice text."""

import re
from typing import Optional

from backend.schemas.invoice import RawInvoiceExtraction, RawLineItem

_INVOICE_NUM_RE = re.compile(
    r"(?:(?:invoice|inv\.?|bill|document|doc\.?)\s*(?:no\.?|number|num|#)\s*[:.,\-]?\s*)"
    r"([A-Z0-9][A-Z0-9\-/]{0,29}\d[A-Z0-9\-/]{0,10}|[A-Z0-9]{1,6}[-/][A-Z0-9\-/]{1,25})",
    re.IGNORECASE,
)
_PO_NUM_RE = re.compile(
    r"(?:p\.?o\.?\s*(?:no\.?|number|#)?\s*[:#\-]?\s*)([A-Z0-9][A-Z0-9\-/]{1,30})",
    re.IGNORECASE,
)
_INVOICE_DATE_RE = re.compile(
    r"(?:invoice\s*date|date\s*of\s*issue|issue\s*date|dated?)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/\s][A-Za-z]{3,9}[-/\s]\d{4}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})",
    re.IGNORECASE,
)
_DUE_DATE_RE = re.compile(
    r"(?:due\s*date|payment\s*due|pay\s*by)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/\s][A-Za-z]{3,9}[-/\s]\d{4}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})",
    re.IGNORECASE,
)
_ISO_CURRENCY_RE = re.compile(
    r"\b(GBP|EUR|USD|CAD|AUD|NZD|CHF|INR|JPY|KRW|Indian\s+Rupees?)\b",
    re.IGNORECASE,
)
_CURRENCY_PREFIX = r"(?:(?:GBP|EUR|USD|CAD|AUD|NZD|CHF|INR|JPY|KRW)\s+|[£€$¥₹]\s*)?"
_AMOUNT_PATTERN = rf"({_CURRENCY_PREFIX}-?(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d{{1,4}})?)"

_SUBTOTAL_RE = re.compile(
    rf"(?:sub\s*-?\s*total|taxable\s*amount|net\s*amount)\s*[:\-]?\s*{_AMOUNT_PATTERN}",
    re.IGNORECASE,
)
_TAX_RE = re.compile(
    rf"(?:gst|cgst|sgst|igst|vat|tax\s*amount|tax)(?:\s*\([^)]+\))?\s*[:\-]?\s*{_AMOUNT_PATTERN}",
    re.IGNORECASE,
)
_DISCOUNT_RE = re.compile(
    rf"(?:discount)\s*[:\-]?\s*{_AMOUNT_PATTERN}",
    re.IGNORECASE,
)
_TOTAL_RE = re.compile(
    rf"(?:grand\s*total|total\s*payable|total\s*amount|amount\s*due|total\s*due|"
    rf"net\s*payable|balance\s*due|invoice\s*total|total)\s*[:\-]?\s*{_AMOUNT_PATTERN}",
    re.IGNORECASE,
)

_SKIP_VENDOR_PHRASES = (
    "tax invoice",
    "synthetic test",
    "synthetic",
    "test document",
    "bill to",
    "ship to",
    "sold to",
    "deliver to",
    "page ",
    "receipt",
    "original",
    "duplicate",
    "invoice no",
    "invoice number",
    "invoice date",
    "due date",
    "bill number",
    "document number",
    "gstin",
    "pan ",
    "cin ",
    "currency",
    "subtotal",
    "grand total",
)
_LABELED_VENDOR_RE = re.compile(
    r"^(?:vendor|supplier|from|billed\s+by|seller)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_TABLE_SKIP_PREFIXES = (
    "description",
    "particulars",
    "item description",
    "subtotal",
    "sub total",
    "taxable",
    "discount",
    "gst",
    "cgst",
    "sgst",
    "igst",
    "vat",
    "tax",
    "grand total",
    "total",
    "amount due",
    "net payable",
)
_NUM_TOKEN_RE = re.compile(rf"^{_CURRENCY_PREFIX}-?(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d{{1,4}})?$", re.IGNORECASE)


def _clean_amount(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    cleaned = re.sub(r"\b(?:GBP|EUR|USD|CAD|AUD|NZD|CHF|INR|JPY|KRW)\b", "", token, flags=re.IGNORECASE)
    cleaned = re.sub(r"[£€$¥₹,\s]", "", cleaned.strip())
    return cleaned or None


def _detect_currency(raw_text: str) -> Optional[str]:
    iso_match = _ISO_CURRENCY_RE.search(raw_text)
    if iso_match:
        token = " ".join(iso_match.group(1).split())
        if token.lower().startswith("indian rupee"):
            return "Indian Rupee"
        return token.upper()
    for sym in ("£", "€", "$", "¥", "₹"):
        if sym in raw_text:
            return sym
    return None


def _guess_vendor(raw_text: str) -> Optional[str]:
    labeled = _LABELED_VENDOR_RE.search(raw_text)
    if labeled:
        val = " ".join(labeled.group(1).strip().split())
        if len(val) >= 3:
            return val

    for line in raw_text.splitlines()[:12]:
        candidate = " ".join(line.strip().split())
        if len(candidate) < 3:
            continue
        lower = candidate.lower()
        if lower in {"invoice", "tax invoice"}:
            continue
        if any(phrase in lower for phrase in _SKIP_VENDOR_PHRASES):
            continue
        if re.fullmatch(r"[\d\s\-/.,:]+", candidate):
            continue
        # Strip trailing address/contact tokens if separated by multi-space or pipe
        primary = re.split(r"\s{2,}|\|", candidate)[0].strip()
        if primary and not any(phrase in primary.lower() for phrase in _SKIP_VENDOR_PHRASES):
            return primary
        return candidate
    return None


def _extract_line_items(raw_text: str) -> list[RawLineItem]:
    """
    Extract tabular line items when rows are separated by pipes or multi-space columns
    with trailing (quantity, unit_price, line_total) numbers on the same row.
    """
    items: list[RawLineItem] = []
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()
        if any(lower.startswith(p) for p in _TABLE_SKIP_PREFIXES):
            continue

        if "|" in line:
            cols = [c.strip() for c in line.split("|") if c.strip()]
        else:
            cols = [c.strip() for c in re.split(r"\s{2,}", line) if c.strip()]

        if len(cols) >= 4 and all(_NUM_TOKEN_RE.match(c) for c in cols[-3:]):
            desc = " ".join(cols[:-3]).strip()
            if not desc or _NUM_TOKEN_RE.match(desc):
                continue
            items.append(
                RawLineItem(
                    description=desc,
                    quantity=_clean_amount(cols[-3]),
                    unit_price=_clean_amount(cols[-2]),
                    line_total=_clean_amount(cols[-1]),
                )
            )
    return items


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
        line_items=_extract_line_items(raw_text),
        subtotal=_clean_amount(sub_match.group(1)) if sub_match else None,
        tax_amount=_clean_amount(tax_match.group(1)) if tax_match else None,
        discount=_clean_amount(disc_match.group(1)) if disc_match else None,
        grand_total=grand_total,
    )
