"""Bounded upload reading, magic-byte validation, and SHA-256 hashing."""

import hashlib
from dataclasses import dataclass
from typing import Literal

from fastapi import UploadFile

from backend.config import settings

AllowedFileKind = Literal["pdf", "png", "jpeg"]

_CHUNK_SIZE = 64 * 1024  # 64 KB chunks


class FileValidationError(Exception):
    """Raised when an uploaded file fails size, emptiness, or magic-byte checks."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ValidatedUpload:
    data: bytes
    file_kind: AllowedFileKind
    sha256: str


def detect_file_kind(header: bytes) -> AllowedFileKind | None:
    """Detect supported file type strictly from magic bytes, never filename."""
    if header.startswith(b"%PDF-"):
        return "pdf"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


async def read_and_validate_upload(
    upload: UploadFile,
    max_bytes: int | None = None,
) -> ValidatedUpload:
    """
    Stream upload in bounded chunks up to max_bytes, verify non-empty and magic bytes,
    and compute SHA-256 of the raw file bytes.
    """
    limit = max_bytes if max_bytes is not None else settings.max_upload_bytes
    chunks: list[bytes] = []
    total_read = 0

    while True:
        chunk = await upload.read(_CHUNK_SIZE)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > limit:
            raise FileValidationError(
                413,
                "FILE_TOO_LARGE",
                f"File exceeds the maximum allowed size of {settings.max_upload_mb} MB.",
            )
        chunks.append(chunk)

    if total_read == 0:
        raise FileValidationError(
            400,
            "EMPTY_FILE",
            "The uploaded file is empty.",
        )

    data = b"".join(chunks)
    file_kind = detect_file_kind(data[:16])
    if file_kind is None:
        raise FileValidationError(
            415,
            "UNSUPPORTED_FILE_TYPE",
            "Only PDF, PNG, and JPG/JPEG invoices are supported.",
        )

    sha256 = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(data=data, file_kind=file_kind, sha256=sha256)
