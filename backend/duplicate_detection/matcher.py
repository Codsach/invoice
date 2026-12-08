"""Tiered duplicate detection with severity priority confirmed > potential > none_found."""

from backend.duplicate_detection.normalize import (
    totals_within_tolerance,
    vendors_fuzzy_match,
)
from backend.schemas.checks import DuplicateMatch, DuplicateResult, DuplicateTier
from backend.storage.registry_base import NormalizedKeys, RegistryRecord


def _evaluate_record(
    keys: NormalizedKeys,
    file_sha256: str,
    other: RegistryRecord,
) -> tuple[DuplicateTier, DuplicateMatch] | None:
    """Evaluate a single existing record against the current invoice."""
    ok = other.keys

    # 1. Confirmed: conservative vendor + invoice_number + currency + grand_total all match
    if (
        keys.cons_vendor
        and keys.cons_invoice_number
        and keys.cons_currency
        and keys.cons_grand_total
        and keys.cons_vendor == ok.cons_vendor
        and keys.cons_invoice_number == ok.cons_invoice_number
        and keys.cons_currency == ok.cons_currency
        and keys.cons_grand_total == ok.cons_grand_total
    ):
        matched = ["vendor_name", "invoice_number", "currency", "grand_total"]
        if file_sha256 == other.file_sha256:
            matched.append("file_sha256")
        return (
            DuplicateTier.CONFIRMED,
            DuplicateMatch(
                matched_id=other.id,
                matched_vendor=other.invoice.vendor_name.value,
                matched_invoice_number=other.invoice.invoice_number.value,
                matched_total=ok.cons_grand_total,
                matched_currency=ok.cons_currency,
                matched_fields=matched,
                level="conservative",
            ),
        )

    # 2a. Potential: identical file SHA-256 always yields at least potential
    if file_sha256 == other.file_sha256:
        return (
            DuplicateTier.POTENTIAL,
            DuplicateMatch(
                matched_id=other.id,
                matched_vendor=other.invoice.vendor_name.value,
                matched_invoice_number=other.invoice.invoice_number.value,
                matched_total=ok.cons_grand_total,
                matched_currency=ok.cons_currency,
                matched_fields=["file_sha256"],
                level="file_hash",
            ),
        )

    # 2b. Potential: conservative vendor + invoice_number, differing total or currency
    if (
        keys.cons_vendor
        and keys.cons_invoice_number
        and keys.cons_vendor == ok.cons_vendor
        and keys.cons_invoice_number == ok.cons_invoice_number
    ):
        return (
            DuplicateTier.POTENTIAL,
            DuplicateMatch(
                matched_id=other.id,
                matched_vendor=other.invoice.vendor_name.value,
                matched_invoice_number=other.invoice.invoice_number.value,
                matched_total=ok.cons_grand_total,
                matched_currency=ok.cons_currency,
                matched_fields=["vendor_name", "invoice_number"],
                level="conservative",
            ),
        )

    # 2c. Potential: aggressive vendor + aggressive invoice_number
    if (
        keys.agg_vendor
        and keys.agg_invoice_number
        and ok.agg_invoice_number
        and keys.agg_invoice_number == ok.agg_invoice_number
        and vendors_fuzzy_match(keys.agg_vendor, ok.agg_vendor)
    ):
        return (
            DuplicateTier.POTENTIAL,
            DuplicateMatch(
                matched_id=other.id,
                matched_vendor=other.invoice.vendor_name.value,
                matched_invoice_number=other.invoice.invoice_number.value,
                matched_total=ok.cons_grand_total,
                matched_currency=ok.cons_currency,
                matched_fields=["vendor_name", "invoice_number"],
                level="aggressive",
            ),
        )

    # 2d. Potential: conservative vendor + grand_total + invoice_date (missing or different number)
    if (
        keys.cons_vendor
        and keys.cons_invoice_date
        and keys.cons_vendor == ok.cons_vendor
        and keys.cons_invoice_date == ok.cons_invoice_date
        and (
            not keys.cons_currency
            or not ok.cons_currency
            or keys.cons_currency == ok.cons_currency
        )
        and totals_within_tolerance(
            keys.cons_grand_total,
            ok.cons_grand_total,
            keys.cons_currency or ok.cons_currency,
        )
    ):
        return (
            DuplicateTier.POTENTIAL,
            DuplicateMatch(
                matched_id=other.id,
                matched_vendor=other.invoice.vendor_name.value,
                matched_invoice_number=other.invoice.invoice_number.value,
                matched_total=ok.cons_grand_total,
                matched_currency=ok.cons_currency,
                matched_fields=["vendor_name", "grand_total", "invoice_date"],
                level="conservative",
            ),
        )

    return None


def detect_duplicates(
    keys: NormalizedKeys,
    file_sha256: str,
    other_records: list[RegistryRecord],
) -> DuplicateResult:
    """
    Compare current invoice against all other records in the registry.
    Returns all matching records; overall tier follows confirmed > potential > none_found.
    """
    matches: list[DuplicateMatch] = []
    has_confirmed = False
    has_potential = False

    for other in other_records:
        evaluated = _evaluate_record(keys, file_sha256, other)
        if evaluated is None:
            continue
        tier, match = evaluated
        matches.append(match)
        if tier == DuplicateTier.CONFIRMED:
            has_confirmed = True
        elif tier == DuplicateTier.POTENTIAL:
            has_potential = True

    if has_confirmed:
        return DuplicateResult(
            tier=DuplicateTier.CONFIRMED,
            summary=f"Confirmed matching identifiers found across {len(matches)} existing record(s).",
            matches=matches,
        )
    if has_potential:
        return DuplicateResult(
            tier=DuplicateTier.POTENTIAL,
            summary=f"Potential duplicate(s) found ({len(matches)} record(s)) — human investigation required.",
            matches=matches,
        )
    return DuplicateResult(
        tier=DuplicateTier.NONE_FOUND,
        summary="No duplicate found within the records available to this prototype.",
        matches=[],
    )
