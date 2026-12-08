"""Abstract RegistryRepository interface and RegistryRecord model."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel

from backend.schemas.invoice import InvoiceData


class NormalizedKeys(BaseModel):
    """Conservative and aggressive keys computed from InvoiceData."""

    cons_vendor: Optional[str] = None
    cons_invoice_number: Optional[str] = None
    cons_currency: Optional[str] = None
    cons_grand_total: Optional[str] = None
    cons_invoice_date: Optional[str] = None

    agg_vendor: Optional[str] = None
    agg_invoice_number: Optional[str] = None


class RegistryRecord(BaseModel):
    """Persisted metadata for a processed invoice (original document is never stored)."""

    id: str
    created_at: datetime
    updated_at: datetime
    status: Literal["needs_review", "checks_passed"]
    file_sha256: str
    extraction_mode: Literal["llm", "regex_fallback"]
    notice: Optional[str] = None
    invoice: InvoiceData
    keys: NormalizedKeys


class RegistryRepository(ABC):
    """Interface for invoice registry persistence (in-memory or SQLite)."""

    @abstractmethod
    def get(self, invoice_id: str) -> Optional[RegistryRecord]:
        """Return record by ID, or None if not found."""

    @abstractmethod
    def list_other(self, exclude_id: str) -> list[RegistryRecord]:
        """Return all records except the one matching exclude_id."""

    @abstractmethod
    def insert(self, record: RegistryRecord) -> None:
        """Insert a new record."""

    @abstractmethod
    def update(self, record: RegistryRecord) -> None:
        """Update an existing record in place."""

    @abstractmethod
    def clear(self) -> None:
        """Delete all records from the registry."""
