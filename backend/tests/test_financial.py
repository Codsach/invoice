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


def test_inr_invoice_two_decimals_and_reconciliation_passes():
    inv = InvoiceData(
        vendor_name=_f("Kaveri Tech Solutions Pvt Ltd"),
        invoice_number=_f("INV-INR-2026-01"),
        invoice_date=_f("04-Dec-2026"),
        due_date=_f("19-Dec-2026"),
        po_number=_f(None, FieldState.MISSING),
        currency=_f("INR"),
        line_items=[
            LineItem(
                description=_f("Service A"),
                quantity=_f(Decimal("6")),
                unit_price=_f(Decimal("650.00")),
                line_total=_f(Decimal("3900.00")),
            ),
            LineItem(
                description=_f("Service B"),
                quantity=_f(Decimal("4")),
                unit_price=_f(Decimal("380.00")),
                line_total=_f(Decimal("1520.00")),
            ),
        ],
        subtotal=_f(Decimal("5420.00")),
        tax_amount=_f(Decimal("975.60")),
        discount=_f(Decimal("0.00")),
        grand_total=_f(Decimal("6395.60")),
    )
    checks = run_financial_checks(inv)
    by_id = _check_map(checks)
    assert by_id["currency_validity"].status == CheckStatus.PASS
    assert by_id["date_validity"].status == CheckStatus.PASS
    assert by_id["line_item_math"].status == CheckStatus.PASS
    assert by_id["subtotal_math"].status == CheckStatus.PASS
    assert by_id["total_reconciliation"].status == CheckStatus.PASS
    assert determine_outcome(inv, checks) == Outcome.CHECKS_PASSED


def test_existing_supported_currencies_preserved():
    from backend.validators.currencies import SUPPORTED_CURRENCIES

    for code in ("GBP", "EUR", "USD", "CAD", "AUD", "NZD", "CHF", "INR", "JPY", "KRW"):
        assert code in SUPPORTED_CURRENCIES


def test_invalid_calendar_date_vs_unsupported_format_distinguished():
    inv_bad = _clean_gbp_invoice()
    inv_bad.invoice_date = _f("2026-02-30", FieldState.UNCERTAIN)
    bad_checks = _check_map(run_financial_checks(inv_bad))
    assert bad_checks["date_validity"].status == CheckStatus.FAIL
    assert "not a valid calendar date" in bad_checks["date_validity"].explanation

    inv_fmt = _clean_gbp_invoice()
    inv_fmt.invoice_date = _f("Dec 2026", FieldState.UNCERTAIN)
    fmt_checks = _check_map(run_financial_checks(inv_fmt))
    assert fmt_checks["date_validity"].status == CheckStatus.WARN
    assert "unsupported date format" in fmt_checks["date_validity"].explanation.lower()


def test_ambiguous_numeric_date_flags_warn_for_review():
    inv = _clean_gbp_invoice()
    inv.invoice_date = _f("04/05/2026", FieldState.UNCERTAIN)
    checks = _check_map(run_financial_checks(inv))
    assert checks["date_validity"].status == CheckStatus.WARN
    assert "ambiguous" in checks["date_validity"].explanation.lower()
    assert determine_outcome(inv, list(checks.values())) == Outcome.REVIEW_REQUIRED
