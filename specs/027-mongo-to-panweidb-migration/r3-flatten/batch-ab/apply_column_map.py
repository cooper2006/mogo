#!/usr/bin/env python3
"""把批次清单（批次 A/B 或批次 C）的映射补进 ``app/core/column_map.py``。

以 ``services/admin-api`` 为源文件，``services/{chat-api,document-parser}`` 为副本
（三份历史上靠复制保持一致，``scripts/pg/sync_pg_compat.py`` 只管 ``pg_compat.py``）。
清单来自 ``batch_ab_spec.json``，与 ``01/02/03`` SQL 同源，保证「库里有列」⇔
「``COLUMN_MAP`` 里有映射」。

可重跑：已存在的表、doc_key、列名一律跳过；重复执行后文件内容不变（幂等）。
只做最小插入，不改动既有行（保留原有注释与排版）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SPEC_DEFAULT = HERE / "batch_ab_spec.json"
# 批次清单由 --spec 指定；默认批次 A/B，批次 C 传 batch-c/batch_c_spec.json。
SPEC: dict = {}

SOURCE = REPO / "services/admin-api/app/core/column_map.py"
COPIES = (
    REPO / "services/chat-api/app/core/column_map.py",
    REPO / "services/document-parser/app/core/column_map.py",
)

MAP_HEAD = "COLUMN_MAP: dict[str, dict[str, str]] = {"
TYPES_HEAD = "COLUMN_TYPES: dict[str, str] = {"

_KEY_RE = re.compile(r'^        "([^"]+)":')
_TYPE_RE = re.compile(r'^    "([^"]+)": "([A-Z ]+)",')


def _bounds(lines: list[str], head: str) -> tuple[int, int]:
    """返回 dict 字面量的开括号行号与其独占一行的闭合 ``}`` 行号。"""
    start = next(i for i, ln in enumerate(lines) if ln.startswith(head))
    end = next(i for i in range(start + 1, len(lines)) if lines[i].rstrip() == "}")
    return start, end


def _table_spans(lines: list[str], start: int, end: int) -> dict[str, tuple[int, int]]:
    """{表名: (块首行, 块尾 ``    },`` 行)}。"""
    spans: dict[str, tuple[int, int]] = {}
    i = start + 1
    while i < end:
        line = lines[i]
        if line.startswith('    "') and line.rstrip().endswith("{"):
            name = line.split('"')[1]
            j = next(k for k in range(i + 1, end) if lines[k].startswith("    },"))
            spans[name] = (i, j)
            i = j + 1
        else:
            i += 1
    return spans


def _insert_before_greater(lines: list[str], lo: int, hi: int, name: str,
                           text: str, pattern: re.Pattern[str]) -> None:
    """把 ``text`` 插到 [lo, hi) 区间内第一个名字大于 ``name`` 的条目之前。

    区间内没有更大的名字时追加到区间末尾（hi 只作上界，不越出外层结构）。
    """
    pos = hi
    for i in range(lo, hi):
        m = pattern.match(lines[i])
        if m and m.group(1) > name:
            pos = i
            break
    lines.insert(pos, text)


def patch_map(lines: list[str]) -> tuple[int, int]:
    """补 ``COLUMN_MAP``：返回 (新增表数, 新增键数)。"""
    new_tables = new_keys = 0
    for table, rows in SPEC["tables"].items():
        pending = sorted(
            (r["doc_key"], r["column"], r["type"]) for r in rows)
        while pending:
            start, end = _bounds(lines, MAP_HEAD)
            spans = _table_spans(lines, start, end)
            if table not in spans:
                body = "".join(
                    '        "%s": "%s",\n' % (key, col)
                    for key, col, _ty in pending)
                _insert_before_greater(
                    lines, start + 1, end, table,
                    '    "%s": {\n%s    },\n' % (table, body),
                    re.compile(r'^    "([^"]+)": \{$'))
                new_tables += 1
                new_keys += len(pending)
                break
            lo, hi = spans[table]
            existing = {m.group(1) for m in
                        (_KEY_RE.match(lines[i]) for i in range(lo + 1, hi)) if m}
            missing = [(k, c) for k, c, _ty in pending if k not in existing]
            if not missing:
                break
            key, col = missing[0]
            _insert_before_greater(
                lines, lo + 1, hi, key, '        "%s": "%s",\n' % (key, col),
                _KEY_RE)
            new_keys += 1
    return new_tables, new_keys


def patch_types(lines: list[str]) -> int:
    """补 ``COLUMN_TYPES``：返回新增列名数。类型冲突直接报错。"""
    added = 0
    for table, rows in SPEC["tables"].items():
        for row in rows:
            col, want = row["column"], row["type"]
            start, end = _bounds(lines, TYPES_HEAD)
            known = {}
            for i in range(start + 1, end):
                m = _TYPE_RE.match(lines[i])
                if m:
                    known[m.group(1)] = m.group(2)
            if col in known:
                if known[col] != want:
                    raise SystemExit(
                        "类型冲突：COLUMN_TYPES[%r]=%s，批次要求 %s（%s）"
                        % (col, known[col], want, table))
                continue
            _insert_before_greater(
                lines, start + 1, end, col, '    "%s": "%s",\n' % (col, want),
                _TYPE_RE)
            added += 1
    return added


def apply(path: Path) -> tuple[int, int, int]:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    tables, keys = patch_map(lines)
    added = patch_types(lines)
    path.write_text("".join(lines), encoding="utf-8")
    return tables, keys, added


def verify(paths: list[Path]) -> None:
    """导入三份文件，断言映射完整且互相一致。"""
    import hashlib

    digests = []
    for path in paths:
        service = path.relative_to(REPO) / "../../.."
        sys.path.insert(0, str(path.parents[3]))
        mod_name = "column_map_%s" % path.parents[3].name.replace("-", "_")
        spec = __import__("importlib.util", fromlist=["spec"]).spec_from_file_location(
            mod_name, path)
        module = __import__("importlib.util", fromlist=["module"]).module_from_spec(spec)
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        cmap, ctypes_ = module.COLUMN_MAP, module.COLUMN_TYPES
        for table, rows in SPEC["tables"].items():
            assert table in cmap, "%s: COLUMN_MAP 缺表 %s" % (service, table)
            for row in rows:
                got = cmap[table].get(row["doc_key"])
                assert got == row["column"], (
                    "%s: %s.%s 映射成 %s，期望 %s"
                    % (service, table, row["doc_key"], got, row["column"]))
                assert ctypes_[row["column"]] == row["type"], (
                    "%s: %s 类型 %s，期望 %s"
                    % (service, row["column"], ctypes_[row["column"]], row["type"]))
        digests.append((path.name, hashlib.md5(path.read_bytes()).hexdigest(),
                        len(cmap), len(ctypes_)))
    print("校验通过：")
    for name, md5, tables, types in digests:
        print("  %-18s md5=%s 表=%d 类型=%d" % (name, md5, tables, types))
    if len({d[1] for d in digests}) != 1:
        raise SystemExit("三份 column_map.py 内容不一致")


def main() -> None:
    global SPEC
    ap = argparse.ArgumentParser(description="把批次清单的映射补进 column_map.py")
    ap.add_argument("--spec", default=str(SPEC_DEFAULT),
                    help="批次清单 JSON（默认 batch-ab/batch_ab_spec.json；"
                         "批次 C 用 batch-c/batch_c_spec.json）")
    args = ap.parse_args()
    spec_path = Path(args.spec).resolve()
    SPEC = json.loads(spec_path.read_text(encoding="utf-8"))
    print("spec : %s" % spec_path.relative_to(REPO))
    print("apply: %s" % SOURCE.relative_to(REPO))
    tables, keys, types_added = apply(SOURCE)
    print("  COLUMN_MAP 新增表 %d、新增键 %d；COLUMN_TYPES 新增列名 %d"
          % (tables, keys, types_added))
    for copy in COPIES:
        copy.write_bytes(SOURCE.read_bytes())
        print("sync : %s" % copy.relative_to(REPO))
    verify([SOURCE, *COPIES])


if __name__ == "__main__":
    main()
