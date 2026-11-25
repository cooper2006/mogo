# Requirements Checklist: 资产审批并入统一审批中心（063）

**Purpose**: 校验 063 规约的完整性与可测性（3 个用户故事 / R-1~R-6 / E1~E4 边界 / 路由与菜单收敛）。
**Created**: 2026-11-25（r7 审计补齐；原规格 2026-11-19 落地）
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [quickstart.md](../quickstart.md)

**Note**: 本清单依据 spec 的 User Stories、R-1~R-6、边界与假设节生成，逐条对应真实条目。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## Content Quality

- [x] CHK001 无实现细节泄漏到「背景/用户故事」层：定位聚焦「审批中心为唯一审批入口」的用户价值，组件化与路由细节在 R-1~R-6
- [x] CHK002 三个用户故事均含 Priority、Why this priority、Independent Test 与完整 Given/When/Then 场景（含 045 聚焦参数）
- [x] CHK003 面向非技术干系人可读：以「进入审批中心→批准/拒绝/回收→待办刷新」的实际操作描述，而非代码术语
- [x] CHK004 无 `[NEEDS CLARIFICATION]` 残留；E1~E4 边界与假设已显式列明

## Requirement Completeness

- [x] CHK005 R-1 来源视图完整：统一待办（tool/sop 影子）与申领审批（portal 真实）两类视图、默认落申领视图、一级菜单 `/approvals-center` 保持
- [x] CHK006 R-2 组件化边界明确：审批队列（聚合卡片 + 全部申领单表格）、决策弹层、状态筛选、045 聚焦、`useAssetCatalog` 共享数据源，对外 `active` / `focusAsset` / `changed` 契约齐备
- [x] CHK007 R-3 决策链路逐端点写明且不改后端：`GET /portal/approvals?status=`、`POST /portal/approvals/{id}/decide`、`POST /portal/requests/{id}/revoke`、统一待办 `GET /admin/approvals/todos/admin`；明确「不新增、不修改任何 admin-api 端点」
- [x] CHK008 R-4 旧入口重定向覆盖书签兼容：`/assets/approvals` → `/approvals-center?tab=portal` 且保留 `asset_type`/`asset_key` query
- [x] CHK009 R-5 互链改向双方写明：`AssetsPage.goPortalApproval()` 与 `ApprovalCenterPage.openDetail()` portal 分支均有明确新落点
- [x] CHK010 R-6 菜单收敛含 055 衔接：资产中心二级菜单「资产审批」移除、`menuCatalog`/`menuConfig` 同步、相关权限/埋点一并收敛
- [x] CHK011 所有 R 可测：US1/2/3 的 Independent Test 给出可直接执行的入口、操作与断言序列（302 目标、状态推进、审计事件）

## Feature Readiness

- [x] CHK012 数据源分离语义明确（E2）：申领视图读旧状态机真实可决策数据，统一待办读影子只读数据，不合并列表避免误导
- [x] CHK013 内核边界清晰（E1）：不触碰 `ApprovalKernel`、不消费影子票据、不改 `approval_todos.py`；与 061「portal 不切换内核」口径一致
- [x] CHK014 空列表降级定义（E4）：`APPROVAL_KERNEL_ENABLED` 关闭时统一待办返回空，不影响申领审批视图
- [x] CHK015 决策副作用具体可验：批准写 `asset:use` 用户级授权 + `approval.portal.decided` 审计；拒绝必填理由 ≤200 字符且不签发授权；回收即时失效授权 + `approval.portal.revoked` 审计

## Constitution / Cross-feature

- [x] CHK016 与 045 资产中心互链、055 菜单管理、061 内核切换三条线的一致性已复核，无冲突落点
- [x] CHK017 审计事件写入 `gate_events` 的要求与 022 治理条线一致；待办计数刷新为可观测成功判据
- [ ] CHK018 真实账号 + 真实数据下的浏览器场景复核（批准 / 拒绝 / 回收 / 重定向 / 聚焦 / 三来源待办）——spec Status 记载已用本地 mock `admin-api` 桩验证，真实环境验证留待 reviewer

## Notes

- 证据来源：spec.md 的 Status 注记（2026-11-19 纯前端整合落地）、quickstart.md、tasks.md。
- CHK018 是唯一留空项：需求质量层面的场景定义完整，但真实环境验证属 reviewer 职责，本清单不代勾。
