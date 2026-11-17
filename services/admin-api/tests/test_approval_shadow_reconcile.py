"""060 G2 (OQ2=B) — shadow reconciliation job self-test (one consistent and
one divergent case each).

``scripts/reconcile_approval_kernel_shadow.py`` replays BOTH real state
machines (056 ApprovalKernel and the legacy ApprovalRegistry) over the same
input against an in-memory fake backend. This test pins its behaviour:

* the four smoke terminal states reconcile with zero diffs;
* the ``required_approvals=2`` dual-control case (legacy semantics with no
  kernel counterpart) yields exactly one ``decision`` diff — proving the job
  surfaces real arbitration divergence.

Also asserts the 056 shadow switch default stays False (spec 060 scope
boundary: reconciliation first, cutover deferred).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]  # admin-api/tests -> repo root
_SCRIPT = REPO_ROOT / "scripts" / "reconcile_approval_kernel_shadow.py"

_spec = importlib.util.spec_from_file_location("reconcile_shadow_under_test", _SCRIPT)
rec = importlib.util.module_from_spec(_spec)
sys.modules["reconcile_shadow_under_test"] = rec
_spec.loader.exec_module(rec)


@pytest.mark.asyncio
async def test_smoke_cases_reconcile_zero_diff():
    report = await rec.run_reconciliation(rec.SMOKE_CASES)
    assert report["total"] == 4
    assert report["diff_count"] == 0, report["diffs"]
    decisions = {r["case"]: r["legacy"][0] for r in report["results"]}
    assert decisions == {
        "smoke-approved": "approved",
        "smoke-denied": "denied",
        "smoke-pending": "pending",
        "smoke-expired": "expired",
    }


@pytest.mark.asyncio
async def test_identity_gap_case_flags_decision_diff():
    """061 parity note: co-sign counts now reconcile 1:1 (kernel carries
    ``required_approvals``), but R-5 stays stricter than legacy on purpose:
    a ticket naming approver ap-1 must not be decided by ap-2 in the kernel,
    while the legacy registry ignores approver identity at decide time.
    The job must surface exactly that divergence."""
    case = {
        "action_id": "gap-actor-mismatch", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "exec", "risk_level": "R2",
        "reason": "wrong hands", "ttl_minutes": 5,
        "decisions": [{"approved": True, "actor": "ap-2"}],
    }
    report = await rec.run_reconciliation([case])
    assert report["diff_count"] == 1
    diff = report["diffs"][0]
    assert diff["mismatch_fields"] == ["decision"]
    assert diff["legacy"] == ["approved", "R2", "wrong hands"]
    assert diff["kernel"] == ["pending", "R2", "wrong hands"]
    assert diff["kernel_errors"] == ["ApprovalActorMismatchError"]


@pytest.mark.asyncio
async def test_co_sign_cases_now_reconcile():
    """061 SC-4: FR-9 dual-approval is kernel-native; sampled co-sign cases
    must reconcile with zero diffs."""
    case = {
        "action_id": "parity-two-approvals", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "", "tool": "exec", "risk_level": "R2",
        "reason": "dual control", "ttl_minutes": 5, "required_approvals": 2,
        "decisions": [
            {"approved": True, "actor": "ap-1"},
            {"approved": True, "actor": "ap-2"},
        ],
    }
    report = await rec.run_reconciliation([case])
    assert report["diff_count"] == 0, report["diffs"]
    assert report["results"][0]["legacy"][0] == "approved"


# ── 061 US1: --sample reconstruction + round ledger ────────────────────
def test_case_from_legacy_reconstruction_rules():
    from datetime import datetime, timedelta, timezone

    now = datetime.now(tz=timezone.utc)

    def doc(**kw):
        base = {
            "action_id": "a-1", "tenant_id": "t1", "user_id": "u1",
            "tool": "exec", "risk_level": "R2", "reason": "why",
            "status": "pending", "required_approvals": 1, "approvals": [],
            "created_at": now, "expires_at": now + timedelta(minutes=5),
        }
        base.update(kw)
        return base

    approved = rec.case_from_legacy(doc(
        status="approved", decided_by="ap-1",
        approvals=[{"decided_by": "ap-1"}],
    ))
    assert approved["decisions"] == [{"approved": True, "actor": "ap-1"}]
    assert approved["approver_id"] == "" and approved["consume"] is False

    cosign = rec.case_from_legacy(doc(
        status="approved", required_approvals=2, decided_by="ap-2",
        approvals=[{"decided_by": "ap-1"}, {"decided_by": "ap-2"}],
    ))
    assert cosign["required_approvals"] == 2
    assert [d["actor"] for d in cosign["decisions"]] == ["ap-1", "ap-2"]

    consumed = rec.case_from_legacy(doc(
        status="consumed", decided_by="ap-1",
        approvals=[{"decided_by": "ap-1"}],
    ))
    assert consumed["consume"] is True and consumed["consumer"] == "u1"

    denied = rec.case_from_legacy(doc(status="denied", decided_by="ap-1"))
    assert denied["decisions"] == [{"approved": False, "actor": "ap-1"}]

    stale = rec.case_from_legacy(doc(
        status="pending", expires_at=now - timedelta(minutes=1)))
    assert stale["ttl_minutes"] == 0  # lazy-expiry probe on both machines

    live_pending = rec.case_from_legacy(doc())
    assert live_pending["decisions"] == [] and live_pending["ttl_minutes"] == 5


def test_append_ledger_writes_one_json_line(tmp_path):
    path = tmp_path / "log.jsonl"
    rec.append_ledger(path, {"ts": "T1", "mode": "sample", "sample_size": 20,
                             "total": 20, "diff_count": 0, "exit_code": 0})
    rec.append_ledger(path, {"ts": "T2", "mode": "smoke", "sample_size": 0,
                             "total": 4, "diff_count": 0, "exit_code": 0})
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    import json

    assert json.loads(lines[0])["mode"] == "sample"
    assert json.loads(lines[1])["ts"] == "T2"


def test_shadow_flag_default_stays_off():
    """OQ2=B boundary: cutover flag default must remain untouched this round."""
    for name in ("APPROVAL_KERNEL_ENABLED", "MOGO_FLAG_APPROVAL_KERNEL_ENABLED"):
        os.environ.pop(name, None)
    if str(REPO_ROOT / "services" / "admin-api") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "services" / "admin-api"))
    from app.common.approval_mirror import approval_kernel_enabled
    assert approval_kernel_enabled() is False
