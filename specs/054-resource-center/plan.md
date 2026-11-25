# Implementation Plan: 资源中心统一入口（054-resource-center）

**Spec**: [spec.md](./spec.md) · **Status**: Implemented（2026-11-10 ~ 11-18 代码落地；2026-11-25 反向落盘本 plan）

## Technical Context

- **Language / Stack**：TypeScript + Vue 3 + Vue Router 4（admin-web）
- **Primary files**：
  - `apps/admin-web/src/router/routes.ts`（一级分组 + 子路由 + 隐藏重定向）
  - `apps/admin-web/src/icons/ResourceCenterIcon.ts`（图标）
  - `apps/admin-web/src/composables/menuCatalog.ts`（图标映射 + 分组识别 + 只读清单）
  - `apps/admin-web/src/composables/useMenuOptions.ts`、`apps/admin-web/src/locales/messages.ts`（分组改名配套）
- **Backend**：零改动（纯前端路由/菜单层）
- **Testing**：`vue-tsc --noEmit`、`vite build`、浏览器场景（侧边栏分组 / 点击落点 / 子页渲染 / 旧 URL 重定向）
- **Evidence**：提交 `3ec08f99`（建入口）、`e5a5f447`（改名权限中心 + 模板管理归入）、`f8521ce8`（模板管理移出资产中心）；11-18 会话日志有浏览器实测记录。

## Constitution Check

- [x] **GET 无副作用 / 租户隔离（025/020）**：无后端改动，不适用。
- [x] **菜单单一真源（055）**：只调整 `routes.ts` 层级与 `menuCatalog.ts` 识别；不改 055 的菜单配置覆盖层机制。
- [x] **书签兼容**：所有旧 URL 保留隐藏重定向，不删路由、不改 URL。
- [x] **与 045 资产中心边界**：平台资源（054）与可申领资产（045）分离，模板管理最终归 045。
- [x] **不改组件行为**：复用既有页面组件，零新增页面逻辑。

## 关键决策（已落地）

| # | 决策 | 出处 |
|---|---|---|
| D1 | 资源中心为一级**分组**而非页面：`/resources` 无 component，`redirect` 到 `/resources/models` | `routes.ts` L108–113，`3ec08f99` |
| D2 | 一级分组名从「资源中心」体系调整为「权限中心」硬编码分组时，资源中心仍作为独立一级分组存在（与资产中心并列） | `e5a5f447`，`menuCatalog.ts` L224–234 |
| D3 | `menuCatalog.ts` 对"既带 redirect 又带 children"的路由按分组处理（分组优先于 redirect），避免 `/resources` 误判为只读重定向 | `menuCatalog.ts` L179–183 注释 |
| D4 | 模板管理从资源中心移到资产中心二级菜单（11-18 用户要求），URL `/assets/templates` 与 055 节点 key 不变 | `f8521ce8` + 11-18 会话日志 |
| D5 | 旧的根层级路径保留 `hideInMenu: true` 重定向，保证书签兼容且不污染菜单管理只读清单 | `routes.ts` L100/162/185/190/195/255 |

## Project Structure（改动范围）

```
apps/admin-web/src/
├── router/routes.ts                  # /resources 一级分组 + 6 子页 + 7 隐藏重定向 + /assets 模板管理
├── icons/ResourceCenterIcon.ts        # 新增图标（3ec08f99）
├── composables/menuCatalog.ts         # 图标映射 + 分组识别 + 只读清单
├── composables/useMenuOptions.ts      # 分组改名配套（e5a5f447）
└── locales/messages.ts                # 标题词条（e5a5f447）
specs/054-resource-center/             # 本 spec（2026-11-25 反向落盘）
```

## Phases（已落地，记录）

1. **Phase 1 — 建入口（11-10）**：`/resources` 一级路由 + `ResourceCenterIcon` + k3s 本地开发部署脚本（后者属部署配套，见 `3ec08f99`）。
2. **Phase 2 — 分组调整（11-10）**：一级分组改名「权限中心」，模板管理暂归入资源中心；同步 055 spec 与 INDEX 计数。
3. **Phase 3 — 边界定稿（11-18）**：模板管理从资源中心移出到资产中心（`f8521ce8`），URL 不变；浏览器实测通过。
4. **Phase 4 — spec 反向落盘（11-25）**：本目录五件套补齐，Status=Implemented，INDEX 计数 63→64。

## Risk & Mitigation

- **风险**：`/resources` 既带 redirect 又带 children 被菜单生成器误判为重定向（丢失分组）。
  **缓解**：`menuCatalog.ts` 显式"分组优先于 redirect"判断并加注释锁定（L179–183）。
- **风险**：旧 URL 重定向遗漏造成书签 404。
  **缓解**：7 条旧路径逐条保留重定向（SC-003 机检项）。
- **风险**：模板管理归属反复调整引入 URL 漂移。
  **缓解**：始终用相对路径 + 父前缀保持 `/assets/templates` 不变，055 节点 key 不变（D4）。

## 回归门禁

- `vue-tsc --noEmit`（无新增类型错误）、`vite build`、改动文件 eslint 0 error。
- 浏览器：侧边栏分组存在、点击落模型中心、6 子页渲染、旧 URL 重定向、模板管理在资产中心。
