# user-web / admin-web 设计层评估报告

> 评估时间：2026-12-14 · 仓库：`apps/user-web`、`apps/admin-web`
> 范围：设计系统一致性、组件复用、代码设计质量、性能、无障碍、交互设计
> 性质：只评估，不修改文件

---

## 一、user-web 设计现状（5 条要点）

1. **Tailwind + Naive UI 双引擎并存**：`index.html` 引入 Tailwind CSS CDN（`tailwind.min.css` + Play CDN 脚本），`package.json` 又有 `tailwindcss 3.4.4` + `autoprefixer` + `postcss`。`App.vue` 内联 `<style>` 块有 60+ 行 Tailwind 工具类，`style.css` 有 68 个 `.vue` 文件仍使用 Tailwind 颜色类（`bg-white`、`text-gray-600`、`border-gray-300`…），`theme.css` 再用 `html.theme-dark` 下的覆盖规则去"修复"它们——**三层 CSS 策略互相打架**。
2. **设计 token 体系成熟但暗色模式走两条路**：`tokens.css` 是单一事实源，`base.css` / `theme/naive.ts` 都通过 `var(--mg-*)` 消费。但暗色主题靠 `theme-dark` class 切换，而 `App.vue` 里同时存在 `data-theme="dark"`（用于 `prefersColorScheme`）和 `html.theme-dark`（用于 CSS 变量覆盖）两套标记，语义混淆。
3. **组件复用做得好，但有 4 个跨项目"复制"文件**：`EmptyState.vue`、`TablePagination.vue`、`TableActionButtons.vue`、`PythonCodeEditor.vue` 在两个项目里是**字节级相同**的副本（diff 为零），没有抽到共享包。
4. **`App.vue` 是 4520 行巨无霸**：单文件承载了品牌面板、搜索、设置菜单、密度切换、语言切换、用户头像、Toast、Loading、快捷键面板等 12+ 个功能模块，没有拆成子组件。对比 admin-web 的 `App.vue` 只有 48 行。
5. **性能与资源加载策略完善**：Vite `manualChunks` 把 `naive-ui`、`codemirror`、`xterm`、`pdfjs`、`highlight.js`、`axios` 都拆成独立 chunk；`index.html` 用 `<link rel="preload">` 预加载 `tokens.css`；`style.css` 有 `content-visibility: auto` 和 `prefers-reduced-motion` 降级。但 `windows-dark/` 目录有 19 个 CSS 文件（~2000 行）全是硬编码 hex，不走 token 体系。

---

## 二、admin-web 设计现状（5 条要点）

1. **纯 Naive UI + scoped CSS，无 Tailwind**：36 个 `.vue` 文件有硬编码 hex 颜色（`#366AFF`、`#192333`、`#26364a`…），但没有 Tailwind 工具类，也没有 `rgba()` 调用——硬编码主要出现在 `theme/naive-overrides.ts`（已废弃，无引用）和组件 scoped 样式里。
2. **布局体系完整**：`layouts/BasicLayout.vue`（500+ 行）实现了顶栏（品牌、搜索、密度/主题/语言切换、用户菜单）+ 侧栏（NMenu 嵌套路由）+ 内容区（NLayout），支持可拖拽宽度、键盘导航、`verify-layout.mjs` CDP 验证。
3. **设计 token 同步但页面间距不同**：`tokens.css` 与 user-web 几乎完全一致，唯一差异是 `--mg-page-padding`（admin 12px vs user 24px/20px）——这是有意为之（admin 更紧凑），但缺乏文档说明。
4. **`theme/naive-overrides.ts` 是死代码**：46 行硬编码 hex 颜色覆盖 Naive UI 主题，但 grep 确认没有任何文件 import 它。Naive UI 主题现在走 `theme/naive.ts`（运行时读 token）。
5. **`webSharedMessages.ts` 维护成本**：admin-web 有一份与 user-web 共享组件 i18n 键的镜像文件（`plugins`、`skills`、`tools`、`ui.*`），两处各维护一份，容易漂移。

---

## 三、跨项目一致性评估

### 3.1 视觉语言（品牌色 / 字体 / 圆角 / 阴影）

| 维度 | 状态 | 说明 |
|---|---|---|
| 品牌色 | ✅ 一致 | `--mg-brand: #366AFF`，两个项目的 `tokens.css` 完全相同 |
| 语义色 | ✅ 一致 | `--mg-success`/`--mg-warning`/`--mg-danger` 完全对齐 |
| 圆角 | ✅ 一致 | `--mg-radius-{sm,md,lg,pill}` 完全对齐 |
| 阴影 | ✅ 一致 | `--mg-shadow-{sm,raised,lg,brand-glow}` 完全对齐 |
| 字体 | ✅ 一致 | `--mg-font-sans`（Manrope）+ `--mg-font-mono`（JetBrains Mono），`@font-face` 在两个项目的 `index.html` 里重复定义 |
| 字重/字号 | ✅ 一致 | `--mg-font-size-{xs,sm,base,lg,xl,2xl}` 完全对齐 |
| 间距 | ⚠️ 有差异 | `--mg-page-padding`：user-web 24px/20px，admin-web 12px/12px。`--mg-section-gap` 都是 40px。admin 更紧凑是合理的，但缺乏文档 |

