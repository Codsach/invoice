"""Conservative and aggressive identifier normalization for duplicate detection."""

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from difflib import SequenceMatcher
from typing import Optional

from backend.schemas.invoice import InvoiceData
from backend.storage.registry_base import NormalizedKeys
from backend.validators.currencies import get_currency_spec

_LEGAL_SUFFIXES = frozenset(
    {"ltd", "limited", "inc", "llc", "plc", "pty", "pvt", "gmbh", "co", "corp", "corporation"}
)
_PUNCT_RE = re.compile(r"[^\w\s]")
_INV_SEPARATORS_RE = re.compile(r"[-/_\s]+")
_INV_PREFIX_RE = re.compile(r"^(?:invoice|inv)")
_FUZZY_VENDOR_THRESHOLD = 0.88


def conservative_text(val: Optional[str]) -> Optional[str]:
    """NFKC normalize, trim, case-fold, and collapse internal whitespace."""
    if not val or not val.strip():
        return None
    normalized = unicodedata.normalize("NFKC", val).strip().casefold()
    collapsed = " ".join(normalized.split())
    return collapsed or None


def aggressive_vendor(val: Optional[str]) -> Optional[str]:
    """Conservative + strip punctuation and trailing/standalone legal suffixes."""
    base = conservative_text(val)
    if not base:
        return None
    no_punct = _PUNCT_RE.sub(" ", base)
    tokens = [tok for tok in no_punct.split() if tok not in _LEGAL_SUFFIXES]
    cleaned = " ".join(tokens).strip()
    return cleaned or base


def aggressive_invoice_number(val: Optional[str]) -> Optional[str]:
    """Conservative + strip separators, leading INV/INVOICE prefix, and leading zeros."""
    base = conservative_text(val)
    if not base:
        return None
    compact = _INV_SEPARATORS_RE.sub("", base)
    compact = _INV_PREFIX_RE.sub("", compact)
    compact = compact.lstrip("0") or ("0" if compact else "")
    return compact or None


def vendors_fuzzy_match(a: Optional[str], b: Optional[str]) -> bool:
    """Return True if two aggressively normalized vendor names are equal or close."""
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < 5:
        return False
    return SequenceMatcher(None, a, b).ratio() >= _FUZZY_VENDOR_THRESHOLD


def build_normalized_keys(invoice: InvoiceData) -> NormalizedKeys:
    """Compute conservative and aggressive duplicate-detection keys from InvoiceData."""
    cons_currency: Optional[str] = None
    cons_total: Optional[str] = None

    if invoice.currency.value:
        spec = get_currency_spec(invoice.currency.value)
        if spec is not None:
            cons_currency = spec.code
            if invoice.grand_total.value is not None:
                quantized = invoice.grand_total.value.quantize(spec.quantum, rounding=ROUND_HALF_UP)
                cons_total = format(quantized, "f")
    if cons_total is None and invoice.grand_total.value is not None:
        cons_total = format(invoice.grand_total.value, "f")

    return NormalizedKeys(
        cons_vendor=conservative_text(invoice.vendor_name.value),
        cons_invoice_number=conservative_text(invoice.invoice_number.value),
        cons_currency=cons_currency,
        cons_grand_total=cons_total,
        cons_invoice_date=conservative_text(invoice.invoice_date.value),
        agg_vendor=aggressive_vendor(invoice.vendor_name.value),
        agg_invoice_number=aggressive_invoice_number(invoice.invoice_number.value),
    )


def totals_within_tolerance(
    total_a: Optional[str],
    total_b: Optional[str],
    currency_code: Optional[str],
) -> bool:
    """Compare two string-encoded Decimal totals within the currency's rounding tolerance."""
    if not total_a or not total_b:
        return False
    try:
        dec_a = Decimal(total_a)
        dec_b = Decimal(total_b)
    except Exception:
        return False
    spec = get_currency_spec(currency_code)
    tolerance = spec.tolerance if spec else Decimal("0.01")
    return abs(dec_a - dec_b) <= tolerance
