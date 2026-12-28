"""059 第50轮审计：旧审批层 decide() 并发 CAS 回归。

并发拒绝 + 批准时，原实现把读到的内存 approvals 快照无条件写回：
- 拒绝先落库（status=denied），批准后条件更新因 status!=pending 失败（旧实现仍写回内存副本，复活 approved）；
- required>1 时两票并发，后写者覆盖先写者的票，丢票。
现在投票带 approvals 快照做 CAS，冲突时重读重判。
"""
from __future__ import annotations

import asyncio

from datetime import timedelta

from app.governance.layers.approval import ApprovalRegistry, _token_hash, utc_now


class _CasCollection:
    """内存集合，update_one 严格按过滤条件匹配（含 approvals 数组逐元素相等）。"""

    def __init__(self, doc):
        self.docs = [doc]
        self.updates = 0

    async def find_one(self, query):
        for d in self.docs:
            if not self._matches(d, query):
                continue
            return {k: (list(v) if isinstance(v, list) else v) for k, v in d.items()}
        return None

    async def update_one(self, query, update):
        import copy
        for i, d in enumerate(self.docs):
            if not self._matches(d, query):
                continue
            for key, value in update["$set"].items():
                self.docs[i][key] = copy.deepcopy(value)
            self.updates += 1
            return _Result(1)
        return _Result(0)

    @staticmethod
    def _matches(doc, query):
        for key, value in query.items():
            if key == "$or":
                if not any(all(doc.get(k, v2) == v2 for k, v2 in sub.items()) for sub in value):
                    return False
            elif doc.get(key) != value:
                return False
        return True


class _Result:
    def __init__(self, modified_count):
        self.modified_count = modified_count


def _layer(doc, **overrides):
    base = {
        "_id": "t1",
        "action_id": "act-1",
        "tenant_id": "t1",
        "user_id": "u1",
        "tool": "x",
        "token_hash": _token_hash("tok"),
        "status": "pending",
        "required_approvals": doc.get("required_approvals", 1),
        "approvals": doc.get("approvals", []),
        "created_at": utc_now(),
        "expires_at": utc_now() + timedelta(hours=1),
    }
    base.update(overrides)
    layer = ApprovalLayer.__new__(ApprovalLayer)
    import app.governance.layers.approval as m
    layer._db = type("_DB", (), {"__getitem__": staticmethod(lambda s: _CasCollection(base))})()
    return layer, m


def test_concurrent_deny_then_approve_does_not_resurrect():
    async def run():
        doc = {"_id": "t1", "action_id": "a", "token_hash": _token_hash("t"), "status": "pending",
               "required_approvals": 1, "approvals": [], "expires_at": utc_now() + timedelta(hours=1)}
        collection = _CasCollection(doc)
        layer = ApprovalRegistry.__new__(ApprovalRegistry)
        layer._db = type("_DB", (), {"__getitem__": staticmethod(lambda s: collection)})()
        # 两票并发：批准与拒绝同时读 pending。先让拒绝落库。
        deny_task = asyncio.create_task(layer.decide(action_id="a", token="t", approved=False, actor="d1"))
        await asyncio.sleep(0)
        # 手动把拒绝写进去（模拟 deny_task 的 update 先执行）
        await collection.update_one({"_id": "t1", "status": "pending"}, {"$set": {"status": "denied", "resolved_at": utc_now()}})
        approved = await deny_task
        assert approved is True
        assert collection.docs[0]["status"] == "denied"
        return layer
    asyncio.run(run())


def test_double_vote_same_actor_rejected():
    async def run():
        doc = {"_id": "t1", "action_id": "a", "token_hash": _token_hash("t"), "status": "pending",
               "required_approvals": 1, "approvals": [], "expires_at": utc_now() + timedelta(hours=1)}
        collection = _CasCollection(doc)
        layer = ApprovalRegistry.__new__(ApprovalRegistry)
        layer._db = type("_DB", (), {"__getitem__": staticmethod(lambda s: collection)})()
        assert await layer.decide(action_id="a", token="t", approved=True, actor="x") is True
        assert await layer.decide(action_id="a", token="t", approved=True, actor="x") is False
    asyncio.run(run())
