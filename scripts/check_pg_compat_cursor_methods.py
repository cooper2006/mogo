#!/usr/bin/env python3
"""扫描 cursor 方法调用面，报告 pg_compat 未登记的方法（057 第二维度）。

背景（2026-11-20 线上故障）：`PgCursor` 缺 `hint()`，调用点拿到
`AttributeError: 'PgCursor' object has no attribute 'hint'`，会话列表接口 500。
聚合阶段清单（`check_pg_compat_pipeline_stages.py`）只覆盖管道，**看不到这类
方法面缺口**。本脚本补上第二维度：凡调用 cursor/collection 上的 Mongo 专有方法，
必须在 `pg_compat.py` 的 `SUPPORTED_CURSOR_METHODS`（等价实现 / 显式 no-op）
或 `UNSUPPORTED_CURSOR_METHODS`（显式 raise）中登记。

能力清单从 `services/chat-api/app/core/pg_compat.py` 用 AST 读取（不重复维护常量），
三份 vendored 副本按 057 约定同源，读其一即可。

用法：
    python3 scripts/check_pg_compat_cursor_methods.py              # 全量扫 services/
    python3 scripts/check_pg_compat_cursor_methods.py services/admin-api
    python3 scripts/check_pg_compat_cursor_methods.py --staged      # 只扫暂存的 .py

Exit code：0 = 全绿；1 = 有未登记方法调用；2 = 读取能力清单失败。
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

from _scan_common import iter_python_files, parse_scan_args

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_SOURCE = REPO_ROOT / "services" / "chat-api" / "app" / "core" / "pg_compat.py"

#: 需要纳入扫描的 Mongo 专有 cursor 方法名（未登记的即违规）。
#: 只收**cursor 专属**方法：`where` / `comment` 等与业务/三方库同名率过高
#: （实测 `certifi.where()`、`service.comment()` 均误报），不入集合。
WATCHED_METHODS = frozenset({
    "hint", "explain", "collation", "max_time_ms", "allow_disk_use",
    "batch_size", "cursor_type", "no_cursor_timeout", "add_option", "remove_option",
})

#: 定义处/自身实现不需要登记（本模块就是兼容层）
SKIP_FILES = frozenset({"pg_compat.py"})


def load_manifest() -> tuple[set[str], set[str]]:
    """从 pg_compat.py 读两份清单的键（AST，不执行模块）。"""
    if not MANIFEST_SOURCE.exists():
        raise SystemExit(f"[error] 找不到能力清单源文件: {MANIFEST_SOURCE}")
    tree = ast.parse(MANIFEST_SOURCE.read_text(encoding="utf-8"))
    supported: set[str] = set()
    unsupported: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign | ast.Assign):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [t.id for t in targets if isinstance(t, ast.Name)]
        value = node.value
        if not isinstance(value, ast.Dict):
            continue
        keys = {
            k.value for k in value.keys
            if isinstance(k, ast.Constant) and isinstance(k.value, str)
        }
        if "SUPPORTED_CURSOR_METHODS" in names:
            supported = keys
        elif "UNSUPPORTED_CURSOR_METHODS" in names:
            unsupported = keys
    if not supported:
        raise SystemExit(
            "[error] pg_compat.py 中未找到 SUPPORTED_CURSOR_METHODS（057 能力清单缺失）"
        )
    return supported, unsupported


def find_cursor_method_calls(
    root_dir: str, *, staged: bool = False, known: set[str] | None = None
) -> list[dict]:
    known = known if known is not None else set()
    call_re = re.compile(r"\.(" + "|".join(sorted(WATCHED_METHODS)) + r")\s*\(")
    violations: list[dict] = []

    for py_file in iter_python_files(root_dir, staged=staged):
        path = Path(py_file)
        if path.name in SKIP_FILES:
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, PermissionError):
            continue
        for lineno, line in enumerate(source.splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            for match in call_re.finditer(line):
                method = match.group(1)
                if method in known:
                    continue
                # 行内豁免：与 057/059 扫描器同一约定
                if "# pg-compat-exempt:" in line:
                    continue
                violations.append({
                    "file": py_file,
                    "line": lineno,
                    "method": method,
                    "context": line.strip()[:160],
                })
    return violations


def main() -> None:
    root_dir, staged = parse_scan_args(sys.argv[1:], default_root="services")
    supported, unsupported = load_manifest()
    known = supported | unsupported

    violations = find_cursor_method_calls(root_dir, staged=staged, known=known)

    if not violations:
        print(
            "✅ All cursor methods are registered in pg_compat capability manifest"
            f"（supported={len(supported)} / unsupported={len(unsupported)}）."
        )
        sys.exit(0)

    by_file: dict[str, list[dict]] = {}
    for v in violations:
        by_file.setdefault(v["file"], []).append(v)

    print(f"🚨 Found {len(violations)} unregistered cursor method call(s):")
    print("=" * 60)
    for file_path, items in sorted(by_file.items()):
        print(f"\nFile: {file_path}")
        for item in items:
            print(f"  Line {item['line']}: .{item['method']}(  —— 未在能力清单登记")
            print(f"       {item['context']}")
    print("=" * 60)
    print("JSON output for CI:")
    print(json.dumps({
        "total_violations": len(violations),
        "supported_cursor_methods": sorted(supported),
        "unsupported_cursor_methods": sorted(unsupported),
        "violations": [
            {
                "file": str(item["file"]),
                "line": item["line"],
                "method": item["method"],
                "context": item["context"],
            }
            for item in violations
        ],
    }, ensure_ascii=False, indent=2))
    print("=" * 60)
    print(
        "处置：在 pg_compat.py 的 SUPPORTED_CURSOR_METHODS（等价实现或显式 no-op）"
        "或 UNSUPPORTED_CURSOR_METHODS（显式 raise）中登记该方法；"
        "确属业务自定义同名方法时在行尾加 `# pg-compat-exempt: <理由>`。"
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
