# 「我的记忆」/「记忆管理」数据展示与业务流·数据流复审 · 2026-12-02

> 只读复审，未改代码/数据。环境：colima，网关 `127.0.0.1:3000`，PanWeiDB 后端，HEAD `944cb5bc`。
> 账号：user=zhujunfeng（`01a1a59d…`、full_access_admin、`canAccessAdmin=false`），admin=admin（org-0139… 租户管理员）。

## 1. 数据展示实测：两端均正常

| 项 | user「我的记忆」 | admin「记忆管理」 |
|---|---|---|
| 菜单路由 | `/memories` → 200 | `/resources/memories` → 200（`/admin` 302 到登录） |
| 列表 API | `GET /askai-api/api/v1/memories` → 200 | `GET /admin-api/api/v1/memories/admin` → 200 |
| 总数 | 45 | 45 |
| 全量 ID 交集 | 45/45（同一批记忆） | 同左 |
| scope / 来源 | 45× personal / sediment / session | 同左 |
| 状态筛选 | active=45 / archived=0（与 admin 一致） | 同左 |
| 治理接口 | — | stats / approvals / policies 均 200 |

前端时间渲染正确：user 用 `toMemoryDate()` 把 epoch 秒转 Date 再走 App 时区；admin 用 `formatAdminDateTime()` 解析 ISO。**页面展示无破损**。

## 2. 业务流复审：沉淀链路已修复，当前数据合理

- 库里 396 条记忆：`personal 313 / org 83`（org 为测试数据 owner=u1、tenant=default/t1，D4 后 `visible_to` 不认 org → 不可见，不泄露）。
- zhujunfeng 可见 45 条全部 `tenant_id=org-0139…`、`source_type=session`、`resolved_from=sediment`——即会话自动沉淀产物，业务流正确。
- 历史背景：`f2726bf2`（12-01）修复沉淀写入端 `has_project_context` 只校验 `project_id` 的缺陷——缺 `project_owner_id` 的半解析上下文会写出 malformed project 记忆，被 `visible_to` N1 判为永久不可见，导致当时「我的记忆」全空。修复后回退 personal，现在正常展示 45 条。**历史脏数据按用户决定未动**。
- 41 条 owner 非 zhujunfeng 的 personal 记忆对他可见，原因是其角色 `system:org-0139…:full_access_admin` 命中 `visible_to` 的 admin shortcut——**不是越权 bug**。

## 3. 数据流复审：发现的问题

### P2-1 两端响应契约不统一（设计 §7.4 声称"共用契约"）

| 字段 | user | admin |
|---|---|---|
| `created_at` | float（Unix 秒 `1796174566.58`） | ISO 字符串（`2026-12-02T01:22:46Z`） |
| `status` | 不返回（None） | `active`/`archived` |
| `tenant_id` | 不返回（None） | 正确返回 |
| `updated_at` | 不返回 | `''`（空串） |
| `addr` | 返回 | 不返回 |
| `l2_raw`/`provenance`/`invalidated_reason`/`archived` | 不返回 | 返回 |

风险：admin `formatAdminDateTime()` 只接受 ISO（`parseAdminDate` 对纯数字返回 null → 显示 `-`）；若后端某版回归成 user 的 epoch 秒格式，admin 页时间列会全空。当前无故障，但契约漂移无守卫。

**已处理（2026-12-02）**：`apps/admin-web/src/composables/adminTimezone.ts` 的 `parseAdminDate` / `normalizeDateInput` 兼容 epoch 秒/毫秒数字（含数字字符串），阈值 1e11 与 user 端一致；三个格式化函数签名放宽为 `string | number | null`。不改后端序列化语义。验证：ISO/epoch 秒/毫秒/power 全正确，typecheck exit=0。

### P2-2 两端排序键不同

- user：`last_accessed_at or created_at` 降序（`memory.py:297`）
- admin：`created_at` 降序（`memories.py:478`）
- 结果：两端首条不同（user `6684a5a5…` / admin `f39903fc…`），虽然集合相同。设计 §7.4 未规定排序键，属契约空白。
- **已处理（2026-12-02）**：不统一排序键（「我的记忆」按最近访问、治理页按创建时间，属场景差异），改为在设计 §7.4 明确记录该差异与原因。

### P2-3 设计文档 §7.4 表述与实际实现偏差

