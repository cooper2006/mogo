#!/usr/bin/env python3
"""批次 C：按下一轮复查结论生成加列 / 回填 / 索引 SQL 与映射清单。

字段来源：`../batch-ab/next-round-scan.json`（r3 口径全库复查）。
入选规则：
- 档1 全部（这些 key 已有 `doc #>` 表达式索引，说明查询真在用）；
- 档2 / 档3 里形态为时间或数值的字段（TEXT 留给批次 D，避免一次动太多）；
- 排除：`bw_probe*` 测试残留表、`admin_sessions.last_activity_at`（写入侧二义，见
  `../batch-ab/README.md` §4）、以及与基础列（id/tenant_id/created_at/updated_at）同名的 key。

列名一律 snake_case（doc 里 `jobId`/`startedAt` 这类驼峰转 `job_id`/`started_at`）。
`INTEGER` 候选会实测取值上界，超过 2^31-1 自动升级为 `BIGINT`；表内已有同名列或
`COLUMN_TYPES` 里同名不同型的一律跳过并打印原因（`column_map` 是全局 列名→类型 字典，
同名必须同型）。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parent / "batch-ab/next-round-scan.json"
SPEC_OUT = HERE / "batch_c_spec.json"

SCHEMA = "public"
PSQL = "/Applications/ServBay/bin/psql"
CONN = ["-h", "127.0.0.1", "-p", "5432", "-U", "cooper", "-d", "cooper"]

TEXT, INT, BIG, DOUBLE, BOOL, TS = (
    "TEXT", "INTEGER", "BIGINT", "DOUBLE PRECISION", "BOOLEAN", "TIMESTAMPTZ")

BASE = {"id", "tenant_id", "created_at", "updated_at"}
DEFERRED = {("admin_sessions", "last_activity_at")}
FILTERISH = {
    "status", "type", "kind", "level", "module", "scope", "result", "enabled",
    "current", "used", "protected", "is_protected", "is_primary", "cell",
    "source_kind", "owner_scope", "asset_type",
}

NOT_UNIQUE = {"conversation_id", "workspace_id"}
CAST_GUARD = {
    TEXT: None,
    INT: "'^-?[0-9]{1,9}$'",
    BIG: "'^-?[0-9]{1,18}$'",
    DOUBLE: "'^-?[0-9]+(\\.[0-9]+)?$'",
    BOOL: None,
    TS: "'^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}'",
}


def psql(sql: str) -> str:
    env = dict(os.environ, PGPASSWORD="ServBay.dev")
    proc = subprocess.run([PSQL, *CONN, "-At", "-F", "|", "-f", "-"],
                          input=sql, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise SystemExit("psql 失败：%s" % proc.stderr[:500])
    return proc.stdout


def snake(key: str) -> str:
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", key).lower()


def abbrev(table: str) -> str:
    parts = [p for p in table.split("_") if p]
    return "".join(p[0] for p in parts)[:8].lower() or table[:4]


def existing_columns() -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for line in psql(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public';\n").splitlines():
        table, col = line.split("|")
        out[table].add(col)
    return out


def int_upper(table: str, key: str) -> int:
    out = psql(
        "SELECT coalesce(max(abs((doc->>'%s')::numeric)), 0) FROM public.\"%s\" "
        "WHERE doc->>'%s' ~ '^-?[0-9]+$';\n" % (key, table, key)).strip()
    return int(float(out or 0))


def is_unique(table: str, key: str) -> bool:
    rows = psql(
        "SELECT count(*), count(DISTINCT doc->>'%s') FROM public.\"%s\" "
        "WHERE doc->>'%s' IS NOT NULL AND doc->>'%s' <> '';\n"
        % (key, table, key, key)).strip().split("|")
    total, distinct = int(rows[0]), int(rows[1])
    return total > 1 and total == distinct


def select_fields(counts) -> tuple[dict[str, list[tuple[str, str, str]]], list[str]]:
    """{table: [(doc_key, column, type)]} + 跳过原因列表。"""
    tables: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    skipped: list[str] = []
    for r in counts["records"]:
        grade, key, table = r["grade"], r["key"], r["table"]
        if not grade.startswith("档"):
            continue
        if not grade.startswith("档1") and r["suggested_type"] == TEXT:
            continue  # 档2/3 的纯文本留给批次 D
        if table.startswith("bw_probe"):
            skipped.append("%s.%s：测试残留表" % (table, key))
            continue
        if (table, key) in DEFERRED:
            skipped.append("%s.%s：写入侧形态二义，暂缓" % (table, key))
            continue
        column = snake(key)
        if key in BASE or column in BASE:
            skipped.append("%s.%s：与基础列 %s 同名" % (table, key, column))
            continue
        typ = r["suggested_type"]
        if typ == INT and int_upper(table, key) > 2**31 - 1:
            typ = BIG
        tables[table].append((key, column, typ))
    return tables, skipped


def indexes(table_cols) -> list[tuple[str, str, tuple[str, ...], bool]]:
    out = []
    for table, cols in table_cols.items():
        ab = abbrev(table)
        for key, column, typ in cols:
            name = ("bc_%s_%s" % (ab, column))[:60]
            # 唯一只给实体主键 / 幂等键：conversation_id、workspace_id 这类外键引用一旦
            # 加 UNIQUE，同会话第二条审批（或同 workspace 第二个 project）就会 500。
            if (column.endswith(("_id", "_key")) and column not in NOT_UNIQUE
                    and is_unique(table, key)):
                out.append((name + "_uq", table, (column,), True))
            elif column in FILTERISH or typ == TS or column in NOT_UNIQUE:
                out.append((name, table, ("tenant_id", column), False))
    return out


def add_columns_sql(table_cols) -> str:
    out = [
        "-- 027-R3 批次 C：加列（%s schema）。可重跑：openGauss A 模式不支持"
        " ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。" % SCHEMA,
        "-- 生成器：build_batch_c.py（勿手改）",
        "",
    ]
    for table, cols in table_cols.items():
        for _key, column, typ in cols:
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
        "-- 027-R3 批次 C：doc → 列回填。可重跑：只填 NULL 列且带形态正则，"
        "非法/历史异形值跳过而不是让整条语句失败。",
        "-- 生成器：build_batch_c.py（勿手改）",
        "",
    ]
    for table, cols in table_cols.items():
        for key, column, typ in cols:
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


def indexes_sql(idx) -> str:
    out = [
        "-- 027-R3 批次 C：索引（%s schema）。可重跑：openGauss 不支持"
        " CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。" % SCHEMA,
        "-- 生成器：build_batch_c.py（勿手改）",
        "",
    ]
    for name, table, cols, unique in idx:
        collist = ", ".join('"%s"' % c for c in cols)
        stmt = 'CREATE %sINDEX "%s" ON %s."%s" (%s)' % (
            "UNIQUE " if unique else "", name, SCHEMA, table, collist)
        out.append(
            "DO $$\nBEGIN\n"
            "  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = '%s' AND indexname = '%s') THEN\n"
            "    EXECUTE '%s';\n"
            "  END IF;\n"
            "END $$;" % (SCHEMA, name, stmt.replace("'", "''")))
    out.append("")
    out.append("-- 索引数：%d" % len(idx))
    return "\n".join(out) + "\n"


def main() -> int:
    import sys
    sys.path.insert(0, "/Users/cooper/Github/mogo/services/admin-api")
    from app.core.column_map import COLUMN_MAP, COLUMN_TYPES

    counts = json.loads(SCAN.read_text(encoding="utf-8"))
    table_cols, skipped = select_fields(counts)

    # 冲突：表内已有列 / COLUMN_TYPES 同名不同型
    have = existing_columns()
    clean: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for table, cols in table_cols.items():
        for key, column, typ in cols:
            mapped = COLUMN_MAP.get(table, {})
            if column in have.get(table, set()) or column in mapped.values():
                skipped.append("%s.%s：库内已有列 %s" % (table, key, column))
                continue
            known = COLUMN_TYPES.get(column)
            if known is not None and known != typ:
                skipped.append("%s.%s：column_map 里 %s 已是 %s，本次要 %s"
                               % (table, key, column, known, typ))
                continue
            clean[table].append((key, column, typ))

    idx = indexes(clean)
    (HERE / "01_add_columns.sql").write_text(add_columns_sql(clean), encoding="utf-8")
    (HERE / "02_backfill.sql").write_text(backfill_sql(clean), encoding="utf-8")
    (HERE / "03_indexes.sql").write_text(indexes_sql(idx), encoding="utf-8")
    SPEC_OUT.write_text(json.dumps({
        "schema": SCHEMA,
        "generated_by": "build_batch_c.py",
        "source_scan": str(SCAN.relative_to(HERE.parents[3])),
        "tables": {t: [{"doc_key": k, "column": c, "type": ty} for k, c, ty in cols]
                   for t, cols in clean.items()},
        "indexes": [{"name": n, "table": t, "columns": list(c), "unique": u}
                    for n, t, c, u in idx],
        "skipped": skipped,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    total = sum(len(c) for c in clean.values())
    print("columns=%d tables=%d indexes=%d unique=%d"
          % (total, len(clean), len(idx), sum(1 for i in idx if i[3])))
    types = defaultdict(int)
    for cols in clean.values():
        for _k, _c, ty in cols:
            types[ty] += 1
    print("类型分布：%s" % dict(types))
    for reason in skipped:
        print("  跳过 %s" % reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
