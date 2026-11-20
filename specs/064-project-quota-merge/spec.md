# Feature Specification: 项目额度并入流量分配（project-quota-merge）

**Status**: Implemented（2026-11-20 纯前端收敛落地：`check_sfc` 改动 SFC 全通过、`vue-tsc --noEmit` 无新增类型错误、`eslint` 改动文件 0 error、`pytest tests/test_quota_projects.py tests/test_quota_three_level.py -q` 23 passed；真实账号浏览器场景待 reviewer 复核）
**Created**: 2026-11-20
**Source**: 用户 2026-11-20 需求「管理端 项目管理菜单和流量分配下的项目额度功能一致，建议去掉项目管理菜单」+ 代码级现状勘察（047 项目独立页 / 042 部门额度 tab / 049 项目成员 CRUD 收敛）
**Branch**: main

## 背景

047（quota-discoverability）为了让「项目额度」有独立承载页，把项目 tab 从流量分配的「部门额度」弹窗里搬出去，做成独立页面 `/projects`（项目管理菜单）。049 随后把项目成员的增删改收敛回项目中心，`/projects` 页只剩「项目额度 + 用量」一件事。

当前现状形成**功能重复**：

| 现状事实 | 位置 | 说明 |
|---|---|---|
| 流量分配页「项目额度」按钮 | `apps/admin-web/src/views/organizations/TrafficAllocationsPage.vue` L25 | `router.push('/projects')`，跳到独立菜单 |
| 项目管理页 | `apps/admin-web/src/views/projects/ProjectsPage.vue` | 项目列表 + 三级额度编辑（PUT/DELETE `/projects/{id}/policy`）+ 用量 |
| 部门额度弹窗（team tab） | `TrafficAllocationsPage.vue` L175-217 | 047 把 project tab 搬走后仅剩 `n-tab-pane name="team"`，`<n-tabs>` 里只剩一个 tab |

两处割裂的直接后果：

1. **入口分叉**：三级额度是企业（流量分配主表）/ 部门（部门额度弹窗）/ 项目（项目管理菜单）三层，前三层在「流量分配」菜单内闭环，唯独项目额度要跳去「项目管理」菜单，用户需要在两个菜单间切换才能配完一套额度。
2. **残留空壳**：047 搬走 project tab 后，部门额度弹窗的 `<n-tabs>` 只剩单个 tab，`scopeTab` 死状态仍在（L265），是明显的过渡态残留。
3. **周期选项不一致**：`ProjectsPage.vue` 的 `periodOptions` 含 `weekly`（后端 `VALID_PERIODS={monthly,daily,hourly}`，`normalize_period` 会把 `weekly` 静默回落为 `monthly`）与 `daily`；流量分配页用的是后端口径 `monthly/daily/hourly`。同一功能两处周期口径不同，用户在项目管理页选「每周」实际按「每月」生效。

本特性聚焦**管理端前端收敛**：把项目额度并入流量分配的「部门额度」弹窗，作为 project tab 与 team tab 并列，消除独立菜单与跳转；同时修正周期口径。后端端点（GET `/projects-with-usage`、PUT/DELETE `/projects/{id}/policy`）保持不变。

## User Scenarios & Testing *(mandatory)*

### User Story 1 — 流量分配页内配置项目额度（Priority: P1）🎯 MVP

管理员在「流量分配」页点击「部门额度」，弹窗内以 tab 切换 **部门额度 / 项目额度**；项目额度视图展示项目列表（含用量与成本），直接在此完成**编辑额度 / 清除额度**，无需跳转项目管理页。

**Why this priority**: 这是本次整合的直接目的——项目额度回到三级额度的同一承载页，消除「流量分配只看、项目管理才能改」的割裂。

**Independent Test**: 进入 `/organizations/traffic`，打开「部门额度」弹窗，切到「项目额度」tab，断言项目列表（含额度/用量/成本）渲染；对某项目执行编辑额度（保存后列表刷新）与清除额度。

**Acceptance Scenarios**:

1. **Given** 流量分配页存在「部门额度」按钮，**When** 管理员点击并切到「项目额度」tab，**Then** 展示项目表格：项目名称 / 状态 / 成员数 / 额度 / 用量（tokens）/ 成本（USD）/ 操作，数据来源 `GET /api/v1/traffic-allocations/projects-with-usage`。
2. **Given** 某项目无额度策略，**When** 点击「编辑额度」并填写周期额度与重置周期（每月 / 每日 / 每小时）后保存，**Then** `PUT /projects/{id}/policy` 生效、列表刷新显示新额度，周期取值限定 `monthly|daily|hourly`（不再提供 `weekly`）。
3. **Given** 某项目已配置额度，**When** 点击「清除」，**Then** `DELETE /projects/{id}/policy` 生效，额度列回到「未配置」。
4. **Given** 部门额度 tab，**When** 切换 tab 再切回，**Then** 部门选择器 / 表单 / 列表状态不丢失（team tab 行为与整合前一致）。

### User Story 2 — 菜单收敛与书签兼容（Priority: P1）

管理端菜单不再出现「项目管理」；旧 URL `/projects`（含 `?open=quota`）重定向到流量分配页并自动打开项目额度视图，书签与既有跳转（概览页额度层跳转）不失效。

**Why this priority**: 整合后旧入口必须无缝收敛，否则出现「两个项目额度入口并存」或「书签 404」。

**Independent Test**: 直接访问 `/projects` 与 `/projects?open=quota` → 均落到 `/organizations/traffic`；`?open=quota` 时自动打开项目额度视图；菜单树（055 菜单管理只读清单）中无「项目管理」节点。

**Acceptance Scenarios**:

1. **Given** 旧 URL `/projects`，**When** 直接访问，**Then** 重定向到 `/organizations/traffic`，无 404。
2. **Given** `/projects?open=quota`（概览页项目额度层跳转），**When** 打开，**Then** 落到流量分配页并自动打开「部门额度」弹窗的项目额度 tab。
3. **Given** 管理端菜单与 055 菜单管理只读路由清单，**When** 展开「权限中心」分组，**Then** 无「项目管理」节点（`meta.menuIgnore`，与 063 的 `/assets/approvals` 同口径）。
4. **Given** 流量分配页的「部门额度」按钮，**When** 点击，**Then** 打开弹窗（不再需要跳转独立菜单），按钮文案与行为与整合前一致。

## 需求

- R-1 项目额度并入流量分配「部门额度」弹窗，作为 project tab 与 team tab 并列。
- R-2 周期口径统一为后端 `monthly|daily|hourly`，移除 `weekly`。
- R-3 移除「项目管理」菜单节点；`/projects` 保留为重定向（`meta.menuIgnore`）。
- R-4 概览页与流量分配页的 `?open=quota` 深链改指流量分配页项目额度视图。
- R-5 后端端点零 diff（仅前端整合）。

## 范围外

- 项目成员管理（049，仍在项目中心）。
- 用量成本看板（035）与额度预警（047）语义变更。
- 三级额度内核、审计、灰度（042/045）。

## 验收标准（Acceptance Criteria）

- 上述 US1 / US2 各场景可在本地 mock `admin-api` 桩下演示通过。
- `vue-tsc --noEmit` 无新增类型错误（基线 21 个既有错误不减不增）；`node scripts/check_sfc.mjs` 对改动 SFC 通过；`eslint` 无新增告警。
- `pytest tests/test_quota_projects.py tests/test_quota_three_level.py -q` 保持全绿（23 passed）。
- 全仓 `grep` 确认除重定向外无残留 `/projects` 路由引用（历史 spec 文档不计）。
