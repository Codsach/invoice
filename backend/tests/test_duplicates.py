"""Unit tests for duplicate detection tiers, normalization, SHA-256, and SQLite repository."""

from datetime import datetime, timezone
from decimal import Decimal

from backend.duplicate_detection.matcher import detect_duplicates
from backend.duplicate_detection.normalize import build_normalized_keys
from backend.schemas.checks import DuplicateTier
from backend.schemas.invoice import FieldState, FieldValue, InvoiceData
from backend.storage.registry_base import RegistryRecord
from backend.storage.registry_sqlite import SQLiteRegistryRepository


def _f(val, state=FieldState.EXTRACTED) -> FieldValue:
    return FieldValue(value=val, state=state)


def _make_record(
    rec_id: str,
    vendor: str | None,
    inv_num: str | None,
    currency: str | None,
    total: str | None,
    inv_date: str | None,
    sha256: str,
) -> RegistryRecord:
    inv = InvoiceData(
        vendor_name=_f(vendor, FieldState.EXTRACTED if vendor else FieldState.MISSING),
        invoice_number=_f(inv_num, FieldState.EXTRACTED if inv_num else FieldState.MISSING),
        invoice_date=_f(inv_date, FieldState.EXTRACTED if inv_date else FieldState.MISSING),
        due_date=_f(None, FieldState.MISSING),
        po_number=_f(None, FieldState.MISSING),
        currency=_f(currency, FieldState.EXTRACTED if currency else FieldState.MISSING),
        line_items=[],
        subtotal=_f(Decimal(total) if total else None, FieldState.EXTRACTED if total else FieldState.MISSING),
        tax_amount=_f(None, FieldState.MISSING),
        discount=_f(None, FieldState.MISSING),
        grand_total=_f(Decimal(total) if total else None, FieldState.EXTRACTED if total else FieldState.MISSING),
    )
    now = datetime.now(timezone.utc)
    return RegistryRecord(
        id=rec_id,
        created_at=now,
        updated_at=now,
        status="checks_passed",
        file_sha256=sha256,
        extraction_mode="llm",
        invoice=inv,
        keys=build_normalized_keys(inv),
    )


def test_confirmed_duplicate_exact_conservative_match():
    existing = _make_record("rec-1", "Acme Supplies Ltd", "INV-001", "GBP", "120.00", "2026-11-01", "sha-1")
    current = _make_record("rec-2", "  acme   supplies ltd ", "inv-001", "GBP", "120.0", "2026-11-01", "sha-2")

    res = detect_duplicates(current.keys, current.file_sha256, [existing])
    assert res.tier == DuplicateTier.CONFIRMED
    assert len(res.matches) == 1
    assert res.matches[0].matched_id == "rec-1"
    assert res.matches[0].level == "conservative"


def test_aggressive_normalization_yields_potential_only():
    existing = _make_record("rec-1", "Acme Supplies Ltd.", "INV-0042", "GBP", "120.00", "2026-11-01", "sha-1")
    current = _make_record("rec-2", "Acme Supplies", "0042", "GBP", "120.00", "2026-11-01", "sha-2")

    res = detect_duplicates(current.keys, current.file_sha256, [existing])
    assert res.tier == DuplicateTier.POTENTIAL
    assert res.matches[0].level == "aggressive"


def test_missing_invoice_number_never_confirms_but_can_be_potential():
    existing = _make_record("rec-1", "Acme Supplies Ltd", None, "GBP", "120.00", "2026-11-01", "sha-1")
    current = _make_record("rec-2", "Acme Supplies Ltd", None, "GBP", "120.00", "2026-11-01", "sha-2")

    res = detect_duplicates(current.keys, current.file_sha256, [existing])
    assert res.tier == DuplicateTier.POTENTIAL
    assert res.matches[0].matched_fields == ["vendor_name", "grand_total", "invoice_date"]


def test_identical_sha256_always_at_least_potential_even_when_incomplete():
    existing = _make_record("rec-1", None, None, None, None, None, "same-sha")
    current = _make_record("rec-2", None, None, None, None, None, "same-sha")

    res = detect_duplicates(current.keys, current.file_sha256, [existing])
    assert res.tier == DuplicateTier.POTENTIAL
    assert res.matches[0].level == "file_hash"
    assert res.matches[0].matched_fields == ["file_sha256"]


def test_severity_priority_and_all_matches_returned():
    confirmed_rec = _make_record("rec-1", "Acme Ltd", "INV-10", "GBP", "50.00", "2026-11-01", "sha-1")
    potential_rec = _make_record("rec-2", "Acme", "10", "GBP", "55.00", "2026-11-01", "sha-2")
    unrelated_rec = _make_record("rec-3", "Other Co", "OTH-99", "EUR", "999.00", "2026-10-01", "sha-3")

    current = _make_record("rec-4", "Acme Ltd", "INV-10", "GBP", "50.00", "2026-11-01", "sha-4")
    res = detect_duplicates(current.keys, current.file_sha256, [potential_rec, unrelated_rec, confirmed_rec])

    assert res.tier == DuplicateTier.CONFIRMED
    matched_ids = {m.matched_id for m in res.matches}
    assert matched_ids == {"rec-1", "rec-2"}


def test_sqlite_repository_crud_and_self_exclusion(tmp_path):
    db_file = str(tmp_path / "test_reg.db")
    repo = SQLiteRegistryRepository(db_file)
    rec1 = _make_record("rec-1", "Acme Ltd", "INV-1", "GBP", "10.00", "2026-11-01", "sha-1")
    rec2 = _make_record("rec-2", "Beta Ltd", "INV-2", "GBP", "20.00", "2026-11-02", "sha-2")

    repo.insert(rec1)
    repo.insert(rec2)
    assert repo.get("rec-1") is not None
    others = repo.list_other("rec-1")
    assert [r.id for r in others] == ["rec-2"]

    rec1_updated = rec1.model_copy(update={"status": "needs_review"})
    repo.update(rec1_updated)
    assert repo.get("rec-1").status == "needs_review"

    repo.clear()
    assert repo.get("rec-1") is None
