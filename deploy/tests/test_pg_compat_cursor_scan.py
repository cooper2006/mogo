"""057 第二维度扫描器守卫：cursor 方法面缺口必须在 CI 前被拦住。

2026-11-20 线上故障：``PgCursor`` 缺 ``hint()`` → 会话列表 500。聚合阶段扫描器
（``check_pg_compat_pipeline_stages.py``）看不到方法面，所以新增
``scripts/check_pg_compat_cursor_methods.py``。本文件锁住它的行为，防止扫描器
「永远绿」：

1. 全仓扫描必须 exit 0（当前实现已全部登记）；
2. 构造未登记调用时必须 exit 1 且点名方法与行号；
3. 行内豁免 ``# pg-compat-exempt:`` 生效（业务自定义同名方法用）；
4. 能力清单从 ``pg_compat.py`` AST 读取，不得在扫描器里维护第二份常量。

运行::

    python -m pytest deploy/tests/test_pg_compat_cursor_scan.py -q
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "check_pg_compat_cursor_methods.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=180,
        cwd=str(REPO_ROOT),
    )


def _write_fixture(root: Path, name: str, body: str) -> None:
    target = root / "services" / "svc" / "app" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")


def test_script_exists() -> None:
    assert SCRIPT.is_file(), "缺少 scripts/check_pg_compat_cursor_methods.py"


def test_full_scan_is_green() -> None:
    proc = _run()
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "capability manifest" in proc.stdout


def test_detects_unregistered_cursor_method(tmp_path: Path) -> None:
    _write_fixture(
        tmp_path, "bad.py",
        "def f(cursor):\n    return cursor.no_cursor_timeout(True)\n",
    )
    proc = _run(str(tmp_path / "services"))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "no_cursor_timeout" in proc.stdout
    assert "Line 2" in proc.stdout


def test_registered_method_is_allowed(tmp_path: Path) -> None:
    _write_fixture(
        tmp_path, "ok.py",
        "def f(cursor):\n    return cursor.hint([('user_id', 1)])\n",
    )
    proc = _run(str(tmp_path / "services"))
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_inline_exemption_is_honoured(tmp_path: Path) -> None:
    _write_fixture(
        tmp_path, "exempt.py",
        "def f(service):\n"
        "    return service.collation(None)  # pg-compat-exempt: 业务方法同名\n",
    )
    proc = _run(str(tmp_path / "services"))
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_manifest_is_read_from_pg_compat_not_duplicated() -> None:
    """扫描器不得自带方法清单常量副本（漂移风险），必须从 pg_compat.py 读。"""
    source = SCRIPT.read_text(encoding="utf-8")
    assert "SUPPORTED_CURSOR_METHODS" in source
    assert "MANIFEST_SOURCE" in source
    # 不允许把清单内容写死在扫描器里
    assert not re.search(r"SUPPORTED_CURSOR_METHODS\s*=\s*\{", source), (
        "扫描器内不应再定义一份能力清单，应从 pg_compat.py AST 读取"
    )


def test_manifest_covers_hint_regression() -> None:
    """2026-11-20 回归锁：hint 必须仍在清单里，且扫描器识别为已登记。"""
    manifest = REPO_ROOT / "services" / "chat-api" / "app" / "core" / "pg_compat.py"
    text = manifest.read_text(encoding="utf-8")
    assert '"hint": "no-op' in text.replace("\n", " ") or '"hint"' in text
    assert 'CURSOR_METHOD_NOOP: frozenset[str] = frozenset({"hint"})' in text
