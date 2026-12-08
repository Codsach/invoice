"""Thread-safe in-memory RegistryRepository for hosted single-worker mode."""

import threading
from typing import Optional

from backend.storage.registry_base import RegistryRecord, RegistryRepository


class InMemoryRegistryRepository(RegistryRepository):
    """In-memory registry (resets on server restart or idle sleep)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, RegistryRecord] = {}

    def get(self, invoice_id: str) -> Optional[RegistryRecord]:
        with self._lock:
            rec = self._records.get(invoice_id)
            return rec.model_copy(deep=True) if rec else None

    def list_other(self, exclude_id: str) -> list[RegistryRecord]:
        with self._lock:
            return [
                rec.model_copy(deep=True)
                for rec_id, rec in self._records.items()
                if rec_id != exclude_id
            ]

    def insert(self, record: RegistryRecord) -> None:
        with self._lock:
            self._records[record.id] = record.model_copy(deep=True)

    def update(self, record: RegistryRecord) -> None:
        with self._lock:
            if record.id not in self._records:
                raise KeyError(f"Record {record.id} not found")
            self._records[record.id] = record.model_copy(deep=True)

    def clear(self) -> None:
        with self._lock:
            self._records.clear()
