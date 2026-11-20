# Tasks: 项目额度并入流量分配（064-project-quota-merge）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)
**Tests convention**: 前端验证（`vue-tsc` + `check_sfc` + `eslint` + 浏览器场景）；后端零 diff，仅回归既有额度测试。

## M1 — 项目额度视图并入部门额度弹窗（R-1 / R-2）

- [x] T001 `TrafficAllocationsPage.vue` 恢复 `n-tab-pane name="project"`：迁移 ProjectsPage 的项目表格（列 + 编辑额度 / 清除），数据源 `fetchProjectsWithUsage()`。
- [x] T002 周期选项统一为 `monthly|daily|hourly`（复用本页 `periodOptions`），移除 `weekly`。
- [x] T003 保存 / 清除调用 `updateProjectQuotaPolicy` / `deleteProjectQuotaPolicy`，成功后刷新项目列表并提示。
- [x] T003b 补齐原 ProjectsPage 的「已归档」分组：project tab 底部加 `n-collapse` 只读清单（`archivedProjects` = `status !== 'active'`，含 archived/disabled/deleted 三态文案，无编辑/清除按钮）；`QuotaProject.status` 类型补 `'archived'`（chat-api PATCH /projects 只接受 active|archived）。

## M2 — 入口与深链收敛（R-1 / R-4）

- [x] T004 流量分配页「项目额度」按钮改为打开部门额度弹窗并切到 project tab（不再 `router.push('/projects')`）。
- [x] T005 `consumeOpenQuotaQuery()`：`open==='quota'` → `openScopes()` + `scopeTab='project'`。
- [x] T006 `DashboardPage.vue` `goQuotaLayer('project', …)` → `/organizations/traffic?open=quota`。

## M3 — 菜单收敛与书签兼容（R-3）

- [x] T007 `routes.ts`：`/projects` → redirect `/organizations/traffic?open=quota`，`meta.menuIgnore: true`；确认 055 只读清单无「项目管理」节点。
- [x] T008 `ProjectsPage.vue` 移入 `docs/pending-review/`（不删除），并记录待确认说明。

## M4 — 验证与收尾

- [x] T009 `vue-tsc --noEmit`（无新增类型错误）+ `node scripts/check_sfc.mjs` 改动 SFC + `eslint` 改动文件。
- [x] T010 `pytest tests/test_quota_projects.py tests/test_quota_three_level.py -q` 回归（23 passed）。
- [x] T011 全仓 grep 确认无残留 `/projects` 路由引用（历史 spec 文档不计）。
- [x] T012 `specs/INDEX.md` 登记 064 + `CHANGELOG.md` Unreleased/Changed 条目 + 写入 session-log。

## 验收口径

- 验收标准逐条见 [spec.md](./spec.md)「验收标准（Acceptance Criteria）」。