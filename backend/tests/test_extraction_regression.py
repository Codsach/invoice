"""Regression tests (Tests A-E) for PDF/OCR/AI/regex extraction and failure modes."""

import io
from decimal import Decimal
from pathlib import Path

import fitz
import pytesseract
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from backend.main import app, get_extraction_provider, get_registry
from backend.schemas.invoice import FieldState, RawInvoiceExtraction, RawLineItem
from backend.services.extraction_provider import ExtractionProvider, ExtractionProviderError
from backend.services.regex_fallback import extract_with_regex
from backend.storage.registry_memory import InMemoryRegistryRepository

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "invoices"


class _StubProvider(ExtractionProvider):
    def __init__(self, result: RawInvoiceExtraction | None = None, exc: Exception | None = None):
        self._result = result
        self._exc = exc

    async def extract(self, raw_text: str) -> RawInvoiceExtraction:
        if self._exc is not None:
            raise self._exc
        assert self._result is not None
        return self._result


def _make_image_only_pdf() -> bytes:
    """Create a PDF containing an embedded raster image (no selectable text layer)."""
    img = Image.new("RGB", (600, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "SOUTHERN FACILITY MART", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(fitz.Rect(50, 50, 550, 350), stream=buf.getvalue())
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _mock_ocr_dict_from_lines(lines: list[str]) -> dict:
    """Build a pytesseract Output.DICT payload preserving horizontal row layout."""
    text, block_num, par_num, line_num, left = [], [], [], [], []
    for l_idx, row in enumerate(lines, start=1):
        x = 50
        for token in row.split("  "):
            token = token.strip()
            if not token:
                continue
            text.append(token)
            block_num.append(1)
            par_num.append(1)
            line_num.append(l_idx)
            left.append(x)
            x += 120
    return {
        "text": text,
        "block_num": block_num,
        "par_num": par_num,
        "line_num": line_num,
        "left": left,
    }


def test_a_scanned_pdf_extracts_line_items_and_inr_totals_and_regex_fallback(monkeypatch):
    ocr_lines = [
        "TAX INVOICE  SYNTHETIC TEST DOCUMENT",
        "SOUTHERN FACILITY MART",
        "12 MG Road, Bengaluru",
        "Invoice No.: SFM/26-27/088",
        "Invoice Date: 04-Dec-2026",
        "Due Date: 18-Dec-2026",
        "Currency: INR",
        "Description  Quantity  Unit Price  Line Total",
        "Cleaning supplies bundle  6  650.00  3,900.00",
        "Floor cleaner, 5 litre  4  380.00  1,520.00",
        "Subtotal: INR 5,420.00",
        "Discount: INR 0.00",
        "GST: INR 975.60",
        "Grand Total: INR 6,395.60",
    ]
    monkeypatch.setattr(
        pytesseract,
        "image_to_data",
        lambda *args, **kwargs: _mock_ocr_dict_from_lines(ocr_lines),
    )

    # Verify regex fallback skips TAX INVOICE / SYNTHETIC TEST DOCUMENT and extracts SFM/26-27/088
    rx = extract_with_regex("\n".join(ocr_lines))
    assert rx.vendor_name == "SOUTHERN FACILITY MART"
    assert rx.invoice_number == "SFM/26-27/088"
    assert len(rx.line_items) == 2
    assert rx.subtotal == "5420.00"
    assert rx.tax_amount == "975.60"
    assert rx.discount == "0.00"
    assert rx.grand_total == "6395.60"

    # Verify full scanned PDF pipeline with AI extraction
    repo = InMemoryRegistryRepository()
    stub_ai = RawInvoiceExtraction(
        vendor_name="SOUTHERN FACILITY MART",
        invoice_number="SFM/26-27/088",
        invoice_date="04-Dec-2026",
        due_date="18-Dec-2026",
        currency="INR",
        line_items=[
            RawLineItem(description="Cleaning supplies bundle", quantity="6", unit_price="650.00", line_total="3900.00"),
            RawLineItem(description="Floor cleaner, 5 litre", quantity="4", unit_price="380.00", line_total="1520.00"),
        ],
        subtotal="5420.00",
        tax_amount="975.60",
        discount="0.00",
        grand_total="6395.60",
    )
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(result=stub_ai)
    try:
        client = TestClient(app)
        res = client.post(
            "/api/invoices/process",
            files={"file": ("02_scanned_invoice.pdf", _make_image_only_pdf(), "application/pdf")},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        inv = body["invoice"]
        assert len(inv["line_items"]) == 2
        assert Decimal(inv["subtotal"]["value"]) == Decimal("5420.00")
        assert Decimal(inv["tax_amount"]["value"]) == Decimal("975.60")
        assert Decimal(inv["grand_total"]["value"]) == Decimal("6395.60")
        # Source evidence is line-bounded and does not bleed across neighbouring fields
        assert inv["discount"]["source_text"] == "Discount: INR 0.00"
        assert inv["invoice_number"]["source_text"] == "Invoice No.: SFM/26-27/088"
        assert body["outcome"] == "checks_passed"

        # Re-uploading identical scanned PDF flags confirmed duplicate
        dup_res = client.post(
            "/api/invoices/process",
            files={"file": ("02_scanned_copy.pdf", _make_image_only_pdf(), "application/pdf")},
        )
        assert dup_res.status_code == 200
        assert dup_res.json()["duplicate_result"]["tier"] == "confirmed"
        assert dup_res.json()["outcome"] == "review_required"
    finally:
        app.dependency_overrides.clear()


def test_b_digital_pdf_extracts_all_headers_and_line_items():
    pdf_path = FIXTURES_DIR / "01_clean_gbp.pdf"
    repo = InMemoryRegistryRepository()
    stub_ai = RawInvoiceExtraction(
        vendor_name="Oakwood Office Supplies Ltd",
        invoice_number="INV-2026-101",
        invoice_date="2026-11-10",
        due_date="2026-12-10",
        po_number="PO-4402",
        currency="GBP",
        line_items=[
            RawLineItem(description="A4 Copy Paper (Box)", quantity="5", unit_price="30.00", line_total="150.00"),
            RawLineItem(description="Toner Cartridge", quantity="2", unit_price="50.00", line_total="100.00"),
        ],
        subtotal="250.00",
        tax_amount="50.00",
        grand_total="300.00",
    )
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(result=stub_ai)
    try:
        client = TestClient(app)
        res = client.post(
            "/api/invoices/process",
            files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
        )
        assert res.status_code == 200
        body = res.json()
        inv = body["invoice"]
        assert inv["vendor_name"]["value"] == "Oakwood Office Supplies Ltd"
        assert inv["invoice_number"]["value"] == "INV-2026-101"
        assert len(inv["line_items"]) == 2
        assert Decimal(inv["subtotal"]["value"]) == Decimal("250.00")
        assert Decimal(inv["tax_amount"]["value"]) == Decimal("50.00")
        assert Decimal(inv["grand_total"]["value"]) == Decimal("300.00")
        assert body["outcome"] == "checks_passed"
    finally:
        app.dependency_overrides.clear()


def test_c_image_upload_extracts_headers_and_line_items(monkeypatch):
    png_path = FIXTURES_DIR / "02_scanned_low_quality.png"
    ocr_lines = [
        "Meadowbrook Cleaning Services",
        "Invoice No: MC-882",
        "Invoice Date: 12/11/2026",
        "Currency: GBP",
        "Deep Clean Service  1  150.00  150.00",
        "Subtotal: 150.00",
        "VAT: 30.00",
        "Grand Total: 180.00",
    ]
    monkeypatch.setattr(
        pytesseract,
        "image_to_data",
        lambda *args, **kwargs: _mock_ocr_dict_from_lines(ocr_lines),
    )

    repo = InMemoryRegistryRepository()
    stub_ai = RawInvoiceExtraction(
        vendor_name="Meadowbrook Cleaning Services",
        invoice_number="MC-882",
        invoice_date="12/11/2026",
        currency="GBP",
        line_items=[
            RawLineItem(description="Deep Clean Service", quantity="1", unit_price="150.00", line_total="150.00"),
        ],
        subtotal="150.00",
        tax_amount="30.00",
        grand_total="180.00",
    )
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(result=stub_ai)
    try:
        client = TestClient(app)
        res = client.post(
            "/api/invoices/process",
            files={"file": (png_path.name, png_path.read_bytes(), "image/png")},
        )
        assert res.status_code == 200
        body = res.json()
        inv = body["invoice"]
        assert inv["vendor_name"]["value"] == "Meadowbrook Cleaning Services"
        assert len(inv["line_items"]) == 1
        assert Decimal(inv["grand_total"]["value"]) == Decimal("180.00")
    finally:
        app.dependency_overrides.clear()


def test_d_missing_fields_are_preserved_and_never_invented():
    pdf_path = FIXTURES_DIR / "03_missing_fields.pdf"
    repo = InMemoryRegistryRepository()
    stub_ai = RawInvoiceExtraction(
        vendor_name="Riverbank Catering",
        invoice_number=None,
        invoice_date="2026-11-28",
        due_date=None,
        currency="GBP",
        line_items=[],
        subtotal=None,
        tax_amount=None,
        grand_total="95.00",
    )
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(result=stub_ai)
    try:
        client = TestClient(app)
        res = client.post(
            "/api/invoices/process",
            files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
        )
        assert res.status_code == 200
        body = res.json()
        inv = body["invoice"]
        assert inv["invoice_number"]["state"] == FieldState.MISSING.value
        assert inv["invoice_number"]["value"] is None
        assert inv["due_date"]["state"] == FieldState.MISSING.value
        assert inv["subtotal"]["state"] == FieldState.MISSING.value
        assert body["outcome"] == "review_required"
    finally:
        app.dependency_overrides.clear()


def test_e_extraction_failure_modes_are_clearly_distinguished(monkeypatch):
    repo = InMemoryRegistryRepository()

    # 1. OCR failure (Tesseract unavailable) -> 500 OCR_UNAVAILABLE, not registered
    def _raise_missing_tesseract(*args, **kwargs):
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "image_to_data", _raise_missing_tesseract)
    app.dependency_overrides[get_registry] = lambda: repo
    app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(
        result=RawInvoiceExtraction()
    )
    try:
        client = TestClient(app)
        png_path = FIXTURES_DIR / "02_scanned_low_quality.png"
        ocr_res = client.post(
            "/api/invoices/process",
            files={"file": (png_path.name, png_path.read_bytes(), "image/png")},
        )
        assert ocr_res.status_code == 500
        assert ocr_res.json()["code"] == "OCR_UNAVAILABLE"

        # 2. AI extraction failure -> falls back to regex_fallback with diagnostic reason in notice
        pdf_path = FIXTURES_DIR / "01_clean_gbp.pdf"
        app.dependency_overrides[get_extraction_provider] = lambda: _StubProvider(
            exc=ExtractionProviderError("Gemini returned 503 UNAVAILABLE.", reason_code="GEMINI_503_UNAVAILABLE")
        )
        ai_res = client.post(
            "/api/invoices/process",
            files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
        )
        assert ai_res.status_code == 200
        assert ai_res.json()["extraction_mode"] == "regex_fallback"
        assert "503 UNAVAILABLE" in (ai_res.json()["notice"] or "")
        assert ai_res.json()["outcome"] == "review_required"

        # 3. Schema validation failure on malformed JSON raises ValidationError cleanly
        try:
            RawInvoiceExtraction.model_validate_json('{"line_items": "not-a-list"}')
            assert False, "Expected ValidationError"
        except ValidationError:
            pass
    finally:
        app.dependency_overrides.clear()
