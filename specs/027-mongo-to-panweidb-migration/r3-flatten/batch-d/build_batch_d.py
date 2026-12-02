#!/usr/bin/env python3
"""批次 D：按第三轮复查的分级结论生成加列 / 回填 / 索引 SQL 与映射清单。

字段来源：``../third-round/gen_report.py`` 的分级结果（P0 + P1）。

- P0：唯一有 `doc #>` 表达式索引证据的字段（``admin_sessions.last_activity_at``）。
  它的落地前置（``epoch_seconds`` 认 ISO 字符串）已在同一提交内修好。
- P1：高频（覆盖≥50%）+ 有信息量（nd≥3）+ 表行数≥100 的 TEXT 字段。
  批次 C 的 ``build_batch_c.py`` 明确把「档2/档3 的纯文本留给批次 D」，本批即此。

分级规则必须与 ``third-round/gen_report.py`` 的 ``grade_group()`` 保持一致，
否则报告里的候选与本批实际落地的列会对不上。

索引策略（与批次 C 不同，因本批以低基数 TEXT 为主）：

- ``TIMESTAMPTZ``：单列 btree（时间范围/排序是最常见用法，不需要 tenant 前缀）；
- ``*_id`` / ``*_key`` 且实测取值唯一：UNIQUE；
- 长文本（``NO_INDEX`` 或最长值 >200 字符）：**不建索引**，避免索引页膨胀；
- 其余：``(tenant_id, 列)`` 复合 btree，与批次 C 的降级口径一致。

``COLUMN_TYPES`` 是全局「列名 → 类型」字典，同名必须同型；冲突项一律跳过并打印原因。

用法::

    python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-d/build_batch_d.py \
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
SPEC_OUT = HERE / "batch_d_spec.json"

SCHEMA = "public"
PSQL = "/Applications/ServBay/bin/psql"
CONN = ["-h", "127.0.0.1", "-p", "5432", "-U", "cooper", "-d", "cooper"]

TEXT, INT, BIG, DOUBLE, BOOL, TS = (
    "TEXT", "INTEGER", "BIGINT", "DOUBLE PRECISION", "BOOLEAN", "TIMESTAMPTZ")

BASE = {"id", "tenant_id", "created_at", "updated_at"}
NOT_UNIQUE = {"conversation_id", "workspace_id", "replaces_binding_id"}
NO_INDEX = {"l0_summary", "request_title_en", "request_title_zh", "user_agent"}
MAX_INDEXED_LEN = 200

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


def is_unique(table: str, key: str) -> bool:
    rows = psql(
        "SELECT count(*), count(DISTINCT doc->>'%s') FROM public.\"%s\" "
        "WHERE doc->>'%s' IS NOT NULL AND doc->>'%s' <> '';\n"
        % (key, table, key, key)).strip().split("|")
    total, distinct = int(rows[0]), int(rows[1])
    return total > 1 and total == distinct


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


def select_fields(scan: dict) -> tuple[dict[str, list[tuple[str, str, str]]], list[str], dict]:
    """{table: [(doc_key, column, type)]} + 跳过原因 + 原始记录索引。"""
    tables: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    skipped: list[str] = []
    meta: dict[tuple[str, str], dict] = {}
    for r in scan["records"]:
        grp = grade_group(r)
        if grp not in ("P0", "P1"):
            continue
        key, table = r["key"], r["table"]
        column = snake(key)
        if key in BASE or column in BASE:
            skipped.append("%s.%s：与基础列 %s 同名" % (table, key, column))
            continue
        typ = r["suggested_type"]
        if typ not in CAST_GUARD:
            skipped.append("%s.%s：形态 %s 无可落列类型" % (table, key, r["shape"]))
            continue
        tables[table].append((key, column, typ))
        meta[(table, key)] = r
    return tables, skipped, meta


def indexes(table_cols, meta) -> list[tuple[str, str, tuple[str, ...], bool]]:
    out = []
    for table, cols in table_cols.items():
        ab = abbrev(table)
        for key, column, typ in cols:
            name = ("bd_%s_%s" % (ab, column))[:60]
            rec = meta[(table, key)]
            if typ == TS:
                out.append((name, table, (column,), False))
            elif (column.endswith(("_id", "_key")) and column not in NOT_UNIQUE
                    and is_unique(table, key)):
                out.append((name + "_uq", table, (column,), True))
            elif column in NO_INDEX or rec["maxlen"] > MAX_INDEXED_LEN:
                continue
            else:
                out.append((name, table, ("tenant_id", column), False))
    return out


def add_columns_sql(table_cols) -> str:
    out = [
        "-- 027-R3 批次 D：加列（%s schema）。可重跑：openGauss A 模式不支持"
        " ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。" % SCHEMA,
        "-- 生成器：build_batch_d.py（勿手改）",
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
        "-- 027-R3 批次 D：doc → 列回填。可重跑：只填 NULL 列且带形态正则，"
        "非法/历史异形值跳过而不是让整条语句失败。",
        "-- 生成器：build_batch_d.py（勿手改）",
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
        "-- 027-R3 批次 D：索引（%s schema）。可重跑：openGauss 不支持"
        " CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。" % SCHEMA,
        "-- 生成器：build_batch_d.py（勿手改）",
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-json", required=True, help="第三轮扫描 JSON（含未脱敏样本，仅本地用）")
    args = ap.parse_args()

    sys.path.insert(0, str(REPO / "services" / "admin-api"))
    from app.core.column_map import COLUMN_MAP, COLUMN_TYPES

    scan = json.loads(Path(args.scan_json).read_text(encoding="utf-8"))
    table_cols, skipped, meta = select_fields(scan)

    have = existing_columns()
    clean: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for table, cols in table_cols.items():
        for key, column, typ in cols:
            if column in have.get(table, set()) or column in COLUMN_MAP.get(table, {}).values():
                skipped.append("%s.%s：库内已有列 %s" % (table, key, column))
                continue
            known = COLUMN_TYPES.get(column)
            if known is not None and known != typ:
                skipped.append("%s.%s：column_map 里 %s 已是 %s，本次要 %s"
                               % (table, key, column, known, typ))
                continue
            clean[table].append((key, column, typ))

    idx = indexes(clean, meta)
    (HERE / "01_add_columns.sql").write_text(add_columns_sql(clean), encoding="utf-8")
    (HERE / "02_backfill.sql").write_text(backfill_sql(clean), encoding="utf-8")
    (HERE / "03_indexes.sql").write_text(indexes_sql(idx), encoding="utf-8")
    SPEC_OUT.write_text(json.dumps({
        "schema": SCHEMA,
        "generated_by": "build_batch_d.py",
        "source_scan": Path(args.scan_json).name,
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
