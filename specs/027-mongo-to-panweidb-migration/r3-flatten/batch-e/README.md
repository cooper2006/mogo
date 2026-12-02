# 批次 E：第三轮复查 P2 + P3 落地

承接 `../third-round/report.md` 的分级结论，把 **P2（41 个）+ P3（89 个）= 130 个候选** 一次性扁平化。
批次 D 已落地 P0+P1（20 列），本批补齐第三轮复查里剩下的全部候选，`third-round/report.md` 的候选池至此清零。

实际落地 **128 列 / 44 表**：130 个候选里有 2 个是 camelCase 的 doc key（`document_jobs.createdAt` / `updatedAt`），
snake 之后撞上基础列 `created_at` / `updated_at`，按基础列处理，不再建同名新列（详见 §4）。

## 1. 产物

| 文件 | 说明 |
| --- | --- |
| `build_batch_e.py` | 从第三轮扫描 JSON 选 P2+P3，产出下面两份 SQL 与 spec；`grade_group()` 与 `../third-round/gen_report.py` 逐字一致 |
| `01_add_columns.sql` | 128 条 `ADD COLUMN`（DO 块查 `information_schema`，可重跑） |
| `02_backfill.sql` | 130 条 doc → 列回填（TEXT 直取，数值/布尔/时间带形态正则，非法值跳过而不是整条失败） |
| `batch_e_spec.json` | 映射清单，供 `../batch-ab/apply_column_map.py --spec` 使用 |

本批**没有** `03_indexes.sql`，原因见 §3。

生成：

```bash
R3_SCAN_OUT_DIR=/tmp/r3scan \
  python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py
python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-e/build_batch_e.py \
  --scan-json /tmp/r3scan/next-round-scan.json
```

落地（ServBay PG：`127.0.0.1:5432 / cooper`，`PGPASSWORD=ServBay.dev`）：

```bash
cd specs/027-mongo-to-panweidb-migration/r3-flatten/batch-e
for f in 01_add_columns.sql 02_backfill.sql; do
  psql -h 127.0.0.1 -p 5432 -U cooper -d cooper -v ON_ERROR_STOP=1 -f "$f"
done
python3 ../batch-ab/apply_column_map.py --spec batch_e_spec.json
```

## 2. 落地清单（128 列 / 44 表）

类型标注：`TEX` = TEXT，`TS` = TIMESTAMPTZ，`BIG` = BIGINT，`INT` = INTEGER。

