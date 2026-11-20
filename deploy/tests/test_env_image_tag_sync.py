"""`.env` 镜像 tag 与运行栈/Git HEAD 的对齐工具（2026-11-20）。

背景：`./mogo up` 用 **git HEAD 短哈希**派生镜像 tag（不读 `.env`），而 `.env` 里的
11 个 `MOGO_*_IMAGE` 只在「直接 `docker compose`」「drift/verify 比对」时才被读。
两边不手动对齐就会脏成「.env 指向本地不存在的 tag」—— 2026-11-20 实测：
`.env` 是 `d40a5f93`、运行栈是 `999527c2`，且 `user-web:d40a5f93` 本地根本不存在。

本测试锁住 `scripts/sync_env_image_tags.sh` 的行为：
1. 只改 11 个 `MOGO_*_IMAGE` 行，其它内容（注释、`MOGO_*_IMAGE=registry/svc:<非8位hex>`、
   单体镜像如 `mongo:6.0.20`）保持原样；
2. `--check` 在一致时 exit 0、不一致时 exit 1 并给出修正命令；
3. 幂等：重复执行不再产生改动。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "sync_env_image_tags.sh"

SAMPLE = """\
MOGO_PORT=3000
MOGO_IMAGE_REGISTRY=127.0.0.1:8080/movo
MOGO_VERSION=latest
MOGO_CHAT_API_IMAGE=127.0.0.1:8080/movo/chat-api:aaaaaaaa
MOGO_ADMIN_API_IMAGE=127.0.0.1:8080/movo/admin-api:aaaaaaaa
MOGO_MONGO_IMAGE=127.0.0.1:8080/movo/movo-mongo:6.0.20
# 注释行要保留
"""


def _run(env_file: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, MOGO_ENV_FILE=str(env_file))
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env)


def test_rewrites_only_app_image_tags(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(SAMPLE, encoding="utf-8")

    proc = _run(env_file, "bbbbbbbb")
    assert proc.returncode == 0, proc.stderr
    out = env_file.read_text(encoding="utf-8")

    assert "chat-api:bbbbbbbb" in out
    assert "admin-api:bbbbbbbb" in out
    # 非 8 位 hex 的 tag、非镜像变量、注释都不动
    assert "movo-mongo:6.0.20" in out
    assert "MOGO_VERSION=latest" in out
    assert "# 注释行要保留" in out


def test_check_reports_mismatch_and_passes_when_aligned(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(SAMPLE, encoding="utf-8")

    bad = _run(env_file, "--check", "cccccccc")
    assert bad.returncode == 1
    assert "不一致" in bad.stderr

    _run(env_file, "cccccccc")
    ok = _run(env_file, "--check", "cccccccc")
    assert ok.returncode == 0
    assert "✅" in ok.stdout


def test_idempotent(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(SAMPLE, encoding="utf-8")
    _run(env_file, "dddddddd")
    first = env_file.read_text(encoding="utf-8")
    second_proc = _run(env_file, "dddddddd")
    assert second_proc.returncode == 0
    assert "无需改动" in second_proc.stdout
    assert env_file.read_text(encoding="utf-8") == first


def test_dry_run_like_check_never_writes(tmp_path: Path) -> None:
    """--check 不能改文件（防止「检查即修复」把差异掩盖掉）。"""
    env_file = tmp_path / ".env"
    env_file.write_text(SAMPLE, encoding="utf-8")
    before = env_file.read_text(encoding="utf-8")
    _run(env_file, "--check", "eeeeeeee")
    assert env_file.read_text(encoding="utf-8") == before
