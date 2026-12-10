# 待确认清单：admin-web 技能配置页遗留分片与工作流节点配置

**来源**：`apps/admin-web/src/components/workflow/`（4 个文件）、`apps/admin-web/src/views/skills/`（4 个文件）（2026-12-10 移出源码目录）
**原因**：`SkillConfigPage.vue`（160190 B / 4547 行）在重构期间曾被拆成「模板片段 + 三个样式分片 + 工作流节点子组件」的中间形态，最终 SFC 全部内联完成，这些分片没有回接，长期以已跟踪状态留在 `src/` 下。

**本文件所辖 8 个文件均已不被任何路由、组件、类型或构建配置引用，仅作归档。移动后 `apps/admin-web/src/components/workflow/` 已空（git 不跟踪空目录）。**

## 归档文件

| 文件 | 规模 | 内容 | 判定依据 |
| --- | --- | --- | --- |
| `SkillConfigPageTemplate.html` | 796 行 / 46467 B | 从 `<template>` 内容起的片段（非完整 HTML 文档） | 内容已内联回 `SkillConfigPage.vue` 的 `<template>`；片段内 0 处 `:deep()`，属纯模板残留 |
| `SkillConfigPageEditor.css` | 575 行 / 11132 B | `.script-drawer-footer` 等编辑器抽屉样式 | SFC `<style scoped>` 内已有同名类；独立 `.css` 内的 scoped 语义不生效 |
| `SkillConfigPageFeedback.css` | 579 行 / 8784 B | 反馈/告警面板样式 | 同上 |
| `SkillConfigPageShell.css` | 586 行 / 11173 B | 页面外壳、侧栏与步骤条样式 | 同上 |
| `ReviewCheckNodeConfig.vue` | 161 行 / 11121 B | 评审检查节点的配置面板 | 仅被 `SkillConfigPageTemplate.html`（本身零引用）引用过；含 **42 处硬编码色值**，两端 `user-web` 同名文件为 0 处 |
| `KnowledgeDocumentSourceConfig.vue` | 97 行 / 6628 B | 「材料/知识源」节点配置面板 | 同上零引用；0 处硬编码色值 |
| `OrganizationKnowledgeDocumentPicker.vue` | 167 行 / 9792 B | 组织知识文档选择器 | 仅被上述工作流节点引用 |
| `reviewSourceBinding.ts` | 38 行 / 1619 B | 评审节点的知识源绑定类型与取值逻辑 | 仅被 `ReviewCheckNodeConfig.vue` 引用 |

## 0 引用证据（2026-12-10 复核）

- `apps/admin-web/src/` 全目录检索 8 个文件 basename 与 `components/workflow` 路径前缀：**全部 0 命中**
- `SkillConfigPage.vue` 的 `<style>` 段为内联 scoped，**没有** `<style src="...">` 或 `@import` 指向三个 css 分片
- 移走 4 个 workflow 文件后，`views/skills/` 下无残留 import
- `docs/`、`scripts/`、`specs/`、`Makefile` 检索：仅 `docs/design-proposal-style-unification-v1.md:48-49` 两行表格提及 `workflow/KnowledgeDocumentSourceConfig.vue` 与 `workflow/ReviewCheckNodeConfig.vue`，属**设计提案文字**而非代码引用

## 待确认事项

1. 确认无误后可按仓库规范删除这 8 个文件（AGENTS.md 禁止代理自行删除，故移至本目录）。
   注：本次为 `git mv`，重命名历史完整保留，`git log --follow docs/pending-review/admin-skill-config-legacy/<文件名>` 可回溯。
2. `docs/design-proposal-style-unification-v1.md` 第 48–49 行提出的「把 `#6d94f5`/`#f4f7ff` 等硬编码换成 `var(--mg-brand-soft-border)` 令牌」建议，其对象正是本次归档的两个零引用组件——该提案条目已无改造对象，可一并标注失效。
3. `apps/admin-web/src/views/skills/SkillConfigPage.vue`（4547 行）是唯一活文件，本次未改动；若后续要拆分它，应从 SFC 内联段出发，不要再以本目录的旧分片为基线。
