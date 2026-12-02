#!/usr/bin/env python3
"""按 r3 口径复查当前库：还有哪些 doc 字段值得继续扁平化。

判据取自 `docs/027-r3-relational-four-tables-plan.md`：
- §1.3 扁平化判定维度（字段稳定性 / 查询热度 / 字段基数 / 一致性 / 数据量）；
- §3 全表决策（✅ 全平铺 / 🔶 部分平铺 / ❌ 保持 doc）；
- r3-flatten/README.md 的落地口径（同名列回填 + 语义映射，`COLUMN_MAP` 是"是否已扁平"的唯一事实源）。

对每个 (表, doc_key) 判定状态：
  base      基础列（id/tenant_id/created_at/updated_at）—— 不入映射
  mapped    已在 COLUMN_MAP（键 → 真实列），已扁平化
  column    库里有同名列但不在 COLUMN_MAP（r3 遗留 83 列，列恒 NULL 风险）
  indexed   无列，但有 `doc #>` / `doc ->>` 表达式索引（有查询证据，扁平化收益最高）
  pure      无列无索引（新增查询能力的候选）

再按值形态给出可落地的列类型：同一 key 混多种 JSON 类型、或者是对象/数组，一律不建议扁平化。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
PLAN = REPO / "docs/027-r3-relational-four-tables-plan.md"
OUT_DIR = Path(os.environ.get("R3_SCAN_OUT_DIR", str(Path(__file__).resolve().parent)))
OUT_MD = OUT_DIR / "next-round-report.md"
OUT_JSON = OUT_DIR / "next-round-scan.json"

PSQL = "/Applications/ServBay/bin/psql"
CONN = ["-h", "127.0.0.1", "-p", "5432", "-U", "cooper", "-d", "cooper"]
SEP = "\x1f"
BASE = {"id", "tenant_id", "created_at", "updated_at", "doc", "_id"}

ROW_RE = re.compile(r"^\|\s*\d+\s*\|\s*([a-z0-9_]+)\s*\|\s*(✅|🔶|❌)\s*\|(.*?)\|(.*?)\|(.*?)\|\s*$")
IDX_KEY_RE = re.compile(r"#?>>?\s*'\{?([a-z0-9_]+)")


def psql(sql: str) -> list[list[str]]:
    env = dict(os.environ, PGPASSWORD="ServBay.dev")
    proc = subprocess.run([PSQL, *CONN, "-At", "-F", SEP, "-f", "-"],
                          input=sql, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise SystemExit("psql 失败：%s" % proc.stderr[:800])
    return [ln.split(SEP) for ln in proc.stdout.splitlines() if ln]


def plan_decisions() -> dict[str, dict[str, str]]:
    """解析方案 §3 表格：表 → {decision, columns}。"""
    out: dict[str, dict[str, str]] = {}
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        m = ROW_RE.match(line)
        if not m:
            continue
        table, decision, cols = m.group(1), m.group(2), m.group(3)
        out[table] = {
            "decision": decision,
            "columns": cols.replace(",", " ").split(),
        }
    return out


def db_tables() -> dict[str, int]:
    rows = psql("""
SELECT table_name FROM information_schema.tables
 WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1;
""")
    names = [r[0] for r in rows]
    total = {}
    chunk = 40
    for i in range(0, len(names), chunk):
        part = names[i:i + chunk]
        sql = " UNION ALL ".join(
            "SELECT '%s', count(*) FROM public.\"%s\"" % (n, n) for n in part)
        for name, cnt in psql(sql + ";\n"):
            total[name] = int(cnt)
    return total


def doc_columns() -> dict[str, set[str]]:
    rows = psql("""
SELECT table_name, column_name FROM information_schema.columns
 WHERE table_schema='public' ORDER BY 1, ordinal_position;
""")
    cols: dict[str, set[str]] = defaultdict(set)
    for table, col in rows:
        cols[table].add(col)
    return cols


def doc_index_keys() -> dict[str, set[str]]:
    rows = psql("""
SELECT tablename, indexdef FROM pg_indexes
 WHERE schemaname='public' AND (indexdef LIKE '%doc #>%' OR indexdef LIKE '%doc ->>%');
""")
    idx: dict[str, set[str]] = defaultdict(set)
    for table, indexdef in rows:
        for key in re.findall(r"#?>>?\s*'\{?([a-z0-9_]+)", indexdef):
            idx[table].add(key)
    return idx


def key_stats(tables: list[str]) -> dict[str, dict[str, dict]]:
    """每表每 doc_key：出现行数 / 去重值数 / JSON 类型集合 / 样本。"""
    stats: dict[str, dict[str, dict]] = defaultdict(dict)
    chunk = 20
    for i in range(0, len(tables), chunk):
        part = tables[i:i + chunk]
        sql = " UNION ALL ".join(
            """
