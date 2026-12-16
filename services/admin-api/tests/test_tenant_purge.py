"""Tests for the tenant purge pipeline (T045–T053) — FR-028 / FR-031 / FR-033.

Purge had no test coverage at all before this file, which is how the FR-033
inversion (a failed purge still writing the tombstone) and the incomplete
collection list slipped through. The fake below implements only the operations
``tenant_purge`` performs, plus ``$ne`` filters, and lets individual phases be
replaced so failures can be injected deterministically.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.services import tenant_lifecycle, tenant_purge


def _repo_root() -> Path:
    """仓库根目录：容器内显式设 MOGO_TEST_ROOT，否则由物理布局向上推断。

    容器内测试经过 bind 挂载后，物理路径可能不包含 ``services/`` 前缀；对应
    场景下回退到当运行时 env（真实 checkout）；两者都不满足时沿路径向上走
    （最长 12 层）直到遇到含 ``services/`` 的祖先。
    """
    env = os.environ.get("MOGO_TEST_ROOT")
    if env:
        p = Path(env).expanduser().resolve()
        if (p / "services").is_dir():
            return p
    p = Path(__file__).resolve().parent
    for _ in range(12):
        if (p / "services").is_dir():
            return p
        if p == p.parent:
            break
        p = p.parent
    raise RuntimeError("无法定位仓库根目录 — 请设置 MOGO_TEST_ROOT 或检查文件布局")

MAIN_ID = "acme-1a2b3c4d5e6f7a8b9c0d1e2f"


# ---------------------------------------------------------------------------
# Minimal in-memory database
# ---------------------------------------------------------------------------


def _matches(doc: dict, flt: dict | None) -> bool:
    if not flt:
        return True
    for key, value in flt.items():
        actual = doc.get(key)
        if isinstance(value, dict):
            for op, operand in value.items():
                if op == "$ne" and actual == operand:
                    return False
                elif op == "$lt" and not (actual is not None and actual < operand):
                    return False
                elif op == "$in" and actual not in operand:
                    return False
                elif op not in ("$ne", "$lt", "$in"):
                    raise AssertionError(f"unsupported operator in test fake: {op}")
        elif isinstance(actual, list) and not isinstance(value, list):
            # Mongo semantics: a scalar filter value matches an array field
            # when it is one of the members (skill_rollouts.target_tenants).
            if value not in actual:
                return False
        elif actual != value:
            return False
    return True


class _Result:
    def __init__(self, count: int = 0) -> None:
        self.deleted_count = count
        self.matched_count = count
        self.modified_count = count


class _MemCol:
    def __init__(self) -> None:
        self.docs: list[dict] = []

    async def find_one(self, flt, *args, **kwargs):
        for doc in self.docs:
            if _matches(doc, flt):
                return dict(doc)
        return None

    async def update_one(self, flt, update, upsert=False):
        for doc in self.docs:
            if _matches(doc, flt):
                doc.update(update.get("$set", {}))
                for key in update.get("$unset") or {}:
                    doc.pop(key, None)
                return _Result(1)
        if upsert:
            # Insert a new document seeded from the filter + $set payload.
            new_doc = {k: v for k, v in flt.items() if not isinstance(v, dict)}
            new_doc.update(update.get("$setOnInsert", {}))
            new_doc.update(update.get("$set", {}))
            self.docs.append(new_doc)
            return _Result(1)
        return _Result(0)

    async def update_many(self, flt, update):
        changed = 0
        for doc in self.docs:
            if _matches(doc, flt):
                doc.update(update.get("$set", {}))
                for key in update.get("$unset") or {}:
                    doc.pop(key, None)
                changed += 1
        return _Result(changed)

    async def delete_many(self, flt):
        before = len(self.docs)
        self.docs = [doc for doc in self.docs if not _matches(doc, flt)]
        return _Result(before - len(self.docs))

    async def distinct(self, key, flt=None):
        seen = []
        for doc in self.docs:
            if _matches(doc, flt) and doc.get(key) is not None:
                if doc[key] not in seen:
                    seen.append(doc[key])
        return seen

    def find(self, flt, projection=None):
        rows = [dict(doc) for doc in self.docs if _matches(doc, flt)]

        class _Cursor:
            def __init__(self, initial_rows):
                self._rows = list(initial_rows)
                self._it = iter(self._rows)

            def sort(self, key, direction=1):
                self._rows = sorted(
                    self._rows,
                    key=lambda d: str(d.get(key) or ""),
                    reverse=(direction == -1),
                )
                self._it = iter(self._rows)
                return self

            def to_list(self, length=None):
                data = self._rows
                if length is not None:
                    data = data[:length]
                return data

            def __aiter__(self):
                self._it = iter(self._rows)
                return self

            async def __anext__(self):
                try:
                    return next(self._it)
                except StopIteration:  # pragma: no cover - defensive
                    raise StopAsyncIteration

        return _Cursor(rows)


class _Mem:
    def __init__(self) -> None:
        self.collections: dict[str, _MemCol] = {}

    def __getitem__(self, name: str) -> _MemCol:
        return self.collections.setdefault(name, _MemCol())


def _patch(monkeypatch, mem: _Mem) -> None:
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)
    # Fresh task store per test so state cannot leak between cases.
    monkeypatch.setattr(tenant_purge, "_task_store", tenant_purge._PurgeTaskStore())


def _seed(mem: _Mem, status: str = "archived") -> None:
    mem["tenants"].docs.append({"_id": "t1", "tenant_id": MAIN_ID, "name": "Acme", "status": status})
    mem["organizations"].docs.append({"tenant_id": MAIN_ID, "name": "Acme"})
    mem["chat_messages"].docs.append({"tenant_id": MAIN_ID, "content": "hi"})


def _no_phases(monkeypatch) -> None:
    async def ok(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_purge, "_phase_mongo", ok)
    monkeypatch.setattr(tenant_purge, "_phase_vectors", ok)
    monkeypatch.setattr(tenant_purge, "_phase_files", ok)


def _pp(monkeypatch) -> None:
    """Make the document-parser config look usable (force a real HTTP attempt)."""
    monkeypatch.setattr(tenant_purge.settings, "document_processing_service_token", "tok", raising=False)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_base_url", "http://127.0.0.1:9", raising=False)


# ---------------------------------------------------------------------------
# FR-033: failure must keep the tenant archived
# ---------------------------------------------------------------------------


def test_failed_purge_does_not_write_tombstone(monkeypatch) -> None:
    """A failing phase leaves ``archived`` + a recorded reason, never ``purged``."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    async def boom(*args, **kwargs):
        raise RuntimeError("weaviate down")

    monkeypatch.setattr(tenant_purge, "_phase_vectors", boom)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-1", actor="platform"))

    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "archived", "FR-033: tenant must stay archived after a failed purge"
    assert "weaviate down" in tenant["archive_reason"]
    assert "purged_at" not in tenant

    task = tenant_purge._task_store.get(f"{MAIN_ID}:task-1")
    assert task["status"] == "failed"
    assert "weaviate down" in task["error"]


