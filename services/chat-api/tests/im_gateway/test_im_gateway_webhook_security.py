"""Round 7: IM webhook binds only within the authenticated tenant and owned session."""

from __future__ import annotations

import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints import im_gateway
from app.im_gateway.webhook import sign_payload


class _FakeBindings:
    def __init__(self) -> None:
        self.bound: list[dict] = []

    async def is_channel_enabled(self, channel: str, *, tenant_id: str) -> bool:
        return True

    async def bind(self, **kwargs) -> None:
        self.bound.append(kwargs)


class _FakeNonceCache:
    def check_and_store(self, nonce: str) -> bool:
        return True


def _client(monkeypatch, *, owned: bool) -> tuple[TestClient, _FakeBindings]:
    app = FastAPI()
    app.include_router(im_gateway.router)
    bindings = _FakeBindings()

    async def _resolve(authorization: str):
        return {"user": {"_id": "u1"}, "tenant_id": "tenant-a"}

    async def _owned(tenant_id: str, user_id: str, session_id: str) -> bool:
        return owned and tenant_id == "tenant-a" and user_id == "u1"

    async def _channel_enabled(channel: str, *, tenant_id: str) -> bool:
        assert tenant_id == "tenant-a"
        return True

    bindings.is_channel_enabled = _channel_enabled  # type: ignore[method-assign]
    monkeypatch.setattr("app.api.endpoints.auth._resolve_session_user", _resolve)
    monkeypatch.setattr(im_gateway, "_bindings", bindings)
    monkeypatch.setattr(im_gateway, "_nonce_cache", _FakeNonceCache())
    monkeypatch.setattr(im_gateway, "_session_owned_by", _owned)
    monkeypatch.setattr(im_gateway, "_router", im_gateway.ChannelRouter())
    settings = im_gateway_router_settings()
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    return TestClient(app), bindings


def im_gateway_router_settings():
    class _Settings:
        IM_WEBHOOK_SECRET = "test-secret"

    return _Settings()


def _post(client: TestClient, session_id: str):
    body = json.dumps(
        {
            "event": {
                "message": {"chat_id": "oc_1", "chat_type": "p2p", "content": '{"text": "hi"}'},
                "sender": {"sender_id": {"open_id": "ou_1"}},
            },
            "session_id": session_id,
            "sender_id": "ou_1",
        }
    ).encode()
    timestamp = int(time.time())
    nonce = "n-1"
    signature = sign_payload(secret="test-secret", body=body, nonce=nonce, timestamp=timestamp)
    return client.post(
        "/internal/im/webhook/feishu",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-IM-Timestamp": str(timestamp),
            "X-IM-Nonce": nonce,
            "X-IM-Signature": signature,
            "X-IM-Tenant": "tenant-other",
            "Authorization": "Bearer token",
        },
    )


def test_webhook_uses_authenticated_tenant_not_header(monkeypatch) -> None:
    client, bindings = _client(monkeypatch, owned=True)
    session_id = "a" * 32
    r = _post(client, session_id)
    assert r.status_code == 200
    assert len(bindings.bound) == 1
    assert bindings.bound[0]["tenant_id"] == "tenant-a"


def test_webhook_rejects_unowned_session(monkeypatch) -> None:
    client, bindings = _client(monkeypatch, owned=False)
    r = _post(client, "b" * 32)
    assert r.status_code == 403
    assert r.json()["detail"] == "session_not_owned"
    assert bindings.bound == []


@pytest.mark.asyncio
async def test_session_owned_by_checks_owner_then_participant(monkeypatch) -> None:
    from app.core import db as db_module

    class _Coll:
        def __init__(self, doc) -> None:
            self.doc = doc

        async def find_one(self, query, *args, **kwargs):
            if self.doc is None:
                return None
            if all(query.get(k) == v for k, v in self.doc.items()):
                return self.doc
            return None

    owner_doc = {"_id": "a" * 32, "user_id": "u1", "tenant_id": "t1"}
    participant_doc = {"conversation_id": "a" * 32, "user_id": "u2", "tenant_id": "t1", "removed_at": None}

    class _FakeDb:
        def __init__(self, owner, participant):
            self._owner = _Coll(owner)
            self._participant = _Coll(participant)

        def __getitem__(self, name):
            return self._owner if name == "chat_sessions" else self._participant

    async def _get_db(value):
        return value

    monkeypatch.setattr(db_module, "get_db", lambda: db._db)
    db = _FakeDb(owner_doc, participant_doc)
    db._db = db
    assert await im_gateway._session_owned_by("t1", "u1", "a" * 32) is True
    assert await im_gateway._session_owned_by("t1", "u2", "a" * 32) is True
    assert await im_gateway._session_owned_by("t1", "u3", "a" * 32) is False
    assert await im_gateway._session_owned_by("t1", "u1", "not-a-session") is False
