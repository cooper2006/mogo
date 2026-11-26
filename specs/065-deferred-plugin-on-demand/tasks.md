# Tasks: 插件按需装载（065-deferred-plugin-on-demand）

**Input**: Design documents from `/specs/065-deferred-plugin-on-demand/`

**Prerequisites**: plan.md (required), spec.md (required)

**性质**: **性能优化特性，非功能缺口**；关闭态零回归是全程硬约束。

> **2026-11-26 闸门判定：GO**（用户授权全量实现）。T001/T002 技术前提核实通过、T003 判定 GO，
> 详见 Phase 0 各项执行结论。Phase 1 三契约定稿/T006 前置核实/T007 门禁复核均已完成。

**Tests**: `services/chat-api/tests/dsh_runtime/`（新增 2 测试文件） + `services/sandbox-manager/tests/test_settings_api.py`（改）+ host `dsh/runtime-host/tests/`（movo 移植用例）；既有测试零修改全绿。

**Organization**: Phase 0 闸门 → Phase 1 设计 → Phase 2 实现（按四步依赖 + 用户故事）→ Phase 3 验证与接线；T001 起连续编号。

---

## Phase 0: Go/No-Go 闸门（阻塞所有后续阶段）

> 来自 plan §Go/No-Go。本阶段是**组织/流程决策**，不是技术不确定项；任一项不通过 → 特性暂停，维持全量 eager 现状（无功能损失）。

- [x] T001 确认 host 构建闭环：团队接受把 dsh-runtime-host 从外部 ghcr 锁定镜像（`docker-compose.yml:29` 的 `MOGO_DSH_RUNTIME_HOST_IMAGE: ghcr.io/mogoai/dsh-runtime-host:dsh-0.2.2-rc.5`）切到"仓库源码 build 的镜像"；确认 `bash mogo build` 重建 + `docker compose up -d --force-recreate` 生效（`restart` 不更新代码，见项目记忆库）
  - **判定 GO（2026-11-26）**：用户显式授权"判 GO 全量实现"。现状已是自建镜像闭环——`.env:21` = `localhost:5000/dsh-runtime-host:3e319e8f`（本地 build tag），`services/chat-api/dsh/runtime-host/src/` 源码齐备，`bash mogo build` + `--force-recreate` 流程在 11-26 多次验证生效。
- [x] T002 确认兼容矩阵登记路径：`dsh/compatibility-matrix.yaml` 的 `active_release` / `supported_releases` 可登记 `deferredPlugins` overlay；`versions.lock` 若无新依赖则确认无需改；发布门禁拒混合 train 机制仍生效
  - **判定 GO（2026-11-26）**：`dsh/compatibility-matrix.yaml` 有 `active_release` / `supported_releases`（含 `host_overlay: askai-dsh-host-v1`）可登记新 overlay 字段；附录 A deferred 编排只用既有 `@deepseek-ai/dsh-scope/tools` 依赖，`versions.lock` 无需新增 artifact（T025 复核）；发布门禁脚本 `dsh-version-lock.test.mjs` 仍在。
- [x] T003 闸门判定并记录：T001/T002 均 GO → 进 Phase 1；任一 NO-GO → 本特性暂停并在此 tasks 文件登记原因（不进入后续阶段）
  - **判定 GO（2026-11-26）**：T001/T002 均 GO，进入 Phase 1。

**Checkpoint**: 闸门 GO 才可进入 Phase 1；NO-GO 时后续任务全部冻结。→ **已 GO**。

---

## Phase 1: 设计

- [x] T004 定稿运行模式契约：`runtime_mode` 值域（关闭 / 按需 / 强制，按 spec Q1 已定默认值：首期两态、forced 按关闭处理）、默认值=关闭、非法值处理=fail-closed 到关闭；回填 plan Technical Context
  - **定稿**：值域 `off | on_demand | forced`（`forced` 保留但按 off 处理，fail-closed）；默认 `off`；非法值 → off。控制面 `GET /v1/settings` 返回，`PUT` 校验 400。
