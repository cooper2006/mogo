# Tasks: 会话内能力选择器（067）

**Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)
**约定**：`[x]` 已完成并有验证证据；`[ ]` 未完成。任务编号即提交与日志引用号。状态截至 2026-11-27（`c5f8593e` 实现 / `504b8c7e` 预填与切租户补齐，已推送 `origin` 与 `bonc`）。

## Phase 1 · 通道与复核（FR-011/012/013/014）

- [x] T-001 `dsh_chat.py` 请求模型新增 `selected_plugin_ids`（alias `selectedPluginIds`）、`ontology: OntologySelection{scope:'all'|'selected', ids}`、`memory_scope`（alias `memoryScope`），三者默认 `None`。**实现口径**：以 `None` 表示"未指定"，空数组按"不声明"处理（未使用 `model_fields_set` 区分显式空）。
- [x] T-002 新增 `app/capability_preferences/turn_selection.py`：`TurnCapabilitySelection` + `normalize_selection/normalize_ontology_scope/normalize_memory_scope`，产出 `turn_context()`（空选择返回 `{}`）。合并顺序落在既有链路上（本轮 `turn_context` 覆盖 → 员工绑定 → 会话基线 → 系统默认）。
- [x] T-003 剔除策略：插件 id ∩ `catalog.plugins.installation_id`（`compiler.compile` 内），本体 ids ∩ `visible_ontology_ids`（`/business-index/search` 内），记忆档位 ∈ `MEMORY_SCOPES`（`turn_selection` 内）。越权项静默剔除，不抛 4xx。**结构化日志已补齐**：`capability_selection.plugin_pruned` / `capability_selection.ontology_pruned` / `capability_selection.memory_scope_rejected` 三类事件，均带 tenant/user、请求数、剔除数、剔除 id 前 10 项。

## Phase 2 · 插件多值放置（FR-002/FR-012/SC-002）

- [x] T-004 `compiler.compile(selected_plugin_ids=...)`：常驻 = 偏好 eager ∪ 轮级选中；`selected_plugin_id` 单值分支与其 `PermissionError` 原样保留。
- [x] T-005 `service.publish_model_profile` / `compile_model_profile` / `synchronizer.synchronize` 全部透传多值（`compile_scope["selected_plugin_ids"]`）。**缺口**：未新增"选中即常驻"的专项单测，该路径由既有 9 套 93 项回归覆盖。

## Phase 3 · 本体轮级求交（FR-005）

- [x] T-006 `business_index.SearchRequest` 增 `ontology_scope` / `ontology_ids`；`selected` 时与可见集求交；`all` 或未指定不携带过滤（等价现状）。
- **口径说明**：`enterprise_capabilities` 全目录 0 处消费 `ontology`，会话链路对本体无消费点，轮级本体仅影响 `/business-index/search`。

## Phase 4 · 记忆范围收窄（FR-015/FR-016/SC-007）

- [x] T-007 记忆档位经 `CapabilityExecutionContext.turn_context`（trusted dict，未改 frozen 字段）传入 `enterprise_capabilities/runtime/adapters.py`，在 `raw_memories` 之后、tier 选择之前按 `scope ==` 过滤；`memory_trace` 写入 `requested_scope` / `candidate_count`。`_KERNEL_TURN_CONTEXT_KEYS` 故意不加该键。
- [x] T-008 生效侧专项单测 `tests/capability_preferences/test_memory_scope_filter.py`（2 个测试函数 / 3 个用例，入口 `adapters.knowledge_search`）：`test_personal_scope_excludes_project_and_department` 断言选 personal 时只收到 personal 条目；`test_scope_without_project_identity_is_empty_and_never_raises`（project / department 参数化）断言无项目身份时为空召回、不抛错且 `memory_trace` 留 `requested_scope`。

## Phase 5 · 前端面板与预填（FR-001/003/004/006/008/009/010）

