# MOGO 设计规范系统

> 唯一权威文档。新增页面、改造旧页面、评审 UI 时以本文为准。
> 配套可执行检查：`node scripts/check_design_tokens.mjs`（加 `--strict` 供 CI 使用）。

## 1. 这套系统解决什么问题

平台有两个前端 SPA，历史上各自演进，累积了三类系统性偏差：

| 问题 | 表现 | 根因 |
| --- | --- | --- |
| 布局失效 | 门户上架 / 门户审批页无内边距、无间距，内容贴边 | `admin-web` **未安装 Tailwind**，但模板里写了 `p-4 space-y-4 text-gray-400`，这些类完全不生效 |
| 深色主题失效 | 深色下出现白底黑字卡片、灰字不可读 | 每个页面各自硬编码十六进制色值，深色只在少数页面手写了 `html.dark` 覆盖 |
| 风格割裂 | 资产评级页自写 `h2` 标题 + 四色分布块；其他页用 `PageIntro` | 缺少统一的页面骨架与令牌层，页面各自造轮子 |

本规范用三层结构收敛：**令牌（tokens）→ 语义类（base）→ 组件（naive-ui 桥接）**。
页面只允许消费令牌与语义类，不再自己定义颜色。

## 2. 文件结构

```
apps/admin-web/src/
  styles/tokens.css      设计令牌：浅 / 深两套语义变量（唯一色值来源）
  styles/base.css        组件层：页面骨架、卡片、工具栏、文本层级、语义徽章
  styles.css             入口：@import tokens + base，仅保留 app-shell
  theme/naive.ts         naive-ui 主题桥接：运行时读取令牌 → 实际色值（见 §4.4）
  components/PageIntro.vue  页面头部（单行说明 + 操作区；标题由布局顶部头部统一渲染）

apps/user-web/src/
  styles/tokens.css      与 admin-web 同源（改一侧必须同步另一侧）
  styles/base.css        同源，保留 user-web 的布局差异
  style.css              tailwind 指令 + 「遗留兼容层」（深色下把 tailwind 颜色类映射到令牌）
  theme/naive.ts         同源，含 user-web 特有的 Switch / Input 配置
```

> 两个 SPA 独立构建，没有共享包。令牌文件以「同源复制」方式共享，**修改任一侧必须同步另一侧**，这是当前约束下成本最低的做法。

## 3. 令牌体系

命名规则：`--mg-<类别>-<语义>[-<变体>]`。前缀 `mg` 避免与 naive-ui（`--n-*`）和 Tailwind 冲突。

### 3.1 分层

| 层 | 用途 | 是否允许业务代码引用 |
| --- | --- | --- |
| L1 palette `--mg-palette-*` | 原始色阶 | **禁止**，仅 tokens.css 内部使用 |
| L2 semantic `--mg-bg-*` `--mg-text-*` `--mg-border-*` `--mg-brand-*` `--mg-{success,warning,danger,info,neutral}-*` | 语义色 | 允许，页面唯一可用层 |
| L3 component `--mg-radius-*` `--mg-space-*` `--mg-font-*` `--mg-shadow-*` | 形状 / 间距 / 字体 / 阴影 | 允许 |

### 3.2 核心语义变量

| 变量 | 用途 |
| --- | --- |
| `--mg-bg-app` | 页面底色 |
| `--mg-bg-surface` | 卡片 / 弹层 / 表格表面 |
| `--mg-bg-surface-hover` | 表面 hover |
| `--mg-bg-subtle` | 浅色分区块、表头 |
| `--mg-bg-inset` | 内嵌区域（代码块、只读块） |
| `--mg-text-1 / -2 / -3` | 主文本 / 次要文本 / 说明与占位（`text-3` 浅色 `#626d82`、深色 `#7c879b`，四种中性表面均 ≥4.6:1） |
| `--mg-text-4` | 低对比装饰色（浅色 `#8a94a8`、深色 `#687489`），**仅限 ≥18px 大字或非文本装饰**，不得用于正文、说明与占位符 |
| `--mg-text-disabled` | 禁用态文本 |
| `--mg-border` / `--mg-border-strong` / `--mg-divider` | 常规边框 / 强调边框 / 分隔线 |
| `--mg-brand` / `-hover` / `-pressed` | 品牌主色（浅色 `#366AFF`，深色提亮为 `#6B93FF`） |
| `--mg-brand-soft` / `-soft-border` / `-brand-text` | 品牌浅底、浅底描边、浅底上的文字 |
| `--mg-{success,warning,danger,info,neutral}-{text,bg,border}` | 状态三元组，成对使用 |
| `--mg-level-l1..l4-{bg,text}` | 资产评级 L1–L4（L4 为最高级） |
| `--mg-radius-xs..xl` / `--mg-radius-pill` | 圆角阶梯（4 / 6 / 10 / 14 / 18 / 999） |
| `--mg-space-1..10` | 间距阶梯（4px 基准） |
| `--mg-font-size-xs..3xl` | 字号阶梯（12 / 13 / 14 / 16 / 20 / 26 / 30） |

