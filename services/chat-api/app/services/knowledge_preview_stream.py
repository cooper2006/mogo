from __future__ import annotations
from app.infrastructure.observability.config import log_print

from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import quote

from fastapi import HTTPException, status
from starlette.responses import FileResponse, StreamingResponse

from app.core.config import get_settings


def _iter_fileobj(fileobj: BinaryIO):
    try:
        while True:
            chunk = fileobj.read(1024 * 1024)
            if not chunk:
                break
            yield chunk
    finally:
        try:
            fileobj.close()
        except Exception as exc:
            log_print(f"[knowledge_preview] fileobj close failed: {exc}", flush=True)


def parse_byte_range(value: str, size: int) -> tuple[int, int] | None:
    """Parse one HTTP byte range. Multiple ranges are intentionally unsupported."""
    raw = str(value or "").strip()
    if not raw:
        return None
    if not raw.startswith("bytes=") or "," in raw or size <= 0:
        raise ValueError("invalid range")
    start_text, separator, end_text = raw[6:].partition("-")
    if not separator:
        raise ValueError("invalid range")
    if not start_text:
        suffix = int(end_text)
        if suffix <= 0:
            raise ValueError("invalid range")
        return max(0, size - suffix), size - 1
    start = int(start_text)
    if start < 0 or start >= size:
        raise ValueError("range outside file")
    end = int(end_text) if end_text else size - 1
    if end < start:
        raise ValueError("invalid range")
    return start, min(end, size - 1)


_ACTIVE_MEDIA_TYPES = (
    "text/html",
    "application/xhtml",
    "image/svg",
    "text/xml",
    "application/xml",
    "application/javascript",
    "text/javascript",
)
_ACTIVE_EXTENSIONS = {".html", ".htm", ".xhtml", ".svg", ".xml", ".js", ".mjs"}


def safe_inline_type(media_type: str, filename: str) -> tuple[str, bool]:
    """Return (media_type, inline) — active web content is forced to download."""
    value = str(media_type or "application/octet-stream").split(";")[0].strip().lower()
    suffix = Path(str(filename or "")).suffix.lower()
    if suffix in _ACTIVE_EXTENSIONS or any(value.startswith(item) or value == item for item in _ACTIVE_MEDIA_TYPES):
        return "application/octet-stream", False
    return value or "application/octet-stream", True


def _content_disposition(filename: str, inline: bool = True) -> str:
    safe = str(filename or "document").replace('"', "").replace("\r", "").replace("\n", "")
    ascii_name = "".join(ch if ord(ch) < 128 else "_" for ch in safe) or "document"
    kind = "inline" if inline else "attachment"
    return f'{kind}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(safe.encode("utf-8"))}'


def preview_response(
    *,
    document: dict[str, Any],
    storage_field: str,
    media_type: str,
    range_header: str = "",
):
    settings = get_settings()
    storage_key = str(document.get(storage_field) or "")
    if not storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="preview not ready")
    filename = str(document.get("original_filename") or document.get("filename") or document.get("name") or Path(storage_key).name)
    media_type, inline = safe_inline_type(media_type, filename)
    storage_type = str(document.get("storage_type") or settings.KNOWLEDGE_STORAGE_TYPE or "local").lower()
    if storage_type == "oss":
        return _oss_response(storage_key, media_type, range_header, filename=filename, inline=inline)
    return FileResponse(
        _local_path(storage_key),
        media_type=media_type,
        filename=filename,
        content_disposition_type="inline" if inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


def _local_path(storage_key: str) -> Path:
    root = Path(get_settings().KNOWLEDGE_LOCAL_STORAGE_DIR).expanduser().resolve()
    path = (root / storage_key.strip().lstrip("/").replace("\\", "/")).resolve()
    if root not in path.parents and path != root:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid file path")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="file not found")
    return path


def _oss_response(storage_key: str, media_type: str, range_header: str, *, filename: str = "", inline: bool = True):
    settings = get_settings()
    endpoint = settings.KNOWLEDGE_OSS_ENDPOINT or settings.OSS_ENDPOINT
    bucket_name = settings.KNOWLEDGE_OSS_BUCKET or settings.OSS_BUCKET_NAME
    try:
        import oss2  # type: ignore

        auth = oss2.Auth(settings.OSS_ACCESS_KEY_ID, settings.OSS_ACCESS_KEY_SECRET)
        bucket = oss2.Bucket(auth, endpoint, bucket_name)
        size = int(bucket.head_object(storage_key).content_length)
        try:
            byte_range = parse_byte_range(range_header, size)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="invalid byte range",
                headers={"Content-Range": f"bytes */{size}"},
            ) from exc
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Disposition": _content_disposition(filename or Path(storage_key).name, inline=inline),
            "X-Content-Type-Options": "nosniff",
        }
        response_status = status.HTTP_200_OK
        if byte_range:
            start, end = byte_range
            fileobj = bucket.get_object(storage_key, byte_range=(start, end))
            headers.update({
                "Content-Length": str(end - start + 1),
                "Content-Range": f"bytes {start}-{end}/{size}",
            })
            response_status = status.HTTP_206_PARTIAL_CONTENT
        else:
            fileobj = bucket.get_object(storage_key)
            headers["Content-Length"] = str(size)
        return StreamingResponse(
            _iter_fileobj(fileobj),
            media_type=media_type,
            status_code=response_status,
            headers=headers,
        )
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="oss dependency missing") from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="file not found") from exc


__all__ = ["parse_byte_range", "preview_response"]
