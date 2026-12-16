# 死代码归档说明（2026-12-16，零引用影子副本）

- **归档时间**：2026-12-16
- **来源**：`apps/user-web/src/composables/` 下 2 个文件
- **归档原因**：全仓零 import 引用；真实生效的是 `App.vue` 内联实现，本目录两文件为影子副本且已与内联实现漂移。按 `AGENTS.md`「禁止删除任何文件，需移除时移入待确认清单」处理，用 `git mv` 保留文件与历史，不删除。
- **触发**：审计发现「两个零引用 composable 影子副本（Nice）」；`useSessionSearch.ts:30-51` 还存在陈旧响应覆盖竞态。

## 文件清单与零引用证据

| 文件 | 原路径 | 零引用证据 | 生效的替代实现 |
| --- | --- | --- | --- |
| `useSessionSearch.ts` | `apps/user-web/src/composables/` | 全仓 grep `useSessionSearch` 仅命中自身定义（`useSessionSearch.ts:10`） | `App.vue:164-169` 状态、`App.vue:2373-2415` `runSessionSearch` / `scheduleSessionSearch`、模板 `App.vue:3360-3387` |
| `useAdminConsoleLaunch.ts` | `apps/user-web/src/composables/` | 全仓 grep `useAdminConsoleLaunch` 仅命中自身定义（`useAdminConsoleLaunch.ts:29`） | `App.vue:2036-2069` `openAdminConsole` / `deliverAdminSsoToken`（另见 `App.vue:2015-2021` `openAdminInEmbeddedBrowser`） |

核实命令（归档前执行，`include=*.{ts,tsx,js,mjs,vue,json}`）：

```bash
grep -rln "useSessionSearch\|useAdminConsoleLaunch" . --include="*.ts" --include="*.vue"
# → 只命中两个文件自身的 export 行，无任何 import / 调用
```

## 为什么选归档而不是接入（方案 B）

- 两份 composable 与 App.vue 内联实现已漂移：签名用 `getMainId`，内联用 `getTenantId`；admin 分支用 `window.alert` 与内联自身 SSO 窗口逻辑，内联则用 `reportAdminAuthFailure` / `deliverAdminSsoToken` / `openAdminInEmbeddedBrowser` / `canOpenAdmin`。
- 让 App.vue 改为 import 使用它们（方案 A）需重构两侧行为，会改变用户可见行为（错误提示、SSO 窗口投递方式等），违反「最小修复、不改变正常业务行为」。
- 归档不改变任何运行时代码，用户可见行为零变化；竞态只存在于已归档的死代码中，不影响线上。

## 遗留提示

- `App.vue:2373-2395` 的内联 `runSessionSearch` 与归档副本同构：`await searchSessions` 之后无条件写回结果并 `finally` 关 loading，快速改查询词时旧响应可能覆盖新结果、loading 由旧请求关闭。该问题位于线上生效代码，但不在本轮「影子副本」修复范围，需另行决定是否修复。
- 若将来确认要复用会话搜索逻辑，正确落点是抽取一个与 App.vue 现状对齐的 composable（含 `await` 后复核查询词、仅最新请求关 loading 的竞态修复），而不是恢复本归档文件。
