# Implementation Plan: 插件按需装载（065-deferred-plugin-on-demand）

**Branch**: `065-deferred-plugin-on-demand` | **Date**: 2026-11-26 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/065-deferred-plugin-on-demand/spec.md`

**Note**: **性能优化特性，非功能缺口**；关闭态零回归是硬约束。设计来源 `DEFERRED_PLUGIN_ONDEMAND_UPGRADE_DESIGN.md`（四步依赖 + go/no-go 闸门 + 附录 A movo 可移植实现全文）。本特性含**组织级前置闸门**：host 必须切到自建镜像流水线（§Go/No-Go），未通过则不进入实现。

## Summary

把 movo 已上线的"deferred 插件"能力移植进 MOGO，让编译期只发布插件工具契约、调用时按 `(会话隔离键, 插件安装 ID)` 惰性拉起独立 plugin runtime，执行后复用/回收；显式选中插件时该插件常驻。运行时策略由平台级开关控制，默认关闭（全量 eager，与升级前逐字段一致）。

技术路径按**四步依赖顺序**推进，顺序不可乱：

1. **控制面**：sandbox-manager 加 `runtime_mode`（关闭/按需）设置与查询；chat-api 加带缓存的 fail-closed 查询工具。
2. **数据面**：chat-api profile 加 `deferred_plugins` 字段 + catalog 契约产出 + compiler `selected_plugin_id` 分流 + 会话合并 + 偏好无关的零回归保障。
3. **host 面**：port 惰性编排（`deferred-plugin-registry/tools.mjs`）+ 三处 `callDeferredTool` 挂载 + 协议字段解析；自建 host 镜像并登记兼容矩阵。
4. **schema 扩展**：前三步上线后，会话能力偏好插件段才加 `mode`（属后续特性，不在本特性实现范围——见 spec FR-010 边界）。

> 本 plan 的实现范围为第 1–3 步；第 4 步是下游消费者的变更，不在本特性 tasks 内。

## Technical Context

**Language/Version**: Python 3.13（chat-api / sandbox-api，Dockerfile 钉版）；Node.js ^22.19.0 || >=24.0.0（dsh-runtime-host，`dsh/compatibility-matrix.yaml`）

**Primary Dependencies**: chat-api `app.dsh_runtime.profile` / `app.execution_isolation`（既有）；sandbox-manager `SettingsStore` + `PUT /v1/settings`（既有）；host `@deepseek-ai/dsh-*` 0.2.2-rc.5 train（锁定）+ 自维护 overlay 源码 `services/chat-api/dsh/runtime-host/src/`；**不引入新第三方依赖**

**Storage**: 新增运行模式设置持久化到 `sandbox-settings.json`（经 `SettingsStore`，既有文件扩字段）；不新增业务集合；deferred 隔离键为运行时内存态（不落业务库）

**Testing**: pytest（chat-api `tests/dsh_runtime/` + sandbox-manager `tests/test_settings_api.py`）；host node 测试（`dsh/runtime-host/tests/`，含 movo 移植用例）；零回归门禁：关闭态 Profile 与升级前逐字段一致

**Target Platform**: Docker Compose（chat-api + sandbox-manager + 自建 dsh-runtime-host 镜像）

**Project Type**: web-service 后端能力扩展 + host 运行时协议 overlay

**Performance Goals**: 按需模式下多插件会话首帧加载插件运行时数 = 0（SC-001）；控制面查询 2s 超时 + 单调缓存，不进 turn 热路径；deferred 工具调用延迟 ≤ 既有插件调用量级 + 一次运行时创建的开销

**Constraints**: 关闭态逐字段零回归（FR-002）；控制面失败 fail-closed 到关闭（FR-005）；契约冲突 fail-closed（FR-006）；权限两路径一致（FR-009）；host overlay 字段纳入兼容矩阵、禁止未登记镜像发布（FR-012）；movo 实现只借鉴设计/行为契约（constitution III 与 050 惯例）

**Scale/Scope**: 3 个新 Python 模块（runtime_policy / selected_plugin_scope / plugin_placement）+ 3 处 chat-api 修改（models/compiler/plugins）+ 2 处合并/序列化修改 + 控制面 2 处修改；host 新增 2 个 .mjs + 3 处 `callDeferredTool` 挂载 + 1 处协议解析；0 新业务集合、0 新依赖

## Go/No-Go 闸门（Phase 0 之前必须判定）

来自升级设计文档 §2.3，是**本特性能否进入实现的前置门禁**：

1. **host 构建闭环**：默认 compose 用 `MOGO_DSH_RUNTIME_HOST_IMAGE: ghcr.io/mogoai/dsh-runtime-host:dsh-0.2.2-rc.5`（外部锁定镜像），而本特性要求 patch host 源码。必须确认团队接受把 host 切到"仓库源码 build 的镜像"（`bash mogo build` 重建 + `docker compose up -d --force-recreate`，`restart` 不更新代码）。
2. **兼容矩阵登记**：新增 overlay 字段（`deferredPlugins` / `runtimePlacement`）须在 `dsh/compatibility-matrix.yaml` 登记（`active_release` + `supported_releases`），`versions.lock` 若有新依赖同步；发布门禁拒混合 train 的既有机制继续生效。
3. **判定**：两项均满足 → GO 进入 Phase 0；任一不满足 → 特性暂停，维持全量 eager 现状（无功能损失）。

> 该闸门是组织/流程决策，不是技术不确定项；tasks 阶段不得绕过。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Specification-First**: ✅ spec.md 先于本 plan；spec 只写做什么/为什么（FR/SC 全为行为契约），技术落点在本 plan；四步依赖与 go/no-go 显式登记。
- **II. Enterprise Production Readiness**: ✅ 每步均有回退（运行模式开关一键回全量 eager）；控制面失败/契约冲突/参数非法/超时全 fail-closed；host 镜像纳入 CI 构建与兼容矩阵门禁，禁止未登记镜像发布。
- **III. Security and Data Protection**: ✅ 复用既有插件鉴权与资源可见性（FR-009），deferred 路径不新建权限体系；无新凭据面；movo 素材只借鉴设计/行为契约（同源可 port 实现，不涉及第三方许可证风险）。
- **IV. Cross-Platform and i18n**: ✅ 无 UI 变更（纯后端 + host 运行时），无文案本地化需求；错误信息沿用既有风格。
- **V. Observability and Simplicity**: ✅ 控制面查询带 `_confirmed` 单调缓存（不每次 turn 打控制面）；隔离键绑定会话域 + 临时会话回收；复用既有 `ContainerPluginRuntimePool` / `ManagedPluginBridge` 而非另起运行时；零回归靠关闭态逐字段一致保证。

## Project Structure

### Documentation (this feature)

```text
specs/065-deferred-plugin-on-demand/
├── spec.md              # 特性规约（已落盘）
├── plan.md              # 本文件
└── tasks.md             # 任务清单（下一步 /speckit-tasks 输出，不在本 plan 创建）
# 说明：本项目惯例不生成 research.md / data-model.md（全项目 0 份）
```

### Source Code (repository root)

```text
services/chat-api/app/execution_isolation/
├── runtime_policy.py          # 【新增】uses_on_demand_runtime：2s 超时 + _confirmed 单调缓存 + fail-closed
│                              #          （附录 A.4；env 改 SANDBOX_MANAGER_URL/TOKEN）
services/chat-api/app/dsh_runtime/profile/
├── models.py                  # 【修改】加 deferred_plugins 字段 + execution_payload.additive_fields + host_payload 下发
│                              #          （附录 A.8；注意 MOGO 用 tenant_id，非 movo main_id）
├── compiler.py                # 【修改】compile() 加 selected_plugin_id / conversation 入参 + on_demand 分流
│                              #          （附录 A.7）
├── plugins.py                 # 【修改】list_enabled 产出 deferred_tool_contracts（附录 A.6 供数）
├── plugin_placement.py        # 【新增】deferred_tool_contracts + RESERVED_TOOL_NAMES（附录 A.6）
├── selected_plugin_scope.py   # 【新增】前缀解析 selected_plugin_id（附录 A.5）
├── serialization.py           # 【修改】空 deferred_plugins 不持久化（附录 A.7 说明）
├── turn_runner.py             # 【修改】session_plugins = (*plugins, *deferred_plugins)
│                              #          （movo turn_runner.py:125）
└── service.py                 # 【修改】publish_model_profile / compile_model_profile 透传 selected_plugin_id
                               #          （对照 movo profile/service.py:15-51）

