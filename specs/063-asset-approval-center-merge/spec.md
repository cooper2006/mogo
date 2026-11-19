# Feature Specification: 资产审批并入统一审批中心（asset-approval-center-merge）

**Status**: Implemented（2026-11-19 纯前端整合落地：`vue-tsc` 零新增类型错误、`vite build` 通过、路由重定向与菜单收敛运行时校验通过；浏览器场景（批准 / 拒绝 / 回收 / 重定向 / 聚焦 / 三来源待办）已用本地 mock `admin-api` 桩验证，真实账号与真实数据待 reviewer 复核）
**Created**: 2026-11-19
**Source**: 用户 2026-11-19 需求「资产审批功能合并到审批中心」+ 代码级现状勘察（056/061 审批内核 + 管理端审批中心 + 资产中心申领审批页）
**Branch**: main

## 背景

056（unified-approval-kernel）已落地统一审批内核 `ApprovalKernel` 与管理端「审批中心」页面（admin-web 路由 `/approvals-center` + 后端 `GET /api/v1/admin/approvals/todos/admin`），其设计意图是让 tool / portal / sop 三来源的统一待办在**一个页面**聚合展示、集中决策。

但实际落地存在**结构性割裂**——审批中心只做「统一待办视图」，portal（资产申领）来源的待办点击「查看」仅是**跳转**到独立的资产审批页：

| 现状事实 | 位置 | 说明 |
|---|---|---|
| 审批中心 | `apps/admin-web/src/views/approvals/ApprovalCenterPage.vue` | 统一待办表格；portal 来源「查看」→ `router.push('/assets/approvals')`（`openDetail`，L80-86） |
| 资产审批独立页 | `apps/admin-web/src/views/portal/PortalApprovalPage.vue` | 资产中心二级菜单 `/assets/approvals`；申领审批完整功能（聚合卡片 / 批准 / 拒绝 / 回收 / 045 互链） |
| 审批中心 todo 端点 | `services/admin-api/app/api/routes/approval_todos.py` | `ApprovalKernel.list_todos()` 影子只读视图；**不改变决策语义**，三套旧状态机仍是唯一仲裁源 |

两处割裂的直接后果：

1. **入口分叉**：审批中心与资产中心「资产审批」是两个独立菜单，同属 portal 申领审批却各走各的，用户需要知道「审批去审批中心、申领审批去资产中心」。
2. **跳转断层**：审批中心 portal 待办点击后跳到资产审批页，上下文（来源票据 → 申领单）无法直接贯通，用户被迫在两级页面间切换。
3. **待办语义不齐**：审批中心 todo 端点是**影子只读**（`shadowOnly:true`、`kernelEnabled` 灰度），portal 待办不可在其中消费；而资产审批页读的是旧状态机真实数据（`fetchPortalApprovals`），可决策。两者数据源不同，列表对不上。

061（approval-kernel-cutover）的「范围外」明确：portal / SOP 两来源的**内核判权切换**为后续特性（本特性**不做**）。因此本特性聚焦**管理端前端整合**：把资产审批（portal 申领审批）功能并入审批中心，作为审批中心的来源视图之一，消除跳转与入口分叉；决策仍走旧状态机端点（与 061 的 portal 不切换内核口径一致）。

## User Scenarios & Testing *(mandatory)*

### User Story 1 — 审批中心承载申领审批并完成决策（Priority: P1）🎯 MVP

管理员进入「审批中心」，在 **申领审批** 视图看到资产申领队列（含待审批聚合卡片与全部申领单表格），直接在此完成**批准 / 拒绝 / 回收**，无需跳转到独立资产审批页；操作即时生效并刷新待办计数。

**Why this priority**: 这是本次整合的直接目的——审批中心成为 portal 申领审批的**唯一承载页面**，消除「审批中心只看、资产审批页才能操作」的割裂。任何单一入口都无法提供端到端价值，必须整合后方可用。