### 3.3 使用示例

```css
/* 正确 */
.my-panel {
  background: var(--mg-bg-surface);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-lg);
  padding: var(--mg-space-4);
  color: var(--mg-text-1);
}

/* 错误：硬编码色值，深色主题下必然失效 */
.my-panel {
  background: #fff;
  border: 1px solid #e6ebf5;
  color: #101c3d;
}
```

## 4. 主题机制

### 4.1 模式

三档：`light` / `dark` / `system`（跟随系统）。持久化键：

- admin-web：`localStorage['askai-admin-theme']`
- user-web：`localStorage['askai.theme-mode']`

### 4.2 切换入口

- **admin-web**：顶栏右侧月亮 / 太阳图标下拉（浅色 / 深色 / 跟随系统）。逻辑在 `composables/theme.ts`，图标在 `layouts/BasicLayout.vue`。
- **user-web**：个人设置面板内的主题分段控件（已有）。

### 4.3 生效机制

```
用户切换 → <html> 加/去 class → tokens.css 的语义变量重定义 → 所有 var(--mg-*) 自动跟随
                                ↘ naive-ui 的 overrides 必须重建（见下方 4.4）
```

- admin-web 使用 `html.dark`（同时写 `data-theme`）
- user-web 使用 `html.theme-dark`
- `tokens.css` 的深色段同时命中 `html.dark, html.theme-dark`，两个 app 共用一套取值

**关键约定：组件里不需要写 `html.dark` 覆盖块。** 如果发现某处深色不对，说明它绕过了令牌，应改令牌而不是加覆盖。

### 4.4 naive-ui 的 overrides 必须是实际色值（重要）

**不能**把 `themeOverrides` 的值写成 `var(--mg-*)`。naive-ui 内部用 `seemly` 在 JS 里解析颜色做运算（计算 hover 色、透明叠加），遇到 CSS 变量会直接抛：

```
[seemly/rgba]: Invalid color value var(--mg-brand).
```

正确做法（`theme/naive.ts`）：

1. `createNaiveThemeOverrides()` 在**运行时**用 `getComputedStyle` 读令牌，返回实际色值
2. `readToken()` 必须**递归展开 `var()` 别名**——语义层是 `--mg-brand: var(--mg-palette-blue-500)` 这种间接引用，而 `getComputedStyle` 对自定义属性返回**未解析的字面值**，不会像普通属性那样自动替换
3. 主题切换时**重建 overrides 对象**（`composables/theme.ts` / `App.vue` 的 `applyThemeMode`），且必须在 `<html>` 的 class 切换**之后**读，否则拿到旧主题的值
4. `theme/naive.ts` 里保留一份浅色 `FALLBACK` 表：ESM 的 import 提升可能让主题模块早于 `styles.css` 执行，此时读不到令牌，先用兜底值，下一帧再校准

```ts
// theme/naive.ts 的核心逻辑
export function readToken(name: string, depth = 0): string {
  if (typeof document === 'undefined' || depth > 6) return FALLBACK[name] ?? '#000000';
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  if (!value) return FALLBACK[name] ?? '#000000';
  const alias = /^var\(\s*(--mg-[\w-]+)\s*\)$/.exec(value);   // ← 必须递归
  if (alias) return readToken(alias[1], depth + 1);
  return value;
}
```

自定义 CSS（`base.css`、组件 scoped 样式）不受此限制，可以正常用 `var(--mg-*)`。

## 5. 页面骨架

### 5.1 标准结构

