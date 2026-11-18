"""062 FR-003: Skill 准备缓存落卷（pip/npm/apt），不进镜像层。"""

from pathlib import Path
from types import SimpleNamespace

import importlib.util

SCRIPT = Path(__file__).parents[2] / "sandbox_script" / "prepare_skill.py"
spec = importlib.util.spec_from_file_location("prepare_skill_collect", SCRIPT)
prepare_skill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare_skill)


def _load_module(tmp_path: Path):
    spec = importlib.util.spec_from_file_location("prepare_skill_collect", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cache_dirs_created_on_volume(monkeypatch, tmp_path: Path) -> None:
    module = _load_module(tmp_path)
    root = tmp_path / "offline-packages"
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(root))
    assert module.ensure_cache_dirs(root) is True
    for name in ("pip", "npm", "apt-archives", "apt-lists"):
        assert (root / name).is_dir()


def test_ensure_cache_dirs_false_when_unwritable(monkeypatch, tmp_path: Path) -> None:
    module = _load_module(tmp_path)
    # 用一个普通文件当 root：在其下 mkdir 必然 OSError（NotADirectory），应被吞掉返回 False。
    blocked = tmp_path / "a-file"
    blocked.write_text("not a dir", encoding="utf-8")
    assert module.ensure_cache_dirs(blocked) is False


def test_pip_install_uses_volume_cache(monkeypatch, tmp_path: Path) -> None:
    module = _load_module(tmp_path)
    source = tmp_path / "skill"
    source.mkdir()
    (source / "requirements.txt").write_text("example==1.0\n", encoding="utf-8")
    root = tmp_path / "offline-packages"
    monkeypatch.setattr(module, "SOURCE", source)
    monkeypatch.setattr(module, "BUILD", tmp_path / "build")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(root))
    monkeypatch.setenv("PIP_CACHE_DIR", str(root / "pip"))
    calls = []
    monkeypatch.setattr(module.subprocess, "run", lambda args, **kw: calls.append(args) or SimpleNamespace(returncode=0))
    module.main()
    assert calls
    pip_call = calls[0]
    assert "--no-cache-dir" not in pip_call
    assert "pip" in pip_call


def test_apt_cache_options_point_to_volume(tmp_path: Path) -> None:
    module = _load_module(tmp_path)
    root = tmp_path / "offline-packages"
    options = module.apt_cache_options(root)
    assert options == ["-o", f"Dir::Cache::archives={root / 'apt-archives'}"]
    partial = root / "apt-archives" / "partial"
    assert partial.is_dir()
    # apt 以 _apt 用户下载进 partial，卷目录须可写（与 store 0o777 约定一致）。
    assert (partial.stat().st_mode & 0o777) == 0o777
    assert ((root / "apt-archives").stat().st_mode & 0o777) == 0o777


def test_apt_install_uses_volume_cache(monkeypatch, tmp_path: Path) -> None:
    module = _load_module(tmp_path)
    source = tmp_path / "skill"
    source.mkdir()
    (source / "apt-packages.txt").write_text("hello\n", encoding="utf-8")
    root = tmp_path / "offline-packages"
    monkeypatch.setattr(module, "SOURCE", source)
    monkeypatch.setattr(module, "BUILD", tmp_path / "build")
    monkeypatch.setenv("MOGO_OFFLINE_PACKAGE_ROOT", str(root))
    monkeypatch.delenv("MOGO_APT_MIRROR", raising=False)
    calls = []
    monkeypatch.setattr(module.subprocess, "run", lambda args, **kw: calls.append(args) or SimpleNamespace(returncode=0))
    module.main()
    apt_calls = [call for call in calls if call[0] == "apt-get"]
    assert len(apt_calls) == 2
    expected = f"Dir::Cache::archives={root / 'apt-archives'}"
    for call in apt_calls:
        assert "-o" in call and expected in call