**Independent Test**: 起服后进入 `/approvals-center`，切到申领审批视图，创建一条 portal 申领单；在审批中心内分别执行批准 / 拒绝 / 回收，断言对应申领单状态推进（granted / rejected / revoked）、待办计数同步减少、审计事件可查；全程不出现跳转到 `/assets/approvals`。

**Acceptance Scenarios**:

1. **Given** 审批中心存在申领审批视图，**When** 管理员进入「申领审批」tab，**Then** 展示与资产审批页一致的待审批聚合卡片（按 `asset_type:asset_key` 分组）与全部申领单表格，卡片含资产名/类型/评级/上架态/申请数。
2. **Given** 一条 applied 申领单且 `can_decide=true`，**When** 管理员在审批中心点击「批准」（附可选备注），**Then** 申领单状态变为 granted、写入用户级 asset:use 授权、待审批计数减 1、一条 `approval.portal.decided` 审计事件落 `gate_events`。
3. **Given** 一条 applied 申领单，**When** 管理员点击「拒绝」（必填理由 ≤200 字符），**Then** 状态变为 rejected、对应授权不签发、审计事件 `approval.portal.denied`。
4. **Given** 一条 granted 申领单，**When** 管理员点击「回收」（附原因），**Then** 状态变为 revoked、授权即时失效、审计事件 `approval.portal.revoked`。
5. **Given** 待审批聚合卡片中某资产有 `asset_type`/`asset_key` 的 query 聚焦参数，**When** 进入审批中心，**Then** 自动定位到该资产的申领记录（045 互链）。

### User Story 2 — 统一入口与书签兼容（Priority: P1）

审批中心成为资产审批的**唯一入口**；旧 URL `/assets/approvals`（含 `?asset_type=&asset_key=` 互链参数）重定向到审批中心对应视图，书签与既有跳转不失效；资产中心「申领」按钮直达审批中心。

**Why this priority**: 整合后旧入口必须无缝收敛，否则出现「两个审批入口并存」或「书签 404」，破坏 045 互链与既有工作流。

**Independent Test**: 直接访问 `/assets/approvals?asset_type=skill&asset_key=xxx` → 302 到 `/approvals-center?tab=portal&asset_type=skill&asset_key=xxx`；资产中心卡片「申领」按钮 → 同 URL；审批中心申领视图正确聚焦该资产。

**Acceptance Scenarios**:

1. **Given** 旧 URL `/assets/approvals`，**When** 直接访问，**Then** 重定向到 `/approvals-center`（默认申领审批视图），query `asset_type`/`asset_key` 保留。
2. **Given** 资产中心某资产卡片，**When** 点击「申领」，**Then** 跳转到 `/approvals-center?tab=portal&asset_type=&asset_key=`，审批中心申领视图聚焦该资产（不再经 `/assets/approvals`）。
3. **Given** 审批中心「统一待办」表格中一条 portal 来源待办，**When** 点击「查看」，**Then** 在审批中心内展开/定位到该申领单（不再跳转到独立页）。
4. **Given** 用户收藏了旧 `/assets/approvals` 书签，**When** 打开，**Then** 无 404，落到审批中心申领视图。

### User Story 3 — 来源感知的待办视图（Priority: P2）

审批中心按来源（tool / portal / sop）组织视图；portal 视图读**真实可决策数据**（旧状态机 `fetchPortalApprovals`），tool / sop 视图维持统一待办影子视图；三类来源互不串扰。

**Why this priority**: 061 明确 portal 不切换内核，审批中心 portal 视图必须走可决策的真实数据而非影子票据；来源分组保证统一待办列表不因整合而丢失 tool / sop 视图。

**Independent Test**: 三类来源各有一条待办 → 审批中心三视图分别可见；portal 视图决策成功、tool / sop 视图行为与整合前一致（回归 0）。

**Acceptance Scenarios**:

