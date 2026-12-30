"""Tenant purge service (T045–T053): irreversible, asynchronous.

A purge only runs for a tenant in ``archived`` status (FR-028, re-checked when
the task starts) and walks three sequential phases (060 G1 order: destructive
external deletes first, Mongo — the source of the vectors document list — last):

1. **vectors** — call the document-parser service to remove Weaviate chunks
   for this tenant's knowledge documents (list read from Mongo here).
2. **files** — remove local storage directories for knowledge documents and
   admin avatars.
3. **mongo** — delete every row in the tenant-scoped collections whose
   ``tenant_id`` matches.

FR-033 semantics: if *any* phase fails the tenant is left ``archived`` with the
failure recorded in ``archive_reason`` and the task marked ``failed``. Only when
all three phases succeed is the tenant row flipped to ``purged`` (the tombstone
that ``cleanup_expired_tombstones`` reaps after 30 days).
"""

from __future__ import annotations

import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Any

from app.core.config import settings
from app.core.db import get_db
from app.core.http_limits import read_bounded
from app.services.outbound_url import open_no_redirect_url
from app.services.tenant_registry import TENANT_COLLECTION

logger = logging.getLogger(__name__)

# tenant_id-partitioned business collections (T045 full enumeration).
# ``tenants`` itself is handled separately at the end of the mongo phase.
#
# NOTE: this list must cover *both* admin-api and chat-api collections — a
# tenant's data lives in both services, and purge is executed by admin-api
# only. Cross-check it against
# ``app.services.setup_cleanup.SETUP_SCOPED_COLLECTIONS``
# (``services/admin-api/app/services/setup_cleanup.py`` — setup 管道实际写入的
# 集合子集，刻意小于本清单) before adding a collection to either service,
# otherwise tenant data survives a purge (SC-005).
TENANT_SCOPED_COLLECTIONS: list[str] = [
    "admin_account_groups",
    "admin_accounts",
    "admin_login_challenges",
    # QF-350~354: refresh tokens, recovery tokens, and active sessions
    # are all partitioned by tenant_id and must be purged with the tenant.
    "admin_refresh_tokens",
    "admin_recovery_tokens",
    "admin_sessions",
    # 模型分组：tenant-scoped（model_group_repository.COLLECTION），漏掉会让
    # 被删租户的分组名/供应商绑定残留，并被新租户的驾驶舱读到。
    "admin_model_groups",
    "admin_model_instances",
    "admin_presentation_settings",
    # 022 FR-13: ``audit_events`` is a GLOBAL hash chain (single __chain_cursor__,
    # globally increasing seq, prev_hash pointing at the previous event across
    # all tenants). Deleting a tenant's rows would create a seq gap + prev_hash
    # mismatch and permanently break ``verify_chain`` — plus it conflicts with
    # the >=180-day retention floor (audit_events.MIN_AUDIT_RETENTION_DAYS).
    # Like ``system_audit_logs``, it is deliberately retained (compliance
    # forensics) and is NOT swept here. Pinned by
    # test_audit_chain_survives_tenant_purge.
    "audit_logs",
    "chat_messages",
    "chat_sessions",
    "desktop_projects",
    "end_users",
    "end_user_capability_overrides",
    "end_user_org_relations",
    "end_user_position_roles",
    "end_user_sessions",
    "execution_logs",
    "external_search_configs",
    "external_tools",
    # 011/MO 权限数据：chat-api ontology 集合（按租户隔离）。admin 侧 purge 必须
    # 把这些 tenant-scoped 集合也收进来，避免跨服务租户数据残留。
    "mesc_ontology_grant",
    "mesc_ontology_class_detail",
    # 2026-11-16 D2 design review: ontology permission audit rows are written
    # with a scalar ``tenant_id`` (ontology_permission/repository.py
    # ``AUDIT_TABLE`` / write_audit). Omitting them left a purged tenant's
    # config-change audit trail behind (SC-005 residue).
    "mesc_ontology_perm_audit",
    "sys_config",
    "knowledge_directories",
    "knowledge_document_chunks",
    "knowledge_documents",
    "knowledge_document_settings",
    "knowledge_resources",
    # 外部知识检索源配置（knowledge_source_settings.py:18）：tenant-scoped
    # （路由按 ``tenant_id`` 读写），漏掉会让被删租户的检索源配置残留并被
    # 同 ID 重建的租户读到。2026-11-16 test_tenant_purge 全树扫描发现。
    "knowledge_retrieval_sources",
    "organization_skill_releases",
    # 055 菜单管理：租户级默认方案覆盖层，漏掉会让被删租户的菜单配置
    # 残留并被同 ID 重建的租户读到（与 shortcut_schemes 同理）。
    "organization_menu_schemes",
    "organization_shortcut_schemes",
    "organizations",
    "org_quota_policies",
    "org_units",
    # 056 approval_kernel（specs 056-059，2026-11-12）：审批票据内核集合，
    # 每条文档带标量 ``tenant_id``（approval_kernel.py:227）。漏掉会让被删
    # 租户的审批单残留，并被同 ID 重建的租户读到（与 11-13 QA 全树扫描
    # test_tenant_purge 发现同类）。
    "approval_tickets",
    "page_collection_settings",
    "personal_knowledge_directories",
    "position_roles",
    "position_role_migrations",
    "position_role_audit_logs",
    "project_memories",
    # 046 FR-001/FR-013 + 049: Code project metadata (``projects``), keyed by
    # scalar ``tenant_id`` (physical key ``default:<tenant_id>`` for the default
    # project). Project docs carry ``member_user_ids`` + ``user_id`` (creator);
    # a leftover row after tenant purge would leak project membership to a
    # re-created tenant. Note: chat-api writes it via projects.py.
    "projects",
    "resource_comment_reactions",
    "resource_comments",
    "resource_feedback_notifications",
    "resource_grants",
    "resource_reactions",
    # ③ 沙箱执行记录（sandbox_executions.py:18）：tenant-scoped，每条文档带
    # 标量 ``tenant_id``（task_audit.finalize_task_audit 落盘）。漏掉会让被删
    # 租户的执行审计记录残留，被同 ID 重建的租户读到。2026-11-16 全树扫描发现。
    "sandbox_execution_records",
    # chat-api 定时任务（scheduled_tasks/repository.py）：``scheduled_jobs`` (JOBS)
    # 与 ``scheduled_job_runs`` (RUNS) 均带标量 ``tenant_id`` 并建 tenant_id 索引
    # （scheduled_jobs_owner_due / scheduled_runs_owner），写入侧由 create_job 落
    # tenant_id。常量名是 JOBS/RUNS（非 *_COLLECTION），全树扫描守卫的正则捕获
    # 不到，故除加入本清单外还须在守卫测试的 literal_only 里登记。漏掉会让被删
    # 租户的定时任务与执行记录残留，被同 ID 重建的租户读到。2026-11-16 QA 发现。
    "scheduled_jobs",
    "scheduled_job_runs",
    "session_history_snapshots",
    "session_snapshots",
    # 002 FR-8: reversible secret placeholders for session snapshots. Persisted in
    # chat-api (services/session_versioning/snapshot.py) and the most sensitive data
    # a tenant can hold — purging a tenant MUST remove it (001 audit, 2026-10-03).
    "session_secret_refs",
    # 011 ①: content-fingerprinted experience fragments (tenant-partitioned,
    # upsert by fingerprint). Tenant purge must wipe accumulated cross-pass state.
    "experience_fragments",
    # 011 ②: generated skill drafts + MR flags written for 004 consumption.
    "skill_drafts",
    # 022 FR-3/FR-4: MFA login lockout counters + TOTP used-step anti-replay
    # state. ``tenant_id`` is stamped on write (derived from the composite key /
    # scope), so the keyed sweep reaches every row of a deleted tenant.
    "mfa_lockouts",
    "mfa_used_steps",
    # 017: three-scope memory records (tenant-partitioned, scope-filtered reads).
    "memories",
    # 017 §9.1: per-tenant memory policy/cleanup config (one doc per tenant,
    # keyed by scalar ``tenant_id``; GET /policies falls back to a default
    # contract when absent). Leaking it across a purge would let a re-created
    # tenant inherit a stale cleanup policy.
    "memory_policies",
    # 019: harness thickness profiles (tenant-partitioned via tenant_id).
    "harness_profiles",
    "site_profiles",
    # 013: IM channel <-> MOGO session bindings, partitioned by tenant_id
    # (chat-api PersistedSessionBindingRegistry, FR-10 persistence).
    "im_channels",
    "im_session_bindings",
    "skill_distribution_members",
    "skill_distribution_releases",
    "skill_distributions",
    "skill_packages",
    "skill_releases",
    # 033: shadow-run observations carry a scalar ``tenant_id`` (written by the
    # chat-api shadow point), so the keyed sweep reaches them on tenant purge.
    "skill_shadow_runs",
    "skill_share_deliveries",
    "skill_shares",
    "skill_update_notifications",
    "skills",
    "token_usage_logs",
    # 058 token_usage dispatcher dead-letter queue（specs 058，2026-11-12）：
    # 写入时带 ``tenant_id``（dispatcher.py:91）。漏掉会让被删租户的 token
    # 用量 DLQ 记录残留（11-13 QA test_tenant_purge 全树扫描发现）。
    "token_usage_dlq",
    # 话题准入策略：tenant-scoped（topic_admission/service.COLLECTION）。策略里
    # 含租户自定的话题/关键词与受众配置，属租户私有数据，必须随租户清除。
    "topic_admission_policies",
    # 066 会话能力偏好（chat-api capability_preferences/store.py:30）：每条
    # 文档带标量 tenant_id + user_id，保存用户的默认能力选择。漏掉会让被删
    # 租户的偏好残留，并被同 ID 重建的租户读到。2026-11-27 全树扫描发现。
    "user_capability_preferences",
    "user_field_defs",
    "user_field_values",
    "user_identities",
    "user_invites",
    # 邀请接受记录（directory_repository.py:16）：tenant-scoped，与 ``user_invites``
    # 同级。漏掉会让被删租户的接受记录残留。2026-11-16 全树扫描发现。
    "user_invite_acceptances",
    "user_quota_overrides",
    "user_quota_policies",
    "user_shortcut_preferences",
    "user_skills",
    "user_token_allocation_logs",
    # 020 FR-032: cross-replica purge progress (tenant_id + task_id keyed).
    "tenant_purge_progress",
    # 036 trust-rating (L1-L4): tenant-partitioned by (tenant_id, asset_type,
    # asset_key); the downgrade-switch document carries a scalar tenant_id too.
    "trust_ratings",
    "trust_rating_settings",
    # 032 eval-gate: golden cases / policies / run records per
    # (tenant_id, skill_id); every document carries a scalar ``tenant_id``.
    "skill_eval_cases",
    "skill_eval_policies",
    "skill_eval_runs",
    # 041 connector market: install counters per (tenant_id, template_id).
    "connector_installs",
    # 050–053 StaffDeck 整合批次：四个新特性引入的集合均带标量 ``tenant_id``。
    # 漏掉会让被删租户的转人工编排记录 / 数字员工档案与 API Key / IM 通道-员工
    # 绑定 / 广场模板资产残留，并被同 ID 重建的租户读到（与 11-06 F-2 同类）。
    # 2026-11-11 standard 深度全量 QA 审计由 test_tenant_purge 全树扫描发现。
    "asset_templates",
    "template_clones",
    "template_upgrades",
    "employees",
    "employee_api_keys",
    "channel_employee_bindings",
    # 045 digital employee release snapshot: tenant-scoped (employees.repository
    # EMPLOYEE_RELEASES_COLLECTION, with (tenant_id, employee_id, version) unique index).
    # Missing it leaves the purged tenant's release versions behind, readable by a
    # tenant rebuilt with the same id. Found 2026-11-19 standard full QA audit by the
    # test_tenant_purge whole-tree scan.
    "employee_releases",
    "orchestration_runs",
    # Upstream 0.3.0 connector / knowledge-wiki collections (tenant-scoped).
    "connector_bot_conversations",
    "connector_bot_leases",
    "connector_event_dedup",
    "connector_oauth_states",
    "connector_sync_runs",
    "employee_position_roles",
    "identity_connector_policies",
    "identity_connectors",
    "knowledge_usage_events",
    # 上游新增模块：DSH 插件安装（dsh_plugins.py 以 tenant_id 写入）与知识 Wiki 页面
    # （knowledge_wiki*.py 系列以 tenant_id 写入）。漏掉会让被删租户的插件/页面残留。
    # 2026-12-30 同步时 test_tenant_purge 全树扫描发现。
    "dsh_plugin_installations",
    "knowledge_wiki_pages",
]

