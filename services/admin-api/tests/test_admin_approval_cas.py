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
                if not any(_CasCollection._matches(doc, sub) for sub in value):
                    return False
            elif isinstance(value, dict) and "$exists" in value:
                if bool(value["$exists"]) != (key in doc):
                    return False
            elif doc.get(key) != value:
                return False
        return True


class _Result:
    def __init__(self, modified_count):
        self.modified_count = modified_count


class _YieldingCollection(_CasCollection):
    """在每个 find_one/update_one 前让出一次事件循环以制造确定性交错。"""

    async def find_one(self, query):
        await asyncio.sleep(0)
        return await super().find_one(query)

    async def update_one(self, query, update):
        await asyncio.sleep(0)
        return await super().update_one(query, update)


def _registry(collection):
    layer = ApprovalRegistry.__new__(ApprovalRegistry)
    layer._db = type("_DB", (), {"__getitem__": staticmethod(lambda s: collection)})()
    return layer


def _doc(required=1):
    return {"_id": "t1", "action_id": "a", "token_hash": _token_hash("t"),
            "status": "pending", "required_approvals": required, "approvals": [],
            "expires_at": utc_now() + timedelta(hours=1)}


def test_concurrent_deny_then_approve_does_not_resurrect():
    async def run():
        collection = _YieldingCollection(_doc())
        layer = _registry(collection)
        results = await asyncio.gather(
            layer.decide(action_id="a", token="t", approved=False, actor="d1"),
            layer.decide(action_id="a", token="t", approved=True, actor="a1"),
        )
        assert sum(results) == 1  # 仅先落库者成功
        assert collection.docs[0]["status"] == "denied"
        assert collection.docs[0]["approvals"] == []
    asyncio.run(run())


def test_double_vote_same_actor_rejected():
    async def run():
        layer = _registry(_CasCollection(_doc()))
        assert await layer.decide(action_id="a", token="t", approved=True, actor="x") is True
        assert await layer.decide(action_id="a", token="t", approved=True, actor="x") is False
    asyncio.run(run())


def test_three_concurrent_approvals_required_three_all_succeed():
    async def run():
        collection = _YieldingCollection(_doc(required=3))
        layer = _registry(collection)
        results = await asyncio.gather(*(
            layer.decide(action_id="a", token="t", approved=True, actor=f"a{i}")
            for i in range(3)
        ))
        assert results == [True, True, True]
        assert collection.docs[0]["status"] == "approved"
        assert {v["decided_by"] for v in collection.docs[0]["approvals"]} == {"a0", "a1", "a2"}
    asyncio.run(run())
