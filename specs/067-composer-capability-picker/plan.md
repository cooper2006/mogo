# Implementation Plan: 会话内能力选择器（067）

**Feature**: `specs/067-composer-capability-picker` | **Spec**: [spec.md](./spec.md) | **Status**: Implemented（2026-11-26 落地；2026-11-27 补齐 066 T-017b 客户端预填与 T-014 切租户清空）
**Input**: spec.md（r2，US1~US6 / FR-001~FR-017 / SC-001~SC-007）+ 066 已交付的偏好 / 会话基线 / 轮级合并 + 065 已开启的按需装载

## Summary

在 066 的**默认值层**之上补一层**本轮选择层**，且不新增任何持久化：前端把 ⊕ 菜单扩成「上传 / 本轮能力」两组，五类面板（插件多选、知识模式+库范围、技能、本体两态、记忆范围单选）默认值一律取自 `GET /sessions/{id}/capability-baseline`，改选只进本轮请求；服务端只扩三条通道（`selected_plugin_ids`、`ontology{scope,ids}`、`memory_scope`），知识库与技能沿用既有 `knowledgeBaseIds` / `output_spec.selected_skill_id`。三条通道分别落在三个既有生效点：`compiler` 插件放置、`/business-index/search` 本体求交、`memory/retrieval` 范围收窄。全部按「只能收窄、缺省零回归」实现：新字段默认 `None`，未使用选择器时请求与行为逐字段等价。

## Technical Context

- **语言/框架**：Python 3.11 · FastAPI · Pydantic v2；Vue 3 + TS + Naive UI（**本仓库无全局注册，组件必须页内显式 import**，见 066 修复教训）。
- **前端可复用件（不新建目录端点）**：
  - 知识库：`fetchPersonalKnowledge('mine', 'all', '', 1, 50)`（066 偏好页已在用，候选即用户可见集合）。
  - 本体：`fetchMyOntologyGrants()`（`visible` 过滤）+ `catalog.ontologies`。
  - 插件：`CapabilityPreferencesSnapshot.catalog.plugins`；记忆档位：`catalog.memoryScopes` + `catalog.runtimeMode`。
  - 技能：输入区既有 `skillPicker*` 一套（`/skills/selectable` 与 `personal/selectable-skills`）。
  - 发送链路：`useChatStream.ts:33 ChatStreamRequest` **已含 `knowledgeBaseIds?: string[]`**，只差 composer 接线。
- **后端可复用件**：
  - `app/capability_preferences/baseline.py`（基线读取，`exists=false` 时按偏好回显）。
  - `app/capability_preferences/turn_defaults.py`（轮级取数优先级：基线 → 偏好 → 空文档）。
  - `app/capability_preferences/validation.py:207 catalog()`（plugins / ontologies / memory_scopes / runtime_mode 四元组）与 `allowed_memory_scopes()`（personal 恒有，project/department 依 viewer）。
  - `compiler.py:41 compile(selected_plugin_id, preferred_plugin_ids, ...)`（065 放置 + 066 偏好 eager）。
  - `app/enterprise_capabilities/runtime/adapters.py:121 progressive_memory_retrieval` + `app/memory/retrieval.py:73 scope_filter`（可见性唯一判定点）。
  - `app/employees/session_binding.py`（员工 `memory_scope` 兜底来源）。
- **通道**：`POST /chat/stream`（`app/api/endpoints/dsh_chat.py`）新增 `selected_plugin_ids`、`ontology{scope,ids}`、`memory_scope`，均默认 `None`。
- **存储**：无新增集合、无新字段写入会话文档（FR-007）。会话基线仍由 066 的 `capability_baseline` 承担。
- **零回归口径（FR-014 / SC-004）**：所有合并点以「本轮字段非 None」为前置；未使用选择器时调用路径与 066 现状一致。

## Constitution Check

| 条款 | 结论 |
| --- | --- |
| I. Specification-First | 先有 spec（r2）+ 本 plan + tasks 才落代码 ✅ |
| II. Enterprise Production Readiness | 每个面板可降级（目录失败只禁用该项 FR-010）；本轮选择可丢弃、不落库；非按需时插件退化为全量常驻不报错 ✅ |
| III. Security | 身份只来自令牌；三类选择只做收窄；越权项剔除不报错（SC-005）；记忆收窄在 viewer 可见性之后 ✅ |
| IV. Test Discipline | 关键 FR 配单测：本轮选择合并顺序、插件多值放置、本体求交、记忆收窄、零回归 ✅ |
| V. Observability & Simplicity | 复用 066 catalog 与 017 viewer 解析，不建第二套权限/第二套记忆过滤；剔除与降级产生结构化日志 ✅ |

## Project Structure

