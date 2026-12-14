# 已处置：admin-web theme/naive-overrides.ts 移除

**来源**：设计评估 P0-5
**日期**：2026-12-14
**原因**：`naive-overrides.ts` 是死代码（无引用），其功能已被 `theme/naive.ts`（运行时读 token）取代。
  - 静态十六进制值（`#366AFF`/`#5a84ff`）与 token 运行时读取路径冲突
  - `adminThemeOverrides()` 未被任何文件 import
  - 46 行硬编码 hex 颜色绕过 token 体系

**处置记录（2026-12-14，经用户明确授权）**：
- [x] `admin-web-naive-overrides.ts` 已正式删除（原在 `pending-review/`）。
- [x] 两个未被引用的旧组件 `PersonalizationDialog.vue` / `SessionSearchOverlay.vue` 已移入本目录待确认。
- [x] 移出组件后 `apps/user-web` typecheck 通过（EXIT=0）。

**已评估（2026-12-14）**：
- [x] 确认 `dark-content.css` / `dark-tables.css` 的 `!important` 覆盖值是否与 `theme/naive.ts` 的运行时 token 值一致 → 两者走不同通道（内联 style / 组件 `--n-*` CSS 变量 vs JS themeOverrides），不存在一致性要求；覆盖色值无对应 token，非缺陷。
- [x] 是否将 `dark-content.css` 的 `!important` 块迁回 token → **决定不迁**：补丁层刻意独立于 token 体系，门禁只扫 `.vue` 无合规收益，替换有视觉回归风险且需跨端验收。折中做法：两文件顶部加 `design-token-ignore` 注释 + 理由，便于未来门禁扩范围时显式豁免；不改任何色值。

**仍待确认**：
- [ ] `PersonalizationDialog.vue` / `SessionSearchOverlay.vue` 是否为最终删除还是归档保留

**说明**：本文件仅留作处置记录；原待删除文件 `admin-web-naive-overrides.ts` 已不存在。
