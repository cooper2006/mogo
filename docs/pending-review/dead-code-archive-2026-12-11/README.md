# 零引用死代码归档（2026-12-11）

来源：specs/026 的 T037–T039 交付（图片优化组件 / API 请求优化工具 / 虚拟列表 composable），
上线后无任何引用（双端 `apps/*/src` 内 0 处 import），属「两前端可统一组件盘点」第 ⑤ 档死代码。
按 AGENTS.md 治理规约：不移除、不删除，git mv 至本待确认清单，保留完整 git 历史。

## 归档文件（7）

| 原路径 | 归档后 | 说明 |
| --- | --- | --- |
| `apps/admin-web/src/components/OptimizedImage.vue` | `admin-web/components/OptimizedImage.vue` | 026 T037 图片优化组件，admin 端 0 引用 |
| `apps/user-web/src/components/OptimizedImage.vue` | `user-web/components/OptimizedImage.vue` | 同上，user 端 0 引用 |
| `apps/admin-web/src/components/TokenInput.vue` | `admin-web/components/TokenInput.vue` | 标签输入组件，**仅 admin 端 0 引用**；user 端同名组件被 `App.vue` / `SkillConfigPage.vue` / `SkillCreationDialog.vue` 共 3 个文件引用，**未归档、保留原位** |
| `apps/admin-web/src/utils/http/optimize.ts` | `admin-web/utils/http/optimize.ts` | 026 T038 API 请求优化工具，admin 端 0 引用 |
| `apps/user-web/src/utils/http/optimize.ts` | `user-web/utils/http/optimize.ts` | 同上，user 端 0 引用 |
| `apps/admin-web/src/composables/virtual.ts` | `admin-web/composables/virtual.ts` | 026 T039 虚拟列表 composable，admin 端 0 引用 |
| `apps/user-web/src/composables/virtual.ts` | `user-web/composables/virtual.ts` | 同上，user 端 0 引用 |

## 引用实测口径（2026-12-11）

- 排除文件自身与同名子串误报（如 `optimize` 命中 locales/api 中的普通单词、`virtual` 命中 menuCatalog 注释），按精确 import 语句复核：
  `grep -rn "OptimizedImage\|TokenInput\|http/optimize\|composables/virtual"` 在 `apps/*/src` 内仅 user 端 `TokenInput.vue` 有 3 个引用文件。
- 归档后双端 `vue-tsc --noEmit` 0 错误，确认无隐藏引用。

## 恢复方法（若未来需要复用）

```bash
git mv docs/pending-review/dead-code-archive-2026-12-11/<端>/... apps/<端>/src/...
```

历史版本可用 `git log --follow` 追溯（含 026 时期的提交记录）。

## 处置建议（待确认）

- 观察 1–2 个迭代无需求复用后，可整体删除本目录（需用户确认，agent 不自行删除）。
- 若 026 后续轮次重启图片优化 / 虚拟列表特性，先读本目录原件再决定重写或还原。
