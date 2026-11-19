# Tasks: 资产审批并入统一审批中心（063-asset-approval-center-merge）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)
**Tests convention**: 前端验证（`vue-tsc` + `vite build` + 浏览器场景）；本特性后端零 diff，无 test-first 要求。

## M1 — 资产审批功能组件化（R-2）

- [x] T001 新建 `apps/admin-web/src/views/approvals/PortalApprovalPanel.vue`：从 `PortalApprovalPage.vue` 迁移审批队列（待审批聚合卡片 + 全部申领单表格）、决策弹层（批准/拒绝/回收）、状态筛选、045 聚焦（`asset_type`/`asset_key` query）与 `useAssetCatalog` 共享数据源；对外暴露 `focusAsset` / `activeTab` props 与 `changed` emit。
- [x] T002 `PortalApprovalPage.vue` 改为引用 `PortalApprovalPanel`（保留为壳或移除），行为与整合前一致（回归基线，浏览器验证聚合卡片/决策/筛选可用）。

## M2 — 审批中心整合（R-1）

- [x] T003 `ApprovalCenterPage.vue` 增加来源组织：「申领审批」视图（引用 `PortalApprovalPanel`，portal 真实可决策数据）与「统一待办」视图（保留现有表格，tool/sop 影子数据），tab 切换；默认落在「申领审批」。
- [x] T004 `openDetail()` portal 分支改为审批中心内切到申领视图并聚焦该申领单（不再 `router.push('/assets/approvals')`）；tool / sop 分支行为不变。

## M3 — 入口收敛与互链（R-4 / R-5 / R-6）

- [x] T005 `routes.ts`：`/assets/approvals`（AssetApprovals）→ redirect `/approvals-center?tab=portal`（保留 `asset_type`/`asset_key` query）；移除资产中心二级菜单「资产审批」节点。旧路径只作书签兼容，`meta.menuIgnore` 使其不再出现在 055 菜单管理的只读路由清单（`/portal/approvals` 同）。
- [x] T006 `AssetsPage.vue` `goPortalApproval()` → `/approvals-center?tab=portal&asset_type=&asset_key=`（045 互链改向）。
- [x] T007 055 `menuCatalog`/`menuConfig` 收敛：移除「资产审批」菜单节点（如存在），无孤儿节点；`readonlyEntry()` 跳过 `meta.menuIgnore` 路由，只读清单不再有「资产审批」/`/assets/approvals`/`/portal/approvals`（运行时只读项 38 条，审批侧仅留 `/approvals-center`）；全仓 grep `assets/approvals` / `AssetApprovals` 收敛（routes / AssetsPage / ApprovalCenterPage / menu 配置）。

## M4 — 验证与收尾

- [x] T008 `vue-tsc --noEmit` + `vite build` 通过（无新增类型错误）。
- [x] T009 浏览器场景验证（真实浏览器 + 本地 mock `admin-api` 桩，未连真实账号/后端）：审批中心内完成批准/拒绝/回收（状态推进 + 列表刷新 + URL 不跳转）；`/assets/approvals?asset_type=&asset_key=` 与 `/portal/approvals?…` 均重定向到 `/approvals-center?…&tab=portal`；资产中心「申领」按钮直达审批中心并聚焦（`已聚焦资产 skill:my-skill`）；统一待办视图三来源（tool / portal / sop）渲染，portal 待办「查看」页内定位、sop 带 `runId` 仍跳 `/orchestration/runs`。
- [x] T010 写入 session-log；经用户明确授权（2026-11-19「删除后可以提交推送」）本地提交并推送 `origin/main`。

## 验收口径

- 验收标准逐条见 [spec.md](./spec.md)「验收标准（Acceptance Criteria）」。
- checklist（requirements.md）按 056 口径为 reviewer-owned 需求质量评审，生成时不预勾。
