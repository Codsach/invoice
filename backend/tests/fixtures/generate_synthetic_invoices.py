"""Generate 7 synthetic invoices (no real personal or council data) for verification."""

from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = Path(__file__).parent / "invoices"


def _make_pdf(filename: str, lines: list[str]) -> Path:
    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for line in lines:
        page.insert_text((56, y), line, fontsize=11)
        y += 18
    path = OUT_DIR / filename
    doc.save(path)
    doc.close()
    return path


def _make_noisy_scan_png(filename: str, lines: list[str]) -> Path:
    img = Image.new("RGB", (900, 600), color=(248, 246, 240))
    draw = ImageDraw.Draw(img)
    y = 40
    for line in lines:
        draw.text((50, y), line, fill=(35, 35, 35))
        y += 32
    # Slight rotation and blur to simulate a low-quality scan
    rotated = img.rotate(1.2, expand=False, fillcolor=(248, 246, 240))
    blurred = rotated.filter(ImageFilter.GaussianBlur(radius=0.6))
    path = OUT_DIR / filename
    blurred.save(path, format="PNG")
    return path


def generate_all() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []

    # 1. Clean GBP digital PDF
    files.append(
        _make_pdf(
            "01_clean_gbp.pdf",
            [
                "Oakwood Office Supplies Ltd",
                "14 Market Lane, Bristol",
                "TAX INVOICE",
                "Invoice Number: INV-2026-101",
                "Invoice Date: 2026-11-10",
                "Due Date: 2026-12-10",
                "PO Number: PO-4402",
                "Currency: GBP",
                "A4 Copy Paper (Box)   Qty: 5   Unit Price: 30.00   Line Total: 150.00",
                "Toner Cartridge       Qty: 2   Unit Price: 50.00   Line Total: 100.00",
                "Subtotal: 250.00",
                "VAT (20%): 50.00",
                "Grand Total: 300.00",
            ],
        )
    )

    # 2. Low-quality scanned PNG
    files.append(
        _make_noisy_scan_png(
            "02_scanned_low_quality.png",
            [
                "Meadowbrook Cleaning Services",
                "Invoice No: MC-882",
                "Invoice Date: 12/11/2026",
                "Currency: GBP",
                "Deep Clean Service   1   150.00   150.00",
                "Subtotal: 150.00",
                "VAT: 30.00",
                "Grand Total: 180.00",
            ],
        )
    )

    # 3. Missing invoice number & subtotal
    files.append(
        _make_pdf(
            "03_missing_fields.pdf",
            [
                "Riverbank Catering",
                "Invoice Date: 2026-11-28",
                "Currency: GBP",
                "Buffet Lunch Service",
                "Grand Total: 95.00",
            ],
        )
    )

    # 4. Formatted duplicate of #1
    files.append(
        _make_pdf(
            "04_duplicate_formatted.pdf",
            [
                "Oakwood Office Supplies",
                "Invoice Number: 2026101",
                "Invoice Date: 2026-11-10",
                "Currency: GBP",
                "Subtotal: 250.00",
                "VAT: 50.00",
                "Grand Total: 300.00",
            ],
        )
    )

    # 5. Arithmetic error (grand total does not reconcile)
    files.append(
        _make_pdf(
            "05_arithmetic_error.pdf",
            [
                "Harbor IT Hardware Ltd",
                "Invoice Number: HIT-509",
                "Invoice Date: 2026-11-22",
                "Currency: GBP",
                "USB-C Dock   2   40.00   80.00",
                "Subtotal: 80.00",
                "VAT: 16.00",
                "Grand Total: 110.00",
            ],
        )
    )

    # 6. Corrupt / invalid PDF bytes
    corrupt_path = OUT_DIR / "06_corrupt_invalid.pdf"
    corrupt_path.write_bytes(b"NOT_A_REAL_PDF_FILE_CONTENT")
    files.append(corrupt_path)

    # 7. JPY zero-decimal invoice
    files.append(
        _make_pdf(
            "07_jpy_zero_decimal.pdf",
            [
                "Tokyo Stationery KK",
                "Invoice Number: JP-401",
                "Invoice Date: 2026-11-25",
                "Currency: JPY",
                "Archival Folders   10   1000   10000",
                "Label Printer       1   2500    2500",
                "Subtotal: 12500",
                "Tax: 1250",
                "Grand Total: 13750",
            ],
        )
    )

    return files


if __name__ == "__main__":
    created = generate_all()
    for p in created:
        print(p.name)
