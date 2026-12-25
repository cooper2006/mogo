import io
import json
import os
import platform
import tarfile
from pathlib import Path

import httpx
import pytest

from app.image_archive import export_image, import_image


def _docker_tar(name: str, env: list | None = None) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        manifest = json.dumps([{"Config": "config.json", "RepoTags": [name], "Layers": []}]).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
        architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
        config = json.dumps({"architecture": architecture, "os": "linux", "Env": env or []}).encode()
        info = tarfile.TarInfo("config.json")
        info.size = len(config)
        archive.addfile(info, io.BytesIO(config))
    return output.getvalue()


class Engine:
    def __init__(self, tar: bytes) -> None:
        self.tar = tar
        self.loaded = False
        self.client = httpx.Client(transport=httpx.MockTransport(self._request), base_url="http://docker/v1.45")

    def image_id(self, name: str) -> str | None:
        return "sha256:example" if not self.loaded or name else None

    def request(self, method: str, path: str):
        return httpx.Response(200, json={"Config": {"Env": []}})

    def _request(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/get"):
            return httpx.Response(200, content=self.tar)
        if request.url.path.endswith("/images/load"):
            assert request.read() == self.tar
            self.loaded = True
            return httpx.Response(200, json={"status": "Loaded"})
        return httpx.Response(404)


def test_image_round_trip(monkeypatch, tmp_path: Path) -> None:
    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    engine = Engine(_docker_tar(name))
    archive = tmp_path / "image.zip"
    export_image(engine, name, archive)
    assert import_image(engine, archive) == {"image": name, "imageId": "sha256:example"}


def test_image_import_rejects_extra_tag(monkeypatch, tmp_path: Path) -> None:
    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    engine = Engine(_docker_tar("other:tag"))
    archive = tmp_path / "image.zip"
    export_image(engine, name, archive)
    with pytest.raises(ValueError, match="tags"):
        import_image(engine, archive)


def test_image_export_rejects_embedded_credentials(monkeypatch, tmp_path: Path) -> None:
    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    engine = Engine(_docker_tar(name))
    engine.request = lambda *_args: httpx.Response(200, json={"Config": {"Env": ["PLUGIN_API_KEY=secret"]}})
    with pytest.raises(ValueError, match="credentials"):
        export_image(engine, name, tmp_path / "image.zip")


def test_image_import_rejects_oversized_metadata(monkeypatch, tmp_path: Path) -> None:
    import zipfile
    from app import image_archive

    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    monkeypatch.setattr(image_archive, "MAX_METADATA_BYTES", 10)
    engine = Engine(_docker_tar(name))
    archive = tmp_path / "image.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("metadata.json", json.dumps({"image": name, "pad": "x" * 100}))
        bundle.writestr("image.tar", b"")
    with pytest.raises(ValueError, match="metadata"):
        import_image(engine, archive)


def _zip_with(name: str, image_id: str, tar: bytes, archive_path: Path) -> None:
    import zipfile

    metadata = {"version": 1, "image": name, "imageId": image_id, "architecture": platform.machine()}
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr("metadata.json", json.dumps(metadata, separators=(",", ":")))
        bundle.writestr("image.tar", tar)


def test_image_import_rejects_credential_env(monkeypatch, tmp_path: Path) -> None:
    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    engine = Engine(_docker_tar(name))
    archive = tmp_path / "image.zip"
    _zip_with(name, "sha256:example", _docker_tar(name, ["PLUGIN_API_KEY=secret"]), archive)
    with pytest.raises(ValueError, match="credentials"):
        import_image(engine, archive)


def test_image_import_rejects_replacing_existing_image(monkeypatch, tmp_path: Path) -> None:
    name = "movo-sandbox-script:test"
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", name)
    engine = Engine(_docker_tar(name))
    archive = tmp_path / "image.zip"
    _zip_with(name, "sha256:different", _docker_tar(name), archive)
    with pytest.raises(ValueError, match="replace"):
        import_image(engine, archive)
