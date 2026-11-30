# 下一轮可扁平化字段复核（按 r3 口径）

> 自动生成，勿手改：`python3 specs/027-mongo-to-panweidb-migration/r3-flatten/batch-ab/scan_next_round.py`

判据来自 `docs/027-r3-relational-four-tables-plan.md` §1.3（字段稳定性 / 查询热度 / 字段基数 /
一致性 / 数据量）与 §3 全表决策；「是否已扁平」以 `app/core/column_map.py` 的 `COLUMN_MAP` 为准。

## 现状

| 项 | 值 |
| --- | --- |
| 方案 §3 表数 | 114 |
| 库内基表 / 带 doc 的表 | 172 / 167 |
| 总行数 | 5056 |
| doc 字段（表,key）总数 | 1136 |
| 已进 COLUMN_MAP | 267 |
| 有列但未进映射（r3 遗留） | 1 |
| 无列仅有 doc 表达式索引 | 78 |
| 无列无索引 | 539 |

## 建议分档（仅统计尚无列的 key）

| 档位 | 字段数 |
| --- | --- |
| 档1（有查询证据） | 73 |
| 档2（高频有信息量） | 103 |
| 档3（中频） | 73 |
| 不建议 | 185 |
| 待定（低频/低基数） | 183 |
| 合计可落地 | **249**（65 张表） |

## 档1（有查询证据）：73 个字段