**结论**：核心设计 token 层基本统一，视觉语言一致性良好。主要风险在**消费层**：user-web 的 Tailwind 类、`windows-dark/` 硬编码、`style.css` legacy 兼容层绕过了 token 体系。

### 3.2 组件复用

| 组件 | user-web | admin-web | 状态 |
|---|---|---|---|
| `EmptyState.vue` | ✅ | ✅ 副本 | ❌ 重复 |
| `TablePagination.vue` | ✅ | ✅ 副本 | ❌ 重复 |
| `TableActionButtons.vue` | ✅ | ✅ 副本 | ❌ 重复 |
| `PythonCodeEditor.vue` | ✅ | ✅ 副本 | ❌ 重复 |
| `SearchProvider.vue` | ✅ | ✅ | 各自维护，不重复 |
| `PluginMarketplace.vue` | ✅ | ✅ | 各自维护，不重复 |
| `SettingsPage.vue` | ✅ | ✅ | 各自维护，不重复 |

**结论**：4 个组件是字节级副本，应该抽到共享包（如 `packages/shared-ui`）。其余组件虽然同名但功能不同（user-web 面向终端用户，admin-web 面向管理员），不必强行统一。

### 3.3 暗色模式

| 维度 | user-web | admin-web |
|---|---|---|
| 机制 | `html.theme-dark` class 切换 | `html.theme-dark` class 切换 |
| 额外标记 | `data-theme="dark"`（双轨） | 无 |
| 覆盖范围 | token 变量 + Tailwind 覆盖 + `windows-dark/` 硬编码 | 纯 token 变量 |
| `color-scheme` | ✅ 有 | ✅ 有 |

**结论**：admin-web 更干净；user-web 的 `data-theme` 和 `theme-dark` 双轨需要收敛，`windows-dark/` 的 19 个文件需要迁移到 token 体系。

### 3.4 i18n

| 维度 | user-web | admin-web |
|---|---|---|
| 共享键 | `webSharedMessages.ts` | `webSharedMessages.ts`（镜像） |
| Plaza 页面 | 中文字面量作 key，不在 messages.ts 里 | N/A |
| `index.html` lang | `lang="en"` ⚠️ | `lang="zh-CN"` ✅ |

**结论**：PlazaPage 的 i18n 有缺口；`webSharedMessages.ts` 双份维护有漂移风险；user-web 的 `lang="en"` 应该是 `lang="zh-CN"`。

---

## 四、优化建议清单

### P0（影响一致性 / 正确性 / 性能，建议优先做）

| # | 具体问题 | 影响范围 | 建议方案 | 预估工作量 |
|---|---|---|---|---|
| P0-1 | `App.vue`（user-web）4520 行，承载 12+ 功能模块，单文件可维护性极差 | `apps/user-web/src/App.vue` | 拆成子组件：`BrandPanel`、`TopbarSearch`、`SettingsMenu`、`DensityToggle`、`LangSwitch`、`UserAvatar`、`ToastHost`、`LoadingOverlay`、`ShortcutPanel` 等，每个 100-200 行 | 2-3 天 |
| P0-2 | 4 个组件跨项目字节级副本（`EmptyState`/`TablePagination`/`TableActionButtons`/`PythonCodeEditor`） | 两个项目 | 抽到 `packages/shared-ui`（monorepo 里已有 `packages/`），两边 import；或者在 `webSharedMessages.ts` 的模式下建 `webSharedComponents.ts` | 1-2 天 |
| P0-3 | user-web `index.html` 引入 Tailwind Play CDN（`<script src="https://cdn.tailwindcss.com">`），生产环境有 XSS 风险和性能开销 | `apps/user-web/index.html` | 移除 Play CDN 脚本；如果 Tailwind 确实需要，走 PostCSS 构建管线（`package.json` 已有 `tailwindcss` + `autoprefixer` + `postcss`），不需要运行时 CDN | 0.5 天 |
| P0-4 | user-web `index.html` 写 `lang="en"`，产品默认语言是中文 | `apps/user-web/index.html` | 改为 `lang="zh-CN"`，与 admin-web 对齐 | 5 分钟 |
| P0-5 | `theme/naive-overrides.ts`（admin-web）是死代码，46 行硬编码 hex | `apps/admin-web/src/theme/` | 删除（已无引用）；如果未来要恢复，走 `theme/naive.ts` 的 token 读取模式 | 5 分钟 |

