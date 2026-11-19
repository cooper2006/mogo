# Implementation Plan: 资产审批并入统一审批中心（063）

**Branch**: main | **Date**: 2026-11-19 | **Spec**: [spec.md](./spec.md)

## Summary

纯管理端前端整合 + 路由收敛，把资产申领审批（portal 来源）功能从独立页 `/assets/approvals` 并入统一审批中心 `/approvals-center`，作为审批中心的「申领审批」来源视图，消除跳转与入口分叉；**不改任何后端判权**（portal 决策仍走旧状态机，与 061「portal 不切换内核」口径一致）。核心权衡是：审批中心「申领审批」视图读真实可决策数据（旧状态机），「统一待办」视图保持影子只读（tool/sop），两者数据源分离不合并。

## Technical Context

**Language/Version**: TypeScript + Vue 3（admin-web，Naive UI）
**Primary Dependencies**: vue-router（路由收敛）、@/api/portal（`fetchPortalApprovals`/`decidePortalApproval`/`revokePortalGrant`）、@/api/approvals（`fetchApprovalTodos`）、@/composables/useAssetCatalog（045 共享数据源）
**Storage**: 无数据库/schema 变更；后端零 diff（`approval_todos.py` / `portal_admin.py` 不动）
**Testing**: `vue-tsc --noEmit` + `vite build`；浏览器场景验证（审批中心决策、/assets/approvals 重定向、资产中心申领互链、045 聚焦）
**Target Platform**: 浏览器（admin-web）
**Constraints**: 不改后端判权；/assets/approvals 书签与 045 互链不失效；tool/sop 统一待办视图行为回归 0
**Scale/Scope**: 2-3 个前端文件改动（ApprovalCenterPage + 新增 PortalApprovalPanel 组件 + routes + AssetsPage）+ 055 菜单收敛；无后端改动

## Constitution Check

- ✅ 简体中文；✅ 仅工作区内；✅ 不删文件；✅ 涉及远端操作先问用户；✅ 写入 session-log（最后一轮）；✅ 只改必要文件；✅ 测试仅本轮范围；✅ 出错最小修改；✅ 不擅自 push（用户本轮未授权 push，仅授权代码改动+重建）。
- 056「审批中心 = 统一待办」语义为既有约束；061「portal 不切换内核」为硬约束 → 本特性只做前端整合，R-3 明确后端零 diff。

## 关键决策与权衡

### D1：审批中心组织方式 —— 来源 tab（A）vs 统一表格内嵌（B）

- **现状**：审批中心只有一张统一待办表格，portal 行点击跳转独立页。
- **决策（A）**：审批中心加来源组织，「统一待办」（tool/sop，影子）与「申领审批」（portal，真实）两类视图，tab 切换；默认落在「申领审批」（承载完整决策能力）。
- **理由**：portal 视图必须用真实可决策数据（影子不可消费），与 tool/sop 影子视图数据源不同，**不能混排同一张表**；tab 隔离最清晰、回归面最小。
- **不采用（B）**：统一表格加决策列——影子票据不可消费，portal 行无法在表内决策，语义冲突。

### D2：资产审批功能复用 —— 抽组件（A）vs 内嵌整个页面（B）

- **决策（A）**：`PortalApprovalPage.vue` 的申领审批功能（聚合卡片/表格/决策弹层/状态筛选/045 聚焦）抽为可复用组件 `views/approvals/PortalApprovalPanel.vue`，审批中心「申领审批」tab 引用；原页面瘦身为壳或删除。
- **理由**：组件化避免审批中心与资产审批页双份逻辑漂移；审批中心直接承载完整功能（R-1 验收）。
- **不采用（B）**：审批中心 `router-view` 内嵌整个 `PortalApprovalPage`（含 PageIntro/路由耦合），组件边界不清，且旧路由仍需保留 component。

### D3：旧入口处置 —— 重定向（A）vs 保留双入口（B）

- **决策（A）**：`/assets/approvals` → redirect `/approvals-center?tab=portal`（保留 `asset_type`/`asset_key` query）；资产中心二级菜单「资产审批」节点移除；`AssetsPage` 申领按钮改向审批中心。
- **理由**：审批中心成为唯一审批入口，符合 056「统一待办」意图；redirect 模式与 045 既有收敛一致（`/portal/approvals → /assets/approvals`），书签兼容。
- **不采用（B）**：保留双入口会继续「审批去审批中心、申领审批去资产中心」的分叉，与本特性目标矛盾。

## 实施步骤（分阶段）

### Phase 1 — 资产审批功能组件化

1. 新建 `apps/admin-web/src/views/approvals/PortalApprovalPanel.vue`：从 `PortalApprovalPage.vue` 迁移审批队列/聚合卡片/决策弹层/状态筛选/045 聚焦逻辑，抽出 `props`（focusAsset / activeTab）与 `emit`（changed）。
2. `PortalApprovalPage.vue` 改为引用组件（或保留为壳），行为不变（回归基线）。

### Phase 2 — 审批中心整合

3. `ApprovalCenterPage.vue` 增加「申领审批」视图（引用 `PortalApprovalPanel`）+ 「统一待办」视图（保留现有表格，tool/sop），来源 tab 切换。
4. `openDetail()` portal 分支改为审批中心内切到申领视图并聚焦（不再 `router.push('/assets/approvals')`）。

### Phase 3 — 入口收敛与互链

5. `routes.ts`：`/assets/approvals`（AssetApprovals）→ redirect `/approvals-center?tab=portal`；移除资产中心二级菜单「资产审批」节点。
6. `AssetsPage.vue` `goPortalApproval()` → `/approvals-center?tab=portal&asset_type=&asset_key=`。
7. 055 `menuCatalog`/`menuConfig` 收敛：移除「资产审批」菜单节点（如存在），确保无孤儿节点。

### Phase 4 — 验证与收尾

8. `vue-tsc --noEmit` + `vite build` 通过；全仓 grep `assets/approvals` / `AssetApprovals` 确认零残留（除重定向）。
9. 浏览器场景验证：审批中心决策（批准/拒绝/回收）、`/assets/approvals` 302 重定向、资产中心申领互链聚焦、tool/sop 待办回归。
10. 写入 session-log；按用户授权决定是否提交（未授权不 push）。

## 范围外（不在本 plan 实施）

- portal/SOP 内核判权切换与影子票据消费（061 后续特性）。
- 审批中心「统一待办」升级为真实可决策（待内核切换后）。
- 任何 admin-api 端点改动（本 plan 后端零 diff）。
