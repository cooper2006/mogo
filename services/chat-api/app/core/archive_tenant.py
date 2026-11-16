"""Resolve the owning tenant of a GridFS-stored archive.

GridFS metadata is written with ``tenant_id``. Archives stored before the
tenant rename still carry ``main_id``, so both spellings are accepted on read
and the same helper serves every archive bucket (Skill packages, DSH plugin
tarballs).
"""

from __future__ import annotations

from typing import Any


def archive_tenant(*sources: dict[str, Any]) -> str:
    """Return the first non-empty tenant identifier found in ``sources``.

    Each source is inspected for ``tenant_id`` first and ``main_id`` second,
    so a legacy archive and a current row resolve to the same tenant.
    """
    for source in sources:
        if not source:
            continue
        for key in ("tenant_id", "main_id"):
            value = str(source.get(key) or "").strip()
            if value:
                return value
    return ""


__all__ = ["archive_tenant"]
