# 027-R3 批次 C：时间 / 数值字段扁平化（103 列 / 48 表）

批次 A/B 落地后按 r3 口径复查全库，结论见 [`../batch-ab/next-round-report.md`](../batch-ab/next-round-report.md)
（249 个可落地字段 / 65 表）。本轮吃第一刀：**档1 全部（有 `doc #>` 表达式索引作查询证据）**
**加上档2/档3 里的时间与数值字段**，纯文本留给批次 D，避免一次动太多。

产物同源，`01/02/03` 三个 SQL 与 `batch_c_spec.json` 由 [`build_batch_c.py`](./build_batch_c.py)
一次生成，保证「库里有列」⇔「`COLUMN_MAP` 里有映射」。

## 1. 规模

| 项 | 数量 |
| --- | --- |
| 新增列 | 103 |
| 涉及表 | 48 |
| 新增索引 | 55（唯一 9 / 普通 46） |
| 回填出的非空值 | 7,192 |
| `COLUMN_MAP` 表数 | 60 → 78 |
| `COLUMN_MAP` 键数 | 553 → 656 |
| `COLUMN_TYPES` 列名 | 237 → 293 |

类型分布：TEXT 61、TIMESTAMPTZ 18、INTEGER 10、BIGINT 4、BOOLEAN 8、DOUBLE PRECISION 2。

| 表 | 列数 | 新增列 | 新增索引 |
| --- | --- | --- | --- |
| `admin_account_groups` | 1 | `code` | — |
| `admin_accounts` | 2 | `group_code`, `is_protected` | `bc_aa_is_protected` |
| `admin_model_groups` | 1 | `name` | — |
| `admin_model_instances` | 1 | `group_id` | — |
| `admin_model_providers` | 1 | `code` | — |
| `admin_recovery_tokens` | 2 | `expires_at`, `used` | `bc_art_expires_at`, `bc_art_used` |
| `admin_sessions` | 2 | `backfilled_at`, `revoked_at` | `bc_as_backfilled_at`, `bc_as_revoked_at` |
| `agent_kernel_bindings` | 4 | `binding_id`, `conversation_id`, `current`, `user_id` | `bc_akb_binding_id_uq`, `bc_akb_conversation_id`, `bc_akb_current` |
| `autonomy_matrix` | 1 | `cell` | `bc_am_cell` |
| `chat_messages` | 2 | `message_id`, `seq` | `bc_cm_message_id_uq` |
| `chat_sessions` | 2 | `message_count`, `next_message_seq` | — |
| `document_jobs` | 5 | `attempts`, `finished_at`, `progress`, `started_at`, `status` | `bc_dj_finished_at`, `bc_dj_started_at`, `bc_dj_status` |
| `dsh_plugin_installations` | 2 | `engine`, `name` | — |
| `employees` | 3 | `creator_id`, `name`, `status` | `bc_e_status` |
| `end_user_org_relations` | 1 | `is_primary` | `bc_euor_is_primary` |
| `enterprise_action_receipts` | 2 | `action_id`, `idempotency_key` | `bc_ear_action_id_uq`, `bc_ear_idempotency_key_uq` |
| `enterprise_session_approval_grants` | 6 | `conversation_id`, `grant_id`, `profile_version`, `scope_key`, `status`, `user_id` | `bc_esag_conversation_id`, `bc_esag_grant_id_uq`, `bc_esag_status` |
| `enterprise_tool_approvals` | 4 | `action_id`, `conversation_id`, `status`, `user_id` | `bc_eta_action_id_uq`, `bc_eta_conversation_id`, `bc_eta_status` |
| `enterprise_tool_audit` | 1 | `occurred_at` | `bc_eta_occurred_at` |
| `external_search_configs` | 2 | `enabled`, `last_test_at` | `bc_esc_enabled`, `bc_esc_last_test_at` |
| `external_tools` | 2 | `scope`, `type` | `bc_et_scope`, `bc_et_type` |
| `gate_events` | 1 | `occurred_at` | `bc_ge_occurred_at` |
| `gatekeeper_rules` | 1 | `kind` | `bc_gr_kind` |
| `kernel_event_inbox` | 3 | `cursor`, `event_id`, `kernel_session_id` | `bc_kei_event_id_uq` |
| `kernel_event_projections` | 4 | `event_id`, `message_id`, `ts`, `user_id` | `bc_kep_event_id_uq` |
| `knowledge_resources` | 1 | `size` | — |
| `memories` | 2 | `archived_at`, `last_accessed_at` | `bc_m_archived_at`, `bc_m_last_accessed_at` |
| `org_units` | 1 | `code` | — |
| `organizations` | 1 | `total_points` | — |
| `portal_listings` | 2 | `asset_key`, `asset_type` | `bc_pl_asset_type` |
| `position_role_migrations` | 1 | `completed_at` | `bc_prm_completed_at` |
| `position_roles` | 2 | `protected`, `system_key` | `bc_pr_protected` |
| `presence_heartbeats` | 1 | `last_beat` | — |
| `projects` | 3 | `status`, `user_id`, `workspace_id` | `bc_p_status`, `bc_p_workspace_id` |
| `runtime_profile_audit` | 1 | `occurred_at` | `bc_rpa_occurred_at` |
| `runtime_profile_versions` | 1 | `published_at` | `bc_rpv_published_at` |
| `scheduled_job_runs` | 3 | `dispatch_lease_until`, `owner_user_id`, `scheduled_for` | `bc_sjr_dispatch_lease_until`, `bc_sjr_scheduled_for` |
| `scheduled_jobs` | 2 | `owner_user_id`, `run_at` | `bc_sj_run_at` |
| `skill_packages` | 3 | `digest`, `owner_id`, `owner_scope` | `bc_sp_owner_scope` |
| `skill_quality_metrics` | 2 | `successful_calls`, `total_calls` | — |
| `skills` | 3 | `enabled`, `package_slug`, `source_kind` | `bc_s_enabled`, `bc_s_source_kind` |
| `system_audit_logs` | 3 | `module`, `occurred_at`, `result` | `bc_sal_module`, `bc_sal_occurred_at`, `bc_sal_result` |
| `system_bootstrap` | 1 | `completed` | — |
| `token_usage_logs` | 3 | `request_id`, `session_id`, `trace_id` | `bc_tul_request_id_uq` |
| `trust_ratings` | 4 | `asset_key`, `asset_type`, `level`, `score` | `bc_tr_asset_type`, `bc_tr_level` |
| `user_quota_policies` | 1 | `quota_tokens` | — |
| `user_skills` | 4 | `draft_updated_at`, `package_slug`, `source_kind`, `user_id` | `bc_us_draft_updated_at`, `bc_us_source_kind` |
| `user_token_allocation_logs` | 2 | `after_quota_tokens`, `delta_tokens` | — |