SELECT '%s', key, count(*), count(DISTINCT val),
       jsonb_agg(DISTINCT jsonb_typeof(value))::text,
       max(length(val)),
       substr(string_agg(DISTINCT left(val, 80), '¦'), 1, 600)
  FROM (SELECT j.key, j.value,
               replace(replace(replace(j.value #>> '{}',
                       chr(10), ' '), chr(13), ' '), chr(9), ' ') AS val
          FROM public."%s" x, LATERAL jsonb_each(x.doc) j) kv
 GROUP BY key""" % (t, t) for t in part)
        for table, key, n, nd, types, maxlen, samples in psql(sql + ";\n"):
            stats[table][key] = {
                "n": int(n),
                "nd": int(nd),
                "maxlen": int(maxlen or 0),
                "types": json.loads(types),
                "samples": [s for s in (samples or "").split("¦") if s][:14],
            }
    return stats


ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", re.I)
HEX_RE = re.compile(r"^[0-9a-f]{16,}$", re.I)
INT_RE = re.compile(r"^-?\d+$")
FLOAT_RE = re.compile(r"^-?\d+\.\d+$")


def shape(stat: dict) -> tuple[str, str]:
    """(形态标签, 建议列类型)。形态多义/嵌套返回 ('mixed'|'nested', '')。"""
    types = set(stat["types"])
    if types & {"object", "array"}:
        return "nested", ""
    types.discard("null")  # 部分行是 null 不算类型混用
    if not types:
        return "empty", ""
    if len(types) > 1:
        return "mixed", ""
    samples = [s for s in stat["samples"] if s != ""]
    if not samples:
        return "empty", ""
    hits: Counter[str] = Counter()
    for s in samples:
        if ISO_RE.match(s):
            hits["time_iso"] += 1
        elif INT_RE.match(s) or FLOAT_RE.match(s):
            head = s.split(".")[0].lstrip("-")  # epoch 前缀：16xx–23xx 秒级
            if len(head) == 13 and head[:2] in ("12", "13", "14", "15", "16", "17"):
                hits["epoch_ms"] += 1
            elif len(head) in (10, 11) and head[:2] in (
                    "16", "17", "18", "19", "20", "21", "22", "23"):
                hits["epoch_s"] += 1
            else:
                hits["int" if INT_RE.match(s) else "float"] += 1
        elif UUID_RE.match(s):
            hits["uuid"] += 1
        elif s in ("true", "false"):
            hits["bool"] += 1
        elif HEX_RE.match(s):
            hits["hex"] += 1
        elif len(s) > 200:
            hits["long_text"] += 1
        else:
            hits["short_text"] += 1
    top, count = hits.most_common(1)[0]
    # 文本字段混杂（32 位 hex id / 短枚举 / "null"）是常态，只有强类型（时间、数值、布尔）
    # 才要求样本 ≥90% 一致，否则落 TEXT 而不是判成"不可扁平化"。
    if top not in ("short_text", "hex", "uuid") and count / len(samples) < 0.9:
        return "mixed", ""
    if top == "short_text":
        return "short_text", "TEXT"
    return top, {
        "time_iso": "TIMESTAMPTZ",
        "epoch_ms": "BIGINT",
        "epoch_s": "TIMESTAMPTZ",
        "int": "INTEGER",
        "float": "DOUBLE PRECISION",
        "bool": "BOOLEAN",
        "uuid": "TEXT",
        "hex": "TEXT",
        "long_text": "TEXT",
        "short_text": "TEXT",
    }[top]


def main() -> int:
    sys.path.insert(0, str(REPO / "services/admin-api"))
    from app.core.column_map import COLUMN_MAP

    plan = plan_decisions()
    totals = db_tables()
    cols = doc_columns()
    idx = doc_index_keys()
    with_doc = sorted(t for t in totals if "doc" in cols.get(t, set()))
    stats = key_stats(with_doc)

    records = []
    for table in with_doc:
        mapped = COLUMN_MAP.get(table, {})
        for key, stat in sorted(stats.get(table, {}).items()):
            if key in BASE:
                status = "base"
            elif key in mapped:
                status = "mapped"
            elif key in cols.get(table, set()):
                status = "column"
            elif key in idx.get(table, set()):
                status = "indexed"
            else:
                status = "pure"
            shape_name, col_type = shape(stat)
            records.append({
                "table": table,
                "key": key,
                "status": status,
                "rows": stat["n"],
                "total_rows": totals[table],
                "coverage": round(stat["n"] / totals[table], 3) if totals[table] else 0,
                "nd": stat["nd"],
                "types": stat["types"],
                "maxlen": stat["maxlen"],
                "shape": shape_name,
                "suggested_type": col_type,
                "decision": plan.get(table, {}).get("decision", "（027 后新增表，不在 §3 表内）"),
                "samples": stat["samples"][:4],
            })

    # 分档：只对尚无列的 key 给建议
    def grade(r: dict) -> str:
        if r["status"] not in ("indexed", "pure"):
            return "-"
        if r["shape"] in ("nested", "mixed", "empty"):
            return "不建议"
        if r["maxlen"] > 500:
            return "不建议（大文本）"
        if r["nd"] <= 1 and (not r["samples"] or r["samples"][0] == ""):
            return "不建议"
        if r["status"] == "indexed":
            return "档1（有查询证据）"
        if r["coverage"] >= 0.5 and r["nd"] >= 3:
            return "档2（高频有信息量）"
        if r["coverage"] >= 0.3 and r["nd"] >= 2:
            return "档3（中频）"
        return "待定（低频/低基数）"

    for r in records:
        r["grade"] = grade(r)

    actionable = [r for r in records if r["grade"].startswith(("档1", "档2", "档3"))]
    summary: Counter[str] = Counter()
    for r in records:
        summary["不建议" if r["grade"].startswith("不建议") else r["grade"]] += 1
    status_count = Counter(r["status"] for r in records)
    by_table: dict[str, list[dict]] = defaultdict(list)
    for r in actionable:
        by_table[r["table"]].append(r)

    OUT_JSON.write_text(json.dumps({
        "generated_from": str(PLAN.relative_to(REPO)),
        "db": "servbay/postgres cooper.public",
        "tables_total": len(totals),
        "tables_with_doc": len(with_doc),
        "rows_total": sum(totals.values()),
        "status_count": status_count,
        "grade_count": summary,
        "plan_tables": len(plan),
        "actionable_tables": len(by_table),
        "actionable_keys": len(actionable),
        "records": records,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    order = ["档1（有查询证据）", "档2（高频有信息量）", "档3（中频）"]
    lines = [
        "# 下一轮可扁平化字段复核（按 r3 口径）",
        "",
        "> 自动生成，勿手改：`python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py`",
        "",
        "判据来自 `docs/027-r3-relational-four-tables-plan.md` §1.3（字段稳定性 / 查询热度 / 字段基数 /",
        "一致性 / 数据量）与 §3 全表决策；「是否已扁平」以 `app/core/column_map.py` 的 `COLUMN_MAP` 为准。",
        "",
        "## 现状",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| 方案 §3 表数 | %d |" % len(plan),
        "| 库内基表 / 带 doc 的表 | %d / %d |" % (len(totals), len(with_doc)),
        "| 总行数 | %d |" % sum(totals.values()),
        "| doc 字段（表,key）总数 | %d |" % len(records),
        "| 已进 COLUMN_MAP | %d |" % status_count.get("mapped", 0),
        "| 有列但未进映射（r3 遗留） | %d |" % status_count.get("column", 0),
        "| 无列仅有 doc 表达式索引 | %d |" % status_count.get("indexed", 0),
        "| 无列无索引 | %d |" % status_count.get("pure", 0),
        "",
        "## 建议分档（仅统计尚无列的 key）",
        "",
        "| 档位 | 字段数 |",
        "| --- | --- |",
    ]
    for g in order + ["不建议", "待定（低频/低基数）"]:
        lines.append("| %s | %d |" % (g, summary.get(g, 0)))
    lines += ["| 合计可落地 | **%d**（%d 张表） |" % (len(actionable), len(by_table)), ""]

    for g in order:
        rows = [r for r in actionable if r["grade"] == g]
        if not rows:
            continue
        lines += ["## %s：%d 个字段" % (g, len(rows)), "",
                  "| 表 | doc_key | 覆盖 | nd | 最长值 | 值形态 | 建议类型 | §3 决策 | 样本 |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in sorted(rows, key=lambda x: (-x["coverage"], x["table"], x["key"])):
            lines.append("| `%s` | `%s` | %d/%d (%.0f%%) | %d | %d | %s | %s | %s | %s |" % (
                r["table"], r["key"], r["rows"], r["total_rows"],
                r["coverage"] * 100, r["nd"], r["maxlen"], r["shape"],
                r["suggested_type"], r["decision"],
                " / ".join(s[:28] for s in r["samples"][:2]).replace("|", "\\|")))
        lines.append("")

    skipped = [r for r in records
               if r["grade"].startswith("不建议") and r["status"] in ("indexed", "pure")]
    if skipped:
        lines += ["## 不建议扁平化：%d 个字段" % len(skipped), "",
                  "对象/数组值、强类型形态混杂（同一字段既存时间戳又存数字/文本）、超长文本"
                  "（最长值 > 500 字符），或值全为空/空串（扁平化后只能恒 NULL）。",
                  "", "| 表 | doc_key | 覆盖 | 最长值 | JSON 类型 | 原因 |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for r in skipped[:60]:
            lines.append("| `%s` | `%s` | %.0f%% | %d | %s | %s |" % (
                r["table"], r["key"], r["coverage"] * 100, r["maxlen"],
                ",".join(r["types"]),
                "嵌套" if r["shape"] == "nested" else
                ("值形态混杂" if r["shape"] == "mixed" else
                 ("大文本" if r["maxlen"] > 500 else "空值/空串为主"))))
        if len(skipped) > 60:
            lines.append("| … | 另有 %d 个 | | | | |" % (len(skipped) - 60))
        lines.append("")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("tables=%d with_doc=%d doc_keys=%d actionable=%d (%d tables) -> %s"
          % (len(totals), len(with_doc), len(records), len(actionable),
             len(by_table), OUT_MD.name))
    for g in order + ["不建议", "待定（低频/低基数）"]:
        print("  %-14s %d" % (g, summary.get(g, 0)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