| 表 | 列数 | 列（类型） |
| --- | --- | --- |
| `admin_account_groups` | 1 | `description`(TEX) |
| `admin_accounts` | 3 | `org_name`(TEX), `password_salt`(TEX), `role_name`(TEX) |
| `admin_login_challenges` | 1 | `used_tenant_id`(TEX) |
| `admin_model_groups` | 5 | `api_key_encrypted`(TEX), `api_key_masked`(TEX), `api_version`(TEX), `base_url`(TEX), `description`(TEX) |
| `admin_model_instances` | 2 | `api_key_masked`(TEX), `health_status`(TEX) |
| `admin_model_providers` | 1 | `provider_type`(TEX) |
| `admin_recovery_tokens` | 2 | `token_hash`(TEX), `username`(TEX) |
| `approval_requests` | 4 | `asset_id`(TEX), `asset_type`(TEX), `reason`(TEX), `status`(TEX) |
| `approval_tickets` | 6 | `deadline`(TS), `revision`(BIG), `source_id`(TEX), `state`(TEX), `ticket_id`(TEX), `token_hash`(TEX) |
| `asset_templates` | 6 | `category`(TEX), `description`(TEX), `digest`(TEX), `name`(TEX), `owner_id`(TEX), `template_id`(TEX) |
| `audit_logs` | 4 | `action`(TEX), `operator`(TEX), `target_id`(TEX), `target_type`(TEX) |
| `business_entity_index` | 6 | `code`(TEX), `entity_type`(TEX), `name`(TEX), `ontology_id`(TEX), `order_no`(TEX), `sku`(TEX) |
| `capability_assets` | 2 | `asset_id`(TEX), `key`(TEX) |
| `chat_sessions` | 1 | `ended_at`(TS) |
| `connector_installs` | 3 | `name`(TEX), `template_id`(TEX), `tool_id`(TEX) |
| `dag_definitions` | 1 | `orchestration_id`(TEX) |
| `document_jobs` | 4 | `document_id`(TEX), `error`(TEX), `job_id`(TEX), `job_type`(TEX) |
| `egress_allowlist` | 2 | `entry_id`(TEX), `match_domain`(TEX) |
| `employees` | 5 | `description`(TEX), `employee_id`(TEX), `memory_scope`(TEX), `skill_access_mode`(TEX), `tool_access_mode`(TEX) |
| `end_users` | 1 | `password_salt`(TEX) |
| `enterprise_session_approval_grants` | 1 | `source_action_id`(TEX) |
| `enterprise_tool_approvals` | 7 | `decided_by`(TEX), `grant_scope`(TEX), `kernel_session_id`(TEX), `message_id`(TEX), `profile_version`(TEX), `reason`(TEX), `scope_key`(TEX) |
| `external_search_configs` | 2 | `health_status`(TEX), `last_error`(TEX) |
| `external_tools` | 1 | `usage_hint`(TEX) |
| `gate_events` | 1 | `autonomy_level`(TEX) |
| `hook_rules` | 2 | `rule_type`(TEX), `scope`(TEX) |
| `knowledge_resources` | 1 | `resource_type`(TEX) |
| `organizations` | 2 | `owner_user_id`(TEX), `slug`(TEX) |
| `position_role_migrations` | 1 | `completed_by`(TEX) |
| `position_roles` | 2 | `skill_access_mode`(TEX), `tool_access_mode`(TEX) |
| `presence_heartbeats` | 1 | `session_id`(TEX) |
| `projects` | 1 | `title`(TEX) |
| `runtime_profile_versions` | 5 | `content_hash`(TEX), `display_name`(TEX), `model_name`(TEX), `model_source_tenant_id`(TEX), `subject_user_id`(TEX) |
| `scheduled_job_runs` | 4 | `dispatch_owner`(TEX), `error`(TEX), `message_id`(TEX), `session_id`(TEX) |
| `scheduled_jobs` | 3 | `last_session_id`(TEX), `prompt`(TEX), `session_title_template`(TEX) |
| `session_presence_state` | 1 | `session_id`(TEX) |
| `skill_packages` | 3 | `kind`(TEX), `root_prefix`(TEX), `slug`(TEX) |
| `skill_quality_metrics` | 2 | `date`(TEX), `skill_key`(TEX) |
| `skills` | 8 | `category`(TEX), `notes`(TEX), `package_digest`(TEX), `package_id`(TEX), `package_kind`(TEX), `scenario`(TEX), `skill_type`(TEX), `summary`(TEX) |
| `tenants` | 1 | `admin_username`(TEX) |
| `trust_ratings` | 1 | `asset_id`(TEX) |
| `user_quota_policies` | 3 | `scope_id`(TEX), `scope_type`(TEX), `updated_by`(TEX) |
| `user_skills` | 10 | `category`(TEX), `description`(TEX), `name`(TEX), `notes`(TEX), `role`(TEX), `scenario`(TEX), `skill_contract_version`(TEX), `skill_type`(TEX), `summary`(TEX), `type`(TEX) |
| `user_token_allocation_logs` | 5 | `action`(TEX), `before_quota_tokens`(INT), `operator`(TEX), `reason`(TEX), `user_id`(TEX) |

其中 9 张表此前完全没有映射（本期首次纳入 `COLUMN_MAP`）：
`approval_requests`、`approval_tickets`、`asset_templates`、`audit_logs`、`business_entity_index`、
`capability_assets`、`connector_installs`、`egress_allowlist`、`session_presence_state`。

## 3. 本批不建索引（与 A/B/C/D 的唯一策略差异）

| 事实 | 数值 |
| --- | --- |
| 44 张表里行数最多 | `gate_events` 251 行，其余绝大多数 < 40 行 |
| P3 的 89 个字段所在表 | 2–8 行 |
| 有 `doc #>` 表达式索引证据的候选 | 0 个（这也是它们全落在 P2/P3 的原因） |

- `docs/027-r3-relational-four-tables-plan.md` §8.B 要求「按查询热度建索引」，本批候选判据本身就是**没有热度证据**；
- 2–251 行的表上 btree 的读取收益低于写入与维护成本，规划器本来也会走 seq scan；
- 加列 + 回填 + 映射已经把 `doc #>` 路径消掉，索引可以后补且不阻塞读路径。

后续出现真实查询证据时按下面模板补（前缀 `be_`，与 `ab_` / `bc_` / `bd_` 区分批次）：

```sql
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes
                 WHERE schemaname = 'public' AND indexname = 'be_<表缩写>_<列>') THEN
    CREATE INDEX be_<表缩写>_<列> ON public."<表>" ("<列>");
  END IF;
END $$;
```

## 4. 类型决策