```vue
<template>
  <div class="mg-page">
    <!-- 页面标题由布局顶部头部统一渲染（route.meta.title / header-title-teleport），
         页面内不要再写 h1/h2 标题块，也不要重复同一标题 -->
    <PageIntro :description="t('一句话说明这个页面能做什么')">
      <template #actions>
        <n-button secondary :loading="loading" @click="load">{{ t('刷新') }}</n-button>
        <n-button type="primary" @click="openCreate">{{ t('新建') }}</n-button>
      </template>
    </PageIntro>

    <n-card class="list-card shell-card" :bordered="false" size="large" :title="t('列表')">
      <!-- 内容 -->
    </n-card>
  </div>
</template>
```

 容器三选一；主内容卡统一 `size="large"`（内容区 padding 32px / 24px，带标题时由卡头提供上留白），`size="small"` 只允许用于网格 / 表格内的紧凑卡（如 `.mg-grid-card` 申领卡）：

| 类 | 场景 |
| --- | --- |
| `.mg-page` | 默认。居中、限宽 1440px、统一内边距 |
| `.mg-page--flush` | 需要撑满内容区高度（表格页、看板），不加限宽 |
| `.mg-page--narrow` | 表单 / 详情类窄版心（960px） |
 | `.mg-page--wide` | 叠加在 `.mg-page` / `.page-container` 上，去掉 1440px 限宽与居中，撑满内容区（列表 / 记录 / 授权类宽版页，与本体授权同宽） |

### 5.2 语义类清单

| 类 | 用途 |
| --- | --- |
| `.mg-page-head` / `.mg-page-head__text` / `.mg-page-desc` / `.mg-page-actions` | 页面头部一行说明 + 操作区（`PageIntro` 内部已用，手写时也走这套）。`.mg-page-title` 只用于没有顶部标题栏的页面（user-web 部分功能页） |
| `.mg-card` / `.mg-card__header` / `.mg-card__title` / `.mg-card__body` | 非 naive 场景的卡片表面 |
| `.mg-toolbar` / `.mg-toolbar__group` | 筛选 / 批量操作行 |
| `.mg-stat-grid` / `.mg-stat` / `.mg-stat__label` / `.mg-stat__value` / `.mg-stat__foot` | 指标卡 |
| `.mg-level-grid` / `.mg-level-cell` / `.mg-level-cell--l1..l4` | 资产评级分布 |
| `.mg-text-1` / `.mg-text-2` / `.mg-text-3` / `.mg-caption` / `.mg-mono` | 文本层级 |
| `.mg-badge` / `.mg-badge--{success,warning,danger,info}` | 非表格场景的语义标签 |

### 5.3 表格页范式

表格页统一：`PageIntro` → 筛选区（`NCard` + `NSpace` 或 `.mg-toolbar`）→ `NDataTable`。
表格内不要写 Tailwind 类（admin-web 未安装），次要说明文字用 `.mg-caption`。

页面头部规范：

- 页面标题只出现在布局顶部头部（admin-web 由 `BasicLayout` 按 `route.meta.title` 渲染），页面内不得再写同名 `h1/h2`。
- `PageIntro` 只承载一行说明（`.mg-page-desc`，单行省略 + `title` 提示）与 `#actions`，不再渲染标题与标签；`title` / `tags` 入参仅为兼容既有调用保留。
- 页面级说明与卡片标题不要重复表达同一件事；同一屏内同一标题只出现一次。

筛选 / 工具条的动作按钮统一在右侧（2026-11-26 全站对齐）：

- 结构：外层 `display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;`；左侧放筛选控件（`.filter-left` / `.toolbar-left` 等），右侧放动作按钮（`.filter-right` / `.toolbar-right` / `.filter-actions`，可加 `margin-left: auto` 兜底）。
- 参照范式：`apps/user-web/src/components/MyToolsPage.vue` 的 `.filter-toolbar` + `.filter-left` / `.filter-right`。
- 页面级操作（新建、刷新、批量）放 `PageIntro` 的 `#actions`；表格行级操作留在 action 列，不混进工具条。
- 窄屏（≤980px）允许 `flex-direction: column` 堆叠，但顺序仍是筛选在上、动作在下。
- 表单卡片的字段行同样适用：字段（下拉 / 输入）靠左，提交与刷新按钮靠右（如「新建规则」「上架资产」）。

## 6. 组件规范

### 6.1 组件库

**只用 naive-ui**。不引入第二套组件库；图标用内联 SVG 或 `@vicons`（user-web 已装）。

### 6.2 状态色映射

