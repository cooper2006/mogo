# MOVO 前端样式统一设计提案 v1.0

> 生成日期：2026-11-19  
> 范围：admin-web + user-web（两个 SPA 各自独立构建，token 同源）  
> 设计原则：**最小改动、保留交互、dark-mode 优先**

---

## 一、现状诊断

### Token 体系评估
| 层级 | 数量 | 质量 | 说明 |
|------|------|------|------|
| L1 Palette | 22 色阶（blue/slate/navy 三族） | ✅ 完善 | 覆盖全 |
| L2 Semantic | ~50 语义变量 | ✅ 完善 | 表面/文本/边框/品牌/状态/装饰 |
| L3 Component | 阴影 6 级 / 圆角 7 级 / 间距 9 级 / 字体 / 动效 | ✅ 完善 | dark mode 全覆盖 |

**结论**：Token 体系本身已完备，**不需要新增设计系统**。问题是业务代码绕过 token 直接用十六进制/rgba。

### 硬编码问题分布

| 类型 | 数量 | 影响文件数 | 严重程度 |
|------|------|-----------|---------|
| box-shadow 硬编码 | ~22 处 | ~12 文件 | 🔴 P0 — 暗色主题失效 |
| PlazaPage 全页硬编码 | ~15 处 | 1 文件 | 🔴 P0 — dark mode 完全不可读 |
| 颜色值硬编码（状态/品牌） | ~10 处 | ~6 文件 | 🟡 P1 |
| border-radius 非标值 | ~8 处 | ~5 文件 | 🟢 P2 |
| padding/gap 非 spacing token | ~12 处 | ~8 文件 | 🟢 P2 |

---

## 二、设计目标

**一句话目标**：让所有页面在 light/dark 双主题下视觉一致，无需为暗色写任何覆盖规则。

### 验收标准
1. 0 处业务代码使用 `rgba(16, 38, 84,...)` 等硬编码 shadow
2. 0 处业务代码使用 `#hex` 色值表示 token 已有语义含义的颜色
3. 所有卡片/面板的容器 class 统一引用 `.mg-grid-card` 或 base.css 定义
4. 圆角、间距全部走 token（`--mg-radius-*` / `--mg-space-*`）
5. 两侧（admin/user）同类组件视觉一致

---

## 三、修复方案

### Phase 1: Token 补全（新增 4 个 token）

当前 tokens 缺少两个语义场景：

```css
/* 需要补充 */
--mg-shadow-focus-ring: 0 0 0 3px rgba(var(--mg-brand), 0.1); /* 聚焦环（ExternalSearchSettings 当前硬编码蓝色） */
--mg-shadow-elevated: 0 24px 70px rgba(var(--mg-navy-800), 0.12); /* SetupPage 大卡片投影 */
--mg-text-muted: #888; /* PlazaPage 标题副文案，接近 --mg-text-3 */
--mg-border-input: #ddd; /* PlazaPage filter button border */
```

**实际建议**：不新增 token，改为**直接映射**到已有 token：
- `#1677ff` → `var(--mg-brand)`
- `#ddd` / `#eee` → `var(--mg-border)` / `var(--mg-border-subtle)`
- `#888` → `var(--mg-text-3)`
- `rgba(53, 104, 232, .1)` → `var(--mg-brand-soft)`

### Phase 2: P0 修复（shadow 硬编码）

