# Tasks: 普通用户会话能力偏好（066）

**Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)
**约定**：`[x]` 已完成并有验证证据；`[ ]` 未完成。任务编号即提交与日志引用号。

## Phase 1 · 偏好文档与存储（US1/US2 底座）

- [x] T-001 `app/capability_preferences/document.py`：八段文档 schema（`extra="forbid"`）、容错解析 `parse_document`、`dump_preferences`、`is_empty`（FR-002 / FR-010 / Edge「数据损坏」）
- [x] T-002 `app/capability_preferences/store.py`：`user_capability_preferences` 集合、`load/load_raw/save`、版本乐观锁（冲突抛 `PreferenceConflict` → 409，FR-010/SC-008）
- [x] T-003 校验：`document.py` 层拒绝非法枚举值（插件模式、记忆范围、本体两态），未知字段一律 422

## Phase 2 · 写入校验与端点（FR-015/018/021/023/024/030/032）

- [x] T-004 `app/capability_preferences/validation.py`：工具加法 422（FR-021）、插件安装 id 可见性（FR-024）、`deferred` 需运行模式为 `on_demand`（FR-023）、本体两态互斥与可见性（FR-018）、员工可绑定（FR-015）、模型可用（FR-013）
- [x] T-005 `app/api/endpoints/capability_preferences.py`：`GET/PUT /me/capability-preferences`，返回 `preferences + catalog + invalid + runtimeMode`；409 冲突；422 错误码
- [x] T-006 `app/main.py` 挂载路由；身份只取 `require_end_user_principal`（FR-030）
- [x] T-007 结构化日志：写入成功、写入被拒两类事件（FR-032）；失效项走读取响应的 `invalid` 标记

## Phase 3 · 插件放置接入（FR-023~FR-025 / SC-010 / US7）

- [x] T-008 `app/capability_preferences/placement.py`：读取偏好产出常驻插件集合（无插件偏好段时返回 `None`），异常降级为 `None`（零回归）
- [x] T-009 `compiler.compile(preferred_plugin_ids=...)` + `service.py` + `synchronizer.py` 透传：常驻 = 偏好 eager ∪ 轮级显式选中，其余进 `deferred_plugins`；无偏好 eager 时保持 065 原行为
- [x] T-010 单测：偏好 eager 生效、非按需降级、无偏好零回归

## Phase 4 · 会话基线与创建期注入

- [x] T-011 会话创建时物化 `capability_baseline`（含"来自哪个偏好版本" `source_version` 与限长 `history`），`GET/PUT /sessions/{id}/capability-baseline` + `rollback` / `from-preferences` / `promote`（FR-026/FR-027）；实现 `app/capability_preferences/baseline.py`、`app/api/endpoints/capability_baseline.py`，测试 `tests/capability_preferences/test_baseline.py`（18）
- [x] T-012 创建期注入：默认模型 / 知识库与问答模式 / 默认员工（请求未指定时由服务端解析，FR-012/FR-013/FR-014/FR-015）；实现 `app/capability_preferences/turn_defaults.py` + `app/api/endpoints/dsh_chat.py` 注入点，测试 `tests/capability_preferences/test_effective.py`（13）
- [x] T-013 工具减法接入默认工具集（FR-021 生效侧）：`compiler.compile(disabled_tool_ids=...)` + `service.py` / `synchronizer.py` 透传；本体生效集合求交（FR-019 生效侧）：`effective.ontology_filter` 接入 `/business-index/search`；测试 `test_compiler_placement.py` + `test_seams.py`（7）
- [ ] T-014 知识库与技能的**权威**可见性校验（当前仅结构校验）——**口径已定（2026-11-27），不属阻塞待办**：权威数据在 admin-api / 知识库服务，chat-api 只有 `knowledge_directories` / `personal_knowledge_directories` / `knowledge_documents` 投影。066 / 067 统一为「客户端按可见集合过滤候选 + 服务端只做结构校验并剔除不可解析 id」，不新增授权判定；若日后要求服务端权威复核，另立特性。
- [x] T-015 记忆范围成员校验：personal 恒可用；project/department 依据 `resolve_viewer_from_identity` 的可见项目/部门判定（FR-010）

## Phase 5 · 界面

- [x] T-016 user-web「偏好设置」页：八段 + 三层写入文案区分（FR-026）、失效标记（FR-028）、"平台未开启按需加载"提示（US7 场景 4）；实现 `apps/user-web/src/components/CapabilityPreferencesPage.vue`、`src/api/capabilityPreferences.ts`，入口 `/preferences`（`App.vue` 侧栏 + 路由分流）
- [x] T-017a 服务端预填：未物化会话 `GET capability-baseline` 直接按"我的默认"回显（`exists=false`，不落盘），用户看到"已按默认勾好、可临时改"（FR-027 服务端部分）
- [x] T-017b 对话输入区的已选能力按会话基线预填（FR-027 客户端部分）：**2026-11-27 由 067 T-015 补齐**（commit `504b8c7e`）——`ComposerCapabilitySelection` 增 `modelId` / `employeeId`（`prefillFromPreferences` 原本读到后丢弃），`ChatComposer.vue` 进入会话即 `hydrate`（不再等用户打开 ⊕ 面板），新会话按偏好预填模型、数字员工、内部知识开关与技能 chip；实测模型按钮由 `unsloth/LFM2.5-24B-A2B-GGUF` 变为偏好默认 `lmd/deepseek-v4.1-flash`。
- [x] T-018 分享会话不泄露分享者偏好（FR-031 界面侧）：共享视图只渲染会话文档内的基线快照，偏好本身不出现在会话文档中，且 `/me/capability-preferences` 与基线端点均按 `require_end_user_principal` + owner 过滤（`test_store.py` 隔离用例、`test_baseline.py` foreign session 用例）

## 验证

- [x] V-001 `tests/capability_preferences/` 单测全绿（93 项：document 10 / store 7 / validation 11 / endpoint 8 / placement 8 / compiler+placement 11 / effective 13 / baseline 18 / seams 7）
- [x] V-002 端到端（2026-11-27 补做，本地栈 `runtime_mode=on_demand`）：登录 → `PUT /me/capability-preferences`（version 5→6→7）→ 新建会话 → `GET /sessions/{id}/capability-baseline` 返回 `exists=true`、`sourceVersion` 与偏好版本一致、八段逐字段相等；`/preferences` 页保存与失效标记正常。原「容器内 mongo 未对宿主暴露 27017」的限制已由容器内直连绕开。
