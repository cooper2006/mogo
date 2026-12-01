# OpenAPI artifact 重生成清单（2026-12-01）

> 背景：`tools/openapi/generate.py --check` 长期为假绿（先写盘再比对，恒成功）与逐字节比对（格式抖动即红），
> 两处缺陷修复后暴露出 artifact 已长期未跟随实现。本清单记录本次重生成的全部语义变化，供评审逐条核对。
> 生成命令：`python3 tools/openapi/generate.py --service <svc>`；校验：`--check` 三服务均 rc=0。

## 汇总

| 服务 | paths（旧 → 新） | 新增端点 | 删除端点 | 新增 schema | 删除 schema | 修改 schema |
|---|---|---|---|---|---|---|
| admin-api | 212 → 287 | +76 | -1 | +38 | -1 | 5 |
| chat-api | 190 → 266 | +76 | -0 | +25 | -1 | 6 |
| document-parser | 10 → 10 | +0 | -0 | +0 | -0 | 0 |

## admin-api

### 新增端点（76）

按前缀聚合：

| 前缀 | 数量 |
|---|---|
| `/api/v1/memories` | 11 |
| `/api/v1/settings` | 10 |
| `/api/v1/directory` | 7 |
| `/api/v1/employees` | 7 |
| `/api/v1/templates` | 7 |
| `/api/v1/dsh-plugins` | 6 |
| `/api/v1/capabilities` | 5 |
| `/api/v1/models` | 5 |
| `/api/v1/admin` | 4 |
| `/api/v1/offline-packages` | 4 |
| `/api/v1/skills` | 3 |
| `/api/v1/sandbox-executions` | 2 |
| `/api/v1/sandbox-images` | 2 |
| `/api/v1/deployment` | 1 |
| `/api/v1/system-audit` | 1 |
| `/api/v1/traffic-allocations` | 1 |

<details><summary>完整端点清单</summary>

- `/api/v1/admin/approvals/todos`
- `/api/v1/admin/approvals/todos/admin`
- `/api/v1/admin/approvals/todos/{ticket_id}/decide`
- `/api/v1/admin/compatibility/pipeline-support`
- `/api/v1/capabilities/list`
- `/api/v1/capabilities/list/dag_definition`
- `/api/v1/capabilities/list/employee`
- `/api/v1/capabilities/register`
- `/api/v1/capabilities/{asset_id}`
- `/api/v1/deployment/status`
- `/api/v1/directory/departments/import-commit`
- `/api/v1/directory/departments/import-preview`
- `/api/v1/directory/departments/import-template`
- `/api/v1/directory/invites/{invite_id}/members`
- `/api/v1/directory/invites/{invite_id}/revoke`
- `/api/v1/directory/scope-departments`
- `/api/v1/directory/scope-users`
- `/api/v1/dsh-plugins`
- `/api/v1/dsh-plugins/install`
- `/api/v1/dsh-plugins/upload`
- `/api/v1/dsh-plugins/{plugin_id}`
- `/api/v1/dsh-plugins/{plugin_id}/enabled`
- `/api/v1/dsh-plugins/{plugin_id}/verify`
- `/api/v1/employees`
- `/api/v1/employees/catalog/resources`
- `/api/v1/employees/{employee_id}`
- `/api/v1/employees/{employee_id}/api-keys`
- `/api/v1/employees/{employee_id}/api-keys/{key_id}`
- `/api/v1/employees/{employee_id}/releases`
- `/api/v1/employees/{employee_id}/status`
- `/api/v1/memories/admin`
- `/api/v1/memories/admin/approvals`
- `/api/v1/memories/admin/governance/offboard`
- `/api/v1/memories/admin/governance/project-archive`
- `/api/v1/memories/admin/policies`
- `/api/v1/memories/admin/stats`
- `/api/v1/memories/admin/{memory_id}`
- `/api/v1/memories/admin/{memory_id}/approve`
- `/api/v1/memories/admin/{memory_id}/archive`
- `/api/v1/memories/admin/{memory_id}/reject`
- `/api/v1/memories/admin/{memory_id}/restore`
- `/api/v1/models/groups`
- `/api/v1/models/groups/{group_id}`
- `/api/v1/models/instances/{instance_id}/enable-vision`
- `/api/v1/models/instances/{instance_id}/test-knowledge`
- `/api/v1/models/instances/{instance_id}/test-vision`
- `/api/v1/offline-packages`
- `/api/v1/offline-packages/export`
- `/api/v1/offline-packages/import`
- `/api/v1/offline-packages/mode`
- `/api/v1/sandbox-executions`
- `/api/v1/sandbox-executions/{record_id}`
- `/api/v1/sandbox-images/export`
- `/api/v1/sandbox-images/import`
- `/api/v1/settings/knowledge/source`
- `/api/v1/settings/menus`
- `/api/v1/settings/sandbox/settings`
- `/api/v1/settings/sandbox/status`
- `/api/v1/settings/topic-admission`
- `/api/v1/settings/topic-admission/changes`
- `/api/v1/settings/topic-admission/preview`
- `/api/v1/settings/topic-admission/rules`
- `/api/v1/settings/topic-admission/summary`
- `/api/v1/settings/topic-admission/test`
- `/api/v1/skills/{skill_id}/dependency-records`
- `/api/v1/skills/{skill_id}/dependency-records/{record_id}`
- `/api/v1/skills/{skill_id}/dependency-status`
- `/api/v1/system-audit/export`
- `/api/v1/templates`
- `/api/v1/templates/{template_id}`
- `/api/v1/templates/{template_id}/clone`
- `/api/v1/templates/{template_id}/clones`
- `/api/v1/templates/{template_id}/publish`
- `/api/v1/templates/{template_id}/unpublish`
- `/api/v1/templates/{template_id}/upgrade`
- `/api/v1/traffic-allocations/projects-with-usage`