### P1（提升一致性 / 可维护性）

| # | 具体问题 | 影响范围 | 建议方案 | 预估工作量 |
|---|---|---|---|---|
| P1-1 | user-web `windows-dark/` 19 个 CSS 文件（~2000 行）全是硬编码 hex，不走 token 体系 | `apps/user-web/src/styles/windows-dark/` | 逐步迁移到 `var(--mg-*)` token；短期加注释标记"待迁移"；长期考虑把 Windows/Electron 特定样式拆到独立 CSS 文件，只在 `data-platform="windows"` 时加载 | 3-5 天 |
| P1-2 | user-web 同时有 `data-theme="dark"` 和 `html.theme-dark` 两套暗色标记 | `apps/user-web/src/App.vue` | 统一为 `html.theme-dark`；`data-theme` 只用于 `prefersColorScheme` 的初始判断，不再驱动 CSS | 1 天 |
| P1-3 | `webSharedMessages.ts` 在两个项目各维护一份，容易漂移 | 两个项目 | 抽到 `packages/shared-i18n`，两边 import；或者用 monorepo 的 TypeScript path alias 共享 | 0.5-1 天 |
| P1-4 | PlazaPage 的 i18n key 用中文字面量，不在 `messages.ts` 里，英文用户看到中文 | `apps/user-web/src/plaza/PlazaPage.vue` | 把 `t('模板广场')` 等字面量 key 注册到 `messages.ts`，提供 `en` 翻译 | 0.5 天 |
| P1-5 | admin-web `BasicLayout.vue` 里 `.brand-mark` 硬编码 `color: #fff`，不走 token | `apps/admin-web/src/layouts/BasicLayout.vue` | 改为 `color: var(--mg-text-inverse)`（tokens.css 里已有 `--mg-text-inverse: #ffffff`） | 10 分钟 |
| P1-6 | 两个项目的 `index.html` 都内联了相同的 `@font-face` 定义（Manrope + JetBrains Mono） | 两个项目 | 抽到 `packages/fonts/` 或共享 CSS 文件；或者用 `@font-face` 的 `unicode-range` 优化子集化 | 0.5 天 |

### P2（锦上添花 / 长期方向）

| # | 具体问题 | 影响范围 | 建议方案 | 预估工作量 |
|---|---|---|---|---|
| P2-1 | user-web `style.css` 里 Tailwind legacy 兼容层（`html.theme-dark .bg-white` 等 20+ 条规则）长期维护成本高 | `apps/user-web/src/style.css` | 逐步把 68 个文件里的 Tailwind 颜色类替换为 `var(--mg-*)` 或语义化 class；完成后删除兼容层 | 3-5 天 |
| P2-2 | admin-web `theme/naive.ts` 的 `FALLBACK` 对象硬编码了与 `tokens.css` 相同的值，双份维护 | `apps/admin-web/src/theme/naive.ts` | 用 Vite 构建时注入（`define` 或 `vite-plugin`）把 token 值编译进 `FALLBACK`，或者运行时读 `getComputedStyle` | 1 天 |
| P2-3 | user-web `App.vue` 里的 `prefers-reduced-motion` 检查是 JS 层的（`matchMedia`），但 `style.css` 里也有 CSS 层的 `@media (prefers-reduced-motion: reduce)` | `apps/user-web/src/App.vue` + `style.css` | 统一走 CSS 层；JS 层只在需要控制 `loadingBar` 动画时用 | 0.5 天 |
| P2-4 | 两个项目没有统一的设计系统文档（Design System Spec） | 整个 monorepo | 建议创建 `docs/design-system.md`，包含：token 命名规范、暗色模式切换协议、组件共享规则（哪些该放 `packages/shared-ui`）、i18n 键注册流程、Tailwind 使用边界 | 1 天（文档）+ 持续维护 |
| P2-5 | admin-web 的 `verify-layout.mjs` 用 CDP 验证布局，但 user-web 没有对应的布局验证 | `apps/admin-web/scripts/` | 把 `verify-layout.mjs` 扩展到 user-web，或者抽到 `scripts/` 共享 | 1-2 天 |
| P2-6 | user-web 的 `theme/naive.ts` 有 `Switch` 组件覆盖，admin-web 没有；admin-web 有 `Scrollbar` 组件覆盖，user-web 没有 | 两个项目 | 对齐两个项目的 Naive UI 主题覆盖范围，避免同一组件在两个项目里表现不一致 | 0.5 天 |

---

## 五、无障碍（a11y）现状

