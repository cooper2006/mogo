"""会话能力基线物化与覆盖（066 FR-005 ~ FR-008 / FR-027）。

基线内嵌在会话文档的 ``capability_baseline`` 字段里：会话被删除时随文档一起消失，
天然满足 FR-008「不留残留」，也不新增需要清理的集合。

基线形状::

    {
      "preferences": { ... 八段 ... },
      "source_version": 3,          # 物化时用户偏好的版本（"偏好已更新"提示依据）
      "updated_at": "2026-11-26T...",
      "history": [ {基线快照}, ... ]  # 覆盖前被替换的旧基线，限长，供撤回（FR-007）
    }

读取**永不抛错**（坏数据降级为空偏好）；写入必须抛错（会话不存在 → 404）。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.db import get_db
from app.core.ids import to_backend_id
from app.core.tenant import add_tenant_scope

from .document import PreferenceDocument, dump_preferences, parse_document
from .store import CapabilityPreferenceStore

logger = logging.getLogger(__name__)

#: 会话文档里的基线字段名。
BASELINE_FIELD = "capability_baseline"

#: 会话集合名。
SESSIONS_COLLECTION = "chat_sessions"

#: 可撤回的历史基线保留条数（FR-007「保留可撤回的旧基线」）。
BASELINE_HISTORY_LIMIT = 5


class SessionNotFound(Exception):
    """会话不存在或不属于当前用户（端点层转 404，不泄露存在性）。"""

    status_code = 404


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_baseline(
    document: PreferenceDocument,
    *,
    source_version: int = 0,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """构造一份基线文档（物化与覆盖共用同一形状）。"""
    return {
        "preferences": dump_preferences(document),
        "source_version": int(source_version or 0),
        "updated_at": _now(),
        "history": list(history or []),
    }


def baseline_payload(session_doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """取出会话里的基线原文；没有基线或形状不对时返回 ``None``。"""
    if not isinstance(session_doc, dict):
        return None
    raw = session_doc.get(BASELINE_FIELD)
    if not isinstance(raw, dict):
        return None
    return raw


def baseline_document(session_doc: dict[str, Any] | None) -> PreferenceDocument:
    """基线 → 偏好文档（容错解析，坏数据等价空偏好）。"""
    raw = baseline_payload(session_doc) or {}
    return parse_document(raw.get("preferences"))


def baseline_source_version(session_doc: dict[str, Any] | None) -> int:
    raw = baseline_payload(session_doc) or {}
    try:
        return int(raw.get("source_version") or 0)
    except (TypeError, ValueError):
        return 0


def _session_filter(tenant_id: str, user_id: str, session_id: str) -> dict[str, Any] | None:
    try:
        backend_id = to_backend_id(session_id)
    except Exception:  # noqa: BLE001 - 非法 id 等价"不存在"
        return None
    if not backend_id:
        return None
    return add_tenant_scope(
        {"_id": backend_id, "user_id": str(user_id or "")}, tenant_id
    )


class SessionCapabilityBaselineStore:
    """会话基线读写（同名 store 便于端点与运行期共用同一份契约）。"""

    def __init__(self, preference_store: CapabilityPreferenceStore | None = None) -> None:
        self._preferences = preference_store or CapabilityPreferenceStore()

    async def _find_session(self, tenant_id: str, user_id: str, session_id: str) -> dict[str, Any] | None:
        filters = _session_filter(tenant_id, user_id, session_id)
        if filters is None:
            return None
        try:
            return await get_db()[SESSIONS_COLLECTION].find_one(
                filters, {BASELINE_FIELD: 1, "model_instance_id": 1}
            )
        except Exception as exc:  # noqa: BLE001 - 读取路径 fail-open 到"无基线"
            logger.warning("capability baseline read failed: %s", exc)
            return None

    async def materialize(
        self, *, tenant_id: str, user_id: str, session_id: str
    ) -> dict[str, Any] | None:
        """确保会话有基线：已有则原样返回，缺失才用当前偏好物化一次。

        只在**缺失**时写入，因此偏好更新不会回溯已建会话（FR-007）；写入失败不阻塞
        会话创建（基线是增强层，缺失等价"没有偏好"）。
        """
        if not tenant_id or not user_id or not session_id:
            return None
        session_doc = await self._find_session(tenant_id, user_id, session_id)
        if session_doc is None:
            return None
        existing = baseline_payload(session_doc)
        if existing is not None:
            return existing
        raw = await self._preferences.load_raw(tenant_id, user_id)
        document = parse_document((raw or {}).get("preferences"))
        baseline = build_baseline(
            document, source_version=int((raw or {}).get("version") or 0)
        )
        filters = _session_filter(tenant_id, user_id, session_id)
        if filters is None:
            return None
        try:
            await get_db()[SESSIONS_COLLECTION].update_one(
                filters, {"$set": {BASELINE_FIELD: baseline}}
            )
        except Exception as exc:  # noqa: BLE001 - 物化失败不阻塞会话
            logger.warning("capability baseline materialization failed: %s", exc)
            return None
        return baseline

    async def read(self, *, tenant_id: str, user_id: str, session_id: str) -> dict[str, Any]:
        """读基线；缺失时按"无偏好基线"返回（不抛错，不写入）。"""
        session_doc = await self._find_session(tenant_id, user_id, session_id)
        raw = await self._preferences.load_raw(tenant_id, user_id)
        preference_version = int((raw or {}).get("version") or 0)
        if session_doc is None:
            return {
                "preferences": dump_preferences(parse_document(None)),
                "source_version": 0,
                "updated_at": "",
                "history": [],
                "exists": False,
                "preference_version": preference_version,
            }
        baseline = baseline_payload(session_doc) or build_baseline(parse_document(None))
        return {
            **baseline,
            "preferences": dump_preferences(baseline_document(session_doc)),
            "history": list(baseline.get("history") or []),
            "exists": baseline_payload(session_doc) is not None,
            "preference_version": preference_version,
        }

    async def replace(
        self,
        *,
        tenant_id: str,
        user_id: str,
        session_id: str,
        document: PreferenceDocument,
        source_version: int = 0,
    ) -> dict[str, Any]:
        """整段覆盖会话基线；旧基线进 ``history`` 供撤回（FR-006 / FR-007）。

        覆盖只动会话文档，不动用户偏好，也不动员工档案物化快照。
        """
        session_doc = await self._find_session(tenant_id, user_id, session_id)
        if session_doc is None:
            raise SessionNotFound(session_id)
        previous = baseline_payload(session_doc)
        history: list[dict[str, Any]] = []
        if previous is not None:
            history = [previous, *list(previous.get("history") or [])][:BASELINE_HISTORY_LIMIT]
        baseline = build_baseline(document, source_version=source_version, history=history)
        filters = _session_filter(tenant_id, user_id, session_id)
        if filters is None:
            raise SessionNotFound(session_id)
        await get_db()[SESSIONS_COLLECTION].update_one(
            filters, {"$set": {BASELINE_FIELD: baseline}}
        )
        return baseline

    async def rollback(self, *, tenant_id: str, user_id: str, session_id: str) -> dict[str, Any]:
        """撤回上一次覆盖：恢复 ``history[0]``（FR-007 的"可撤回"）。"""
        session_doc = await self._find_session(tenant_id, user_id, session_id)
        if session_doc is None:
            raise SessionNotFound(session_id)
        current = baseline_payload(session_doc)
        history = list((current or {}).get("history") or [])
        if not history:
            return current or build_baseline(parse_document(None))
        restored = dict(history[0])
        restored["history"] = history[1:]
        restored["updated_at"] = _now()
        filters = _session_filter(tenant_id, user_id, session_id)
        if filters is None:
            raise SessionNotFound(session_id)
        await get_db()[SESSIONS_COLLECTION].update_one(
            filters, {"$set": {BASELINE_FIELD: restored}}
        )
        return restored


async def materialize_quietly(
    *, tenant_id: str, user_id: str, session_id: str
) -> dict[str, Any] | None:
    """建会话后用：基线物化失败不得影响建会话（基线缺失等价"无偏好"）。"""
    if not session_id:
        return None
    try:
        return await SessionCapabilityBaselineStore().materialize(
            tenant_id=tenant_id, user_id=user_id, session_id=str(session_id)
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("capability baseline materialization skipped: %s", exc)
        return None