| 业务语义 | naive `type` | 令牌 |
| --- | --- | --- |
| 成功 / 已上架 / 已开通 | `success` | `--mg-success-*` |
| 进行中 / 待处理 | `info` | `--mg-info-*` |
| 警告 / 已回收 / 降级风险 | `warning` | `--mg-warning-*` |
| 失败 / 已拒绝 / 停用 | `error` | `--mg-danger-*` |
| 中性 / 未知 / 已下架 | `default` | `--mg-neutral-*` |

### 6.3 资产评级

L1 基础（灰）→ L2 蓝 → L3 橙 → L4 绿（最高级）。分布块用 `.mg-level-cell--l{1..4}`，
表格内标签用 `NTag` + 对应语义 `type`，不要自造颜色。

### 6.4 NSpin 打断父级 flex / grid 间距

`NSpin` 会把默认插槽内容包进自己的 `.n-spin-content`（`display: block`）。父级 `display: flex/grid` 的 `gap` 因此只作用于 `.n-spin-content` 这一个直接子元素，插槽里的多张卡片会**紧贴、间距为 0**。

修法：给 `n-spin` 加类名划清作用域，再穿透到它的内容层：

```css
/* 模板：<n-spin :show="loading" class="canary-spin"> */
.canary-spin :deep(.n-spin-content) {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
```

约定：

- `gap` 复用该页父容器已有的间距值（同一屏内保持一致），不要另造数值。
- 原本为补偿 0 间距而写的子元素 `margin-bottom`（如 `.notice { margin-bottom: 12px }`）要归零，否则会与 `gap` 叠加。
- 给 `n-spin` 加类名，不要直接写裸 `:deep(.n-spin-content)`：scoped 的 `:deep()` 会穿透进子组件内部的 `n-spin`，加类名才能限定在本组件。
- 不要为了补间距在插槽里再套一层自建 flex / grid 容器——多一层 DOM，且与新页面写法不一致。

参照实现：`apps/admin-web/src/views/skills/SkillCanaryConfigPage.vue`（`.canary-spin`）、`apps/user-web/src/components/CapabilityPreferencesPage.vue`（`.cp-spin`），以及既有的 `.table-spin`、`.document-list-spin`、`.skill-list-shell` 等同类写法。

### 6.5 列表页卡片与工具条

user-web 里「指标行 + 列表容器卡 + 网格卡片」这一范式（我的 Skills / 我的工具 / 我的记忆 / 我的插件 / 定时任务）统一按下面的口径，页面不要再各写一套表面样式。

| 元素 | 类名 | 统一取值 |
| --- | --- | --- |
| 页面根 | `.mg-page`（插件页 `.plugin-workspace`） | `padding` / `gap` = `var(--mg-space-4)`（16px） |
| 列表容器卡 | `.list-card.shell-card` | 表面由 `base.css` 的 `.shell-card` 提供：`--mg-radius-lg`（14px）+ `--mg-shadow-card`；页面只写 `flex: 1` / `min-height: 0` / `overflow: hidden` |
| 网格卡片 | `.mg-grid-card` | `--mg-radius-md`（10px）+ `--mg-shadow-sm`；`padding: 14px`、内部 `gap: 10px`、`min-height: 188px` |
| 指标卡 | `.metric-card` | `--mg-radius-md` + `--mg-shadow-xs`；label 12px / `--mg-text-2`，value 24px / 600 |
| 工具条 | `.filter-toolbar` | `justify-content: space-between; gap: 12px`，右侧 `.filter-right` 必须 `margin-left: auto` |
| 工具条分隔线 | `.list-filter-row` | `border-bottom: 1px solid var(--mg-divider)` |
| 卡片 hover | 各页卡片类 | `border-color: var(--mg-brand)` + `box-shadow: var(--mg-shadow-lg)` + `translateY(-2px)` |

`.shell-card` 在 admin-web 与 user-web 的 `base.css` 中都已定义，页面内的同名局部定义要删掉——scoped 选择器特异性更高，留着会盖掉全局口径（曾出现「列表卡圆角 8px / 14px 混用、阴影写死 rgba」的漂移）。

卡片里的 `rgba()` 阴影一律换成 `--mg-shadow-*` 令牌；输入框 8px、按钮 10px 的圆角是主题层（`theme/naive.ts` 的 `borderRadiusSmall` / `borderRadius`）既有分级，页面不要逐页覆盖。

