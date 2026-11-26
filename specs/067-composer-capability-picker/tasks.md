# Tasks: 会话内能力选择器（067）

**Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)
**约定**：`[x]` 已完成并有验证证据；`[ ]` 未完成。任务编号即提交与日志引用号。全部任务当前为未开始状态（spec 阶段资产已产出）。

## Phase 1 · 通道与复核（FR-011/012/013/014）

- [ ] T-001 `dsh_chat.py` 请求模型新增 `selected_plugin_ids: list[str] | None`、`ontology: {scope: 'all'|'selected', ids: list[str]} | None`、`memory_scope: str | None`，三者默认 `None`；用 `model_fields_set` 区分"显式传空"与"未指定"（FR-011/FR-014）
- [ ] T-002 新增 `app/capability_preferences/turn_selection.py`：本轮选择规范化 + 合并顺序「本轮 > 员工绑定 > 会话基线 > 系统默认」+ 产出 `TurnCapabilityInput`；显式关闭知识模式不得被员工库/默认库重新打开（FR-012）
- [ ] T-003 可见性复核与剔除：插件 id ∈ `catalog.plugins`、本体 ids ∩ `visible_ontology_ids`、记忆档位 ∈ `allowed_memory_scopes`；越权项剔除 + 结构化日志，不抛 4xx（FR-013/SC-005）

## Phase 2 · 插件多值放置（FR-002/FR-012/SC-002）

- [ ] T-004 `compiler.compile(selected_plugin_ids=...)`：常驻 = 偏好 eager ∪ 轮级选中，其余 deferred；保留 `selected_plugin_id` 单值分支不动（065 零回归）
- [ ] T-005 `service.py` / `synchronizer.py` 透传多值；单测覆盖"选中即常驻""非按需退化为全量常驻不报错""未使用选择器时放置与现状一致"

## Phase 3 · 本体轮级求交（FR-005）

- [ ] T-006 `effective.ontology_filter` 接受轮级 `scope/ids`；`/business-index/search` 求交；`scope=all` 或未指定时不携带过滤（等价现状）

## Phase 4 · 记忆范围收窄（FR-015/FR-016/SC-007）

- [ ] T-007 执行上下文扩 `memory_scope`（默认 `None`，frozen model 需全量检查构造点）；`enterprise_capabilities/runtime/adapters.py` 在 `scope_filter` 之后、tier 选择之前收窄，并写 `memory_retrieval_trace` 的 `requestedScope` / `effectiveScope`
- [ ] T-008 生效侧单测：选 personal 时候选不含 project/department；未指定时与现状逐条一致；员工 `memory_scope` 冲突以本轮为准；无项目/部门身份时该档位不可达且不抛错

## Phase 5 · 前端面板与预填（FR-001/003/004/006/008/009/010）

- [ ] T-009 新增 `apps/user-web/src/composables/useComposerCapabilities.ts`：一次 `GET /sessions/{id}/capability-baseline` 预填（失败降级为不预填）、五类选择状态、面板开合互斥、chip 固定顺序与 +N 折叠
- [ ] T-010 新增 `ComposerCapabilityPanel.vue` + 改 `ComposerAttachmentMenu.vue`：⊕ 菜单两组（上传 / 本轮能力），面板含插件多选、知识（模式 + 库范围同屏）、技能单选、本体「全部/指定」、记忆单选三档；目录失败只禁用该项；Naive UI 组件页内显式 import
- [ ] T-011 改 `ChatComposer.vue`：payload 增 `selectedPluginIds` / `ontology` / `memoryScope`，`knowledgeBaseIds` 接到 `useChatStream` 既有字段；技能 chip 与 ⊕ 面板共用同一状态源（消除双入口分叉）
- [ ] T-012 改 `ComposerSelections.vue`：chip 支持单个移除 + 溢出折叠「+N」，移除等同于本轮不声明该项
- [ ] T-013 只读性验证：面板改选后偏好版本号与会话基线版本号均不增长（不触发任何 PUT）
- [ ] T-014 未登录 / 切换租户时清空面板状态，避免跨身份带选择

## Phase 6 · 验证

- [ ] V-001 chat-api 单测：新增 `tests/capability_preferences/test_turn_selection.py`（合并顺序 / 越权剔除 / 零回归），并保证既有 9 套 93 项不回归
- [ ] V-002 前端 `./node_modules/.bin/vue-tsc --noEmit` 与 `vite build` 通过；产物 chunk 中 `n-*` resolveComponent 字面量为 0
- [ ] V-003 本地栈端到端（`runtime_mode=on_demand` 已就绪）：新建会话打开 ⊕ → 默认已勾 → 改选插件/库/记忆范围 → 发送 → 校验本轮生效，下一轮回落
- [ ] V-004 零回归对比：不打开面板直接发送，请求体与改动前逐字段 diff 为空

## 已知阻塞与口径（不隐藏）

- **知识库权威可见性**：同 066 T-014，权威来源不在 chat-api（仅有 `knowledge_directories` / `personal_knowledge_directories` / `knowledge_documents` 投影）。067 口径：候选由客户端按可见集合过滤，服务端只做结构校验并剔除不可解析 id，不新增授权判定。
- **门户资产包 / 记忆沉淀开关**：本期不做，见 spec Non-Goals；资产包会话语义待产品定义。