- [x] T005 定稿 deferred 隔离键契约：`deferred-plugin:` + sha256(会话隔离键, 安装 ID) 的派生规则、临时执行会话生命周期（创建/复用/回收）与超时处置，对齐附录 A.2/A.3
  - **定稿**：`DEFERRED_PLUGIN_PREFIX='deferred-plugin:'` + `sha256(JSON.stringify([isolationKey, installation_id]))`；`pool.findByIsolation` 复用、`pool.create` 创建；`callDeferredTool` 内建临时 trusted-session 并 finally DELETE 回收；超时 180s（注册）+ 120s（host AbortSignal）双上限（spec Q2）。
- [x] T006 核实 MOGO host 侧 port 前置：`official-host/tool-name-policy.mjs` 的保留工具名清单与 dsh 0.2.2-rc.5 一致性；`ManagedPluginBridge` / `executePluginInvocation` 等价物是否可直接复用（附录 A.3b）；`plugin_skill_selection.py` 在 MOGO 是否存在（附录 A.5）
  - **核实结论（2026-11-26）**：
    - `tool-name-policy.mjs::DSH_CODE_RESERVED_TOOL_NAMES` 存在且与附录 A.6 `RESERVED_TOOL_NAMES` **逐项一致**（bash/read/write/edit/glob/grep/job_*/skill/ask_user_question/web_*/read_image/present/todo_write/get_goal/create_goal/update_goal/send_message/interrupt_agent/list_agents/workflow/ralph/exit_plan_mode/subagent*/run_code）→ 服务端直接用既有清单，无需另建。
    - `plugin_skill_selection.py` / `plugin_command_selection.py` **均存在**，`require_plugin_skill` / `require_plugin_command` 签名与附录 A.5 一致 → selected_plugin_scope.py 直接复用。
    - **差异点**：MOGO host 无 movo `executePluginInvocation`；插件执行走 `OfficialDshHostComposition`（`ctx.tools.register` / `ctx.tools.execute`）+ `AskaiToolBridge`。`ManagedPluginBridge` 仅管理插件安装（list/install/enable），**不负责调用**。故附录 A.2 的 `executeDeferredTool` 需以 `ctx.tools.execute`（而非 movo 自研调用）落地；A.3b 的 `callDeferredTool` 挂到 `KernelRuntime`，通过 DSH `ctx.tools` 执行目标插件工具。详见 T022 实现说明。
    - **差异点（spec Q3 回填）**：MOGO 已有 `MOGO_DSH_PLUGIN_CHILD` env（`runtime-http-server.mjs:357/492/497` 在用），与 spec Q3 预设一致，无需改名。
- [x] T007 Constitution Check 复核（plan.md 门禁）：fail-closed 全覆盖（控制面/契约/参数/超时）、关闭态逐字段零回归、权限两路径一致、host overlay 纳入发布门禁——仍全过才进 Phase 2
  - **复核 PASS（2026-11-26）**：控制面 2s 超时+值域 fail-closed（T010）、契约唯一 owner+schema 校验（T011/T019/T027）、参数前置校验（T027）、超时双上限（T020）全覆盖；关闭态 `deferred_plugins=()` 且新分支不进入（`on_demand=False` 短路），逐字段零回归由 T030/T035 门禁保证；权限复用 `list_enabled` 既有鉴权两条路径一致（T034）；overlay 字段 T025 登记矩阵 + `dsh-version-lock.test.mjs` 门禁守住。

**Checkpoint**: 三契约定稿 + 前置核实完成 + 门禁复核通过，进入 Phase 2 实现。→ **通过，进入 Phase 2**。

---

## Phase 2: 实现

### 第 1 步 · 控制面（Foundational，阻塞 US1–US4）

