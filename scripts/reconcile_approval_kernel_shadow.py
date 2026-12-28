#!/usr/bin/env python3
"""060 G2（OQ2=B）— 056 审批内核 vs 旧 CAS 判权影子对账作业。

背景：生产判权仍走旧 ``ApprovalRegistry``（admin-api
``app/governance/layers/approval.py`` 的 CAS 状态机），056
``ApprovalKernel`` 仅影子镜像、开关默认 False。spec 060 拍板 OQ2=B：
**先落对账作业 + 差异报表，连续零差异后才人工翻切换开关**（切换本身
不在本特性范围，A4 强制亦延后）。

做法：对同一审批输入（签发参数 + 决策序列）分别在**内存 fake 后端**上
重放两套真实状态机（不触库、不改生产路径），比对判权三元组
``(decision, tier, reason)``：

* ``decision`` — 归一化终态：pending / approved / denied / expired；
* ``tier``     — 签发透传的风险档（kernel 的 ``issue(risk_level=...)``
  为 060 G2 补齐的字段，legacy 票据一直携带）；
* ``reason``   — 签发透传的审批缘由。

输入 case schema（JSON 数组，``--cases`` 供运维离线抽样生成；``--sample N``
直连生产库抽取最近 N 条真实票据自动还原，轮次结果追加 JSON lines 台账，
spec 061 US1）：

.. code-block:: json

    {"action_id": "a-1", "tenant_id": "t1", "actor_id": "u1",
     "approver_id": "ap1", "tool": "exec", "risk_level": "R2",
     "reason": "", "ttl_minutes": 5,
     "decisions": [{"approved": true, "actor": "ap1"}]}

行为：输出 JSON 差异清单 + 人类摘要；差异 > 0 时非零退出，但本作业
**不接入生产 CI 阻断面**（对账报表供翻开关决策参考，不阻断发布）。
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_ADMIN_API = REPO_ROOT / "services" / "admin-api"
_KERNEL_PATH = REPO_ROOT / "services" / "common" / "approval_kernel.py"


# ── 内存 fake（与两侧真实状态机交互的最小 Mongo 子集） ─────────────────
class _Result:
    def __init__(self, modified_count: int = 0, inserted_id: str = "") -> None:
        self.modified_count = modified_count
        self.inserted_id = inserted_id


def _matches(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        if key == "$or":
            # Mongo $or：任一分支整体命中即可（decide() 的 CAS 过滤条件
            # 对老文档可能缺 approvals 键，会带 $or）。
            if not any(_matches(doc, sub) for sub in cond):
                return False
            continue
        value = doc.get(key)
        if isinstance(cond, dict):
            if "$exists" in cond and bool(cond["$exists"]) != (key in doc):
                return False
            if "$in" in cond and value not in cond["$in"]:
                return False
            if "$ne" in cond and value == cond["$ne"]:
                return False
            if "$lt" in cond and not (value is not None and value < cond["$lt"]):
                return False
            if not any(op.startswith("$") for op in cond) and value != cond:
                return False
        elif value != cond:
            return False
    return True


class FakeCollection:
    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}

    async def insert_one(self, doc: dict) -> _Result:
        row = dict(doc)
        row.setdefault("_id", uuid.uuid4().hex)
        self.docs[row["_id"]] = row
        return _Result(inserted_id=row["_id"])

    async def find_one(self, query: dict) -> dict | None:
        for row in self.docs.values():
            if _matches(row, query):
                return dict(row)
        return None

    def find(self, query: dict, *args, **kwargs) -> object:
        rows = [dict(r) for r in self.docs.values() if _matches(r, query)]

        class _C:
            async def to_list(self, length: int | None = None):
                return rows[:length] if length else rows

        return _C()

    async def update_one(self, flt: dict, update: dict) -> _Result:
        for _id, row in self.docs.items():
            if not _matches(row, flt):
                continue
            for k, v in (update.get("$set") or {}).items():
                row[k] = v
            for k, v in (update.get("$inc") or {}).items():
                row[k] = int(row.get(k) or 0) + v
            return _Result(modified_count=1)
        return _Result(modified_count=0)


class FakeDB:
    def __init__(self) -> None:
        self._colls: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self._colls.setdefault(name, FakeCollection())


# ── 两侧真实实现的加载 ─────────────────────────────────────────────────
def load_modules() -> tuple[object, type]:
    """返回 (approval_kernel 模块, 旧 ApprovalRegistry 类)。"""
    if str(_ADMIN_API) not in sys.path:
        sys.path.insert(0, str(_ADMIN_API))
    spec = importlib.util.spec_from_file_location(
        "reconcile_approval_kernel_under_test", _KERNEL_PATH
    )
    ak = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ak
    spec.loader.exec_module(ak)
    from app.governance.layers.approval import ApprovalRegistry

    return ak, ApprovalRegistry


def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


# ── 单 case 双跑重放 ───────────────────────────────────────────────────
async def replay_case(case: dict, modules=None) -> dict:
    """在同一输入上分别重放 kernel 与 legacy 状态机，返回三元组对比。"""
    ak, ApprovalRegistry = modules if modules else load_modules()
    now = _utcnow()
    ttl = int(case.get("ttl_minutes", 5))

    # legacy：真实 ApprovalRegistry（CAS + required_approvals 语义）
    legacy_db = FakeDB()
    registry = ApprovalRegistry(db=legacy_db)
    token = await registry.issue(
        action_id=case["action_id"], tenant_id=case["tenant_id"],
        user_id=case["actor_id"], tool=case["tool"],
        risk_level=case.get("risk_level", ""), reason=case.get("reason", ""),
        ttl_minutes=ttl, required_approvals=int(case.get("required_approvals", 1)),
    )
    for step in case.get("decisions", []):
        await registry.decide(
            action_id=case["action_id"], token=token,
            approved=bool(step["approved"]), actor=str(step.get("actor", "")),
        )
    leg_doc = await legacy_db["gate_approvals"].find_one(
        {"action_id": case["action_id"]}
    )

    # kernel：真实 ApprovalKernel（revision CAS + R-5 身份校验）
    kernel_db = FakeDB()
    kernel = ak.ApprovalKernel(db=kernel_db, audit_db=kernel_db, clock=_utcnow)
    ticket = await kernel.issue(
        source=ak.ApprovalSource.TOOL, source_id=case["action_id"],
        tenant_id=case["tenant_id"], actor_id=case["actor_id"],
        approver_id=str(case.get("approver_id") or ""),
        deadline=now + timedelta(minutes=ttl),
        risk_level=case.get("risk_level", ""), reason=case.get("reason", ""),
        # 061 SC-4：内核已原生承接 FR-9 会签，对账必须同参重放才公平。
        required_approvals=int(case.get("required_approvals", 1)),
    )
    kernel_errors: list[str] = []
    for step in case.get("decisions", []):
        try:
            await kernel.decide(
                source=ak.ApprovalSource.TOOL, source_id=case["action_id"],
                tenant_id=case["tenant_id"], token=ticket.token,
                actor_id=str(step.get("actor", "")),
                approved=bool(step["approved"]),
            )
        except Exception as exc:  # legacy decide 返回 False 的等价面
            kernel_errors.append(type(exc).__name__)
    if case.get("consume"):
        consumer = str(case.get("consumer") or case["actor_id"])
        await registry.consume(
            action_id=case["action_id"], token=token, actor=consumer)
        try:
            await kernel.consume(
                source=ak.ApprovalSource.TOOL, source_id=case["action_id"],
                tenant_id=case["tenant_id"], token=ticket.token, actor_id=consumer,
            )
        except Exception as exc:  # noqa: BLE001 - 差异经三元组比对呈现
            kernel_errors.append(type(exc).__name__)
    ker_doc = await kernel_db[ak.TICKETS_COLLECTION].find_one(
        {"source_id": case["action_id"]}
    )

    legacy_triple = [
        str(leg_doc.get("status", "")),
        str(leg_doc.get("risk_level", "")),
        str(leg_doc.get("reason", "")),
    ]
    kernel_triple = [
        str(ker_doc.get("state", "")),
        str(ker_doc.get("risk_level", "")),
        str(ker_doc.get("reason", "")),
    ]
    fields = ("decision", "tier", "reason")
    mismatch = [f for f, i in zip(fields, range(3))
                if legacy_triple[i] != kernel_triple[i]]
    return {
        "case": case["action_id"],
        "legacy": legacy_triple,
        "kernel": kernel_triple,
        "mismatch_fields": mismatch,
        "kernel_errors": kernel_errors,
    }


async def run_reconciliation(cases: list[dict]) -> dict:
    modules = load_modules()
    results = [await replay_case(case, modules) for case in cases]
    diffs = [r for r in results if r["mismatch_fields"]]
    return {
        "total": len(results),
        "diff_count": len(diffs),
        "results": results,
        "diffs": diffs,
    }


# 内置冒烟样例：四类终态 + tier/reason 透传，预期零差异。
SMOKE_CASES = [
    {
        "action_id": "smoke-approved", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "exec", "risk_level": "R2",
        "reason": "manual review passed", "ttl_minutes": 5,
        "decisions": [{"approved": True, "actor": "ap-1"}],
    },
    {
        "action_id": "smoke-denied", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "fs.write", "risk_level": "R3",
        "reason": "policy violation", "ttl_minutes": 5,
        "decisions": [{"approved": False, "actor": "ap-1"}],
    },
    {
        "action_id": "smoke-pending", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "net.post", "risk_level": "R1",
        "reason": "", "ttl_minutes": 5, "decisions": [],
    },
    {
        # ttl=0：决策到达时两侧均已过期，fail-closed 判 expired。
        "action_id": "smoke-expired", "tenant_id": "t-1", "actor_id": "u-1",
        "approver_id": "ap-1", "tool": "exec", "risk_level": "R4",
        "reason": "red line", "ttl_minutes": 0,
        "decisions": [{"approved": True, "actor": "ap-1"}],
    },
]


# ── 061 US1：线上票据 → case 还原（--sample 运维抽样） ─────────────────
def case_from_legacy(doc: dict) -> dict:
    """把一条 ``gate_approvals`` 真实票据还原成可双跑重放的 case。

    还原规则（spec 061 US1）：
    * ``approver_id=""``：工具票据签发期审批人未知，走内核空审批人语义
      （跳过 R-5 精确匹配但拦申请人自批），与生产判权分支一致；
    * approvals[] 逐条还原为 approve 决策序列（含 required_approvals 保真）；
      approvals 缺失时回退 decided_by 单步；
    * denied → 单条 deny（decided_by）；consumed → approve 序列 + consume 步；
    * expired 或已逾期的 pending → ``ttl_minutes=0`` 探针：两侧各做一次
      决策触发 lazy-expiry，终态应同为 expired；
    * 在期 pending → 空决策序列。
    """
    from datetime import datetime, timezone as _tz

    now = datetime.now(tz=_tz.utc)
    status = str(doc.get("status") or "")
    expires_at = doc.get("expires_at")
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=_tz.utc)
    approvals = [
        str(a.get("decided_by") or "")
        for a in (doc.get("approvals") or [])
        if a.get("decided_by")
    ]
    decided_by = str(doc.get("decided_by") or "")
    if not approvals and decided_by:
        approvals = [decided_by]

    case = {
        "action_id": str(doc.get("action_id") or ""),
        "tenant_id": str(doc.get("tenant_id") or ""),
        "actor_id": str(doc.get("user_id") or ""),
        "approver_id": "",
        "tool": str(doc.get("tool") or ""),
        "risk_level": str(doc.get("risk_level") or ""),
        "reason": str(doc.get("reason") or ""),
        "required_approvals": int(doc.get("required_approvals") or 1),
        "ttl_minutes": 5,
        "decisions": [],
        "consume": status == "consumed",
        "consumer": str(doc.get("user_id") or ""),
    }
    if status in ("approved", "consumed"):
        case["decisions"] = [{"approved": True, "actor": a} for a in approvals]
    elif status == "denied":
        case["decisions"] = [
            {"approved": False, "actor": decided_by or (approvals[0] if approvals else "")}
        ]
    elif status == "expired" or (status == "pending" and expires_at and expires_at < now):
        case["ttl_minutes"] = 0
        case["consume"] = False
        case["decisions"] = [{"approved": True, "actor": "reconcile-expiry-probe"}]
    return case


LEDGER_PATH = REPO_ROOT / "deliverables" / "approval-kernel-reconciliation-log.jsonl"
REPORT_DIR = REPO_ROOT / "deliverables"


def append_ledger(path: Path, entry: dict) -> None:
    """轮次台账：一行一条 JSON（OQ4 的 3 日 × 3 轮零差异判定凭据）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")


