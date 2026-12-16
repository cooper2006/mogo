from __future__ import annotations

from app.enterprise_capabilities.artifacts.references import safe_owner_prefix
from app.utils.oss_uploader import ObjectStorageClient


def test_refresh_markdown_urls_only_resigns_owner_prefix() -> None:
    storage = ObjectStorageClient.__new__(ObjectStorageClient)
    storage.storage_backend = "local"
    storage.file_public_base_url = "/askai-api"
    storage.file_public_path_prefix = "/askai-api/api/files"
    storage.sign_url = lambda object_path: f"/askai-api/api/files/{object_path}?expires=fresh"

    content = (
        "![mine](/askai-api/api/files/u1/a.png?expires=old) "
        "![theirs](/askai-api/api/files/u2/secret.png?expires=old)"
    )
    refreshed = storage.refresh_markdown_urls(content, allowed_prefix=safe_owner_prefix("u1"))
    assert "u1/a.png?expires=fresh" in refreshed
    assert "u2/secret.png?expires=old" in refreshed


def test_refresh_json_urls_only_resigns_owner_prefix() -> None:
    storage = ObjectStorageClient.__new__(ObjectStorageClient)
    storage.storage_backend = "local"
    storage.file_public_base_url = "/askai-api"
    storage.file_public_path_prefix = "/askai-api/api/files"
    storage.sign_url = lambda object_path: f"/askai-api/api/files/{object_path}?expires=fresh"

    payload = {"a": "/askai-api/api/files/u1/a.png?expires=old", "b": "/askai-api/api/files/u2/b.png?expires=old"}
    refreshed, count = storage.refresh_json_urls(payload, allowed_prefix=safe_owner_prefix("u1"))
    assert count == 1
    assert refreshed["a"].endswith("expires=fresh")
    assert refreshed["b"].endswith("expires=old")
