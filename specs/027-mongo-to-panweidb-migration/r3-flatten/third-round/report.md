# R3 第三轮扁平化复查报告（2026-12-02）

> 自动生成，勿手改。生成器：`third-round/gen_report.py`；扫描器：`batch-ab/scan_next_round.py`。
> 复现：
>
> ```bash
> R3_SCAN_OUT_DIR=<输出目录> python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py
> python3 specs/027-mongo-to-panweidb-migration/r3-flatten/third-round/gen_report.py --scan-json <输出目录>/next-round-scan.json
> ```

## 1. 口径

判据与上一轮一致，取自 `docs/027-r3-relational-four-tables-plan.md`：

- §1.3 五维：字段稳定性 / 查询热度 / 字段基数 / 一致性要求 / 数据量；
- §8.A 类型映射：`object`/`array`（嵌套）保留 JSONB，不产出列；
- §8.B 索引原则：扁平化后 TEXT 不建 GIN；
- 是否已扁平以 `services/admin-api/app/core/column_map.py` 的 `COLUMN_MAP` 为**唯一事实源**；
- 判定状态：`base`（id/tenant_id/created_at/updated_at）/ `mapped`（已进 COLUMN_MAP）/
  `column`（有同名列但未进映射）/ `indexed`（无列但有 `doc #>` 表达式索引）/ `pure`（无列无索引）。

## 2. 现状（批次 A/B/C 落地后）

| 项 | 值 |
| --- | --- |
| 库内基表 / 带 doc 的表 | 176 / 171 |
| 总行数 | 8664 |
| doc 字段（表,key）总数 | 1170 |
| 已进 COLUMN_MAP | 370 |
| 基础列（不入映射） | 258 |
| **无列无索引（候选池）** | **535** |
| 无列仅有 doc 表达式索引 | 6 |
| 有列但未进映射 | 1 |

批次 C 落地后 `mapped` 由 267 升到 370（+103），与批次 C 的 103 列一致；`indexed` 由 78 降到 6——上一轮 73 个「有查询证据」字段中 72 个已随批次 C 落地，仅剩 1 个。

## 3. 结论：还能继续扁平化的字段

可落地候选 **154 个（55 张表）**，按 r3 五维分级：

| 级别 | 含义 | 字段数 |
| --- | --- | --- |
| P0 | 有 doc 表达式索引证据（查询热度最高） | 1 |
| P1 | 高频（覆盖≥50%）+ 有信息量（nd≥3）+ 表行数≥100 | 19 |
| P2 | 中频且表行数≥10 | 41 |
| P3 | 低频 / 极小表（<10 行），收益低 | 89 |
| X | `bw_probe*` 测试残留表，**不处理** | 4 |

不建议扁平化 **192 个**（嵌套对象/数组、值形态混杂、最长值 >500 字符、值为空）；另有 **195 个**「待定（低频/低基数）」不进入候选池。

### 3.1 与上一轮候选的差异

| 项 | 数量 | 说明 |
| --- | --- | --- |
| 上一轮有、本轮无 | 103 | 全部由批次 C 落地（`mapped` 267→370，差值 103 与批次 C 的 103 列吻合） |
| 本轮有、上一轮无 | 8 | `approval_tickets` 新表字段首次见数（表仅 3 行）；`chat_sessions.ended_at` 由全空变为有值；`user_token_allocation_logs.before_quota_tokens` 由待定升为中频 |
| 两轮均在 | 146 | 本报告候选主体 |

## 4. P0：有查询证据（1）

| 表 | doc_key | 覆盖 | 去重值 | 值形态 | 建议类型 | COLUMN_TYPES | §3 决策 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `admin_sessions` | `last_activity_at` | 480/525 (91%) | 468 | epoch_s | TIMESTAMPTZ | 新类型 | ❌ |

`admin_sessions.last_activity_at` 是唯一同时满足「有表达式索引 + 高覆盖 + 值形态纯净」的字段，
但落地前必须先修一个现存缺陷（§7）。

## 5. P1：高频 + 有量（19）

