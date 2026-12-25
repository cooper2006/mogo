import json

from app.api.endpoints import desktop_release as desktop_release_module
from app.api.endpoints.desktop_release import desktop_release


def _clear_release_env(monkeypatch):
    for name in (
        "MOGO_SOURCE_REVISION",
        "MOGO_SOURCE_VERSION",
        "MOGO_DEPLOYMENT_STATUS_URL",
        "MOGO_SANDBOX_MANAGER_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)


def test_desktop_release_uses_build_identity(monkeypatch):
    _clear_release_env(monkeypatch)
    monkeypatch.setenv("MOGO_SOURCE_REVISION", "revision-a")
    monkeypatch.setenv("MOGO_SOURCE_VERSION", "v2.1.0")
    assert desktop_release() == {"source_revision": "revision-a", "source_version": "v2.1.0"}


def test_desktop_release_reads_deployed_code_version(monkeypatch):
    _clear_release_env(monkeypatch)
    monkeypatch.setenv("MOGO_DEPLOYMENT_STATUS_URL", "http://deployment-observer:8400")
    monkeypatch.setenv("MOGO_SANDBOX_MANAGER_TOKEN", "token-a")
    payload = json.dumps(
        {"deployment": {"commit": "900d8dcc3334", "version": "900d8dcc"}},
    ).encode("utf-8")

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            return payload

    class _Opener:
        def open(self, request, timeout):
            assert request.full_url == "http://deployment-observer:8400/status"
            assert request.get_header("Authorization") == "Bearer token-a"
            return _Response()

    monkeypatch.setattr(
        desktop_release_module.urllib.request,
        "build_opener",
        lambda *_args: _Opener(),
    )

    assert desktop_release() == {"source_revision": "900d8dcc3334", "source_version": ""}
