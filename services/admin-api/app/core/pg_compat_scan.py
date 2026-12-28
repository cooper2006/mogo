"""运行时可用的 pg_compat 聚合管线扫描（与 scripts/check_pg_compat_pipeline_stages.py 同步）。

spec 057 把聚合管线扫描封装成 admin-api 端点。容器里只有 /app 代码、没有仓库根的
`scripts/` 包，所以这里内联同一套 AST 解析逻辑（内联列表、局部变量、简单工厂函数、
分支路径感知），并复用 `core.pg_compat.SUPPORTED_AGGREGATION_STAGES`。
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Iterator

from .pg_compat import SUPPORTED_AGGREGATION_STAGES

SKIP_DIR_NAMES = frozenset({
    "tests", "__pycache__", ".git", "node_modules", "site-packages",
    "migrations", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist",
    "skills_specs",
})
SKIP_DIR_PREFIXES = (".venv", "venv", ".tox", ".nox", ".eggs")


def _should_skip_dir(name: str) -> bool:
    if name in SKIP_DIR_NAMES:
        return True
    return any(name.startswith(prefix) for prefix in SKIP_DIR_PREFIXES)


def iter_python_files(root_dir: str, *, staged: bool = False) -> Iterator[Path]:
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if not _should_skip_dir(d)]
        for filename in filenames:
            if filename.endswith(".py"):
                yield Path(dirpath) / filename

EXEMPT_MARKER = "# pg-compat-exempt"
UNKNOWN_STAGE = "unknown"

# 仅作兜底：正常情况下从 services/*/app/core/pg_compat.py 提取单一事实来源
_FALLBACK_SUPPORTED_STAGES = frozenset({
    "match", "sort", "limit", "skip", "count", "group", "project",
})
_STAGE_PATTERN = re.compile(r"\$(\w+)", re.IGNORECASE)
_BRANCH_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler)


def load_supported_stages(repo_root: Path | None = None) -> frozenset[str]:
    """从服务的 pg_compat.py 提取 SUPPORTED_AGGREGATION_STAGES，避免双份定义漂移。"""
    root = repo_root or Path(__file__).resolve().parents[1]
    for pg_compat in sorted((root / "services").glob("*/app/core/pg_compat.py")):
        try:
            tree = ast.parse(pg_compat.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "SUPPORTED_AGGREGATION_STAGES"
                for t in node.targets
            ):
                try:
                    stages = ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    continue
                if isinstance(stages, (set, frozenset, list, tuple)):
                    return frozenset(str(s).lower() for s in stages)
    return _FALLBACK_SUPPORTED_STAGES


def extract_stages_from_string(pipeline_str: str) -> list[dict]:
    """从管道字符串中提取 $stage 名称（保留旧接口）。"""
    return [{"stage": m.group(1).lower()} for m in _STAGE_PATTERN.finditer(pipeline_str)]


def extract_stages(bracket_content: str) -> list[dict]:
    """从括号片段中提取 $stage 名称（保留旧接口）。"""
    return extract_stages_from_string(bracket_content)


def get_call_context(source: str, position: int) -> str:
    """获取调用点的上下文信息（前50个字符）。"""
    return source[max(0, position - 40):min(len(source), position + 40)].replace("\n", " ")


def _parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    return {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def _branch_path(parents: dict[int, ast.AST], scope: ast.AST, node: ast.AST) -> tuple[int, ...]:
    """返回 scope 到 node 之间的条件/循环分支链 id，用于区分同函数不同 if 块的同名赋值。"""
    chain: list[int] = []
    current = node
    while id(current) != id(scope) and id(current) in parents:
        if isinstance(current, _BRANCH_NODES):
            chain.append(id(current))
        current = parents[id(current)]
    return tuple(reversed(chain))


def _branch_prefix(binding_chain: tuple[int, ...], call_chain: tuple[int, ...]) -> bool:
    """绑定所在分支必须是调用所在分支的前缀（允许调用更深的循环/条件）。"""
    return len(binding_chain) <= len(call_chain) and call_chain[:len(binding_chain)] == binding_chain


def _enclosing_scope(parents: dict[int, ast.AST], node: ast.AST) -> ast.AST:
    """定位 node 所在的最近函数/模块作用域。"""
    current = node
    while id(current) in parents:
        current = parents[id(current)]
        if isinstance(current, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)):
            return current
    return node


def _direct_bindings(scope: ast.AST) -> dict[str, list[tuple[ast.AST, ast.AST]]]:
    """收集同一作用域内 Name -> [(赋值表达式, 赋值语句)]（按出现顺序）。"""
    bindings: dict[str, list[tuple[ast.AST, ast.AST]]] = {}
    children: list[ast.AST] = []
    if isinstance(scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        children = list(scope.body)
    elif isinstance(scope, _BRANCH_NODES):
        children = list(ast.iter_child_nodes(scope))
    for child in children:
        if isinstance(child, (ast.Assign, ast.AnnAssign)):
            targets = child.targets if isinstance(child, ast.Assign) else [child.target]
            if child.value is not None:
                for target in targets:
                    if isinstance(target, ast.Name):
                        bindings.setdefault(target.id, []).append((child.value, child))
        elif isinstance(child, _BRANCH_NODES):
            for name, values in _direct_bindings(child).items():
                bindings.setdefault(name, []).extend(values)
    return bindings


def _simple_function_return(tree: ast.AST, name: str) -> tuple[ast.AST, ast.AST, ast.AST] | None:
    """仅支持函数体内唯一 return 一个列表/变量/工厂调用的简单工厂。"""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            returns = [n.value for n in ast.walk(node) if isinstance(n, ast.Return) and n.value]
            if len(returns) == 1:
                return returns[0], node, _direct_bindings(node)
    return None


def _resolve_list(
    expr: ast.AST | None,
    bindings: dict[str, list[tuple[ast.AST, ast.AST]]],
    tree: ast.AST,
    parents: dict[int, ast.AST],
    scope: ast.AST,
    *,
    before_line: int,
    branches: tuple[int, ...] = (),
    depth: int = 0,
) -> tuple[list[ast.AST] | None, int]:
    """把管道表达式解析为顶层阶段列表；返回 (elts, lineno)，无法确定时 elts=None。"""
    if expr is None or depth > 3:
        return None, getattr(expr, "lineno", 0)
    if isinstance(expr, ast.List):
        return expr.elts, expr.lineno
    if isinstance(expr, ast.Name):
        visible = [
            (v, _branch_path(parents, scope, stmt))
            for v, stmt in bindings.get(expr.id, [])
            if getattr(v, "lineno", 0) < before_line
            and _branch_prefix(_branch_path(parents, scope, stmt), branches)
        ]
        if not visible:
            return None, before_line
        rank = max((len(chain), getattr(v, "lineno", 0)) for v, chain in visible)
        candidates = [v for v, chain in visible if (len(chain), getattr(v, "lineno", 0)) == rank]
        if len(candidates) != 1:
            return None, before_line
        return _resolve_list(
            candidates[0], bindings, tree, parents, scope,
            before_line=before_line, branches=branches, depth=depth + 1,
        )
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name):
        found = _simple_function_return(tree, expr.func.id)
        if found is None:
            return None, expr.lineno
        returned, fn_scope, fn_bindings = found
        return _resolve_list(
            returned, fn_bindings, tree, parents, fn_scope,
            before_line=returned.lineno + 1, depth=depth + 1,
        )
    return None, getattr(expr, "lineno", before_line)


def _stage_from_element(
    elts: list[ast.AST], tree: ast.AST,
    bindings: dict[str, list[tuple[ast.AST, ast.AST]]],
    parents: dict[int, ast.AST], scope: ast.AST,
    *, before_line: int, branches: tuple[int, ...] = (), depth: int = 0,
) -> list[str]:
    """从管道列表元素提取顶层 $stage；无法判定时返回 ["unknown"]。"""
    if depth > 3:
        return [UNKNOWN_STAGE]
    stages: list[str] = []
    for elt in elts:
        if isinstance(elt, ast.Dict):
            if any(k is None for k in elt.keys):
                return [UNKNOWN_STAGE]
            for key in elt.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value.startswith("$"):
                    stages.append(key.value[1:].lower())
        elif isinstance(elt, (ast.Call, ast.Name)):
            nested, _ = _resolve_list(
                elt, bindings, tree, parents, scope,
                before_line=before_line, branches=branches, depth=depth + 1,
            )
            if nested is None:
                return [UNKNOWN_STAGE]
            stages.extend(_stage_from_element(
                nested, tree, bindings, parents, scope,
                before_line=before_line, branches=branches, depth=depth + 1,
            ))
        else:
            return [UNKNOWN_STAGE]
    return stages


def find_aggregate_calls(root_dir: str, *, staged: bool = False) -> list[dict]:
    """扫描 Python 文件中的 aggregate() 调用，报告 unsupported / unknown 阶段。"""
    violations: list[dict] = []

    for py_file in iter_python_files(root_dir, staged=staged):
        try:
            source = Path(py_file).read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (UnicodeDecodeError, PermissionError, OSError, SyntaxError):
            continue

        lines = source.splitlines()
        parents = _parent_map(tree)
        scope_bindings: dict[int, dict[str, list[tuple[ast.AST, ast.AST]]]] = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)):
                scope_bindings[id(node)] = _direct_bindings(node)

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            is_method = isinstance(node.func, ast.Attribute) and node.func.attr.lower() == "aggregate"
            is_function = isinstance(node.func, ast.Name) and node.func.id.lower() == "aggregate"
            if not (is_method or is_function):
                continue
            pipeline_arg = node.args[0] if node.args else next(
                (kw.value for kw in node.keywords if kw.arg == "pipeline"), None
            )
            # 独立 aggregate(...) 函数调用（如内置聚合）仅扫描内联管道字面量
            if is_function and not isinstance(pipeline_arg, ast.List):
                continue
            scope = _enclosing_scope(parents, node)
            bindings = scope_bindings.get(id(scope), {})
            branches = _branch_path(parents, scope, node)
            pipeline_elts, pipeline_line = _resolve_list(
                pipeline_arg, bindings, tree, parents, scope,
                before_line=node.lineno, branches=branches,
            )
            if pipeline_elts is None:
                stages = [UNKNOWN_STAGE]
            else:
                stages = _stage_from_element(
                    pipeline_elts, tree, bindings, parents, scope,
                    before_line=pipeline_line, branches=branches,
                )
            call_line = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""
            def_line = lines[pipeline_line - 1] if 0 < pipeline_line <= len(lines) else ""
            if EXEMPT_MARKER in call_line or EXEMPT_MARKER in def_line:
                continue
            for stage in stages:
                if stage not in SUPPORTED_AGGREGATION_STAGES:
                    violations.append({
                        "file": str(py_file),
                        "line": getattr(pipeline_arg, "lineno", node.lineno),
                        "stage": stage,
                    })

    return violations