| 文件 | 当前值 | 替换为 | 说明 |
|------|--------|--------|------|
| `tools/ToolEditPageStyles1.css:16` | `0 6px 20px rgba(16,38,84,0.05)` | `var(--mg-shadow-md)` | 工具卡片 |
| `tools/ToolsPage.vue:338` | 同上 | `var(--mg-shadow-md)` | 同上 |
| `models/ModelsPage.vue:1002` | 同上 | `var(--mg-shadow-md)` | 模型卡片 |
| `employees/EmployeeManagePage.vue` | 已有 mg-grid-card（✅ 已修） | - | - |
| `settings/KnowledgeSourceSettingsPanel.vue:230` | `0 4px 18px rgba(31,45,78,.04)` | `var(--mg-shadow-sm)` | 来源卡 |
| `setup/SetupProgressSteps.vue:44` | `0 12px 36px rgba(27,55,116,.08)` | `var(--mg-shadow-lg)` | 进度步骤 |
| `setup/SetupOptionalModelsStep.vue:124` | `0 8px 24px rgba(53,104,232,.08)` | `var(--mg-brand-soft)` + 透明层 | 模型卡 selected |
| `organizations/TrafficAllocationsPage.vue:717,768` | `0 4px 12px rgba(29,54,110,0.04)` | `var(--mg-shadow-sm)` | 流量分配卡 |
| `settings/ExternalSearchSettingsPage.vue:1297` | `0 1px 3px rgba(15,23,42,.08)` | `var(--mg-shadow-xs)` | 搜索设置 |
| `auth/SetupPage.vue:157,163` | `0 18px 48px rgba(35,73,160,.2)` + `0 24px 70px rgba(27,55,116,.12)` | `var(--mg-shadow-lg)` + `var(--mg-shadow-card-glow)` | 初始化流程 |
| `platform/TenantsPage.vue:629` | `0 18px 48px rgba(27,55,116,0.08)` | `var(--mg-shadow-lg)` | 租户列表 |
| `views/models/ModelsPage.vue:1173` | `0 10px 28px rgba(33,58,126,0.1)` | `var(--mg-shadow-md)` | 模型详情 |
| `components/NativeDocumentPreview.vue:400` | `inset 0 0 0 1px rgba(245,158,11,0.5)` | `inset 0 0 0 1px var(--mg-warning-border)` | PDF 警告框 |
| `components/ContinuousPdfPreview.vue:253` | `0 2px 10px rgba(31,42,68,.12)` | `var(--mg-shadow-sm)` | PDF 页面投影 |
| `components/settings/ShortcutSettingsPanel.vue:561` | `0 4px 12px rgba(30,55,90,.05)` | `var(--mg-shadow-sm)` | 快捷键面板 sticky header |
| `components/setup/SetupSearchStep.vue:125` | `0 6px 18px rgba(53,104,232,.1)` | `var(--mg-shadow-sm)` + brand tint | 搜索配置 |
| `components/workflow/KnowledgeDocumentSourceConfig.vue:78` | `border-color: #6d94f5; background: #f4f7ff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)` | 知识源配置 selected |
| `components/workflow/ReviewCheckNodeConfig.vue:147` | `border-color: #5d82e8; background: #f3f6ff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)` | 审批节点选项 |
| `components/models/ModelGroupCard.vue:36` | `0 4px 12px rgba(35,75,150,.06)` | `var(--mg-shadow-sm)` | 模型组卡 |

**涉及文件**：~12 文件，~22 处替换

### Phase 3: P0 修复（PlazaPage 全页重写）

把 `apps/user-web/src/plaza/PlazaPage.vue` 的 `<style scoped>` 全部换成 token 引用：

```css
.plaza-page { max-width: 1080px; margin: 0 auto; padding: var(--mg-space-8) var(--mg-space-6); }
.plaza-header h1 { font-size: var(--mg-font-size-2xl); margin: 0 0 var(--mg-space-2); }
.plaza-header p { color: var(--mg-text-3); margin: 0 0 var(--mg-space-6); }
.plaza-filters { display: flex; gap: var(--mg-space-2); margin-bottom: var(--mg-space-6); }
.plaza-filters button {
  padding: var(--mg-space-1) var(--mg-space-3);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-sm);
  background: var(--mg-bg-surface);
  cursor: pointer;
}
.plaza-filters button.active {
  background: var(--mg-brand);
  color: var(--mg-text-on-brand);
  border-color: var(--mg-brand);
}
.plaza-hint { color: var(--mg-text-3); }
.plaza-error { color: var(--mg-danger-text); }
.plaza-grid { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: var(--mg-space-4); }
.plaza-card { border: 1px solid var(--mg-border); border-radius: var(--mg-radius-md); padding: var(--mg-space-4); display: flex; flex-direction: column; gap: var(--mg-space-2); }
.plaza-type { font-size: var(--mg-font-size-xs); padding: 2px var(--mg-space-2); border-radius: var(--mg-radius-xs); background: var(--mg-brand-soft); color: var(--mg-brand-text); }
.plaza-version { font-size: var(--mg-font-size-xs); color: var(--mg-text-3); }
.plaza-card h3 { margin: 0; font-size: var(--mg-font-size-base); }
.plaza-desc { color: var(--mg-text-2); font-size: var(--mg-font-size-sm); min-height: 36px; }
.plaza-meta { display: flex; flex-direction: column; gap: 2px; font-size: var(--mg-font-size-xs); color: var(--mg-text-3); }
.plaza-clone { margin-top: auto; padding: var(--mg-space-2); border: none; border-radius: var(--mg-radius-sm); background: var(--mg-brand); color: var(--mg-text-on-brand); cursor: pointer; }
```