# Governance-layer collections partitioned by ``tenant_id`` (= tenant_id).
TENANT_GOVERNANCE_COLLECTIONS: list[str] = [
    "agent_kernel_bindings",
    "business_entity_index",
    "pii_policies",
    "risk_tiers",
    "autonomy_matrix",
    "enterprise_authoritative_deliveries",
    "gatekeeper_rules",
    "gate_events",
    "gate_approvals",
    # 060 G5: parked approval audit events — tenant promoted to the top level
    # at park time so the keyed sweep in the mongo phase covers it.
    "approval_audit_outbox",
    "permission_grants",
    "approval_events",
    "presentation_generation_jobs",
    "quota_counters",
    "runtime_profile_versions",
    "runtime_profile_audit",
    # Written by both services (admin-api ``services/hooks_store.py`` and
    # chat-api ``app/dsh_runtime/hooks/store.py``); partitioned by ``tenant_id``.
    "hook_rules",
    # chat-api projected tool outcomes (011 reader source); partitioned by tenant_id.
    "kernel_event_projections",
    # 011 kernel event inbox (chat-api dsh_runtime/events/repository.py INBOX):
    # 每条写入时带标量 ``tenant_id``（persist_batch，:97），漏掉会让被删租户的
    # 内核事件残留。2026-11-16 D2 复审补充。
    "kernel_event_inbox",
    # 011 low-adoption store, tenant-partitioned by (tenant_id, skill_key);
    # the 016 market side reads ``marked_low_quality`` from here.
    "skill_adoption",
    # 016 effect-score daily buckets, partitioned by (tenant_id, skill_key, date);
    # written by chat-api (skill execution) and read by admin-api's scanner.
    "skill_quality_metrics",
    # OQ-6 correction source: product-edit events written by chat-api's
    # ``POST /documents/save-blueprint``; partitioned by tenant_id.
    "skill_product_edit_events",
    # chat-api tool execution receipts (OQ-6 success source); partitioned by tenant_id.
    "enterprise_action_receipts",
    # 037 unified portal: published listings, pending requests and tenant-level
    # portal settings — all partitioned by scalar ``tenant_id``.
    "portal_listings",
    "portal_requests",
    "portal_settings",
    # 038 egress sandbox: allowlist entries (``tenant_id`` may be "" for
    # platform-wide rules, which the keyed sweep correctly leaves alone) and the
    # enterprise tool-call audit stream.
    "egress_allowlist",
    "enterprise_tool_audit",
    # 042 three-level quota: alert events, partitioned by tenant_id
    # (see ``quota_counters`` above). 049 起旧表 quota_projects 退役（0 行、
    # 读写方均下线），不再列入清理清单；表壳保留不删，见 049 ADR-9。
    "quota_alert_events",
]

