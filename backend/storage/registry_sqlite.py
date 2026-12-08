"""SQLite RegistryRepository for local development and testing."""

import sqlite3
import threading
from datetime import datetime
from typing import Optional

from backend.schemas.invoice import InvoiceData
from backend.storage.registry_base import NormalizedKeys, RegistryRecord, RegistryRepository


class SQLiteRegistryRepository(RegistryRepository):
    """Local file-backed SQLite invoice registry."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invoices (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    file_sha256 TEXT NOT NULL,
                    extraction_mode TEXT NOT NULL,
                    notice TEXT,
                    invoice_json TEXT NOT NULL,
                    keys_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _row_to_record(self, row: sqlite3.Row) -> RegistryRecord:
        return RegistryRecord(
            id=row["id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            status=row["status"],
            file_sha256=row["file_sha256"],
            extraction_mode=row["extraction_mode"],
            notice=row["notice"],
            invoice=InvoiceData.model_validate_json(row["invoice_json"]),
            keys=NormalizedKeys.model_validate_json(row["keys_json"]),
        )

    def get(self, invoice_id: str) -> Optional[RegistryRecord]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
            return self._row_to_record(row) if row else None

    def list_other(self, exclude_id: str) -> list[RegistryRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM invoices WHERE id != ?", (exclude_id,)).fetchall()
            return [self._row_to_record(r) for r in rows]

    def insert(self, record: RegistryRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO invoices (
                    id, created_at, updated_at, status, file_sha256,
                    extraction_mode, notice, invoice_json, keys_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.created_at.isoformat(),
                    record.updated_at.isoformat(),
                    record.status,
                    record.file_sha256,
                    record.extraction_mode,
                    record.notice,
                    record.invoice.model_dump_json(),
                    record.keys.model_dump_json(),
                ),
            )
            conn.commit()

    def update(self, record: RegistryRecord) -> None:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE invoices
                SET updated_at = ?, status = ?, notice = ?, invoice_json = ?, keys_json = ?
                WHERE id = ?
                """,
                (
                    record.updated_at.isoformat(),
                    record.status,
                    record.notice,
                    record.invoice.model_dump_json(),
                    record.keys.model_dump_json(),
                    record.id,
                ),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Record {record.id} not found")
            conn.commit()

    def clear(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM invoices")
            conn.commit()
