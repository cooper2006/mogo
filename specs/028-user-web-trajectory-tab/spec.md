# Feature Specification: user-web 会话级「对话 / 轨迹」双 tab（路线 C）

**Feature Branch**: `028-user-web-trajectory-tab`

**Created**: 2026-10-15

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 10/10 全勾；2026-12-09 增量迭代：轨迹由互斥 tab 改为常驻侧栏，见「落地更正：实时轨迹侧栏化」）

**Input**: 用户要求按 `docs/user-web-复用dsh-web会话能力-方案.md` 的**路线 C** 落地——在 user-web 会话页把 execution-v3 从「每条 assistant 消息内联」提升为**会话级「轨迹」tab**，与「对话」tab 并列切换。

## 背景与边界

**现状**：user-web 顶层视图枚举无 `trajectory`（`apps/user-web/src/App.vue:120`）；「轨迹」目前是每条 assistant 消息内联的可折叠处理过程（`apps/user-web/src/components/ChatWindow.vue:2005-2009` + `apps/user-web/src/features/execution-v3/`）。

**目标形态**：会话级「轨迹」视图，对齐官方 dsh web 由 `dsh-client-ui-conversation` view-selection 提供的 `chat` / `trajectory` 双视图体验。首版（2026-10-15）落地为互斥双 tab；2026-12-09 增量迭代改为「对话常驻 + 轨迹右侧栏」并排形态，保留 `chat` / `trajectory` 枚举与 `activeView` 状态契约。两种形态的数据层投影完全一致。

**明确不做**（路线 C 的边界，理由见方案文档 §3 硬约束 C1–C7）：

- 不嵌入官方 dsh web GUI（iframe）
- 不直连官方 `/api`（Typert Remote / WebSocket mux）
- 不引入 `@deepseek-ai/dsh-client-ui-*`（前端架构不兼容：React + cordis vs Vue 3）
- 不绕过 chat-api 业务治理（多租户 / 配额 / 企业技能准入 / 审批 / Mongo 持久化）

**关键前提**：user-web 的「对话」与「轨迹」**同源**——都是同一批 V3 事件的两种投影（对话 = `final_answer` 文本，轨迹 = 全部 `item.*` 过程项，见 `services/chat-api/app/dsh_runtime/events/projection.py`）。因此本特性在**数据层零新增**，纯前端视图层改动。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 会话级「对话 / 轨迹」切换与同屏核对 (Priority: P1)

用户在会话页顶部看到「对话」「轨迹」两个 tab：对话显示问答气泡，轨迹显示本次会话全部轮次的处理过程（工具调用、思考、产物等）。2026-12-09 起，激活「轨迹」不再整屏替换对话，而是把它作为右侧常驻栏与对话并排，用户可边看回复边核对执行步骤；再点「轨迹」或栏内关闭按钮即收起。

**Why this priority**：把散落在每条消息里的处理过程提升为可整体浏览的会话级视图，并消除「看回复就得离开轨迹、看轨迹就得离开回复」来回切 tab 的成本。

**Independent Test**：打开任一有历史的会话，点击「轨迹」，对话与右侧轨迹栏同屏可见；再点「轨迹」，侧栏收起、对话仍在。

**Acceptance Scenarios**：

1. **Given** 一个已有多轮对话的会话，**When** 用户点击「轨迹」，**Then** 对话保持挂载并可见，右侧展开轨迹栏展示该会话全部 assistant 轮次的处理过程（按时间顺序）。
2. **Given** 轨迹栏已展开，**When** 用户再次点击「轨迹」或栏内关闭按钮，**Then** 侧栏收起，对话视图不受影响。
3. **Given** 一个新会话（无任何消息），**When** 用户展开轨迹栏，**Then** 显示空态提示，不报错。
4. **Given** 视口宽度 < 1024px，**When** 用户展开轨迹，**Then** 轨迹以覆盖层呈现（不挤压对话），关闭后回到对话。

---

### User Story 2 - tab 偏好按会话独立保持 (Priority: P2)

用户在多会话之间切换时，每个会话各自记住自己停留在哪个 tab。

**Why this priority**：多 pane 是 user-web 的既有能力（`useChatRuntimeStore` 最多缓存 8 个 pane）。若 tab 状态全局共享，切换会话会串味。