| 表 | doc_key | 覆盖 | nd | 最长值 | 值形态 | 建议类型 | §3 决策 | 样本 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `admin_account_groups` | `code` | 3/3 (100%) | 2 | 14 | short_text | TEXT | 🔶 | platform_admin / system_admin |
| `admin_accounts` | `group_code` | 6/6 (100%) | 2 | 14 | short_text | TEXT | ✅ | platform_admin / system_admin |
| `admin_model_groups` | `name` | 4/4 (100%) | 4 | 6 | short_text | TEXT | （027 后新增表，不在 §3 表内） | magpie / 长上下文组 |
| `admin_model_providers` | `code` | 8/8 (100%) | 8 | 24 | short_text | TEXT | ✅ | anthropic / azure-openai |
| `agent_kernel_bindings` | `binding_id` | 103/103 (100%) | 103 | 40 | short_text | TEXT | 🔶 | akb-00adba1c-6d23-4763-a063- / akb-00f75c72-80e3-49a7-a75f- |
| `agent_kernel_bindings` | `conversation_id` | 103/103 (100%) | 74 | 32 | hex | TEXT | 🔶 | 01a0e762d890d051d0e15a5fa680 / 01a0e7697bc8d873129a0b325037 |
| `agent_kernel_bindings` | `current` | 103/103 (100%) | 2 | 5 | bool | BOOLEAN | 🔶 | false / true |
| `agent_kernel_bindings` | `user_id` | 103/103 (100%) | 4 | 32 | hex | TEXT | 🔶 | 01a0e60753b8e89bec6ed1328a92 / 01a17cc54328165d2c6d50dc0d5a |
| `autonomy_matrix` | `cell` | 25/25 (100%) | 25 | 5 | short_text | TEXT | 🔶 | L1:R0 / L1:R1 |
| `chat_messages` | `message_id` | 219/219 (100%) | 210 | 46 | short_text | TEXT | 🔶 | msg-02ee1eee-2d79-404a-9014- / msg-04b0d78f-b70f-41e4-8653- |
| `chat_messages` | `seq` | 219/219 (100%) | 36 | 2 | int | INTEGER | 🔶 | 1 / 10 |
| `document_jobs` | `status` | 11/11 (100%) | 2 | 9 | short_text | TEXT | ❌ | failed / succeeded |
| `dsh_plugin_installations` | `engine` | 1/1 (100%) | 1 | 3 | short_text | TEXT | （027 后新增表，不在 §3 表内） | dsh |
| `dsh_plugin_installations` | `name` | 1/1 (100%) | 1 | 7 | short_text | TEXT | （027 后新增表，不在 §3 表内） | dsh-ops |
| `employees` | `creator_id` | 12/12 (100%) | 3 | 32 | hex | TEXT | （027 后新增表，不在 §3 表内） | 01a0e60753b87b20be11bd9ccd91 / 01a1a59dd5f8dcc964c01d2891c6 |
| `employees` | `name` | 12/12 (100%) | 11 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 代码评审助手 / 内容创作助手 |
| `employees` | `status` | 12/12 (100%) | 1 | 6 | short_text | TEXT | （027 后新增表，不在 §3 表内） | active |
| `enterprise_action_receipts` | `action_id` | 95/95 (100%) | 95 | 54 | short_text | TEXT | ❌ | call_001510736c28933da2c5c8d / call_0026d6ef5f68616698d73a4 |
| `enterprise_action_receipts` | `idempotency_key` | 95/95 (100%) | 95 | 95 | short_text | TEXT | ❌ | dsh-0992eb85-582e-4f15-8a06- / dsh-0992eb85-582e-4f15-8a06- |
| `enterprise_session_approval_grants` | `conversation_id` | 2/2 (100%) | 2 | 32 | hex | TEXT | ❌ | 01a0e81bfb18dcf531563e260d0e / 01a0eaccf9e869d6a32e72298c7f |
| `enterprise_session_approval_grants` | `grant_id` | 2/2 (100%) | 2 | 70 | short_text | TEXT | ❌ | grant-1cfe03510cbc347125b73f / grant-4d4e9171360e45b7a6c740 |
| `enterprise_session_approval_grants` | `profile_version` | 2/2 (100%) | 2 | 35 | short_text | TEXT | ❌ | rp-014c787df5582f561e0fd4fa6 / rp-022b8d88864055335308ddbec |
| `enterprise_session_approval_grants` | `scope_key` | 2/2 (100%) | 1 | 64 | hex | TEXT | ❌ | c8d746ceb9eceeda6a1b91141eef |
| `enterprise_session_approval_grants` | `status` | 2/2 (100%) | 1 | 6 | short_text | TEXT | ❌ | active |
| `enterprise_session_approval_grants` | `user_id` | 2/2 (100%) | 1 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 |
| `enterprise_tool_approvals` | `action_id` | 5/5 (100%) | 5 | 37 | short_text | TEXT | ❌ | call_00e48491dbd85746f4e24fb / call_02ab4808abd8288a94f9918 |
| `enterprise_tool_approvals` | `conversation_id` | 5/5 (100%) | 4 | 32 | hex | TEXT | ❌ | 01a0e81bfb18dcf531563e260d0e / 01a0e88e5870ae13c565bb0b7453 |
| `enterprise_tool_approvals` | `status` | 5/5 (100%) | 2 | 8 | short_text | TEXT | ❌ | approved / expired |
| `enterprise_tool_approvals` | `user_id` | 5/5 (100%) | 1 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 |
| `enterprise_tool_audit` | `occurred_at` | 491/491 (100%) | 479 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 09:40:34.408000 / 2026-09-28 09:42:34.453000 |
| `external_search_configs` | `enabled` | 3/3 (100%) | 1 | 4 | bool | BOOLEAN | 🔶 | true |
| `external_tools` | `scope` | 5/5 (100%) | 1 | 12 | short_text | TEXT | 🔶 | organization |
| `external_tools` | `type` | 5/5 (100%) | 2 | 4 | short_text | TEXT | 🔶 | http / mcp |
| `gate_events` | `occurred_at` | 213/213 (100%) | 213 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-10-19 09:00:50.012500+0 / 2026-10-19 09:01:33.867316+0 |
| `gatekeeper_rules` | `kind` | 1/1 (100%) | 1 | 11 | short_text | TEXT | 🔶 | gate_config |
| `kernel_event_inbox` | `cursor` | 355/355 (100%) | 185 | 3 | int | INTEGER | ❌ | 1 / 10 |
| `kernel_event_inbox` | `event_id` | 355/355 (100%) | 355 | 81 | uuid | TEXT | ❌ | a838420c-4e77-48f4-8dda-e0f3 / a838420c-4e77-48f4-8dda-e0f3 |
| `kernel_event_inbox` | `kernel_session_id` | 355/355 (100%) | 3 | 40 | short_text | TEXT | ❌ | dsh-87983d14-c09e-4e5e-afa7- / dsh-91bb1a73-5ae8-4b62-9072- |
| `kernel_event_projections` | `event_id` | 175/175 (100%) | 175 | 88 | short_text | TEXT | ❌ | dsh-v3:a838420c-4e77-48f4-8d / dsh-v3:f50e36f4-388e-4f5c-a3 |
| `kernel_event_projections` | `message_id` | 175/175 (100%) | 3 | 40 | short_text | TEXT | ❌ | msg-159e87b9-b053-4dda-b87f- / msg-1d30765e-bd9a-4c59-a994- |
| `kernel_event_projections` | `user_id` | 175/175 (100%) | 1 | 32 | hex | TEXT | ❌ | 01a1a59dd5f8dcc964c01d2891c6 |
| `portal_listings` | `asset_key` | 1/1 (100%) | 1 | 42 | short_text | TEXT | （027 后新增表，不在 §3 表内） | connector:24e36243887943b88a |
| `portal_listings` | `asset_type` | 1/1 (100%) | 1 | 16 | short_text | TEXT | （027 后新增表，不在 §3 表内） | capability_asset |
| `position_roles` | `system_key` | 6/6 (100%) | 4 | 21 | short_text | TEXT | ✅ | custom_content_editor / custom_data_analyst |
| `projects` | `status` | 13/13 (100%) | 2 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | active / archived |
| `projects` | `user_id` | 13/13 (100%) | 2 | 32 | hex | TEXT | （027 后新增表，不在 §3 表内） | 01a0e60753b8e89bec6ed1328a92 / 01a1a59dd5f8dcc964c01d2891c6 |
| `runtime_profile_audit` | `occurred_at` | 84/84 (100%) | 84 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 07:19:00.999000 / 2026-09-28 09:40:10.631000 |
| `scheduled_job_runs` | `owner_user_id` | 3/3 (100%) | 1 | 32 | hex | TEXT | ❌ | 01a1a59dd5f8dcc964c01d2891c6 |
| `scheduled_job_runs` | `scheduled_for` | 3/3 (100%) | 3 | 19 | time_iso | TIMESTAMPTZ | ❌ | 2026-11-12 00:30:00 / 2026-11-13 00:30:00 |
| `scheduled_jobs` | `owner_user_id` | 2/2 (100%) | 1 | 32 | hex | TEXT | 🔶 | 01a1a59dd5f8dcc964c01d2891c6 |
| `skill_packages` | `digest` | 8/8 (100%) | 8 | 64 | hex | TEXT | ❌ | 0449ee8e2c75911b77a03b72facd / 072a9a690dc39a8f285cec6267a7 |
| `skill_packages` | `owner_id` | 8/8 (100%) | 3 | 37 | short_text | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 / bonc-00897a39310063ab8118462 |
| `skill_packages` | `owner_scope` | 8/8 (100%) | 2 | 12 | short_text | TEXT | ❌ | organization / personal |
| `skills` | `enabled` | 7/7 (100%) | 1 | 4 | bool | BOOLEAN | ✅ | true |
| `skills` | `package_slug` | 7/7 (100%) | 7 | 23 | short_text | TEXT | ✅ | customer-voice-mining / juejin-scenario-routing |
| `skills` | `source_kind` | 7/7 (100%) | 1 | 3 | short_text | TEXT | ✅ | zip |
| `system_audit_logs` | `module` | 407/407 (100%) | 12 | 19 | short_text | TEXT | ❌ | auth / directory |
| `system_audit_logs` | `occurred_at` | 407/407 (100%) | 406 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 03:40:08.730000 / 2026-09-28 05:42:23.480000 |
| `system_audit_logs` | `result` | 407/407 (100%) | 3 | 7 | short_text | TEXT | ❌ | failed / failure |
| `system_bootstrap` | `completed` | 1/1 (100%) | 1 | 4 | bool | BOOLEAN | ❌ | true |
| `trust_ratings` | `asset_type` | 3/3 (100%) | 2 | 5 | short_text | TEXT | （027 后新增表，不在 §3 表内） | skill / tool |
| `trust_ratings` | `level` | 3/3 (100%) | 3 | 7 | short_text | TEXT | （027 后新增表，不在 §3 表内） | L1 / review |
| `user_skills` | `user_id` | 4/4 (100%) | 2 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 / 01a1a59dd5f8dcc964c01d2891c6 |
| `token_usage_logs` | `request_id` | 305/308 (99%) | 305 | 24 | short_text | TEXT | ❌ | llm_0048cb0f1c074b878f0a / llm_00c04827445c451dbf7a |
| `token_usage_logs` | `session_id` | 305/308 (99%) | 26 | 40 | short_text | TEXT | ❌ | dsh-0992eb85-582e-4f15-8a06- / dsh-0fad064b-a96d-455e-9d4f- |
| `token_usage_logs` | `trace_id` | 305/308 (99%) | 209 | 32 | hex | TEXT | ❌ | 006db625916343b9baac0734f2c2 / 02ea2a1bcefc4f9fb96e55f08dfe |
| `org_units` | `code` | 25/26 (96%) | 23 | 9 | short_text | TEXT | ✅ | GD-CS / GX-CS |
| `admin_sessions` | `last_activity_at` | 437/482 (91%) | 427 | 10 | epoch_s | TIMESTAMPTZ | ❌ | 1791793064 / 1791795661 |
| `projects` | `workspace_id` | 11/13 (85%) | 11 | 32 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 049-t022-verify / web-project-1793621623193-vj |
| `trust_ratings` | `asset_key` | 1/3 (33%) | 1 | 4 | short_text | TEXT | （027 后新增表，不在 §3 表内） | None |
| `user_skills` | `package_slug` | 1/4 (25%) | 1 | 23 | short_text | TEXT | ❌ | mogo-builtin-skills-all |
| `user_skills` | `source_kind` | 1/4 (25%) | 1 | 3 | short_text | TEXT | ❌ | zip |
| `admin_model_instances` | `group_id` | 2/14 (14%) | 2 | 32 | hex | TEXT | 🔶 | 01a22b96fc6746077e7c6e081167 |

