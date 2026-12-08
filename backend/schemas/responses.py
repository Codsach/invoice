"""API request and response schemas."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.schemas.checks import DuplicateResult, FinancialCheck, Outcome
from backend.schemas.invoice import InvoiceData


class InvoiceProcessResponse(BaseModel):
    id: str
    extraction_mode: Literal["llm", "regex_fallback"]
    notice: Optional[str] = None
    invoice: InvoiceData
    checks: list[FinancialCheck] = Field(default_factory=list)
    duplicate_result: DuplicateResult
    outcome: Outcome


class CorrectedLineItemInput(BaseModel):
    description: Optional[str] = None
    quantity: Optional[str] = None
    unit_price: Optional[str] = None
    line_total: Optional[str] = None


class CorrectedFieldsInput(BaseModel):
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None
    currency: Optional[str] = None
    line_items: Optional[list[CorrectedLineItemInput]] = None
    subtotal: Optional[str] = None
    tax_amount: Optional[str] = None
    discount: Optional[str] = None
    grand_total: Optional[str] = None


class VerifyRequest(BaseModel):
    id: str
    corrected_fields: CorrectedFieldsInput


class ErrorResponse(BaseModel):
    code: str
    message: str
