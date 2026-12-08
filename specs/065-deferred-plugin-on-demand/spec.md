# Feature Specification: 插件按需装载（deferred plugin on-demand）

**Feature Branch**: `065-deferred-plugin-on-demand`

**Created**: 2026-11-26

**Status**: Implemented（2026-11-26；Phase 0 闸门 GO；T001–T037 全部完成，含 daemon 恢复后的镜像重建与真机分层 E2E。残留：真实带契约插件的惰性执行/复用/回收真机 E2E 由单测覆盖；checklist 26 项 reviewer-owned 未预判。）

**Input**: 升级设计文档 `DEFERRED_PLUGIN_ONDEMAND_UPGRADE_DESIGN.md`（及其 §13.3 来源 `SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md`）。定位：性能优化非功能缺口——普通用户 enabled 插件多时，全量 eager 常驻拖慢 host 启动、挤占 prompt，需支持"只发布契约、调用时才拉起独立 plugin runtime"。

## 背景

普通用户会话当前把**所有已启用插件全量 eager 装入 Runtime Profile**，会话一绑定即常驻 host。功能正确，但插件数量上来后产生两类规模化成本：

1. **启动成本**：每个会话都要加载全部插件运行时，host 启动变慢、内存占用升高；
2. **上下文成本**：插件的 tool names / skills / UI routes 契约全量进 prompt，挤占上下文预算。

movo 项目已上线"deferred 插件"机制（本规格的可移植素材见升级设计文档附录 A）：编译期只发布插件的**工具契约**，调用时按 `(会话隔离键, 插件安装 ID)` 惰性拉起独立 plugin runtime，执行后回收；且支持"显式选中某插件"时仅该插件 eager 常驻。

本特性把该能力带入 MOGO，作为会话能力偏好（`SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md` §13.3）的**前置依赖**：只有本特性上线后，用户偏好的插件段才能表达 `eager / deferred` 模式。

> **性质**：性能优化，非功能缺口。现状（全量 eager）行为正确；本特性必须在未开启时与原行为逐字段一致（零回归硬约束）。

## User Scenarios & Testing *(mandatory)*

<!-- 用户故事按重要性排序，每个独立可测。-->

### User Story 1 — 多插件用户不再为闲置插件付启动成本 (Priority: P1) 🎯 MVP

作为**装了很多插件的普通用户**，我希望会话启动时不要加载我用不到的插件运行时，这样会话开启更快、上下文不被闲置插件契约挤占。系统仅在轮次真正触发某个插件工具时，才拉起该插件的独立运行时。

**Why this priority**: 这是本特性的核心价值（启动 + prompt 成本优化）。无此价值则本特性不成立。

**Independent Test**: 在开启按需模式的运行环境里，会话创建后观察 host 首帧未加载任何插件运行时；触发某插件工具后该插件运行时被拉起并成功执行，执行后回收。

**Acceptance Scenarios**:

1. **Given** 运行策略为按需模式、用户有 N 个 enabled 插件、本轮未显式选中任何插件，**When** 新建会话并编译 Runtime Profile，**Then** 插件不作为常驻运行时加载，但每个插件的可用工具契约仍出现在 Profile 中（模型可按需调用）。
2. **Given** 会话处于上述状态，**When** 模型在本轮触发某 deferred 插件的工具，**Then** 系统以 `(会话隔离键, 插件安装 ID)` 为身份惰性拉起该插件的独立运行时，执行该工具并返回结果；与其他插件互不干扰。
3. **Given** 某 deferred 插件工具已被调用一次，**When** 同一会话再次调用同一插件工具，**Then** 复用已存在的独立运行时（不重复创建）。
4. **Given** 一个 deferred 插件工具调用完成，**When** 会话轮次结束，**Then** 为该次调用创建的临时执行会话被回收，不残留。

---

### User Story 2 — 显式选中插件时按原方式常驻 (Priority: P1)

