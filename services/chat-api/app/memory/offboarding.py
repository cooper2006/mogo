"""Offboarding / deletion explicit invalidation (017 T037, H-3 / H-6).

When a user leaves (is offboarded or deleted) their memories must be **explicitly
invalidated** so they exit active retrieval:

* personal memories owned by the user (``owner_id == user_id``); and
* project memories the user *owns* (``project_owner_id == user_id`` — the N1
  disambiguator ties a project memory to its owner; a mere member leaving does
  not invalidate the owner's memory).

When a project is archived, its memories exit RAG default retrieval (H-6): while
``load_visible_project_keys`` already excludes archived projects from a member's
visible set, we additionally mark the memories ``invalidated`` so the fact is
explicit and auditable rather than implicit.

Invalidated memories stay structurally valid (so admin governance can still list
them, flagged) but are invisible to every normal viewer via
``scope.visible_to`` (a rejected/invalidated record is fail-closed there).
"""

from __future__ import annotations

import time
from typing import Any, Optional

from app.core.db import get_db
from app.core.tenant import resolve_tenant_id
from app.memory.store import COLLECTION
from app.memory.scope import (
    PROMOTION_STATUS_NONE,
    PROMOTION_STATUS_REJECTED,
)


def _invalidation_set(now: float, *, reason: str) -> dict[str, Any]:
    """失效一条记忆时要写入的字段集合。

    ``pending_department_id`` / ``promotion_status`` 一并处理（2026-12-02）：
    失效（离职 / 项目归档）意味着这条记忆已退出活跃检索与管理端默认可见，
    它的**待审批提升请求也随之作废**。此前只置 ``invalidated``，导致
    ``promotion_status`` 仍停在 ``pending``，admin 的待审批队列继续展示一条
    批了也不会生效的「僵尸」记录（``visible_to`` 对 invalidated 是 fail-closed）。

    这里把状态收敛到 ``rejected`` 而不是新造 ``cancelled``：``promotion_status``
    是封闭枚举（``scope.PROMOTION_STATUSES``），新增值会让前端与既有统计漏判；
    真正的「因失效而终止」由 ``promotion_resolved_reason`` 表达，审计可区分
    人工驳回与失效终止。恢复（``revalidate``）只清 ``invalidated``，不会把
    提升请求自动退回 pending —— 要提升须重新发起。
    """
    return {
        "invalidated": True,
        "invalidated_at": now,
        "invalidated_reason": reason,
        "pending_department_id": "",
        "promotion_status": PROMOTION_STATUS_REJECTED,
        "promotion_resolved_reason": f"invalidated:{reason}",
    }


async def invalidate_user_memories(
    tenant_id: str,
    user_id: str,
    *,
    reason: str = "owner_offboarded",
    db: Optional[Any] = None,
) -> int:
    """Mark a departed user's personal + owned-project memories as invalidated.

    Returns the number of memories modified. Safe to call with ``db=None`` (no-op
    returning 0) so callers in a DB-less context don't error.
    """
    db = db or get_db()
    if db is None or not tenant_id or not user_id:
        return 0
    tenant_id = resolve_tenant_id(tenant_id)
    now = time.time()
    # Scope the legs to their own scopes (N1): a *personal* memory is owned by
    # ``owner_id``; a *project* memory is owned by ``project_owner_id`` (the pair
    # ``(project_id, project_owner_id)`` disambiguates duplicate project rows). A
    # departing member's contribution to someone else's project therefore survives.
    # A *department* memory promoted from a project keeps its project_owner_id
    # (G-2 promotion only swaps scope/department_id), so it must be invalidated
    # by that retained owner too — otherwise offboarding misses promoted memories.
    result = await db[COLLECTION].update_many(
        {
            "tenant_id": tenant_id,
            "archived": {"$ne": True},
            "invalidated": {"$ne": True},
            "$or": [
                {"scope": "personal", "owner_id": user_id},
                {"scope": "project", "project_owner_id": user_id},
                {"scope": "department", "project_owner_id": user_id},
            ],
        },
        {"$set": _invalidation_set(now, reason=reason)},
    )
    return int(getattr(result, "modified_count", 0) or 0)


async def invalidate_project_memories(
    tenant_id: str,
    project_id: str,
    project_owner_id: str,
    *,
    reason: str = "project_archived",
    db: Optional[Any] = None,
) -> int:
    """H-6: a project's memories exit RAG default retrieval when it is archived.

    Marks all active (non-archived, non-already-invalidated) project memories of
    ``(project_id, project_owner_id)`` as invalidated. Returns the count.
    """
    db = db or get_db()
    if db is None or not tenant_id or not project_id or not project_owner_id:
        return 0
    tenant_id = resolve_tenant_id(tenant_id)
    now = time.time()
    result = await db[COLLECTION].update_many(
        {
            "tenant_id": tenant_id,
            "scope": "project",
            "project_id": project_id,
            "project_owner_id": project_owner_id,
            "archived": {"$ne": True},
            "invalidated": {"$ne": True},
        },
        {"$set": _invalidation_set(now, reason=reason)},
    )
    return int(getattr(result, "modified_count", 0) or 0)


async def restore_user_memories(
    tenant_id: str,
    user_id: str,
    *,
    db: Optional[Any] = None,
) -> int:
    """Undo :func:`invalidate_user_memories` (e.g. offboarding was reversed).

    Re-validates only memories that were invalidated for this user, leaving
    memories invalidated for other reasons untouched.
    """
    db = db or get_db()
    if db is None or not tenant_id or not user_id:
        return 0
    tenant_id = resolve_tenant_id(tenant_id)
    result = await db[COLLECTION].update_many(
        {
            "tenant_id": tenant_id,
            "invalidated": True,
            "invalidated_reason": "owner_offboarded",
            "$or": [
                {"scope": "personal", "owner_id": user_id},
                {"scope": "project", "project_owner_id": user_id},
                {"scope": "department", "project_owner_id": user_id},
            ],
        },
        {
            "$set": {"invalidated": False},
            "$unset": {
                "invalidated_at": "",
                "invalidated_reason": "",
            },
        },
    )
    return int(getattr(result, "modified_count", 0) or 0)


def is_effectively_invisible(promotion_status: str) -> bool:
    """A rejected promotion carries no visibility consequence (scope unchanged).

    Reserved helper: only ``approved`` mutates scope. Kept to document that the
    promotion state machine itself never hides a memory — visibility is governed
    by ``scope`` + ``invalidated`` + ``archived`` in :func:`scope.visible_to`.
    """
    return promotion_status not in (
        PROMOTION_STATUS_NONE,
        PROMOTION_STATUS_PENDING,
        PROMOTION_STATUS_APPROVED,
        PROMOTION_STATUS_REJECTED,
    )


__all__ = [
    "invalidate_project_memories",
    "invalidate_user_memories",
    "restore_user_memories",
]