参照实现：`apps/user-web/src/components/MySkillsPage.vue`、`apps/user-web/src/components/plugins/PluginCatalog.vue`（2026-11-27 统一）。

### 6.6 阴影语义档（页面只准引用档名）

`tokens.css` 的强度刻度（`--mg-shadow-xs/sm/md/lg`、`--mg-shadow-card`）只作为语义档的实现基座。**页面 / 组件的业务样式一律引用语义档**；`base.css` 的表面层类（`.mg-card` / `.shell-card` / `.mg-grid-card` / `.metric-card`）是令牌封装，各自继续用强度档，页面不要再引用强度档。两条硬约束：

1. 不得再拼 `0 Npx Mpx rgba(...)` 数值阴影。
2. 不得把强度 token 塞进多值阴影里，例如 `0 6px 20px var(--mg-shadow-sm)`——`--mg-shadow-*` 本身已是完整阴影值，这样写整条 `box-shadow` 非法，浏览器静默丢弃，阴影从来没有渲染过。

| 语义档 | 用途 |
| --- | --- |
| `--mg-shadow-raised` | 静态卡片 / 工具条 / tab 激活等轻微浮起 |
| `--mg-shadow-raised-hover` | 卡片 hover / 选中抬升（配 `translateY(-2px)`） |
| `--mg-shadow-panel` | 页内面板 / 分区容器（技能配置三栏等） |
| `--mg-shadow-floating` | 下拉 / 气泡 / picker 浮层 |
| `--mg-shadow-dialog` | 模态框 / 抽屉 / 居中大容器（`--mg-shadow-elevated` 为别名） |
| `--mg-shadow-hero` | 登录 / 引导整页大面板 |
| `--mg-shadow-sticky-up` / `--mg-shadow-sticky-down` | 吸底 / 吸顶工具条投影 |
| `--mg-shadow-sticky-right` | 横向滚动 sticky 首列 |
| `--mg-shadow-panel-left` | 右侧停靠面板左投影 |
| `--mg-shadow-inset-highlight` | 深色面顶部 1px 高光 |
| `--mg-shadow-brand-glow` | 条目 / 卡片 hover 与选中态的品牌色光晕 |
| `--mg-shadow-brand-glow-lg` | 浮层 / 焦点大卡的品牌色光晕（更强） |

深色主题在 `html.dark`（user-web 为 `html.theme-dark`）里对同名档位重定义，页面不写分支。

**品牌色光晕档的深色例外**：`--mg-shadow-brand-glow` / `--mg-shadow-brand-glow-lg` 的颜色取自 `--mg-brand-soft`（深色主题已重定义该变量），档位本身不再写深色覆写——这是第 7 节「新增令牌只写浅色、不写深色取值」的唯一允许例外。

**明确不进阴影档的四类**：

1. `0 0 0 Npx <色>` 形式的 focus ring / 描边——属边框语义，继续用 `outline` / `border`。
2. 与状态色绑定的投影（如重试按钮 hover 的 `rgba(217, 45, 58, .14)`）——色相随状态走，不塞中性档。
3. 投影 + 描边叠加时写成两段各自引用：`box-shadow: var(--mg-shadow-raised), inset 0 0 0 1px <ring>`。
4. 由组件局部域变量驱动的投影（如桌面导航头像的 `--desktop-nav-avatar-shadow`）——变量在组件内定义、全局令牌层引用不到，允许留在组件内。

2026-11-27 收敛：admin-web 17 处非法叠加 + 37 处写死数值、user-web 12 处非法叠加 + 52 处写死数值已全部改为语义档单值引用。同日二次收敛：两前端 21 处「品牌色光晕」硬编码（`0 8px 20px var(--mg-brand-soft)` 一类，几何值写死、只把颜色换成令牌）归入 `brand-glow` 两档，`PresentationEditor` 画布抬升归入 `dialog`。

## 7. 禁止事项

1. 页面 / 组件样式里写十六进制色值、`rgb()`、`rgba()`（透明度微调用 `color-mix()` + 令牌）。
2. 在 admin-web 里使用 Tailwind 工具类（未安装，类名不生效）。
3. 页面内自写 `h1/h2` 标题块代替 `PageIntro`。
4. 用 `html.dark { ... }` 逐条覆盖组件颜色（应改令牌）。
5. 在 `.vue` 里内联 `style="color: #xxx"`。
6. 新增令牌只写浅色、不写深色取值。
7. 正文 / 说明 / 占位符一律用 `--mg-text-3`，不得降级用 `--mg-text-4`（后者对比度不足以承载正文）。

