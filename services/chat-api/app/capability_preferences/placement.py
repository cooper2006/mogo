"""偏好 → 插件放置（066 FR-023 / FR-025 / Q7）。

放置口径（与 065 保持一致，只在"存在插件偏好"时接管）：

* 运行模式非按需（``off`` / ``forced``）：一律全量常驻，偏好里的 ``deferred``
  只作记录、不参与放置（fail-closed 降级，不清空偏好、不报错）。
* 运行模式按需且处于会话场景：常驻 = 偏好 ``eager`` ∪ 本轮显式选中；其余已启用
  插件以工具契约形式延迟拉起。
* 无插件偏好段（常用集合与模式都为空）：返回 ``None``，编译链路走 065 原路径，
  保证零回归（FR-033）。

读取**永不抛错**：偏好是收窄层，读不到就等价"没有偏好"。
"""

from __future__ import annotations

import logging

from .document import PLUGIN_MODE_DEFERRED, PLUGIN_MODE_EAGER, PreferenceDocument
from .store import CapabilityPreferenceStore

logger = logging.getLogger(__name__)


def plugin_placement_preference(document: PreferenceDocument) -> tuple[str, ...] | None:
    """算出偏好要求常驻的插件安装 id；无插件偏好段时返回 ``None``。

    规则：``plugins.enabled`` 是"我的常用集合"，其模式为 ``deferred`` 的项从常驻
    集合剔除（未设置模式默认 ``eager``）。``modes`` 里出现但不在常用集合的安装 id
    只作记录，不影响放置——常用集合才是常驻范围的表达。
    """
    enabled = tuple(document.plugins.enabled)
    modes = dict(document.plugins.modes)
    if not enabled and not modes:
        return None
    resident = tuple(
        plugin_id
        for plugin_id in enabled
        if modes.get(plugin_id, PLUGIN_MODE_EAGER) != PLUGIN_MODE_DEFERRED
    )
    return resident


async def plugin_placement(
    tenant_id: str,
    user_id: str,
    *,
    store: CapabilityPreferenceStore | None = None,
) -> tuple[str, ...] | None:
    """读取偏好并给出常驻插件集合；任何异常都降级为 ``None``（零回归）。"""
    if not tenant_id or not user_id:
        return None
    try:
        document = await (store or CapabilityPreferenceStore()).load(tenant_id, user_id)
        return plugin_placement_preference(document)
    except Exception as exc:  # noqa: BLE001 - 读偏好失败不等于工作流失效
        logger.warning("capability preference placement read failed: %s", exc)
        return None


__all__ = ["plugin_placement", "plugin_placement_preference"]