# Collections with **no** tenant key of their own, purged by resolving their
# parent rows (see ``_purge_key_only_collections``).
#
# ``session_shares`` (chat-api ``services/session_versioning/share.py``)
# persists only ``share_id`` / ``session_id`` / ``snapshot_id`` — the
# ``tenant_id`` is assembled into the HTTP response, never stored. It is matched
# through ``chat_sessions.tenant_id``, so it must be swept BEFORE the scoped pass
# deletes those sessions. Fixing this properly means stamping the tenant on
# write (a schema change); cascading here keeps the purge complete meanwhile.
#
# ``session_snapshots`` is *not* in this list: ``dsh_session_versioning.py``
# sets ``document["tenant_id"] = tenant_id`` before insert, so it is purged by the
# normal ``TENANT_SCOPED_COLLECTIONS`` sweep.
TENANT_ORPHANED_COLLECTIONS: list[str] = [
    "session_shares",
    # 016 canary rollouts: keyed by ``skill_id`` with a ``target_tenants``
    # array (no scalar tenant key), so a plain keyed sweep cannot match it.
    "skill_rollouts",
]

# Tombstones older than this are deleted on startup (T052 / decision 19).
TOMBSTONE_RETENTION = timedelta(days=30)


class _PurgeTaskStore:
    """Purge task registry: Mongo-backed (cross-replica) + in-memory fallback.

    FR-032 (020 residual): progress is now persisted to the
    ``tenant_purge_progress`` collection so a status query from a *different*
    admin-api replica still sees in-flight and completed purges. The in-memory
    map is kept as a fast local cache and as an offline fallback: when Mongo is
    unavailable, progress is still tracked in-process and queries honestly
    degrade to "unknown" instead of fabricating state.
    """

    # Enough to keep recent history for every tenant in a large deployment
    # without letting the dict grow unbounded in a long-lived process.
    _MAX_TASKS = 512

    PURGE_PROGRESS_COLLECTION = "tenant_purge_progress"

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, Any]] = {}
        self._tenant_id_to_task: dict[str, str] = {}

    # ------------------------------------------------------------------
    # Mongo persistence (best-effort; memory cache is always updated first)
    # ------------------------------------------------------------------

    async def _upsert(self, tenant_id: str, task_id: str, task: dict[str, Any]) -> None:
        key = f"{tenant_id}:{task_id}"
        try:
            db = get_db()
            now = datetime.now(timezone.utc)
            doc = {
                "tenant_id": tenant_id,
                "task_id": task_id,
                "status": task["status"],
                "progress": task["progress"],
                "error": task.get("error", ""),
                "updated_at": now,
            }
            if "started_at" not in task:
                doc["started_at"] = now
            await db[self.PURGE_PROGRESS_COLLECTION].update_one(
                {"tenant_id": tenant_id, "task_id": task_id},
                {"$set": doc, "$setOnInsert": {"started_at": now}},
                upsert=True,
            )
        except Exception:
            # DB unavailable: degrade to in-memory only (never fabricate a
            # completed state; get_purge_status will report what it truly has).
            logger.warning("purge_progress %s: mongo upsert failed; in-memory only", key)

    # ------------------------------------------------------------------
    # Registry operations
    # ------------------------------------------------------------------

    def create(self, tenant_id: str, task_id: str) -> None:
        key = f"{tenant_id}:{task_id}"
        while len(self._tasks) >= self._MAX_TASKS:
            # dicts preserve insertion order, so the first key is the oldest.
            oldest = next(iter(self._tasks), None)
            if oldest is None:  # pragma: no cover - unreachable, guards the loop
                break
            self._evict(oldest)
        while len(self._tenant_id_to_task) >= self._MAX_TASKS:
            oldest_tenant = next(iter(self._tenant_id_to_task), None)
            if oldest_tenant is None:  # pragma: no cover - unreachable
                break
            self._tenant_id_to_task.pop(oldest_tenant, None)
        self._tasks[key] = {
            "status": "running",
            "progress": {"mongo": "pending", "vectors": "pending", "files": "pending"},
            "error": "",
            "started_at": datetime.now(timezone.utc),
        }
        self._tenant_id_to_task[tenant_id] = key

    def _evict(self, key: str) -> None:
        """Drop one task, also clearing any index entry that points at it.

        Without this the index would keep referencing a task that no longer
        exists, and ``get_for_tenant_id`` would report ``unknown`` for a tenant
        whose purge we simply forgot about.
        """
        self._tasks.pop(key, None)
        stale = [m for m, k in self._tenant_id_to_task.items() if k == key]
        for tenant_id in stale:
            self._tenant_id_to_task.pop(tenant_id, None)

    def mark(self, key: str, phase: str, value: str) -> None:
        task = self._tasks.get(key)
        if task:
            task["progress"][phase] = value

    async def mark_persisted(self, tenant_id: str, task_id: str, phase: str, value: str) -> None:
        """Mark a phase and persist to Mongo (FR-032 cross-replica)."""
        key = f"{tenant_id}:{task_id}"
        task = self._tasks.get(key)
        if task:
            task["progress"][phase] = value
        await self._upsert(tenant_id, task_id, task or {"status": "running", "progress": {phase: value}})
        # Refresh the tenant's purge lock on every persisted phase transition.
        # Without this heartbeat a long-running purge (> PURGE_LOCK_TIMEOUT)
        # loses its lock to a startup reaper on another replica, which then
        # starts a second purge against the same tenant.
        try:
            await get_db()[TENANT_COLLECTION].update_one(
                {"tenant_id": tenant_id, "purge_lock": "active"},
                {"$set": {"purge_lock_at": datetime.now(timezone.utc)}},
            )
        except Exception:
            logger.warning("purge_progress %s: failed to refresh purge lock heartbeat", key)

    def finish(self, key: str, ok: bool, error: str = "") -> None:
        task = self._tasks.get(key)
        if task:
            task["status"] = "done" if ok else "failed"
            task["error"] = error

    async def finish_persisted(self, tenant_id: str, task_id: str, ok: bool, error: str = "") -> None:
        """Finish a task and persist the final state to Mongo (FR-032)."""
        key = f"{tenant_id}:{task_id}"
        task = self._tasks.get(key)
        if task:
            task["status"] = "done" if ok else "failed"
            task["error"] = error
        await self._upsert(tenant_id, task_id, task or {"status": "done" if ok else "failed", "progress": {}, "error": error})

    def get(self, key: str) -> dict[str, Any] | None:
        return self._tasks.get(key)

    def get_for_tenant_id(self, tenant_id: str, task_id: str = "") -> dict[str, Any] | None:
        """Resolve the in-memory task for a tenant_id (and optional task_id)."""
        if task_id:
            key = f"{tenant_id}:{task_id}"
        else:
            key = self._tenant_id_to_task.get(tenant_id, "")
        if not key:
            return None
        task = self._tasks.get(key)
        if task is None:
            return None
        return {
            "taskId": key.split(":", 1)[1] if ":" in key else key,
            "status": task["status"],
            "progress": task["progress"],
            "error": task["error"],
        }

    async def get_persisted(self, tenant_id: str, task_id: str = "") -> dict[str, Any] | None:
        """Read the last persisted purge progress from Mongo (FR-032).

        When ``task_id`` is empty, returns the most recently updated document
        for this tenant_id. Returns None when Mongo is unavailable or no
        document exists — callers fall back to the tenant tombstone.
        """
        try:
            db = get_db()
        except Exception:
            return None
        try:
            coll = db[self.PURGE_PROGRESS_COLLECTION]
            if task_id:
                doc = await coll.find_one({"tenant_id": tenant_id, "task_id": task_id})
            else:
                doc = await coll.find(
                    {"tenant_id": tenant_id}
                ).sort("updated_at", -1).to_list(length=1)
                doc = doc[0] if doc else None
        except Exception:
            return None
        if doc is None:
            return None
        return {
            "taskId": str(doc.get("task_id") or task_id),
            "status": doc.get("status", "unknown"),
            "progress": dict(doc.get("progress") or {}),
            "error": doc.get("error", ""),
        }


