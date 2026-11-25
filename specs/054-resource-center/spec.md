# Feature Specification: 资源中心统一入口（054-resource-center）

**Status**: Implemented（2026-11-10 建入口 + 11-10 改名权限中心/模板管理归入 + 11-18 模板管理移出资产中心；2026-11-25 按磁盘代码与提交记录反向落盘 spec）
**Created**: 2026-11-25（spec 反向落盘；代码落地 2026-11-10 ~ 11-18）
**Source**: 管理端资源类入口长期分散在根层级（插件 / 记忆 / 模型 / 知识 / 本体 / 钩子规则），缺少统一一级入口；见 `apps/admin-web/src/router/routes.ts` 中 `// 054: 资源中心` 注释与提交 `3ec08f99` / `e5a5f447` / `f8521ce8`。
**Branch**: main

## 背景

在 054 落地前，管理端「资源类」页面（dsh 插件、记忆、模型中心、知识文档、本体授权、钩子规则）以**根层级路由 + 各自一级菜单**的方式散落，`/dsh-plugins`、`/memories`、`/models`、`/knowledge/documents`、`/ontologies`、`/hooks/rules` 之间无统一分组，用户需在多个平级菜单间跳转。

同期 045（资产中心）整合了「技能 / 工具与 MCP / 连接器市场 / 资产评级 / 上架 / 审批 / 数字员工 / 模板管理」六类资产。054 与 045 的边界需要明确：**054 管“平台资源”（插件/记忆/模型/知识/本体/钩子），045 管“可申领资产”**，两者一级菜单并存，互不吞并。

本特性为**纯前端路由与菜单层级整合**：不新增页面组件、不改后端端点，只把既有页面挂到统一的 `/resources` 一级入口下，并为所有旧 URL 保留重定向（书签兼容）。

## User Scenarios & Testing *(mandatory)*

### User Story 1 — 统一管理入口（Priority: P1）🎯 MVP

管理员在侧边栏看到唯一的「资源中心」一级入口，点击落到模型中心；其下可直达插件、记忆、模型、知识文档、本体授权与钩子规则，无需在多个平级菜单间寻找。

**Independent Test**：登录 admin-web → 侧边栏存在带 `ResourceCenterIcon` 的「资源中心」一级分组 → 点击落到 `/resources/models`（模型中心）→ 二级菜单列出 dsh 插件 / 记忆管理 / 模型中心 / 知识文档 / 本体授权 / 钩子规则，逐个点击页面正常渲染。

**Acceptance Scenarios**：

1. **Given** 管理员登录，**When** 查看侧边栏，**Then** 出现「资源中心」一级分组（非重定向项），图标为 `ResourceCenterIcon`。
2. **Given** 点击「资源中心」一级项，**When** 路由解析，**Then** 落到 `/resources/models`（资源中心无独立概览页，redirect 到模型中心）。
3. **Given** 资源中心二级菜单，**When** 逐个点击 6 个子项，**Then** 对应既有页面渲染（组件文件不新增，复用 DshPluginsPage / MemoriesPage / ModelsPage / KnowledgeDocumentsPage / OntologyCatalogPage / HookRulesPage）。

### User Story 2 — 旧 URL 与书签兼容（Priority: P1）

整合前散落在根层级的旧 URL 全部保留为隐藏重定向，用户收藏的书签与页面内 `router.push` 不失效。

**Independent Test**：依次访问 `/dsh-plugins`、`/memories`、`/models`、`/knowledge/documents`、`/knowledge/documents/:id`、`/ontologies`、`/hooks/rules`，断言均落到对应 `/resources/...` 页面且无 404；这些隐藏重定向不出现在菜单管理只读清单。

**Acceptance Scenarios**：

1. **Given** 旧书签 `/models`，**When** 打开，**Then** 重定向到 `/resources/models`，页面正常。
2. **Given** 旧书签 `/knowledge/documents/:id`，**When** 打开，**Then** 重定向到 `/resources/knowledge/documents/:id`（带参数透传），文档详情页正常。
3. **Given** 菜单管理（055）的只读路由清单，**When** 展开，**Then** 不出现这些 `hideInMenu: true` 的重定向节点。

### User Story 3 — 与资产中心边界清晰（Priority: P2）

资源中心与资产中心职责分离：模板管理曾短暂归入资源中心（11-10），11-18 按用户要求移回资产中心；工具/连接器/数字员工等一等资产始终在资产中心，不在资源中心。

**Independent Test**：检查 `routes.ts` 中 `/resources` children 与 `/assets` children：模板管理（`AssetTemplates`）位于 `/assets` 下且 URL 仍为 `/assets/templates`；`/resources` children 不含技能/工具/连接器/模板/员工。

**Acceptance Scenarios**：