```
apps/user-web/src/
├── composables/useComposerCapabilities.ts        # 新：面板状态 + 基线预填 + 本轮选择（单一状态源）
├── components/chat/ComposerAttachmentMenu.vue    # 改：两组结构（上传 / 本轮能力）
├── components/chat/ComposerCapabilityPanel.vue   # 新：五类面板（按类型渲染，内置降级与空态）
├── components/chat/ComposerSelections.vue        # 改：chip 单个移除 + 折叠 +N
└── components/chat/ChatComposer.vue              # 改：payload 扩键 + 技能双入口共用状态
services/chat-api/app/
├── api/endpoints/dsh_chat.py                     # 改：三个请求字段 + 校验 + 透传
├── capability_preferences/turn_selection.py      # 新：本轮选择规范化 + 合并顺序 + 可见性复核
├── dsh_runtime/profile/compiler.py               # 改：selected_plugin_ids 多值放置
├── api/endpoints/business_index.py               # 改：本体轮级求交
├── enterprise_capabilities/runtime/adapters.py   # 改：记忆范围收窄（scope_filter 之后）
└── enterprise_capabilities/runtime/contracts.py  # 改：`CapabilityExecutionContext`（:39, frozen）扩 memory_scope（默认 None）
services/chat-api/tests/capability_preferences/
└── test_turn_selection.py                        # 新：合并顺序 / 越权剔除 / 零回归
```

**分层规则**：`turn_selection.py` 不 import FastAPI；路由层只装配与异常映射。生效侧（compiler / business-index / adapters）只消费已复核的输入，不各自再判权。

## Phases

1. **P1 通道与复核**：`dsh_chat.py` 三字段 + `turn_selection.py`（规范化、合并顺序「本轮 > 员工 > 基线 > 系统默认」、可见集合复核）。→ FR-011/012/013/014。
2. **P2 插件多值放置**：`compile(selected_plugin_ids=...)`，常驻 = 偏好 eager ∪ 轮级选中；保留单值入参兼容 065。→ FR-002 / SC-002。
3. **P3 本体轮级求交**：`effective.ontology_filter` 接受轮级 `scope/ids`，`/business-index/search` 求交；`all` 不携带过滤。→ FR-005。
4. **P4 记忆范围收窄**：执行上下文扩 `memory_scope`，在 `scope_filter` 之后、tier 选择之前收窄；不可见档位降级 personal 并写 trace。→ FR-015/016 / SC-007。
5. **P5 前端面板与预填**：`useComposerCapabilities` + 面板组件 + ⊕ 菜单两组 + chip + 技能双入口同步。→ FR-001/003/004/006/008/009/010。
6. **P6 验证**：单测（chat-api 新增套件 + 既有 9 套不回归）、`vue-tsc` / `vite build`、本地栈端到端（SC-001/003/006）、零回归请求体 diff（SC-004）。

## Key Decisions

1. **不新建目录端点**：五类候选全部复用 066 偏好页已验证的五处调用；`catalog()` 现只填 plugins/ontologies/memory_scopes/runtime_mode，前端类型里 `skills/knowledgeBases` 仍是 optional，面板分别走既有技能下拉与个人知识库接口。
2. **技能单一状态源**：把现 `ChatComposer` 内的 `selectedSkill` 提升到 `useComposerCapabilities` 作为 canonical state，⊕ 面板与既有下拉都读写它，从根上消除双入口分叉（FR-004 场景 1/2/3）。
3. **插件保留单值 + 新增多值**：`selected_plugin_id` 语义不动（065 测试零改动），新 `selected_plugin_ids` 与偏好 eager 取并集作为常驻集合；两者同时出现时按并集（Q1 已定「全部常驻」）。
4. **本体 `all` = 不携带过滤**：与 066 偏好 `scope=all` 及 014 既有行为一致，避免"全部"被实现成全量枚举（防扩大语义）。
5. **记忆收窄位置**：只在 `scope_filter` 产出可见集合之后做集合过滤；不可见档位在入口处降级为 personal 并记 trace，不抛 4xx（SC-005）。员工 `memory_scope` 仅当本轮未指定时生效（Q6）。
6. **预填失败降级**：`GET capability-baseline` 失败时不预填但照常可发送；面板显示"默认值暂不可用"，不阻塞（FR-010 同口径）。
7. **前端 i18n 沿用 066 做法**：面板文案用 `text(zh,en)` 内联，仅入口类 key 进 `messages.ts`。

## Risks & Mitigations

| 风险 | 处置 |
| --- | --- |
| 插件单值→多值破坏 065 已交付放置与测试 | 保留 `selected_plugin_id` 入参与分支，新增多值只做并集；065 断言不动；先跑 065 相关套件再合并 |
| `CapabilityExecutionContext` 为 frozen model，扩字段打断既有构造点 | 新字段给默认 `None` 并全量搜构造点；必要时 `model_copy(update=...)`，不在中途改不可变语义 |
| 记忆收窄点选错层（在可见性之前截断）导致越权或漏召回 | 收窄只能在 `scope_filter` 之后；单测同时断言"personal 不含 project/department"与"未指定时结果与现状一致" |
| 面板打开即写库（违背 FR-007） | 面板只读基线端点，偏好/基线 PUT 仅由偏好页调用；T-013 用"改选后版本号不变"做断言 |
| 知识库权威可见性仍不在 chat-api（066 T-014 已知阻塞） | 067 不新增授权判定：候选由客户端按可见集合过滤，服务端只剔除不可解析 id；阻塞项继续登记在 066 T-014 |
| Naive UI 组件未注册导致"没样式" | 面板组件页内显式 import 所有 `n-*`；构建后检查产物 chunk 中 `resolveComponent` 字面量为 0（066 验证手法） |