**Independent Test**：会话 A 切到「轨迹」，切到会话 B（应为「对话」），再切回 A，A 仍停留在「轨迹」。

**Acceptance Scenarios**：

1. **Given** 会话 A 停在「轨迹」tab，**When** 用户切到会话 B 再切回 A，**Then** A 仍停在「轨迹」。
2. **Given** 新建一个会话，**When** 首次进入，**Then** 默认停在「对话」tab。

---

### User Story 3 - 运行中实时跟随 (Priority: P3)

会话正在生成时，切到「轨迹」tab 能看到处理过程实时增长；切回「对话」后正文继续流式更新。

**Why this priority**：轨迹与对话消费同一份 execution store，天然实时；但需确保切换视图不打断流。

**Independent Test**：发送一条消息，生成过程中切到「轨迹」，可见工具调用逐条出现；切回「对话」，正文仍在流式输出。

**Acceptance Scenarios**：

1. **Given** 会话正在生成，**When** 用户切到「轨迹」tab，**Then** 新产生的处理项实时出现，无需刷新。
2. **Given** 会话正在生成且用户停在「轨迹」tab，**When** 生成完成，**Then** 轨迹 tab 反映终态（不再有运行中指示）。

### Edge Cases

- **无轨迹数据**：历史消息的 `execution_events` 为空（老会话）→ 轨迹 tab 显示空态，不抛错。
- **切换时机**：在流式输出中展开/收起轨迹 → 不得中断 `useChatStream` 的读取或丢失事件。对话容器自 2026-12-09 起常驻挂载（`v-show` 仅作用于轨迹侧栏的外层 wrapper），不再因视图切换卸载重建。
- **多 pane 并发**：多个会话同时运行时，各自 tab 状态独立，互不影响。
- **浏览器刷新**：刷新后回到会话，tab 状态（本特性为 pane 内存态）回到默认「对话」——可接受，不要求持久化到服务端。

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 会话页 MUST 提供「对话」与「轨迹」两个可切换入口；激活「轨迹」MUST 在对话旁展开轨迹栏（≥1024px 右侧并排，<1024px 覆盖），MUST NOT 整屏替换对话。再次点击同一入口或侧栏关闭按钮 MUST 收起侧栏。
- **FR-002**: 默认状态 MUST 为「对话」（轨迹侧栏收起，对话占满内容区）。
- **FR-003**: 「轨迹」tab MUST 聚合展示**当前会话全部 assistant 轮次**的处理过程（跨轮次、按时间顺序），而非仅最后一轮。
- **FR-004**: tab 状态 MUST 按会话（pane）独立保存，切换会话不串味。
- **FR-005**: 对话 MUST 完整保留现有 ChatWindow 行为（消息气泡、产物、审批、滚动、吸顶等），零回归；对话容器 MUST 常驻挂载，轨迹展开/收起不得触发其卸载。**例外（2026-12-09）**：为收敛并排场景的滚动条视觉噪音，ChatWindow 消息滚动容器新增语义类 `mg-thread-scroll`（滚动条默认透明、hover 显现），不改变滚动功能与任何业务行为。
- **FR-006**: 轨迹栏 MUST 在会话生成过程中实时更新。
- **FR-007**: 轨迹展开/收起 MUST NOT 中断正在进行的流式生成。
- **FR-008**: 文案 MUST 支持中英双语（`zh` / `en`）。
- **FR-009**: 实现 MUST NOT 引入官方 dsh 前端依赖，也 MUST NOT 绕过 chat-api（架构边界）。
- **FR-010**: 事件持久化 MUST 幂等且与唯一索引对齐——同一 kernel session 的同一 cursor 重复写入 MUST NOT 触发重复键错误；MUST 按唯一索引的键（`kernel_session_id` + `cursor`）而非事件 id 做 upsert 过滤，否则并发写入会退化为 insert 并抛 E11000

### Key Entities

