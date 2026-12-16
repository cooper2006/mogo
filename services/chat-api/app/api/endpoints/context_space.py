"""Unified context-address endpoints (021).

Exposes the ``mogo://`` address space over HTTP so the router is reachable from
production, not only from tests. Without this the whole 021 layer (router +
four tenant adapters + delegated visibility + retrieval trace) was a library
that nothing called — implemented and green, but hollow in production.

Two endpoints:

* ``POST /api/context/resolve`` — resolve one address to tiered content plus the
  unified retrieval trace (017 FR-17). Supports a ``batch`` of addresses so a
  caller can hydrate several context slots in one round trip.
* ``GET /api/context/trace`` — read back a trace by id.

Visibility is **delegated**, never re-implemented: each address type is checked
by its owning backend (017 ``visible_to`` / 005-014-015 tenant isolation /
004-018 org scope / 002 participant set). Invisible addresses are reported
per-item rather than failing the whole batch, so one denied address cannot hide
the others.
"""

from __future__ import annotations
from app.infrastructure.observability.config import log_print

from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.context_space.router import resolve_memory
from app.context_space.trace import TraceRecord
from app.context_space.visibility import (
    ContextNotFoundError,
    ContextVisibilityError,
)

router = APIRouter(prefix="/api/v1/context", tags=["context"])

# 单次批量解析的地址数上限：防止超大 URI 列表放大检索与追踪开销。
MAX_BATCH_URIS = 200


class ResolveRequest(BaseModel):
    """Resolve one or more ``mogo://`` addresses."""

    uri: str = Field(default="", description="Single mogo:// address (ignored when batch is set)")
    uris: list[str] = Field(
        default_factory=list, max_length=MAX_BATCH_URIS, description="Batch of mogo:// addresses"
    )
    tier: Optional[str] = Field(default=None, description="Force a tier: L0 / L1 / L2")
    session_id: str = Field(default="", description="Bind the trace to a session (FR-17)")
    turn_id: str = Field(default="", description="Bind the trace to a turn (FR-17)")


class ResolvedItem(BaseModel):
    """One resolution outcome (success or a typed failure)."""

    uri: str
    ok: bool
    resolved: Optional[dict[str, Any]] = None
    error: str = ""
    reason: str = ""


class ResolveResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: dict[str, Any]


# --- in-memory trace ring (observability channel, not the 001 audit stream) ---


def _is_legacy_memory_uri(uri: str) -> bool:
    """D4: retired ``workspace`` / ``org`` memory segments → 404 (not 400)."""
    prefix = "mogo://memory/"
    if not uri.startswith(prefix):
        return False
    return uri[len(prefix):].split("/", 1)[0] in ("workspace", "org")


_TRACE_RING_SIZE = 200
# trace_id -> (tenant_id, user_id, trace). Traces are scoped to the tenant and
# the resolving user: the ring is process wide, so without both guards an
# authenticated tenant member could read back another user's trace by id.
_TRACE_RING: dict[str, tuple[str, str, dict[str, Any]]] = {}


def _remember_trace(trace: dict[str, Any], tenant_id: str = "", user_id: str = "") -> None:
    """Store a trace for later readback, evicting the oldest when full."""
    trace_id = str(trace.get("trace_id") or "")
    if not trace_id:
        return
    _TRACE_RING[trace_id] = (tenant_id, user_id, trace)
    while len(_TRACE_RING) > _TRACE_RING_SIZE:
        oldest = next(iter(_TRACE_RING))
        _TRACE_RING.pop(oldest, None)


@router.post("/resolve", response_model=ResolveResponse)
async def resolve_context(
    payload: ResolveRequest,
    authorization: str = Header(default=""),
) -> ResolveResponse:
    """Resolve ``mogo://`` addresses into tiered content + a unified trace.

    Delegates viewer resolution to the existing auth helper, then hands off to
    :func:`app.context_space.router.resolve_memory`, which routes to the owning
    tenant adapter and enforces backend-specific visibility.
    """
    # B1 / DEP-1: use the single server-side viewer context instead of reading
    # keys that resolve_session_user never returns (which silently produced an
    # empty viewer_id and made every visibility check degenerate).
    from app.memory.viewer import resolve_viewer_context

    viewer = await resolve_viewer_context(authorization)
    tenant_id = viewer.tenant_id

    uris = [u for u in ([payload.uri] if payload.uri else []) + list(payload.uris or []) if u]
    if not uris:
        raise HTTPException(status_code=400, detail="uri or uris is required")
    if len(uris) > 50:
        raise HTTPException(status_code=400, detail="at most 50 uris per request")

    items: list[ResolvedItem] = []
    traces: list[dict[str, Any]] = []
    for uri in uris:
        try:
            out = await resolve_memory(
                uri,
                viewer=viewer,
                tenant_id=tenant_id,
                tier=payload.tier,
                session_id=payload.session_id,
                turn_id=payload.turn_id,
            )
        except ContextVisibilityError:
            # Report per-item: a denied address must not fail the whole batch.
            items.append(
                ResolvedItem(uri=uri, ok=False, error="visibility_denied", reason="visibility_denied")
            )
            continue
        except ContextNotFoundError:
            items.append(
                ResolvedItem(uri=uri, ok=False, error="not_found", reason="unresolved")
            )
            continue
        except ValueError as exc:
            # D4: a retired ``workspace`` / ``org`` memory address maps to 404
            # (never leaked). Other malformed / unknown roots stay a 400 client
            # error, matching the 021 HTTP contract.
            if _is_legacy_memory_uri(uri):
                raise HTTPException(status_code=404, detail=str(exc))
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:  # noqa: BLE001 — never leak internals
            log_print(f"[api.endpoints.context_space] silent exception caught: {exc}", flush=True)
            items.append(
                ResolvedItem(uri=uri, ok=False, error="internal_error", reason=type(exc).__name__)
            )
            continue

        trace = out.get("trace") or {}
        if trace:
            traces.append(trace)
            _remember_trace(trace, tenant_id, viewer.user_id)
        items.append(ResolvedItem(uri=uri, ok=True, resolved=out.get("resolved") or {}))

    return ResolveResponse(
        code=0,
        message="ok",
        data={
            "items": [item.model_dump() for item in items],
            "resolved_count": sum(1 for i in items if i.ok),
            "failed_count": sum(1 for i in items if not i.ok),
            "traces": traces,
        },
    )


@router.get("/trace/{trace_id}", response_model=ResolveResponse)
async def get_context_trace(
    trace_id: str,
    authorization: str = Header(default=""),
) -> ResolveResponse:
    """Read back a unified retrieval trace by id (017 FR-17 replay)."""
    from app.memory.viewer import resolve_viewer_context

    viewer = await resolve_viewer_context(authorization)
    tenant_id = viewer.tenant_id
    entry = _TRACE_RING.get(str(trace_id))
    # 404 (not 403) for a foreign trace so its existence is not disclosed.
    if entry is None or entry[0] != tenant_id or entry[1] != viewer.user_id:
        raise HTTPException(status_code=404, detail="trace not found")
    return ResolveResponse(code=0, message="ok", data={"trace": entry[2]})


__all__ = ["TraceRecord", "router"]