</details>

### 删除端点（1）

- `/api/v1/traffic-allocations/projects/{project_id}`（实现中已不存在，属重构移除）

### 新增 schema（38）

`AdminApprovalDecision`, `Body_department_import_commit_api_v1_directory_departments_import_commit_post`, `Body_department_import_preview_api_v1_directory_departments_import_preview_post`, `Body_upload_plugin_api_v1_dsh_plugins_upload_post`, `CallSiteInfo`, `ClonePayload`, `EmployeeKeyCreatePayload`, `EmployeePayload`, `EmployeeStatusPayload`, `EnabledRequest`, `InstallRequest`, `KnowledgeModelTestPayload`, `KnowledgeSourcePayload`, `MemoryApprovalPayload`, `MemoryPoliciesPayload`, `MemoryQuota`, `MenuNode`, `MenuPlanPayload`, `MenuPlanResponse`, `MenuResetResponse`, `ModelGroupPayload`, `OffboardPayload`, `OfflineMode`, `PipelineSupportResponse`, `ProjectArchivePayload`, `PromotionApprovalResolution`, `ReasonPayload`, `SourceMapping`, `TemplatePayload`, `TopicChangesPayload`, `TopicDraftTestPayload`, `TopicPolicyPayload`, `TopicRule`, `TopicTerm`, `TopicTestPayload`, `UpdateQueueRequest`, `UpgradePayload`, `VisibilityRule`

### 删除 schema（1）

`ProjectPayload`（已无 `$ref` 引用，无悬空）

### 已有 schema 字段变更（5）