## 8. 巡检与 CI

```bash
node scripts/check_design_tokens.mjs           # 报告（退出码恒为 0）
node scripts/check_design_tokens.mjs --strict  # 有 error 时退出 1
node scripts/check_design_tokens.mjs --json    # 机器可读
```

规则：

| 规则 | 级别 | 含义 |
| --- | --- | --- |
| R1 | error | admin-web 出现 Tailwind 工具类（不生效） |
| R2 | error | style 段有硬编码色值，且无深色覆盖、未引用令牌（深色下必然出错） |
| R3 | warn | style 段有硬编码色值（浅色可用，无法跟随主题） |
| R4 | warn | 页面自写标题块 |
| R5 | error | `var(--mg-*)` 引用了未定义的令牌（拼错会静默失效，必须拦） |

文件内含 `/* design-token-ignore: 原因 */` 时整文件跳过（仅用于品牌渐变等刻意保留的视觉，见 §9.3）。

前端改动提交前先跑一遍，`error` 项不得新增。

## 9. 改造现状与迁移清单

### 9.1 已统一

**第一批（设计规范落地）**

| 页面 | 处理 |
| --- | --- |
| 资产中心 `views/AssetsPage.vue` | 13 处无效 Tailwind 类（布局完全塌陷）→ 语义类 + scoped 令牌样式 |
| 资产评级 `trust-ratings/TrustRatingPage.vue` | 自写标题块 → `PageIntro`；四色分布块 → `.mg-level-*`；33 处硬编码色 → 令牌；容器 → `.mg-page--flush` |
| 门户上架 `portal/PortalListingPage.vue` | 无效 Tailwind（`p-4 space-y-4` 等）→ `.mg-page` / `.mg-caption` |
| 门户审批 `portal/PortalApprovalPage.vue` | 同上，含弹层与表格内联类 |
| 门户目录 `components/portal/PortalCatalog.vue` | 硬编码色 + 手写 `.theme-dark` 覆盖 → 令牌；标题块 → `.mg-page-head` |
| 我的申领 `components/portal/MyRequests.vue` | 次要文本 → `.mg-caption`，间距令牌化 |
| 资产详情 `components/portal/PortalDetail.vue` | 硬编码色 → 令牌，文本层级统一 |
| 应用外壳 `layouts/BasicLayout.vue` | 删除 12 段重复的 `html.dark` 覆盖，全部走令牌；顶栏新增主题切换入口 |
| 页面头部 `components/PageIntro.vue` | 升级为规范头部（支持 `#actions` 插槽），11 个页面自动受益 |

**第二批（admin-web 深色主题全量收口）**

按 §9.2 清单逐页替换，共 57 个文件、约 500 处硬编码色值改为令牌：

| 范围 | 页面 / 组件 |
| --- | --- |
| 仪表盘与分析 | `dashboard/DashboardPage.vue`、`analytics/AnalyticsPage.vue` |
| 知识库 | `knowledge/KnowledgeDocumentsPage.vue`、`knowledge/KnowledgeDocumentPreviewPage.vue` |
| 模型 | `models/ModelsPage.vue`、`models/ImageModelRuntimeFields.vue` |
| 技能 | `skills/SkillsPage.vue`、`skills/SkillConfigPage.vue`（216 处，全站最多）、`skills/SkillCanaryConfigPage.vue`、`skills/SkillPackageDetails.vue`、`skills/SkillPublishDialog.vue`、`skills/SkillVersionHistory.vue`、`skills/SkillZipInstaller.vue`、`skills/OrganizationSkillFeedback.vue` |
| 首装流程 | `components/setup/*`（8 个步骤组件） |
| 工具 | `tools/ToolsPage.vue`、`tools/ToolEditPage.vue` |
| 组织与权限 | `organizations/*`、`position-roles/*`、`ontologies/*` |
| 平台与审计 | `platform/TenantsPage.vue`、`platform/SystemHealthPage.vue`、`system-audit/*` |
| 设置与个人 | `settings/ExternalSearchSettingsPage.vue`、`profile/ProfilePage.vue`、`components/settings/*` |
| 通用组件 | `TokenInput`、`ContinuousPdfPreview`、`NativeDocumentPreview`、`FileIcon`、`PythonCodeEditor`、`SearchProviderGuide`、`EmployeeCredentialsFields`、`TenantCreateForm` |
| 登录 / 邀请 | `auth/LoginPage.vue`、`auth/InviteAcceptPage.vue`（品牌渐变刻意保留，见下方豁免说明） |

