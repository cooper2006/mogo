#!/usr/bin/env python3
"""Scan for fail-open anti-patterns across the codebase.

Pattern 1: except ... : return True (bare allow in exception handler)
Pattern 2: if db is None: return True / if row is None: return True
Pattern 3: default="allow" or effectiveDefault="allow"
Pattern 4: mode == "off" → allowed = True
Pattern 5: except ... : pass (silently swallow in a decision path) — 060 G6
Pattern 6: except ... : allowed = True; return allowed (variable-form allow)
           — 060 G6; only the literal ``return True`` was caught before.

Patterns 5/6 are scoped to governance/approval directories (060 OQ6=A):
the same shapes in ordinary infrastructure code are not reported, keeping
the gate signal-to-noise high.

行为：
- 用 ast 模块扫描 Python 源码（比正则更安全，不误报字符串字面量外的内容）
- 识别上述六种模式的变体
- 支持 # fail-open-exempt: <理由> 注释豁免
- 输出 JSON 清单 + 人类可读摘要
- Exit code 0 = 全绿，1 = 发现违规

用法：
    python3 scripts/check_fail_open_patterns.py            # 全量扫 services/
    python3 scripts/check_fail_open_patterns.py services/admin-api
    python3 scripts/check_fail_open_patterns.py --staged  # 只扫暂存的 .py（pre-commit）
"""

import ast
import json
import sys
from pathlib import Path

from _scan_common import iter_python_files, parse_scan_args


# 豁免注释标记（与 fail_open_guard.py 保持一致）
FAIL_OPEN_EXEMPT_COMMENT = "fail-open-exempt:"

# 060 G6 / OQ6=A / 061 A6：模式 5/6 仅在治理/审批/门禁相关目录树内启用，
# 其余目录不报，避免噪声。路径段（含文件名去 .py）命中任一即纳入：
# governance / dsh_runtime / turn_admission / skills / gatekeeper / hooks，
# 以及路径段包含 ``approval`` 的历史判据。
_GOVERNANCE_SCOPE_SEGMENTS = frozenset({
    "governance", "dsh_runtime", "turn_admission", "skills", "gatekeeper", "hooks",
})


def _in_governance_scope(py_file) -> bool:
    parts = [
        part[:-3] if part.endswith(".py") else part
        for part in (p.lower() for p in Path(str(py_file)).parts)
    ]
    if any(part in _GOVERNANCE_SCOPE_SEGMENTS for part in parts):
        return True
    return any("approval" in part for part in parts)


def _dotted_name(node: ast.AST | None) -> str | None:
    """Name / Attribute -> dotted key（``self.allowed`` 等属性型兜底也要识别）。"""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def _is_none_check(test: ast.AST, names: tuple[str, ...]) -> bool:
    """识别 `<db|connection|row> is None` 比较（含字面与变量封装形态）。"""
    return (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Is)
        and isinstance(test.left, ast.Name)
        and test.left.id in names
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value is None
    )


def _returns_true(body: list) -> bool:
    """if 体顶层是否直接 return True 或返回同体赋值为 True 的局部变量。"""
    assigned_true: set[str] = set()
    for stmt in body:
        if (
            isinstance(stmt, ast.Assign)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is True
        ):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    assigned_true.add(target.id)
        elif isinstance(stmt, ast.Return) and stmt.value is not None:
            if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                return True
            if isinstance(stmt.value, ast.Name) and stmt.value.id in assigned_true:
                return True
    return False


def is_exempt(node: ast.AST, source: str) -> bool:
    """检查节点是否被 ``# fail-open-exempt:`` 注释豁免。

    覆盖命中行本身（行内注释）与其上方 4 行（多行理由说明）。
    修正了原实现的 off-by-one：``lineno`` 是 1-based，而 ``lines[i]`` 是
    0-based，原实现 range 上界取 ``line_num`` 会把注释窗口整体偏移一行，
    导致紧邻节点上方的豁免注释识别不到。
    """
    lines = source.split("\n")
    line_num = getattr(node, "lineno", 1)
    for i in range(max(0, line_num - 5), min(line_num, len(lines))):
        if FAIL_OPEN_EXEMPT_COMMENT in lines[i]:
            return True
    return False


