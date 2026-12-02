# 批次 D：第三轮复查 P0 + P1 落地

承接 `../third-round/report.md` 的分级结论，把 **P0（1 个）+ P1（19 个）= 20 个字段** 落成真实列、回填、索引与 `COLUMN_MAP` 映射。

批次 C 的 `build_batch_c.py` 已明确把「档2/档3 的纯文本留给批次 D」，本批即为该缺口。

## 1. 产物

| 文件 | 说明 |
| --- | --- |
| `build_batch_d.py` | 从第三轮扫描 JSON 选 P0+P1，产出下面三份 SQL 与 spec；分级规则与 `../third-round/gen_report.py` 的 `grade_group()` 一致 |
| `01_add_columns.sql` | 20 条 `ADD COLUMN`（DO 块查 `information_schema`，可重跑） |
| `02_backfill.sql` | doc → 列回填（带形态正则，非法值跳过而不是整条失败） |
| `03_indexes.sql` | 16 条索引（DO 块查 `pg_indexes`，可重跑） |
| `batch_d_spec.json` | 映射清单，供 `../batch-ab/apply_column_map.py --spec` 使用 |

生成：

```bash
R3_SCAN_OUT_DIR=/tmp/r3scan \
  python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py
python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-d/build_batch_d.py \
  --scan-json /tmp/r3scan/next-round-scan.json
```

落地（ServBay PG：`127.0.0.1:5432 / cooper`，`PGPASSWORD=ServBay.dev`）：

```bash
cd specs/027-mongo-to-panweidb-migration/r3-flatten/batch-d
for f in 01_add_columns.sql 02_backfill.sql 03_indexes.sql; do
  psql -h 127.0.0.1 -p 5432 -U cooper -d cooper -v ON_ERROR_STOP=1 -f "$f"
done
python3 ../batch-ab/apply_column_map.py --spec batch_d_spec.json
```

## 2. 落地清单（20 列 / 8 表 / 16 索引）

| 表 | doc_key = 列名 | 类型 | 覆盖 | 索引 |
| --- | --- | --- | --- | --- |
| `admin_sessions` | `last_activity_at` | TIMESTAMPTZ | 480/525 | `bd_as_last_activity_at`（单列 btree） |
| `admin_sessions` | `ip` | TEXT | 513/525 | `bd_as_ip` |
| `admin_sessions` | `user_agent` | TEXT | 514/525 | 不建（长文本） |
| `kernel_event_inbox` | `message_id` | TEXT | 2198/2198 | `bd_kei_message_id` |
| `kernel_event_projections` | `item_id` | TEXT | 1232/1248 | `bd_kep_item_id` |
| `token_usage_logs` | `intent` | TEXT | 379/382 | `bd_tul_intent` |
| `token_usage_logs` | `model_id` | TEXT | 379/382 | `bd_tul_model_id` |
| `token_usage_logs` | `stage` | TEXT | 379/382 | `bd_tul_stage` |
| `token_usage_logs` | `project_id` | TEXT | 236/382 | `bd_tul_project_id` |
| `token_usage_logs` | `request_title_en` | TEXT | 379/382 | 不建（长文本） |
| `token_usage_logs` | `request_title_zh` | TEXT | 379/382 | 不建（长文本） |
| `gate_events` | `reason` | TEXT | 251/251 | `bd_ge_reason` |
| `gate_events` | `risk_level` | TEXT | 48/251 | `bd_ge_risk_level` |
| `memories` | `l0_summary` | TEXT | 313/313 | 不建（长文本） |
| `memories` | `source_session_id` | TEXT | 313/313 | `bd_m_source_session_id` |
| `enterprise_action_receipts` | `profile_version` | TEXT | 220/220 | `bd_ear_profile_version` |
| `agent_kernel_bindings` | `model_instance_id` | TEXT | 108/108 | `bd_akb_model_instance_id` |
| `agent_kernel_bindings` | `preset_id` | TEXT | 108/108 | `bd_akb_preset_id` |
| `agent_kernel_bindings` | `profile_version` | TEXT | 108/108 | `bd_akb_profile_version` |
| `agent_kernel_bindings` | `replaces_binding_id` | TEXT | 99/108 | `bd_akb_replaces_binding_id` |

`profile_version` 在 3 张表同名同型（TEXT），满足 `COLUMN_TYPES` 的全局同名同型约束。

## 3. P0 的前置修复：`epoch_seconds` 认 ISO 字符串

`admin_sessions.last_activity_at` 此前因「一处写 epoch int、一处写 datetime」暂缓。写路径阻塞已由 `pg_compat._column_param_value()`
（`services/admin-api/app/core/pg_compat.py:492`，TIMESTAMPTZ 归一化在 506 行）解除。

真正的阻塞在读路径：列优先会用 TIMESTAMPTZ 列值覆盖 doc 键，`_column_value_to_doc()` 把它变成 ISO 字符串，
而 `epoch_seconds()` 只认 `datetime` / 数字 → `int()` 抛 `ValueError` → 返回 0 → 两个窗口起点同时退化成 0 →
`evaluate_session_timeout()` 返回 `ok=True`（超时判定静默 fail-open）。