_task_store = _PurgeTaskStore()


async def get_purge_status(tenant_id: str, task_id: str = "") -> dict[str, Any]:
    """Return the purge progress for a tenant.

    Resolution order (FR-032): in-memory cache (this replica, in-flight) →
    Mongo ``tenant_purge_progress`` (any replica) → tenant tombstone.
    """
    result = _task_store.get_for_tenant_id(tenant_id, task_id)
    if result is not None:
        return result
    # No task in this process — check Mongo (another replica may be mid-purge
    # or finished a purge this replica never saw).
    persisted = await _task_store.get_persisted(tenant_id, task_id)
    if persisted is not None:
        return persisted
    # No task anywhere — check if the tenant row already records a purge.
    db = get_db()
    tenant = await db[TENANT_COLLECTION].find_one({"tenant_id": tenant_id}, {"status": 1, "purged_at": 1})
    if tenant and tenant.get("status") == "purged":
        return {
            "taskId": task_id or tenant_id,
            "status": "done",
            "progress": {"mongo": "done", "vectors": "done", "files": "done"},
            "error": "",
        }
    return {"taskId": task_id or tenant_id, "status": "unknown", "progress": {}, "error": ""}


# ---------------------------------------------------------------------------
# Phase implementations
# ---------------------------------------------------------------------------