services/sandbox-manager/app/
├── main.py                    # 【修改】UpdateSettingsRequest 加 runtime_mode + PUT 扩字段 + 新增 GET /v1/settings
│                              #          （现仅 max_pending，main.py:81-82 / 220）
└── settings_store.py          # 【修改】sandbox-settings.json 扩 runtime_mode 读写 + 校验（现仅 max_pending）

services/chat-api/dsh/runtime-host/src/
├── deferred-plugin-registry.mjs    # 【新增】deferredToolOwners 唯一 owner 去重（附录 A.1）
├── deferred-plugin-tools.mjs       # 【新增】register/invoke/executeDeferredTool（附录 A.2）
├── container-plugin-runtime.mjs    # 【修改】加 callDeferredTool（附录 A.3a；现有 create/findByIsolation）
├── kernel-runtime.mjs              # 【修改】加 callDeferredTool + dispose 释放 deferredToolDispose（附录 A.3b）
├── runtime-http-server.mjs         # 【修改】加 POST /deferred-tool 路由（附录 A.3c；env 改 MOGO）
└── model-profile.mjs               # 【修改】解析 deferredPlugins（现解析 plugins，L15/83-95）

services/chat-api/dsh/
├── compatibility-matrix.yaml       # 【修改】登记 deferredPlugins overlay 能力（active + supported releases）
└── versions.lock                   # 【修改，条件性】若有新 host 依赖则同步（预期无新依赖）

services/chat-api/tests/dsh_runtime/
├── test_deferred_plugin_profile.py # 【新增】三态（全 defer / 单选 eager / forced）+ 零回归 + 契约冲突
│                              #          （移植附录 A.9 / movo test_model_profile_step3.py）
└── test_runtime_policy.py          # 【新增】控制面查询超时/失败/缓存/值域（附录 A.4 行为）

services/sandbox-manager/tests/
└── test_settings_api.py       # 【修改】runtime_mode 读写 + 非法值 400 用例
```

**Structure Decision**: 按四步依赖顺序组织源码改动——控制面（sandbox-manager + runtime_policy）→ 数据面（profile 包）→ host 面（runtime-host/src）→ 兼容矩阵。deferred 的隔离身份与临时执行会话为**运行时内存态**，不新增业务集合；`selected_plugin_id` 只作为编译入参，不作为新持久化字段。host patch 必须与镜像重建 + 矩阵登记同批交付（FR-012），不可单独合入代码。

## Complexity Tracking

> 无 constitution 违规。四步依赖与 host 自建镜像是需求驱动的复杂度（性能优化目标 + 运行时协议扩展），已在 Go/No-Go 闸门与 Structure Decision 中论证；不存在"更简单但被拒绝"的合理替代——关闭态维持现状即零改动，但无法达成 SC-001（首帧插件运行时 N→0）。