列名统一 snake_case（`document_jobs` 的 `startedAt`/`finishedAt` → `started_at`/`finished_at`，
其余驼峰 key 同理）。

## 2. 入选规则

1. `next-round-scan.json` 里分档为档1 的全收（这些 key 已有 `doc #>` 表达式索引，说明查询真在以它过滤）；
2. 档2/档3 只收形态为时间或数值的（`TEXT` 留给批次 D）；
3. 排除 `bw_probe*` 四条测试残留表（只列待确认，不删不加列）；
4. 排除 `admin_sessions.last_activity_at`——写入侧 `middleware/timeout.py` 写 epoch 整数、
   `admin_session_repository.py` 写 `datetime.now()`，任何列类型都会让一条路径 cast 失败，
   详见 [`../batch-ab/README.md`](../batch-ab/README.md) §4；
5. 排除与基础列同名的 `document_jobs.createdAt`/`updatedAt`（`created_at`/`updated_at` 是表自身的
   Mongo 时间戳外化，语义不同，交给后续单表专项处理）。

## 3. 类型决策

| 类型 | 依据 |
| --- | --- |
| `TIMESTAMPTZ` ×18 | 值有二形态：ISO 字符串（`^YYYY-MM-DD[ T]HH:MM`）与 10 位 epoch 秒（含小数）。回填拆两条 UPDATE，各带形态正则，互不污染 |
| `INTEGER` ×10 | 取值上界实测 ≤ 2.1e9（`knowledge_resources.size` 2,231,400、`user_quota_policies.quota_tokens` 1e8、`kernel_event_inbox.cursor` 185） |
| `BIGINT` ×4 | `kernel_event_projections.ts` 本身是 13 位 epoch 毫秒；另三处实测超 `INTEGER` 上界而**从 INTEGER 升级**：`organizations.total_points` 1e10、`user_token_allocation_logs.after_quota_tokens` 1e10、`user_token_allocation_logs.delta_tokens` 1e10 |
| `DOUBLE PRECISION` ×2 | `trust_ratings.score`（0–5 小数）、`presence_heartbeats.last_beat`（`time.monotonic()` 秒值，见 §8 风险 1） |
| `BOOLEAN` ×8 | doc 里只有 `true`/`false` 字面量；回填条件 `IN ('true','false')`，不靠 `::boolean` 兜底 |
| `TEXT` ×61 | 档1 里被查询索引过的字符串键（id、code、status、digest 等） |

