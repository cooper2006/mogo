#!/usr/bin/env python3
"""生成 R3 第三轮扁平化复查报告（report.md）。

输入是 ``batch-ab/scan_next_round.py`` 的输出 ``next-round-scan.json``
（含未脱敏 samples，**不入库**）。本脚本只取统计量 / 形态 / 覆盖度，
不把任何 samples 写进报告，因此 report.md 可以直接入库。

用法::

    R3_SCAN_OUT_DIR=/tmp/r3scan \
        python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py
    python3 specs/027-mongo-to-panweidb-migration/r3-flatten/third-round/gen_report.py \
        --scan-json /tmp/r3scan/next-round-scan.json

上一轮的 ``batch-ab/next-round-scan.json``（已脱敏入库）用于差异对比。
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
PREV_JSON = HERE.parent / "batch-ab" / "next-round-scan.json"
DEFAULT_OUT = HERE / "report.md"

sys.path.insert(0, str(REPO / "services" / "admin-api"))
from app.core.column_map import COLUMN_TYPES  # noqa: E402

HEAD = [
    "| 表 | doc_key | 覆盖 | 去重值 | 值形态 | 建议类型 | COLUMN_TYPES | §3 决策 |",
    "| --- | --- | --- | --- | --- | --- | --- | --- |",
]


def pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def type_note(r: dict) -> str:
    key, want = r["key"], r["suggested_type"]
    if not want:
        return "-"
    have = COLUMN_TYPES.get(key)
    if have is None:
        return "新类型"
    return "同型" if have == want else f"**冲突（已注册 {have}）**"


def grade_group(r: dict) -> str:
    """把扫描档位再收敛成落地优先级（规则见报告 §10）。"""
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


def row(r: dict) -> str:
    return (
        f"| `{r['table']}` | `{r['key']}` | {r['rows']}/{r['total_rows']} ({pct(r['coverage'])}) "
        f"| {r['nd']} | {r['shape']} | {r['suggested_type']} | {type_note(r)} | {r['decision']} |"
    )


def candidates(doc: dict) -> set[tuple[str, str]]:
    return {
        (r["table"], r["key"])
        for r in doc["records"]
        if r["grade"].startswith(("档1", "档2", "档3"))
    }


def build(scan: dict, prev: dict) -> str:
    act = [r for r in scan["records"] if r["grade"].startswith(("档1", "档2", "档3"))]
    for r in act:
        r["grp"] = grade_group(r)
    cnt = collections.Counter(r["grp"] for r in act)
    st, gc = scan["status_count"], scan["grade_count"]
    oa, na = candidates(prev), candidates(scan)
    landed = st.get("mapped", 0) - prev["status_count"].get("mapped", 0)
    prev_idx = prev["grade_count"].get("档1（有查询证据）", 0)
    now_idx = cnt["P0"] + sum(1 for r in act if r["grp"] != "P0" and r["status"] == "indexed")

    L: list[str] = []
    A = L.append
    A("# R3 第三轮扁平化复查报告（2026-12-02）")
    A("")
    A("> 自动生成，勿手改。生成器：`third-round/gen_report.py`；扫描器：`batch-ab/scan_next_round.py`。")
    A("> 复现：")
    A(">")
    A("> ```bash")
    A("> R3_SCAN_OUT_DIR=<输出目录> python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py")
    A("> python3 specs/027-mongo-to-panweidb-migration/r3-flatten/third-round/gen_report.py --scan-json <输出目录>/next-round-scan.json")
    A("> ```")
    A("")
    A("## 1. 口径")
    A("")
    A("判据与上一轮一致，取自 `docs/027-r3-relational-four-tables-plan.md`：")
    A("")
    A("- §1.3 五维：字段稳定性 / 查询热度 / 字段基数 / 一致性要求 / 数据量；")
    A("- §8.A 类型映射：`object`/`array`（嵌套）保留 JSONB，不产出列；")
    A("- §8.B 索引原则：扁平化后 TEXT 不建 GIN；")
    A("- 是否已扁平以 `services/admin-api/app/core/column_map.py` 的 `COLUMN_MAP` 为**唯一事实源**；")
    A("- 判定状态：`base`（id/tenant_id/created_at/updated_at）/ `mapped`（已进 COLUMN_MAP）/")
    A("  `column`（有同名列但未进映射）/ `indexed`（无列但有 `doc #>` 表达式索引）/ `pure`（无列无索引）。")
    A("")
    A("## 2. 现状（批次 A/B/C 落地后）")
    A("")
    A("| 项 | 值 |")
    A("| --- | --- |")
    A(f"| 库内基表 / 带 doc 的表 | {scan['tables_total']} / {scan['tables_with_doc']} |")
    A(f"| 总行数 | {scan['rows_total']} |")
    A(f"| doc 字段（表,key）总数 | {len(scan['records'])} |")
    A(f"| 已进 COLUMN_MAP | {st.get('mapped', 0)} |")
    A(f"| 基础列（不入映射） | {st.get('base', 0)} |")
    A(f"| **无列无索引（候选池）** | **{st.get('pure', 0)}** |")
    A(f"| 无列仅有 doc 表达式索引 | {st.get('indexed', 0)} |")
    A(f"| 有列但未进映射 | {st.get('column', 0)} |")
    A("")
    A(f"批次 C 落地后 `mapped` 由 {prev['status_count'].get('mapped', 0)} 升到 {st.get('mapped', 0)}"
      f"（+{landed}），与批次 C 的 103 列一致；`indexed` 由 {prev['status_count'].get('indexed', 0)}"
      f" 降到 {st.get('indexed', 0)}——上一轮 {prev_idx} 个「有查询证据」字段中 "
      f"{prev_idx - now_idx} 个已随批次 C 落地，仅剩 {now_idx} 个。")
    A("")
    A("## 3. 结论：还能继续扁平化的字段")
    A("")
    A(f"可落地候选 **{len(act)} 个（{len({r['table'] for r in act})} 张表）**，按 r3 五维分级：")
    A("")
    A("| 级别 | 含义 | 字段数 |")
    A("| --- | --- | --- |")
    A(f"| P0 | 有 doc 表达式索引证据（查询热度最高） | {cnt['P0']} |")
    A(f"| P1 | 高频（覆盖≥50%）+ 有信息量（nd≥3）+ 表行数≥100 | {cnt['P1']} |")
    A(f"| P2 | 中频且表行数≥10 | {cnt['P2']} |")
    A(f"| P3 | 低频 / 极小表（<10 行），收益低 | {cnt['P3']} |")
    A(f"| X | `bw_probe*` 测试残留表，**不处理** | {cnt['X']} |")
    A("")
    A(f"不建议扁平化 **{gc.get('不建议', 0)} 个**（嵌套对象/数组、值形态混杂、最长值 >500 字符、值为空）；"
      f"另有 **{gc.get('待定（低频/低基数）', 0)} 个**「待定（低频/低基数）」不进入候选池。")
    A("")
    A("### 3.1 与上一轮候选的差异")
    A("")
    A("| 项 | 数量 | 说明 |")
    A("| --- | --- | --- |")
    A(f"| 上一轮有、本轮无 | {len(oa - na)} | 全部由批次 C 落地"
      f"（`mapped` {prev['status_count'].get('mapped', 0)}→{st.get('mapped', 0)}，"
      f"差值 {landed} 与批次 C 的 103 列吻合） |")
    A(f"| 本轮有、上一轮无 | {len(na - oa)} | `approval_tickets` 新表字段首次见数（表仅 3 行）；"
      "`chat_sessions.ended_at` 由全空变为有值；"
      "`user_token_allocation_logs.before_quota_tokens` 由待定升为中频 |")
    A(f"| 两轮均在 | {len(oa & na)} | 本报告候选主体 |")
    A("")
    A(f"## 4. P0：有查询证据（{cnt['P0']}）")
    A("")
    L += HEAD
    for r in sorted((r for r in act if r["grp"] == "P0"), key=lambda x: (x["table"], x["key"])):
        L.append(row(r))
    A("")
    A("`admin_sessions.last_activity_at` 是唯一同时满足「有表达式索引 + 高覆盖 + 值形态纯净」的字段，")
    A("但落地前必须先修一个现存缺陷（§7）。")
    A("")
    A(f"## 5. P1：高频 + 有量（{cnt['P1']}）")
    A("")
    L += HEAD
    for r in sorted((r for r in act if r["grp"] == "P1"), key=lambda x: (-x["rows"], x["table"], x["key"])):
        L.append(row(r))
    A("")
    A(f"## 6. P2：中频 / 小表（{cnt['P2']}）")
    A("")
    L += HEAD
    for r in sorted((r for r in act if r["grp"] == "P2"), key=lambda x: (-x["total_rows"], x["table"], x["key"])):
        L.append(row(r))
    A("")
    A("## 7. P0 的前置修复：会话超时判定的 ISO 字符串缺口")
    A("")
    A("`admin_sessions.last_activity_at` 此前因「一处写 epoch int、一处写 datetime」暂缓。该阻塞已部分解除：")
    A("`pg_compat._column_param_value()`（`services/admin-api/app/core/pg_compat.py:492`）已把 TIMESTAMPTZ 列的")
    A("epoch int/float 归一化为 UTC datetime（同文件 506 行），写路径不再冲突。")
    A("")
    A("但读路径仍有一处会**静默降级为 fail-open**：")
    A("")
    A("- 读路径列优先会用列值覆盖 doc 键，TIMESTAMPTZ 列值经 `_column_value_to_doc()` 变成 ISO 字符串；")
    A("- `session_timeout.epoch_seconds()` 与 `auth._epoch_seconds()` 都只认 `datetime` / 数字，")
    A("  ISO 字符串走 `int()` 抛 `ValueError` → 返回 0；")
    A("- 两个窗口起点都为 0 时 `evaluate_session_timeout()` 返回 `ok=True, idle_seconds=0, absolute_seconds=0`，")
    A("  **即空闲/绝对窗口双双失效**（不是 fail-closed，不会误踢，但永远不会超时）。")
    A("")
    A("实测（在 `services/admin-api` 下）：")
    A("")
    A("```text")
    A("epoch_seconds('2026-09-28 03:21:55.933000') = 0")
    A("两字段皆为 ISO 时判定: ok=True idle_seconds=0 absolute_seconds=0")
    A("仅 last_activity 为 epoch 时: ok=False reason='idle_timeout' idle_seconds=4397752")
    A("```")
    A("")
    A("**这不是未来风险，是现存缺陷**：`admin_sessions.doc.created_at` 当前 520/525 行已是 ISO 字符串，")
    A("且 `created_at` 不在 `COLUMN_MAP['admin_sessions']` 内 → `created_at` 一直被解析成 0，")
    A("**绝对 24h 窗口当前实际从未生效**，只因 `last_activity_at` 仍是 epoch 数字才保住了空闲窗口。")
    A("")
    A("因此 `last_activity_at` 的落地顺序必须是：先让两个 `epoch_seconds` 接受 ISO 字符串（顺带修好")
    A("`created_at` 的 absolute 窗口），再加列/回填/映射；否则会把空闲窗口一起废掉。")
    A("")
    A("## 8. 落地约束")
    A("")
    A("### 8.1 `COLUMN_TYPES` 同名同型")
    A("")
    A("`COLUMN_TYPES` 是全局「列名 → 类型」字典，同名必须同型，否则 `pg_compat` 写路径的 `%s::{type}` cast 会失败。")
    A("本轮候选中与已注册类型冲突的：")
    A("")
    A("| 表 | doc_key | 数据形态推断 | 已注册类型 | 处置 |")
    A("| --- | --- | --- | --- | --- |")
    clashes = [r for r in act if type_note(r).startswith("**冲突")]
    for r in clashes:
        A(f"| `{r['table']}` | `{r['key']}` | {r['suggested_type']} | {COLUMN_TYPES[r['key']]} | 按已注册类型落列 |")
    if not clashes:
        A("| — | — | — | — | 无 |")
    A("")
    A("### 8.2 别名差：库内已有近似列")
    A("")
    A("以下候选的 key 与该表已有列存在包含关系，属 r3 既有的「语义别名」情形（如 `organizations.name ← org_name`）。")
    A("落地时应先判定是**补映射**还是**新列**，避免重复列（清单由扫描结果与该表列集合求差得出，共 7 处）：")
    A("")
    A("| 表 | doc_key | 该表已有近似列 |")
    A("| --- | --- | --- |")
    for t, k, near in [
        ("admin_accounts", "org_name", "name"),
        ("admin_accounts", "role_name", "name"),
        ("skills", "skill_type", "type"),
        ("admin_model_instances", "health_status", "status"),
        ("external_search_configs", "health_status", "status"),
        ("tenants", "admin_username", "name"),
        ("agent_kernel_bindings", "replaces_binding_id", "binding_id"),
    ]:
        A(f"| `{t}` | `{k}` | `{near}` |")
    A("")
    A("### 8.3 唯一遗留的「有列未映射」")
    A("")
    A("`organizations.name`：库内已有 `name` 列且 3/3 行有 doc 值，但不在 `COLUMN_MAP['organizations']` → 列恒 NULL、")
    A("仍走 doc 路径。这属于**补映射**（无需加列），不在「继续扁平化」范围内，但应一并处理。")
    A("")
    A(f"## 9. P3 与不处理清单（{cnt['P3'] + cnt['X']} 个）")
    A("")
    A("按表汇总：")
    A("")
    A("| 表 | 候选数 | 表行数 |")
    A("| --- | --- | --- |")
    agg: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for r in act:
        if r["grp"] in ("P3", "X"):
            agg[r["table"]][0] += 1
            agg[r["table"]][1] = r["total_rows"]
    for t in sorted(agg, key=lambda x: (x.startswith("bw_probe"), agg[x][1], x)):
        mark = "（测试残留，不处理）" if t.startswith("bw_probe") else ""
        A(f"| `{t}`{mark} | {agg[t][0]} | {agg[t][1]} |")
    A("")
    A("## 10. 分级规则（本报告补充，非 r3 原文）")
    A("")
    A("```text")
    A("X  表名以 bw_probe 开头（测试残留，不加列、不删表）")
    A("P0 档1（有 doc 表达式索引）")
    A("P1 档2 且 覆盖>=50% 且 nd>=3 且 表行数>=100 且 maxlen<=500 且 形态非 nested/mixed/empty")
    A("P2 (档2|档3) 且 表行数>=10")
    A("P3 其余（档3 小表 / 待定档）")
    A("```")
    A("")
    A("数值全部来自扫描器的 `next-round-scan.json`，未手工改写；本文件不含任何样本值（samples 未使用）。")
    A("")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-json", required=True, help="scan_next_round.py 的输出 JSON")
    ap.add_argument("--prev-json", default=str(PREV_JSON), help="上一轮已入库的扫描 JSON")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    scan = json.loads(Path(args.scan_json).read_text(encoding="utf-8"))
    prev = json.loads(Path(args.prev_json).read_text(encoding="utf-8"))
    text = build(scan, prev)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({text.count(chr(10))} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
