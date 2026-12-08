"""Deterministic financial, date, numeric, and outcome validation using Decimal."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from backend.schemas.checks import (
    CheckStatus,
    DuplicateResult,
    DuplicateTier,
    FinancialCheck,
    Outcome,
)
from backend.schemas.invoice import FieldState, FieldValue, InvoiceData
from backend.services.evidence import parse_date_detailed
from backend.validators.currencies import CurrencySpec, get_currency_spec

_MIN_PLAUSIBLE_YEAR = 2000
_MAX_PLAUSIBLE_YEAR = 2100


def _is_missing(field: FieldValue) -> bool:
    if field.state == FieldState.MISSING or field.value is None:
        return True
    if isinstance(field.value, str) and not field.value.strip():
        return True
    return False


def _parse_supported_date(val: Optional[str]) -> tuple[Optional[date], str, Optional[str]]:
    """Parse supported date formats into a calendar date while preserving error classification."""
    parsed = parse_date_detailed(val)
    if parsed.iso_date is None:
        return None, parsed.status, parsed.reason
    return date.fromisoformat(parsed.iso_date), parsed.status, parsed.reason


def _check_required_fields(invoice: InvoiceData) -> FinancialCheck:
    required = {
        "vendor_name": invoice.vendor_name,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "currency": invoice.currency,
        "grand_total": invoice.grand_total,
    }
    missing = [name for name, field in required.items() if _is_missing(field)]
    if missing:
        return FinancialCheck(
            id="required_fields",
            name="Required fields present",
            status=CheckStatus.FAIL,
            explanation=f"Missing required fields: {', '.join(missing)}.",
            related_values={"missing": ", ".join(missing)},
        )
    return FinancialCheck(
        id="required_fields",
        name="Required fields present",
        status=CheckStatus.PASS,
        explanation="All required header fields are present.",
    )


def _check_currency(invoice: InvoiceData, spec: Optional[CurrencySpec]) -> FinancialCheck:
    raw_val = invoice.currency.value
    if _is_missing(invoice.currency):
        return FinancialCheck(
            id="currency_validity",
            name="Currency validity",
            status=CheckStatus.FAIL,
            explanation="Currency is missing and must be specified for financial checks.",
        )
    if spec is None:
        return FinancialCheck(
            id="currency_validity",
            name="Currency validity",
            status=CheckStatus.WARN,
            explanation=f"Currency '{raw_val}' is unsupported or ambiguous; precision-dependent checks cannot be verified.",
            related_values={"currency": str(raw_val)},
        )
    return FinancialCheck(
        id="currency_validity",
        name="Currency validity",
        status=CheckStatus.PASS,
        explanation=f"Supported currency {spec.code} ({spec.decimals} decimal places, tolerance ±{spec.tolerance}).",
        related_values={"currency": spec.code},
    )


def _check_dates(invoice: InvoiceData) -> FinancialCheck:
    if _is_missing(invoice.invoice_date):
        return FinancialCheck(
            id="date_validity",
            name="Date validity",
            status=CheckStatus.UNVERIFIABLE,
            explanation="Invoice date is missing; date validity cannot be verified.",
        )

    inv_date, inv_status, inv_reason = _parse_supported_date(invoice.invoice_date.value)
    if inv_date is None:
        return FinancialCheck(
            id="date_validity",
            name="Date validity",
            status=CheckStatus.FAIL if inv_status == "invalid_calendar_date" else CheckStatus.WARN,
            explanation=inv_reason or f"Invoice date '{invoice.invoice_date.value}' could not be parsed.",
            related_values={"invoice_date": str(invoice.invoice_date.value), "issue_type": inv_status},
        )

    due_date: Optional[date] = None
    due_status: Optional[str] = None
    due_reason: Optional[str] = None
    if not _is_missing(invoice.due_date):
        due_date, due_status, due_reason = _parse_supported_date(invoice.due_date.value)
        if due_date is None:
            return FinancialCheck(
                id="date_validity",
                name="Date validity",
                status=CheckStatus.FAIL if due_status == "invalid_calendar_date" else CheckStatus.WARN,
                explanation=due_reason or f"Due date '{invoice.due_date.value}' could not be parsed.",
                related_values={"due_date": str(invoice.due_date.value), "issue_type": str(due_status)},
            )
        if due_date < inv_date:
            return FinancialCheck(
                id="date_validity",
                name="Date validity",
                status=CheckStatus.FAIL,
                explanation="Due date is earlier than the invoice date.",
                related_values={
                    "invoice_date": inv_date.isoformat(),
                    "due_date": due_date.isoformat(),
                },
            )

    if not (_MIN_PLAUSIBLE_YEAR <= inv_date.year <= _MAX_PLAUSIBLE_YEAR) or (
        due_date is not None and not (_MIN_PLAUSIBLE_YEAR <= due_date.year <= _MAX_PLAUSIBLE_YEAR)
    ):
        return FinancialCheck(
            id="date_validity",
            name="Date validity",
            status=CheckStatus.WARN,
            explanation="One or more invoice dates fall outside the plausible year range (2000–2100).",
            related_values={"invoice_date": inv_date.isoformat()},
        )

    if inv_status == "ambiguous" and invoice.invoice_date.state != FieldState.CORRECTED:
        return FinancialCheck(
            id="date_validity",
            name="Date validity",
            status=CheckStatus.WARN,
            explanation=inv_reason or "Invoice date is ambiguous (DD/MM vs MM/DD); assumed DD/MM/YYYY.",
            related_values={"invoice_date": inv_date.isoformat(), "issue_type": "ambiguous"},
        )
    if due_status == "ambiguous" and invoice.due_date.state != FieldState.CORRECTED:
        return FinancialCheck(
            id="date_validity",
            name="Date validity",
            status=CheckStatus.WARN,
            explanation=due_reason or "Due date is ambiguous (DD/MM vs MM/DD); assumed DD/MM/YYYY.",
            related_values={"due_date": due_date.isoformat() if due_date else "", "issue_type": "ambiguous"},
        )

    return FinancialCheck(
        id="date_validity",
        name="Date validity",
        status=CheckStatus.PASS,
        explanation="Invoice dates are valid and chronologically consistent.",
        related_values={"invoice_date": inv_date.isoformat()},
    )


def _check_numeric_validity(invoice: InvoiceData) -> FinancialCheck:
    failures: list[str] = []
    warnings: list[str] = []

    for idx, item in enumerate(invoice.line_items, start=1):
        if item.quantity.value is not None and item.quantity.value <= Decimal("0"):
            failures.append(f"Line {idx} quantity must be positive ({item.quantity.value})")
        if item.unit_price.value is not None and item.unit_price.value < Decimal("0"):
            warnings.append(f"Line {idx} unit price is negative ({item.unit_price.value})")
        if item.line_total.value is not None and item.line_total.value < Decimal("0"):
            warnings.append(f"Line {idx} total is negative ({item.line_total.value})")

    for label, field in (
        ("subtotal", invoice.subtotal),
        ("tax_amount", invoice.tax_amount),
        ("discount", invoice.discount),
    ):
        if field.value is not None and field.value < Decimal("0"):
            warnings.append(f"{label} is negative ({field.value})")

    if invoice.grand_total.value is not None and invoice.grand_total.value <= Decimal("0"):
        warnings.append(f"grand_total is zero or negative ({invoice.grand_total.value})")

    if failures:
        return FinancialCheck(
            id="numeric_validity",
            name="Numeric validity",
            status=CheckStatus.FAIL,
            explanation="; ".join(failures + warnings) + ".",
        )
    if warnings:
        return FinancialCheck(
            id="numeric_validity",
            name="Numeric validity",
            status=CheckStatus.WARN,
            explanation="; ".join(warnings) + ".",
        )
    return FinancialCheck(
        id="numeric_validity",
        name="Numeric validity",
        status=CheckStatus.PASS,
        explanation="All numeric quantities and monetary amounts are valid.",
    )


def _check_line_items(invoice: InvoiceData, spec: Optional[CurrencySpec]) -> FinancialCheck:
    if not invoice.line_items:
        return FinancialCheck(
            id="line_item_math",
            name="Line-item arithmetic",
            status=CheckStatus.UNVERIFIABLE,
            explanation="No line items captured; line-item arithmetic cannot be verified.",
        )
    if spec is None:
        curr_label = invoice.currency.value or "missing"
        return FinancialCheck(
            id="line_item_math",
            name="Line-item arithmetic",
            status=CheckStatus.UNVERIFIABLE,
            explanation=(
                f"Blocked by currency validity ({curr_label}): line-item rounding "
                "cannot be verified without a supported ISO currency."
            ),
            related_values={"root_cause": "currency_validity", "currency": curr_label},
        )

    failed_lines: list[str] = []
    unverifiable_lines: list[int] = []

    for idx, item in enumerate(invoice.line_items, start=1):
        qty = item.quantity.value
        unit_price = item.unit_price.value
        line_total = item.line_total.value
        if qty is None or unit_price is None or line_total is None:
            unverifiable_lines.append(idx)
            continue
        expected = (qty * unit_price).quantize(spec.quantum, rounding=ROUND_HALF_UP)
        if abs(expected - line_total) > spec.tolerance:
            failed_lines.append(
                f"Line {idx}: {qty} × {unit_price} = {expected}, captured {line_total}"
            )

    if failed_lines:
        return FinancialCheck(
            id="line_item_math",
            name="Line-item arithmetic",
            status=CheckStatus.FAIL,
            explanation="Line-item mismatch: " + "; ".join(failed_lines) + ".",
        )
    if unverifiable_lines:
        return FinancialCheck(
            id="line_item_math",
            name="Line-item arithmetic",
            status=CheckStatus.UNVERIFIABLE,
            explanation=f"Line(s) {', '.join(map(str, unverifiable_lines))} missing quantity, unit price, or total.",
        )
    return FinancialCheck(
        id="line_item_math",
        name="Line-item arithmetic",
        status=CheckStatus.PASS,
        explanation=f"All {len(invoice.line_items)} line item(s) match quantity × unit price within ±{spec.tolerance}.",
    )


def _check_subtotal(invoice: InvoiceData, spec: Optional[CurrencySpec]) -> FinancialCheck:
    if spec is None:
        curr_label = invoice.currency.value or "missing"
        return FinancialCheck(
            id="subtotal_math",
            name="Subtotal sum",
            status=CheckStatus.UNVERIFIABLE,
            explanation=(
                f"Blocked by currency validity ({curr_label}): subtotal precision "
                "cannot be verified without a supported ISO currency."
            ),
            related_values={"root_cause": "currency_validity", "currency": curr_label},
        )
    if not invoice.line_items or invoice.subtotal.value is None:
        return FinancialCheck(
            id="subtotal_math",
            name="Subtotal sum",
            status=CheckStatus.UNVERIFIABLE,
            explanation="Subtotal cannot be verified because line items or subtotal are missing.",
        )
    if any(item.line_total.value is None for item in invoice.line_items):
        return FinancialCheck(
            id="subtotal_math",
            name="Subtotal sum",
            status=CheckStatus.UNVERIFIABLE,
            explanation="Subtotal cannot be verified because one or more line totals are missing.",
        )

    line_sum = sum((item.line_total.value for item in invoice.line_items if item.line_total.value is not None), Decimal("0"))
    line_sum_q = line_sum.quantize(spec.quantum, rounding=ROUND_HALF_UP)
    subtotal_val = invoice.subtotal.value

    if abs(line_sum_q - subtotal_val) > spec.tolerance:
        return FinancialCheck(
            id="subtotal_math",
            name="Subtotal sum",
            status=CheckStatus.FAIL,
            explanation=f"Sum of line totals ({line_sum_q}) does not match subtotal ({subtotal_val}).",
            related_values={"line_sum": str(line_sum_q), "subtotal": str(subtotal_val)},
        )
    return FinancialCheck(
        id="subtotal_math",
        name="Subtotal sum",
        status=CheckStatus.PASS,
        explanation=f"Sum of line totals ({line_sum_q}) matches subtotal ({subtotal_val}).",
        related_values={"line_sum": str(line_sum_q), "subtotal": str(subtotal_val)},
    )


def _check_total_reconciliation(invoice: InvoiceData, spec: Optional[CurrencySpec]) -> FinancialCheck:
    if spec is None:
        curr_label = invoice.currency.value or "missing"
        return FinancialCheck(
            id="total_reconciliation",
            name="Total reconciliation",
            status=CheckStatus.UNVERIFIABLE,
            explanation=(
                f"Total could not be fully verified — blocked by currency validity ({curr_label})."
            ),
            related_values={"root_cause": "currency_validity", "currency": curr_label},
        )
    if invoice.subtotal.value is None or invoice.grand_total.value is None:
        return FinancialCheck(
            id="total_reconciliation",
            name="Total reconciliation",
            status=CheckStatus.UNVERIFIABLE,
            explanation="Total could not be fully verified because subtotal or grand total is missing.",
        )

    subtotal = invoice.subtotal.value
    discount = invoice.discount.value if invoice.discount.value is not None else Decimal("0")
    tax = invoice.tax_amount.value if invoice.tax_amount.value is not None else Decimal("0")
    grand_total = invoice.grand_total.value

    expected = (subtotal - discount + tax).quantize(spec.quantum, rounding=ROUND_HALF_UP)
    related = {
        "subtotal": str(subtotal),
        "discount": str(discount),
        "tax_amount": str(tax),
        "expected_total": str(expected),
        "grand_total": str(grand_total),
    }

    if abs(expected - grand_total) > spec.tolerance:
        return FinancialCheck(
            id="total_reconciliation",
            name="Total reconciliation",
            status=CheckStatus.FAIL,
            explanation=(
                f"Grand total does not reconcile using the captured fields "
                f"({subtotal} - {discount} + {tax} = {expected}, captured {grand_total})."
            ),
            related_values=related,
        )
    return FinancialCheck(
        id="total_reconciliation",
        name="Total reconciliation",
        status=CheckStatus.PASS,
        explanation=f"Grand total reconciles ({subtotal} - {discount} + {tax} = {expected}).",
        related_values=related,
    )


def run_financial_checks(invoice: InvoiceData) -> list[FinancialCheck]:
    """Run all deterministic financial, date, numeric, and required-field checks."""
    spec = get_currency_spec(invoice.currency.value)
    return [
        _check_required_fields(invoice),
        _check_currency(invoice, spec),
        _check_dates(invoice),
        _check_numeric_validity(invoice),
        _check_line_items(invoice, spec),
        _check_subtotal(invoice, spec),
        _check_total_reconciliation(invoice, spec),
    ]


def determine_outcome(
    invoice: InvoiceData,
    checks: list[FinancialCheck],
    duplicate_result: Optional[DuplicateResult] = None,
) -> Outcome:
    """Determine overall review outcome; any uncertainty, warning, failure, or duplicate requires review."""
    if any(c.status in {CheckStatus.FAIL, CheckStatus.WARN, CheckStatus.UNVERIFIABLE} for c in checks):
        return Outcome.REVIEW_REQUIRED

    if duplicate_result is not None and duplicate_result.tier in {
        DuplicateTier.CONFIRMED,
        DuplicateTier.POTENTIAL,
    }:
        return Outcome.REVIEW_REQUIRED

    required_fields = (
        invoice.vendor_name,
        invoice.invoice_number,
        invoice.invoice_date,
        invoice.currency,
        invoice.grand_total,
    )
    if any(f.state in {FieldState.MISSING, FieldState.UNCERTAIN} for f in required_fields):
        return Outcome.REVIEW_REQUIRED

    optional_fields = (
        invoice.due_date,
        invoice.po_number,
        invoice.subtotal,
        invoice.tax_amount,
        invoice.discount,
    )
    if any(f.state == FieldState.UNCERTAIN for f in optional_fields):
        return Outcome.REVIEW_REQUIRED

    for item in invoice.line_items:
        for f in (item.description, item.quantity, item.unit_price, item.line_total):
            if f.state == FieldState.UNCERTAIN:
                return Outcome.REVIEW_REQUIRED

    return Outcome.CHECKS_PASSED