本次修复：

- `services/{admin,chat}-api/app/security/session_timeout.py`：新增 `_iso_text_seconds()`，`epoch_seconds()` 增加 `str` 分支
  （先试数字字符串，再 `fromisoformat`，`Z` 归一，naive 按 UTC）；两副本主体逐字一致，仅保留各自 docstring 差异。
- `services/admin-api/app/api/routes/auth.py`：`_epoch_seconds()` 改为委托 `session_timeout.epoch_seconds`，
  消除「auth 侧按主机本地时区、session 侧按 UTC」的口径分裂。
- 新增单测 2 条：`test_epoch_seconds_parses_iso_strings`、`test_iso_string_session_does_not_fail_open`。

**这不仅是为批次 D 铺路**：`admin_sessions.doc.created_at` 当前 520/525 行已是 ISO 字符串且不在 `COLUMN_MAP` 内，
所以「绝对 24h 窗口」在本次修复前其实从未生效，只靠 `last_activity_at` 仍是 epoch 数字保住了空闲窗口。

## 4. 类型与索引决策

| 决策 | 取值 | 理由 |
| --- | --- | --- |
| 列类型 | 19 TEXT + 1 TIMESTAMPTZ | 扫描形态全为 `short_text`/`hex`/`epoch_s`；按 §8.A 映射 |
| 时间列索引 | 单列 btree | 时间范围/排序是最常见用法，`tenant_id` 前缀会削弱选择性 |
| 唯一索引 | **0 条** | `replaces_binding_id` 实测 99/99 唯一，但语义上不保证（多个绑定可指向同一旧绑定），UNIQUE 会让将来重复写入直接 500，故仅建普通复合索引 |
| 不建索引 | `l0_summary`、`user_agent`、`request_title_en`、`request_title_zh` | 长文本，索引页膨胀且无筛选价值 |
| 其余 TEXT | `(tenant_id, 列)` 复合 | 与批次 C 的降级口径一致 |
| 索引前缀 | `bd_` | 与 `ab_` / `bc_` 区分批次 |

## 5. 验证结果

| 检查 | 结果 |
| --- | --- |
| 三份 SQL 执行 | 全部 `ON_ERROR_STOP=1` 通过（`01` 20 条 DO、`02` 生效、`03` 16 条 DO） |
| `verify_batch_c.py batch_d_spec.json` | 列缺失 0 / 类型不符 0 / 索引缺失 0 / 唯一索引重复 0 / **回填残差 0** |
| 逐列非空 vs doc 有值 | 20 列全部相等，合计回填 **8,189** 个非空值 |
| `COLUMN_MAP` 三副本 | 78 表 / **676** 键（656+20）/ **309** 类型（293+16），md5 `470a877e8dca1f39a06116f762b41e23` 三处一致 |
| 读路径探针 | 17/17 字段「已映射且库内有值」 |
| 索引可用性（`enable_seqscan=off` + EXPLAIN） | **16/16** 命中对应索引名 |
| admin-api 单测 | `test_pg_compat.py` + `test_security_session_timeout.py` + `test_token_lifecycle.py` → **155 passed** |
| chat-api 单测 | `tests/test_security_session_timeout.py` → **19 passed** |
| `sync_pg_compat.py --check` | chat-api 一致；document-parser 漂移为**既有基线**（本轮未触碰 `pg_compat.py`） |

端到端 P0 链路实测（真实库 3 行）：

```text
last_activity=2026-12-02T05:53:36+00:00 -> epoch=1796190816, created_epoch=1796190782, verdict=ok
last_activity=2026-12-02T02:22:02+00:00 -> epoch=1796178122, created_epoch=1796176345, verdict=ok
last_activity=2026-12-02T02:06:46+00:00 -> epoch=1796177206, created_epoch=1796177206, verdict=ok
```

修复前这三行会全部落到 `epoch=0 / created_epoch=0`。

## 6. 回滚

```sql
-- 列（按表逐个）
ALTER TABLE public."admin_sessions" DROP COLUMN "last_activity_at";
-- 索引（先于列）
DROP INDEX IF EXISTS public."bd_as_last_activity_at";
```

`COLUMN_MAP` 回滚：删掉对应 `"key": "column"` 条目与 `COLUMN_TYPES` 中的新列名，
再把改动同步到另两副本（`apply_column_map.py` 的 `verify()` 会校验三副本 md5 一致）。

## 7. 本批未包含

| 项 | 原因 |
| --- | --- |
| P2（41 个）/ P3（89 个） | 中频或极小表，收益低于维护成本；见 `../third-round/report.md` §6、§9 |
| `bw_probe2/3/dbg/dbg2` 各 1 个候选 | 测试残留表，只登记不处理（不加列、不删表） |
| `approval_tickets` 6 个（新表仅 3 行） | 数据量为 3 行，等真实流量后再评估 |
| `organizations.name` 补映射 | 属「有列未映射」（补映射即可，无需加列），不在扁平化范围 |
| 7 处「别名差」建议 | 落地时需先判定补映射还是新列，留待人工确认 |