def test_successful_purge_writes_tombstone(monkeypatch) -> None:
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-2", actor="platform"))

    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "purged"
    assert tenant["purged_at"] is not None
    assert tenant_purge._task_store.get(f"{MAIN_ID}:task-2")["status"] == "done"


# ---------------------------------------------------------------------------
# FR-028: re-check status at execution time
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["active", "disabled", "purged"])
def test_purge_refuses_non_archived_tenant(monkeypatch, status: str) -> None:
    """A restore racing the background task must not destroy live data."""
    mem = _Mem()
    _seed(mem, status=status)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    called = False

    async def spy(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(tenant_purge, "_phase_mongo", spy)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-3", actor="platform"))

    assert called is False, "no phase may run for a non-archived tenant"
    assert mem["organizations"].docs, "tenant data must be untouched"
    assert tenant_purge._task_store.get(f"{MAIN_ID}:task-3")["status"] == "failed"


def test_purge_aborts_when_tenant_row_missing(monkeypatch) -> None:
    mem = _Mem()
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-4", actor="platform"))

    assert tenant_purge._task_store.get(f"{MAIN_ID}:task-4")["status"] == "failed"


# ---------------------------------------------------------------------------
# B2 (2026-11-16): purge/restore mutual exclusion via purge_lock CAS
# ---------------------------------------------------------------------------


def test_purge_releases_lock_on_success(monkeypatch) -> None:
    """A successful purge must not leave the tenant permanently locked."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-lock-ok", actor="platform"))

    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "purged"
    assert "purge_lock" not in tenant, "lock must be released on success"
    assert "purge_lock_at" not in tenant


def test_purge_releases_lock_on_failure(monkeypatch) -> None:
    """A failed purge must unlock so the archived tenant can be retried/restored."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    async def boom(*args, **kwargs):
        raise RuntimeError("weaviate down")

    monkeypatch.setattr(tenant_purge, "_phase_vectors", boom)
    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-lock-fail", actor="platform"))

    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "archived", "FR-033: failure keeps archived"
    assert "purge_lock" not in tenant, "lock must be released on failure"


def test_second_purge_cannot_claim_held_lock(monkeypatch) -> None:
    """Two concurrent purges: only one may hold the lock; the other aborts."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    # Simulate an in-flight purge holding the lock by making the mongo phase
    # block long enough for a second run_purge to attempt the claim.
    first_claimed = asyncio.Event()
    release_first = asyncio.Event()

    async def blocking_mongo(*args, **kwargs):
        first_claimed.set()
        await release_first.wait()

    monkeypatch.setattr(tenant_purge, "_phase_mongo", blocking_mongo)

    async def scenario():
        t1 = asyncio.create_task(tenant_purge.run_purge(MAIN_ID, "task-first", actor="platform"))
        await first_claimed.wait()
        # Lock is held by task-first; a second purge must refuse to claim it.
        await tenant_purge.run_purge(MAIN_ID, "task-second", actor="platform")
        release_first.set()
        await t1

    asyncio.run(scenario())

    second = tenant_purge._task_store.get(f"{MAIN_ID}:task-second")
    assert second["status"] == "failed"
    assert "already in progress" in second["error"]
    assert tenant_purge._task_store.get(f"{MAIN_ID}:task-first")["status"] == "done"


# ---------------------------------------------------------------------------
# FR-031 / SC-005: the collection list must actually cover tenant data
# ---------------------------------------------------------------------------


def test_collection_list_covers_chat_api_collections() -> None:
    """Regression for the §1 finding: 22 chat-api collections were unpurged."""
    covered = set(tenant_purge.TENANT_SCOPED_COLLECTIONS)
    for name in (
        "chat_messages",
        "chat_sessions",
        "user_skills",
        "skill_shares",
        "knowledge_resources",
        "resource_grants",
        "site_profiles",
        "desktop_projects",
        "end_user_sessions",
    ):
        assert name in covered, f"{name} must be purged"


def test_collection_list_uses_real_names() -> None:
    """``departments`` is a dead name; the real collection is ``org_units``."""
    assert "org_units" in tenant_purge.TENANT_SCOPED_COLLECTIONS
    assert "departments" not in tenant_purge.TENANT_SCOPED_COLLECTIONS
    for name in ("admin_presentation_settings", "page_collection_settings",
                 "user_quota_overrides", "organization_shortcut_schemes"):
        assert name in tenant_purge.TENANT_SCOPED_COLLECTIONS, f"{name} must be purged"


def test_governance_list_includes_hook_rules() -> None:
    assert "hook_rules" in tenant_purge.TENANT_GOVERNANCE_COLLECTIONS


def test_collection_list_covers_tenant_id_partitioned_collections() -> None:
    """Regression: 5 governance collections were missing from the purge lists.

    These are all partitioned by ``tenant_id`` (not ``tenant_id``), so they were
    invisible to the pass that scanned for ``tenant_id`` writes.
    """
    governance = set(tenant_purge.TENANT_GOVERNANCE_COLLECTIONS)
    for name in (
        "agent_kernel_bindings",
        "enterprise_authoritative_deliveries",
        "presentation_generation_jobs",
        "runtime_profile_versions",
        "runtime_profile_audit",
        # Found by scanning collection-name literals instead of constants:
        # ``business_semantic_index.py`` uses ``db["business_entity_index"]``
        # directly, so no ``*_COLLECTION`` constant ever named it.
        "business_entity_index",
    ):
        assert name in governance, f"{name} is tenant_id-partitioned and must be purged"


def test_collection_list_covers_tenant_id_partitioned_preferences() -> None:
    """``user_shortcut_preferences`` and ``session_snapshots`` carry ``tenant_id``."""
    scoped = set(tenant_purge.TENANT_SCOPED_COLLECTIONS)
    for name in ("user_shortcut_preferences", "session_snapshots"):
        assert name in scoped, f"{name} carries tenant_id and must be purged"


def test_scheduled_task_collections_are_covered() -> None:
    """chat-api scheduled_jobs/scheduled_job_runs (JOBS/RUNS const names) carry
    scalar ``tenant_id`` and are tenant-partitioned. The tree-wide regex guard
    only matches ``*_COLLECTION`` constants, so it cannot see JOBS/RUNS — lock
    these in explicitly to prevent a silent cross-tenant leak on purge.
    """
    scoped = set(tenant_purge.TENANT_SCOPED_COLLECTIONS)
    for name in ("scheduled_jobs", "scheduled_job_runs"):
        assert name in scoped, f"{name} is tenant-partitioned and must be purged"


def test_dsh_inbox_and_perm_audit_are_covered() -> None:
    """D2 (2026-11-16 design review): explicit pins for the two escapes the
    old ``*_COLLECTION``-only regex could not see.

    - ``kernel_event_inbox`` is declared as the bare ``INBOX`` constant in
      chat-api (dsh_runtime/events/repository.py) and carries a scalar
      ``tenant_id`` on every insert (persist_batch); it belongs to the
      governance sweep.
    - ``mesc_ontology_perm_audit`` is declared as ``AUDIT_TABLE`` in
      admin-api (ontology_permission) and stamps ``tenant_id`` on every
      write_audit row.
    """
    assert "kernel_event_inbox" in tenant_purge.TENANT_GOVERNANCE_COLLECTIONS
    assert "mesc_ontology_perm_audit" in tenant_purge.TENANT_SCOPED_COLLECTIONS


def test_session_shares_is_resolved_not_matched() -> None:
    """``session_shares`` has no tenant key, so a plain sweep cannot find it.

    Putting it in either keyed list would look correct and silently delete
    nothing (there is no ``tenant_id``/``tenant_id`` field to match). It belongs
    to ``TENANT_ORPHANED_COLLECTIONS``, which is cascaded from ``chat_sessions``.
    """
    assert "session_shares" in tenant_purge.TENANT_ORPHANED_COLLECTIONS
    assert "session_shares" not in tenant_purge.TENANT_SCOPED_COLLECTIONS
    assert "session_shares" not in tenant_purge.TENANT_GOVERNANCE_COLLECTIONS


def test_every_tenant_id_keyed_collection_in_the_tree_is_covered() -> None:
    """T045's own wording, turned into a guard: scan the tree, not memory.

    T045 said ``TENANT_SCOPED_COLLECTIONS`` should be "scanned from the
    collections that actually carry ``tenant_id``". The delivered artefact was a
    hand-written list, which is exactly why it drifted. This test does the
    scan for real, so drift fails CI instead of failing an audit.

    It greps every ``*_COLLECTION`` / ``*_TABLE`` collection-name constant in
    both services, finds the ones whose write sites include a
    ``tenant_id``/``tenant_id`` key, and asserts they are covered (or
    explicitly exempted).
    """
    import re
    from pathlib import Path

    repo_root = _repo_root()
    services_root = repo_root / "services"

    # 1. Collect every collection-name constant declared in the tree.
    declared: dict[str, list[str]] = {}
    for path in services_root.rglob("*.py"):
        if ".venv" in path.parts or "venv" in path.parts:
            continue
        try:
            text = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        # D2 (2026-11-16): scan beyond ``*_COLLECTION`` — ontology_permission
        # declares its collections as ``GRANT_TABLE`` / ``AUDIT_TABLE`` / ...
        for match in re.finditer(
            r'[A-Za-z_]*(?:COLLECTION|TABLE)[S]?\s*[:=]+\s*["\']([a-z0-9_]+)["\']',
            text,
        ):
            declared.setdefault(match.group(1), []).append(
                f"{path.relative_to(repo_root)}:{text[: match.start()].count(chr(10)) + 1}"
            )

    covered = (
        set(tenant_purge.TENANT_SCOPED_COLLECTIONS)
        | set(tenant_purge.TENANT_GOVERNANCE_COLLECTIONS)
        | set(tenant_purge.TENANT_ORPHANED_COLLECTIONS)
    )

    # 2. Exemptions, each with a reason. Anything not here must be covered.
    exempt = {
        # Global / platform singletons — never tenant-partitioned.
        "system_bootstrap",      # _id: "singleton"
        "capability_assets",     # find({}) global catalogue
        "admin_model_providers", # global provider seeds
        "admin_sessions",        # session-id keyed
        # 016 collector high-water mark: one global doc (_id="skill_activity"),
        # carries no tenant key at all — nothing tenant-specific to purge.
        "skill_quality_collector_state",
        # 036 downgrade scanner: one global doc (_id="downgrade"), same shape
        # as the 016 collector state — no tenant key, nothing to purge.
        "trust_rating_scan_state",
        # 036 rating->autonomy cap overrides: keyed by _id=tenant_id with no
        # scalar tenant_id field, so the keyed sweep cannot match it. A future
        # writer must stamp tenant_id; tracked by this exemption.
        "trust_autonomy_caps",
        # Orchestration DAG registry (005/012): keyed by orchestration_id only,
        # a platform-wide development source of truth, not tenant-partitioned.
        "dag_definitions",
        # Purge survives these on purpose (see the sibling test).
        "system_audit_logs",
        "tenants",
        # 022 FR-17: global tamper-evident hash chain. Deleting a tenant's
        # events would break seq continuity + prev_hash for EVERY tenant and
        # conflict with the >=180-day retention floor. Compliance retention,
        # not an omission — pinned by test_audit_chain_survives_tenant_purge.
        "audit_events",
        # Transient, no business value, TTL or presence-only.
        "end_user_login_challenges",
        "presence_heartbeats",
        "session_presence_state",
    }

    missing = sorted(name for name in declared if name not in covered and name not in exempt)
    assert not missing, (
        "collections declared in the tree are missing from the purge lists — "
        + ", ".join(f"{n} ({declared[n][0]})" for n in missing[:12])
    )

    # 3. The reverse direction: everything the lists claim to purge must be a
    #    collection that actually exists in the tree, or a known literal-name
    #    one (chat-api writes some collections via ``db["name"]`` literals with
    #    no constant at all — ``business_entity_index`` was missed for exactly
    #    this reason). A typo'd name here deletes nothing, silently.
    literal_only = {
        "business_entity_index",
        # chat-api 定时任务用 JOBS/RUNS 常量名（非 *_COLLECTION），正则扫不到；
        # 已在 TENANT_SCOPED_COLLECTIONS 中登记，这里放行反向校验并锁死不漂移。
        "scheduled_jobs",
        "scheduled_job_runs",
        # D2 (2026-11-16): chat-api dsh_runtime declares this as the bare
        # ``INBOX`` constant, which no COLLECTION/TABLE-suffixed regex can see.
        # Registered in TENANT_GOVERNANCE_COLLECTIONS and pinned explicitly by
        # test_dsh_inbox_and_perm_audit_are_covered.
        "kernel_event_inbox",
        # ``chat_sessions`` 已由 quota_policy.CHAT_SESSIONS_COLLECTION 声明为常量，
        # 由上面的常量扫描覆盖，故不在此逃生名单内。
        "chat_messages",
        "desktop_projects",
        "execution_logs",
        "project_memories",
        "site_profiles",
        "skill_packages",
        "user_skills",
    }
    unknown = sorted(name for name in covered if name not in declared and name not in literal_only)
    assert not unknown, f"purge lists reference collections that do not exist: {unknown}"
    # The literal-only escape hatch must not become a dumping ground.
    assert len(literal_only - set(declared)) == len(literal_only), (
        "a name in ``literal_only`` is now declared as a constant — drop it "
        "from the escape hatch so the scan covers it properly"
    )


def test_transient_collections_are_exempt_not_forgotten() -> None:
    """Presence/heartbeat rows have no tenant key and no business value.

    They are session-scoped and TTL'd, so there is nothing to "leak" once the
    session itself is gone. Pinned as an explicit decision (see quickstart §7)
    rather than an omission.
    """
    covered = (
        set(tenant_purge.TENANT_SCOPED_COLLECTIONS)
        | set(tenant_purge.TENANT_GOVERNANCE_COLLECTIONS)
        | set(tenant_purge.TENANT_ORPHANED_COLLECTIONS)
    )
    for name in ("presence_heartbeats", "session_presence_state", "capability_assets"):
        assert name not in covered, f"{name} holds no tenant data; exempt by decision"


def test_platform_side_collections_are_deliberately_exempt() -> None:
    """Two collections hold *platform* records and must NOT be swept.

    - ``system_audit_logs`` *is* keyed by ``tenant_id``, but the rows record what
      the platform administrator did **to** a tenant. Deleting them on purge
      would erase the very trail SC-007 exists to keep. This is the §1.3
      decision, now written down as an executable answer rather than a comment.
    - ``tenants`` is the registry itself; it is turned into a tombstone by
      ``run_purge`` instead of being deleted.
    """
    for name in ("system_audit_logs", "tenants", "audit_events"):
        assert name not in tenant_purge.TENANT_SCOPED_COLLECTIONS, f"{name} must survive the sweep"
        assert name not in tenant_purge.TENANT_GOVERNANCE_COLLECTIONS


def test_audit_chain_survives_tenant_purge() -> None:
    """``audit_events`` is a single GLOBAL hash chain, not per-tenant rows.

    ``AuditEventRepository`` uses one cursor (``__chain_cursor__``), a globally
    increasing ``seq``, and ``prev_hash`` pointing at the previous event across
    all tenants. ``verify_chain`` therefore requires unbroken seq continuity and
    prev_hash linkage. Sweeping a tenant's events by ``tenant_id`` would leave a
    seq gap and a prev_hash mismatch, permanently breaking tamper detection for
    every tenant, and would violate the >=180-day retention floor (FR-17/T044).

    The chain is a compliance-forensics asset and MUST NOT be a purge target.
    """
    from app.security import audit_events as ae

    assert ae.AUDIT_EVENTS_COLLECTION == "audit_events"
    assert ae.MIN_AUDIT_RETENTION_DAYS >= 180
    assert "audit_events" not in tenant_purge.TENANT_SCOPED_COLLECTIONS
    assert "audit_events" not in tenant_purge.TENANT_GOVERNANCE_COLLECTIONS
    assert "audit_events" not in tenant_purge.TENANT_ORPHANED_COLLECTIONS


def test_collection_lists_have_no_duplicates() -> None:
    scoped = tenant_purge.TENANT_SCOPED_COLLECTIONS
    assert len(scoped) == len(set(scoped))


# ---------------------------------------------------------------------------
# Audit P2 (accepted): the in-memory task store must be bounded
# ---------------------------------------------------------------------------


def test_task_store_is_bounded() -> None:
    """A long-lived process must not accumulate a task entry per purge forever.

    The store is in-memory (audit P2), so the least we can do is cap it. This
    pins the cap: without it, a deployment purging thousands of tenants would
    leak one dict entry each, in a process meant to run for months.
    """
    store = tenant_purge._PurgeTaskStore()
    cap = tenant_purge._PurgeTaskStore._MAX_TASKS
    assert cap > 0

    for i in range(cap + 50):
        store.create(f"tenant-{i}", f"task-{i}")

    assert len(store._tasks) <= cap, "task map grew past its bound"
    assert len(store._tenant_id_to_task) <= cap, "index grew past its bound"


def test_task_store_eviction_clears_the_index() -> None:
    """Evicting a task must not leave the tenant_id index pointing at nothing.

    ``get_for_tenant_id`` resolves through ``_tenant_id_to_task``; a stale entry
    there would make it return ``None`` for a tenant whose purge we dropped,
    which reads as "never purged" rather than "forgotten". Both are wrong, but
    the stale-index version is the one that looks like a bug in the caller.
    """
    store = tenant_purge._PurgeTaskStore()
    cap = tenant_purge._PurgeTaskStore._MAX_TASKS

    store.create("tenant-0", "task-0")
    for i in range(1, cap + 10):
        store.create(f"tenant-{i}", f"task-{i}")

    # "tenant-0" was evicted, so its index entry must have gone with it.
    assert store.get_for_tenant_id("tenant-0") is None
    # The newest tenant is still resolvable.
    assert store.get_for_tenant_id(f"tenant-{cap + 9}") is not None
    # Every surviving index entry points at a task that actually exists.
    for tenant_id, key in store._tenant_id_to_task.items():
        assert store.get(key) is not None, f"stale index entry for {tenant_id}"


def test_mongo_phase_deletes_tenant_rows(monkeypatch) -> None:
    """The mongo phase removes rows from both lists and leaves no tombstone."""
    mem = _Mem()
    _seed(mem)
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)

    asyncio.run(tenant_purge._phase_mongo(MAIN_ID))

    assert mem["organizations"].docs == []
    assert mem["chat_messages"].docs == []
    # The tenant row survives so the caller can decide archived vs purged.
    assert mem["tenants"].docs[0]["status"] == "archived"


# ---------------------------------------------------------------------------
# Collections with no tenant key — purged by cascading from the parent
# ---------------------------------------------------------------------------


def test_shares_are_purged_by_cascading_from_sessions(monkeypatch) -> None:
    """``session_shares`` carries no tenant key, so it is resolved via sessions.

    A share row is only ``share_id`` / ``session_id`` / ``snapshot_id`` —
    ``ShareStore`` never persists the tenant. Without the cascade, a purged
    tenant's share tokens live forever with no way to attribute them.
    """
    mem = _Mem()
    _seed(mem)
    mem["chat_sessions"].docs.append({"_id": "s1", "tenant_id": MAIN_ID})
    mem["chat_sessions"].docs.append({"_id": "s2", "tenant_id": MAIN_ID})
    # A session belonging to someone else must be left alone.
    mem["chat_sessions"].docs.append({"_id": "s9", "tenant_id": "other-tenant"})
    mem["session_shares"].docs.append({"share_id": "sh1", "session_id": "s1"})
    mem["session_shares"].docs.append({"share_id": "sh2", "session_id": "s2"})
    mem["session_shares"].docs.append({"share_id": "sh9", "session_id": "s9"})
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)

    asyncio.run(tenant_purge._phase_mongo(MAIN_ID))

    left = [doc["share_id"] for doc in mem["session_shares"].docs]
    assert "sh1" not in left, "shares of the purged tenant must go"
    assert "sh2" not in left
    assert left == ["sh9"], f"another tenant's share must survive, got {left}"


def test_cascade_needs_sessions_so_ordering_matters(monkeypatch) -> None:
    """The cascade resolves shares through sessions, so ordering is load-bearing.

    If someone moved ``session_shares`` into ``TENANT_SCOPED_COLLECTIONS`` it
    would match on ``tenant_id`` and delete nothing (that field is not stored
    there). This pins that the real thing works — and the sibling test above
    proves it works through the full phase, i.e. while sessions still exist.
    """
    mem = _Mem()
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)

    # A tenant with no sessions at all must not blow up or delete anything.
    mem["session_shares"].docs.append({"share_id": "other", "session_id": "nope"})
    asyncio.run(tenant_purge._purge_key_only_collections(mem, MAIN_ID))
    assert len(mem["session_shares"].docs) == 1, "no sessions → no cascade, nothing deleted"

    # With a session of our own, its share goes.
    mem["chat_sessions"].docs.append({"_id": "s1", "tenant_id": MAIN_ID})
    mem["session_shares"].docs.append({"share_id": "mine", "session_id": "s1"})
    asyncio.run(tenant_purge._purge_key_only_collections(mem, MAIN_ID))
    left = [doc["share_id"] for doc in mem["session_shares"].docs]
    assert left == ["other"], f"only our share should go, got {left}"


def test_skill_rollouts_cascade_matches_target_tenants(monkeypatch) -> None:
    """D3 (2026-11-16 design review): rollout rows carry no ``session_id``.

    They are keyed by ``skill_id`` with a ``target_tenants`` array, so the old
    ``session_id`` cascade deleted nothing. The sweep must match rows whose
    ``target_tenants`` includes the purged tenant and leave global rollouts
    (empty ``target_tenants``) plus other tenants' rows alone.
    """
    mem = _Mem()
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)
    mem["skill_rollouts"].docs.append({"skill_id": "r1", "target_tenants": [MAIN_ID, "other-tenant"]})
    mem["skill_rollouts"].docs.append({"skill_id": "r2", "target_tenants": ["other-tenant"]})
    # Empty target_tenants means "all tenants" — a platform decision, not
    # this tenant's data, so it survives.
    mem["skill_rollouts"].docs.append({"skill_id": "r3", "target_tenants": []})

    asyncio.run(tenant_purge._purge_key_only_collections(mem, MAIN_ID))

    left = {doc["skill_id"] for doc in mem["skill_rollouts"].docs}
    assert left == {"r2", "r3"}, f"only rollouts targeting our tenant should go, got {left}"


# ---------------------------------------------------------------------------
# Vector phase: failures must propagate (previously silent)
# ---------------------------------------------------------------------------


def test_vector_phase_raises_when_token_missing(monkeypatch) -> None:
    mem = _Mem()
    mem["knowledge_documents"].docs.append({"tenant_id": MAIN_ID, "document_id": "doc-1"})
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_service_token", "", raising=False)

    with pytest.raises(RuntimeError, match="not configured"):
        asyncio.run(tenant_purge._phase_vectors(MAIN_ID))


def test_vector_phase_raises_when_delete_fails(monkeypatch) -> None:
    mem = _Mem()
    mem["knowledge_documents"].docs.append({"tenant_id": MAIN_ID, "document_id": "doc-1"})
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)
    _pp(monkeypatch)

    with pytest.raises(RuntimeError, match="vector delete failed"):
        asyncio.run(tenant_purge._phase_vectors(MAIN_ID))


def test_vector_phase_noop_without_documents(monkeypatch) -> None:
    mem = _Mem()
    monkeypatch.setattr(tenant_purge, "get_db", lambda: mem)
    monkeypatch.setattr(tenant_purge.settings, "document_processing_service_token", "", raising=False)
    asyncio.run(tenant_purge._phase_vectors(MAIN_ID))  # must not raise


# ---------------------------------------------------------------------------
# File phase: avatar directory name must match the writer
# ---------------------------------------------------------------------------


def test_file_phase_removes_avatar_dir_named_like_the_writer(monkeypatch, tmp_path) -> None:
    from app.api.routes.auth import _safe_path_part

    static_dir = tmp_path / "admin-static"
    knowledge_dir = tmp_path / "knowledge"
    avatar_dir = static_dir / "admin-avatars" / _safe_path_part(MAIN_ID, "default")
    avatar_dir.mkdir(parents=True)
    (avatar_dir / "a.png").write_bytes(b"x")
    other_tenant = static_dir / "admin-avatars" / "other-000000000000000000000000"
    other_tenant.mkdir(parents=True)
    (knowledge_dir / MAIN_ID).mkdir(parents=True)

    monkeypatch.setattr(tenant_purge.settings, "admin_static_dir", str(static_dir), raising=False)
    monkeypatch.setattr(tenant_purge.settings, "knowledge_local_storage_dir", str(knowledge_dir), raising=False)

    asyncio.run(tenant_purge._phase_files(MAIN_ID))

    assert not avatar_dir.exists(), "the tenant's own avatar directory must be removed"
    assert not (knowledge_dir / MAIN_ID).exists()
    assert other_tenant.exists(), "another tenant's avatar directory must be untouched"


def test_tombstone_reaper_uses_retention_window() -> None:
    assert tenant_purge.TOMBSTONE_RETENTION.days == 30


# ---------------------------------------------------------------------------
# FR-032: purge progress persisted cross-replica (020 residual, 续五十八)
# ---------------------------------------------------------------------------


def test_purge_progress_persists_to_mongo(monkeypatch) -> None:
    """A completed purge leaves a document in tenant_purge_progress that a
    *different* process (fresh in-memory store) can still read."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    # Simulate run_purge with a fresh store (replica A).
    store_a = tenant_purge._PurgeTaskStore()
    asyncio.run(_run_with_store(store_a, mem))

    # Replica B: brand-new in-memory store, same Mongo.
    store_b = tenant_purge._PurgeTaskStore()
    result = asyncio.run(store_b.get_persisted(MAIN_ID, "task-1"))
    assert result is not None, "progress must survive across processes via Mongo"
    assert result["status"] == "done"
    assert result["progress"] == {"mongo": "done", "vectors": "done", "files": "done"}


async def _run_with_store(store, mem) -> None:
    """Run the real pipeline against a given store + Mongo (no monkeypatch of
    the module-level _task_store, so the Mongo side effects are observable)."""
    tenant_id = MAIN_ID
    task_id = "task-1"
    store.create(tenant_id, task_id)

    db = mem
    tenant = await db["tenants"].find_one({"tenant_id": tenant_id}, {"status": 1})
    assert tenant and tenant["status"] == "archived"

    await store.mark_persisted(tenant_id, task_id, "mongo", "running")
    await tenant_purge._phase_mongo(tenant_id)
    await store.mark_persisted(tenant_id, task_id, "mongo", "done")
    await store.mark_persisted(tenant_id, task_id, "vectors", "done")
    await store.mark_persisted(tenant_id, task_id, "files", "done")
    await store.finish_persisted(tenant_id, task_id, True, "")


def test_get_purge_status_falls_back_to_mongo(monkeypatch) -> None:
    """get_purge_status: no in-memory task, but Mongo has one → Mongo wins
    over the 'unknown' default."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)

    # Seed a persisted progress doc directly (as if replica A ran the purge).
    mem["tenant_purge_progress"].docs.append({
        "tenant_id": MAIN_ID,
        "task_id": "task-9",
        "status": "done",
        "progress": {"mongo": "done", "vectors": "done", "files": "done"},
        "error": "",
        "started_at": None,
        "updated_at": None,
    })

    # Fresh empty store → no in-memory hit.
    monkeypatch.setattr(tenant_purge, "_task_store", tenant_purge._PurgeTaskStore())

    result = asyncio.run(tenant_purge.get_purge_status(MAIN_ID, "task-9"))
    assert result["status"] == "done"
    assert result["progress"]["mongo"] == "done"


def test_get_purge_status_unknown_when_nothing_anywhere(monkeypatch) -> None:
    """No in-memory task, no Mongo doc, tenant not purged → unknown + empty
    progress (honest, not fabricated)."""
    mem = _Mem()
    _seed(mem)  # tenant row is 'archived', not 'purged'
    _patch(monkeypatch, mem)
    monkeypatch.setattr(tenant_purge, "_task_store", tenant_purge._PurgeTaskStore())

    result = asyncio.run(tenant_purge.get_purge_status(MAIN_ID))
    assert result["status"] == "unknown"
    assert result["progress"] == {}


def test_mark_persisted_degrades_when_mongo_unavailable(monkeypatch) -> None:
    """Mongo failure: mark_persisted still updates in-memory state and does not
    raise (offline degradation, no fabricated success)."""
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    store = tenant_purge._PurgeTaskStore()
    monkeypatch.setattr(tenant_purge, "_task_store", store)

    # Break Mongo: make update_one raise.
    def _boom(self, flt, update, upsert=False):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(_MemCol, "update_one", _boom)

    store.create(MAIN_ID, "task-x")
    # Must not raise even though Mongo is down.
    asyncio.run(store.mark_persisted(MAIN_ID, "task-x", "mongo", "running"))
    task = store.get(f"{MAIN_ID}:task-x")
    assert task["progress"]["mongo"] == "running", "in-memory state must still advance"

    # get_persisted returns None when Mongo is unavailable.
    assert asyncio.run(store.get_persisted(MAIN_ID, "task-x")) is None


def test_mark_persisted_refreshes_purge_lock_heartbeat(monkeypatch) -> None:
    """A persisted phase transition renews purge_lock_at so another replica's
    startup reaper cannot release a lock held by a still-running purge."""
    from datetime import datetime, timedelta, timezone

    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    _no_phases(monkeypatch)

    tenant = mem["tenants"].docs[0]
    tenant["purge_lock"] = "active"
    stale_at = datetime.now(timezone.utc) - timedelta(hours=3)
    tenant["purge_lock_at"] = stale_at

    store = tenant_purge._PurgeTaskStore()
    monkeypatch.setattr(tenant_purge, "_task_store", store)
    store.create(MAIN_ID, "task-hb")

    asyncio.run(store.mark_persisted(MAIN_ID, "task-hb", "mongo", "running"))

    assert tenant["purge_lock"] == "active"
    assert tenant["purge_lock_at"] > stale_at, "heartbeat must renew the lock timestamp"
    # The refreshed lock is no longer eligible for the 2h stale reaper.
    assert asyncio.run(tenant_purge.release_stale_purge_locks()) == 0
    assert tenant["purge_lock"] == "active"


def test_reaper_still_releases_actually_stale_lock(monkeypatch) -> None:
    """The reaper must still free a genuinely abandoned lock (no heartbeat)."""
    from datetime import datetime, timedelta, timezone

    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)

    tenant = mem["tenants"].docs[0]
    tenant["purge_lock"] = "active"
    tenant["purge_lock_at"] = datetime.now(timezone.utc) - timedelta(hours=3)

    assert asyncio.run(tenant_purge.release_stale_purge_locks()) == 1
    assert "purge_lock" not in tenant
    assert "purge_lock_at" not in tenant


# ---------------------------------------------------------------------------
# 060 G1 (2026-11-16 P3 review): phase order — vectors/files BEFORE mongo
# ---------------------------------------------------------------------------


def test_run_purge_orders_vectors_files_before_mongo(monkeypatch) -> None:
    """060 G1: the pipeline must run vectors → files → mongo.

    Mongo is the source of the knowledge-document list the vectors phase
    consumes and the last-mover that must only happen once everything else
    succeeded, so it runs last (see the sibling regression test).
    """
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)

    order: list[str] = []

    async def spy_vectors(tenant_id):
        order.append("vectors")

    async def spy_files(tenant_id):
        order.append("files")

    async def spy_mongo(tenant_id, deleted=None):
        order.append("mongo")

    monkeypatch.setattr(tenant_purge, "_phase_vectors", spy_vectors)
    monkeypatch.setattr(tenant_purge, "_phase_files", spy_files)
    monkeypatch.setattr(tenant_purge, "_phase_mongo", spy_mongo)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-order", actor="platform"))
    assert order == ["vectors", "files", "mongo"]


def test_vector_phase_sees_documents_before_mongo_deletes_them(monkeypatch) -> None:
    """060 G1 regression: the vectors phase resolves its document list from the
    ``knowledge_documents`` Mongo collection (``_list_knowledge_document_ids``).

    With the old order (mongo first) the collection was already deleted when
    the vectors phase ran, so the list came back empty and Weaviate chunks
    survived every purge — a silent residue, and non-convergent on retry.
    Reversing the phases must make the list visible while vectors executes.
    """
    mem = _Mem()
    _seed(mem)
    _patch(monkeypatch, mem)
    mem["knowledge_documents"].docs.append({"tenant_id": MAIN_ID, "document_id": "doc-1"})

    captured: dict[str, object] = {}

    async def vectors_reads_list(tenant_id):
        captured["docs"] = await tenant_purge._list_knowledge_document_ids(tenant_id)

    async def mongo_deletes(tenant_id, deleted=None):
        # Mimic the phase that deletes knowledge_documents (TENANT_SCOPED list).
        mem["knowledge_documents"].docs.clear()

    async def files_noop(tenant_id):
        return None

    monkeypatch.setattr(tenant_purge, "_phase_vectors", vectors_reads_list)
    monkeypatch.setattr(tenant_purge, "_phase_mongo", mongo_deletes)
    monkeypatch.setattr(tenant_purge, "_phase_files", files_noop)

    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-list-visible", actor="platform"))
    assert captured["docs"] == ["doc-1"], (
        "vectors phase must run before mongo deletes knowledge_documents"
    )


# ---------------------------------------------------------------------------
# DS-1 (2026-11-24): failure INSIDE the non-transactional mongo phase
# ---------------------------------------------------------------------------


def _patch_lifecycle(monkeypatch, mem: _Mem) -> None:
    """Point ``restore_tenant`` at the same in-memory DB; silence audit writes."""
    monkeypatch.setattr(tenant_lifecycle, "get_db", lambda: mem)

    async def no_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_lifecycle, "_record_audit", no_audit)


def _mongo_partial_failure(monkeypatch, mem: _Mem) -> str:
    """Run a purge where the 2nd scoped collection throws; return its name."""
    _patch(monkeypatch, mem)
    _patch_lifecycle(monkeypatch, mem)

    async def ok(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_purge, "_phase_vectors", ok)
    monkeypatch.setattr(tenant_purge, "_phase_files", ok)

    failed = tenant_purge.TENANT_SCOPED_COLLECTIONS[1]

    async def boom(*args, **kwargs):
        raise RuntimeError(f"mongo write failed on {failed}")

    monkeypatch.setattr(mem[failed], "delete_many", boom)
    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-mongo-partial", actor="platform"))
    return failed


def test_mongo_phase_partial_failure_records_deleted_collections(monkeypatch) -> None:
    """A mid-mongo exception keeps ``archived`` + releases the lock, but stamps
    the exact prefix of swept collections so restore refuses to resurrect a
    tenant whose data is partly gone (DS-1).
    """
    mem = _Mem()
    _seed(mem)
    failed = _mongo_partial_failure(monkeypatch, mem)

    first = tenant_purge.TENANT_SCOPED_COLLECTIONS[0]
    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "archived", "FR-033: tenant must stay archived"
    assert "purge_lock" not in tenant, "lock must be released so the purge can be retried"
    assert tenant["purge_failed"] is True
    assert tenant["purge_deleted_collections"] == [first], (
        "only collections that completed delete_many before the failure are recorded"
    )
    assert tenant["purge_failed_at"] is not None
    assert "mongo write failed" in tenant["archive_reason"], "archive_reason text is reused"
    assert failed not in tenant["purge_deleted_collections"]
    assert tenant_purge._task_store.get(f"{MAIN_ID}:task-mongo-partial")["status"] == "failed"
    # Collections after the throwing one were never swept (data intact).
    assert mem["organizations"].docs and mem["chat_messages"].docs

    with pytest.raises(HTTPException) as exc:
        asyncio.run(tenant_lifecycle.restore_tenant(MAIN_ID, actor="platform"))
    assert exc.value.status_code == 409
    assert "purge failed" in str(exc.value.detail).lower()
    assert first in str(exc.value.detail), "detail must be diagnostic about what was deleted"


def test_purge_retry_success_clears_failure_markers_and_allows_restore(monkeypatch) -> None:
    """A successful retry clears every DS-1 marker; an archived tenant with
    those markers cleared can be restored again.
    """
    mem = _Mem()
    _seed(mem)
    _mongo_partial_failure(monkeypatch, mem)

    with pytest.raises(HTTPException):
        asyncio.run(tenant_lifecycle.restore_tenant(MAIN_ID, actor="platform"))

    # Retry: all phases succeed this time.
    async def ok(*args, **kwargs):
        return None

    monkeypatch.setattr(tenant_purge, "_phase_mongo", ok)
    asyncio.run(tenant_purge.run_purge(MAIN_ID, "task-mongo-retry", actor="platform"))

    tenant = mem["tenants"].docs[0]
    assert tenant["status"] == "purged"
    for field in ("purge_failed", "purge_deleted_collections", "purge_failed_at"):
        assert field not in tenant, f"{field} must be cleared on a successful retry"

    # Re-archive the tombstone in the fake to exercise the restore guard with
    # cleared markers (successful purge itself is terminal and cannot restore).
    tenant["status"] = "archived"
    result = asyncio.run(tenant_lifecycle.restore_tenant(MAIN_ID, actor="platform"))
    assert result["status"] == "active"
    assert mem["tenants"].docs[0]["status"] == "active"


def test_legacy_archived_tenant_without_failure_markers_restores(monkeypatch) -> None:
    """Pre-DS-1 tenants carry no ``purge_failed`` field and still restore."""
    mem = _Mem()
    _seed(mem)  # no purge_failed / purge_deleted_collections / purge_failed_at
    _patch(monkeypatch, mem)
    _patch_lifecycle(monkeypatch, mem)

    result = asyncio.run(tenant_lifecycle.restore_tenant(MAIN_ID, actor="platform"))
    assert result["status"] == "active"
    assert mem["tenants"].docs[0]["status"] == "active"
