# MOVO 前端样式统一设计提案 v2.0（修订版）

> 生成日期：2026-11-19  
> 范围：admin-web + user-web（两个 SPA 各自独立构建，token 同源）  
> 设计原则：**最小改动、保留交互、dark-mode 优先**  
> 排除范围：`windows-dark/*.css`（窗口侧专用覆盖层，不在本次 scope 内）

---

## 一、现状诊断

### Token 体系评估
| 层级 | 数量 | 质量 | 说明 |
|------|------|------|------|
| L1 Palette | 22 色阶（blue/slate/navy 三族） | ✅ 完备 | 覆盖全 |
| L2 Semantic | ~50 语义变量 | ✅ 完备 | 表面/文本/边框/品牌/状态/装饰 |
| L3 Component | 阴影 6 级 / 圆角 7 级 / 间距 9 级 / 字体 / 动效 | ✅ 完备 | dark mode 全覆盖 |

**结论**：Token 体系本身已完备，**不需要新增设计系统**。问题是业务代码绕过 token 直接写 rgba/hex。

### 硬编码问题分布（排除 windows-dark 后）

**总计**：180+ 处 `box-shadow: rgba(...)` 硬编码，散布在 ~50 个文件中

#### 🔴 P0 — Shadow 硬编码集中区域（必须修）

| 区域 | 硬编码数 | 核心文件 | 严重性 |
|------|---------|---------|--------|
| Skill Config 系列 | ~39 处 | admin: 4 文件 / user: 4 文件 | 🔴 最大重灾区 |
| Knowledge Document Preview | ~7 处 | KnowledgeDocumentPreviewPage.vue | 🔴 知识预览 |
| Chat Window / Prompt Guide | ~15 处 | ChatWindow.vue + promptGuide.css | 🔴 用户主交互区 |
| Dashboard | ~4 处 | DashboardPage.vue | 🟡 管理首页 |
| Tools / Models | ~7 处 | ToolsPage, ToolEditPage, ModelsPage | 🟡 资产管理 |
| Auth / Setup | ~7 处 | SetupPage, PlatformLoginPage, LoginPage | 🟢 初始化流程 |
| Settings / Organizations | ~8 处 | ExternalSearchSettings, TrafficAllocations, Tenants | 🟢 配置页 |
| 其他散落点 | ~30 处 | ~20 小文件各 1-2 处 | 🟢 零星修复 |

#### 🔴 P0 — 全页无 token 引用（必须修）

| 文件 | 问题 |
|------|------|
| `apps/user-web/src/plaza/PlazaPage.vue` | 全部 ~15 处 CSS 用十六进制，dark mode 完全不可读 |

#### 🟡 P1 — 颜色值硬编码（应修）

| 文件 | 当前值 | 建议替换 |
|------|--------|---------|
| `workflow/KnowledgeDocumentSourceConfig.vue` | `#6d94f5`, `#f4f7ff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)` |
| `workflow/ReviewCheckNodeConfig.vue` | `#5d82e8`, `#f3f6ff` | `var(--mg-brand-soft-border)`, `var(--mg-brand-soft)` |
| `setup/SetupOptionalModelsStep.vue` | `#a9c0f7` | `var(--mg-brand-soft-border)` |
| `settings/KnowledgeSourceSettingsPanel.vue` | `#dbe3ef`, `#fff`, `#172033` | `var(--mg-border-strong)`, `var(--mg-bg-surface)`, `var(--mg-text-1)` |

---

## 二、设计目标

**一句话目标**：所有页面在 light/dark 双主题下视觉一致，无需为暗色写任何覆盖规则。

### 验收标准
1. 除 `windows-dark/` 外的业务文件，`box-shadow` 不再使用硬编码 rgba
2. PlazaPage 所有样式引用 token
3. 状态色/品牌色不再使用十六进制字面量
4. 圆角（radius）和间距（space）走 token

---

## 三、修复方案

### Phase A: Token 补全（可选优化）

当前 tokens 已覆盖绝大部分场景，但有两个 gap：

```css
/* 可选新增（非必须）*/
--mg-shadow-focus-ring: 0 0 0 3px var(--mg-brand-soft-border);
--mg-shadow-elevated: 0 24px 70px var(--mg-navy-800); /* SetupPage 大卡投影 */
```

**实际建议**：暂不新增。把现有 rgba 值映射到已有 token：
- `rgba(16, 38, 84, 0.05)` → `var(--mg-shadow-sm)`
- `rgba(16, 38, 84, 0.07)` → `var(--mg-shadow-md)`
- `rgba(15, 23, 42, 0.28)` → `var(--mg-shadow-lg)`
- 蓝紫色系 `rgba(92, 97, 255, ...)` / `rgba(37, 99, 235, ...)` → `var(--mg-brand-soft)` 或 `var(--mg-brand)` + opacity

### Phase B: PlazaPage 全页重写（P0）

`apps/user-web/src/plaza/PlazaPage.vue` 的 `<style scoped>` 替换为：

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
.plaza-filters button.active { background: var(--mg-brand); color: var(--mg-text-on-brand); border-color: var(--mg-brand); }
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

### Phase C: Skill Config 系列批量替换（P0）

**涉及文件（8 个）：**
- `apps/admin-web/src/views/skills/SkillConfigPage.vue` (15 处)
- `apps/admin-web/src/views/skills/SkillConfigPageEditor.css` (10 处)
- `apps/admin-web/src/views/skills/SkillConfigPageFeedback.css` (~10 处)
- `apps/admin-web/src/views/skills/SkillConfigPageShell.css` (5 处)
- `apps/user-web/src/components/MySkillConfigPage.vue` (14 处)
- `apps/user-web/src/components/MySkillConfigPageEditor.css` (10 处)
- `apps/user-web/src/components/MySkillConfigPageFeedback.css` (~10 处)
- `apps/user-web/src/components/MySkillConfigPageShell.css` (5 处)