- §7.4 写"分页 user 用 cursor/limit"：实际 user API 用 `page/page_size`，`limit/cursor` 仅兼容别名（代码注释已说明）。
- §7.4 写"唯一判据 visible_to，两端不得各写一套"：admin 治理路径有 `_governance_visible()`（memories.py:124），代码注释说明差异仅 `archived`（治理需看归档记录以 restore），是合理例外，但文档表述过绝对。
- **已处理（2026-12-02）**：§7.4 分页改为"两端均 page/page_size/total，cursor/limit 为兼容别名"；可见性改为"普通路径唯一 visible_to，治理路径 `_governance_visible` 例外（不因 archived 过滤）"；新增排序键、时间字段两行。

### P3-1 admin API 文件头 TODO 注释过时

`apps/admin-web/src/api/memories.ts` 头部"TODO(backend) 治理端点缺口：list/stats/approvals/policies/archive 可能尚未提供"——本次实测这些端点全部 200（2026-12-01 T043 也实测 governance/project-archive 200）。注释会误导后续维护者。

**已处理（2026-12-02）**：头部 TODO 改为"治理端点实测已上线"；文件内第二处 TODO（项目列表响应结构待对齐）改为实测结构说明。**顺带修一处真实缺陷**：`listAdminProjects()` 映射 `member_user_ids` 只读 snake_case，而实际接口返回 `memberUserIds`（驼峰），导致成员数组恒空——已补驼峰优先映射。

**已修复（2026-12-02，用户授权改后端接口）**：`projects-with-usage` 补 `ownerId`（来自 `projects.user_id`，一次查询取 id→owner 映射避免 N+1）；前端 `listAdminProjects()` 映射 `p.ownerId`；`resolveProjectName()` 二元组消歧恢复。验证：门禁 HTTP 200 且 4 个项目 ownerId 全非空；node 纯逻辑测试同 id 不同 owner 正确区分；回归测试 `test_project_usage_owner_id.py` 通过；vue-tsc 0 错误。admin-api 已用 `localhost:5000/admin-api:ownerid-fix-20261202` force-recreate。

### P3-2 full_access_admin + canAccessAdmin=false 的组合

zhujunfeng 在 user 端因 full_access_admin 能看到全租户 personal 记忆，但 canAccessAdmin=false 进不了管理端。两个权限位独立，代码行为一致，是否符合产品预期需产品确认（非 bug）。

### 观察：83 条 org 残留

D4 口径"一次性全量替换、无兼容层"，但库里仍有 83 条 scope=org 的历史/测试数据。`visible_to` 对未知 scope 一律 false，不会展示；迁移脚本若二次运行按 S1(org→department)+S7(缺 department_id 归档孤儿) 处理。

**已清理（2026-12-02，用户明确选择"彻底清掉"）**：这 83 条全部 `owner_id=u1`（不存在）、`content="org wide"`、`org_id=""`、`archived=True`、`tenant=default`(82)/`t1`(1)，确认为历史测试数据。删除前完整备份至 `pending-review/org-memories-backup-2026-12-02.json`（42K/83 条，可恢复）；删除后 `memories` 集合 396→313 条、org 残留 0。两端验证展示不变：user 45 条、admin stats total=45（by_scope 全 personal）。

## 4. 结论

- **展示正常**：两端菜单可达、列表 API 200、45 条数据一致、时间渲染正确、状态筛选一致、治理接口可用。
- **无 P0/P1 缺陷**；发现 3 项 P2 契约/文档漂移 + 2 项 P3 注释/产品口径问题，均为维护性风险，不影响当前功能。
- 建议优先级：P2-1（统一时间契约或加契约守卫）→ P3-1（删过时 TODO）→ P2-2/P2-3（补设计文档）→ P3-2（产品确认权限组合）。

## 5. P2/P3 处理记录（2026-12-02）

| 项 | 处理 | 状态 |
|---|---|---|
| P2-1 时间契约不统一 | admin 时间函数兼容 epoch 秒/毫秒数字，不改后端；typecheck 0 错误 | ✅ 已修（防御性） |
| P2-2 排序键不同 | 设计 §7.4 记录差异与场景原因，不改代码 | ✅ 已记 |
| P2-3 设计文档漂移 | §7.4 分页/可见性/排序/时间字段四项与实现对齐 | ✅ 已修 |
| P3-1 过时 TODO | 两处 TODO 改为实测状态；顺带修 `memberUserIds` 驼峰映射缺陷 | ✅ 已修 |
| P3-2 权限组合 | **待产品确认**，未改权限逻辑 | ⏸ 待确认 |
| 遗留：`resolveProjectName` 消歧失效 | 后端补 `ownerId` + 前端映射，HTTP/逻辑/回归测试均通过 | ✅ 已修 |
| 观察：83 条 org 残留 | 用户选择彻底清理；已备份后删除，两端展示不变 | ✅ 已清理 |