## 档2（高频有信息量）：103 个字段

| 表 | doc_key | 覆盖 | nd | 最长值 | 值形态 | 建议类型 | §3 决策 | 样本 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `admin_accounts` | `password_salt` | 6/6 (100%) | 6 | 32 | hex | TEXT | ✅ | 0c798a5ab45caa3f55c775352a6e / 194eefac8f3640f81372e491d436 |
| `admin_accounts` | `role_name` | 6/6 (100%) | 3 | 7 | short_text | TEXT | ✅ | 平台管理员 / 平台超级管理员 |
| `admin_model_instances` | `api_key_masked` | 14/14 (100%) | 6 | 12 | short_text | TEXT | 🔶 | rc-3****ed05 / sk-W****djhO |
| `admin_model_providers` | `provider_type` | 8/8 (100%) | 5 | 17 | short_text | TEXT | ✅ | anthropic / azure_openai |
| `admin_recovery_tokens` | `expires_at` | 3/3 (100%) | 3 | 10 | epoch_s | TIMESTAMPTZ | ❌ | 1793328124 / 1793328149 |
| `admin_recovery_tokens` | `token_hash` | 3/3 (100%) | 3 | 64 | hex | TEXT | ❌ | 3b4a46c3f6636bae7aff397edcc4 / 4cf451e8537f99203ce46a19a135 |
| `agent_kernel_bindings` | `model_instance_id` | 103/103 (100%) | 11 | 32 | hex | TEXT | 🔶 | 01a0e60753b8dd33f7c3b3a07615 / 01a0e8189400d93733398c6b9465 |
| `agent_kernel_bindings` | `preset_id` | 103/103 (100%) | 6 | 22 | short_text | TEXT | 🔶 | ag-mvqifubq-945507ab / ag-mvxdhsnz-945507ab |
| `agent_kernel_bindings` | `profile_version` | 103/103 (100%) | 21 | 35 | short_text | TEXT | 🔶 | rp-00189e333090d908663f9c6e5 / rp-0045826c0a30cf5cd3080808d |
| `asset_templates` | `description` | 4/4 (100%) | 4 | 24 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 7x24 监控巡检与故障初判的数字员工模板。 / T028 验收：员工模板上架链路 |
| `asset_templates` | `digest` | 4/4 (100%) | 4 | 64 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 228c8d426a24dc5066d16617f9e5 / seeded-516c3802a9b0 |
| `asset_templates` | `name` | 4/4 (100%) | 4 | 13 | short_text | TEXT | （027 后新增表，不在 §3 表内） | T028 财务分析员工模板 / 客服质检员工 |
| `asset_templates` | `template_id` | 4/4 (100%) | 4 | 36 | short_text | TEXT | （027 后新增表，不在 §3 表内） | tpl_1585676bfe1d43e498083afd / tpl_5e394e9845c14a12b5efa219 |
| `audit_logs` | `action` | 39/39 (100%) | 3 | 6 | short_text | TEXT | ❌ | create / delete |
| `audit_logs` | `target_id` | 39/39 (100%) | 29 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 / 01a119fec368d460064339ab34dd |
| `audit_logs` | `target_type` | 39/39 (100%) | 4 | 18 | short_text | TEXT | ❌ | department / user |
| `business_entity_index` | `entity_type` | 12/12 (100%) | 3 | 8 | short_text | TEXT | ❌ | Customer / Order |
| `business_entity_index` | `name` | 12/12 (100%) | 6 | 3 | short_text | TEXT | ❌ | 产品A / 产品B |
| `business_entity_index` | `ontology_id` | 12/12 (100%) | 3 | 19 | short_text | TEXT | ❌ | ontology://customer / ontology://order |
| `capability_assets` | `asset_id` | 19/19 (100%) | 19 | 42 | short_text | TEXT | （027 后新增表，不在 §3 表内） | connector:1228f8478e1b458baa / connector:18cc27ed2bff48299b |
| `capability_assets` | `key` | 19/19 (100%) | 19 | 42 | short_text | TEXT | （027 后新增表，不在 §3 表内） | connector:1228f8478e1b458baa / connector:18cc27ed2bff48299b |
| `chat_sessions` | `message_count` | 57/57 (100%) | 11 | 2 | int | INTEGER | ✅ | 0 / 1 |
| `connector_installs` | `name` | 3/3 (100%) | 3 | 9 | short_text | TEXT | （027 后新增表，不在 §3 表内） | GitLab 生产 / Jira 项目管理 |
| `connector_installs` | `template_id` | 3/3 (100%) | 3 | 10 | short_text | TEXT | （027 后新增表，不在 §3 表内） | tpl-feishu / tpl-gitlab |
| `connector_installs` | `tool_id` | 3/3 (100%) | 3 | 32 | hex | TEXT | （027 后新增表，不在 §3 表内） | 4685945edfbc489793c04789f1e8 / 7399c6f0071847dfb264838f86dd |
| `document_jobs` | `createdAt` | 11/11 (100%) | 11 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-29 01:56:26.020000 / 2026-09-29 01:56:26.263000 |
| `document_jobs` | `documentId` | 11/11 (100%) | 5 | 32 | hex | TEXT | ❌ | 268de2b008bf4ccd9533421b1f02 / 4f473114f60c4e54a26ab926e3bf |
| `document_jobs` | `finishedAt` | 11/11 (100%) | 9 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-29 01:56:33.517000 / 2026-09-29 01:56:33.553000 |
| `document_jobs` | `jobId` | 11/11 (100%) | 11 | 40 | short_text | TEXT | ❌ | index_2cb57d59423e4e6c90ead9 / index_33f30856798b4099878e2e |
| `document_jobs` | `jobType` | 11/11 (100%) | 3 | 15 | short_text | TEXT | ❌ | document_index / document_parse |
| `document_jobs` | `startedAt` | 11/11 (100%) | 9 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-29 01:56:26.262000 / 2026-09-29 01:56:26.284000 |
| `document_jobs` | `updatedAt` | 11/11 (100%) | 9 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-29 01:56:33.517000 / 2026-09-29 01:56:33.553000 |
| `egress_allowlist` | `entry_id` | 7/7 (100%) | 7 | 39 | short_text | TEXT | （027 后新增表，不在 §3 表内） | eg-08f73869-5bac-4dcd-b93d-c / eg-2da2ccd2-1e55-4bae-b7f1-0 |
| `egress_allowlist` | `match_domain` | 7/7 (100%) | 7 | 22 | short_text | TEXT | （027 后新增表，不在 §3 表内） | anthropic.com / api.deepseek.com |
| `employees` | `memory_scope` | 12/12 (100%) | 3 | 10 | short_text | TEXT | （027 后新增表，不在 §3 表内） | department / personal |
| `end_users` | `password_salt` | 15/15 (100%) | 13 | 32 | hex | TEXT | ✅ | 0f0b0d3a00403241f6ac2a33a39b / 1be7794c0143c6e8749c4cd0f9cc |
| `enterprise_action_receipts` | `profile_version` | 95/95 (100%) | 7 | 35 | short_text | TEXT | ❌ | rp-00189e333090d908663f9c6e5 / rp-0045826c0a30cf5cd3080808d |
| `enterprise_tool_approvals` | `kernel_session_id` | 5/5 (100%) | 5 | 40 | short_text | TEXT | ❌ | dsh-0992eb85-582e-4f15-8a06- / dsh-34a528da-b0fe-4bd9-a378- |
| `enterprise_tool_approvals` | `message_id` | 5/5 (100%) | 5 | 40 | short_text | TEXT | ❌ | msg-255e38ab-74d7-419d-8be2- / msg-7ad310a5-21f6-463d-939a- |
| `enterprise_tool_approvals` | `profile_version` | 5/5 (100%) | 3 | 35 | short_text | TEXT | ❌ | rp-014c787df5582f561e0fd4fa6 / rp-022b8d88864055335308ddbec |
| `external_tools` | `usage_hint` | 5/5 (100%) | 5 | 104 | short_text | TEXT | 🔶 | 只读。参数 table 用 ecs_db_tables  / 只读。参数 table、column、可选 limit（ |
| `gate_events` | `reason` | 213/213 (100%) | 11 | 30 | short_text | TEXT | ❌ | all layers passed / audited |
| `gate_events` | `risk_level` | 213/213 (100%) | 3 | 2 | short_text | TEXT | ❌ | R0 / R2 |
| `kernel_event_inbox` | `message_id` | 355/355 (100%) | 3 | 40 | short_text | TEXT | ❌ | msg-159e87b9-b053-4dda-b87f- / msg-1d30765e-bd9a-4c59-a994- |
| `kernel_event_projections` | `ts` | 175/175 (100%) | 153 | 13 | epoch_ms | BIGINT | ❌ | 1794443401816 / 1794443401909 |
| `memories` | `l0_summary` | 350/350 (100%) | 3 | 19 | short_text | TEXT | ❌ | the full transcript / 你是谁？ |
| `memories` | `last_accessed_at` | 350/350 (100%) | 332 | 18 | epoch_s | TIMESTAMPTZ | ❌ | 1791941506.298484 / 1791941506.377871 |
| `memories` | `source_session_id` | 350/350 (100%) | 17 | 32 | hex | TEXT | ❌ | 013a7092e8d80cc2effdcd0f7a85 / 01a1964844a839d2df73a303826b |
| `presence_heartbeats` | `last_beat` | 5/5 (100%) | 5 | 15 | float | DOUBLE PRECISION | ❌ | 11466.604562647 / 15057.245115834 |
| `presence_heartbeats` | `session_id` | 5/5 (100%) | 5 | 32 | hex | TEXT | ❌ | 01a0e762d890d051d0e15a5fa680 / 01a0e81a8fd0a6c9602479709114 |
| `projects` | `title` | 13/13 (100%) | 6 | 13 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 049 T022 验证项目 / mogo |
| `runtime_profile_versions` | `content_hash` | 12/12 (100%) | 12 | 64 | hex | TEXT | ❌ | 064d5cfa3ee03d5f5d8a8926363f / 11cb5f3ed7ee7ee158c6af06d8d8 |
| `runtime_profile_versions` | `display_name` | 12/12 (100%) | 9 | 31 | short_text | TEXT | ❌ | agnes / agnes-ai |
| `runtime_profile_versions` | `model_name` | 12/12 (100%) | 8 | 32 | short_text | TEXT | ❌ | Qwen3.8-27B / agnes-2.5-flash |
| `runtime_profile_versions` | `published_at` | 12/12 (100%) | 12 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 07:19:00.996000 / 2026-09-28 13:00:50.461000 |
| `scheduled_job_runs` | `dispatch_lease_until` | 3/3 (100%) | 3 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-11-12 00:32:00.157000 / 2026-11-30 09:15:29.598250 |
| `scheduled_job_runs` | `message_id` | 3/3 (100%) | 3 | 40 | short_text | TEXT | ❌ | msg-159e87b9-b053-4dda-b87f- / msg-1d30765e-bd9a-4c59-a994- |
| `scheduled_job_runs` | `session_id` | 3/3 (100%) | 3 | 32 | hex | TEXT | ❌ | 01a1cd2954551141adbea8671765 / 01a22bbb1286eed823e8681ca893 |
| `session_presence_state` | `session_id` | 5/5 (100%) | 5 | 32 | hex | TEXT | ❌ | 01a0e762d890d051d0e15a5fa680 / 01a0e81a8fd0a6c9602479709114 |
| `skill_packages` | `root_prefix` | 8/8 (100%) | 7 | 24 | short_text | TEXT | ❌ | customer-voice-mining/ / juejin-scenario-routing/ |
| `skill_packages` | `slug` | 8/8 (100%) | 7 | 23 | short_text | TEXT | ❌ | customer-voice-mining / juejin-scenario-routing |
| `skill_quality_metrics` | `date` | 7/7 (100%) | 4 | 10 | short_text | TEXT | ❌ | 2026-09-28 / 2026-09-29 |
| `skill_quality_metrics` | `skill_key` | 7/7 (100%) | 6 | 42 | short_text | TEXT | ❌ | d7a165c334544747a6ac2b9bd474 / ed18e08366e24cae9745de8994cf |
| `skill_quality_metrics` | `successful_calls` | 7/7 (100%) | 4 | 1 | int | INTEGER | ❌ | 0 / 1 |
| `skill_quality_metrics` | `total_calls` | 7/7 (100%) | 4 | 1 | int | INTEGER | ❌ | 1 / 2 |
| `skills` | `notes` | 7/7 (100%) | 7 | 167 | short_text | TEXT | ✅ | 取数规范。所有数据都必须「先经本体、再取数」：用本体工具 / 客户声音掘金智能体的总入口与编排指南：定位 preset |
| `skills` | `package_digest` | 7/7 (100%) | 7 | 64 | hex | TEXT | ✅ | 072a9a690dc39a8f285cec6267a7 / 11f84320fe5672d74c3a64871d12 |
| `skills` | `package_id` | 7/7 (100%) | 7 | 32 | hex | TEXT | ✅ | 14506a535f5f4cf08bacb8e983bb / 2bee1fc3804d46ac9b842823fc14 |
| `skills` | `scenario` | 7/7 (100%) | 7 | 167 | short_text | TEXT | ✅ | 取数规范。所有数据都必须「先经本体、再取数」：用本体工具 / 客户声音掘金智能体的总入口与编排指南：定位 preset |
| `skills` | `summary` | 7/7 (100%) | 7 | 167 | short_text | TEXT | ✅ | 一次性导入全部内置技能：文档处理（Word / Exce / 取数规范。所有数据都必须「先经本体、再取数」：用本体工具 |
| `user_quota_policies` | `quota_tokens` | 5/5 (100%) | 3 | 9 | int | INTEGER | ❌ | 0 / 100000 |
| `user_skills` | `category` | 4/4 (100%) | 3 | 23 | short_text | TEXT | ❌ | Imported Expert Package / Workflow |
| `user_skills` | `description` | 4/4 (100%) | 4 | 110 | short_text | TEXT | ❌ | 一次性导入全部内置技能：文档处理（Word / Exce / 基于质检数据、投诉统计、接通率等指标，自动生成月度复盘提 |
| `user_skills` | `name` | 4/4 (100%) | 4 | 10 | short_text | TEXT | ❌ | 内置技能合集（全量） / 客服话术生成 |
| `user_skills` | `notes` | 4/4 (100%) | 4 | 105 | short_text | TEXT | ❌ | 处理投诉工单时快速生成标准回访话术 / 每周一上午自动汇总上周投诉工单并生成跟进优先级清单 |
| `user_skills` | `scenario` | 4/4 (100%) | 4 | 105 | short_text | TEXT | ❌ | 处理投诉工单时快速生成标准回访话术 / 每周一上午自动汇总上周投诉工单并生成跟进优先级清单 |
| `user_skills` | `skill_type` | 4/4 (100%) | 3 | 14 | short_text | TEXT | ❌ | composite_task / expert_package |
| `user_skills` | `summary` | 4/4 (100%) | 4 | 110 | short_text | TEXT | ❌ | 一次性导入全部内置技能：文档处理（Word / Exce / 基于质检数据、投诉统计、接通率等指标，自动生成月度复盘提 |
| `user_skills` | `type` | 4/4 (100%) | 3 | 14 | short_text | TEXT | ❌ | expert_package / workflow |
| `user_token_allocation_logs` | `action` | 8/8 (100%) | 4 | 13 | short_text | TEXT | ❌ | set / setup_default |
| `user_token_allocation_logs` | `after_quota_tokens` | 8/8 (100%) | 4 | 11 | int | INTEGER | ❌ | 0 / 100000 |
| `user_token_allocation_logs` | `delta_tokens` | 8/8 (100%) | 4 | 11 | int | INTEGER | ❌ | 0 / 100000 |
| `user_token_allocation_logs` | `reason` | 8/8 (100%) | 4 | 9 | short_text | TEXT | ❌ | 修改项目本周期额度 / 初始化企业总额度 |
| `user_token_allocation_logs` | `user_id` | 8/8 (100%) | 4 | 32 | short_text | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 / default_policy |
| `admin_sessions` | `ip` | 477/482 (99%) | 31 | 14 | short_text | TEXT | ❌ | 10.213.0.3 / 10.213.0.7 |
| `admin_sessions` | `user_agent` | 477/482 (99%) | 28 | 173 | short_text | TEXT | ❌ | 030-seed / 030-smoke |
| `token_usage_logs` | `intent` | 305/308 (99%) | 4 | 10 | short_text | TEXT | ❌ | chat / generation |
| `token_usage_logs` | `model_id` | 305/308 (99%) | 18 | 32 | hex | TEXT | ❌ | 01a0e60753b8dd33f7c3b3a07615 / 01a0e8189400d93733398c6b9465 |
| `token_usage_logs` | `request_title_en` | 305/308 (99%) | 4 | 20 | short_text | TEXT | ❌ | Chat / Compose |
| `token_usage_logs` | `request_title_zh` | 305/308 (99%) | 4 | 20 | short_text | TEXT | ❌ | Progressive Research / 任务规划 |
| `token_usage_logs` | `stage` | 305/308 (99%) | 5 | 23 | short_text | TEXT | ❌ | compose / dsh_agent_turn |
| `admin_sessions` | `revoked_at` | 475/482 (98%) | 56 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 03:40:08.365000 / 2026-09-28 05:42:23.466000 |
| `kernel_event_projections` | `item_id` | 169/175 (97%) | 37 | 98 | short_text | TEXT | ❌ | call_01a22bbb310170c791b8e0e / call_01a22bbb318b72efa140279 |
| `memories` | `archived_at` | 326/350 (93%) | 326 | 18 | epoch_s | TIMESTAMPTZ | ❌ | 1796030011.2088895 / 1796030011.2089381 |
| `employees` | `description` | 11/12 (92%) | 11 | 39 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 基于模板与法规库审查合同风险点并给出修订建议。 / 基于知识库为客服人员提供常见问题快速回答，支持 5G、套 |
| `agent_kernel_bindings` | `replaces_binding_id` | 94/103 (91%) | 29 | 40 | short_text | TEXT | 🔶 | akb-23493a0d-ceb5-4216-a612- / akb-23a5ccdd-6dc8-42ce-90c4- |
| `admin_login_challenges` | `used_tenant_id` | 61/68 (90%) | 3 | 37 | short_text | TEXT | ❌ | __platform__ / bonc-00897a39310063ab8118462 |
| `admin_accounts` | `org_name` | 5/6 (83%) | 3 | 5 | short_text | TEXT | ✅ | BOND / 平台控制台 |
| `chat_sessions` | `next_message_seq` | 43/57 (75%) | 9 | 2 | int | INTEGER | ✅ | 10 / 12 |
| `admin_model_groups` | `description` | 3/4 (75%) | 3 | 19 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 低延迟场景使用的轻量模型集合。 / 用于长文档分析与多轮检索的模型集合。 |
| `employees` | `employee_id` | 9/12 (75%) | 9 | 15 | short_text | TEXT | （027 后新增表，不在 §3 表内） | emp-content-001 / emp-cs-001 |
| `user_skills` | `draft_updated_at` | 3/4 (75%) | 3 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-11-11 09:26:56.844000 / 2026-11-11 09:26:56.879000 |
| `organizations` | `slug` | 3/5 (60%) | 3 | 12 | short_text | TEXT | ✅ | org-1 / org-overseas |