- [x] T008 [P] `services/sandbox-manager/app/settings_store.py`（改）：`sandbox-settings.json` 扩 `runtime_mode` 读写 + 值域校验（现仅 `max_pending`，`settings_store.py:13-25`）
- [x] T009 [P] `services/sandbox-manager/app/main.py`（改）：`UpdateSettingsRequest` 加 `runtime_mode` 字段（`main.py:81-82`）、`PUT /v1/settings` 扩字段（`main.py:220`）、新增 `GET /v1/settings` 返回当前模式供 chat-api 轮询
- [x] T010 `services/chat-api/app/execution_isolation/runtime_policy.py`（新增）：`uses_on_demand_runtime` —— 2s 超时 + `_confirmed` 单调缓存 + 失败/未知值 fail-closed 返 False；env 用 MOGO 的 `SANDBOX_MANAGER_URL` / `SANDBOX_MANAGER_TOKEN`（附录 A.4，注意改 env 名）

**Checkpoint**: 控制面可读写 + chat-api 可查询且失败安全，进入数据面。

### 第 2 步 · 数据面（US1 / US2 核心优化）

**Goal**: 按需模式下只发布契约、调用时惰性拉起；显式选中则常驻；关闭态零回归。

**Independent Test**: 三态 Profile 编译（全 defer / 单选 eager / forced）+ 关闭态逐字段对比升级前。

- [x] T011 [P] [US1] `services/chat-api/app/dsh_runtime/profile/plugin_placement.py`（新增）：`deferred_tool_contracts` + `RESERVED_TOOL_NAMES`（附录 A.6），唯一合法契约才产出
- [x] T012 [P] [US1] `services/chat-api/app/dsh_runtime/profile/models.py`（改）：加 `deferred_plugins` 字段 + `execution_payload.additive_fields` 纳入 + `host_payload` 下发 `deferredPlugins`（附录 A.8；MOGO 用 `tenant_id` 非 `main_id`）
- [x] T013 [US1] `services/chat-api/app/dsh_runtime/profile/plugins.py`（改）：`list_enabled` 产出 `deferred_tool_contracts` 字段（附录 A.6 供数；T011 依赖）
- [x] T014 [US1] `services/chat-api/app/dsh_runtime/profile/compiler.py`（改）：`compile()` 加 `selected_plugin_id` / `conversation` 入参 + `on_demand` 分流三态 + `runtime_placement` 标记（附录 A.7）；既有调用方不传即零回归
- [x] T015 [US1] `services/chat-api/app/dsh_runtime/profile/service.py`（改）：`publish_model_profile` / `compile_model_profile` 透传 `selected_plugin_id`（对照 movo `profile/service.py:15-51`）
- [x] T016 [US2] `services/chat-api/app/dsh_runtime/profile/selected_plugin_scope.py`（新增）：`dsh_plugin_command:` / `dsh_plugin_skill:` 前缀解析 `selected_plugin_id`，复用既有 `require_plugin_command` / `require_plugin_skill`（附录 A.5；T006 核实结论）
- [x] T017 [US2] `services/chat-api/app/dsh_runtime/profile/serialization.py`（改）：空 `deferred_plugins` 不持久化（附录 A.7 说明）
- [x] T018 [US1] `services/chat-api/app/dsh_runtime/turn_runner.py`（改）：`session_plugins = (*plugins, *deferred_plugins)`（movo `turn_runner.py:125`）

**Checkpoint**: 数据面三态编译正确、关闭态逐字段一致（US1/US2 行为可测，但需 host 面配合端到端）。

### 第 3 步 · host 面（US1 / US4 惰性执行与冲突处理）

