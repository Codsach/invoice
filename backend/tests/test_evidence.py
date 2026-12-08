"""Unit tests for independent source-text evidence verification and state rules."""

from decimal import Decimal

from backend.schemas.invoice import FieldState, RawInvoiceExtraction, RawLineItem
from backend.services.evidence import build_verified_invoice


def test_llm_fields_verified_against_raw_text():
    raw_text = (
        "Northside Hardware Ltd\n"
        "Invoice No: INV-2026-042\n"
        "Invoice Date: 15/11/2026\n"
        "Currency: GBP\n"
        "Widget A  2  25.00  50.00\n"
        "Subtotal: £50.00\n"
        "VAT: £10.00\n"
        "Grand Total: £60.00\n"
    )
    raw_llm = RawInvoiceExtraction(
        vendor_name="Northside Hardware Ltd",
        invoice_number="INV-2026-042",
        invoice_date="2026-11-15",
        currency="GBP",
        line_items=[
            RawLineItem(description="Widget A", quantity="2", unit_price="25.00", line_total="50.00")
        ],
        subtotal="50.00",
        tax_amount="10.00",
        grand_total="60.00",
    )
    inv = build_verified_invoice(raw_llm, raw_text, "llm")
    assert inv.vendor_name.state == FieldState.EXTRACTED
    assert inv.vendor_name.source_text is not None
    assert inv.invoice_number.state == FieldState.EXTRACTED
    assert inv.invoice_date.value == "2026-11-15"
    assert inv.invoice_date.state == FieldState.EXTRACTED
    assert inv.currency.value == "GBP"
    assert inv.currency.state == FieldState.EXTRACTED
    assert inv.grand_total.value == Decimal("60.00")
    assert inv.grand_total.state == FieldState.EXTRACTED
    assert inv.due_date.state == FieldState.MISSING


def test_unmatched_source_text_marks_field_uncertain():
    raw_text = "Northside Hardware Ltd\nInvoice No: INV-100\nGrand Total: 50.00\n"
    raw_llm = RawInvoiceExtraction(
        vendor_name="Hallucinated Vendor Inc",
        invoice_number="INV-100",
        grand_total="50.00",
    )
    inv = build_verified_invoice(raw_llm, raw_text, "llm")
    assert inv.vendor_name.state == FieldState.UNCERTAIN
    assert inv.vendor_name.source_text is None
    assert inv.invoice_number.state == FieldState.EXTRACTED


def test_ambiguous_dollar_symbol_marks_currency_uncertain():
    raw_text = "Acme Co\nInvoice No: 123\nTotal: $99.00\n"
    raw_llm = RawInvoiceExtraction(
        vendor_name="Acme Co",
        invoice_number="123",
        currency="$",
        grand_total="99.00",
    )
    inv = build_verified_invoice(raw_llm, raw_text, "llm")
    assert inv.currency.state == FieldState.UNCERTAIN
    assert "ambiguous" in (inv.currency.reason or "").lower()


def test_llm_and_regex_disagreement_marks_uncertain():
    raw_text = "Acme Co\nInvoice No: INV-100\nTotal: 50.00\n"
    raw_llm = RawInvoiceExtraction(
        vendor_name="Acme Co",
        invoice_number="INV-100",
        grand_total="50.00",
    )
    regex_ref = RawInvoiceExtraction(
        invoice_number="INV-999",
        grand_total="50.00",
    )
    inv = build_verified_invoice(raw_llm, raw_text, "llm", regex_reference=regex_ref)
    assert inv.invoice_number.state == FieldState.UNCERTAIN
    assert "differs" in (inv.invoice_number.reason or "").lower()
    assert inv.grand_total.state == FieldState.EXTRACTED


def test_regex_fallback_strong_labeled_evidence_vs_unlabeled_heuristic():
    raw_text = "Acme Co\nInvoice No: INV-100\nGrand Total: 50.00\n"
    raw_rx = RawInvoiceExtraction(
        vendor_name="Acme Co",
        invoice_number="INV-100",
        grand_total="50.00",
    )
    inv = build_verified_invoice(raw_rx, raw_text, "regex_fallback")
    # Unlabeled vendor heuristic remains UNCERTAIN; strongly labeled fields become EXTRACTED
    assert inv.vendor_name.state == FieldState.UNCERTAIN
    assert inv.invoice_number.state == FieldState.EXTRACTED
    assert inv.invoice_number.source_text == "Invoice No: INV-100"
    assert inv.grand_total.state == FieldState.EXTRACTED
    assert inv.grand_total.source_text == "Grand Total: 50.00"


def test_regex_fallback_handles_uncommad_five_digit_jpy_amounts():
    from backend.services.regex_fallback import extract_with_regex

    raw_text = (
        "Tokyo Stationery KK\n"
        "Invoice Number: JP-401\n"
        "Currency: JPY\n"
        "Subtotal: 12500\n"
        "Tax: 1250\n"
        "Grand Total: 13750\n"
    )
    rx = extract_with_regex(raw_text)
    assert rx.subtotal == "12500"
    assert rx.tax_amount == "1250"
    assert rx.grand_total == "13750"


def test_inr_explicit_vs_ambiguous_rupee_symbol():
    raw_text = "Kaveri Tech\nCurrency: Indian Rupee\nTotal: ₹6,395.60\n"
    inv_named = build_verified_invoice(
        RawInvoiceExtraction(vendor_name="Kaveri Tech", currency="Indian Rupee", grand_total="6395.60"),
        raw_text,
        "llm",
    )
    assert inv_named.currency.value == "INR"
    assert inv_named.currency.state == FieldState.EXTRACTED

    inv_sym = build_verified_invoice(
        RawInvoiceExtraction(vendor_name="Kaveri Tech", currency="₹", grand_total="6395.60"),
        raw_text,
        "llm",
    )
    assert inv_sym.currency.state == FieldState.UNCERTAIN
    assert "requires explicit iso code" in (inv_sym.currency.reason or "").lower()


def test_date_formats_dd_mmm_yyyy_iso_dd_mm_yyyy_and_ambiguous():
    raw_text = (
        "Kaveri Tech\n"
        "Invoice Date: 04-Dec-2026\n"
        "Due Date: 25/12/2026\n"
        "Currency: INR\n"
        "Grand Total: 100.00\n"
    )
    inv = build_verified_invoice(
        RawInvoiceExtraction(
            vendor_name="Kaveri Tech",
            invoice_date="04-Dec-2026",
            due_date="25/12/2026",
            currency="INR",
            grand_total="100.00",
        ),
        raw_text,
        "llm",
    )
    assert inv.invoice_date.value == "2026-12-04"
    assert inv.invoice_date.state == FieldState.EXTRACTED
    assert "04-Dec-2026" in (inv.invoice_date.source_text or "")
    assert inv.due_date.value == "2026-12-25"
    assert inv.due_date.state == FieldState.EXTRACTED

    # Ambiguous numeric date 04/05/2026 -> assumes DD/MM/YYYY (2026-05-04) and flags UNCERTAIN
    raw_ambig = "Kaveri Tech\nInvoice Date: 04/05/2026\n"
    inv_ambig = build_verified_invoice(
        RawInvoiceExtraction(vendor_name="Kaveri Tech", invoice_date="04/05/2026"),
        raw_ambig,
        "llm",
    )
    assert inv_ambig.invoice_date.value == "2026-05-04"
    assert inv_ambig.invoice_date.state == FieldState.UNCERTAIN
    assert "ambiguous" in (inv_ambig.invoice_date.reason or "").lower()
