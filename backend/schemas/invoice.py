"""Pydantic schemas for raw AI/regex extraction and verified invoice data."""

from decimal import Decimal
from enum import Enum
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class RawLineItem(BaseModel):
    """Unverified line item returned by an ExtractionProvider or regex fallback."""

    description: Optional[str] = None
    quantity: Optional[str] = None
    unit_price: Optional[str] = None
    line_total: Optional[str] = None


class RawInvoiceExtraction(BaseModel):
    """Unverified extraction payload; backend independently verifies evidence into InvoiceData."""

    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None
    currency: Optional[str] = None
    line_items: list[RawLineItem] = Field(default_factory=list)
    subtotal: Optional[str] = None
    tax_amount: Optional[str] = None
    discount: Optional[str] = None
    grand_total: Optional[str] = None


class FieldState(str, Enum):
    EXTRACTED = "extracted"
    UNCERTAIN = "uncertain"
    MISSING = "missing"
    CORRECTED = "corrected"


class FieldValue(BaseModel, Generic[T]):
    """Wrapped invoice field with deterministic evidence state."""

    value: Optional[T] = None
    state: FieldState
    source_text: Optional[str] = None
    reason: Optional[str] = None


class LineItem(BaseModel):
    """Verified invoice line item using Decimal for numeric values."""

    description: FieldValue[str]
    quantity: FieldValue[Decimal]
    unit_price: FieldValue[Decimal]
    line_total: FieldValue[Decimal]


class InvoiceData(BaseModel):
    """Verified invoice structure with per-field evidence and states."""

    vendor_name: FieldValue[str]
    invoice_number: FieldValue[str]
    invoice_date: FieldValue[str]
    due_date: FieldValue[str]
    po_number: FieldValue[str]
    currency: FieldValue[str]
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: FieldValue[Decimal]
    tax_amount: FieldValue[Decimal]
    discount: FieldValue[Decimal]
    grand_total: FieldValue[Decimal]
