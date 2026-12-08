"""Schemas for deterministic financial checks, duplicate detection, and overall outcome."""

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CheckStatus(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    UNVERIFIABLE = "unverifiable"


class FinancialCheck(BaseModel):
    id: str
    name: str
    status: CheckStatus
    explanation: str
    related_values: dict[str, str] = Field(default_factory=dict)


class DuplicateTier(str, Enum):
    CONFIRMED = "confirmed"
    POTENTIAL = "potential"
    NONE_FOUND = "none_found"


class DuplicateMatch(BaseModel):
    matched_id: str
    matched_vendor: Optional[str] = None
    matched_invoice_number: Optional[str] = None
    matched_total: Optional[str] = None
    matched_currency: Optional[str] = None
    matched_fields: list[str]
    level: Literal["conservative", "aggressive", "file_hash"]


class DuplicateResult(BaseModel):
    tier: DuplicateTier
    summary: str
    matches: list[DuplicateMatch] = Field(default_factory=list)


class Outcome(str, Enum):
    CHECKS_PASSED = "checks_passed"
    REVIEW_REQUIRED = "review_required"
    PROCESSING_FAILED = "processing_failed"