| 表 | doc_key | 覆盖 | 去重值 | 值形态 | 建议类型 | COLUMN_TYPES | §3 决策 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `kernel_event_inbox` | `message_id` | 2198/2198 (100%) | 8 | short_text | TEXT | 同型 | ❌ |
| `kernel_event_projections` | `item_id` | 1232/1248 (99%) | 237 | short_text | TEXT | 新类型 | ❌ |
| `admin_sessions` | `ip` | 520/525 (99%) | 31 | short_text | TEXT | 新类型 | ❌ |
| `admin_sessions` | `user_agent` | 520/525 (99%) | 29 | short_text | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `intent` | 379/382 (99%) | 5 | short_text | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `model_id` | 379/382 (99%) | 18 | hex | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `request_title_en` | 379/382 (99%) | 5 | short_text | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `request_title_zh` | 379/382 (99%) | 5 | short_text | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `stage` | 379/382 (99%) | 6 | short_text | TEXT | 新类型 | ❌ |
| `memories` | `l0_summary` | 313/313 (100%) | 18 | short_text | TEXT | 新类型 | ❌ |
| `memories` | `source_session_id` | 313/313 (100%) | 63 | hex | TEXT | 新类型 | ❌ |
| `gate_events` | `reason` | 251/251 (100%) | 16 | short_text | TEXT | 新类型 | ❌ |
| `gate_events` | `risk_level` | 251/251 (100%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `token_usage_logs` | `project_id` | 236/382 (62%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `enterprise_action_receipts` | `profile_version` | 220/220 (100%) | 7 | short_text | TEXT | 同型 | ❌ |
| `agent_kernel_bindings` | `model_instance_id` | 108/108 (100%) | 11 | hex | TEXT | 同型 | 🔶 |
| `agent_kernel_bindings` | `preset_id` | 108/108 (100%) | 6 | short_text | TEXT | 新类型 | 🔶 |
| `agent_kernel_bindings` | `profile_version` | 108/108 (100%) | 22 | short_text | TEXT | 同型 | 🔶 |
| `agent_kernel_bindings` | `replaces_binding_id` | 99/108 (92%) | 31 | short_text | TEXT | 新类型 | 🔶 |

## 6. P2：中频 / 小表（41）

| 表 | doc_key | 覆盖 | 去重值 | 值形态 | 建议类型 | COLUMN_TYPES | §3 决策 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `gate_events` | `autonomy_level` | 251/251 (100%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `admin_login_challenges` | `used_tenant_id` | 61/68 (90%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `chat_sessions` | `ended_at` | 46/60 (77%) | 46 | time_iso | TIMESTAMPTZ | 新类型 | ✅ |
| `audit_logs` | `action` | 39/39 (100%) | 3 | short_text | TEXT | 同型 | ❌ |
| `audit_logs` | `operator` | 39/39 (100%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `audit_logs` | `target_id` | 39/39 (100%) | 29 | hex | TEXT | 同型 | ❌ |
| `audit_logs` | `target_type` | 39/39 (100%) | 4 | short_text | TEXT | 同型 | ❌ |
| `capability_assets` | `asset_id` | 19/19 (100%) | 19 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `capability_assets` | `key` | 19/19 (100%) | 19 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `end_users` | `password_salt` | 15/15 (100%) | 13 | hex | TEXT | 新类型 | ✅ |
| `admin_model_instances` | `api_key_masked` | 14/14 (100%) | 5 | short_text | TEXT | 新类型 | 🔶 |
| `admin_model_instances` | `health_status` | 14/14 (100%) | 2 | short_text | TEXT | 新类型 | 🔶 |
| `projects` | `title` | 14/14 (100%) | 7 | short_text | TEXT | 同型 | （027 后新增表，不在 §3 表内） |
| `runtime_profile_versions` | `content_hash` | 13/13 (100%) | 13 | hex | TEXT | 新类型 | ❌ |
| `runtime_profile_versions` | `display_name` | 13/13 (100%) | 9 | short_text | TEXT | 同型 | ❌ |
| `runtime_profile_versions` | `model_name` | 13/13 (100%) | 8 | short_text | TEXT | 同型 | ❌ |
| `runtime_profile_versions` | `model_source_tenant_id` | 13/13 (100%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `runtime_profile_versions` | `subject_user_id` | 13/13 (100%) | 2 | hex | TEXT | 新类型 | ❌ |
| `business_entity_index` | `code` | 4/12 (33%) | 2 | short_text | TEXT | 同型 | ❌ |
| `business_entity_index` | `entity_type` | 12/12 (100%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `business_entity_index` | `name` | 12/12 (100%) | 6 | short_text | TEXT | 同型 | ❌ |
| `business_entity_index` | `ontology_id` | 12/12 (100%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `business_entity_index` | `orderNo` | 4/12 (33%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `business_entity_index` | `sku` | 4/12 (33%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `employees` | `description` | 11/12 (92%) | 11 | short_text | TEXT | 同型 | （027 后新增表，不在 §3 表内） |
| `employees` | `employee_id` | 9/12 (75%) | 9 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `employees` | `memory_scope` | 12/12 (100%) | 3 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `employees` | `skill_access_mode` | 12/12 (100%) | 2 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `employees` | `tool_access_mode` | 12/12 (100%) | 2 | short_text | TEXT | 新类型 | （027 后新增表，不在 §3 表内） |
| `document_jobs` | `createdAt` | 11/11 (100%) | 11 | time_iso | TIMESTAMPTZ | 新类型 | ❌ |
| `document_jobs` | `documentId` | 11/11 (100%) | 5 | hex | TEXT | 新类型 | ❌ |
| `document_jobs` | `error` | 11/11 (100%) | 2 | short_text | TEXT | 同型 | ❌ |
| `document_jobs` | `jobId` | 11/11 (100%) | 11 | short_text | TEXT | 新类型 | ❌ |
| `document_jobs` | `jobType` | 11/11 (100%) | 3 | short_text | TEXT | 新类型 | ❌ |
| `document_jobs` | `updatedAt` | 11/11 (100%) | 9 | time_iso | TIMESTAMPTZ | 新类型 | ❌ |
| `knowledge_resources` | `resource_type` | 4/11 (36%) | 2 | short_text | TEXT | 同型 | ✅ |
| `user_token_allocation_logs` | `action` | 11/11 (100%) | 5 | short_text | TEXT | 同型 | ❌ |
| `user_token_allocation_logs` | `before_quota_tokens` | 11/11 (100%) | 2 | int | INTEGER | 新类型 | ❌ |
| `user_token_allocation_logs` | `operator` | 11/11 (100%) | 2 | short_text | TEXT | 新类型 | ❌ |
| `user_token_allocation_logs` | `reason` | 11/11 (100%) | 5 | short_text | TEXT | 新类型 | ❌ |
| `user_token_allocation_logs` | `user_id` | 11/11 (100%) | 5 | short_text | TEXT | 同型 | ❌ |

## 7. P0 的前置修复：会话超时判定的 ISO 字符串缺口

`admin_sessions.last_activity_at` 此前因「一处写 epoch int、一处写 datetime」暂缓。该阻塞已部分解除：
`pg_compat._column_param_value()`（`services/admin-api/app/core/pg_compat.py:492`）已把 TIMESTAMPTZ 列的
epoch int/float 归一化为 UTC datetime（同文件 506 行），写路径不再冲突。

但读路径仍有一处会**静默降级为 fail-open**：

- 读路径列优先会用列值覆盖 doc 键，TIMESTAMPTZ 列值经 `_column_value_to_doc()` 变成 ISO 字符串；
- `session_timeout.epoch_seconds()` 与 `auth._epoch_seconds()` 都只认 `datetime` / 数字，
  ISO 字符串走 `int()` 抛 `ValueError` → 返回 0；
- 两个窗口起点都为 0 时 `evaluate_session_timeout()` 返回 `ok=True, idle_seconds=0, absolute_seconds=0`，
  **即空闲/绝对窗口双双失效**（不是 fail-closed，不会误踢，但永远不会超时）。

实测（在 `services/admin-api` 下）：

```text
epoch_seconds('2026-09-28 03:21:55.933000') = 0
两字段皆为 ISO 时判定: ok=True idle_seconds=0 absolute_seconds=0
仅 last_activity 为 epoch 时: ok=False reason='idle_timeout' idle_seconds=4397752
```

**这不是未来风险，是现存缺陷**：`admin_sessions.doc.created_at` 当前 520/525 行已是 ISO 字符串，
且 `created_at` 不在 `COLUMN_MAP['admin_sessions']` 内 → `created_at` 一直被解析成 0，
**绝对 24h 窗口当前实际从未生效**，只因 `last_activity_at` 仍是 epoch 数字才保住了空闲窗口。

因此 `last_activity_at` 的落地顺序必须是：先让两个 `epoch_seconds` 接受 ISO 字符串（顺带修好
`created_at` 的 absolute 窗口），再加列/回填/映射；否则会把空闲窗口一起废掉。

## 8. 落地约束

### 8.1 `COLUMN_TYPES` 同名同型

`COLUMN_TYPES` 是全局「列名 → 类型」字典，同名必须同型，否则 `pg_compat` 写路径的 `%s::{type}` cast 会失败。
本轮候选中与已注册类型冲突的：

| 表 | doc_key | 数据形态推断 | 已注册类型 | 处置 |
| --- | --- | --- | --- | --- |
| `approval_tickets` | `revision` | INTEGER | BIGINT | 按已注册类型落列 |

### 8.2 别名差：库内已有近似列

以下候选的 key 与该表已有列存在包含关系，属 r3 既有的「语义别名」情形（如 `organizations.name ← org_name`）。
落地时应先判定是**补映射**还是**新列**，避免重复列（清单由扫描结果与该表列集合求差得出，共 7 处）：

| 表 | doc_key | 该表已有近似列 |
| --- | --- | --- |
| `admin_accounts` | `org_name` | `name` |
| `admin_accounts` | `role_name` | `name` |
| `skills` | `skill_type` | `type` |
| `admin_model_instances` | `health_status` | `status` |
| `external_search_configs` | `health_status` | `status` |
| `tenants` | `admin_username` | `name` |
| `agent_kernel_bindings` | `replaces_binding_id` | `binding_id` |

> **2026-12-02 批次 F 结案**：7 处逐条查库比对，全部为语义独立字段（`skills.skill_type` 与 `type`
> 值 7/7 相同属同义双写，但两个 doc key 指向同一列会让整份替换报 `multiple assignments to same
> column`，不能并映射）。结论：7 处全部保留新列，无 DROP。详见 `batch-f/README.md` §4。

### 8.3 「有列未映射」：`organizations.name`（**本节原判断有误，已订正**）

原文写「`name` 列恒 NULL、仍走 doc 路径，属补映射（无需加列）」。实测不成立：

- `name` 列并不 NULL，它被 `COLUMN_MAP['organizations']['org_name'] == "name"` 这条**语义别名**
  填成了机构简称（`BOND`/`BONC`/`移动客户部`）；
- doc 里真正的 `name` 是机构全名（`BONC 集团总部`/`华南区域分公司`/`海外业务事业部`），从未进列；
- 读路径是「列覆盖 doc」，所以前端 3/5 行显示的是简称。

只补一条 `"name": "name"` 会得到两个 doc key 指向同一列 → `multiple assignments`。
批次 F 的修法是给 `organizations` 加独立 `org_name` 列、把 `name` 列按
`COALESCE(doc.name, doc.org_name)` 修回，详见 `batch-f/README.md` §3。

## 9. P3 与不处理清单（93 个）

按表汇总：

| 表 | 候选数 | 表行数 |
| --- | --- | --- |
| `approval_requests` | 4 | 2 |
| `enterprise_session_approval_grants` | 1 | 2 |
| `hook_rules` | 2 | 2 |
| `position_role_migrations` | 1 | 2 |
| `scheduled_jobs` | 3 | 2 |
| `admin_account_groups` | 1 | 3 |
| `admin_recovery_tokens` | 2 | 3 |
| `approval_tickets` | 6 | 3 |
| `connector_installs` | 3 | 3 |
| `dag_definitions` | 1 | 3 |
| `external_search_configs` | 2 | 3 |
| `tenants` | 1 | 3 |
| `trust_ratings` | 1 | 3 |
| `admin_model_groups` | 5 | 4 |
| `asset_templates` | 6 | 4 |
| `user_skills` | 10 | 4 |
| `enterprise_tool_approvals` | 7 | 5 |
| `external_tools` | 1 | 5 |
| `organizations` | 2 | 5 |
| `presence_heartbeats` | 1 | 5 |
| `scheduled_job_runs` | 4 | 5 |
| `session_presence_state` | 1 | 5 |
| `user_quota_policies` | 3 | 5 |
| `admin_accounts` | 3 | 6 |
| `position_roles` | 2 | 6 |
| `egress_allowlist` | 2 | 7 |
| `skill_quality_metrics` | 2 | 7 |
| `skills` | 8 | 7 |
| `admin_model_providers` | 1 | 8 |
| `skill_packages` | 3 | 8 |
| `bw_probe2`（测试残留，不处理） | 1 | 2 |
| `bw_probe3`（测试残留，不处理） | 1 | 2 |
| `bw_probe_dbg`（测试残留，不处理） | 1 | 2 |
| `bw_probe_dbg2`（测试残留，不处理） | 1 | 2 |

## 10. 分级规则（本报告补充，非 r3 原文）

```text
X  表名以 bw_probe 开头（测试残留，不加列、不删表）
P0 档1（有 doc 表达式索引）
P1 档2 且 覆盖>=50% 且 nd>=3 且 表行数>=100 且 maxlen<=500 且 形态非 nested/mixed/empty
P2 (档2|档3) 且 表行数>=10
P3 其余（档3 小表 / 待定档）
```

数值全部来自扫描器的 `next-round-scan.json`，未手工改写；本文件不含任何样本值（samples 未使用）。

