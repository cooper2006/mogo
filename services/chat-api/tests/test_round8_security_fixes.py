from __future__ import annotations

import asyncio
import io
import os
import tempfile
from contextlib import asynccontextmanager

import pytest

from app.services.personal_knowledge import lifecycle_client as lifecycle_module
from app.tools import pdf
from app.utils import oss_uploader, playwright_safety


def test_playwright_guard_blocks_private_and_allows_public(monkeypatch):
    actions = []

    class _Request:
        def __init__(self, url):
            self.url = url

    class _Route:
        def __init__(self, url):
            self.request = _Request(url)

        async def continue_(self):
            actions.append(("continue", self.request.url))

        async def abort(self):
            actions.append(("abort", self.request.url))

    class _Page:
        def __init__(self):
            self.handler = None

        async def route(self, pattern, handler):
            self.handler = handler

    async def fake_public(host, port):
        return host == "example.com"

    monkeypatch.setattr(playwright_safety, "_public_host", fake_public)
    page = _Page()

    async def run():
        await playwright_safety.install_route_guard(page)
        for url in (
            "data:image/png;base64,AAAA",
            "file:///etc/passwd",
            "http://127.0.0.1:8000/internal",
            "https://example.com/image.png",
        ):
            await page.handler(_Route(url))

    asyncio.run(run())
    assert actions == [
        ("continue", "data:image/png;base64,AAAA"),
        ("abort", "file:///etc/passwd"),
        ("abort", "http://127.0.0.1:8000/internal"),
        ("continue", "https://example.com/image.png"),
    ]


def test_public_ip_predicate_rejects_special_addresses():
    assert not playwright_safety.is_public_ip("127.0.0.1")
    assert not playwright_safety.is_public_ip("169.254.169.254")
    assert not playwright_safety.is_public_ip("64:ff9b::7f00:1")
    assert not playwright_safety.is_public_ip("224.0.0.1")
    assert playwright_safety.is_public_ip("93.184.216.34")


def test_render_pdf_from_markdown_removes_temp_pdf(monkeypatch):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(b"pdf-bytes")
    tmp.close()
    path = tmp.name
    uploaded = {}

    async def fake_render_assets(markdown, user_id):
        return markdown

    async def fake_generate(markdown, filename):
        return path

    class _Uploader:
        def upload_bytes(self, content, user_id, filename, content_type=None):
            uploaded["content"] = content
            uploaded["content_type"] = content_type
            return "https://example.com/report.pdf"

    monkeypatch.setattr(pdf, "render_markdown_assets", fake_render_assets)
    monkeypatch.setattr(pdf, "generate_pdf_file", fake_generate)
    monkeypatch.setattr(oss_uploader, "AliyunOSSUploader", _Uploader)

    result = asyncio.run(pdf.render_pdf_from_markdown("hello", "u1", "report.pdf"))
    assert result == "https://example.com/report.pdf"
    assert uploaded == {"content": b"pdf-bytes", "content_type": "application/pdf"}
    assert not os.path.exists(path)


def test_object_storage_read_bytes_enforces_limit(tmp_path):
    target = tmp_path / "obj.bin"
    target.write_bytes(b"12345")
    client = oss_uploader.ObjectStorageClient.__new__(oss_uploader.ObjectStorageClient)
    client.storage_backend = "local"
    client._local_file_path = lambda _path: target
    with pytest.raises(ValueError):
        client.read_bytes("obj.bin", max_bytes=4)
    assert client.read_bytes("obj.bin", max_bytes=5) == b"12345"


def test_knowledge_upload_client_has_bounded_timeout(monkeypatch):
    captured = {}

    class _Response:
        status_code = 200

        async def aiter_bytes(self):
            yield b'{"data": {"ok": true}}'

    class _Client:
        def __init__(self, timeout=None):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        @asynccontextmanager
        async def stream(self, *args, **kwargs):
            yield _Response()

    class _File:
        filename = "doc.txt"
        content_type = "text/plain"
        file = io.BytesIO(b"hello")

    monkeypatch.setattr(lifecycle_module.httpx, "AsyncClient", _Client)
    result = asyncio.run(lifecycle_module.KnowledgeLifecycleClient().upload(
        tenant_id="t", owner_user_id="u", resource_id="r", file=_File(),
        name="doc", description="", tags=[],
    ))
    assert result == {"ok": True}
    assert captured["timeout"] is not None
    assert captured["timeout"].read == 300.0