作为**明确指定本轮要用某插件的用户**，我希望我选中的插件立即常驻可用（不经过惰性拉起），其余插件仍保持按需，兼顾确定性与成本。

**Why this priority**: 保证"选中即确定可用"的用户预期，且是回退到 eager 行为的过渡路径；与 Story 1 共同构成完整按需语义。

**Independent Test**: 在按需模式下，选中一个插件后编译 Profile，观察该插件常驻、其余插件 deferred；触发未选中插件工具仍能惰性拉起。

**Acceptance Scenarios**:

1. **Given** 运行策略为按需模式，**When** 用户显式选中插件 P，**Then** 编译出的 Profile 中 P 为常驻插件，其余插件为 deferred。
2. **Given** 用户选中一个当前对该用户不可用的插件，**When** 提交选中，**Then** 系统拒绝该选择（不静默降级为其他插件），用户得到明确错误。
3. **Given** 有选中插件的会话，**When** 轮次内模型调用选中插件的工具，**Then** 工具通过既有常驻路径执行，不走惰性拉起。

---

### User Story 3 — 管理员可控开关且可一键回退 (Priority: P2)

作为**平台管理员**，我希望用一个运行模式开关控制按需行为，遇到问题时能一键回到全量 eager 的原行为，不必改代码或数据。

**Why this priority**: 这是 Enterprise Production Readiness 的硬要求（可观测、可回退）；不影响核心优化价值，故 P2。

**Independent Test**: 切换运行模式开/关，分别建会话编译 Profile，验证开关两种状态下行为符合预期且可来回切换。

**Acceptance Scenarios**:

1. **Given** 运行模式为关闭（默认），**When** 建任意会话，**Then** 所有 enabled 插件全量常驻，Profile 与升级前逐字段一致（零回归）。
2. **Given** 运行模式为按需，**When** 控制面查询失败或超时，**Then** 系统按关闭模式处理（全量 eager），不报错、不挂起会话——失败关闭到安全侧。
3. **Given** 按需模式已开启一段时间，**When** 管理员把模式改回关闭，**Then** 后续会话全部恢复全量 eager 行为，行为与升级前一致。

---

### User Story 4 — 契约冲突与失效引用不导致执行错误 (Priority: P2)

作为**用户/管理员**，我希望当多个插件声明同名工具、或插件契约损坏时，系统以安全方式处理，不出现"调用到错误插件"或运行时崩溃。

**Why this priority**: 多插件场景下的正确性底线（fail-closed），属于安全边界，紧跟核心优化。

**Independent Test**: 构造同名工具契约与损坏契约的插件组合，验证系统只注册唯一 owner 的契约、跳过冲突项，且不崩溃。

**Acceptance Scenarios**:

1. **Given** 两个 enabled 插件声明了同名工具，**When** 编译 Profile 并注册 deferred 工具，**Then** 该同名工具不被注册（无唯一 owner），模型无法调用到歧义工具。
2. **Given** 某插件契约缺失描述或 schema，**When** 编译 Profile，**Then** 该契约被丢弃，其余有效契约正常发布，会话不报错。
3. **Given** 模型传入不符合工具 schema 的参数，**When** 执行 deferred 工具，**Then** 系统拒绝调用并给出明确错误，不拉起插件运行时。

---

### Edge Cases