同时清掉 **35 条冗余 `html.dark` 覆盖块**（`ExternalSearchSettingsPage` 21 条、`ProfilePage` 9 条、`KnowledgeDocumentPreviewPage` 2 条、`PresentationSettingsPanel` 2 条、`ImageModelRuntimeFields` 1 条），这些块在令牌化后已与基础规则重复。

新增装饰色令牌 `--mg-accent-violet-*` / `--mg-accent-teal-*`：紫色、青色标签在 4 个页面重复出现，集中到令牌层后深色下自动提亮，不再各页硬编码。

### 9.2 待迁移（按优先级）

**巡检已全站清零：error 0 / warn 0。**

第三批（user-web 深色收口）已完成：83 个文件、约 700 处硬编码色值改为令牌，同时扩展了 Tailwind 颜色类兼容层（85 种 / 843 处 100% 覆盖）。

| 范围 | 说明 |
| --- | --- |
| 技能与工具 | `MySkillConfigPage`（221 处，全站最多）、`MyToolsPage`、`MySkillsPage`、`SkillConfigPage`、`SkillsPage`、`components/skills/*`（11 个） |
| 代码工作区 | `components/code/*`（含 UnifiedDiffView / WorkspaceChanges / GitCommitDialog 等 18 个） |
| 浏览器与桌面 | `components/browser/*`（6 个）、`components/desktop/*` |
| 知识库 | `components/knowledge/*`（9 个） |
| 执行与编排 | `features/execution-v3/*`（5 个）、`components/orchestration/*`、`components/execution/*` |
| 其他 | `ChatWindow`、`PresentationEditor`、`ScheduledTaskPage`、`ShortcutPreferencesPanel`、`ResearchPage`、`App.vue` |

**Tailwind 颜色类兼容层**（`apps/user-web/src/style.css`）：user-web 的颜色主要来自 Tailwind 类（843 处），逐个改 template 风险高，因此在深色主题下把 `text-*/bg-*/border-*/ring-*/divide-*` 的 85 种颜色类统一映射到令牌。分组规则：

- 浅底 `50/100/200` → `--mg-bg-subtle` / `--mg-bg-inset` / `--mg-border`
- 深字 `800/900/950` → `--mg-text-1`，`600/700` → `--mg-text-2`，`300/400/500` → `--mg-text-3`
- 语义色（blue/red/amber/green/indigo…）→ 对应状态令牌

### 9.3 刻意保留的例外

品牌渐变（登录页深蓝渐变、邀请页品牌蓝渐变）**不随主题变化**，这是产品视觉决策。这类文件在 `<style>` 顶部加豁免注释：

```css
/* design-token-ignore: 品牌渐变是刻意保留的视觉，不随主题变化 */
```

巡检遇到该注释会跳过整个文件。**不要用它来掩盖普通的硬编码色值。**

### 9.4 已知限制

1. **user-web 保留了 `:global(html.theme-dark)` 覆盖块**。这些块内部的值已令牌化，与基础规则重复，属于冗余但无害的双保险。保留原因：`components/code/*`、`components/browser/*` 等大量使用**单行压缩 CSS**，一次性删除覆盖的风险高于收益。后续若重排这些文件，可同步删除。
2. **压缩 CSS 的批量替换需注意**：单行压缩样式里最后一条声明常无分号结尾，按 `prop: value;` 匹配会漏掉它。转换脚本必须允许声明末尾无分号，否则会出现「覆盖被删、基础规则没令牌化」的回归。
3. **代码高亮色板、图表系列色、8 位带 alpha 的 hex 不参与令牌化**。这些是独立的配色系统（语法高亮需要区分 10+ 种 token 颜色），强行映射到语义令牌会丢失区分度，保持原值。

## 10. 相关文件

- 令牌：`apps/admin-web/src/styles/tokens.css`、`apps/user-web/src/styles/tokens.css`
- 语义类：`apps/{admin,user}-web/src/styles/base.css`
- 主题桥接：`apps/{admin,user}-web/src/theme/naive.ts`
- 巡检脚本：`scripts/check_design_tokens.mjs`
- 前端 SFC 编译校验：`node scripts/check_sfc.mjs [files...]`