async def fetch_sample_cases(collection_name: str, size: int) -> list[dict]:
    """从生产库读最近 ``size`` 条 gate_approvals 票据并还原为 case。"""
    if str(_ADMIN_API) not in sys.path:
        sys.path.insert(0, str(_ADMIN_API))
    from app.core.db import get_db

    db = get_db()
    docs = await (
        db[collection_name].find({}).sort("created_at", -1).limit(size).to_list(size)
    )
    return [case_from_legacy(doc) for doc in docs]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", help="JSON 文件：对账输入 case 数组")
    parser.add_argument(
        "--sample", type=int, metavar="N", default=0,
        help="运维抽样：从生产库 gate_approvals 读最近 N 条票据还原对账（需可连库）",
    )
    parser.add_argument(
        "--no-ledger", action="store_true",
        help="不写轮次台账（默认追加 deliverables/approval-kernel-reconciliation-log.jsonl）",
    )
    args = parser.parse_args()

    if args.sample:
        try:
            cases = asyncio.run(fetch_sample_cases("gate_approvals", args.sample))
        except Exception as exc:  # 连不上库 ≠ 判权差异：以独立退出码区分
            print(f"--sample 需要可访问的生产 MongoDB（本地 mongod / MONGO_URI）：{exc}",
                  file=sys.stderr)
            return 2
        mode = "sample"
    elif args.cases:
        cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
        mode = "cases"
    else:
        cases = SMOKE_CASES
        mode = "smoke"

    report = asyncio.run(run_reconciliation(cases))
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    print(
        f"reconciled {report['total']} case(s), "
        f"{report['diff_count']} diff(s)", file=sys.stderr,
    )
    exit_code = 1 if report["diff_count"] else 0

    if not args.no_ledger:
        from datetime import datetime as _dt

        ts = _dt.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        entry = {
            "ts": ts,
            "mode": mode,
            "sample_size": args.sample if mode == "sample" else 0,
            "total": report["total"],
            "diff_count": report["diff_count"],
            "exit_code": exit_code,
        }
        if mode == "sample" and report["diff_count"]:
            report_path = REPORT_DIR / f"approval-kernel-reconciliation-report-{ts}.json"
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
            entry["report_path"] = str(report_path.relative_to(REPO_ROOT))
        append_ledger(LEDGER_PATH, entry)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