async def _phase_mongo(tenant_id: str, deleted: list[str] | None = None) -> None:
    """Sweep every tenant-scoped collection.

    ``deleted`` is an optional accumulator: each collection that was
    successfully swept appends its name *after* ``delete_many`` returns, so a
    mid-phase exception leaves an exact prefix of completed collections. The
    caller records that prefix on the tenant row (``_record_purge_failure``)
    so a partial, non-transactional mongo purge cannot be mistaken for a safe
    restore — the default ``None`` keeps every existing caller (and test that
    calls this directly) source-compatible.
    """
    db = get_db()
    # Key-only collections are resolved through the tenant's sessions, so they
    # must be swept BEFORE the scoped pass deletes ``chat_sessions``.
    await _purge_key_only_collections(db, tenant_id)
    for collection in TENANT_SCOPED_COLLECTIONS:
        result = await db[collection].delete_many({"tenant_id": tenant_id})
        if deleted is not None:
            deleted.append(collection)
        if result.deleted_count:
            logger.info("purge %s: deleted %d row(s) from %s", tenant_id, result.deleted_count, collection)
    for collection in TENANT_GOVERNANCE_COLLECTIONS:
        result = await db[collection].delete_many({"tenant_id": tenant_id})
        if deleted is not None:
            deleted.append(collection)
        if result.deleted_count:
            logger.info("purge %s: deleted %d governance row(s) from %s", tenant_id, result.deleted_count, collection)
    # NOTE: the tombstone (``status = purged``) is deliberately NOT written
    # here. FR-033 requires the tenant to stay ``archived`` if any phase fails,
    # so the marker is only set by ``run_purge`` once every phase succeeded.
    # Writing it here would mark a tenant purged whose vector/file cleanup
    # still had a chance to fail — see tests/test_tenant_purge.py.


