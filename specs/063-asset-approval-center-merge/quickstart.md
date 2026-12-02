# Quickstart: 资产审批并入统一审批中心（063-asset-approval-center-merge）

**Feature**: `specs/063-asset-approval-center-merge/spec.md`

## 背景

056 审批中心只做「统一待办视图」，portal（资产申领）待办点「查看」仍跳独立资产审批页 `/assets/approvals`，入口分叉、上下文断层、数据源不齐（影子只读 vs 旧状态机可决策）。本特性为**管理端前端整合 + 路由收敛**，后端零 diff（portal 决策仍走旧状态机端点，与 061「portal 不切换内核」口径一致）。

## 变更摘要

| 文件 | 变更 |
|---|---|
| `apps/admin-web/src/views/approvals/ApprovalCenterPage.vue` | 新增「申领审批」tab，承载 `fetchPortalApprovals` 真实可决策数据 |
| `apps/admin-web/src/views/approvals/PortalApprovalPanel.vue`（新增） | 资产审批功能组件化，审批中心与旧页复用 |
| `apps/admin-web/src/views/portal/PortalApprovalPage.vue` | 改为重定向 `/approvals-center?tab=portal`（保留 `asset_type`/`asset_key` query，书签兼容） |
| 资产中心 `AssetsPage` 申领按钮与 045 互链 | 改指审批中心 |
| 055 菜单 | 收敛无孤儿节点 |

## 快速验证

```bash
cd apps/admin-web
npx vue-tsc --noEmit          # 零新增类型错误
npx vite build                # 构建通过
npx eslint --ext .vue src/views/approvals src/views/portal   # 0 error

# 运行时（本地栈）
curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/admin/   # 200
# 浏览器：进入 /admin/approvals-center 切「申领审批」tab，
# 批准 / 拒绝 / 回收各一条，断言状态推进 + 待办计数同步 + 无跳转 /assets/approvals
```

> 浏览器场景已用本地 mock `admin-api` 桩验证；真实账号与真实数据待 reviewer 复核（spec Status 已注明）。