1. **Given** 管理员点击资产中心「模板管理」，**When** 路由解析，**Then** 落到 `/assets/templates`（不是 `/resources/...`），书签与 URL 不变。
2. **Given** 资源中心二级菜单，**When** 查看，**Then** 不含技能管理 / 工具与 MCP / 连接器市场 / 模板管理 / 数字员工（均属 045 资产中心）。
3. **Given** 一级分组「权限中心」（055 硬编码分组），**When** 查看，**Then** 资源中心与资产中心作为两个独立一级分组存在，互不嵌套。

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**：`apps/admin-web/src/router/routes.ts` 新增 `/resources` 一级路由，`meta.title='资源中心'`、`meta.icon=ResourceCenterIcon`，`redirect: '/resources/models'`，父路由不设 `component`。
- **FR-002**：`/resources` children 挂载 6 个既有页面：dsh-plugins（`ResourceDshPlugins`）、memories（`ResourceMemories`）、models（`ResourceModels`）、knowledge/documents（`ResourceKnowledgeDocuments`）、knowledge/documents/:id（`ResourceKnowledgeDocumentDetail`，`hideInMenu`）、ontologies（`ResourceOntologies`）、以及 009 的钩子规则（`/hooks/rules`，绝对路径保留既有 URL）。
- **FR-003**：7 条旧根路径（`/dsh-plugins`、`/memories`、`/models`、`/knowledge/documents`、`/knowledge/documents/:id`、`/ontologies`、`/hooks/rules` 的旧入口）保留为 `hideInMenu: true` 的重定向，指向对应 `/resources/...` 路径，query/params 透传。
- **FR-004**：新增 `apps/admin-web/src/icons/ResourceCenterIcon.ts` 图标，并在 `menuCatalog.ts` 的图标映射中注册 `resources: ResourceCenterIcon`。
- **FR-005**：`menuCatalog.ts` 识别 `/resources` 为一级分组——即便它同时带 `redirect` 与 `children`，也按分组处理（分组优先于 redirect），其子项作为菜单节点加入只读清单。
- **FR-006**：本特性不改变 045 资产中心的菜单归属；模板管理从资源中心移出到 `/assets` children（提交 `f8521ce8`），URL `/assets/templates` 与 055 菜单节点 key 不变。
- **FR-007**：所有改动为前端路由/菜单层，后端端点零 diff；既有页面组件不修改行为。

### Key Entities

- `RouteRecordRaw`（`/resources` 一级分组 + 6 子路由 + 7 隐藏重定向）
- `ResourceCenterIcon`（`apps/admin-web/src/icons/ResourceCenterIcon.ts`）
- `menuCatalog.ts` 的 `groupKeys` / `readonly` 清单（分组识别逻辑）

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**：侧边栏出现唯一「资源中心」一级分组，点击落到模型中心（`/resources/models`）。
- **SC-002**：6 个资源子页均可从资源中心二级菜单直达，页面渲染无 404。
- **SC-003**：7 条旧 URL 全部重定向到对应 `/resources/...` 页面，书签兼容。
- **SC-004**：资源中心与资产中心边界清晰——模板管理在资产中心、资源中心不含 045 的六类资产。
- **SC-005**：`vue-tsc --noEmit` / `vite build` 通过，改动文件无新增类型错误；浏览器场景（分组存在、重定向、子页渲染）可复现。

## 验收标准（Acceptance Criteria）

> **2026-11-25 反向落盘机检口径**（同 060/061 惯例）：按磁盘代码与提交记录逐条核实，证据如下。

- [x] **FR-001 / SC-001**：`routes.ts` L108–113 存在 `// 054: 资源中心` 注释与 `/resources` 一级路由（无 component，`redirect: '/resources/models'`，`meta.title='资源中心'`，icon `ResourceCenterIcon`）。来源提交 `3ec08f99`。
- [x] **FR-002 / SC-002**：`routes.ts` L114–159 列出 6 个子页（dsh-plugins / memories / models / knowledge/documents / knowledge/documents/:id / ontologies）+ 009 钩子规则（`/hooks/rules` 绝对路径）。组件均为既有页面，无新增。
- [x] **FR-003 / SC-003**：`routes.ts` 中 `/dsh-plugins`(L100)、`/memories`(L162)、`/models`(L185)、`/knowledge/documents`(L190)、`/knowledge/documents/:id`(L195)、`/ontologies`(L255) 均为 `hideInMenu: true` 的重定向，指向 `/resources/...`。
- [x] **FR-004**：`ResourceCenterIcon.ts` 存在（48 行，提交 `3ec08f99`）；`menuCatalog.ts` L50 注册 `resources: ResourceCenterIcon`。
- [x] **FR-005**：`menuCatalog.ts` L179–183 注释明确"分组优先于 redirect：/resources 既带 redirect 又带 children，它仍是一级分组"，`groupKeys.add(path)` 逻辑对 `/resources` 生效。
- [x] **FR-006 / SC-004**：提交 `f8521ce8`（11-18）将模板管理从 `/resources` children 移至 `/assets` children，URL `/assets/templates` 不变；`routes.ts` L338 注释确认。`e5a5f447`（11-10）把一级分组改名「权限中心」并曾将模板管理归入资源中心。
- [x] **FR-007 / SC-005**：三个提交（3ec08f99 / e5a5f447 / f8521ce8）改动文件均为 admin-web 前端（routes.ts / menuCatalog.ts / useMenuOptions.ts / messages.ts / ResourceCenterIcon.ts + 055 spec + INDEX），无后端端点改动；`f8521ce8` 验证 `vue-tsc` 基线持平、`vite build` 通过、浏览器实测 `/admin/assets/templates` 200。

## 边界与假设

- **E1 无独立概览页**：资源中心父路由 redirect 到模型中心，这是有意设计（避免空壳概览页），不是缺失页面。
- **E2 与 045 并存**：资源中心（平台资源）与资产中心（可申领资产）是两个独立一级分组；模板管理归属几经调整，最终在 045 资产中心（11-18 定稿）。
- **E3 009 钩子规则**：以绝对路径 `/hooks/rules` 挂在 `/resources` children 下，URL 不变（009 既有 URL 兼容）。
- **E4 反向落盘**：本 spec 由 2026-11-25 r7 审计按代码现状反向补齐；原始需求在更早会话提出，磁盘 spec 目录当时未落盘（INDEX 长期记"054 在途"）。本次落盘不改动任何运行时代码。

## 范围外

- 新增页面组件或后端端点（本特性纯路由/菜单整合）。
- 045 资产中心的六类资产归属调整（属 045/053/051 各自范围）。
- 055 菜单管理覆盖层机制（只读取只读路由清单，不改机制）。