回填一律只填 `列 IS NULL` 且带形态正则，非法/历史异形值跳过而不是让整条语句失败，
因此三条 SQL 都可重跑。

## 4. 索引策略

统一前缀 `bc_<表缩写>_<列>`，超 60 字符截断（实际最长 27 字符）。

- **UNIQUE 9 条**：只给实体主键 / 幂等键（`binding_id`、`message_id`、`action_id`、
  `idempotency_key`、`grant_id`、`event_id`、`request_id`）且实测「非空行数 == 不同值数」
  才加唯一。`conversation_id`、`workspace_id` 这类外键引用**降级为普通 `(tenant_id, 列)`**：
  加 UNIQUE 后同一会话第二条审批（或同一 workspace 第二个 project）立刻 500。
- **普通 46 条**：状态/类型类（`status`/`type`/`kind`/`level`/`scope`/`result`/`enabled`/
  `protected`/`is_primary`/`cell`/`source_kind`/`owner_scope`/`asset_type` 等）与全部时间列，
  一律 `(tenant_id, 列)` 复合——读路径几乎都带租户前缀。
- 既有 `doc #>` 表达式索引**不删**，与新列索引并存。
- 表缩写可能碰撞：`enterprise_tool_approvals` 与 `enterprise_tool_audit` 都是 `eta`，
  靠列名后缀区分（`bc_eta_action_id_uq` / `bc_eta_occurred_at`）。`build_batch_c.py`
  已断言 55 个索引名互不相同；后续批次加列前需复查缩写。

## 5. 执行记录

环境：ServBay PostgreSQL 18.7（`psql -h 127.0.0.1 -p 5432 -U cooper -d cooper`），schema `public`。

前置备份（会话临时目录，随会话删除）：`$PI_SCRATCH_DIR/pre_batch_c.dump`，`pg_dump -Fc`
全库 9.8MB / 172 张表数据。

```bash
for f in 01_add_columns 02_backfill 03_indexes; do
  psql -h 127.0.0.1 -p 5432 -U cooper -d cooper -v ON_ERROR_STOP=1 -1 -q -f $f.sql
done
```

三步均 `exit=0`（记录在同名 `.rerun.log`）。

校验（[`verify_batch_c.py`](./verify_batch_c.py)，读 `batch_c_spec.json` 反查库）：

```
spec: batch-c/batch_c_spec.json
列缺失: 无
类型不符: 无
索引缺失: 无
唯一索引重复: 无
回填残差: 0
列总数: 103 表数: 48 索引数: 55
```

回填覆盖率抽样：`kernel_event_inbox` 3 列各 355 行满值、`system_audit_logs` 3 列各 407 行、
`token_usage_logs` 3 列各 305 行、`kernel_event_projections` 4 列各 175 行、
`agent_kernel_bindings` 4 列各 103 行；合计 7,192 个非空值。

映射补丁（复用批次 A/B 的脚本，`--spec` 指定本批次清单）：

```bash
python3 ../batch-ab/apply_column_map.py \
  --spec specs/027-mongo-to-panweidb-migration/r3-flatten/batch-c/batch_c_spec.json
# COLUMN_MAP 新增表 18、新增键 103；COLUMN_TYPES 新增列名 56
# 三副本 md5=e009003c1013799d2c6d9c5c4bd45690 表=78 类型=293
```

幂等：重跑本批次与批次 A/B 的 spec 都是「新增 0/0/0」，md5 不变。

回归：

- `services/admin-api` 的 `test_pg_compat.py` + `test_security_session_timeout.py` +
  `test_token_lifecycle.py` → **153 passed**。表数不变量 60 → 78；
- `test_read_path_merges_columns_over_doc` 的样例行插入 `message_count`/`next_message_seq`，
  因为 `chat_sessions` 的映射条目变多，`_column_entries()` 的 doc_key 排序位置后移。

