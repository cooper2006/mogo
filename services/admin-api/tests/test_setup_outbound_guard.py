import asyncio

import pytest

from app.services.external_search_provider import ExternalSearchConfigError
from app.services.outbound_url import OutboundURLBlocked, validate_public_http_url
from app.services.setup_external_search import test_setup_search


def test_validate_public_http_url_blocks_loopback_and_metadata():
    with pytest.raises(OutboundURLBlocked):
        validate_public_http_url("http://127.0.0.1:8000/v1")
    with pytest.raises(OutboundURLBlocked):
        validate_public_http_url("http://169.254.169.254/latest/meta-data")
    with pytest.raises(OutboundURLBlocked):
        validate_public_http_url("http://[::1]/v1")


def test_validate_public_http_url_allows_public_ip():
    assert validate_public_http_url("https://93.184.216.34/v1") == "https://93.184.216.34/v1"


def test_validate_public_http_url_dev_override(monkeypatch):
    monkeypatch.setenv("MOGO_ALLOW_PRIVATE_OUTBOUND", "1")
    assert validate_public_http_url("http://127.0.0.1:8000/v1") == "http://127.0.0.1:8000/v1"


def test_setup_search_test_rejects_private_endpoint(monkeypatch):
    async def _fail(*_args, **_kwargs):
        raise AssertionError("test_provider must not be called for a private endpoint")

    monkeypatch.setattr("app.services.setup_external_search.test_provider", _fail)
    with pytest.raises(ExternalSearchConfigError):
        asyncio.run(
            test_setup_search(
                {"provider": "claw_search", "endpoint": "http://127.0.0.1:9000/api/search", "query": "x"}
            )
        )
