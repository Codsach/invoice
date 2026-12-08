"""Unit tests for deterministic financial validation and currency precision rules."""

from decimal import Decimal

from backend.schemas.checks import CheckStatus, DuplicateResult, DuplicateTier, Outcome
from backend.schemas.invoice import FieldState, FieldValue, InvoiceData, LineItem
from backend.validators.financial import determine_outcome, run_financial_checks


def _f(val, state=FieldState.EXTRACTED) -> FieldValue:
    return FieldValue(value=val, state=state, source_text="mock" if val is not None else None)


def _clean_gbp_invoice() -> InvoiceData:
    return InvoiceData(
        vendor_name=_f("Acme Supplies Ltd"),
        invoice_number=_f("INV-1001"),
        invoice_date=_f("2026-11-15"),
        due_date=_f("2026-12-15"),
        po_number=_f("PO-77"),
        currency=_f("GBP"),
        line_items=[
            LineItem(
                description=_f("Paper A4"),
                quantity=_f(Decimal("2")),
                unit_price=_f(Decimal("12.50")),
                line_total=_f(Decimal("25.00")),
            ),
            LineItem(
                description=_f("Ink Cartridge"),
                quantity=_f(Decimal("1")),
                unit_price=_f(Decimal("75.00")),
                line_total=_f(Decimal("75.00")),
            ),
        ],
        subtotal=_f(Decimal("100.00")),
        tax_amount=_f(Decimal("20.00")),
        discount=_f(Decimal("0.00")),
        grand_total=_f(Decimal("120.00")),
    )


def _check_map(checks):
    return {c.id: c for c in checks}


def test_clean_gbp_invoice_passes_all_checks():
    inv = _clean_gbp_invoice()
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert all(c.status == CheckStatus.PASS for c in checks)
    assert by_id["total_reconciliation"].status == CheckStatus.PASS
    assert determine_outcome(inv, checks) == Outcome.CHECKS_PASSED


def test_jpy_zero_decimal_precision_and_tolerance():
    inv = InvoiceData(
        vendor_name=_f("Tokyo Office Co"),
        invoice_number=_f("JP-009"),
        invoice_date=_f("2026-11-20"),
        due_date=_f(None, FieldState.MISSING),
        po_number=_f(None, FieldState.MISSING),
        currency=_f("JPY"),
        line_items=[
            LineItem(
                description=_f("Printer"),
                quantity=_f(Decimal("3")),
                unit_price=_f(Decimal("333.33")),
                line_total=_f(Decimal("1000")),  # 999.99 -> 1000 rounded
            )
        ],
        subtotal=_f(Decimal("1000")),
        tax_amount=_f(Decimal("100")),
        discount=_f(None, FieldState.MISSING),
        grand_total=_f(Decimal("1100")),
    )
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["currency_validity"].status == CheckStatus.PASS
    assert by_id["line_item_math"].status == CheckStatus.PASS
    assert by_id["subtotal_math"].status == CheckStatus.PASS
    assert by_id["total_reconciliation"].status == CheckStatus.PASS
    assert determine_outcome(inv, checks) == Outcome.CHECKS_PASSED


def test_unsupported_currency_marks_precision_checks_unverifiable():
    inv = _clean_gbp_invoice()
    inv.currency = _f("XYZ", FieldState.UNCERTAIN)
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["currency_validity"].status == CheckStatus.WARN
    assert by_id["line_item_math"].status == CheckStatus.UNVERIFIABLE
    assert by_id["subtotal_math"].status == CheckStatus.UNVERIFIABLE
    assert by_id["total_reconciliation"].status == CheckStatus.UNVERIFIABLE
    assert determine_outcome(inv, checks) == Outcome.REVIEW_REQUIRED


def test_total_reconciliation_mismatch_wording_and_review():
    inv = _clean_gbp_invoice()
    inv.grand_total = _f(Decimal("135.00"))  # e.g. unmodeled shipping of 15.00
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["total_reconciliation"].status == CheckStatus.FAIL
    assert "does not reconcile using the captured fields" in by_id["total_reconciliation"].explanation
    assert determine_outcome(inv, checks) == Outcome.REVIEW_REQUIRED


def test_missing_subtotal_yields_unverifiable_and_forces_review():
    inv = _clean_gbp_invoice()
    inv.subtotal = _f(None, FieldState.MISSING)
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["subtotal_math"].status == CheckStatus.UNVERIFIABLE
    assert by_id["total_reconciliation"].status == CheckStatus.UNVERIFIABLE
    assert determine_outcome(inv, checks) == Outcome.REVIEW_REQUIRED


def test_due_date_before_invoice_date_fails():
    inv = _clean_gbp_invoice()
    inv.invoice_date = _f("2026-12-10")
    inv.due_date = _f("2026-12-01")
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["date_validity"].status == CheckStatus.FAIL
    assert determine_outcome(inv, checks) == Outcome.REVIEW_REQUIRED


def test_potential_duplicate_forces_review_even_when_math_passes():
    inv = _clean_gbp_invoice()
    checks = run_financial_checks(inv)
    dup = DuplicateResult(tier=DuplicateTier.POTENTIAL, summary="Potential match", matches=[])
    assert determine_outcome(inv, checks, dup) == Outcome.REVIEW_REQUIRED
