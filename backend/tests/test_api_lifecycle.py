"""Integration tests for FastAPI invoice processing, verification, errors, and registry reset."""

import fitz
from fastapi.testclient import TestClient

from backend.config import settings
from backend.main import app, get_extraction_provider, get_registry
from backend.schemas.invoice import RawInvoiceExtraction, RawLineItem
from backend.services.extraction_provider import ExtractionProvider, ExtractionProviderError
from backend.storage.registry_memory import InMemoryRegistryRepository


class _StubProvider(ExtractionProvider):
    def __init__(self, result: RawInvoiceExtraction | None = None, fail: bool = False):
        self._result = result
        self._fail = fail

    async def extract(self, raw_text: str) -> RawInvoiceExtraction:
        if self._fail or self._result is None:
            raise ExtractionProviderError("Simulated provider outage")
        return self._result


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _sample_pdf() -> bytes:
    return _make_pdf_bytes(
        "Acme Supplies Ltd\n"
        "Invoice Number: INV-500\n"
        "Invoice Date: 2026-11-15\n"
        "Currency: GBP\n"
        "Paper Box  2  50.00  100.00\n"
        "Subtotal: 100.00\n"
        "VAT: 20.00\n"
        "Grand Total: 120.00\n"
    )


def _sample_extraction() -> RawInvoiceExtraction:
    return RawInvoiceExtraction(
        vendor_name="Acme Supplies Ltd",
        invoice_number="INV-500",
        invoice_date="2026-11-15",
        currency="GBP",
        line_items=[
            RawLineItem(description="Paper Box", quantity="2", unit_price="50.00", line_total="100.00")
        ],
        subtotal="100.00",
        tax_amount="20.00",
        grand_total="120.00",
    )


def test_health_and_full_process_verify_duplicate_lifecycle(monkeypatch):
    repo = InMemoryRegistryRepository()
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(_sample_extraction())
    monkeypatch.setattr(settings, "enable_registry_reset", True)

    try:
        client = TestClient(app)

        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "ok"

        pdf_bytes = _sample_pdf()
        r1 = client.post(
            "/api/invoices/process",
            files={"file": ("invoice1.pdf", pdf_bytes, "application/pdf")},
        )
        assert r1.status_code == 200, r1.text
        data1 = r1.json()
        inv_id = data1["id"]
        assert data1["outcome"] == "checks_passed"
        assert data1["duplicate_result"]["tier"] == "none_found"

        # Verify updates the same record (self-excluded from duplicate check)
        r_verify = client.post(
            "/api/invoices/verify",
            json={
                "id": inv_id,
                "corrected_fields": {
                    "po_number": "PO-9001",
                },
            },
        )
        assert r_verify.status_code == 200, r_verify.text
        v_data = r_verify.json()
        assert v_data["id"] == inv_id
        assert v_data["invoice"]["po_number"]["value"] == "PO-9001"
        assert v_data["invoice"]["po_number"]["state"] == "corrected"
        assert v_data["duplicate_result"]["tier"] == "none_found"

        # Re-uploading the identical PDF creates a new record flagged as confirmed duplicate
        r2 = client.post(
            "/api/invoices/process",
            files={"file": ("renamed_copy.pdf", pdf_bytes, "application/pdf")},
        )
        assert r2.status_code == 200
        data2 = r2.json()
        assert data2["id"] != inv_id
        assert data2["duplicate_result"]["tier"] == "confirmed"
        assert data2["outcome"] == "review_required"

        # Reset registry
        r_del = client.delete("/api/registry")
        assert r_del.status_code == 200
        assert repo.get(inv_id) is None
    finally:
        app.dependency_overrides.clear()


def test_llm_outage_falls_back_to_regex_and_flags_review():
    repo = InMemoryRegistryRepository()
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(fail=True)

    try:
        client = TestClient(app)
        res = client.post(
            "/api/invoices/process",
            files={"file": ("inv.pdf", _sample_pdf(), "application/pdf")},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["extraction_mode"] == "regex_fallback"
        assert body["notice"] is not None
        assert body["outcome"] == "review_required"
    finally:
        app.dependency_overrides.clear()


def test_file_validation_errors_not_registered():
    repo = InMemoryRegistryRepository()
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(_sample_extraction())

    try:
        client = TestClient(app)

        empty_res = client.post(
            "/api/invoices/process",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        assert empty_res.status_code == 400
        assert empty_res.json()["code"] == "EMPTY_FILE"

        bad_type_res = client.post(
            "/api/invoices/process",
            files={"file": ("fake.pdf", b"NOT_A_PDF_BYTES", "application/pdf")},
        )
        assert bad_type_res.status_code == 415
        assert bad_type_res.json()["code"] == "UNSUPPORTED_FILE_TYPE"

        assert repo.list_other("none") == []
    finally:
        app.dependency_overrides.clear()