### Phase 4: P1 修复（颜色硬编码）

| 文件 | 当前值 | 替换为 |
|------|--------|--------|
| `workflow/KnowledgeDocumentSourceConfig.vue:78` | `#6d94f5`, `#f4f7ff`, `#e6edff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)`, `var(--mg-brand-soft)` |
| `workflow/ReviewCheckNodeConfig.vue:147` | `#5d82e8`, `#f3f6ff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)` |
| `setup/SetupOptionalModelsStep.vue:124` | `#a9c0f7` | `var(--mg-brand-soft-border)` |
| `settings/KnowledgeSourceSettingsPanel.vue:230` | `#dbe3ef`, `#fff`, `#172033`, `rgba(31,45,78,.04)` | `var(--mg-border-strong)`, `var(--mg-bg-surface)`, `var(--mg-text-1)`, `var(--mg-shadow-sm)` |
| `components/NativeDocumentPreview.vue:400` | `rgba(245,158,11,0.5)` | `var(--mg-warning-border)` |

### Phase 5: P2 修复（圆角 + 间距）

**圆角统一到 token：**
| 文件 | 当前值 | 替换为 |
|------|--------|--------|
| `offlinePackagesPage.css` × 3 | `16px` | `var(--mg-radius-lg)` (14px) 或新增 `--mg-radius-lg-plus: 16px` |
| `SessionSnapshotConversation.vue` | `22px` | `var(--mg-radius-xl)` (18px) |
| `promptGuide.css` | `22px` | `var(--mg-radius-xl)` |
| `MemoryViewTabs.vue` | `9px` | `var(--mg-radius-md)` (10px) |

**间距对齐 spacing token：**
| 文件 | 当前值 | 建议 |
|------|--------|------|
| `DshPluginCatalog.vue` | `gap: 14px` | `var(--mg-space-4)` (16px) |
| `SharedWithMePanel.vue` | `gap: 14px` | `var(--mg-space-4)` |
| `MyToolsPageStyles1.css` | `padding: 14px 18px`, `gap: 14px` | `var(--mg-space-3) var(--mg-space-5)`, `var(--mg-space-4)` |
| `MyToolsPageStyles2.css` | `padding: 9px 12px` | `var(--mg-space-2) var(--mg-space-3)` |
| `DashboardPage.vue` | `gap: 14px` | `var(--mg-space-4)` |

---

## 四、不影响改造的部分

| 场景 | 原因 |
|------|------|
| auth/LoginPage / PlatformLoginPage 大背景投影 | 视觉设计需要，超出 token 合理范围，保持原样 |
| SetupPage 大卡渐变背景（linear-gradient） | 品牌视觉元素，不是 shadow 问题 |
| PDF canvas inset shadow（warning 提示） | 功能语义明确（橙色警告），可直接映射到 warning token |
| naive-ui NTag type/error/success | 由 theme/naive.ts 统一管理，不用改 |
| 技能卡纯图标按钮组 | 紧凑布局例外，已确认是合理设计保留 |
| 插件卡/模型组卡专用容器 | 结构独特，button 已统一，容器暂不改 |

---

## 五、实施计划

| 阶段 | 内容 | 预计工时 | 风险 |
|------|------|---------|------|
| S1 | Token 边界核查 + Phase 2 shadow 批量替换 | 2h | 低（机械替换） |
| S2 | PlazaPage 全页重写（Phase 3） | 1h | 低（template 不动，只改 CSS） |
| S3 | Phase 4 颜色硬编码 + Phase 5 圆角间距 | 2h | 中（需人工判断 9px→10px 是否可接受） |
| S4 | 双侧构建验证 + 手动 dark mode 巡检 | 1h | 中 |

**总计**：~6 小时，分 2 轮提交（S1+S2 一轮，S3+S4 一轮）

---

## 六、后续建议

1. **Lint 约束**：考虑加 ESLint plugin（`no-hardcoded-colors`）防止未来回归
2. **新增组件模板**：新页面脚手架自动注入 `.mg-grid-card` class + token 引用示例
3. **定期巡检脚本**：每月 `grep "rgba(" src/` 输出超纲硬编码报告
4. **dark mode 完整测试清单**：建立 10 个核心页面的 dark/light 双截图对比作为 QA 入口
