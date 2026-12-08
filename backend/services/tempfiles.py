"""Scoped temporary file helper with unconditional cleanup."""

import os
import tempfile
from contextlib import contextmanager
from typing import Iterator


@contextmanager
def managed_temp_file(data: bytes, suffix: str) -> Iterator[str]:
    """Write bytes to a temp file and delete it in finally, even on error."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        yield path
    finally:
        try:
            if os.path.exists(path):
                os.unlink(path)
        except OSError:
            pass
