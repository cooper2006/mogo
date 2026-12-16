"""Bounded source-document I/O shared by parsing services."""

from __future__ import annotations

from pathlib import Path

MAX_SOURCE_BYTES = 512 * 1024 * 1024

_READ_CHUNK = 1024 * 1024


def write_bounded(reader, output, content_length: str | None = None) -> None:
    """Copy reader into output, refusing sources larger than MAX_SOURCE_BYTES."""
    if content_length and content_length.isdigit() and int(content_length) > MAX_SOURCE_BYTES:
        raise ValueError("source document exceeds size limit")
    total = 0
    while True:
        chunk = reader.read(_READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_SOURCE_BYTES:
            raise ValueError("source document exceeds size limit")
        output.write(chunk)


def read_text_bounded(path: Path) -> str:
    """Read a text document with a hard byte limit."""
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError("source document exceeds size limit")
    return path.read_text(encoding="utf-8", errors="replace")
