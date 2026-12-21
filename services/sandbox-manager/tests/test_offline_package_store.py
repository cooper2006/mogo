from pathlib import Path

import pytest

from app.offline_package_store import OfflinePackageStore
from app.offline_collections import record


def test_export_import_reuses_package_files(tmp_path: Path) -> None:
    source = OfflinePackageStore(tmp_path / "source")
    (source.root / "pip" / "example-1.0-py3-none-any.whl").write_bytes(b"wheel-data")
    (source.root / "npm" / "cache-entry").write_bytes(b"npm-data")
    source.set_offline(True)
    archive = tmp_path / "packages.zip"
    source.export_to(archive)

    target = OfflinePackageStore(tmp_path / "target")
    result = target.import_archive(archive)

    assert result["counts"]["pip"] == 1
    assert result["counts"]["npm"] == 1
    assert (target.root / "pip" / "example-1.0-py3-none-any.whl").read_bytes() == b"wheel-data"
    assert target.offline is False


def test_export_excludes_npm_debug_logs(tmp_path: Path) -> None:
    source = OfflinePackageStore(tmp_path / "source")
    (source.root / "pip" / "example.whl").write_bytes(b"wheel")
    logs = source.root / "npm" / "_logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "debug.log").write_text("npm error code UNABLE_TO_VERIFY_LEAF_SIGNATURE", encoding="utf-8")
    archive = tmp_path / "packages.zip"
    source.export_to(archive)
    import zipfile
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
    assert "pip/example.whl" in names
    assert not any("_logs" in name for name in names)


def test_import_rejects_modified_package(tmp_path: Path) -> None:
    source = OfflinePackageStore(tmp_path / "source")
    (source.root / "pip" / "example.whl").write_bytes(b"original")
    archive = tmp_path / "packages.zip"
    source.export_to(archive)
    import zipfile
    modified = tmp_path / "modified.zip"
    with zipfile.ZipFile(archive) as source_zip, zipfile.ZipFile(modified, "w") as target_zip:
        for item in source_zip.infolist():
            data = b"modified" if item.filename == "pip/example.whl" else source_zip.read(item.filename)
            target_zip.writestr(item.filename, data)

    target = OfflinePackageStore(tmp_path / "target")
    with pytest.raises(ValueError, match="checksum"):
        target.import_archive(modified)
    assert not (target.root / "pip" / "example.whl").exists()


def test_offline_mode_updates_plugin_package_manager_config(tmp_path: Path) -> None:
    store = OfflinePackageStore(tmp_path / "packages")
    assert "offline=false" in (store.root / ".npmrc").read_text()
    store.set_offline(True)
    config = (store.root / ".npmrc").read_text()
    assert "offline=true" in config
    assert "store-dir=/offline-packages/pnpm" in config


def test_export_selected_preparation_record(tmp_path: Path) -> None:
    source = OfflinePackageStore(tmp_path / "source")
    skill = tmp_path / "skill"
    skill.mkdir()
    (skill / "requirements.txt").write_text("example==1.0\n", encoding="utf-8")
    (source.root / "pip" / "example.whl").write_bytes(b"example")
    record_id = "a" * 32
    record(source.root, digest="b" * 64, record_id=record_id, source="global",
           base_image_id="sha256:test", skill_root=skill)
    (source.root / "pip" / "unrelated.whl").write_bytes(b"unrelated")
    archive = tmp_path / "selected.zip"
    source.export_to(archive, {record_id})

    target = OfflinePackageStore(tmp_path / "target")
    inventory = target.import_archive(archive)
    assert (target.root / "pip" / "example.whl").is_file()
    assert not (target.root / "pip" / "unrelated.whl").exists()
    assert inventory["collections"][0]["declared"]["pip"] == ["example==1.0"]


def test_empty_store_exports_without_image_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """062 SC-001: 空 store + 镜像不可查仍应导出成功，不因镜像校验失败。"""
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "missing-script:tag")
    monkeypatch.setenv("MOGO_SANDBOX_RUNTIME_IMAGE", "missing-runtime:tag")
    source = OfflinePackageStore(tmp_path / "source")
    archive = tmp_path / "empty.zip"
    source.export_to(archive)
    import json as _json
    import zipfile as _zipfile
    with _zipfile.ZipFile(archive) as zf:
        manifest = _json.loads(zf.read("manifest.json"))
    assert manifest["files"] == []
    assert "baseImageId" not in manifest
    assert "runtimeImageId" not in manifest


def test_export_with_skill_packages_requires_script_image(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """062 FR-001: 有 skill 包且配置了 script 镜像时，镜像不可查必须 fail-closed。"""
    monkeypatch.setenv("MOGO_SANDBOX_SCRIPT_IMAGE", "missing-script:tag")
    monkeypatch.delenv("MOGO_SANDBOX_RUNTIME_IMAGE", raising=False)

    class _FakeEngine:
        def image_id(self, name: str) -> str:
            return ""

        def close(self) -> None:
            return None

    import app.docker_engine as docker_engine
    monkeypatch.setattr(docker_engine, "DockerEngine", _FakeEngine)

    source = OfflinePackageStore(tmp_path / "source")
    (source.root / "pip" / "example.whl").write_bytes(b"wheel")
    with pytest.raises(ValueError, match="Sandbox base image is unavailable"):
        source.export_to(tmp_path / "out.zip")


def test_export_skill_packages_no_env_skips_image_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """无镜像环境变量时不校验（兼容既有测试与未配置环境）。"""
    monkeypatch.delenv("MOGO_SANDBOX_SCRIPT_IMAGE", raising=False)
    monkeypatch.delenv("MOGO_SANDBOX_RUNTIME_IMAGE", raising=False)
    source = OfflinePackageStore(tmp_path / "source")
    (source.root / "pip" / "example.whl").write_bytes(b"wheel")
    source.export_to(tmp_path / "out.zip")
    assert (tmp_path / "out.zip").is_file()


def test_import_rejects_oversized_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import zipfile
    from app import offline_package_store

    monkeypatch.setattr(offline_package_store, "MAX_MANIFEST_BYTES", 10)
    archive = tmp_path / "manifest.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("manifest.json", "x" * 100)
    target = OfflinePackageStore(tmp_path / "target")
    with pytest.raises(ValueError, match="manifest exceeds"):
        target.import_archive(archive)