| 检查项 | user-web | admin-web |
|---|---|---|
| `lang` 属性 | `lang="en"` ⚠️ | `lang="zh-CN"` ✅ |
| 跳转链接（skip link） | ✅ `#main-content` | ✅ `#main-content` |
| `prefers-reduced-motion` | ✅ CSS + JS 双通道 | ✅ CSS 层 |
| `:focus-visible` | ✅ `base.css` 有 2px 品牌色 outline | ✅ 同 |
| 颜色对比度 | 主要靠 token，`--mg-text-3`（#8592a8）在白底上 ~4.5:1，刚好达标；`--mg-text-2`（#5f6f82）在白底上 ~5.3:1 ✅ | 同 |
| 双通道编码 | ✅ admin-web Dashboard 的状态徽章用"圆点 + 文字"不只靠颜色 | 部分 |
| `aria-hidden` | ✅ 装饰性 SVG 有 | ✅ |
| 键盘导航 | ✅ admin-web 侧栏 NMenu 支持 | ✅ |

**主要问题**：user-web 的 `lang="en"` 是 P0 级修复（5 分钟）。

---

## 六、交互设计现状

| 检查项 | user-web | admin-web |
|---|---|---|
| 加载态 | `App.vue` 有全局 Loading 条（`--mg-brand` 进度条）；PlazaPage 只有"加载中…"文字，无骨架屏 | `DashboardPage` 有 `n-spin` 包裹；列表页有 `n-skeleton` |
| 错误态 | `App.vue` 有 `ToastHost`；API 错误走全局 toast | `n-message` / `n-notification` 走 Naive UI |
| 空态 | `EmptyState.vue` 组件，有图标 + 标题 + 描述 + 可选操作按钮 | 同（副本） |
| 成功态 | 走 toast | 走 `n-message` |
| 骨架屏 | 无专用骨架屏组件 | 有 `n-skeleton` |
| 乐观更新 | `App.vue` 有 `pending` 状态管理 | 无 |

**建议**：user-web 的 PlazaPage 应该加骨架屏；两个项目都应该有统一的 `LoadingState` / `ErrorState` / `EmptyState` 三件套（`EmptyState` 已有，缺前两个）。

---

## 七、是否需要统一设计系统规范文档？

**建议：是，应该创建。** 理由：

1. 两个项目已经共享 `tokens.css` + `base.css`，但缺乏一份**规范文档**说明"什么该走 token、什么可以硬编码、Tailwind 的使用边界、组件共享规则"。
2. `windows-dark/` 的 19 个文件、`style.css` 的 Tailwind 兼容层、`theme/naive.ts` 的 `FALLBACK` 对象，都是"没人写规范、每个人自己判断"的产物。
3. 4 个字节级副本组件 + `webSharedMessages.ts` 双份维护，说明缺乏"什么该共享、怎么共享"的决策流程。

**建议文档结构**（`docs/design-system.md`）：
- Token 命名规范（`--mg-*` 前缀、语义化命名、暗色模式覆盖规则）
- 暗色模式切换协议（`theme-dark` class 是唯一的切换入口；`data-theme` 只用于初始判断）
- 组件共享规则（哪些组件放 `packages/shared-ui`，哪些各自维护）
- i18n 键注册流程（所有用户可见文案必须注册到 `messages.ts`，中文字面量 key 要提供 en 翻译）
- Tailwind 使用边界（user-web 的 Tailwind 类必须走 PostCSS 构建，禁止 Play CDN；新代码优先用语义化 class）
- Naive UI 主题覆盖规则（走 `theme/naive.ts` token 读取，禁止 `FALLBACK` 硬编码）
- 布局验证（`verify-layout.mjs` 的 CDP 验证流程）

---

## 八、工作量汇总

| 优先级 | 条目数 | 总预估工作量 |
|---|---|---|
| P0 | 5 条 | ~4-5 天 |
| P1 | 6 条 | ~8-13 天 |
| P2 | 6 条 | ~8-12 天 |
| 文档 | 1 份 | ~1 天 + 持续维护 |

**建议执行顺序**：
1. **立即**（P0-4、P0-5）：`lang="en"` → `lang="zh-CN"`（5 分钟）；删除 `naive-overrides.ts`（5 分钟）
2. **本周**（P0-1、P0-3）：拆 `App.vue`（2-3 天）；移除 Tailwind Play CDN（0.5 天）
3. **下周**（P0-2、P1-3）：抽共享组件包（1-2 天）；统一 `webSharedMessages`（0.5-1 天）
4. **持续**（P1-1、P2-1）：迁移 `windows-dark/` 和 Tailwind 兼容层到 token 体系（3-5 天/项）
5. **并行**：创建 `docs/design-system.md`（1 天），作为后续所有改动的验收标准