- **ChatRuntimePane**：会话 pane 状态容器（`apps/user-web/src/composables/useChatRuntimeStore.ts:85-103`）。本特性为其新增「当前视图」维度。
- **ExecutionStoreV3**：单条 assistant 消息的轨迹状态机（`apps/user-web/src/features/execution-v3/stores/executionStore.ts`），按消息附着（`messageExecution.ts:38-69` 的 `ensureMessageExecutionV3`，幂等）。
- **视图 tab**：`chat` | `trajectory` 两个枚举值。`trajectory` 的语义自 2026-12-09 起为「轨迹侧栏展开」，不再是「对话被替换」；枚举值、`setPaneView` API 与 DSH `conversation.view` 投影均保持不变。

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 切换 tab 为纯前端状态切换，无网络请求，主观无延迟。
- **SC-002**: user-web 现有测试全绿（`pnpm test`），零回归。
- **SC-003**: 对话的渲染结果与改造前一致（唯一 diff 为 `mg-thread-scroll` 滚动条语义类；业务行为、DOM 结构、滚动能力零变化）。
- **SC-004**: 轨迹栏能正确呈现 ≥2 轮历史的会话的全部轮次处理过程。
- **SC-005**（2026-12-09）：轨迹展开时对话与轨迹同屏可见；侧栏横向溢出为 0，无底部横向滚动条；对话滚动条默认隐藏、hover 显现。

## Assumptions

- **第一版范围**：轨迹 tab 复用现有 `ExecutionViewV3` 组件**逐消息纵向渲染**（阶段 1 最小可用），不做跨轮次聚合时间线/表格（那是方案文档的阶段 2，后续单独迭代）。
- **审批交互**：轨迹 tab 内**不**处理审批/权限交互（`resolve-permission`），审批仍在对话 tab 完成；轨迹 tab 为只读展示。理由：现有 `resolvePermission → POST /chat/permission` 是死链路（后端无此路由），不应在新视图里复制这条路径。
- **不持久化**：tab 偏好为 pane 内存态，不写 localStorage、不同步服务端。
- **不改后端**：本特性纯前端，`services/` 下零改动。
- **不影响池化/部署**：特性代码不涉及 compose、nginx、镜像；2026-12-09 增量迭代为本地实测重建过 user-web 镜像（`559defad-scroll`），属验证动作，未改任何部署配置。

## 跨特性关系（后续补记）

- **043-session-replay（会话回放，2026-10-24）**：在本特性的轨迹 tab 之上叠加 Stage 1 回放能力——跨轮时间轴（`collectTrajectoryAnchors` 复用本特性 `collectTrajectoryRounds`，不改其签名与行为）、单轮聚焦、步骤下钻（输入/输出/耗时，成本行按数据存在性条件渲染）。
  - 本特性的 `SessionTrajectoryView.vue` 由 043 扩展（新增时间轴与焦点折叠），**默认无焦点时渲染行为与本特性完全一致**（逐轮堆叠全展开）。
  - 本特性 SC-003「ChatWindow 零改动」在 043 中继续成立；`domain/protocol.ts` 同样零 diff。**（2026-12-09 更正）** ChatWindow 后续仅增滚动条语义类 `mg-thread-scroll`（组件实现/props/业务行为零改动），SC-003 口径调整为「业务零回归」；`domain/protocol.ts` 仍零 diff。
  - 本特性 Assumptions 中"跨轮次聚合时间线是阶段 2、后续单独迭代"由 043 承接并落地为 Stage 1（轻量时间轴），非重演执行。

## 落地更正：inbox 事件持久化幂等性修复（2026-11-17，`9cce7cb9`）

**背景**：本特性 Assumptions 声明「不改后端，`services/` 下零改动」——该约束此后被事件持久化链路的可靠性需求突破，但**视图层契约本身未变**（轨迹仍是对同一批 V3 事件的只读投影）。

**根因**：`kernel_event_inbox` 的唯一索引是 `{kernel_session_id, cursor}`，但 `persist_batch` 的 upsert 查询用的是 `{"event_id": event.event_id}`。同一 kernel session 被两个 runtime 先后写入相同 cursor 时（`event_id` 因 runtime_id 前缀而不同），查询匹配不到已存在文档，MongoDB **退化为 insert 并触发 E11000**。`BulkWriteError` 经 `retry_persistence` 重试 4 次仍失败，最终在 `durable_writer` 抛 `RuntimeError("DSH event batch persistence failed")`，导致该轮 turn 未能正常完成。

