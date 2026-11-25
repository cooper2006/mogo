# Requirements Checklist: 项目额度并入流量分配（064）

**Purpose**: 校验 064 规约的完整性与可测性（2 个用户故事 / R-1~R-5 / 范围外 / 验收标准）。
**Created**: 2026-11-25（r7 审计补齐；原规格 2026-11-20 落地）
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [quickstart.md](../quickstart.md)

**Note**: 本清单依据 spec 的 User Stories、R-1~R-5、范围外与验收标准节生成，逐条对应真实条目。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## Content Quality

- [x] CHK001 无实现细节泄漏到「背景/用户故事」层：定位聚焦「项目额度回到三级额度同一承载页」，端点与菜单细节在 R-1~R-5
- [x] CHK002 两个用户故事均含 Priority、Why this priority、Independent Test 与 Given/When/Then 场景
- [x] CHK003 面向非技术干系人可读：以「流量分配页→部门额度弹窗→项目额度 tab→编辑/清除」的实际操作路径描述
- [x] CHK004 无 `[NEEDS CLARIFICATION]` 残留；范围外显式声明（049 成员管理、035/047 语义、042/045 内核）

## Requirement Completeness

- [x] CHK005 R-1 落地形态明确：项目额度作为「部门额度」弹窗内 project tab，与 team tab 并列
- [x] CHK006 R-2 周期口径具体且单一：`monthly|daily|hourly`，明确移除 `weekly`，与后端一致
- [x] CHK007 R-3 菜单收敛含兼容细节：移除「项目管理」节点、`/projects` 保留为重定向并 `meta.menuIgnore`
- [x] CHK008 R-4 深链语义覆盖两种情况：`/projects` 裸访问落到流量分配页；`?open=quota` 自动打开项目额度视图
- [x] CHK009 R-5 后端零 diff 明确（仅前端整合），避免误改端点造成回归面扩大
- [x] CHK010 每个 US 的验收场景可测且给出数据源与端点：项目表格来自 `GET /api/v1/traffic-allocations/projects-with-usage`，编辑 `PUT /projects/{id}/policy`，清除 `DELETE /projects/{id}/policy`
- [x] CHK011 表格字段具体可断言：项目名称 / 状态 / 成员数 / 额度 / 用量(tokens) / 成本(USD) / 操作
- [x] CHK012 tab 切换状态保持（部门选择器 / 表单 / 列表不丢失）作为独立验收场景，防止整合引入状态回归

## Feature Readiness

- [x] CHK013 验收标准可机器复核且逐项列明：mock `admin-api` 场景演示、`vue-tsc --noEmit` 无新增（基线 21 个不增不减）、`check_sfc.mjs` 改动 SFC 通过、`eslint` 无新增告警、`pytest` 两套件 23 passed、全仓 grep 无残留 `/projects` 路由引用（历史 spec 不计）
- [x] CHK014 与 055 菜单管理一致性：菜单树「权限中心」分组无「项目管理」节点，与 063 的 `/assets/approvals` 收敛同口径
- [x] CHK015 与 042 三级额度 / 047 可发现性的边界清楚：本次只做前端承载收敛，不改额度内核、审计与灰度语义

## Constitution / Cross-feature

- [x] CHK016 与 049（项目成员留在项目中心）、042（三级额度内核）、035/047（看板与预警语义）的边界已复核，无越界改动要求
- [x] CHK017 历史文档豁免写明（全仓 grep 排除历史 spec 文档），避免验收标准与存量文档冲突

## Notes

- 证据来源：spec.md 的 Status 注记（2026-11-20 纯前端收敛落地与实测数字）、quickstart.md、tasks.md。
- 本清单校验需求质量；真实账号浏览器场景（spec Status 中标注"待 reviewer 复核"）若 reviewer 要求，可在 CHK013 旁追加专项项。
