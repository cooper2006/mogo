# Quickstart: 项目额度并入流量分配（064-project-quota-merge）

**Feature**: `specs/064-project-quota-merge/spec.md`

## 背景

047 把「项目额度」从流量分配「部门额度」弹窗搬成独立 `/projects` 页（项目管理菜单），与流量分配页的项目额度功能重复。本特性为**管理端前端收敛 + 路由重定向**：项目额度回归流量分配「部门额度」弹窗 project tab，「项目管理」菜单移除，后端端点零 diff。

## 变更摘要

| 项 | 要点 |
|---|---|
| R-1 | 流量分配「部门额度」弹窗恢复 project tab（与 team tab 并列），复用 `GET /projects-with-usage`、PUT/DELETE `/projects/{id}/policy` |
| R-2 | 周期口径统一后端 `monthly\|daily\|hourly`，移除 `weekly` |
| R-3 | 移除「项目管理」菜单节点；`/projects` 保留重定向（`meta.menuIgnore`，与 063 `/assets/approvals` 同口径） |
| R-4 | 概览页与流量分配页 `?open=quota` 深链改指流量分配页项目额度视图 |

## 快速验证

```bash
cd apps/admin-web
node ../../scripts/check_sfc.mjs            # 改动 SFC 全通过
npx vue-tsc --noEmit                       # 无新增类型错误
npx eslint src/views/organizations src/views/projects   # 0 新增

# 额度回归（admin-api）
cd ../../services/admin-api
./venv/bin/python -m pytest tests/test_quota_projects.py tests/test_quota_three_level.py -q   # 23 passed

# 运行时（本地栈）
# /admin/projects 与 /admin/projects?open=quota 均落 /organizations/traffic（后者自动开项目额度视图）
# 菜单「权限中心」分组下无「项目管理」节点
```

> 真实账号浏览器场景待 reviewer 复核（spec Status 已注明）。