- 用户没有任何 enabled 插件：Profile 中插件段为空，会话行为正常（不进入按需分支）。
- 插件安装后被禁用/卸载：已建会话的 deferred 引用在调用时校验失效 → 明确失败，不静默使用旧插件。
- 插件安装 ID 在运行时改变（重装/升级）：隔离键随安装 ID 变化，旧运行时不复用。
- 运行模式值非法（非关闭/按需/强制）：按关闭模式处理（安全侧）。
- deferred 工具执行超时：系统终止该次调用并回收临时会话，不阻塞后续轮次。
- 控制面不可达但本地已有确认缓存：按缓存值处理，缓存有明确有效期。

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 系统 MUST 在运行策略为按需模式且用户未显式选中插件时，仅发布插件的工具契约而不常驻加载插件运行时。
- **FR-002**: 系统 MUST 在运行策略为关闭（默认）时，保持所有 enabled 插件全量常驻，且产出 Profile 与升级前逐字段一致。
- **FR-003**: 系统 MUST 在轮次触发 deferred 插件工具时，以会话隔离键与插件安装 ID 派生的唯一身份惰性拉起该插件的独立运行时，执行后支持复用与回收。
- **FR-004**: 系统 MUST 在用户显式选中某插件时，只将该插件常驻，其余插件保持 deferred；选中不可用插件 MUST 被拒绝且给出明确错误。
- **FR-005**: 系统 MUST 提供管理员可控的运行模式设置（至少支持关闭 / 按需两态），并把模式查询失败或超时降级为关闭模式（fail-closed）。
- **FR-006**: 系统 MUST 对 deferred 工具契约做去重与合法性校验：仅当工具名唯一且描述与 schema 合法时发布；同名冲突或非法契约 MUST 被丢弃且不导致执行错误。
- **FR-007**: 系统 MUST 在执行 deferred 工具前校验调用参数符合工具 schema，不符则拒绝且不拉起运行时。
- **FR-008**: 系统 MUST 为每个 deferred 工具调用创建临时执行会话并在调用结束后回收，同一会话对同一插件的重复调用 MUST 复用已存在的独立运行时。
- **FR-009**: 系统 MUST 保证用户只能调用其当前可见的插件（复用既有插件鉴权与资源可见性规则），deferred 路径不得绕过权限校验。
- **FR-010**: 系统 MUST 在会话能力偏好的插件段表达 `eager / deferred` 模式，且该模式 MUST 与运行模式一致：运行模式非按需时写入 deferred MUST 被拒绝（避免静默失效）。
- **FR-011**: 系统 MUST 保证模式切换（按需 ↔ 关闭）后，新会话行为符合当前模式，不残留上一种模式的运行时状态。
- **FR-012**: 系统 MUST 对 host 侧新增的 overlay 协议字段（deferred 插件下发与惰性执行）纳入既有的运行时版本兼容矩阵管理，禁止未登记的镜像参与发布。

### Key Entities *(include if feature involves data)*

- **运行模式设置（runtime_mode）**: 平台级控制面设置，表示当前 Runtime 放置策略；值域至少含关闭 / 按需（可含强制）；默认关闭。查询失败按关闭处理。
- **Deferred 插件声明（deferred plugin declaration）**: 编译期产出的插件契约集合，含安装 ID 与工具契约（名称 / 描述 / schema）；不携带可执行运行时。
- **工具契约（tool contract）**: 插件声明的单个可调用工具的描述与参数 schema；仅唯一 owner 且合法者生效。
- **惰性运行时身份（deferred isolation key）**: 由会话隔离键与插件安装 ID 派生的唯一标识，用于独立 plugin runtime 的查找、创建与复用。
- **会话能力偏好 · 插件模式（preference plugin mode）**: 用户偏好中单个插件的执行模式（eager / deferred），受运行模式约束。

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 按需模式开启后，多插件会话在首帧不加载任何插件运行时；相比升级前，会话启动阶段加载的插件运行时数量从 N 降为 0（N 为 enabled 插件数）。
- **SC-002**: 按需模式下，模型可调用的插件工具契约数量与升级前一致（不因按需而丢失可用工具）。
- **SC-003**: 一次 deferred 工具调用从触发到返回结果的时间，在合理上限内完成；超时调用被终止且不阻塞后续轮次。
- **SC-004**: 运行模式关闭后 100% 的新会话恢复全量 eager 行为，且与升级前 Profile 逐字段一致（零回归）。
- **SC-005**: 控制面查询连续失败时，100% 的会话按关闭模式正常创建，无失败请求、无会话挂起。
- **SC-006**: 同名工具契约冲突场景下，0 个歧义工具被注册到模型工具集。
- **SC-007**: 权限校验贯穿 eager 与 deferred 两条路径，非可见插件在两条路径下均不可被调用（越权测试 0 通过）。

