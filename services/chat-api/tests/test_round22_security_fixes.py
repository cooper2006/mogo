"""第22轮审计回归测试：无界批量输入上限与重放缓存硬上限。"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.api.endpoints import context_space
from app.api.endpoints.context_space import MAX_BATCH_URIS, ResolveRequest
from app.api.endpoints.tasks import MAX_RESUME_MESSAGES, TaskResumeRequest
from app.api.endpoints.user_questions import MAX_QUESTION_ANSWERS, QuestionReply
from app.api.endpoints.dsh_session_versioning import (
    MAX_ATTACHMENTS,
    MAX_CHANGED_REFS,
    MAX_CO_PRESENCE_SEQS,
    CoPresenceIn,
    CommitIn,
)
from app.im_gateway import webhook
from app.im_gateway.webhook import MAX_NONCE_ENTRIES, NonceCache


def test_resolve_request_uris_bounded() -> None:
    ResolveRequest(uris=["mogo://session/s1"] * MAX_BATCH_URIS)
    with pytest.raises(ValidationError):
        ResolveRequest(uris=["mogo://session/s1"] * (MAX_BATCH_URIS + 1))


def test_task_resume_messages_bounded() -> None:
    TaskResumeRequest(suspension_id="s1", messages=[{}] * MAX_RESUME_MESSAGES)
    with pytest.raises(ValidationError):
        TaskResumeRequest(suspension_id="s1", messages=[{}] * (MAX_RESUME_MESSAGES + 1))


def test_question_reply_answers_bounded() -> None:
    QuestionReply(answers=[{"id": "q1"}] * MAX_QUESTION_ANSWERS)
    with pytest.raises(ValidationError):
        QuestionReply(answers=[{"id": "q1"}] * (MAX_QUESTION_ANSWERS + 1))


def test_session_versioning_batch_fields_bounded() -> None:
    CommitIn(seq=1, changed_refs=["r"] * MAX_CHANGED_REFS)
    with pytest.raises(ValidationError):
        CommitIn(seq=1, changed_refs=["r"] * (MAX_CHANGED_REFS + 1))
    CommitIn(seq=1, attachments=[{}] * MAX_ATTACHMENTS)
    with pytest.raises(ValidationError):
        CommitIn(seq=1, attachments=[{}] * (MAX_ATTACHMENTS + 1))
    CoPresenceIn(user_id="u1", message_seqs=[1] * MAX_CO_PRESENCE_SEQS)
    with pytest.raises(ValidationError):
        CoPresenceIn(user_id="u1", message_seqs=[1] * (MAX_CO_PRESENCE_SEQS + 1))


def test_nonce_cache_hard_cap_evicts_oldest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webhook, "MAX_NONCE_ENTRIES", 4)
    cache = NonceCache()
    now = 1000
    for i in range(4):
        assert cache.check_and_store(f"n{i}", now=now) is True
    assert len(cache) == 4
    # 超过硬上限：淘汰最早写入的 n0，总数保持在上限内。
    assert cache.check_and_store("n4", now=now) is True
    assert len(cache) == 4
    assert cache.check_and_store("n0", now=now) is True  # n0 已被淘汰，不再视为重放
    assert cache.check_and_store("n4", now=now) is False  # 窗口内重复仍被拒绝
    assert MAX_NONCE_ENTRIES >= 4
