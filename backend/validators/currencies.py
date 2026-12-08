"""Supported ISO 4217 currencies and their minor-unit decimal precisions."""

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
    "JPY": CurrencySpec("JPY", 0, Decimal("1"), Decimal("1")),
    "KRW": CurrencySpec("KRW", 0, Decimal("1"), Decimal("1")),
}

# Only map symbols that are unambiguous without regional context.
# Bare "$" (USD/CAD/AUD/NZD) and "¥" (JPY/CNY) are intentionally excluded.
UNAMBIGUOUS_SYMBOLS: dict[str, str] = {
    "£": "GBP",
    "€": "EUR",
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

    upper = cleaned.upper()
    if upper in SUPPORTED_CURRENCIES:
        return upper, None

    if cleaned in {"$"}:
        return cleaned, "Currency symbol '$' is ambiguous without an ISO code (e.g. USD, CAD, AUD)."
    if cleaned in {"¥"}:
        return cleaned, "Currency symbol '¥' is ambiguous without an ISO code (e.g. JPY, CNY)."

    return upper, f"Currency '{cleaned}' is not in the supported precision table and requires human review."


def get_currency_spec(code: Optional[str]) -> Optional[CurrencySpec]:
    """Return CurrencySpec if code is a supported ISO 4217 currency, else None."""
    if not code:
        return None
    return SUPPORTED_CURRENCIES.get(code.strip().upper())