读路径冒烟 + 索引可用性（[`smoke_read_c.py`](./smoke_read_c.py)，走真实 `get_db()` + `PgCollection`）：

```
system_audit_logs    module       探针='auth'                 命中=True 读回='auth'
system_audit_logs    result       探针='success'              命中=True 读回='success'
token_usage_logs     model_name   探针='agnes-2.5-flash'      命中=True 读回='agnes-2.5-flash'
skill_packages       digest       探针='0449ee8e…f0588'       命中=True 读回一致
user_skills          package_slug 探针='mogo-builtin-skills-all' 命中=True 读回一致
trust_ratings        asset_type   探针='skill'                命中=True 读回='skill'
kernel_event_inbox   event_id     探针='a838420c-…'           命中=True 读回一致
agent_kernel_bindings binding_id  探针='akb-00adba1c-…'      命中=True 读回一致
--- EXPLAIN（enable_seqscan=off）---
bc_sal_module        命中  Index Cond: ((tenant_id='x') AND (module='role'))
bc_sjr_scheduled_for 命中  Index Cond: ((tenant_id='x') AND (scheduled_for > now()))
bc_dj_status         命中  Index Cond: ((tenant_id='x') AND (status='queued'))
bc_kei_event_id_uq   命中  Index Cond: (event_id='e')
```

`system_audit_logs` 读回 15 键、`trust_ratings` 读回 16 键，未扁平化的键仍从 `doc` 兜底读到，
doc 退化路径未破坏。

## 6. 本轮跳过（6 条 + 1 条差异）

| (表, key) | 原因 |
| --- | --- |
| `admin_sessions.last_activity_at` | 写入侧形态二义（epoch 整数 vs `datetime`），暂缓 |
| `bw_probe2.v` / `bw_probe3.v` / `bw_probe_dbg.v` / `bw_probe_dbg2.v` | 测试残留表，只列待确认，不删不加列 |
| `document_jobs.createdAt` / `updatedAt` | 与基础列 `created_at`/`updated_at` 同名但语义不同 |

## 7. 回滚

一轮生成回滚清单（倒序执行：先索引后列）：

```bash
python3 - <<'PY'
import json
s = json.load(open("batch_c_spec.json"))
for i in s["indexes"]:
    print('DROP INDEX IF EXISTS public."%s";' % i["name"])
for t, rows in s["tables"].items():
    for r in rows:
        print('ALTER TABLE public."%s" DROP COLUMN IF EXISTS "%s";' % (t, r["column"]))
PY
```

代码回退：

```bash
git checkout services/{admin-api,chat-api,document-parser}/app/core/column_map.py
```

整库/整表恢复用备份（`$PI_SCRATCH_DIR/pre_batch_c.dump`，会话结束即删，需长期保留请先另存）：

```bash
/Applications/ServBay/bin/pg_restore -h 127.0.0.1 -p 5432 -U cooper -d cooper \
  --data-only --table=<表名> pre_batch_c.dump
```

DROP COLUMN 会连带删掉该列上的索引，索引清单只在「先删索引」时才需要单独跑。

## 8. 已知风险与下一轮

1. **`presence_heartbeats` 的时间语义**：`co_presence.py:42` 用 `time.monotonic()` 当 `beat`，
   同一条 `$set` 还把 `updated_at` 也写成这个浮点值——`last_beat` 本轮按 `DOUBLE PRECISION`
   落列（与写入一致），但 `updated_at` 是基础列 `TIMESTAMPTZ`，这条写入在 PG 后端仍会 cast 失败。
   这是**既有缺陷**（与本轮无关，本轮只保证新列不放大它），需业务侧决定改用 wall-clock
   还是给 `presence_heartbeats` 保留 doc 存储。
2. **批次 D 候选**：复查结论的 249 个字段里本轮吃掉 103 个，剩余 146 个几乎全是 `TEXT`
   （档1 的字符串键 + 档2/3 高频字符串），另有 183 个待定、185 个不建议（嵌套 104 / 空值 69 /
   大文本 10 / 形态混杂 2）。批次 D 建议按「有既有代码写入点」优先，避免再出现
   `last_activity_at` 这类多形态键。
3. **`pg_compat.py` 三副本漂移**：`scripts/pg/sync_pg_compat.py --check` 仍报 chat-api /
   document-parser 漂移（75 行 diff，属并行会话在途工作），与本批次无关；
   本轮的 `column_map.py` 三副本由 `apply_column_map.py` 自行同步并校验 md5。