## 档3（中频）：73 个字段

| 表 | doc_key | 覆盖 | nd | 最长值 | 值形态 | 建议类型 | §3 决策 | 样本 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `admin_account_groups` | `description` | 3/3 (100%) | 2 | 10 | short_text | TEXT | 🔶 | 平台控制台内置账号组 / 系统内置账号组 |
| `admin_accounts` | `is_protected` | 6/6 (100%) | 2 | 5 | bool | BOOLEAN | ✅ | false / true |
| `admin_model_groups` | `api_key_encrypted` | 4/4 (100%) | 2 | 168 | short_text | TEXT | （027 后新增表，不在 §3 表内） | seeded-demo / xrBu4Ms2QFUJXMWGtxa0HTHfgl6L |
| `admin_model_groups` | `api_key_masked` | 4/4 (100%) | 2 | 12 | short_text | TEXT | （027 后新增表，不在 §3 表内） | sk-demo**** / sk-m****5a7c |
| `admin_model_groups` | `api_version` | 4/4 (100%) | 2 | 2 | short_text | TEXT | （027 后新增表，不在 §3 表内） | v1 |
| `admin_model_groups` | `base_url` | 4/4 (100%) | 2 | 25 | short_text | TEXT | （027 后新增表，不在 §3 表内） | http://172.16.65.221:3425 / https://api.openai.com/v1 |
| `admin_model_instances` | `health_status` | 14/14 (100%) | 2 | 7 | short_text | TEXT | 🔶 | healthy / unknown |
| `admin_recovery_tokens` | `used` | 3/3 (100%) | 2 | 5 | bool | BOOLEAN | ❌ | false / true |
| `admin_recovery_tokens` | `username` | 3/3 (100%) | 2 | 8 | short_text | TEXT | ❌ | admin / platform |
| `approval_requests` | `asset_id` | 2/2 (100%) | 2 | 25 | short_text | TEXT | （027 后新增表，不在 §3 表内） | emp-fin-001 / skill-competitor-analysis |
| `approval_requests` | `asset_type` | 2/2 (100%) | 2 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | employee / skill |
| `approval_requests` | `reason` | 2/2 (100%) | 2 | 25 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 竞品分析技能申请上架至组织技能市场。 / 财务分析助手需开通内部知识库与生产数据库只读权限。 |
| `approval_requests` | `status` | 2/2 (100%) | 2 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | approved / pending |
| `asset_templates` | `category` | 4/4 (100%) | 2 | 4 | short_text | TEXT | （027 后新增表，不在 §3 表内） | 数字员工 |
| `asset_templates` | `owner_id` | 4/4 (100%) | 2 | 32 | hex | TEXT | （027 后新增表，不在 §3 表内） | 01a0e60753b87b20be11bd9ccd91 / t028tenantadmin |
| `audit_logs` | `operator` | 39/39 (100%) | 2 | 9 | short_text | TEXT | ❌ | admin / mescadmin |
| `bw_probe2` | `v` | 2/2 (100%) | 2 | 1 | int | INTEGER | （027 后新增表，不在 §3 表内） | 1 / 3 |
| `bw_probe3` | `v` | 2/2 (100%) | 2 | 2 | int | INTEGER | （027 后新增表，不在 §3 表内） | 9 / 99 |
| `bw_probe_dbg` | `v` | 2/2 (100%) | 2 | 2 | int | INTEGER | （027 后新增表，不在 §3 表内） | 9 / 99 |
| `bw_probe_dbg2` | `v` | 2/2 (100%) | 2 | 2 | int | INTEGER | （027 后新增表，不在 §3 表内） | 9 / 99 |
| `dag_definitions` | `orchestration_id` | 3/3 (100%) | 2 | 22 | short_text | TEXT | 🔶 | competitor_deep_dive / zjf-complaint-workflow |
| `document_jobs` | `attempts` | 11/11 (100%) | 2 | 1 | int | INTEGER | ❌ | 1 / 3 |
| `document_jobs` | `error` | 11/11 (100%) | 2 | 20 | short_text | TEXT | ❌ | 知识库尚未选择 embedding 模型 |
| `document_jobs` | `progress` | 11/11 (100%) | 2 | 3 | int | INTEGER | ❌ | 100 / 20 |
| `employees` | `skill_access_mode` | 12/12 (100%) | 2 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | all / selected |
| `employees` | `tool_access_mode` | 12/12 (100%) | 2 | 8 | short_text | TEXT | （027 后新增表，不在 §3 表内） | all / selected |
| `end_user_org_relations` | `is_primary` | 31/31 (100%) | 2 | 5 | bool | BOOLEAN | ✅ | false / true |
| `enterprise_session_approval_grants` | `source_action_id` | 2/2 (100%) | 2 | 37 | short_text | TEXT | ❌ | call_02ab4808abd8288a94f9918 / call_0341309da3b8a6a824eafd2 |
| `enterprise_tool_approvals` | `decided_by` | 5/5 (100%) | 2 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 |
| `enterprise_tool_approvals` | `grant_scope` | 5/5 (100%) | 2 | 7 | short_text | TEXT | ❌ | once / session |
| `enterprise_tool_approvals` | `reason` | 5/5 (100%) | 2 | 59 | short_text | TEXT | ❌ | MOGO policy requires approva / MOVO policy requires approva |
| `enterprise_tool_approvals` | `scope_key` | 5/5 (100%) | 2 | 64 | hex | TEXT | ❌ | c6c1ccfb82cd58b5b494b216ca49 / c8d746ceb9eceeda6a1b91141eef |
| `external_search_configs` | `health_status` | 3/3 (100%) | 2 | 8 | short_text | TEXT | 🔶 | failed / untested |
| `external_search_configs` | `last_error` | 3/3 (100%) | 2 | 166 | short_text | TEXT | 🔶 | <html>  <head><title>502 Bad |
| `gate_events` | `autonomy_level` | 213/213 (100%) | 2 | 2 | short_text | TEXT | ❌ | L3 |
| `hook_rules` | `rule_type` | 2/2 (100%) | 2 | 5 | short_text | TEXT | 🔶 | event / guard |
| `hook_rules` | `scope` | 2/2 (100%) | 2 | 9 | short_text | TEXT | 🔶 | knowledge / tool |
| `position_role_migrations` | `completed_at` | 2/2 (100%) | 2 | 26 | time_iso | TIMESTAMPTZ | ❌ | 2026-09-28 03:20:35.469000 / 2026-09-30 09:45:22.258000 |
| `position_role_migrations` | `completed_by` | 2/2 (100%) | 2 | 10 | short_text | TEXT | ❌ | admin / admin_bond |
| `position_roles` | `protected` | 6/6 (100%) | 2 | 5 | bool | BOOLEAN | ✅ | false / true |
| `position_roles` | `skill_access_mode` | 6/6 (100%) | 2 | 8 | short_text | TEXT | ✅ | all / selected |
| `position_roles` | `tool_access_mode` | 6/6 (100%) | 2 | 8 | short_text | TEXT | ✅ | all / selected |
| `runtime_profile_versions` | `model_source_tenant_id` | 12/12 (100%) | 2 | 37 | short_text | TEXT | ❌ | bonc-00897a39310063ab8118462 / org-0139d0e31290b324f569e17f |
| `runtime_profile_versions` | `subject_user_id` | 12/12 (100%) | 2 | 32 | hex | TEXT | ❌ | 01a0e60753b8e89bec6ed1328a92 / 01a1a59dd5f8dcc964c01d2891c6 |
| `scheduled_job_runs` | `dispatch_owner` | 3/3 (100%) | 2 | 22 | short_text | TEXT | ❌ | scheduler-0e66b7f2f63a / scheduler-e7aed47e2fc3 |
| `scheduled_job_runs` | `error` | 3/3 (100%) | 2 | 9 | short_text | TEXT | ❌ | cancelled / failed |
| `scheduled_jobs` | `last_session_id` | 2/2 (100%) | 2 | 32 | hex | TEXT | 🔶 | 01a22bbb1286eed823e8681ca893 / 01a22bbb2bf9201fa7ac06f6e257 |
| `scheduled_jobs` | `prompt` | 2/2 (100%) | 2 | 72 | short_text | TEXT | 🔶 | 列出今天需要回访/跟进的投诉工单（含客户、工单号、到期时 / 请汇总本周五移动客户部的投诉工单，分类统计资费争议/网络 |
| `scheduled_jobs` | `run_at` | 2/2 (100%) | 2 | 19 | time_iso | TIMESTAMPTZ | 🔶 | 2026-11-12 08:30:00 / 2026-11-13 17:00:00 |
| `scheduled_jobs` | `session_title_template` | 2/2 (100%) | 2 | 11 | short_text | TEXT | 🔶 | 周报·{date} / 早间提醒·{date} |
| `skill_packages` | `kind` | 8/8 (100%) | 2 | 14 | short_text | TEXT | ❌ | expert_package / ordinary |
| `skills` | `category` | 7/7 (100%) | 2 | 23 | short_text | TEXT | ✅ | Imported Expert Package / Imported Skill |
| `skills` | `package_kind` | 7/7 (100%) | 2 | 14 | short_text | TEXT | ✅ | expert_package / ordinary |
| `skills` | `skill_type` | 7/7 (100%) | 2 | 14 | short_text | TEXT | ✅ | expert_package / ordinary |
| `tenants` | `admin_username` | 3/3 (100%) | 2 | 10 | short_text | TEXT | ✅ | admin / admin_bond |
| `user_quota_policies` | `scope_id` | 5/5 (100%) | 2 | 15 | short_text | TEXT | ❌ | 049-t022-verify |
| `user_quota_policies` | `scope_type` | 5/5 (100%) | 2 | 7 | short_text | TEXT | ❌ | all / project |
| `user_skills` | `role` | 4/4 (100%) | 2 | 9 | short_text | TEXT | ❌ | execution / style |
| `user_skills` | `skill_contract_version` | 4/4 (100%) | 2 | 14 | short_text | TEXT | ❌ | dsh-package-v1 / v1 |
| `user_token_allocation_logs` | `operator` | 8/8 (100%) | 2 | 10 | short_text | TEXT | ❌ | admin / admin_bond |
| `user_quota_policies` | `updated_by` | 4/5 (80%) | 2 | 10 | short_text | TEXT | ❌ | admin / admin_bond |
| `external_search_configs` | `last_test_at` | 2/3 (67%) | 2 | 26 | time_iso | TIMESTAMPTZ | 🔶 | 2026-09-29 07:31:59.124000 / 2026-09-29 07:38:44.012000 |
| `trust_ratings` | `asset_id` | 2/3 (67%) | 2 | 21 | short_text | TEXT | （027 后新增表，不在 §3 表内） | skill-meeting-minutes / tool-web-search |
| `trust_ratings` | `score` | 2/3 (67%) | 2 | 4 | float | DOUBLE PRECISION | （027 后新增表，不在 §3 表内） | 0.71 / 0.92 |
| `organizations` | `owner_user_id` | 3/5 (60%) | 2 | 32 | hex | TEXT | ✅ | 01a0f1b453505b85ee4cfdce07b6 |
| `organizations` | `total_points` | 3/5 (60%) | 2 | 11 | int | INTEGER | ✅ | 0 / 10000000000 |
| `token_usage_logs` | `project_id` | 162/308 (53%) | 2 | 7 | short_text | TEXT | ❌ | default |
| `admin_sessions` | `backfilled_at` | 195/482 (40%) | 195 | 32 | time_iso | TIMESTAMPTZ | ❌ | 2026-11-30 09:56:44.042243+0 / 2026-11-30 09:56:44.051401+0 |
| `knowledge_resources` | `resource_type` | 4/11 (36%) | 2 | 8 | short_text | TEXT | ✅ | diagram / document |
| `knowledge_resources` | `size` | 4/11 (36%) | 4 | 7 | int | INTEGER | ✅ | 12890 / 2231400 |
| `business_entity_index` | `code` | 4/12 (33%) | 2 | 8 | short_text | TEXT | ❌ | CUST-001 / CUST-002 |
| `business_entity_index` | `orderNo` | 4/12 (33%) | 2 | 7 | short_text | TEXT | ❌ | ORD-001 / ORD-002 |
| `business_entity_index` | `sku` | 4/12 (33%) | 2 | 7 | short_text | TEXT | ❌ | SKU-001 / SKU-002 |