## Assumptions

- 目标用户为本平台普通用户；管理员具备运行模式设置的写入权限（复用既有控制面鉴权）。
- movo 项目已上线的 deferred 实现作为设计与测试素材来源，按本项目惯例只借鉴设计思路与行为契约，不拷贝代码（遵循 050 SOP 特性确立的 AGPL 借鉴边界惯例，且 movo 与 MOGO 同源时可直接 port 实现）。
- 运行模式默认关闭；未显式开启时行为与升级前完全一致（零回归硬约束）。
- 既有插件鉴权、资源可见性、审批票据、运行时隔离与回收机制继续复用，本特性不新建第二套权限体系。
- host 运行时的版本兼容矩阵机制已就绪；本特性依赖"host 纳入本地构建流水线"这一组织决策（升级设计文档 §2.3 go/no-go 核心，立项时由团队确认）。
- 插件契约（工具名 / 描述 / schema）由插件安装时已评估的可用性信息提供；本特性不新增插件安装期的评估流程。
- 会话能力偏好的插件段扩展（FR-010）依赖本特性先交付，属于后续特性，不在本规格的实现范围。

## 待澄清与已定默认值

> 影响 tasks 的未定项在此显式登记。除组织级门禁外，均按"合理默认、不阻塞实现"原则定档；
> 后续如需调整，改本节并回填对应 FR/SC，不推翻已交付行为。

- **Q1（运行模式值域，对应 tasks T004）**: 强制态（`forced`）是否纳入首期？
  **已定默认值**：首期只做"关闭 / 按需"两态；`forced` 作为值域保留但按"关闭"处理（fail-closed），
  不引入独立行为。理由：movo 的 `forced` 语义是强制独立 host 部署，MOGO 尚无对应部署形态，
  纳入会增加无法验证的行为面（constitution V  simplicity）。
- **Q2（deferred 工具超时，对应 tasks T020）**: 惰性工具执行超时用固定值还是读 catalog 配置？
  **已定默认值**：沿用 movo 的固定 180s（`registerDeferredTools.timeoutMs`）与 host 路由 120s
  AbortSignal 双上限；首期不读 catalog 的 `timeout_ms`（该字段属常驻工具契约，deferred 独立执行
  尚无对应配置路径）。后续如需按插件配置，作为独立增强，不改本特性验收。
- **Q3（host 子进程 env 名，对应 tasks T023）**: movo 的 `MOVO_DSH_PLUGIN_CHILD` 在 MOGO 的对应值？
  **已定默认值**：port 时统一采用 MOGO 命名 `MOGO_DSH_PLUGIN_CHILD`（与既有 `MOGO_*` 前缀一致），
  并在 `dsh/compatibility-matrix.yaml` 登记该 env 契约；若实装发现已有同义 env，以其为准并回填本节。
- **Q4（Go/No-Go 组织门禁，对应 tasks T001–T003）**: host 是否纳入本地构建流水线、兼容矩阵是否登记——
  **非技术未定项，不由 spec 默认消解**。由团队在 Phase 0 判定；未 GO 前整个特性冻结，
  维持全量 eager 现状（无功能损失）。判定结论记入 plan 与 tasks T003。

## 落地更正：runtime host 移植回归族与插件面板打通（2026-11-24 ~ 12-01）

**性质**：FR-001 ~ FR-012 的**能力面**未变（按需装载、契约去重、鉴权、兼容矩阵）。本节记录本地 runtime-host 重构与内核升级后暴露的一族**移植缺失**缺陷——它们共同决定「插件装得上、面板打得开」，属 FR-003（惰性拉起与复用）与 FR-012（兼容矩阵）的落地约束。