1. **Given** portal 待办存在，**When** 打开申领审批视图，**Then** 数据来自 `GET /api/v1/portal/approvals`（可决策，`can_decide` 有效），而非影子票据。
2. **Given** tool / sop 待办存在，**When** 打开统一待办视图，**Then** 数据来自 `GET /api/v1/admin/approvals/todos/admin`，行为与整合前一致。
3. **Given** 影子票据不可消费（`shadowOnly:true`），**When** 审批中心 portal 视图决策，**Then** 决策走 `POST /api/v1/portal/approvals/{id}/decide` / `POST /api/v1/portal/requests/{id}/revoke`（旧状态机，061 口径），不尝试消费影子票据。

---

## 需求规格

### R-1 审批中心来源视图（前端，admin-web）

`ApprovalCenterPage.vue` 增加来源组织：**统一待办**（tool/sop，影子）与 **申领审批**（portal，真实）两类视图，以 tab 或分区切换；默认落在「申领审批」视图（因该视图承载完整决策能力）。

- 视图容器：审批中心页面作为 `BasicLayout` 路由页面保持一级菜单 `/approvals-center`。
- 申领审批视图：复用资产审批页的**全部功能**（见 R-2），含待审批聚合卡片、全部申领单表格、批准/拒绝/回收决策弹层、状态筛选、045 聚焦。
- 统一待办视图：保留现有 `ApprovalKernel.list_todos` 表格（tool/sop），portal 来源行不再跳转独立页（改由申领审批视图承载）。

### R-2 资产审批功能组件化（前端，admin-web）

把 `PortalApprovalPage.vue` 的申领审批功能抽为可复用组件（建议 `apps/admin-web/src/views/approvals/PortalApprovalPanel.vue`）：

- 组件包含：审批队列（待审批聚合卡片 + 全部申领单表格）、决策弹层（批准/拒绝/回收）、状态筛选、045 互链（`asset_type`/`asset_key` query 聚焦）、`useAssetCatalog` 共享数据源。
- 组件对外暴露：`active` 状态（选中 tab）、`focusAsset`（从 query 聚焦）、事件 `changed`（决策后通知父级刷新待办计数）。
- 原 `PortalApprovalPage.vue` 瘦身为审批中心申领视图的挂载壳（或直接由审批中心引用组件），旧路由 `/assets/approvals` 重定向（见 R-4）。

### R-3 决策链路不变（后端，无需改动）

portal 申领决策**不改后端判权**，与 061 的「portal 不切换内核」一致：

- 批准/拒绝：`POST /api/v1/portal/approvals/{id}/decide`（`decidePortalApproval`，旧状态机）。
- 回收：`POST /api/v1/portal/requests/{id}/revoke`（`revokePortalGrant`，旧状态机）。
- 列表：`GET /api/v1/portal/approvals?status=`（`fetchPortalApprovals`，真实可决策数据）。
- 统一待办（tool/sop）：`GET /api/v1/admin/approvals/todos/admin`（`fetchApprovalTodos`，影子视图，**不改**）。

> 不新增、不修改任何 admin-api 端点；本特性纯管理端前端整合 + 路由收敛。

### R-4 旧入口重定向（前端，路由）

- `/assets/approvals`（AssetApprovals）→ 重定向到 `/approvals-center?tab=portal`，**保留** `asset_type`/`asset_key` query（045 互链），书签兼容（模式同 045 的 `/portal/approvals → /assets/approvals`）。
- 路由移除资产中心二级菜单「资产审批」节点，审批中心为唯一审批入口。
- 删除或保留 `routes.ts` 中 `/assets/approvals` 的 component 引用（改为 redirect）。

### R-5 045 互链改向（前端，admin-web）

- `AssetsPage.vue` `goPortalApproval()`：`/assets/approvals?asset_type=&asset_key=` → `/approvals-center?tab=portal&asset_type=&asset_key=`。
- `ApprovalCenterPage.vue` `openDetail()` portal 分支：`router.push('/assets/approvals')` → 在审批中心内切换到申领审批视图并聚焦该申领单（或携带 `source_id` 定位）。

