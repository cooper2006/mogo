# Quickstart: 资源中心统一入口（054-resource-center）

**Feature**: `specs/054-resource-center/spec.md`

## 背景

管理端资源类页面（插件 / 记忆 / 模型 / 知识 / 本体 / 钩子规则）原先散落在根层级。054 把它们挂到统一的 `/resources` 一级入口下，并为旧 URL 保留隐藏重定向。本特性为**纯前端路由/菜单层整合**，后端零 diff。2026-11-25 按代码现状反向落盘 spec。

## 变更摘要

| 项 | 要点 |
|---|---|
| FR-001 | `/resources` 一级分组（`ResourceCenterIcon`），无 component，redirect 到 `/resources/models` |
| FR-002 | 6 个资源子页 + 009 钩子规则（`/hooks/rules` 绝对路径保留 URL） |
| FR-003 | 7 条旧根路径保留 `hideInMenu: true` 重定向，书签兼容 |
| FR-004/005 | `ResourceCenterIcon` 注册 + `menuCatalog.ts` 分组优先于 redirect |
| FR-006 | 模板管理最终归 045 资产中心（11-18 `f8521ce8`），与 054 边界清晰 |

## 关键落点（磁盘核查）

```bash
cd /Users/cooper/Github/mogo

# 一级入口与子页（routes.ts L108–159）
grep -n '054: 资源中心' apps/admin-web/src/router/routes.ts
grep -nE "path: '/resources'|redirect: '/resources/models'|path: 'dsh-plugins'|path: 'memories'|path: 'models'|path: 'knowledge/documents'|path: 'ontologies'" apps/admin-web/src/router/routes.ts

# 图标与分组识别
ls apps/admin-web/src/icons/ResourceCenterIcon.ts
grep -n 'resources: ResourceCenterIcon' apps/admin-web/src/composables/menuCatalog.ts
grep -n '分组优先于 redirect' apps/admin-web/src/composables/menuCatalog.ts

# 旧路径重定向（书签兼容）
grep -nE "redirect: '/resources/" apps/admin-web/src/router/routes.ts

# 边界：模板管理在资产中心
grep -n '053: 模板管理归入' apps/admin-web/src/router/routes.ts
```

## 快速验证（前端门禁）

```bash
cd apps/admin-web
npx vue-tsc --noEmit     # 无新增类型错误
npx vite build           # 构建通过
npx eslint src/router src/composables src/icons   # 改动文件 0 新增
```

## 浏览器场景（reviewer 按需复核）

1. 侧边栏存在「资源中心」一级分组（图标 `ResourceCenterIcon`），点击落到 `/resources/models`。
2. 二级菜单：dsh 插件 / 记忆管理 / 模型中心 / 知识文档 / 本体授权 / 钩子规则，逐个点击页面正常。
3. 旧 URL（`/models`、`/memories`、`/knowledge/documents/:id` 等）重定向到 `/resources/...`，无 404。
4. 资产中心下有「模板管理」（`/assets/templates`），资源中心不含技能/工具/连接器/模板/员工。

> 历史实测：2026-11-18 会话日志记录了 `f8521ce8` 提交后的浏览器验证（`/admin/assets/templates` 200、模板管理归属资产中心按 DOM 层级确认）；11-10 `e5a5f447` 同步了 055 spec 与 INDEX 计数。本轮仅做 spec 反向落盘，未改运行时代码。
