# 死代码归档说明（2026-12-14，零引用）

- **归档时间**：2026-12-14
- **来源**：user-web / admin-web 的 `src/` 下 6 个文件
- **归档原因**：全仓零 import 引用，属死代码；按 `AGENTS.md`「禁止删除文件，需移除时移入待确认清单」处置，用 `mv` 保留文件，不删除。
- **触发**：design-engine 专家团对 user-web / admin-web 的只读审计（P2-7 死代码项）。

## 文件清单与零引用证据

| 文件 | 原路径 | 零引用证据 |
| --- | --- | --- |
| `DesktopSettingsDialog.vue` | `apps/user-web/src/components/desktop/` | 无任何 import；设置弹窗功能已在 `App.vue:3621` 内联重复实现 |
| `useAppStartup.ts` | `apps/user-web/src/composables/` | 无调用；其 5s 轮询与 `App.vue:2586` 重复，接入反而会造成双倍请求 |
| `MySkillConfigPageEditor.css` | `apps/user-web/src/components/` | 无 `<style src>` / `@import`；仅在历史文档 `docs/design-proposal-style-unification-v1.md` 被提及（非代码引用） |
| `MySkillConfigPageFeedback.css` | `apps/user-web/src/components/` | 同上 |
| `KnowledgeDocumentsPageStyles1.css` | `apps/admin-web/src/views/knowledge/` | 无 import；`theme/dark-style-plugin.test.mjs:69` 仅把它当 postcss 的 `from` 路径字符串（用内联 `source`），移走不影响测试 |
| `KnowledgeDocumentsPageStyles2.css` | `apps/admin-web/src/views/knowledge/` | 无 import |

核实命令（归档前执行）：

```bash
grep -rln "DesktopSettingsDialog\|useAppStartup\|MySkillConfigPageEditor\|..." \
  apps docs scripts 2>/dev/null | grep -v -E "/<文件名>\.(vue|ts|css)$"
# → 仅命中历史设计提案文档与测试中的路径字符串，无真实 import
```

## 如果确认不再需要

可直接删除。若某段样式/逻辑其实仍要复用，正确落点是 `styles/base.css`（用 `--mg-*` 令牌）或对应 `.vue` 的 scoped 样式 / composable，而不是恢复这些孤儿文件。
