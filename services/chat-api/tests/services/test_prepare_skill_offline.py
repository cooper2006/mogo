"""062: prepare_skill shared package-volume (offline-collection bypass) contract tests.

History: the 11-05 design was a MOGO_OFFLINE_ONLY hard-offline interface
(--no-index/--offline/--no-download); the 062 batch (1e5ac454 / e7fc9b83,
11-17~18) replaced it with online install + cache-to-volume bypass, but the
tests were never synced. Rewritten to the current contract during the
2026-11-19 standard-depth full QA audit.

Current contract covered:
* pip keeps the default cache (no --no-cache-dir); wheels land on the volume
  via PIP_CACHE_DIR;
* npm ci --omit=dev requires package-lock.json;
* apt points .deb cache into apt-archives on the volume via command-line -o,
  with --no-install-recommends;
* when the volume is unwritable ensure_cache_dirs returns False and apt runs
  without -o: offline collection is a bypass and must never block install.
"""

from pathlib import Path
from types import SimpleNamespace

import importlib.util


SCRIPT = Path(__file__).parents[2] / "sandbox_script" / "prepare_skill.py"
spec = importlib.util.spec_from_file_location("prepare_skill", SCRIPT)
prepare_skill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare_skill)


def _fake_run(calls: list):
    def execute(args, **kwargs):
        calls.append(tuple(args))
        return SimpleNamespace(returncode=0)
    return execute


def test_pip_install_keeps_default_cache_for_volume(monkeypatch, tmp_path: Path) -> None:
    """062: no --no-cache-dir anymore; wheel/sdist cache persists on the volume."""
    source = tmp_path / "skill"
    source.mkdir()
    (source / "requirements.txt").write_text("example==1.0\n", encoding="utf-8")
    monkeypatch.setattr(prepare_skill, "SOURCE", source)
    monkeypatch.setattr(prepare_skill, "BUILD", tmp_path / "build")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(tmp_path / "vol"))
    calls: list = []
    monkeypatch.setattr(prepare_skill.subprocess, "run", _fake_run(calls))

    prepare_skill.main()

    assert len(calls) == 1
    assert "--no-cache-dir" not in calls[0]
    assert "-r" in calls[0]


def test_npm_ci_requires_lockfile_and_shared_prefix(monkeypatch, tmp_path: Path) -> None:
    """062: npm ci --omit=dev; package.json without a lockfile fails fast."""
    source = tmp_path / "skill"
    source.mkdir()
    (source / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(prepare_skill, "SOURCE", source)
    monkeypatch.setattr(prepare_skill, "BUILD", tmp_path / "build")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(tmp_path / "vol"))
    calls: list = []
    monkeypatch.setattr(prepare_skill.subprocess, "run", _fake_run(calls))

    try:
        prepare_skill.main()
        raise AssertionError("package.json without package-lock.json must fail fast")
    except ValueError as exc:
        assert "package-lock.json" in str(exc)

    (source / "package-lock.json").write_text("{}", encoding="utf-8")
    # The failed fast-path left BUILD behind; the real prepare container is
    # disposable, so the test must recreate a clean build dir like a fresh one.
    import shutil as _sh
    _sh.rmtree(tmp_path / "build", ignore_errors=True)
    prepare_skill.main()
    assert len(calls) == 1
    assert calls[0][:3] == ("npm", "ci", "--omit=dev")
    assert str(tmp_path / "build") in calls[0]


def test_apt_install_uses_volume_archives_and_no_recommends(monkeypatch, tmp_path: Path) -> None:
    """062: apt .deb cache goes to the volume via -o; recommends stay off."""
    source = tmp_path / "skill"
    source.mkdir()
    (source / "apt-packages.txt").write_text("curl\n", encoding="utf-8")
    monkeypatch.setattr(prepare_skill, "SOURCE", source)
    monkeypatch.setattr(prepare_skill, "BUILD", tmp_path / "build")
    vol = tmp_path / "vol"
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(vol))
    calls: list = []
    monkeypatch.setattr(prepare_skill.subprocess, "run", _fake_run(calls))

    prepare_skill.main()

    assert len(calls) == 2
    archives_opt = "Dir::Cache::archives=" + str(vol / "apt-archives")
    assert calls[0][:2] == ("apt-get", "-o") and calls[0][2] == archives_opt
    assert "update" in calls[0]
    assert calls[1][:2] == ("apt-get", "-o") and calls[1][2] == archives_opt
    assert "--no-install-recommends" in calls[1]
    assert (vol / "apt-archives" / "partial").is_dir()


def test_apt_falls_back_when_volume_not_writable(monkeypatch, tmp_path: Path) -> None:
    """062: unwritable volume -> plain apt install; bypass never blocks deps."""
    source = tmp_path / "skill"
    source.mkdir()
    (source / "apt-packages.txt").write_text("curl\n", encoding="utf-8")
    monkeypatch.setattr(prepare_skill, "SOURCE", source)
    monkeypatch.setattr(prepare_skill, "BUILD", tmp_path / "build")
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(blocker / "vol"))
    calls: list = []
    monkeypatch.setattr(prepare_skill.subprocess, "run", _fake_run(calls))

    prepare_skill.main()

    assert len(calls) == 2
    assert "-o" not in calls[0] and "-o" not in calls[1]
    assert "--no-install-recommends" in calls[1]