- [x] T-009 新增 `apps/user-web/src/composables/useComposerCapabilities.ts`：`hydrate(sessionId)` 拉会话基线并预填（失败降级为不预填）、五类选择状态、面板开合互斥、`toPayload()` 只输出与基线不同的键、`restoreBaseline()` 供下一轮回落。
- [x] T-010 新增 `ComposerCapabilityPanel.vue` + 改 `ComposerAttachmentMenu.vue`：⊕ 菜单两组（上传 / 本轮能力：插件·知识·技能·本体·记忆），Naive UI 组件在 `<script setup>` 显式 import；目录失败/候选为空只禁用该项。
- [x] T-011 改 `ChatComposer.vue` + `ChatWindow.vue` + `App.vue` + `useChatRuntimeStore.ts` + `useChatStream.ts`：payload 增 `selectedPluginIds` / `ontology` / `memoryScope` / `knowledgeBaseIds`；`knowledgeQaEnabled` 改为与面板同源的 computed；技能 chip 与面板共用 `selection.skillId`。
- [x] T-012 `ComposerSelections.vue` 承载 chip 移除 + 单行溢出折叠「+N」：`ChatComposer.vue` 的两块内联模板（原 41 行）改为引用该组件；折叠由 `ResizeObserver` + 单帧测量态（`.is-measuring` 放开宽度）贪心计算，被折叠 chip 用 `absolute invisible` 脱离文档流以避免测量回环；至少保留 1 个 chip，展开态提供「收起」。新增 i18n 键 `composer.chips.more` / `composer.chips.collapse`。
- [x] T-013 只读性：面板只改内存状态，全程不触发任何 PUT（无 066 偏好/基线写接口调用）。**未做**：版本号前后比对的自动化断言。
- [x] T-014 未登录 / 切换租户时清空选择：`ChatComposer.vue` 的 `watch([userId, tenantId])` 在身份变化时 `capability.reset()` 并清空技能 chip 与员工选择；`hydrate` 失败降级为不预填。

- [x] T-015 补 066 T-017b 客户端预填：`ComposerCapabilitySelection` 增 `modelId` / `employeeId`（`prefillFromPreferences` 原本读到后直接丢弃）；`ChatComposer.vue` 进入会话即 `hydrate`（不再等用户打开 ⊕ 面板），新会话按偏好预填模型（用户手动点选后 `modelPickedByUser` 不再覆盖）、数字员工、内部知识开关与技能 chip；两者不进 `toPayload()`，发送仍走既有 `modelId` / `employeeId` 字段，请求体零回归。

## Phase 6 · 验证

- [x] V-001 `./.venv/bin/python -m pytest tests/capability_preferences -q` → **111 passed**（既有 93 + 新增 `test_turn_selection.py` 18），EXIT=0。
- [x] V-002 `vue-tsc --noEmit` = 48 个既有错误（与改动前基线同集合，新增/改动文件 0 错）；`vite build` ✓ built；新增文件无 `n-*` 字面量。
- [x] V-003 本地栈端到端（`user-web:067wip` / `chat-api:067wip`）：⊕ → 插件面板 5 个候选、默认勾选与基线一致的 3 个 → 取消 1 个 + 记忆切「项目记忆」→ 发送请求体含 `selectedPluginIds`(2) 与 `memoryScope:"project"` → 下一轮发送请求体无这两个键（回落基线）。
- [x] V-004 零回归：未改选时直接发送，请求体键集合 = `modelId / knowledgeQaEnabled / timezone / messages / output_spec`，与 067 改动前逐字段一致。
- [x] V-005 066 FR-027 客户端预填（T-015）实测（`user-web:067prefill`）：偏好 `model.modelInstanceId = lmd/deepseek-v4.1-flash` 时新会话页模型按钮显示该模型（改前显示 `unsloth/LFM2.5-24B-A2B-GGUF`）；把偏好 `employee.employeeId` 临时设为「合同审查助手」后新会话显示该员工（验毕已还原为 `null`）；发送请求体键集仍为 `modelId / knowledgeQaEnabled / timezone / messages / output_spec`，`modelId` 值为偏好模型。

## 已知阻塞与口径（不隐藏）

- **知识库权威可见性**：同 066 T-014，权威来源不在 chat-api（仅有 `knowledge_directories` / `personal_knowledge_directories` / `knowledge_documents` 投影）。067 口径：候选由客户端按可见集合过滤，服务端只做结构校验并剔除不可解析 id，不新增授权判定。
- **门户资产包 / 记忆沉淀开关**：本期不做，见 spec Non-Goals；资产包会话语义待产品定义（已与用户确认按此项暂缓）。
- **运行镜像 tag**：本地验证用 `localhost:5000/{chat-api,user-web}:067wip`，`.env` 仍指向 `8b429f25` / `391e8ac0`；正式发布需重新打 tag 并同步 `.env`。
- **066 T-017b（客户端预填）此前是空项**，已由 T-015 补齐；偏好里 `employee.employeeId` 当前为 `null`（未设默认数字员工），所以新会话显示「未选择」是配置结果而非缺陷。