**修复**：`services/chat-api/app/dsh_runtime/events/repository.py` 的 inbox upsert 过滤条件改为 `{"kernel_session_id": session_id, "cursor": cursor}`，与唯一索引对齐。cursor 冲突时 upsert 命中已有文档并退化为 no-op（`$setOnInsert` 在 update 路径不生效），不再抛重复键错误。

**口径（对应 FR-010）**：upsert 的过滤键 MUST 与唯一索引键一致——两者不一致时 upsert 会静默退化为 insert，缺陷不会在写入时报错，而是以 E11000 的形式在重试耗尽后才浮现。**幂等写入的前提是「过滤条件 == 唯一索引条件」**。

**验证**：OrbStack 环境 chat-api 重建后健康，重启后无新增 persistence error；`test_step4_live_persistence.py` 10 项全通过。


## 落地更正：实时轨迹侧栏化（2026-12-09，`559defad` / `669bef2d`）

**背景**：首版「互斥双 tab」已落地并被 043 叠加回放能力，但用户反馈实际使用中「点轨迹后对话被整屏替换，想边看回复边核对执行步骤只能来回切 tab」。原型验证后确认方向：不改视觉语言（继续复用 `--mg-*` 令牌与 naive-ui 组件），只改信息架构。

**形态变更**：

| 维度 | 原形态（首版 / 043 基线） | 现形态（2026-12-09 起） |
|---|---|---|
| 对话容器 | `v-show="activeView !== 'trajectory'"` 切换时隐藏 | 常驻挂载，不再带 `v-show` |
| 轨迹容器 | `absolute inset-0` 整屏覆盖对话 | `.mg-trajectory-sidecar`：≥1024px 右侧 320px 并排、对话让宽 `lg:w-[calc(100%-320px)]`；<1024px 回退覆盖式 |
| 轨迹 tab | 点击切到 trajectory；再点无折叠语义 | 点击展开侧栏；再点或栏内关闭按钮收起（toggle） |
| `activeView` / `setPaneView` | `'chat' \| 'trajectory'` | **零改动**，枚举与 API 不变；`trajectory` 语义改为「侧栏展开」 |
| 数据层 / DSH 投影 | 同一批 V3 事件只读投影 | **零改动** |

**改动文件**（5 + 1）：`apps/user-web/src/App.vue`（slot 渲染路径）、`apps/user-web/src/components/AppChatPane.vue`（`AppChatPanes` 默认实现，同步避免两路径漂移）、`apps/user-web/src/components/chat/ChatViewTabs.vue`（toggle + aria）、`apps/user-web/src/locales/messages.ts`（`chat.view.trajectory_open/close` 双语）、`apps/user-web/tests/trajectory-view-tabs.test.ts`（契约更新）、`apps/user-web/src/components/ChatWindow.vue`（滚动条语义类，见下）。

**Tests 契约口径**：`trajectory-view-tabs.test.ts` 的互斥断言（`v-show="pane.activeView !== 'trajectory'"`）已更新为 sidecar 契约；保留 FR-007 回归保护——`v-show` 必须落在外层普通 div，不得落在 async 组件（`SessionTrajectoryView`）上；对话容器不得再带 `v-show`。

**滚动条优化（`669bef2d`）**：用户截图反馈并排后同时出现 3 条滚动条。根因是 `SessionTrajectoryView` 的 `mx-auto w-full max-w-4xl space-y-4 p-4 md:p-6` 为整屏设计，Tailwind `md:p-6` 特异性高于侧栏 padding 覆写，24px 内边距在 320px 列里撑出 12px 横向溢出。修复：侧栏内 `max-width/padding` 用 `!important` 覆写（allowlist：important）并对滚动容器 `overflow-x: hidden`；对话区消息容器加 `mg-thread-scroll`，滚动条默认透明、hover 显现。

**验证**：`check_design_tokens.mjs --strict` 0 error/warn；`vue-tsc` exit 0；`test:trajectory-tabs` 9/9；`npm run build` 成功；Edge headless 登录实测——`zhujunfeng` 账号打开真实会话，点「轨迹」后对话宽 860px 与侧栏 320px 同屏、轨迹含真实时间轴/轮次；侧栏横向溢出 0；开→合→再开链路正常。`admin` 账号登录 admin-web 控制台渲染完整，零回归。
