from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import time

import pytest
from fastapi import HTTPException

import app.connectors.webhook_handlers as webhook_handlers


class _Request:
    def __init__(self, body: bytes, query: dict[str, str], headers: dict[str, str] | None = None) -> None:
        self._body = body
        self.query_params = query
        self.headers = headers or {}

    async def body(self) -> bytes:
        return self._body


def _connector() -> dict:
    return {
        'provider': 'dingtalk',
        'config': {'client_id': 'cid', 'corp_id': 'corp', 'robot_code': 'rc'},
        'secrets': {'client_secret': 'csecret', 'verification_token': 'tok', 'encrypt_key': 'aes'},
        'bot': {'enabled': False},
    }


def _sign(secret: str, ts: str) -> str:
    string_to_sign = f'{ts}\n{secret}'.encode('utf-8')
    return base64.b64encode(hmac.new(secret.encode('utf-8'), string_to_sign, hashlib.sha256).digest()).decode('ascii')


def test_dingtalk_plaintext_requires_signature_and_fresh_timestamp(monkeypatch):
    async def _conn(_cid):
        return _connector()

    monkeypatch.setattr(webhook_handlers, 'get_enabled_connector', _conn)
    monkeypatch.setattr(webhook_handlers, 'decrypt_connector_secrets', lambda _c: {'client_secret': 'csecret', 'verification_token': 'tok', 'encrypt_key': 'aes'})
    body = json.dumps({'EventType': 'check_url'}).encode()
    ts = str(int(time.time()))
    bad = str(int(time.time()) - 4000)

    # Missing signature headers are rejected (no unsigned bypass).
    with pytest.raises(HTTPException) as e:
        asyncio.run(webhook_handlers.handle_dingtalk_webhook('cid', _Request(body, {})))
    assert e.value.status_code == 403

    # Stale timestamp is rejected even with a valid signature.
    stale_req = _Request(body, {}, {'timestamp': bad, 'sign': _sign('csecret', bad)})
    with pytest.raises(HTTPException) as e:
        asyncio.run(webhook_handlers.handle_dingtalk_webhook('cid', stale_req))
    assert e.value.status_code == 403

    # Wrong signature is rejected.
    wrong_req = _Request(body, {}, {'timestamp': ts, 'sign': 'not-the-signature'})
    with pytest.raises(HTTPException) as e:
        asyncio.run(webhook_handlers.handle_dingtalk_webhook('cid', wrong_req))
    assert e.value.status_code == 403

    # A correctly signed, fresh request passes.
    ok_req = _Request(body, {}, {'timestamp': ts, 'sign': _sign('csecret', ts)})
    response = asyncio.run(webhook_handlers.handle_dingtalk_webhook('cid', ok_req))
    assert response.status_code == 200


def test_feishu_webhook_requires_signature_and_token(monkeypatch):
    import app.api.endpoints.sso_connectors as sso_mod

    async def _conn(_cid):
        return {'provider': 'feishu', 'config': {}, 'secrets': {}, 'bot': {'enabled': False}}

    monkeypatch.setattr(sso_mod, 'get_enabled_connector', _conn)
    monkeypatch.setattr(sso_mod, 'decrypt_connector_secrets', lambda _c: {'encrypt_key': 'k' * 32, 'verification_token': 'vt'})
    body = json.dumps({'type': 'event'}).encode()
    ts, nonce = '1700000000', 'n1'
    sig = hashlib.sha256((ts + nonce + 'k' * 32).encode() + body).hexdigest()
    headers = {'X-Lark-Request-Timestamp': ts, 'X-Lark-Request-Nonce': nonce, 'X-Lark-Signature': sig}

    with pytest.raises(HTTPException) as e:
        asyncio.run(sso_mod.feishu_webhook_callback('cid', _Request(body, {})))
    assert e.value.status_code == 403
    tampered = _Request(body + b' ', {}, headers)
    with pytest.raises(HTTPException) as e:
        asyncio.run(sso_mod.feishu_webhook_callback('cid', tampered))
    assert e.value.status_code == 403


def test_feishu_webhook_without_encrypt_key_requires_token(monkeypatch):
    import app.api.endpoints.sso_connectors as sso_mod

    async def _conn(_cid):
        return {'provider': 'feishu', 'config': {}, 'secrets': {}, 'bot': {'enabled': False}}

    monkeypatch.setattr(sso_mod, 'get_enabled_connector', _conn)
    monkeypatch.setattr(sso_mod, 'decrypt_connector_secrets', lambda _c: {})
    body = json.dumps({'type': 'event'}).encode()
    with pytest.raises(HTTPException) as e:
        asyncio.run(sso_mod.feishu_webhook_callback('cid', _Request(body, {})))
    assert e.value.status_code == 403


def test_dingtalk_encrypted_callback_rejects_expired_timestamp(monkeypatch):
    async def _conn(_cid):
        return _connector()

    monkeypatch.setattr(webhook_handlers, 'get_enabled_connector', _conn)
    monkeypatch.setattr(webhook_handlers, 'decrypt_connector_secrets', lambda _c: {'verification_token': 'tok', 'encrypt_key': 'aes'})
    body = json.dumps({'encrypt': 'x'}).encode()
    stale = str(int(time.time()) - 4000)
    req = _Request(body, {'signature': 'sig', 'timestamp': stale, 'nonce': 'n'})
    with pytest.raises(HTTPException) as e:
        asyncio.run(webhook_handlers.handle_dingtalk_webhook('cid', req))
    assert e.value.status_code == 403
    assert 'expired' in e.value.detail