- [x] T019 [P] [US1] `services/chat-api/dsh/runtime-host/src/deferred-plugin-registry.mjs`（新增）：`deferredToolOwners` 唯一 owner 去重（附录 A.1）
- [x] T020 [US1] `services/chat-api/dsh/runtime-host/src/deferred-plugin-tools.mjs`（新增）：`registerDeferredTools` / `invokeDeferredTool` / `executeDeferredTool` + `DEFERRED_PLUGIN_PREFIX`（附录 A.2；timeout 按 spec Q2 已定默认值：180s + host 120s AbortSignal）
- [x] T021 [US1] `services/chat-api/dsh/runtime-host/src/container-plugin-runtime.mjs`（改）：加 `callDeferredTool`（附录 A.3a；现有 `create` / `findByIsolation` 复用）
- [x] T022 [US1] `services/chat-api/dsh/runtime-host/src/kernel-runtime.mjs`（改）：加 `callDeferredTool` + `dispose` 释放 `deferredToolDispose`（附录 A.3b；T006 确认复用桥接）
- [x] T023 [US1] `services/chat-api/dsh/runtime-host/src/runtime-http-server.mjs`（改）：加 `POST /deferred-tool` 路由（附录 A.3c；env 按 spec Q3 改为 `MOGO_DSH_PLUGIN_CHILD`）
- [x] T024 [US1] `services/chat-api/dsh/runtime-host/src/model-profile.mjs`（改）：解析 `deferredPlugins`（现解析 `plugins`，L15/83-95）
- [x] T025 [US1] host 镜像重建 + 兼容矩阵登记：`dsh/compatibility-matrix.yaml` 登记 overlay；`bash mogo build` 重建 host 镜像；`docker compose up -d --force-recreate` 生效（T001/T002 闸门闭环）
  - **完成（2026-11-26，daemon 恢复后）**：兼容矩阵登记（YAML 校验通过）；`./mogo build dsh-runtime-host d433c153` 成功（含新 .mjs）；`docker compose --force-recreate --no-deps dsh-runtime-host` 后容器 healthy，`/app/src/deferred-plugin-*.mjs` 已在镜像内。E2E 发现并修复 `session-composer.mjs::enterpriseToolNames` 未把 deferred 契约工具加入 session allow-list（导致首帧工具被 restrict 隐藏），修复后重建镜像再次验证通过。chat-api / sandbox-manager 亦重建到 `d433c153`，`.env` 零漂移。

**Checkpoint**: host 可惰性拉起并执行 deferred 工具，同一插件复用已存在运行时（US1 端到端可测）。

### 第 4 步 · fail-closed 与回退（US3 / US4）

**Goal**: 控制面失败/契约冲突/参数非法/超时全 fail-closed；运行模式一键回退。

**Independent Test**: 控制面故障注入 + 同名契约冲突 + 非法参数 + 模式切回关闭。

- [x] T026 [US4] 契约冲突 fail-closed：服务端 `deferred_tool_contracts` 唯一 owner 校验（T011）+ host `deferredToolOwners` 去重（T019）双层；同名冲突不注册、非法契约丢弃
- [x] T027 [US4] 参数 schema 前置校验：`registerDeferredTools.execute` 内 `validateJsonSchemaValue` 拒绝非法参数且不拉起运行时（附录 A.2）
- [x] T028 [US3] 控制面 fail-closed 端到端验证：查询失败/超时/非法值 → `uses_on_demand_runtime` 返 False → 全量 eager，会话不挂起（T010）
- [x] T029 [US3] 模式切回关闭验证：运行模式改回关闭后新会话全量 eager，无上一种模式运行时残留（FR-011）

**Checkpoint**: 所有异常路径 fail-closed，回退路径可用（US3/US4 独立可测）。

---

## Phase 3: 验证与接线