def find_fail_open_patterns(root_dir: str, *, staged: bool = False) -> list[dict]:
    """扫描 Python 文件中的 fail-open 模式（staged=True 只扫暂存文件）。"""
    violations = []

    for py_file in iter_python_files(root_dir, staged=staged):
        try:
            with open(py_file, "r", encoding="utf-8") as f:
                source = f.read()
        except (UnicodeDecodeError, PermissionError):
            continue

        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        governance_scope = _in_governance_scope(py_file)

        # 模式 5 / 6（060 G6）+ 模式 1-4
        for node in ast.walk(tree):
            # 模式 5 / 6：治理/审批目录内的 except 吞异常与变量型 allow 兜底。
            # 作用域限定见 _in_governance_scope（OQ6=A）。
            if isinstance(node, ast.ExceptHandler) and governance_scope:
                # A6：退出判据只看 except body 顶层，避免嵌套 if / 内层函数里的
                # return 把真正的吞异常路径误判为"已有决策"。
                top_level = list(node.body)

                def _is_decisive_exit(stmt: ast.stmt) -> bool:
                    if isinstance(stmt, ast.Raise):
                        return True
                    return (
                        isinstance(stmt, ast.Return)
                        and stmt.value is not None
                        and isinstance(stmt.value, ast.Constant)
                        and bool(stmt.value.value)
                    )

                has_exit = any(_is_decisive_exit(stmt) for stmt in top_level)
                has_pass = any(isinstance(stmt, ast.Pass) for stmt in top_level)
                has_return_none = any(
                    isinstance(stmt, ast.Return)
                    and (
                        stmt.value is None
                        or (isinstance(stmt.value, ast.Constant) and stmt.value.value is None)
                    )
                    for stmt in top_level
                )
                has_continue = any(isinstance(stmt, ast.Continue) for stmt in top_level)
                if not has_exit and not is_exempt(node, source):
                    if has_pass:
                        violations.append({
                            "file": str(py_file),
                            "line": node.lineno,
                            "pattern": "Pattern 5: except ... : pass",
                            "context": "exception swallowed without decision in a governance path",
                        })
                    if has_return_none:
                        violations.append({
                            "file": str(py_file),
                            "line": node.lineno,
                            "pattern": "Pattern 5: except ... : return None",
                            "context": "implicit allow via None return in a governance path",
                        })
                    if has_continue:
                        violations.append({
                            "file": str(py_file),
                            "line": node.lineno,
                            "pattern": "Pattern 5: except ... : continue",
                            "context": "exception swallowed by continue in a governance path",
                        })

                # A6：变量型 allow 除 Name 外也覆盖 Attribute（self.allowed 等）。
                inner = [st for stmt in node.body for st in ast.walk(stmt)]
                allowed_from_var = {
                    name
                    for st in inner
                    if isinstance(st, ast.Assign)
                    and isinstance(st.value, ast.Constant)
                    and st.value.value is True
                    for target in st.targets
                    if (name := _dotted_name(target)) is not None
                }
                returned = {
                    name
                    for st in inner
                    if isinstance(st, ast.Return)
                    and (name := _dotted_name(st.value)) is not None
                }
                if allowed_from_var & returned and not is_exempt(node, source):
                    violations.append({
                        "file": str(py_file),
                        "line": node.lineno,
                        "pattern": "Pattern 6: except ... : allowed = True; return allowed",
                        "context": "variable-form allow fallback in a governance path",
                    })

            # 模式 1: except ... : return True
            # 检查 except 捕获块
            if isinstance(node, ast.ExceptHandler):
                # 检查 return True
                if node.body:
                    for stmt in node.body:
                        if isinstance(stmt, ast.Return) and stmt.value is not None:
                            if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                                if not is_exempt(node, source):
                                    violations.append({
                                        "file": str(py_file),
                                        "line": node.lineno,
                                        "pattern": "Pattern 1: except ... : return True",
                                        "context": "except handler unconditionally allows",
                                    })

            # 模式 2: if db is None: return True / if row is None: return True
            # 同时识别同函数内把比较结果缓存到局部变量的封装形态，以及
            # `if <check>: allowed = True; return allowed` 的变量型放行。
            if isinstance(node, ast.If):
                names = ("db", "connection", "row")
                test = node.test
                wrapped = False
                for fn in ast.walk(tree):
                    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    if not (fn.lineno <= node.lineno <= getattr(fn, "end_lineno", fn.lineno)):
                        continue
                    for stmt in ast.walk(fn):
                        if (
                            isinstance(stmt, ast.Assign)
                            and isinstance(stmt.value, ast.Compare)
                            and _is_none_check(stmt.value, names)
                            and any(isinstance(t, ast.Name) and t.id == getattr(test, "id", None) for t in stmt.targets)
                        ):
                            wrapped = True
                            break
                    if wrapped:
                        break
                if (_is_none_check(test, names) or wrapped) and _returns_true(node.body):
                    if not is_exempt(node, source):
                        violations.append({
                            "file": str(py_file),
                            "line": node.lineno,
                            "pattern": "Pattern 2: if db is None: return True",
                            "context": "database/row check allows",
                        })

            # 模式 3: default="allow" 或 effectiveDefault="allow"
            if isinstance(node, ast.keyword):
                if node.arg in ("default", "effectiveDefault"):
                    if isinstance(node.value, ast.Constant) and node.value.value == "allow":
                        if not is_exempt(node, source):
                            violations.append({
                                "file": str(py_file),
                                "line": node.lineno,
                                "pattern": f"Pattern 3: {node.arg}=\"allow\"",
                                "context": "default allow value",
                            })

            # 模式 4: mode == "off" → allowed = True
            # 这需要更复杂的上下文分析，这里做简单检查
            if isinstance(node, ast.Compare):
                if (
                    isinstance(node.left, ast.Name)
                    and node.left.id == "mode"
                    and isinstance(node.ops[0], ast.Eq)
                    and isinstance(node.comparators[0], ast.Constant)
                    and node.comparators[0].value == "off"
                ):
                    # 检查是否在赋值链中出现 `allowed = True`
                    # 简化处理：仅标记模式匹配，不保证逻辑连贯
                    if not is_exempt(node, source):
                        violations.append({
                            "file": str(py_file),
                            "line": node.lineno,
                            "pattern": "Pattern 4: mode == \"off\" → allowed = True",
                            "context": "mode off check allows",
                        })

    return violations


def main():
    root_dir, staged = parse_scan_args(sys.argv[1:], default_root="services")
    violations = find_fail_open_patterns(root_dir, staged=staged)

    if not violations:
        print("✅ No fail-open anti-patterns detected.")
        sys.exit(0)

    # 按文件分组
    violations_by_file = {}
    for v in violations:
        file_path = v["file"]
        if file_path not in violations_by_file:
            violations_by_file[file_path] = []
        violations_by_file[file_path].append(v)

    # 输出人类可读摘要
    print(f"🚨 Found {len(violations)} fail-open anti-pattern(s):")
    print("=" * 60)

    for file_path in sorted(violations_by_file.keys()):
        print(f"\nFile: {file_path}")
        for v in violations_by_file[file_path]:
            print(f"  Line {v['line']}: {v['pattern']}")
            print(f"       {v['context']}")

    # 输出 JSON 格式的违规清单
    json_output = {
        "total_violations": len(violations),
        "patterns": [v["pattern"] for v in violations],
        "violations": violations,
    }
    print("\n" + "=" * 60)
    print("JSON output for CI:")
    print(json.dumps(json_output, ensure_ascii=False, indent=2))
    print("=" * 60)

    sys.exit(1)


if __name__ == "__main__":
    main()