async def _purge_key_only_collections(db: Any, tenant_id: str) -> None:
    """Delete from collections that carry no tenant key of their own.

    These rows cannot be matched by ``tenant_id`` directly, so they are resolved
    through the tenant's own rows first. This must run **before** the scoped
    sweep: it reads ``chat_sessions`` to enumerate children, and the sweep
    deletes those rows.

    ``session_shares`` is the case in point — ``ShareStore`` persists only
    ``share_id`` / ``session_id`` / ``snapshot_id`` (the ``tenant_id`` is
    assembled into the HTTP response, never stored). Left alone, a purged
    tenant's share tokens would survive indefinitely with no way to attribute
    or revoke them.

    ``skill_rollouts`` (016 canary) is keyed by ``skill_id`` with a
    ``target_tenants`` array (no scalar tenant key), so a plain keyed sweep
    cannot match it. D3 (2026-11-16 design review): match via
    ``target_tenants`` containing the tenant id, NOT ``session_id``
    (which is always empty for rollout rows — the previous implementation
    deleted nothing).
    """
    if not TENANT_ORPHANED_COLLECTIONS:
        return

    # Per-collection match strategies: session_shares cascades from
    # chat_sessions._id (no tenant key at all); skill_rollouts carries a
    # target_tenants array and must be matched by $in.
    session_ids = await db["chat_sessions"].distinct("_id", {"tenant_id": tenant_id})

    for collection in TENANT_ORPHANED_COLLECTIONS:
        if collection == "skill_rollouts":
            # 016: rollout rows target a *subset* of tenants via the
            # target_tenants array. A rollout whose target_tenants includes
            # the purged tenant is stale and must be swept; empty
            # target_tenants means "all tenants" and is intentionally
            # left alone (a global rollout is a platform decision, not
            # tenant data).
            result = await db[collection].delete_many({"target_tenants": tenant_id})
        else:
            if not session_ids:
                continue
            result = await db[collection].delete_many({"session_id": {"$in": list(session_ids)}})
        if getattr(result, "deleted_count", 0):
            logger.info(
                "purge %s: deleted %d orphan row(s) from %s",
                tenant_id,
                result.deleted_count,
                collection,
            )


async def _list_knowledge_document_ids(tenant_id: str) -> list[str]:
    db = get_db()
    docs: list[str] = []
    async for doc in db["knowledge_documents"].find({"tenant_id": tenant_id}, {"document_id": 1}):
        document_id = doc.get("document_id")
        if document_id:
            docs.append(str(document_id))
    return docs


async def _phase_vectors(tenant_id: str) -> None:
    """Ask the document-parser service to remove this tenant's Weaviate chunks.

    The parser service owns the vector store; this phase only triggers its
    maintenance endpoint. Failures propagate so ``run_purge`` can honour
    FR-033 — a tenant whose vectors survived must not be marked purged.
    """
    import json as _json
    import urllib.request

    document_ids = await _list_knowledge_document_ids(tenant_id)
    if not document_ids:
        return
    if not settings.document_processing_service_token:
        raise RuntimeError(
            "document_processing_service_token is not configured, so vector "
            f"cleanup for {len(document_ids)} document(s) cannot be performed"
        )

    base_url = settings.document_processing_base_url.rstrip("/")
    def _delete_one(document_id: str) -> None:
        url = f"{base_url}/api/v1/vectors/documents/deletion"
        body = _json.dumps({"tenantId": tenant_id, "documentId": document_id}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.document_processing_service_token}",
            },
            method="POST",
        )
        with open_no_redirect_url(request, timeout=30.0) as response:
            read_bounded(response)

    semaphore = asyncio.Semaphore(4)
    async def _delete_bounded(document_id: str) -> str | None:
        async with semaphore:
            try:
                await asyncio.to_thread(_delete_one, document_id)
            except Exception as exc:
                logger.warning(
                    "purge %s: vector delete failed for document %s: %s",
                    tenant_id,
                    document_id,
                    exc,
                )
                return f"{document_id}: {exc}"
            return None

    failures = [
        failure
        for failure in await asyncio.gather(*(_delete_bounded(doc_id) for doc_id in document_ids))
        if failure is not None
    ]
    if failures:
        raise RuntimeError(f"vector delete failed for {len(failures)}/{len(document_ids)} document(s)")


async def _phase_files(tenant_id: str) -> None:
    """Remove local storage directories for knowledge documents and avatars.

    Layout (see config):
    - knowledge documents: ``{knowledge_local_storage_dir}/{tenant_id}/...``
    - admin avatars:       ``{admin_static_dir}/admin-avatars/{safe(tenant_id)}/``
    OSS-backed storage is left in place (the bucket has its own lifecycle
    policy); only local-disk files are removed here.
    """
    import shutil
    from pathlib import Path

    from app.api.routes.auth import _safe_path_part

    removed = 0
    knowledge_root = Path(settings.knowledge_local_storage_dir) / tenant_id
    if knowledge_root.exists():
        shutil.rmtree(knowledge_root)
        removed += 1
        logger.info("purge %s: removed knowledge storage directory %s", tenant_id, knowledge_root)

    avatars_root = Path(settings.admin_static_dir) / "admin-avatars"
    if avatars_root.exists():
        # Derive the directory exactly the way the writer does
        # (``auth.py`` stores avatars under ``_safe_path_part(tenant_id)``), instead
        # of guessing a ``{tenant_id}-{uuid}`` shape. A prefix match would be
        # unsafe and a ``f"{tenant_id}-"`` match never fires because tenant_id
        # already ends in ``-<hex>`` while the sanitiser strips nothing.
        avatar_dir = avatars_root / _safe_path_part(tenant_id, "default")
        if avatar_dir.is_dir() and avatar_dir.parent == avatars_root:
            shutil.rmtree(avatar_dir)
            removed += 1
            logger.info("purge %s: removed avatar directory %s", tenant_id, avatar_dir.name)
    if removed == 0:
        logger.info("purge %s: no local files found to remove", tenant_id)


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