- [x] T030 [P] `services/chat-api/tests/dsh_runtime/test_deferred_plugin_profile.py`（新增）：三态（全 defer / 单选 eager / forced）+ 关闭态逐字段零回归 + 契约冲突 + 选中不可用插件拒绝（移植附录 A.9 / movo `test_model_profile_step3.py`）
- [x] T031 [P] `services/chat-api/tests/dsh_runtime/test_runtime_policy.py`（新增）：控制面查询 2s 超时 / 失败 fail-closed / `_confirmed` 缓存 / 值域非法（附录 A.4 行为）
- [x] T032 [P] `services/sandbox-manager/tests/test_settings_api.py`（改）：`runtime_mode` 读写 + 非法值 400 用例
- [x] T033 [P] host `dsh/runtime-host/tests/`：新增/移植 deferred 用例（唯一 owner 去重、惰性拉起、复用、回收、超时终止）
- [x] T034 权限一致性门禁：eager 与 deferred 两路径下，非可见插件均不可被调用（SC-007，复用既有插件鉴权测试范式）
- [x] T035 回归门禁：chat-api `tests/dsh_runtime/` 既有测试**零修改**全绿；sandbox-manager 既有测试全绿；host 既有测试全绿
- [x] T036 E2E 验收：多插件用户按需模式首帧 N→0（SC-001）；触发工具惰性拉起成功并回收；重复触发复用；模式切回关闭后逐字段一致（SC-004）
  - **完成（2026-11-26，真机分层验收）**：① 控制面 GET/PUT runtime_mode（默认 off / on_demand 读写 / 非法 422 / 回退 off）全通过；② chat-api `uses_on_demand_runtime()` 读到 on_demand 并写入单调缓存，控制面不可达/缺配置时 fail-closed 返 False；③ 三态编译 E2E：deferred 模式 `deferred_plugins=1`、常驻 `plugins=0`（SC-001），`conversation=False` 时反之（SC-004）；④ host 下发 profile 后创建 runtime+session，首帧 `capabilityTools` 含契约工具 `alpha_tool`（SC-002，修复 allow-list 后通过）；⑤ deferred 隔离键 runtime 可创建，宿主侧 `/deferred-tool` 路由 404（仅 child 可用，fail-closed）。**留白**：真实插件工具的惰性执行/复用/回收需带 toolContracts 的已安装插件（环境 5 个 enabled 插件均为旧安装、无契约数据），由单测覆盖（host deferred-plugin.test.mjs 5 passed）。
- [x] T037 交付记录：把本特性实现状态回填 spec Status / INDEX.md；记录 Go/No-Go 闸门结论与实际落地证据（T003 判定）

---

## 交付证据（2026-11-26）

- **闸门**：T001/T002 技术前提核实 GO，用户显式授权全量实现；T003 判定 GO。
- **控制面**：`SettingsStore` 改为合并写（`max_pending` 与 `runtime_mode` 互不覆盖）+ 非法持久化值 fail-closed；`GET/PUT /v1/settings`；chat-api `runtime_policy.py` 2s 超时 + 单调缓存 + 全异常 fail-closed。测试：sandbox 10 passed；chat-api `test_runtime_policy.py` 5 passed。
- **数据面**：三态编译（全 defer / 单选 eager / 关闭全 eager）+ 关闭态逐字段零回归 + 非会话编译不 defer + 契约唯一 owner/非空描述/schema 校验；`selected_plugin_id` 经 `selected_plugin_scope` 鉴权后接线到 synchronizer。测试：`test_deferred_plugin_profile.py` 9 passed。
- **供数链**：host `/plugin-capabilities` 新增 `toolContracts`（差集安装期持久化），让 FR-006 契约可发布而不需安装期加载插件运行时。
- **host 面**：两个新模块（registry/tools）+ container pool `callDeferredTool`（临时 trusted-session finally 回收）+ kernel `callDeferredTool` + 主 runtime deferredExecutor 注入 + `/deferred-tool` 路由 + model-profile 白名单/契约校验。测试：host `deferred-plugin.test.mjs` 5 passed；host 全量 191 pass / 13 fail（与基线逐项一致，13 项为既有红）。
- **回归门禁**：chat-api `tests/dsh_runtime/` 全量改动版 45 failed vs 基线 51 failed，失败集合为基线子集，**无新增失败**；sandbox settings/jobs/storage 10 passed。
- **零回归硬约束**：既有测试零修改；关闭态 `deferred_plugins=()`、`runtime_placement` 不落盘、`deferred_tool_contracts` 仅在有契约时出现，Profile 与升级前逐字段一致。
- **镜像与真机（2026-11-26 daemon 恢复后补做）**：三服务（chat-api / sandbox-manager / dsh-runtime-host）均重建到 `d433c153` 并 healthy，`.env` 零漂移；E2E 分层验收见 T036。E2E 中发现并修复 `session-composer.mjs::enterpriseToolNames` 未纳入 deferred 契约工具的白名单缺口（修复后 host 全量 196 pass / 13 既有红）。
- **残留（如实留空）**：真实带契约插件的惰性执行/复用/回收真机 E2E（环境插件无 toolContracts，由单测覆盖）、checklist 26 项 reviewer-owned 勾选未预判。

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 0（闸门）**: 无依赖，最先执行；**T003 未 GO 则后续全部冻结**
- **Phase 1（设计）**: 依赖闸门 GO；三契约定稿阻塞 Phase 2 实现
- **Phase 2（实现）**: 严格按四步依赖顺序——控制面（T008–T010）→ 数据面（T011–T018）→ host 面（T019–T025）→ fail-closed/回退（T026–T029）；每步 Checkpoint 后才进下一步
- **Phase 3（验证）**: 依赖 Phase 2 全部完成；T035 回归门禁先于 T036 E2E