| 决策 | 取值 | 理由 |
| --- | --- | --- |
| 列类型分布 | 124 TEXT + 2 TIMESTAMPTZ + 1 BIGINT + 1 INTEGER | 扫描形态为 `short_text` / `hex` / `time_iso` / `int`，按 §8.A 映射 |
| `approval_tickets.revision` | 扫描推断 INTEGER，**按已注册 BIGINT 落列** | `COLUMN_TYPES` 是全局「列名 → 类型」字典，同名必须同型；报告 §8.1 口径为「按已注册类型落列」而不是丢弃字段 |
| `document_jobs.createdAt` / `updatedAt` | **跳过** | snake 后是基础列 `created_at` / `updated_at`，已由 DDL 维护，不再建同名新列 |
| 时间列（`chat_sessions.ended_at`、`approval_tickets.deadline`） | TIMESTAMPTZ，双分支回填 | 先按 ISO 正则 cast，再按 10 位 epoch 秒 cast，两种历史写法都能落 |
| 无索引 | 全部 128 列 | 见 §3 |

## 5. 验证结果

| 检查 | 结果 |
| --- | --- |
| 两份 SQL 执行 | `ON_ERROR_STOP=1` 全部通过；`information_schema.columns` 由 **1574 → 1702**（+128） |
| `verify_batch_c.py batch_e_spec.json` | 列缺失 0 / 类型不符 0 / 索引缺失 0 / 唯一索引重复 0 / **回填残差 0**；128 列 / 44 表 / 0 索引 |
| 回填量 | **1,061** 个非空值，**0** 个列仍全空 |
| 逐列读路径冒烟 | 128/128：列值经 `_column_value_to_doc()` 转回 doc 形状后与 `doc->>'key'` **完全一致** |
| `COLUMN_MAP` 三副本 | 78 → **87 表**、676 → **804 键**、309 → **368 类型**，md5 `9bfb3c16878623332c1d862a78f68d04` 三处一致 |
| admin-api 单测 | `test_pg_compat.py` + `test_pg_compat_manifest.py` + `test_pg_compat_runtime_guard.py` + `test_compatibility_pipeline_support.py` → **120 passed** |
| chat-api 单测 | `test_pg_compat_{epoch_timestamptz,lenient,cursor_manifest,cursor_hint}.py` → **21 passed** |
| `deploy/tests/test_pg_compat_parity.py` | **23 passed** |
| `scripts/pg/sync_pg_compat.py --check` | chat-api / document-parser 均一致（见 §6） |
| `scripts/check-secrets.sh` | ✓ 未发现疑似密钥 |

### 5.1 因新增列而更新的单测

`chat_sessions` 新增 `ended_at` 后，`_column_entries()` 的取值顺序变化（doc_key 排序），
两处测试夹具随之更新（属于夹具同步，不是实现变更）：

- `test_column_map_invariants`：表数不变量 78 → **87**；
- `test_read_path_merges_columns_over_doc`：行值元组插入 `ended_at`，并新增断言
  `docs[0]["ended_at"] == "2026-10-16T09:30:00+00:00"` 钉住新时间列的位置与回读形状。

## 6. 顺带修复：document-parser 的 `pg_compat.py` 副本漂移

`7788651c`（另一会话，2026-12-02 14:11）给 admin-api / chat-api 的 `pg_compat.py` 加了
`_column_param_value()`（TIMESTAMPTZ 列绑定归一化），但漏跑同步，`document-parser` 副本停在旧版，
`sync_pg_compat.py --check` 一直报漂移（批次 D 的 README §5 也记录过这一点）。

本批执行 `python3 scripts/pg/sync_pg_compat.py` 把同步副本补齐：diff 仅 **11 增 / 4 删**，
全部是 `_column_param_value()` 的机械变换（异步 → 同步），无设计改动；`--check` 现三副本一致。
该改动与本批加列无关，单独成一个提交，便于回滚。

## 7. 回滚

```sql
-- 列（按表逐个；先删索引，本批无索引）
ALTER TABLE public."chat_sessions" DROP COLUMN "ended_at";
```

`COLUMN_MAP` 回滚：删掉对应 `"key": "column"` 条目与 `COLUMN_TYPES` 中的新列名，
再同步到另两副本（`apply_column_map.py` 的 `verify()` 会校验三副本 md5 一致）。

## 8. 批次之后仍留待处理

| 项 | 数量 | 原因 |
| --- | --- | --- |
| 「不建议扁平化」字段 | 192 | 嵌套对象/数组（保留 JSONB，§8.A）、超高基数自由文本 |
| 「待定」字段 | 195 | 覆盖率过低或语义不明，需业务侧确认 |
| `bw_probe2/3/dbg/dbg2` | 4 字段 | 测试残留表，只登记不处理（不加列、不删表） |
| `organizations.name` | 1 | 属「有列未映射」，补映射即可，无需加列 |
| 7 处「别名差」建议 | 7 | `key` 与该表已有列存在包含关系，需人工判定补映射还是新列；本批已按「列名不同即新列」处理，若后续判定为别名则改为映射并删列 |
| 补索引 | 0/128 | 见 §3，等真实查询证据 |
