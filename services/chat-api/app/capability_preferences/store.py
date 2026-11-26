"""用户能力偏好的持久化与版本乐观锁（066 FR-010 / SC-008）。

存储形状::

    {
      "_id": ...,
      "tenant_id": "...", "user_id": "...",
      "version": 3,
      "preferences": { ... 八段 ... },
      "updated_at": "2026-11-26T..."
    }

读取**永不抛错**（坏数据/后端异常都降级为空偏好，保证运行期零回归）；
写入必须抛错，冲突转 :class:`PreferenceConflict` 由路由层映射成 409。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.db import get_db

from .document import PreferenceDocument, dump_preferences, parse_document

logger = logging.getLogger(__name__)

#: 集合名（mongo collection / panweidb 表）。
COLLECTION = "user_capability_preferences"


class PreferenceConflict(Exception):
    """版本冲突（066 SC-008：并发提交 100% 409，不静默覆盖）。"""

    status_code = 409

    def __init__(self, current_version: int) -> None:
        super().__init__("capability preference version conflict")
        self.current_version = int(current_version or 0)


def _scope(tenant_id: str, user_id: str) -> dict[str, Any]:
    # 身份只来自令牌（FR-030）：调用方传 ApiPrincipal 解析出的两个值。
    return {"tenant_id": str(tenant_id or ""), "user_id": str(user_id or "")}


class CapabilityPreferenceStore:
    async def load_raw(self, tenant_id: str, user_id: str) -> dict[str, Any] | None:
        """运行期读取：异常降级为 None（等价"无偏好"）。"""
        try:
            return await get_db()[COLLECTION].find_one(_scope(tenant_id, user_id))
        except Exception as exc:  # noqa: BLE001 - 运行期 fail-open 到"无偏好"
            logger.warning("capability preference read failed, degrade to empty: %s", exc)
            return None

    async def load(self, tenant_id: str, user_id: str) -> PreferenceDocument:
        raw = await self.load_raw(tenant_id, user_id)
        return parse_document((raw or {}).get("preferences"))

    async def save(
        self,
        *,
        tenant_id: str,
        user_id: str,
        document: PreferenceDocument,
        expected_version: int,
    ) -> PreferenceDocument:
        collection = get_db()[COLLECTION]
        current = await collection.find_one(_scope(tenant_id, user_id))
        current_version = int((current or {}).get("version") or 0)
        if int(expected_version or 0) != current_version:
            raise PreferenceConflict(current_version)
        preferences = dump_preferences(document)
        payload: dict[str, Any] = {
            **_scope(tenant_id, user_id),
            "version": current_version + 1,
            "preferences": preferences,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if current is None:
            try:
                await collection.insert_one(payload)
            except Exception as exc:  # noqa: BLE001 - 并发首写
                raise PreferenceConflict(current_version) from exc
        else:
            result = await collection.update_one(
                {**_scope(tenant_id, user_id), "version": current_version},
                {"$set": payload},
            )
            if int(getattr(result, "matched_count", 0) or 0) == 0:
                raise PreferenceConflict(current_version)
        return parse_document(preferences)