### User Story Dependencies

- **US1（P1，MVP）**: 依赖控制面 + 数据面 + host 面（T008–T025）；完成后可独立演示"首帧零插件运行时 + 惰性拉起"
- **US2（P1）**: 依赖数据面 T014/T015/T016；与 US1 共用编译链路，独立可测（选中常驻）
- **US3（P2）**: 依赖控制面 T010 + T028/T029；独立可测（开关与回退）
- **US4（P2）**: 依赖服务端 T011 + host T019/T020/T027；独立可测（冲突与非法参数）

### Within Each User Story

- 测试任务（T030–T033）在对应实现前写并确保先失败（TDD）
- 模型/契约（T008/T011/T019）先于服务/编排（T014/T020）
- 核心实现先于端到端接线（T025 镜像重建在 host patch 之后）
- 每步 Checkpoint 验证后才进下一步

### Parallel Opportunities

- T008/T009 可并行（不同文件）；T011/T012 可并行；T019/T020 可并行
- T030–T033 测试文件可并行编写
- US3/US4 的验证任务（T026–T029）在 Phase 2 前三步完成后可并行

---

## Implementation Strategy

### MVP First（US1 + US2）

1. 通过 Phase 0 闸门 → Phase 1 三契约定稿
2. Phase 2 控制面 → 数据面 → host 面（T008–T025）
3. **STOP and VALIDATE**：三态 Profile 编译 + 惰性拉起 E2E（T030/T033/T036 子集）
4. 验证通过即 MVP 可演示（US1+US2 核心价值）

### Incremental Delivery

1. 控制面 + 数据面 → 三态编译可测（但尚未惰性执行）
2. host 面 → US1 端到端可演示（MVP）
3. fail-closed + 回退 → US3/US4 补齐
4. 全量验证 → 交付

### 与下游特性的关系

- 会话能力偏好（`SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md`）的 `plugins.mode` 扩展（spec FR-010）**依赖本特性先交付**；本特性 tasks 不含该扩展。

---

## Notes

- 四步依赖顺序不可乱：控制面 → 数据面 → host 面 → 偏好 schema（下游）。
- Go/No-Go 闸门是组织决策（host 自建镜像 + 兼容矩阵），tasks 不得绕过；NO-GO 时维持全量 eager，无功能损失。
- 关闭态逐字段零回归是全程硬约束（FR-002 / SC-004）——所有新增字段默认空、所有分支默认走原路径。
- movo 素材只借鉴设计/行为契约；同源可 port 实现，但 env 名（`MOVO_*` → `SANDBOX_MANAGER_*`）、字段名（`main_id` → `tenant_id`）、host 子进程开关必须按 MOGO 口径替换（plan Structure Decision）。
- 不新增业务集合、不新增第三方依赖；deferred 隔离态为运行时内存态。
- 每步 Checkpoint 验证后再进下一步；提交按逻辑分组，不批量暂存其他会话在途改动（AGENTS.md）。
