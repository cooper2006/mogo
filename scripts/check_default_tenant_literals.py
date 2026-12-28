#!/usr/bin/env python3
"""060 T008 (B5 / G4): bare ``"default"`` tenant-id literal guard.

宪章 III / 060 spec SC-4：chat-api 参与数据键/读路径的租户值必须经
``app.core.tenant.DEFAULT_TENANT_ID`` / ``resolve_tenant_id()`` 归一，裸
``"default"`` 字面量会绕过 strip/空值归一语义。

规则（仅扫 ``services/chat-api/app``）：
- 命中：同一行同时出现 ``"default"`` 字面量与 ``tenant_id`` / ``tenantId`` /
  ``x-im-tenant`` 关键字。
- 豁免：
  * 白名单文件 ``app/core/tenant.py``（常量定义本身）；
  * 行内含 ``DEFAULT_TENANT_ID`` 或 ``resolve_tenant_id``（已收敛写法）；
  * 纯注释行；
  * 行内注解 ``# default-tenant-exempt: <理由>``（非租户键误形，如
    project_id/scheme_key 恰与 tenant 同行出现时使用）。

Exit 0 = 无违规；1 = 有违规。输出 JSON 清单 + 人类摘要。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCAN_ROOT = REPO_ROOT / "services" / "chat-api" / "app"
WHITELIST_SUFFIXES = ("services/chat-api/app/core/tenant.py",)
TENANT_HINTS = ("tenant_id", "tenantId", "x-im-tenant")
EXEMPT_MARK = "default-tenant-exempt:"
CONVERGED_MARKS = ("DEFAULT_TENANT_ID", "resolve_tenant_id")


def scan() -> list[dict[str, object]]:
    violations: list[dict[str, object]] = []
    for path in sorted(SCAN_ROOT.rglob("*.py")):
        posix = path.as_posix()
        if any(posix.endswith(suffix) for suffix in WHITELIST_SUFFIXES):
            continue
        rel = posix
        try:
            rel = str(path.relative_to(REPO_ROOT))
        except ValueError:
            pass
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if '"default"' not in line and "'default'" not in line:
                continue
            if not any(hint in line for hint in TENANT_HINTS):
                continue
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            if any(mark in line for mark in CONVERGED_MARKS):
                continue
            if EXEMPT_MARK in line:
                continue
            violations.append({"file": rel, "line": lineno, "text": line.strip()})
    return violations


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    violations = scan()
    if as_json:
        print(json.dumps({"violations": violations}, ensure_ascii=False, indent=2))
    if violations:
        if not as_json:
            for hit in violations:
                print(f"{hit['file']}:{hit['line']}: {hit['text']}")
        print(f"FAIL: {len(violations)} bare \"default\" tenant literal(s) found; "
              "use DEFAULT_TENANT_ID / resolve_tenant_id() or add "
              f"# {EXEMPT_MARK} <理由> for non-tenant keys", file=sys.stderr)
        return 1
    if not as_json:
        print('OK: no bare "default" tenant literals.')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))