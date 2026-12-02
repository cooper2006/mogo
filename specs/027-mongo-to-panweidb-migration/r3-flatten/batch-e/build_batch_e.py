#!/usr/bin/env python3
"""批次 E：补齐第三轮复查里 P2（中频/小表）+ P3（极小表）的候选字段。

字段来源：``../third-round/gen_report.py`` 的分级结果。候选池 = 扫描记录里
``grade`` 为档1/档2/档3 的部分（``gen_report.build()`` 的 ``act``），再由
``grade_group()`` 收敛成 P0..P3。批次 D 已落地 P0+P1（20 列），本批接管剩余
**P2 41 个 + P3 89 个 = 130 个**候选。分级规则必须与 ``gen_report.py`` 的
``grade_group()`` 保持一致，否则报告里的候选与本批实际落地的列会对不上。

与批次 A/B/C/D 的唯一策略差异：**本批不建索引**。

- 候选判据本身就是「没有 ``doc #>`` 表达式索引证据 + 中频/低频 + 表行数 ≤ 251」，
  P3 更全是 2–8 行的小表；
- 这个行数档位上 btree 的读取收益低于写入与维护成本，规划器本来也会走 seq scan；
- ``docs/027-r3-relational-four-tables-plan.md`` §8.B 要求「按查询热度建索引」，
  本批没有热度证据，故留空。后续出现真实查询证据再单独补（``README.md`` 给了模板）。

类型口径：

- ``COLUMN_TYPES`` 是全局「列名 → 类型」字典，同名必须同型，否则 ``pg_compat``
  写路径的 ``%s::{type}`` cast 会失败；
- 若某列名已注册且与本表推断不同，**采用已注册类型**落列（回填仍受 ``CAST_GUARD``
  保护，不合法值只跳过不回滚），对应报告 §8.1「按已注册类型落列」；
- camelCase 的 doc key（``createdAt``/``updatedAt``）snake 后撞基础列
  ``created_at``/``updated_at``，按基础列处理，不再建同名新列。

``bw_probe*`` 是测试残留表（分级 X），不加列也不删表，只在跳过清单里留痕。

用法::

    python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-e/build_batch_e.py \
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
SPEC_OUT = HERE / "batch_e_spec.json"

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

GROUPS = ("P2", "P3")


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


def grade_group(r: dict) -> str:
    """与 ``third-round/gen_report.py`` 的 ``grade_group()`` 保持一致。"""
    if r["table"].startswith("bw_probe"):
        return "X"
    if r["grade"].startswith("档1"):
        return "P0"
    if (
        r["grade"].startswith("档2")
        and r["coverage"] >= 0.5
        and r["nd"] >= 3
        and r["total_rows"] >= 100
        and r["maxlen"] <= 500
        and r["shape"] not in ("nested", "mixed", "empty")
    ):
        return "P1"
    if r["grade"].startswith(("档2", "档3")) and r["total_rows"] >= 10:
        return "P2"
    return "P3"


def select_fields(scan: dict) -> tuple[dict[str, list[tuple[str, str, str]]], list[str]]:
    """{table: [(doc_key, column, type)]} + 跳过原因。"""
    tables: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    skipped: list[str] = []
    for r in scan["records"]:
        if not r["grade"].startswith(("档1", "档2", "档3")):
            continue  # 不进候选池（不建议扁平化 / 待定）
        if grade_group(r) not in GROUPS:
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
    return tables, skipped


def add_columns_sql(table_cols) -> str:
    out = [
        "-- 027-R3 批次 E：加列（%s schema）。可重跑：openGauss A 模式不支持"
        " ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。" % SCHEMA,
        "-- 生成器：build_batch_e.py（勿手改）",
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
        "-- 027-R3 批次 E：doc → 列回填。可重跑：只填 NULL 列且带形态正则，"
        "非法/历史异形值跳过而不是让整条语句失败。",
        "-- 生成器：build_batch_e.py（勿手改）",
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
    table_cols, skipped = select_fields(scan)

    have = existing_columns()
    clean: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    retyped: list[str] = []
    for table in sorted(table_cols):
        for key, column, typ in table_cols[table]:
            if column in have.get(table, set()) or column in COLUMN_MAP.get(table, {}).values():
                skipped.append("%s.%s：库内已有列 %s" % (table, key, column))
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
        "generated_by": "build_batch_e.py",
        "source_scan": Path(args.scan_json).name,
        "groups": list(GROUPS),
        "tables": {t: [{"doc_key": k, "column": c, "type": ty} for k, c, ty in cols]
                   for t, cols in sorted(clean.items())},
        "indexes": [],
        "skipped": skipped,
        "retyped": retyped,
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

    act = [r for r in scan["records"] if r["grade"].startswith(("档1", "档2", "档3"))]
    by_grp = defaultdict(int)
    for r in act:
        by_grp[grade_group(r)] += 1
    print("候选池分级：%s（本批取 P2+P3=%d）"
          % (dict(by_grp), sum(by_grp[g] for g in GROUPS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