**替换策略：**
```
rgba(16, 38, 84, 0.05~0.06)   → var(--mg-shadow-sm/md)
rgba(92, 97, 255, 0.26)       → var(--mg-brand-soft) （active/focus shadow）
rgba(30, 48, 89, 0.06)        → var(--mg-shadow-sm)
inset rgba(255,255,255,0.04)  → 保留（亮面效果，dark mode 会自动失效）
```

### Phase D: Knowledge Preview + Chat Window（P0/P1）

**KnowledgeDocumentPreviewPage.vue**（7 处）：
- `0 4px 14px rgba(16,38,84,0.04~0.05)` → `var(--mg-shadow-sm)`
- `0 10px 24px rgba(54,106,255,0.14)` → `var(--mg-shadow-sm)`（浅蓝 tint）
- `0 24px 64px rgba(15,23,42,0.28)` → `var(--mg-shadow-lg)`
- `0 10px 32px rgba(15,31,69,0.12)` → `var(--mg-shadow-md)`

**ChatWindow.vue**（7 处）：
- `rgba(15,23,42,...)` → `var(--mg-shadow-sm/md)`
- `rgba(37,99,235,...)` → 对应 brand-soft/shadow

**promptGuide.css**（8 处，user-web chat 组件）：
- 与 ChatWindow 类似的 mapping

### Phase E: Dashboard + Auth + Settings（P1/P2）

| 文件 | 修改 |
|------|------|
| `dashboard/DashboardPage.vue` | 4 处 shadow → token |
| `auth/SetupPage.vue` | 2 处大投影 → `var(--mg-shadow-lg)` + `var(--mg-shadow-card-glow)` |
| `auth/PlatformLoginPage.vue` | 2 处 → `var(--mg-shadow-lg)` |
| `platform/TenantsPage.vue` | 1 处 → `var(--mg-shadow-lg)` |
| `platform/SystemHealthPage.vue` | 1 处 → `var(--mg-shadow-lg)` |
| `settings/ExternalSearchSettingsPage.vue` | 2 处 → `var(--mg-shadow-xs)` + brand ring |
| `organizations/TrafficAllocationsPage.vue` | 2 处 → `var(--mg-shadow-sm)` |
| `models/ModelsPage.vue` | 5 处 → `var(--mg-shadow-sm/md/lg)` |
| `tools/ToolsPage.vue` + `ToolEditPage.vue` | 4 处 → `var(--mg-shadow-md)` |
| `employees/EmployeeManagePage.vue` | 1 处（mg-grid-card 已应用，保留或移除均可） |
| `workflow/*`（2 个文件） | ~10 处颜色 → brand token |

---

## 四、不影响改造的部分

| 场景 | 原因 |
|------|------|
| `windows-dark/*.css` | 窗口侧专用 theme 覆盖层，属于不同架构层级，后续单独讨论 |
| auth/LoginPage 大背景投影（0 30px 80px） | 视觉设计需要，超出 token 合理范围，保持原样 |
| SetupPage 渐变背景（linear-gradient 深蓝） | 品牌视觉元素，不是 shadow 问题 |
| naive-ui NTag type/error/success | 由 theme/naive.ts 统一管理 |
| 技能卡纯图标按钮组（MySkillsPage.vue） | 紧凑布局例外，已确认是合理设计保留 |
| 插件卡/模型组卡专用容器 | 结构独特，container 暂不改（button 已在上一轮统一） |
| PDF canvas inset shadow（warning） | 功能语义明确，可直接映射到 warning token |

---

## 五、实施计划

| 阶段 | 内容 | 文件数 | 预计工时 | 风险 |
|------|------|--------|---------|------|
| S1 | PlazaPage 全页重写（Phase B） | 1 | 0.5h | 低（template 不动，只改 CSS） |
| S2 | Skill Config 系列批量替换（Phase C） | 8 | 1.5h | 中（需验证 active/focus hover 态） |
| S3 | Knowledge Preview + Chat Window（Phase D） | 3 | 1h | 低 |
| S4 | Dashboard + Auth + Settings + 其他散落点（Phase E） | 15 | 1.5h | 低 |
| S5 | 双侧构建验证 + dark mode 手动巡检 | - | 1h | 中（需人工对比截图） |

**总计**：~5.5 小时，建议分 2 轮提交：
- **Round 1**（S1+S2+S3）：高优先级区域，约 12 文件
- **Round 2**（S4+S5）：剩余散落点 + 验证，约 15 文件

---

## 六、后续治理建议

1. **ESLint 约束**：加 `no-hardcoded-shadows` 规则，禁止 `.vue` 文件里出现 `rgba(` 在 `box-shadow` 语句中
2. **新增组件脚手架模板**：新页面自动注入 `.mg-grid-card` class 示例 + token 用法注释
3. **Dark Mode 回归测试清单**：建立 10 个核心页面（Plaza / Skill Config / Chat / Dashboard / Knowledge）的 light/dark 双截图对比，纳入 CI
4. **月度巡检脚本**：`grep -rn "box-shadow.*rgba" src/ --exclude-dir=windows-dark` 输出未合规列表

---

## 七、与设计系统的关系

**不需要引入新设计系统**。MOVO 已有完善的 L1/L2/L3 token 体系（源自 docs/design-system.md），且 admin/user 两侧同源。

唯一可能需要的是在 `tokens.css` 补充两个 shadow token（`--mg-shadow-focus-ring` 和 `--mg-shadow-elevated`），但这属于 token 维护，不是设计系统选型。

建议先完成上述 Phase B-E 的机械替换，再评估是否需要扩充 token。
