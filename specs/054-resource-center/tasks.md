# Tasks: 资源中心统一入口（054-resource-center）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)
**Tests convention**: 前端路由/菜单层；证据取自提交 `3ec08f99` / `e5a5f447` / `f8521ce8` 与 11-18 会话日志浏览器实测。
**Note**: 本特性代码已落地，2026-11-25 反向落盘 spec；以下任务按磁盘现状逐条核实勾选。

## M1 — 资源中心一级入口（FR-001 / D1）

- [x] T001 `routes.ts` 新增 `/resources` 一级路由：无 component、`redirect: '/resources/models'`、`meta.title='资源中心'`、`meta.icon=ResourceCenterIcon`，带 `// 054: 资源中心` 注释（L108–113）。证据：`3ec08f99`。
- [x] T002 新增 `apps/admin-web/src/icons/ResourceCenterIcon.ts`（48 行）。证据：`3ec08f99`。
- [x] T003 `menuCatalog.ts` 图标映射注册 `resources: ResourceCenterIcon`（L50）。

## M2 — 六个资源子页挂载（FR-002）

- [x] T004 `/resources/dsh-plugins` → `DshPluginsPage`（ResourceDshPlugins）。
- [x] T005 `/resources/memories` → `MemoriesPage`（ResourceMemories）。
- [x] T006 `/resources/models` → `ModelsPage`（ResourceModels）。
- [x] T007 `/resources/knowledge/documents` → `KnowledgeDocumentsPage`（ResourceKnowledgeDocuments）；`/resources/knowledge/documents/:id` → `KnowledgeDocumentPreviewPage`（ResourceKnowledgeDocumentDetail，`hideInMenu`）。
- [x] T008 `/resources/ontologies` → `OntologyCatalogPage`（ResourceOntologies）。
- [x] T009 `/hooks/rules`（009）以绝对路径挂在 `/resources` children 下，保留既有 URL。

## M3 — 旧 URL 书签兼容（FR-003）

- [x] T010 7 条根层级旧路径保留 `hideInMenu: true` 重定向：`/dsh-plugins`、`/memories`、`/models`、`/knowledge/documents`、`/knowledge/documents/:id`、`/ontologies`（`routes.ts` L100/162/185/190/195/255），params/query 透传。
- [x] T011 `menuCatalog.ts` 只读清单识别 `/resources` 为一级分组（分组优先于 redirect，L179–183），隐藏重定向不进菜单管理只读清单。

## M4 — 与资产中心边界定稿（FR-006 / D4）

- [x] T012 一级分组改名「权限中心」（`e5a5f447`），资源中心与资产中心作为并列一级分组存在（`menuCatalog.ts` L224–234 + `useMenuOptions.ts` + `messages.ts`）。
- [x] T013 模板管理从 `/resources` children 移入 `/assets` children（`f8521ce8`，11-18），URL `/assets/templates` 与 055 菜单节点 key 不变；`routes.ts` L338 注释留痕。
- [x] T014 浏览器实测（11-18 会话日志）：`/admin/assets/templates` 200、模板管理归属资产中心二级菜单（按 DOM 层级确认）、资源中心不含技能/工具/连接器/模板/员工。

## M5 — 验证与 spec 落盘

- [x] T015 `vue-tsc --noEmit` 基线持平、`vite build` 通过（提交 `f8521ce8` 验证记录）。
- [x] T016 2026-11-25 r7 审计反向落盘本 spec 五件套（spec / plan / tasks / quickstart / checklists），Status=Implemented。
- [x] T017 `specs/INDEX.md` 登记 054 落盘，目录计数 63→64，移除"054 在途"口径。

## 验收口径

- 验收标准逐条见 [spec.md](./spec.md)「验收标准（Acceptance Criteria）」。
- 本特性全部任务已落地（17/17）；真实账号浏览器全场景由 reviewer 按需复核（已有 11-18 实测记录）。
