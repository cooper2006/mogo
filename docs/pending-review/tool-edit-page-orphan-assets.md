# 待确认清单：ToolEditPage 拆分中间产物（样式分片与模板片段）

**来源**：`apps/admin-web/src/views/tools/`（2026-12-10 移出源码目录）
**原因**：`ToolEditPage.vue` 在重构期间曾被拆成「模板片段 + 样式分片」的中间形态，拆分完成后样式与模板已全部内联回 SFC，这三个分片没有回接，长期以已跟踪状态留在 `src/` 下。

**本文件所辖三个文件均已不被任何路由、组件或构建配置引用，仅作归档。**

## 归档文件

| 文件 | 规模 | 内容 | 判定依据 |
| --- | --- | --- | --- |
| `ToolEditPageStyles1.css` | 274 行 / 4664 B | `.tool-edit-page`、`.step-overview`、`.edit-layout` 等页面骨架样式 | SFC 第 1842 行 `<style scoped>` 内已有同名类定义；文件内 24 处 `:deep()` 属 Vue SFC scoped 语法，放进独立 `.css` 本身无效 |
| `ToolEditPageStyles2.css` | 306 行 / 4829 B | `.result-panel`、`.debug-param-row` 等局部样式 | 同上，SFC 内已有同名类；含 4 处 `:deep()` |
| `ToolEditPageTemplate.html` | 374 行 / 20203 B | 从 `<div class="tool-edit-page">` 起的模板片段（非完整 HTML 文档） | 内容与 SFC `<template>` 重复，`tool-edit-page` 在 SFC 中出现 3 次 |

## 0 引用证据（2026-12-10 复核）

- `apps/admin-web/src/` 全目录检索 `ToolEditPageStyles` / `ToolEditPageTemplate`：**0 命中**
- `docs/`、`scripts/`、`specs/`、`Makefile` 检索：**0 命中**
- `ToolEditPage.vue` 只有 `<style scoped>`（第 1842 行），**没有** `<style src="...">` 或 `@import`
- 检索 `Styles1` / `Styles2` / `Template.html` 在 `apps/` 下：**0 命中**
- 唯一的历史命中是 `.specify/memory/session-log/` 里的记录文字（2026-12-10、2026-11-27），非代码引用

## 待确认事项

1. 确认无误后可按仓库规范删除这三个文件（AGENTS.md 禁止代理自行删除，故移至本目录）。
   注：`ToolEditPageStyles1.css` 在 2026-11-27 的同类收敛中曾被删除过一次，后被并行会话新建，属同一批中间产物。
2. 若后续需要回溯重构过程，`git log --follow docs/pending-review/<文件名>` 仍可读到完整历史（本次为 `git mv`，重命名历史保留）。
