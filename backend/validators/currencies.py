"""Supported ISO 4217 currencies and their minor-unit decimal precisions."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class CurrencySpec:
    code: str
    decimals: int
    quantum: Decimal
    tolerance: Decimal


SUPPORTED_CURRENCIES: dict[str, CurrencySpec] = {
    "GBP": CurrencySpec("GBP", 2, Decimal("0.01"), Decimal("0.01")),
    "EUR": CurrencySpec("EUR", 2, Decimal("0.01"), Decimal("0.01")),
    "USD": CurrencySpec("USD", 2, Decimal("0.01"), Decimal("0.01")),
    "CAD": CurrencySpec("CAD", 2, Decimal("0.01"), Decimal("0.01")),
    "AUD": CurrencySpec("AUD", 2, Decimal("0.01"), Decimal("0.01")),
    "NZD": CurrencySpec("NZD", 2, Decimal("0.01"), Decimal("0.01")),
    "CHF": CurrencySpec("CHF", 2, Decimal("0.01"), Decimal("0.01")),
    "INR": CurrencySpec("INR", 2, Decimal("0.01"), Decimal("0.01")),
    "JPY": CurrencySpec("JPY", 0, Decimal("1"), Decimal("1")),
    "KRW": CurrencySpec("KRW", 0, Decimal("1"), Decimal("1")),
}

# Only map symbols/names that are unambiguous without extra context.
# Bare "$", "¥", and "₹" without explicit ISO code or context are flagged uncertain.
UNAMBIGUOUS_SYMBOLS: dict[str, str] = {
    "£": "GBP",
    "€": "EUR",
}

EXPLICIT_CURRENCY_NAMES: dict[str, str] = {
    "indian rupee": "INR",
    "indian rupees": "INR",
}


def normalize_currency_code(raw: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """
    Normalize a raw currency token to an ISO 4217 code if unambiguous and supported.

    Returns (normalized_code_or_raw, reason_if_uncertain).
    """
    if not raw or not raw.strip():
        return None, None

    cleaned = raw.strip()
    if cleaned in UNAMBIGUOUS_SYMBOLS:
        return UNAMBIGUOUS_SYMBOLS[cleaned], None

    lowered = re.sub(r"\s+", " ", cleaned.casefold())
    if lowered in EXPLICIT_CURRENCY_NAMES:
        return EXPLICIT_CURRENCY_NAMES[lowered], None

    upper = cleaned.upper()
    if upper in SUPPORTED_CURRENCIES:
        return upper, None

    if cleaned == "$":
        return cleaned, "Currency symbol '$' is ambiguous without an ISO code (e.g. USD, CAD, AUD)."
    if cleaned == "¥":
        return cleaned, "Currency symbol '¥' is ambiguous without an ISO code (e.g. JPY, CNY)."
    if cleaned in {"₹", "Rs", "Rs.", "rs", "rs."}:
        return cleaned, (
            f"Currency symbol '{cleaned}' requires explicit ISO code (INR) or context "
            "(e.g. 'Indian Rupee') before assuming INR."
        )

    return upper, f"Currency '{cleaned}' is not in the supported precision table and requires human review."


def get_currency_spec(code: Optional[str]) -> Optional[CurrencySpec]:
    """Return CurrencySpec if code is a supported ISO 4217 currency, else None."""
    if not code:
        return None
    return SUPPORTED_CURRENCIES.get(code.strip().upper())