## 不建议扁平化：185 个字段

对象/数组值、强类型形态混杂（同一字段既存时间戳又存数字/文本）、超长文本（最长值 > 500 字符），或值全为空/空串（扁平化后只能恒 NULL）。

| 表 | doc_key | 覆盖 | 最长值 | JSON 类型 | 原因 |
| --- | --- | --- | --- | --- | --- |
| `admin_login_challenges` | `candidates` | 100% | 400 | array | 嵌套 |
| `admin_model_groups` | `model_ids` | 75% | 108 | array | 嵌套 |
| `admin_model_instances` | `api_secret_encrypted` | 100% | 0 | string | 空值/空串为主 |
| `admin_model_instances` | `api_secret_masked` | 100% | 0 | string | 空值/空串为主 |
| `admin_model_instances` | `api_version` | 100% | 0 | string | 空值/空串为主 |
| `admin_model_instances` | `capabilities` | 100% | 21 | array | 嵌套 |
| `admin_model_instances` | `last_error` | 100% | 0 | string | 空值/空串为主 |
| `admin_model_instances` | `org_id` | 100% | 0 | string | 空值/空串为主 |
| `admin_model_instances` | `runtime_kind` | 21% | 0 | string | 空值/空串为主 |
| `agent_kernel_bindings` | `active_turn` | 100% | 661740 | null,object | 嵌套 |
| `agent_kernel_bindings` | `base_commit` | 91% | 0 | null | 空值/空串为主 |
| `agent_kernel_bindings` | `device_id` | 91% | 0 | null | 空值/空串为主 |
| `agent_kernel_bindings` | `dsh_workspace_id` | 91% | 0 | null | 空值/空串为主 |
| `agent_kernel_bindings` | `git_branch` | 91% | 0 | null | 空值/空串为主 |
| `asset_templates` | `content` | 100% | 81 | object | 嵌套 |
| `asset_templates` | `gate_report` | 100% | 69 | object | 嵌套 |
| `asset_templates` | `versions` | 100% | 251 | array | 嵌套 |
| `audit_logs` | `payload` | 100% | 497 | object | 嵌套 |
| `capability_assets` | `contract` | 100% | 52 | object | 嵌套 |
| `capability_assets` | `owner` | 100% | 0 | string | 空值/空串为主 |
| `capability_assets` | `owner_role` | 100% | 0 | string | 空值/空串为主 |
| `capability_assets` | `versions` | 100% | 2 | array | 嵌套 |
| `chat_messages` | `documents` | 100% | 597 | array | 嵌套 |
| `chat_messages` | `evidence_bundles` | 52% | 29654 | array | 嵌套 |
| `chat_messages` | `execution_events` | 100% | 103218 | array | 嵌套 |
| `chat_messages` | `images` | 100% | 2 | array | 嵌套 |
| `chat_messages` | `plan` | 4% | 0 | null | 空值/空串为主 |
| `chat_messages` | `progress` | 4% | 0 | null | 空值/空串为主 |
| `chat_sessions` | `active_document` | 81% | 0 | null | 空值/空串为主 |
| `chat_sessions` | `active_document_id` | 81% | 0 | string | 空值/空串为主 |
| `chat_sessions` | `document_registry` | 81% | 2 | array | 嵌套 |
| `chat_sessions` | `employee_model_config` | 2% | 0 | null | 空值/空串为主 |
| `chat_sessions` | `employee_profile` | 2% | 406 | object | 嵌套 |
| `chat_sessions` | `end_reason` | 81% | 0 | string | 空值/空串为主 |
| `chat_sessions` | `ended_at` | 81% | 0 | null | 空值/空串为主 |
| `chat_sessions` | `knowledge_base_ids` | 2% | 0 | null | 空值/空串为主 |
| `chat_sessions` | `last_scheduled_run` | 5% | 114 | object | 嵌套 |
| `chat_sessions` | `latest_artifact_ref` | 81% | 0 | null | 空值/空串为主 |
| `dag_definitions` | `document` | 100% | 1822 | object | 嵌套 |
| `dag_definitions` | `layout` | 33% | 107 | object | 嵌套 |
| `document_jobs` | `payload` | 100% | 1783 | object | 嵌套 |
| `document_jobs` | `result` | 100% | 717 | object | 嵌套 |
| `dsh_plugin_installations` | `archive_digest` | 100% | 0 | string | 空值/空串为主 |
| `dsh_plugin_installations` | `archive_id` | 100% | 0 | string | 空值/空串为主 |
| `dsh_plugin_installations` | `availability` | 100% | 342 | object | 嵌套 |
| `dsh_plugin_installations` | `owner_user_id` | 100% | 0 | string | 空值/空串为主 |
| `dsh_plugin_installations` | `registry` | 100% | 0 | string | 空值/空串为主 |
| `dsh_plugin_installations` | `tool_names` | 100% | 2 | array | 嵌套 |
| `egress_allowlist` | `path_prefix` | 100% | 0 | string | 空值/空串为主 |
| `egress_allowlist` | `tool_id` | 100% | 0 | string | 空值/空串为主 |
| `employee_api_keys` | `expires_at` | 100% | 0 | null | 空值/空串为主 |
| `employee_api_keys` | `last_used_at` | 100% | 0 | null | 空值/空串为主 |
| `employee_api_keys` | `revoked_at` | 100% | 0 | null | 空值/空串为主 |
| `employees` | `avatar` | 67% | 0 | string | 空值/空串为主 |
| `employees` | `capabilities` | 100% | 138 | object | 嵌套 |
| `employees` | `deleted_at` | 25% | 0 | null | 空值/空串为主 |
| `employees` | `harness_profile_ref` | 25% | 0 | string | 空值/空串为主 |
| `employees` | `knowledge_base_ids` | 25% | 2 | array | 嵌套 |
| `employees` | `member_user_ids` | 100% | 36 | array | 嵌套 |
| `employees` | `model_config` | 25% | 2 | object | 嵌套 |
| … | 另有 125 个 | | | | |