async def run_purge(tenant_id: str, task_id: str, actor: str) -> None:
    """Run the full purge pipeline for one tenant (called as a background task)."""
    _task_store.create(tenant_id, task_id)

    # FR-028: re-check at execution time, not just when the request was
    # accepted. The tenant may have been restored between the API call and this
    # background task actually starting (restore_tenant() flips it to active),
    # and purging an active tenant would destroy live data.
    db = get_db()
    # B2 (2026-11-16 design review): acquire an atomic purge lock via CAS.
    # The status enum is contract-locked (active|disabled|archived|purged), so
    # we use a dedicated ``purge_lock`` field instead of inventing a "purging"
    # status. The single conditional update both (a) re-checks archived at
    # execution time and (b) claims the tenant so restore_tenant() — which
    # refuses tenants whose purge_lock is active — cannot flip it back to
    # active mid-flight. Without this, a restore racing the background task
    # could resurrect an active tenant whose data was already deleted.
    lock_filter = {
        "tenant_id": tenant_id,
        "status": "archived",
        "purge_lock": {"$ne": "active"},
    }
    claimed = await db[TENANT_COLLECTION].update_one(
        lock_filter,
        {"$set": {"purge_lock": "active", "purge_lock_at": datetime.now(timezone.utc)}},
    )
    if not getattr(claimed, "matched_count", 0):
        # Distinguish "not found / not archived" from "another purge holds the
        # lock" for an actionable error, without giving up atomicity.
        tenant = await db[TENANT_COLLECTION].find_one({"tenant_id": tenant_id}, {"status": 1, "purge_lock": 1})
        if tenant is None:
            reason = "tenant not found"
        elif tenant.get("status") != "archived":
            reason = f"tenant is not archived (status={tenant.get('status')!r})"
        else:
            reason = "purge already in progress (purge_lock held)"
        logger.error("purge %s: refusing to start: %s", tenant_id, reason)
        await _task_store.finish_persisted(tenant_id, task_id, False, reason)
        return

    errors: list[str] = []

    # 060 G1 (2026-11-16 design review): phases run vectors → files → mongo.
    # Two reasons the order matters:
    # * the vectors phase resolves its document list from the
    #   ``knowledge_documents`` collection, so it MUST run before the mongo
    #   phase deletes it (with the old order the list came back empty and
    #   Weaviate chunks survived every purge — silent, non-convergent residue);
    # * mongo last means a failure anywhere upstream leaves the tenant
    #   ``archived`` with rows still enumerable, so a retry re-attempts the
    #   idempotent deletes and converges instead of half-destroying state.
    await _task_store.mark_persisted(tenant_id, task_id, "vectors", "running")
    try:
        await _phase_vectors(tenant_id)
        await _task_store.mark_persisted(tenant_id, task_id, "vectors", "done")
    except Exception as exc:
        logger.exception("purge %s: vectors phase failed", tenant_id)
        errors.append(f"vectors: {exc}")
        await _task_store.mark_persisted(tenant_id, task_id, "vectors", "failed")

    await _task_store.mark_persisted(tenant_id, task_id, "files", "running")
    try:
        await _phase_files(tenant_id)
        await _task_store.mark_persisted(tenant_id, task_id, "files", "done")
    except Exception as exc:
        logger.exception("purge %s: files phase failed", tenant_id)
        errors.append(f"files: {exc}")
        await _task_store.mark_persisted(tenant_id, task_id, "files", "failed")

    # 复审 2026-11-19 新B-1：上游阶段（vectors/files）失败时**不得**继续
    # mongo 全删——否则 `_record_purge_failure` 释放锁后 restore 会把租户
    # 翻回 active，得到「活跃但空数据」租户。短路到失败处理，保留全部
    # mongo 行供重试收敛（与 :728 注释承诺一致）。
    # DS-1: the mongo sweep is not transactional. Track exactly which
    # collections were already deleted so a mid-phase failure can be
    # recorded on the tenant and restore refuses to resurrect a tenant
    # whose data is partly gone. Declared before the short-circuit so the
    # upstream-failure path also has an (empty) list to record.
    deleted_collections: list[str] = []
    if errors:
        logger.error(
            "purge %s: upstream phases failed (%s); aborting before mongo delete",
            tenant_id, "; ".join(errors),
        )
        await _task_store.mark_persisted(tenant_id, task_id, "mongo", "skipped")
    else:
        await _task_store.mark_persisted(tenant_id, task_id, "mongo", "running")
        try:
            await _phase_mongo(tenant_id, deleted_collections)
            await _task_store.mark_persisted(tenant_id, task_id, "mongo", "done")
        except Exception as exc:
            logger.exception("purge %s: mongo phase failed", tenant_id)
            errors.append(f"mongo: {exc}")
            await _task_store.mark_persisted(tenant_id, task_id, "mongo", "failed")

    ok = not errors
    error_text = "; ".join(errors)
    await _task_store.finish_persisted(tenant_id, task_id, ok, error_text)
    logger.info("purge %s finished ok=%s errors=%s", tenant_id, ok, error_text)

    if not ok:
        # FR-033: a partial failure MUST abort and leave the tenant ``archived``
        # with the reason recorded — it must NOT become a tombstone, otherwise
        # the 30-day reaper destroys the only evidence of the failure.
        await _record_purge_failure(tenant_id, error_text, deleted_collections)
        # SC-007: the failed purge is a lifecycle operation and must be
        # traceable even though the tenant survives as ``archived``.
        await _audit_purge(tenant_id, actor, "failure", {"error": error_text[:500]})
        return

    # SC-007: the successful purge is the last lifecycle operation for this
    # tenant; the row itself becomes a tombstone, so the audit log is the only
    # remaining evidence that the purge happened.
    await _audit_purge(tenant_id, actor, "success")

    # All phases succeeded: write the tombstone. Normally ``_phase_mongo``
    # already did this; repeat it here so the row is purged even if a later
    # (vectors/files) phase was the one that raced ahead.
    db = get_db()
    await db[TENANT_COLLECTION].update_one(
        {"tenant_id": tenant_id, "status": "archived", "purge_lock": "active"},
        {
            "$set": {"status": "purged", "purged_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc)},
            # DS-1: a successful retry clears every failure marker so the
            # tenant can be restored (and the flags cannot go stale after a
            # later successful purge).
            "$unset": {
                "purge_lock": "",
                "purge_lock_at": "",
                "purge_failed": "",
                "purge_deleted_collections": "",
                "purge_failed_at": "",
            },
        },
    )


async def _audit_purge(tenant_id: str, actor: str, result: str, detail: dict[str, Any] | None = None) -> None:
    """SC-007: record the purge as a lifecycle operation.

    ``tenant_lifecycle`` is imported lazily — it pulls in the audit repository,
    and importing it at module scope would couple the purge module to it.
    """
    from app.services import tenant_lifecycle

    await tenant_lifecycle.record_tenant_audit(
        tenant_id, actor, "purge", tenant_id, result, detail
    )


async def _record_purge_failure(
    tenant_id: str, error_text: str, deleted_collections: list[str] | None = None
) -> None:
    """FR-033: keep the tenant ``archived`` and record why the purge failed.

    Only transitions rows that have not already become a tombstone, so a
    concurrent success cannot be downgraded back to ``archived``.

    DS-1: also stamp ``purge_failed`` together with the exact prefix of mongo
    collections that were already swept before the failure. ``restore_tenant``
    refuses such a tenant (a partial mongo purge makes a restore unsafe) until
    a successful retry clears these markers. The optional ``deleted_collections``
    keeps the signature backward compatible for direct callers.
    """
    now = datetime.now(timezone.utc)
    db = get_db()
    result = await db[TENANT_COLLECTION].update_one(
        {"tenant_id": tenant_id, "status": "archived", "purge_lock": "active"},
        {
            "$set": {
                "status": "archived",
                "archive_reason": f"purge failed: {error_text}"[:500],
                "updated_at": now,
                "purge_failed": True,
                "purge_deleted_collections": list(deleted_collections or []),
                "purge_failed_at": now,
            },
            "$unset": {"purged_at": "", "purge_lock": "", "purge_lock_at": ""},
        },
    )
    if result.matched_count:
        logger.warning("purge %s: failed, tenant kept archived: %s", tenant_id, error_text)
    else:
        logger.error(
            "purge %s: failed after the tenant row was already purged; "
            "failure could not be recorded on the tenant: %s",
            tenant_id,
            error_text,
        )


#: A purge lock older than this is considered abandoned (worker crashed / pod
#: restarted mid-purge). The on_startup reaper releases it so the archived
#: tenant can be purged or restored again instead of being stuck forever.
PURGE_LOCK_TIMEOUT = timedelta(hours=2)


async def release_stale_purge_locks() -> int:
    """B2: release ``purge_lock`` left behind by a crashed purge task.

    Called from ``on_startup``. Only archived tenants whose lock timestamp is
    older than :data:`PURGE_LOCK_TIMEOUT` are released; an in-flight purge on a
    healthy worker refreshes its own progress and completes well within the
    window. Returns the number of locks released.
    """
    db = get_db()
    cutoff = datetime.now(timezone.utc) - PURGE_LOCK_TIMEOUT
    result = await db[TENANT_COLLECTION].update_many(
        {"status": "archived", "purge_lock": "active", "purge_lock_at": {"$lt": cutoff}},
        {"$set": {"updated_at": datetime.now(timezone.utc)},
         "$unset": {"purge_lock": "", "purge_lock_at": ""}},
    )
    released = getattr(result, "modified_count", 0) or 0
    if released:
        logger.warning("released %d stale purge lock(s) (worker likely crashed)", released)
    return released


async def cleanup_expired_tombstones() -> int:
    """Delete tenant rows whose ``purged_at`` is older than the retention window.

    Called from ``on_startup`` so a fresh boot reaps stale tombstones without
    needing a separate scheduler. Returns the number of rows removed.
    """
    db = get_db()
    cutoff = datetime.now(timezone.utc) - TOMBSTONE_RETENTION
    result = await db[TENANT_COLLECTION].delete_many(
        {"status": "purged", "purged_at": {"$lt": cutoff}}
    )
    if result.deleted_count:
        logger.info("cleaned up %d expired tenant tombstone(s)", result.deleted_count)
    return result.deleted_count


async def system_health() -> dict[str, Any]:
    """T051: read-only service health (same shape as /setup/status services)."""
    from app.api.routes.setup import _deployment_services

    services = await _deployment_services()
    return {"services": [s.model_dump() if hasattr(s, "model_dump") else s for s in services]}
