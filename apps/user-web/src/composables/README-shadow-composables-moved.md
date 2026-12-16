# 说明：两个零引用 composable 已归档

- `useSessionSearch.ts`、`useAdminConsoleLaunch.ts` 全仓零 import 引用，真实生效实现在 `App.vue` 内联。
- 已按 `AGENTS.md`「禁止删除文件，需移除时移入待确认清单」用 `git mv` 移入 `docs/pending-review/dead-code-2026-12-16/`，未删除。
- 零引用证据、漂移说明与遗留竞态提示见该目录的 `README.md`。
