from pathlib import Path

import pytest

from app.dsh_runtime.profile.runtime_file_owner import ensure_owned_directory, runtime_owner


def test_runtime_owner_reads_storage_directory_ids(tmp_path: Path) -> None:
    info = tmp_path.stat()
    assert runtime_owner(tmp_path) == (info.st_uid, info.st_gid)


def test_ensure_owned_directory_creates_nested_directories_with_owner(tmp_path: Path) -> None:
    boundary = tmp_path / "root"
    boundary.mkdir()
    owner = runtime_owner(tmp_path)
    target = boundary / "a" / "b"
    ensure_owned_directory(target, boundary=boundary, owner=owner)
    assert target.is_dir()
    info = target.stat()
    assert (info.st_uid, info.st_gid) == owner


def test_ensure_owned_directory_rejects_paths_outside_boundary(tmp_path: Path) -> None:
    boundary = tmp_path / "root"
    boundary.mkdir()
    outside = tmp_path / "outside"
    with pytest.raises(ValueError, match="outside its storage boundary"):
        ensure_owned_directory(outside, boundary=boundary, owner=runtime_owner(tmp_path))


def test_ensure_owned_directory_rejects_symlink_inside_boundary(tmp_path: Path) -> None:
    boundary = tmp_path / "root"
    boundary.mkdir()
    real = tmp_path / "real"
    real.mkdir()
    link = boundary / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="not a directory"):
        ensure_owned_directory(link, boundary=boundary, owner=runtime_owner(tmp_path))
