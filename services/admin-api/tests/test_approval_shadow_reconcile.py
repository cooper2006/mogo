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
async def test_semantic_gap_case_flags_decision_diff():
    """Legacy dual-approval semantics diverge from single-approver kernel."""
    case = {
        "action_id": "gap-two-approvals", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "exec", "risk_level": "R2",
        "reason": "dual control", "ttl_minutes": 5, "required_approvals": 2,
        "decisions": [{"approved": True, "actor": "ap-1"}],
    }
    report = await rec.run_reconciliation([case])
    assert report["diff_count"] == 1
    diff = report["diffs"][0]
    assert diff["mismatch_fields"] == ["decision"]
    assert diff["legacy"] == ["pending", "R2", "dual control"]
    assert diff["kernel"] == ["approved", "R2", "dual control"]


def test_shadow_flag_default_stays_off():
    """OQ2=B boundary: cutover flag default must remain untouched this round."""
    for name in ("APPROVAL_KERNEL_ENABLED", "MOGO_FLAG_APPROVAL_KERNEL_ENABLED"):
        os.environ.pop(name, None)
    if str(REPO_ROOT / "services" / "admin-api") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "services" / "admin-api"))
    from app.common.approval_mirror import approval_kernel_enabled
    assert approval_kernel_enabled() is False