| schema | 变化数 | 明细 |
|---|---|---|
| `ModelDiscoverPayload` | 1 | add `/properties/groupId` |
| `ModelInstancePayload` | 2 | add `/properties/pricing`; add `/properties/groupId` |
| `PresentationSettingsPayload` | 7 | del `/required`; del `/properties/visionModelId`; del `/properties/imageModelId/minLength`; add `/properties/imageModelId/default`; add `/properties/enabled`; del `/properties/llmModelId/minLength` |
| `RetrievalSettingsPayload` | 2 | del `/properties/dedupByDocument`; del `/properties/maxChunksPerDocument` |
| `SetupExternalSearchRequest` | 1 | val `/properties/provider/pattern` ^(tavily|serper|serpapi|baidu_qianfan|vo -> ^(deepseek|tavily|serper|serpapi|baidu_q |

## chat-api

### 新增端点（76）

按前缀聚合：

| 前缀 | 数量 |
|---|---|
| `/api/v1/dsh-plugins` | 12 |
| `/api/v1/sessions` | 12 |
| `/api/v1/orchestration-runs` | 8 |
| `/api/v1/chat` | 5 |
| `/api/v1/employees` | 3 |
| `/api/v1/knowledge` | 3 |
| `/api/v1/organization-skills` | 3 |
| `/api/v1/projects` | 3 |
| `/api/v1/desktop` | 2 |
| `/api/v1/dsh` | 2 |
| `/api/v1/models` | 2 |
| `/api/v1/personal-knowledge` | 2 |
| `/api/v1/plaza` | 2 |
| `/api/v1/session-snapshots` | 2 |
| `/api/v1/skills` | 2 |
| `/internal/sandbox-audits/{message_id}` | 2 |
| `/api/v1/_health` | 1 |
| `/api/v1/directories` | 1 |
| `/api/v1/documents` | 1 |
| `/api/v1/me` | 1 |
| `/api/v1/memories` | 1 |
| `/api/v1/organization-tools` | 1 |
| `/api/v1/session-shares` | 1 |
| `/internal/dsh/plugin-archives` | 1 |
| `/internal/dsh/skill-bundles` | 1 |
| `//plugin-ui/launch` | 1 |
| `//plugin-ui/{path}` | 1 |

<details><summary>完整端点清单</summary>

- `/api/v1/_health/check-catalog-ready`
- `/api/v1/chat/file-previews`
- `/api/v1/chat/file-previews/drafts`
- `/api/v1/chat/file-previews/drafts/content`
- `/api/v1/chat/file-previews/{identifier}/callback`
- `/api/v1/chat/file-previews/{session_id}/content`
- `/api/v1/desktop/dsh/sessions/{kernel_session_id}/question-answers`
- `/api/v1/desktop/release`
- `/api/v1/directories`
- `/api/v1/documents/edit-source`
- `/api/v1/dsh-plugins/personal/execution-access`
- `/api/v1/dsh-plugins/personal/selectable-commands`
- `/api/v1/dsh-plugins/personal/selectable-skills`
- `/api/v1/dsh-plugins/personal/ui-sessions/{kernel_session_id}`
- `/api/v1/dsh-plugins/personal/{plugin_id}/ui-launch`
- `/api/v1/dsh-plugins/{scope}`
- `/api/v1/dsh-plugins/{scope}/install`
- `/api/v1/dsh-plugins/{scope}/preflight`
- `/api/v1/dsh-plugins/{scope}/upload`
- `/api/v1/dsh-plugins/{scope}/{plugin_id}`
- `/api/v1/dsh-plugins/{scope}/{plugin_id}/enabled`
- `/api/v1/dsh-plugins/{scope}/{plugin_id}/verify`
- `/api/v1/dsh/conversations/{conversation_id}/questions`
- `/api/v1/dsh/conversations/{conversation_id}/questions/{question_id}/answer`
- `/api/v1/employees`
- `/api/v1/employees/me/by-key`
- `/api/v1/employees/{employee_id}`
- `/api/v1/knowledge/organization/documents`
- `/api/v1/knowledge/references`
- `/api/v1/knowledge/source/current`
- `/api/v1/me/capability-preferences`
- `/api/v1/memories/{memory_id}/promote/request`
- `/api/v1/models/available-by-org`
- `/api/v1/models/{model_id}/test-vision`
- `/api/v1/orchestration-runs`
- `/api/v1/orchestration-runs/recovery-sweep`
- `/api/v1/orchestration-runs/todos`
- `/api/v1/orchestration-runs/{run_id}`
- `/api/v1/orchestration-runs/{run_id}/cancel`
- `/api/v1/orchestration-runs/{run_id}/decisions`
- `/api/v1/orchestration-runs/{run_id}/reassign`
- `/api/v1/orchestration-runs/{run_id}/review`
- `/api/v1/organization-skills/catalog`
- `/api/v1/organization-skills/{skill_id}/dependency-retry`
- `/api/v1/organization-skills/{skill_id}/dependency-status`
- `/api/v1/organization-tools/catalog`
- `/api/v1/personal-knowledge/selection`
- `/api/v1/personal-knowledge/selection/{resource_id}`
- `/api/v1/plaza/templates`
- `/api/v1/plaza/templates/{template_id}`
- `/api/v1/projects/departments`
- `/api/v1/projects/member-candidates`
- `/api/v1/projects/{project_id}`
- `/api/v1/session-shares/{token}/join`
- `/api/v1/session-snapshots/{snapshot_id}`
- `/api/v1/session-snapshots/{token}`
- `/api/v1/sessions/{session_id}/archive`
- `/api/v1/sessions/{session_id}/capability-baseline`
- `/api/v1/sessions/{session_id}/capability-baseline/from-preferences`
- `/api/v1/sessions/{session_id}/capability-baseline/promote`
- `/api/v1/sessions/{session_id}/capability-baseline/rollback`
- `/api/v1/sessions/{session_id}/fork`
- `/api/v1/sessions/{session_id}/live`
- `/api/v1/sessions/{session_id}/participants`
- `/api/v1/sessions/{session_id}/participants/me`
- `/api/v1/sessions/{session_id}/participants/{user_id}`
- `/api/v1/sessions/{session_id}/pin`
- `/api/v1/sessions/{session_id}/snapshot-share`
- `/api/v1/skills/{skill_id}/dependency-retry`
- `/api/v1/skills/{skill_id}/dependency-status`
- `/internal/dsh/plugin-archives/{archive_id}`
- `/internal/dsh/skill-bundles/{file_id}`
- `/internal/sandbox-audits/{message_id}/calls/{call_id}/files/{file_index}`
- `/internal/sandbox-audits/{message_id}/calls/{call_id}/{kind}`
- `/plugin-ui/launch`
- `/plugin-ui/{path}`

</details>

### 新增 schema（25）

`BaselineUpdatePayload`, `Body_upload_plugin_api_v1_dsh_plugins__scope__upload_post`, `CancelPayload`, `DecisionPayload`, `DirectoryCreate`, `DraftPreviewRequest`, `EnabledRequest`, `InstallRequest`, `MemoryPromotePayload`, `MemoryPromoteRequestPayload`, `OntologySelection`, `PreferenceUpdatePayload`, `PreviewRequest`, `ProjectPatch`, `QuestionAnswer`, `QuestionAnswerReceipt`, `QuestionReply`, `ReassignPayload`, `ReviewPayload`, `SessionFlagUpdate`, `SessionFork`, `SnapshotRequest`, `StartRunPayload`, `app__api__endpoints__session_shares__CreateShareRequest`, `app__api__endpoints__skill_shares__CreateShareRequest`

### 删除 schema（1）

`CreateShareRequest`（已无 `$ref` 引用，无悬空）

### 已有 schema 字段变更（6）

| schema | 变化数 | 明细 |
|---|---|---|
| `ChatRequest` | 3 | add `/properties/selectedPluginIds`; add `/properties/memoryScope`; add `/properties/ontology` |
| `MessageIn` | 4 | add `/properties/seq`; add `/properties/user_id`; add `/properties/legacy_key`; add `/properties/author` |
| `ModelGatewayRequest` | 1 | add `/properties/knowledgeQaEnabled` |
| `SearchRequest` | 2 | add `/properties/ontology_scope`; add `/properties/ontology_ids` |
| `SessionCreate` | 1 | add `/properties/employeeId` |
| `ToolExecuteRequest` | 1 | add `/properties/currentSkillName` |

## document-parser

无语义变化（artifact 已与实现一致，本次未改动文件）。

## 校验记录

- [x] `--check` 三服务 rc=0（语义比对，忽略键序与末尾换行）
- [x] `$ref` 悬空 0（admin 151 / chat 128 / doc 16 个引用全部可解析）
- [x] `info.version` 保持 `0.2.10`
- [x] 端点删除项已逐条对照实现确认（如 `traffic-allocations/projects/{project_id}` 仅剩 `/policy` 子路径）
