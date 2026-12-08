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


def test_regex_fallback_always_marks_extracted_fields_uncertain():
    raw_text = "Acme Co\nInvoice No: INV-100\nGrand Total: 50.00\n"
    raw_rx = RawInvoiceExtraction(
        vendor_name="Acme Co",
        invoice_number="INV-100",
        grand_total="50.00",
    )
    inv = build_verified_invoice(raw_rx, raw_text, "regex_fallback")
    assert inv.vendor_name.state == FieldState.UNCERTAIN
    assert inv.invoice_number.state == FieldState.UNCERTAIN
    assert inv.grand_total.state == FieldState.UNCERTAIN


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
