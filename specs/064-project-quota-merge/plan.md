# Implementation Plan: 项目额度并入流量分配（064-project-quota-merge）

## 现状勘察结论

| 事实 | 位置 |
|---|---|
| 项目管理菜单节点 | `apps/admin-web/src/router/routes.ts` L241-246（`/projects`，menuGroup `organizations`） |
| 流量分配页 | `apps/admin-web/src/views/organizations/TrafficAllocationsPage.vue`（951 行） |
| 部门额度弹窗 | 同上 L175-217（`scopeVisible`，仅剩 team tab）；L548-556 `openScopes()` |
| 项目管理页 | `apps/admin-web/src/views/projects/ProjectsPage.vue` |
| 项目 API 模块 | `apps/admin-web/src/api/projects.ts`（`fetchProjectsWithUsage` 等） |
| 深链来源 | `DashboardPage.vue` L890-898 `goQuotaLayer()`；`TrafficAllocationsPage.vue` L520-536 |
| 周期合法值 | `services/admin-api/app/core/quota_policy.py:34` `VALID_PERIODS={monthly,daily,hourly}` |
| 菜单只读清单 | `apps/admin-web/src/composables/menuCatalog.ts` `readonlyEntry()` 跳过 `meta.menuIgnore`（063 口径） |

## 改动设计

### 1. 前端整合（TrafficAllocationsPage.vue）

- 在「部门额度」弹窗的 `<n-tabs v-model:value="scopeTab">` 内恢复 `n-tab-pane name="project"`，承载项目额度表格（迁移自 ProjectsPage：列 项目名称/状态/成员数/额度/用量/成本/操作，编辑额度 + 清除）。
- 数据：`fetchProjectsWithUsage()` 存入 `projectRows`；tab 切到 project 时 `loadProjects()`。
- 编辑：`updateProjectQuotaPolicy(id,{quotaTokens,period})`；清除：`deleteProjectQuotaPolicy(id)`；周期选项复用本页 `periodOptions`（monthly/daily/hourly，符合 R-2）。
- 流量分配页 L25 的「项目额度」跳转按钮改为打开同一弹窗并切到 project tab（R-1 的唯一入口收敛）。

### 2. 路由收敛（routes.ts）

- `/projects` 由页面路由改为 `redirect: '/organizations/traffic?open=quota'`，`meta.menuIgnore: true`（063 口径，不进入 055 只读清单）。
- `ProjectsPage.vue` 不再被路由引用：按 AGENTS.md 不删除文件，移入 `docs/pending-review/` 待确认清单并记录来源。

### 3. 深链改指

- `DashboardPage.vue` `goQuotaLayer('project', …)` → `/organizations/traffic?open=quota`。
- `TrafficAllocationsPage.vue` `consumeOpenQuotaQuery()`：`open==='quota'` 时 `openScopes()` + `scopeTab='project'`（不再 `router.push('/projects?open=quota')`）。

### 4. 收尾

- `specs/INDEX.md` 登记 064；`CHANGELOG.md` Unreleased/Changed 追加条目；写入 session-log。
- 验证：`vue-tsc --noEmit`（不新增错误）+ `node scripts/check_sfc.mjs <改动 SFC>` + `eslint` 改动文件 + `pytest tests/test_quota_projects.py tests/test_quota_three_level.py -q`。