### R-6 菜单收敛（前端，admin-web + 055 菜单管理）

- 审批中心一级菜单保留（title「审批中心」，icon 沿用 SystemAuditIcon）。
- 资产中心二级菜单移除「资产审批」（其功能并入审批中心）；`menuCatalog` / `menuConfig`（055）同步，避免孤儿菜单节点。
- 若存在引用「资产审批」菜单 key 的权限/埋点，一并收敛到审批中心。

---

## 边界与假设（Edge Cases & Assumptions）

- **E1 内核判权不切换**：本特性不触碰 `ApprovalKernel` 判权路径、不消费影子票据、不修改 `approval_todos.py`；portal 决策仍由旧状态机仲裁（061 范围外项，后续特性处理）。
- **E2 数据源分离**：审批中心「申领审批」视图用旧状态机真实数据（可决策），「统一待办」视图用影子数据（只读）；两者不合并列表，避免「影子不可消费 + 真实可决策」混排误导。
- **E3 书签兼容**：`/assets/approvals` 及其 query 全部保留重定向；045 互链（资产中心 → 申领）改向审批中心，不破坏既有 URL 语义。
- **E4 影子票据空列表**：`APPROVAL_KERNEL_ENABLED` 关闭（默认）时统一待办返回空，不影响申领审批视图（读真实数据）。
- **E5 多租户**：审批中心申领审批视图沿用 `fetchPortalApprovals` 的 tenant 作用域，无跨租户暴露（与现状一致）。

## 验收标准（Acceptance Criteria）

- [ ] 审批中心「申领审批」视图承载完整决策能力：待审批聚合卡片、全部申领单表格、批准/拒绝/回收弹层、状态筛选、045 聚焦（复用 `PortalApprovalPanel` 组件）。
- [ ] 在审批中心内完成一次批准、一次拒绝、一次回收，申领单状态分别推进为 granted / rejected / revoked，待办计数即时刷新，无需跳转 `/assets/approvals`。
- [ ] `/assets/approvals`（含 `?asset_type=&asset_key=`）重定向到 `/approvals-center?tab=portal`，书签兼容无 404。
- [ ] 资产中心卡片「申领」按钮直达 `/approvals-center?tab=portal&asset_type=&asset_key=`，审批中心聚焦该资产申领记录。
- [ ] 审批中心「统一待办」portal 行点击「查看」在审批中心内定位，不再跳转独立页；tool / sop 行行为与整合前一致。
- [ ] 资产中心二级菜单「资产审批」节点移除（或标注收敛），055 `menuCatalog`/`menuConfig` 无孤儿节点。
- [ ] 前端 `vue-tsc` + `vite build` 通过；无新增 admin-api 端点改动（`approval_todos.py` / `portal_admin.py` 零 diff）。

## 范围外

- portal / SOP 两来源的**内核判权切换**与影子票据消费（061 后续特性）。
- 审批中心「统一待办」从影子只读升级为真实可决策（待 portal 内核切换后）。
- 旧 `gate_approvals` / `portal_requests` 历史数据迁移。
- 审批中心决策 API 迁移（本特性继续用旧状态机端点）。

## 风险与回滚

- **主要风险**：审批中心页面改造影响 tool / sop 统一待办视图 → 以来源 tab 隔离，tool / sop 视图代码不动、回归面最小（R-2 只抽 portal 侧为组件）。
- **书签/互链风险**：`/assets/approvals` 重定向或 045 改向可能遗漏引用点 → 全仓 grep `assets/approvals` / `AssetApprovals` 收敛（routes / AssetsPage / ApprovalCenterPage / 055 menu）。
- **回滚**：纯前端整合，回滚 = 恢复 `routes.ts` 的 `/assets/approvals` 节点 + 还原 `AssetsPage`/`ApprovalCenterPage` 引用；无数据/后端变更，回滚零风险。