- **移植对齐 MUST 以安装器实际调用序列为准（新增 FR 增量）**：同类缺失已连续出现四次，故 MUST 由机检兜底而非人工复查：
  1. runtime health MUST 回 `lockedVersion`，且 MUST 由 `package.json` 动态读取（硬编码丢失时安装器一律 400 `dsh_runtime_version_mismatch`，`c4a74d34`）；
  2. MUST 保留 `GET /v1/runtimes/{id}/sessions/{sid}/plugin-capabilities`（安装前后差分快照，`2b88d813`）；
  3. MUST 保留 `POST .../managed-plugins/manifest`（读已装 bundle `package.json` 的 version / `engines.dsh` / `dsh.compatibility`，`59c9fb5d`）；
  4. 安装器与本地 transport 的 kwarg 签名 MUST 一致（多传 `startup_timeout_seconds` 曾使全部安装 500，`0bd888bd`）；`scripts/scan_kwarg_mismatch.py` MUST 持续做 AST 扫描。
- **隔离子进程 MUST 常驻（FR-003 复用前提）**：`host.mjs` 的 `main()` 结束 MUST 保留 active handle（`0e626c3f`）——ESM floating promise 不保事件循环，子进程 `code=0` 自然退出会使 `byRuntime` 被删、跨副本 seed handoff 报 `runtime not found`。`childEnvironment()` 白名单 MUST 透传 `NARB_DISABLE_NATIVE_CACHE`（`8e993435`），否则隔离子进程退回 `/tmp` 缓存加载 `.node` 失败（`No usable native binding`）。
- **host 边界字段白名单 MUST 剥离非本侧字段（FR-009 相邻）**：chat-api 透传的治理/能力字段（`user_request`、`approval_ticket_id`、`language`、`selected_*`）超出 host 严格 allowlist 会让**全部对话 400**。host MUST 在 `resolveSkillTurnContext` 用 `HOST_TURN_CONTEXT_ALLOWED` 剥离去自身不消费的字段后再交严格校验（`7c0d9da5`）。
- **内核包 MUST 可被隔离 profile 解析（`a7375b84`）**：pnpm 只提升 runtime-host 直接依赖，隔离插件 profile 向上查找到 `/app/node_modules` 即停。MUST 由 `bootstrap-kernel-modules` 把虚拟仓库中未提升的内核包软链到 `host-profile-home/node_modules`（所有 profile 的公共祖先）；缺失时管理端安装报「row … did not become active (pending)」。
- **插件面板 web 平面 MUST 齐备（FR-012 相邻）**：运行时 MUST 追加官方 `dsh-web-app` 补丁层并提供 `cmdlineArgs`（面板 HTML / 资源 / cookie 由此齐全），boot 图 MUST 剔除官方 layout / chrome 以免 root 子槽重复声明，shell MUST 补插件布局探针座位，main 条目 MUST 按注册顺序渲染（registrar 名 ≠ 插件包名），路由白名单 MUST 放开启动期只读的 `settings/describe`（`3cdc5842`）；chat-api 侧 MUST 下发 `MongoPluginCatalog` 插件目录、`ui-launch` 与面板代理挂根路径、`POST /v1/runtimes` 单独放宽启动超时（`10dbb39f`）。
- **内核列车与兼容矩阵（FR-012）**：`@deepseek-ai/dsh*` 39 个依赖与 cordis 三件套升至 `0.2.3-alpha.4` / `4.2.0-alpha.3`；配套适配：`managed-profile` 只吃 `overlayPaths`（内存补丁自行 `structuredClone` 追加）、工具契约改走 `ctx.tools.visible(scope)`、headless 下补挂 `cordis-host-runner`、`required_host_modules` 的 `dsh-session` 换成 `dsh-session-store`（`b0e5de17`）。`dsh/compatibility-matrix.yaml` MUST 随之登记。
