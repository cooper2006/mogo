"""第二十一轮审计修复回归测试：预览读取上限、限流 key 上限与查询边界。"""
from __future__ import annotations

import asyncio
from typing import get_type_hints
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.endpoints import chat_file_preview, documents, memory, projects
from app.common.dependency_guard import RateLimiter
from app.dsh_runtime.events.repository import KernelEventRepository
from app.dsh_runtime.model_gateway.service import MAX_MAX_TOKENS, ModelGatewayRequest


class _Storage:
    def __init__(self, *, backend: str, path=None, read=None):
        self.storage_backend = backend
        self._path = path
        self._read = read
        self.read_kwargs = None

    def local_file_path(self, object_path):
        return self._path

    def read_bytes(self, object_path, *, max_bytes=None):
        self.read_kwargs = {"object_path": object_path, "max_bytes": max_bytes}
        if self._read is not None:
            return self._read(object_path, max_bytes)
        return b"ok"


def test_text_preview_local_missing_file_returns_404(tmp_path, monkeypatch):
    storage = _Storage(backend="local", path=tmp_path / "missing.txt")
    monkeypatch.setattr(chat_file_preview, "ObjectStorageClient", lambda: storage)
    with pytest.raises(HTTPException) as caught:
        chat_file_preview._text_content("missing.txt", ".txt")
    assert caught.value.status_code == 404
    assert storage.read_kwargs is None  # 缺失文件必须在读取前拒绝


def test_text_preview_oss_oversized_read_returns_413(monkeypatch):
    def too_large(object_path, max_bytes):
        raise ValueError("object exceeds max_bytes")

    storage = _Storage(backend="oss", read=too_large)
    monkeypatch.setattr(chat_file_preview, "ObjectStorageClient", lambda: storage)
    with pytest.raises(HTTPException) as caught:
        chat_file_preview._text_content("big.txt", ".txt")
    assert caught.value.status_code == 413
    assert storage.read_kwargs["max_bytes"] == chat_file_preview._TEXT_PREVIEW_MAX_BYTES


def test_rate_limiter_evicts_oldest_idle_key():
    limiter = RateLimiter(max_keys=3)
    for index in range(3):
        limiter._refill(f"tenant-{index}")
    limiter._refill("tenant-3")
    assert len(limiter._tokens) == 3
    assert "tenant-0" not in limiter._tokens
    assert "tenant-3" in limiter._tokens


def _query_bound(func, param):
    hints = get_type_hints(func, include_extras=True)
    bounds = []
    for meta in getattr(hints[param], "__metadata__", ()):
        # Pydantic v2 把 Ge/Le 约束放在 FieldInfo.metadata 而非 .le 属性上。
        for constraint in getattr(meta, "metadata", ()):
            if hasattr(constraint, "le"):
                bounds.append(constraint.le)
    assert bounds, f"{param} has no upper bound"
    return bounds[0]


def test_member_candidates_page_bounded():
    assert _query_bound(projects.list_project_member_candidates, "page") == projects.MAX_MEMBER_CANDIDATE_PAGE


def test_memory_list_params_bounded():
    assert _query_bound(memory.list_memories, "page") == memory.MAX_MEMORY_PAGE
    assert _query_bound(memory.list_memories, "page_size") == memory.MAX_MEMORY_PAGE_SIZE
    assert _query_bound(memory.list_memories, "limit") == memory.MAX_MEMORY_PAGE_SIZE


def test_sign_request_expires_bounded():
    base = {"user_id": "u", "object_path": "p"}
    max_expires = documents.MAX_SIGN_EXPIRES_SECONDS
    assert documents.DocumentSignRequest(**base, expires=max_expires).expires == max_expires
    with pytest.raises(ValidationError):
        documents.DocumentSignRequest(**base, expires=max_expires + 1)
    with pytest.raises(ValidationError):
        documents.DocumentSignRequest(**base, expires=0)


def test_model_gateway_max_tokens_bounded():
    base = {"profileVersion": "v1", "modelInstanceId": "m", "provider": "p", "model": "g", "messages": []}
    assert ModelGatewayRequest(**base, maxTokens=MAX_MAX_TOKENS).maxTokens == MAX_MAX_TOKENS
    with pytest.raises(ValidationError):
        ModelGatewayRequest(**base, maxTokens=MAX_MAX_TOKENS + 1)


class _Cursor:
    def __init__(self):
        self.limit_value = "not-called"

    def sort(self, *args, **kwargs):
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def __aiter__(self):
        async def empty():
            if False:
                yield None

        return empty()


def test_list_for_message_applies_optional_limit():
    repo = KernelEventRepository.__new__(KernelEventRepository)
    projection = MagicMock()
    repo._projections = projection

    cursor = _Cursor()
    projection.find.return_value = cursor
    rows = asyncio.run(repo.list_for_message("m", tenant_id="t", user_id="u", limit=7))
    assert rows == []
    assert cursor.limit_value == 7

    projection.find.return_value = _Cursor()
    asyncio.run(repo.list_for_message("m", tenant_id="t", user_id="u"))
    assert projection.find.return_value.limit_value == "not-called"
