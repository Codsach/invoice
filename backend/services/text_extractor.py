"""PDF text extraction (PyMuPDF) and pixel/timeout-bounded image OCR (Tesseract)."""

import io
import math
from dataclasses import dataclass
from typing import Literal

import fitz  # PyMuPDF
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

from backend.config import settings
from backend.services.file_validator import AllowedFileKind

_MIN_DIGITAL_PDF_CHARS = 30
_MIN_FINAL_TEXT_CHARS = 10
_DEFAULT_DPI = 250


class TextExtractionError(Exception):
    """Structured error raised when a document cannot be read or OCR'd."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedDocumentText:
    raw_text: str
    source_kind: Literal["digital_pdf", "ocr_pdf", "ocr_image"]
    page_count: int


def _configure_tesseract() -> None:
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


def _run_ocr_on_image(image: Image.Image) -> str:
    """Normalize image and run Tesseract OCR with a strict timeout."""
    _configure_tesseract()
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels

    width, height = image.size
    if width * height > settings.max_image_pixels:
        raise TextExtractionError(
            422,
            "IMAGE_TOO_LARGE",
            "Image dimensions exceed the maximum allowed pixel limit.",
        )

    normalized = ImageOps.exif_transpose(image).convert("RGB")
    try:
        data = pytesseract.image_to_data(
            normalized,
            output_type=pytesseract.Output.DICT,
            config="--psm 6",
            timeout=settings.ocr_timeout_seconds,
        )
        lines: dict[tuple[int, int, int], list[tuple[int, str]]] = {}
        n = len(data.get("text", []))
        for i in range(n):
            word = (data["text"][i] or "").strip()
            if not word:
                continue
            key = (
                int(data["block_num"][i]),
                int(data["par_num"][i]),
                int(data["line_num"][i]),
            )
            left = int(data["left"][i])
            lines.setdefault(key, []).append((left, word))

        if lines:
            reconstructed: list[str] = []
            for key in sorted(lines.keys()):
                row_words = [w for _, w in sorted(lines[key], key=lambda pair: pair[0])]
                reconstructed.append("  ".join(row_words))
            joined = "\n".join(reconstructed).strip()
            if joined:
                return joined

        return pytesseract.image_to_string(
            normalized,
            config="--psm 6",
            timeout=settings.ocr_timeout_seconds,
        )
    except RuntimeError as exc:
        raise TextExtractionError(
            504,
            "OCR_TIMEOUT",
            "OCR processing timed out on this document.",
        ) from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise TextExtractionError(
            500,
            "OCR_UNAVAILABLE",
            "OCR engine (Tesseract) is not available on the server.",
        ) from exc


def _non_whitespace_len(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def _extract_from_pdf(file_path: str) -> ExtractedDocumentText:
    try:
        doc = fitz.open(file_path)
    except Exception as exc:
        raise TextExtractionError(
            422,
            "UNREADABLE_DOCUMENT",
            "The PDF file appears to be corrupt or unreadable.",
        ) from exc

    try:
        page_count = doc.page_count
        if page_count == 0:
            raise TextExtractionError(
                422,
                "UNREADABLE_DOCUMENT",
                "The PDF file contains no pages.",
            )
        if page_count > settings.max_pdf_pages:
            raise TextExtractionError(
                422,
                "TOO_MANY_PAGES",
                f"PDF exceeds the maximum allowed {settings.max_pdf_pages} pages.",
            )

        digital_pages = [page.get_text("text") for page in doc]
        digital_text = "\n".join(digital_pages).strip()
        if _non_whitespace_len(digital_text) >= _MIN_DIGITAL_PDF_CHARS:
            return ExtractedDocumentText(
                raw_text=digital_text,
                source_kind="digital_pdf",
                page_count=page_count,
            )

        ocr_pages: list[str] = []
        for page in doc:
            rect = page.rect
            scale = _DEFAULT_DPI / 72.0
            projected_pixels = (rect.width * scale) * (rect.height * scale)
            if projected_pixels > settings.max_image_pixels and projected_pixels > 0:
                scale *= math.sqrt(settings.max_image_pixels / projected_pixels)

            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            with Image.open(io.BytesIO(pix.tobytes("png"))) as img:
                ocr_pages.append(_run_ocr_on_image(img))

        ocr_text = "\n".join(ocr_pages).strip()
        return ExtractedDocumentText(
            raw_text=ocr_text,
            source_kind="ocr_pdf",
            page_count=page_count,
        )
    finally:
        doc.close()


def _extract_from_image(file_path: str) -> ExtractedDocumentText:
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(file_path) as img:
            img.verify()
        with Image.open(file_path) as img:
            text = _run_ocr_on_image(img).strip()
    except TextExtractionError:
        raise
    except Image.DecompressionBombError as exc:
        raise TextExtractionError(
            422,
            "IMAGE_TOO_LARGE",
            "Image dimensions exceed the maximum allowed pixel limit.",
        ) from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise TextExtractionError(
            422,
            "UNREADABLE_DOCUMENT",
            "The image file appears to be corrupt or unreadable.",
        ) from exc

    return ExtractedDocumentText(
        raw_text=text,
        source_kind="ocr_image",
        page_count=1,
    )


def extract_document_text(file_path: str, file_kind: AllowedFileKind) -> ExtractedDocumentText:
    """Extract text from a validated PDF or image temp file."""
    if file_kind == "pdf":
        result = _extract_from_pdf(file_path)
    else:
        result = _extract_from_image(file_path)

    if _non_whitespace_len(result.raw_text) < _MIN_FINAL_TEXT_CHARS:
        raise TextExtractionError(
            422,
            "EMPTY_DOCUMENT_TEXT",
            "No readable text could be extracted from this document.",
        )
    return result
