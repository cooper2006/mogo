#!/usr/bin/env python3
"""批次 F：收敛第三轮复查剩下的「待定（低频/低基数）」档，并补 ``organizations`` 的映射缺陷。

前四批（A/B/C/D/E）只取 ``grade`` 以「档1/档2/档3」开头的候选池（``act``），
第三轮复查里的「不建议」（192 条）与「待定」（195 条）一直没动。本批处理
「待定」档里有客观落地价值的子集，并给「不建议」档留下不落地的分类理由。

「待定」档的落地判据（客观、可复算）::

    grade == '待定（低频/低基数）'
    且 coverage == 1.0          # 每行都有该字段 → 是稳定业务属性，不是可选扩展
    且 total_rows >= 9          # 表规模够小到批次 E 已收过 ≤8 行的 P3，这里不重复
    且 shape not in (nested, mixed, empty)

三条同时满足才落列。其余保持 JSONB，理由记录在 ``README.md`` §2：

- ``shape == nested``（object/array）→ 规划文档 §8.A 明确保留 JSONB，不产出列；
- ``shape == mixed`` → 值域混杂两套口径（例如 ``end_users.primary_org_id`` 同时
  出现数字组织码 ``10000`` 与 32 位 hex id），扁平化会把不一致固化；
- ``shape == empty`` → 全空或全空串，落列后仍全空，无数据可迁；
- ``coverage < 1.0`` 或 ``total_rows <= 8`` → 可选扩展字段 / 极小表，收益低于维护成本。

**人工补充项**：``organizations.org_name``。第三轮报告 §8.3 把 ``organizations.name``
写成「库内已有 name 列，补映射即可」，实测不成立：``COLUMN_MAP["organizations"]``
把 ``org_name`` 别名到了 ``name`` 列，于是 ``name`` 列里存的是 ``doc.org_name``
（机构简称 BOND/BONC），而 doc 里真正的 ``name``（机构全名「BONC 集团总部」）
根本没进列。正确处置见 ``README.md`` §3：先把 ``org_name`` 拆成独立列，再把
``name`` 列按 ``COALESCE(doc.name, doc.org_name)`` 修回。

写路径硬约束（决定了「别名」不能随手合并）::

    两个 doc key 映射到同一个列时，整份替换会生成
    ``SET "col" = %s, "col" = %s``，PostgreSQL 直接报
    multiple assignments to same column。所以「有同义双写」不等于「可以并映射」，
    见 ``pg_compat.py`` 的 replace 分支与 ``README.md`` §4。

本批同样**不建索引**：没有真实查询证据，判据里也没有热度信息。

用法::

    python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-f/build_batch_f.py \
        --scan-json <第三轮 next-round-scan.json>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SPEC_OUT = HERE / "batch_f_spec.json"

SCHEMA = "public"
PSQL = "/Applications/ServBay/bin/psql"
CONN = ["-h", "127.0.0.1", "-p", "5432", "-U", "cooper", "-d", "cooper"]

TEXT, INT, BIG, DOUBLE, BOOL, TS = (
    "TEXT", "INTEGER", "BIGINT", "DOUBLE PRECISION", "BOOLEAN", "TIMESTAMPTZ")

BASE = {"id", "tenant_id", "created_at", "updated_at"}

CAST_GUARD = {
    TEXT: None,
    INT: "'^-?[0-9]{1,9}$'",
    BIG: "'^-?[0-9]{1,18}$'",
    DOUBLE: "'^-?[0-9]+(\\.[0-9]+)?$'",
    BOOL: None,
    TS: "'^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}'",
}

PENDING_GRADE = "待定（低频/低基数）"
CARRIED_SHAPES = ("nested", "mixed", "empty")

# 人工补充项：(table, doc_key, column, type)。不来自扫描判据，逐条在 README 说明。
MANUAL = [
    ("organizations", "org_name", "org_name", TEXT),
]


def psql(sql: str) -> str:
    env = dict(os.environ, PGPASSWORD="ServBay.dev")
    proc = subprocess.run([PSQL, *CONN, "-At", "-F", "|", "-f", "-"],
                          input=sql, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise SystemExit("psql 失败：%s" % proc.stderr[:500])
    return proc.stdout


def snake(key: str) -> str:
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", key).lower()


def existing_columns() -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for line in psql(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public';\n").splitlines():
        table, col = line.split("|")
        out[table].add(col)
    return out


def is_d1(r: dict) -> bool:
    """「待定」档里值得落列的子集。"""
    return (
        r["grade"] == PENDING_GRADE
        and r["coverage"] == 1.0
        and r["total_rows"] >= 9
        and r["shape"] not in CARRIED_SHAPES
    )


def select_fields(scan: dict) -> tuple[dict[str, list[tuple[str, str, str]]], list[str], dict[str, int]]:
    """{table: [(doc_key, column, type)]} + 跳过原因 + 未落地档的统计。"""
    tables: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    skipped: list[str] = []
    carried: dict[str, int] = defaultdict(int)

    for r in scan["records"]:
        if r["table"].startswith("bw_probe"):
            label = "待定" if r["grade"] == PENDING_GRADE else (
                "档3" if r["grade"].startswith("档3") else "基础键")
            carried["X:bw_probe:%s" % label] += 1
            continue  # X 级测试残留表：不加列不删表，登记见 README §5
        if r["grade"] == "不建议" or r["grade"] == "不建议（大文本）":
            key = "nested" if r["shape"] == "nested" else (
                "empty" if r["shape"] == "empty" else (
                    "mixed" if r["shape"] == "mixed" else "large_text"))
            carried["不建议:%s" % key] += 1
            continue
        if r["grade"] != PENDING_GRADE:
            continue  # 档1/档2/档3 已被批次 A–E 覆盖
        if not is_d1(r):
            if r["total_rows"] <= 8:
                carried["待定:表≤8行"] += 1
            elif r["coverage"] < 1.0:
                carried["待定:覆盖率<100%"] += 1
            else:
                carried["待定:shape=%s" % r["shape"]] += 1
            continue
        key, table = r["key"], r["table"]
        column = snake(key)
        if key in BASE or column in BASE:
            skipped.append("%s.%s：snake 后撞基础列 %s，按基础列处理"
                           % (table, key, column))
            continue
        typ = r["suggested_type"]
        if typ not in CAST_GUARD:
            skipped.append("%s.%s：形态 %s 无可落列类型" % (table, key, r["shape"]))
            continue
        tables[table].append((key, column, typ))

    for table, key, column, typ in MANUAL:
        tables[table].append((key, column, typ))
    return tables, skipped, carried


def add_columns_sql(table_cols) -> str:
    out = [
        "-- 027-R3 批次 F：加列（%s schema）。可重跑：openGauss A 模式不支持"
        " ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。" % SCHEMA,
        "-- 生成器：build_batch_f.py（勿手改）",
        "",
    ]
    for table in sorted(table_cols):
        for _key, column, typ in sorted(table_cols[table], key=lambda c: c[1]):
            out.append(
                "DO $$\nBEGIN\n"
                "  IF NOT EXISTS (SELECT 1 FROM information_schema.columns\n"
                "                 WHERE table_schema = '%s' AND table_name = '%s' AND column_name = '%s') THEN\n"
                '    ALTER TABLE %s."%s" ADD COLUMN "%s" %s;\n'
                "  END IF;\n"
                "END $$;" % (SCHEMA, table, column, SCHEMA, table, column, typ))
    out.append("")
    out.append("-- 列数：%d，表数：%d"
               % (sum(len(c) for c in table_cols.values()), len(table_cols)))
    return "\n".join(out) + "\n"


def backfill_sql(table_cols) -> str:
    out = [
        "-- 027-R3 批次 F：doc → 列回填。可重跑：只填 NULL 列且带形态正则，"
        "非法/历史异形值跳过而不是让整条语句失败。",
        "-- 生成器：build_batch_f.py（勿手改）",
        "",
    ]
    for table in sorted(table_cols):
        for key, column, typ in sorted(table_cols[table], key=lambda c: c[1]):
            src = "doc->>'%s'" % key
            stmts: list[tuple[str, str]] = []
            if typ == TEXT:
                stmts.append((src, "%s IS NOT NULL" % src))
            elif typ == BOOL:
                stmts.append(("(%s)::boolean" % src, "%s IN ('true','false')" % src))
            elif typ == TS:
                stmts.append(("(%s)::timestamptz" % src,
                              "%s ~ %s" % (src, CAST_GUARD[TS])))
                stmts.append((
                    "TIMESTAMPTZ '1970-01-01 00:00:00+00'"
                    " + ((%s)::double precision * INTERVAL '1 second')" % src,
                    r"%s ~ '^[0-9]{10}(\.[0-9]+)?$'" % src))
            else:
                stmts.append(("(%s)::%s" % (src, typ.lower()),
                              "%s ~ %s" % (src, CAST_GUARD[typ])))
            for value, cond in stmts:
                out.append('UPDATE %s."%s"\n   SET "%s" = %s\n WHERE "%s" IS NULL\n   AND %s;'
                           % (SCHEMA, table, column, value, column, cond))
    out.append("")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-json", required=True, help="第三轮扫描 JSON（含未脱敏样本，仅本地用）")
    args = ap.parse_args()

    sys.path.insert(0, str(REPO / "services" / "admin-api"))
    from app.core.column_map import COLUMN_MAP, COLUMN_TYPES

    scan = json.loads(Path(args.scan_json).read_text(encoding="utf-8"))
    table_cols, skipped, carried = select_fields(scan)

    have = existing_columns()
    clean: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    retyped: list[str] = []
    for table in sorted(table_cols):
        for key, column, typ in table_cols[table]:
            manual = (table, key, column, typ) in MANUAL
            if column in have.get(table, set()):
                if manual:
                    skipped.append("%s.%s：库内已有列 %s（人工项按已有列处理）"
                                   % (table, key, column))
                else:
                    skipped.append("%s.%s：库内已有列 %s" % (table, key, column))
                continue
            if column in COLUMN_MAP.get(table, {}).values():
                skipped.append("%s.%s：该列已被别的 doc key 占用，按现有映射处理"
                               % (table, key, column))
                continue
            known = COLUMN_TYPES.get(column)
            if known is not None and known != typ:
                if known not in CAST_GUARD:
                    skipped.append("%s.%s：column_map 里 %s 已是 %s（不可落列）"
                                   % (table, key, column, known))
                    continue
                retyped.append("%s.%s：扫描推断 %s，按已注册 %s 落列"
                               % (table, key, typ, known))
                typ = known
            clean[table].append((key, column, typ))

    (HERE / "01_add_columns.sql").write_text(add_columns_sql(clean), encoding="utf-8")
    (HERE / "02_backfill.sql").write_text(backfill_sql(clean), encoding="utf-8")
    SPEC_OUT.write_text(json.dumps({
        "schema": SCHEMA,
        "generated_by": "build_batch_f.py",
        "source_scan": Path(args.scan_json).name,
        "groups": [PENDING_GRADE],
        "tables": {t: [{"doc_key": k, "column": c, "type": ty} for k, c, ty in cols]
                   for t, cols in sorted(clean.items())},
        "indexes": [],
        "manual": ["%s.%s（人工补充：拆出被 org_name 别名占用的 name 列）"
                   % (t, k) for t, k, _c, _ty in MANUAL],
        "skipped": skipped,
        "retyped": retyped,
        "carried": dict(sorted(carried.items())),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    total = sum(len(c) for c in clean.values())
    print("columns=%d tables=%d indexes=0" % (total, len(clean)))
    types = defaultdict(int)
    for cols in clean.values():
        for _k, _c, ty in cols:
            types[ty] += 1
    print("类型分布：%s" % dict(types))
    for line in retyped:
        print("  改型 %s" % line)
    for reason in skipped:
        print("  跳过 %s" % reason)
    print("未落地：%s" % dict(sorted(carried.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
