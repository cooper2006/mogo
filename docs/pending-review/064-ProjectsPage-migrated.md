# 待确认清单：项目额度页并入流量分配后下线（064-project-quota-merge）

**来源**：`apps/admin-web/src/views/projects/ProjectsPage.vue`（2026-11-20 移出前端路由）
**原因**：用户 2026-11-20 反馈「管理端 项目管理菜单和流量分配下的项目额度功能一致，建议去掉项目管理菜单」。
项目额度的编辑与清除已并入 `apps/admin-web/src/views/organizations/TrafficAllocationsPage.vue`
「部门额度」弹窗的**项目额度** tab（`scopeTab === 'project'`，数据源 `fetchProjectsWithUsage()`），
功能一一对应（项目名称 / 状态 / 成员数 / 额度 / 用量 / 成本 / 编辑额度 / 清除）。

**本文件是迁移前的原始组件副本，仅作归档，已不再被任何路由或组件引用。**

**待确认事项**：
1. ~~归档项目列表（`archivedRows`）未迁入弹窗 tab——弹窗只展示 `status === 'active'` 的项目。~~
   **已闭环（2026-11-20 晚）**：project tab 底部新增「已归档 (N)」折叠区（`archivedProjects`，
   只读、无编辑/清除），与原页面 `archivedRows` 一一对应。
2. 确认无误后可按仓库规范删除该文件（AGENTS.md 禁止代理自行删除）。

---

