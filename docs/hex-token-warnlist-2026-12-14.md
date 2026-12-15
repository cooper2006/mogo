# 硬编码色值迁移 warn 清单（R6）

> 生成时间：2026-12-14 · 来源：`node scripts/check_design_tokens.mjs --json`（R6 逐声明检测）
> 共 **416 处**，分布在 **69 个文件**。当前均为 warn（`--strict` 下 error=0，CI 保持绿灯）。
> 2026-12-15 全部完成：416 处 / 69 个文件均已迁至 `var(--mg-*)`，`check_design_tokens.mjs --strict` error 0 / warn 0。

## 背景

旧版 R2/R3 以「整个 `<style>` 块是否出现 `var(--mg-)`」判定，导致混用令牌的样式块里所有硬编码 hex 被整块放过。R6 改为逐声明检测：声明值含 hex、但该声明未引用任何 `var(--mg-*)` 即告警。独立 `.css` 文件同样纳入（排除 `tokens.css` / `style.css` / `windows-dark/` / `design-token-ignore` 标注）。

## 分批建议

- **第 1 批（低风险、独立文件）**：`promptGuide.css`（27 处，独立 CSS，深色不适跟随）— ✅ 已完成（2026-12-15）。
- **第 2 批（高可见组件）**：`MySkillConfigPage.vue`(47)、`DesktopPrimaryNavigation.vue`(31)、`PersonalKnowledgeDocumentPicker.vue`(30)、`KnowledgeSourceSettingsPanel.vue`(26) 等头部文件。
- **第 3 批（长尾）**：其余 1–17 处的小文件，按模块集中处理。
- 每批迁移后跑 `node scripts/check_design_tokens.mjs --strict` 确认 error 仍为 0，并观察对应文件 R6 数下降。

## 文件明细（按数量降序）

### user-web/components/MySkillConfigPage.vue — 47 处

| 行 | hex | 声明 |
|---|---|---|
| 2747 | `#5c61ff` | `--n-color: #5c61ff !important` |
| 2748 | `#4e52f0` | `--n-color-hover: #4e52f0 !important` |
| 2749 | `#4347d6` | `--n-color-pressed: #4347d6 !important` |
| 2750 | `#5c61ff` | `--n-color-focus: #5c61ff !important` |
| 2751 | `#5c61ff` | `--n-border: 1px solid #5c61ff !important` |
| 2752 | `#4e52f0` | `--n-border-hover: 1px solid #4e52f0 !important` |
| 2753 | `#4347d6` | `--n-border-pressed: 1px solid #4347d6 !important` |
| 2754 | `#5c61ff` | `--n-border-focus: 1px solid #5c61ff !important` |
| 2755 | `#ffffff` | `--n-text-color: #ffffff !important` |
| 2756 | `#ffffff` | `--n-text-color-hover: #ffffff !important` |
| 2757 | `#ffffff` | `--n-text-color-pressed: #ffffff !important` |
| 2758 | `#ffffff` | `--n-text-color-focus: #ffffff !important` |
| 2763 | `#eef4ff` | `--n-color: #eef4ff !important` |
| 2764 | `#e3ecff` | `--n-color-hover: #e3ecff !important` |
| 2765 | `#d7e4ff` | `--n-color-pressed: #d7e4ff !important` |
| 2766 | `#eef4ff` | `--n-color-focus: #eef4ff !important` |
| 2767 | `#b8cdfd` | `--n-border: 1px solid #b8cdfd !important` |
| 2768 | `#7fa4ff` | `--n-border-hover: 1px solid #7fa4ff !important` |
| 2769 | `#5b82f6` | `--n-border-pressed: 1px solid #5b82f6 !important` |
| 2770 | `#7fa4ff` | `--n-border-focus: 1px solid #7fa4ff !important` |
| 2771 | `#2f60d9` | `--n-text-color: #2f60d9 !important` |
| 2772 | `#2454c9` | `--n-text-color-hover: #2454c9 !important` |
| 2773 | `#1d43a4` | `--n-text-color-pressed: #1d43a4 !important` |
| 2774 | `#2454c9` | `--n-text-color-focus: #2454c9 !important` |
| 2778 | `#5c61ff` | `--n-color: #5c61ff !important` |
| 2779 | `#4e52f0` | `--n-color-hover: #4e52f0 !important` |
| 2780 | `#4347d6` | `--n-color-pressed: #4347d6 !important` |
| 2781 | `#5c61ff` | `--n-color-focus: #5c61ff !important` |
| 2782 | `#5c61ff` | `--n-border: 1px solid #5c61ff !important` |
| 2783 | `#4e52f0` | `--n-border-hover: 1px solid #4e52f0 !important` |
| 2784 | `#4347d6` | `--n-border-pressed: 1px solid #4347d6 !important` |
| 2785 | `#5c61ff` | `--n-border-focus: 1px solid #5c61ff !important` |
| 2786 | `#ffffff` | `--n-text-color: #ffffff !important` |
| 2787 | `#ffffff` | `--n-text-color-hover: #ffffff !important` |
| 2788 | `#ffffff` | `--n-text-color-pressed: #ffffff !important` |
| 2789 | `#ffffff` | `--n-text-color-focus: #ffffff !important` |
| 3511 | `#e4eaf2` | `--n-border: 1px solid #e4eaf2 !important` |
| 3512 | `#cbd8ef` | `--n-border-hover: 1px solid #cbd8ef !important` |
| 3513 | `#9fb8ee` | `--n-border-active: 1px solid #9fb8ee !important` |
| 3514 | `#9fb8ee` | `--n-border-focus: 1px solid #9fb8ee !important` |
| 3557 | `#e4eaf2` | `--n-border: 1px solid #e4eaf2 !important` |
| 3558 | `#cbd8ef` | `--n-border-hover: 1px solid #cbd8ef !important` |
| 3559 | `#9fb8ee` | `--n-border-active: 1px solid #9fb8ee !important` |
| 3560 | `#9fb8ee` | `--n-border-focus: 1px solid #9fb8ee !important` |
| 3625 | `#fff` | `box-shadow: 0 0 0 4px #fff` |
| 3629 | `#fff` | `box-shadow: 0 0 0 4px #fff` |
| 3991 | `#fff` | `color: #fff` |

### user-web/components/desktop/DesktopPrimaryNavigation.vue — 31 处

| 行 | hex | 声明 |
|---|---|---|
| 109 | `#e5eaf1` | `--desktop-nav-bg: #e5eaf1` |
| 110 | `#d3dae5` | `--desktop-nav-border: #d3dae5` |
| 111 | `#475569` | `--desktop-nav-ink: #475569` |
| 112 | `#d7dee9` | `--desktop-nav-hover-bg: #d7dee9` |
| 113 | `#174f96` | `--desktop-nav-hover-ink: #174f96` |
| 114 | `#fff` | `--desktop-nav-active-bg: #fff` |
| 115 | `#1d5fbd` | `--desktop-nav-active-ink: #1d5fbd` |
| 116 | `#dce5f2` | `--desktop-nav-active-border: #dce5f2` |
| 117 | `#172033` | `--desktop-nav-tooltip-bg: #172033` |
| 118 | `#f8fafc` | `--desktop-nav-tooltip-ink: #f8fafc` |
| 119 | `#c3cdda` | `--desktop-nav-avatar-border: #c3cdda` |
| 166 | `#2563eb` | `outline: 2px solid #2563eb` |
| 227 | `#f3f6fa` | `border: 2px solid #f3f6fa` |
| 229 | `#fff` | `color: #fff` |
| 230 | `#ef4444` | `background: #ef4444` |
| 249 | `#fff` | `color: #fff` |
| 250 | `#3b82f6` | `background: linear-gradient(145deg, #3b82f6, #4f46e5)` |
| 250 | `#4f46e5` | `background: linear-gradient(145deg, #3b82f6, #4f46e5)` |
| 261 | `#2563eb` | `outline: 2px solid #2563eb` |
| 305 | `#24272c` | `--desktop-nav-bg: #24272c` |
| 306 | `#393d44` | `--desktop-nav-border: #393d44` |
| 307 | `#a6adb8` | `--desktop-nav-ink: #a6adb8` |
| 308 | `#34383f` | `--desktop-nav-hover-bg: #34383f` |
| 309 | `#f1f5f9` | `--desktop-nav-hover-ink: #f1f5f9` |
| 310 | `#3b3f46` | `--desktop-nav-active-bg: #3b3f46` |
| 311 | `#fff` | `--desktop-nav-active-ink: #fff` |
| 312 | `#50555e` | `--desktop-nav-active-border: #50555e` |
| 313 | `#e2e8f0` | `--desktop-nav-tooltip-bg: #e2e8f0` |
| 314 | `#0f172a` | `--desktop-nav-tooltip-ink: #0f172a` |
| 315 | `#525a66` | `--desktop-nav-avatar-border: #525a66` |
| 320 | `#24272c` | `border-color: #24272c` |

### user-web/components/workflow/PersonalKnowledgeDocumentPicker.vue — 30 处

| 行 | hex | 声明 |
|---|---|---|
| 148 | `#cfdcf6` | `border:1px solid #cfdcf6` |
| 148 | `#f8faff` | `background:#f8faff` |
| 149 | `#7395ec` | `border-color:#7395ec` |
| 149 | `#f2f6ff` | `background:#f2f6ff` |
| 150 | `#4775e7` | `outline:2px solid #4775e7` |
| 151 | `#e9f0ff` | `background:#e9f0ff` |
| 151 | `#4473da` | `color:#4473da` |
| 153 | `#28446d` | `color:#28446d` |
| 154 | `#718199` | `color:#718199` |
| 155 | `#b45309` | `color:#b45309` |
| 156 | `#7385a3` | `color:#7385a3` |
| 157 | `#f2f5fa` | `background:#f2f5fa` |
| 158 | `#687991` | `color:#687991` |
| 159 | `#fff` | `background:#fff` |
| 159 | `#315fb9` | `color:#315fb9` |
| 162 | `#304159` | `color:#304159` |
| 163 | `#8290a4` | `color:#8290a4` |
| 164 | `#e3eaf4` | `border:1px solid #e3eaf4` |
| 165 | `#7c8aa0` | `color:#7c8aa0` |
| 166 | `#b45309` | `color:#b45309` |
| 167 | `#3768dc` | `color:#3768dc` |
| 168 | `#edf1f7` | `border-bottom:1px solid #edf1f7` |
| 168 | `#fff` | `background:#fff` |
| 170 | `#f4f7ff` | `background:#f4f7ff` |
| 173 | `#2d3c55` | `color:#2d3c55` |
| 174 | `#9b6b26` | `color:#9b6b26` |
| 175 | `#258260` | `color:#258260` |
| 176 | `#4775e7` | `color:#4775e7` |
| 179 | `#738198` | `color:#738198` |
| 180 | `#2e4263` | `color:#2e4263` |

### user-web/components/chat/promptGuide.css — 27 处

| 行 | hex | 声明 |
|---|---|---|
| 21 | `#e5e7eb` | `border: 1px solid #e5e7eb` |
| 24 | `#475569` | `color: #475569` |
| 34 | `#bfdbfe` | `border-color: #bfdbfe` |
| 35 | `#eff6ff` | `background: #eff6ff` |
| 36 | `#1d4ed8` | `color: #1d4ed8` |
| 73 | `#dbeafe` | `border: 1px solid #dbeafe` |
| 86 | `#dbe5f1` | `border: 1px solid #dbe5f1` |
| 123 | `#dbe5f1` | `border: 1px solid #dbe5f1` |
| 126 | `#1f2937` | `color: #1f2937` |
| 134 | `#bfdbfe` | `border-color: #bfdbfe` |
| 135 | `#ffffff` | `background: #ffffff` |
| 136 | `#1d4ed8` | `color: #1d4ed8` |
| 141 | `#64748b` | `color: #64748b` |
| 146 | `#cbd5e1` | `border-color: #cbd5e1` |
| 147 | `#334155` | `color: #334155` |
| 166 | `#f1f5f9` | `background: #f1f5f9` |
| 168 | `#64748b` | `color: #64748b` |
| 183 | `#dbeafe` | `border: 1px solid #dbeafe` |
| 184 | `#f8fbff` | `background: #f8fbff` |
| 186 | `#334155` | `color: #334155` |
| 196 | `#eff6ff` | `background: #eff6ff` |
| 197 | `#2563eb` | `color: #2563eb` |
| 205 | `#0f172a` | `color: #0f172a` |
| 211 | `#64748b` | `color: #64748b` |
| 219 | `#2563eb` | `background: #2563eb` |
| 221 | `#fff` | `color: #fff` |
| 229 | `#1d4ed8` | `background: #1d4ed8` |

### admin-web/components/settings/KnowledgeSourceSettingsPanel.vue — 26 处

| 行 | hex | 声明 |
|---|---|---|
| 230 | `#dbe3ef` | `border:1px solid #dbe3ef` |
| 230 | `#fff` | `background:#fff` |
| 230 | `#172033` | `color:#172033` |
| 231 | `#68768c` | `color:#68768c` |
| 231 | `#e9f0ff` | `background:#e9f0ff` |
| 231 | `#2757bc` | `color:#2757bc` |
| 232 | `#e8edf4` | `background:#e8edf4` |
| 233 | `#dbe3ef` | `border:1px solid #dbe3ef` |
| 233 | `#f8faff` | `background:#f8faff` |
| 233 | `#dbe3ef` | `border-top:1px solid #dbe3ef` |
| 233 | `#8fb1fb` | `border-left:3px solid #8fb1fb` |
| 236 | `#d5deed` | `border:1px dashed #d5deed` |
| 236 | `#8090a6` | `color:#8090a6` |
| 236 | `#f5f8fd` | `background:#f5f8fd` |
| 236 | `#e5e7eb` | `border:1px solid #e5e7eb` |
| 236 | `#748094` | `color:#748094` |
| 237 | `#171e2b` | `background:#171e2b` |
| 237 | `#e8edf5` | `color:#e8edf5` |
| 237 | `#344054` | `border-color:#344054` |
| 238 | `#202b3b` | `background:#202b3b` |
| 238 | `#344054` | `border-color:#344054` |
| 238 | `#344054` | `border-top-color:#344054` |
| 238 | `#5b80c7` | `border-left-color:#5b80c7` |
| 239 | `#344054` | `border-color:#344054` |
| 239 | `#202b3b` | `background:#202b3b` |
| 239 | `#344054` | `background:#344054` |

### user-web/components/chat/knowledge/KnowledgeMentionPicker.vue — 17 处

| 行 | hex | 声明 |
|---|---|---|
| 23 | `#dce4ef` | `border:1px solid #dce4ef` |
| 23 | `#fff` | `background:#fff` |
| 23 | `#1e293b` | `color:#1e293b` |
| 23 | `#e8edf4` | `border-bottom:1px solid #e8edf4` |
| 23 | `#eaf1ff` | `background:#eaf1ff` |
| 23 | `#2563eb` | `color:#2563eb` |
| 23 | `#f1f5fc` | `background:#f1f5fc` |
| 23 | `#64748b` | `color:#64748b` |
| 23 | `#64748b` | `color:#64748b` |
| 23 | `#2563eb` | `color:#2563eb` |
| 23 | `#64748b` | `color:#64748b` |
| 23 | `#e8edf4` | `border-top:1px solid #e8edf4` |
| 23 | `#2563eb` | `color:#2563eb` |
| 24 | `#162033` | `background:#162033` |
| 24 | `#e2e8f0` | `color:#e2e8f0` |
| 24 | `#334155` | `border-color:#334155` |
| 24 | `#243249` | `background:#243249` |

### user-web/components/PresentationEditor.vue — 15 处

| 行 | hex | 声明 |
|---|---|---|
| 2332 | `#3b82f6` | `border-color: #3b82f6` |
| 2342 | `#3b82f6` | `background: #3b82f6` |
| 2342 | `#fff` | `color: #fff` |
| 2383 | `#3b82f6` | `border-color: #3b82f6` |
| 2395 | `#3b82f6` | `accent-color: #3b82f6` |
| 2409 | `#10b981` | `background: #10b981` |
| 2409 | `#fff` | `color: #fff` |
| 2414 | `#3b82f6` | `background: #3b82f6` |
| 2414 | `#fff` | `color: #fff` |
| 2425 | `#ef4444` | `color: #ef4444` |
| 2446 | `#fff` | `color: #fff !important` |
| 2459 | `#fff` | `color: #fff` |
| 2479 | `#3b82f6` | `background: #3b82f6` |
| 2486 | `#3b82f6` | `background: #3b82f6` |
| 2523 | `#000` | `background: #000` |

### user-web/components/chat/AssistantMarkdown.vue — 15 处

| 行 | hex | 声明 |
|---|---|---|
| 43 | `#f8fafc` | `--assistant-code-bg: #f8fafc` |
| 44 | `#f1f5f9` | `--assistant-code-header-bg: #f1f5f9` |
| 45 | `#dbe3ee` | `--assistant-code-border: #dbe3ee` |
| 46 | `#e2e8f0` | `--assistant-code-divider: #e2e8f0` |
| 47 | `#64748b` | `--assistant-code-label: #64748b` |
| 48 | `#334155` | `--assistant-code-text: #334155` |
| 93 | `#3b82f6` | `outline:2px solid #3b82f6` |
| 96 | `#0f172a` | `--assistant-code-bg: #0f172a` |
| 97 | `#182235` | `--assistant-code-header-bg: #182235` |
| 98 | `#2a3850` | `--assistant-code-border: #2a3850` |
| 99 | `#334155` | `--assistant-code-divider: #334155` |
| 100 | `#94a3b8` | `--assistant-code-label: #94a3b8` |
| 101 | `#e2e8f0` | `--assistant-code-text: #e2e8f0` |
| 105 | `#3b6fa8` | `border-color: #3b6fa8` |
| 105 | `#143052` | `background: #143052` |

### admin-web/views/analytics/AnalyticsPage.vue — 14 处

| 行 | hex | 声明 |
|---|---|---|
| 876 | `#fff` | `color: #fff` |
| 888 | `#366aff` | `background: linear-gradient(135deg, #366aff 0%, #4a97ff 100%)` |
| 888 | `#4a97ff` | `background: linear-gradient(135deg, #366aff 0%, #4a97ff 100%)` |
| 892 | `#12b981` | `background: linear-gradient(135deg, #12b981 0%, #27c7a0 100%)` |
| 892 | `#27c7a0` | `background: linear-gradient(135deg, #12b981 0%, #27c7a0 100%)` |
| 896 | `#7c5cf6` | `background: linear-gradient(135deg, #7c5cf6 0%, #a376f4 100%)` |
| 896 | `#a376f4` | `background: linear-gradient(135deg, #7c5cf6 0%, #a376f4 100%)` |
| 900 | `#f47a3d` | `background: linear-gradient(135deg, #f47a3d 0%, #f5a044 100%)` |
| 900 | `#f5a044` | `background: linear-gradient(135deg, #f47a3d 0%, #f5a044 100%)` |
| 904 | `#0ea5e9` | `background: linear-gradient(135deg, #0ea5e9 0%, #26c6da 100%)` |
| 904 | `#26c6da` | `background: linear-gradient(135deg, #0ea5e9 0%, #26c6da 100%)` |
| 915 | `#fff` | `color: #fff` |
| 1167 | `#3b82f6` | `border-left: 4px solid #3b82f6` |
| 1174 | `#10b981` | `border-left: 4px solid #10b981` |

### user-web/features/execution-v3/components/ActivityItem.vue — 12 处

| 行 | hex | 声明 |
|---|---|---|
| 78 | `#475569` | `--activity-color:#475569` |
| 96 | `#64748b` | `--activity-color:#64748b` |
| 97 | `#2563eb` | `--activity-color:#2563eb` |
| 100 | `#2563eb` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |
| 100 | `#93c5fd` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |
| 100 | `#2563eb` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |
| 106 | `#64748b` | `--activity-color:#64748b` |
| 107 | `#b45309` | `--activity-color:#b45309` |
| 108 | `#9a3412` | `--activity-color:#9a3412` |
| 109 | `#64748b` | `--activity-color:#64748b` |
| 113 | `#fff` | `color: #fff` |
| 114 | `#2563eb` | `outline:2px solid #2563eb` |

### user-web/components/code/WorkspaceChangeTreeNode.vue — 10 处

| 行 | hex | 声明 |
|---|---|---|
| 34 | `#1e293b` | `color:#1e293b` |
| 34 | `#1d4ed8` | `color:#1d4ed8` |
| 34 | `#64748b` | `color:#64748b` |
| 34 | `#3b82f6` | `color:#3b82f6` |
| 34 | `#15803d` | `color:#15803d` |
| 34 | `#9a6700` | `color:#9a6700` |
| 34 | `#c2413b` | `color:#c2413b` |
| 34 | `#6d5bd0` | `color:#6d5bd0` |
| 34 | `#64748b` | `color:#64748b` |
| 34 | `#15803d` | `color:#15803d` |

### admin-web/views/knowledge/KnowledgeDocumentsPage.vue — 8 处

| 行 | hex | 声明 |
|---|---|---|
| 1904 | `#fff` | `color: #fff` |
| 2136 | `#b8c7e6` | `border: 1px dashed #b8c7e6` |
| 2246 | `#c2cad8` | `color: #c2cad8` |
| 2288 | `#f2f4f8` | `border-top: 1px solid #f2f4f8` |
| 2536 | `#10b981` | `color: #10b981` |
| 2544 | `#3b82f6` | `color: #3b82f6` |
| 2571 | `#10b981` | `color: #10b981` |
| 2579 | `#3b82f6` | `color: #3b82f6` |

### user-web/components/code/WorkspaceChanges.vue — 8 处

| 行 | hex | 声明 |
|---|---|---|
| 167 | `#dbeafe80` | `box-shadow:0 0 0 3px #dbeafe80` |
| 167 | `#a5b0c0` | `color: #a5b0c0` |
| 167 | `#4ade80` | `color: #4ade80` |
| 167 | `#facc15` | `color: #facc15` |
| 167 | `#f87171` | `color: #f87171` |
| 167 | `#a78bfa` | `color: #a78bfa` |
| 167 | `#ffedd5` | `color: #ffedd5` |
| 177 | `#3b82f6` | `border-color: #3b82f6` |

### user-web/features/execution-v3/components/ExecutionViewV3.vue — 8 处

| 行 | hex | 声明 |
|---|---|---|
| 135 | `#2563eb` | `outline:2px solid #2563eb` |
| 137 | `#7c8798` | `color: #7c8798` |
| 143 | `#64748b` | `background:linear-gradient(100deg,#64748b 12%,#2563eb 42%,#93c5fd 52%,#2563eb 62` |
| 143 | `#2563eb` | `background:linear-gradient(100deg,#64748b 12%,#2563eb 42%,#93c5fd 52%,#2563eb 62` |
| 143 | `#93c5fd` | `background:linear-gradient(100deg,#64748b 12%,#2563eb 42%,#93c5fd 52%,#2563eb 62` |
| 143 | `#2563eb` | `background:linear-gradient(100deg,#64748b 12%,#2563eb 42%,#93c5fd 52%,#2563eb 62` |
| 143 | `#64748b` | `background:linear-gradient(100deg,#64748b 12%,#2563eb 42%,#93c5fd 52%,#2563eb 62` |
| 152 | `#7c5b27` | `color: #7c5b27` |

### user-web/components/code/CodeSyntaxPreview.vue — 7 处

| 行 | hex | 声明 |
|---|---|---|
| 14 | `#0891b2` | `color: #0891b2` |
| 14 | `#c792ea` | `color: #c792ea` |
| 14 | `#c3e88d` | `color: #c3e88d` |
| 14 | `#f78c6c` | `color: #f78c6c` |
| 14 | `#82aaff` | `color: #82aaff` |
| 14 | `#ffcb6b` | `color: #ffcb6b` |
| 14 | `#89ddff` | `color: #89ddff` |

### user-web/components/code/GitCommitDialog.vue — 7 处

| 行 | hex | 声明 |
|---|---|---|
| 78 | `#0f172a52` | `background: #0f172a52` |
| 84 | `#dbeafe` | `box-shadow:0 0 0 3px #dbeafe` |
| 85 | `#7aa2f7` | `border-color: #7aa2f7` |
| 85 | `#dbeafe` | `box-shadow:0 0 0 3px #dbeafe` |
| 87 | `#fff` | `color: #fff` |
| 88 | `#02061799` | `background: #02061799` |
| 88 | `#1e3a5f` | `box-shadow:0 0 0 3px #1e3a5f` |

### user-web/components/desktop/DesktopCompatibilityNotice.vue — 7 处

| 行 | hex | 声明 |
|---|---|---|
| 36 | `#b45309` | `color:#b45309` |
| 39 | `#172033` | `background:#172033` |
| 39 | `#f8fafc` | `color:#f8fafc` |
| 41 | `#fffbeb` | `background:#fffbeb` |
| 41 | `#92400e` | `color:#92400e` |
| 43 | `#422006` | `background:#422006` |
| 43 | `#fcd34d` | `color:#fcd34d` |

### admin-web/views/auth/LoginPage.vue — 6 处

| 行 | hex | 声明 |
|---|---|---|
| 155 | `#366aff` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 155 | `#366aff` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 155 | `#2f57e2` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 155 | `#2b4ed4` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 156 | `#fff` | `color: #fff` |
| 177 | `#fff` | `color: #fff` |

### admin-web/views/auth/PlatformLoginPage.vue — 6 处

| 行 | hex | 声明 |
|---|---|---|
| 96 | `#366aff` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 96 | `#366aff` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 96 | `#2f57e2` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 96 | `#2b4ed4` | `background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed` |
| 97 | `#fff` | `color: #fff` |
| 118 | `#fff` | `color: #fff` |

### admin-web/views/dashboard/DashboardPage.vue — 5 处

| 行 | hex | 声明 |
|---|---|---|
| 1109 | `#3b82f6` | `background: linear-gradient(90deg, #3b82f6, #06b6d4)` |
| 1109 | `#06b6d4` | `background: linear-gradient(90deg, #3b82f6, #06b6d4)` |
| 1356 | `#10b981` | `background: #10b981` |
| 1361 | `#f59e0b` | `background: #f59e0b` |
| 1366 | `#ef4444` | `background: #ef4444` |

### user-web/components/browser/ElectronBrowserSurface.vue — 5 处

| 行 | hex | 声明 |
|---|---|---|
| 298 | `#22c55e` | `background: #22c55e` |
| 299 | `#f59e0b` | `background: #f59e0b` |
| 305 | `#93c5fd` | `outline: 2px solid #93c5fd` |
| 306 | `#ef4444` | `background: #ef4444` |
| 313 | `#bfdbfe` | `outline: 2px solid #bfdbfe` |

### user-web/components/code/WorkspaceFileTreeNode.vue — 5 处

| 行 | hex | 声明 |
|---|---|---|
| 42 | `#1e40af` | `color:#1e40af` |
| 42 | `#1d4ed8` | `color:#1d4ed8` |
| 42 | `#64748b` | `color:#64748b` |
| 42 | `#2563eb` | `color:#2563eb` |
| 42 | `#94a3b8` | `color:#94a3b8` |

### user-web/components/settings/ShortcutPreferencesPanel.vue — 5 处

| 行 | hex | 声明 |
|---|---|---|
| 166 | `#182236` | `color:#182236` |
| 166 | `#748099` | `color: #748099` |
| 167 | `#2563eb` | `color:#2563eb` |
| 167 | `#fff` | `color: #fff` |
| 167 | `#1d4ed8` | `background:#1d4ed8` |

### user-web/features/execution-v3/components/RepeatedToolCallGroup.vue — 5 处

| 行 | hex | 声明 |
|---|---|---|
| 43 | `#2563eb` | `outline:2px solid #2563eb` |
| 44 | `#94a3b8` | `stroke:#94a3b8` |
| 50 | `#2563eb` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |
| 50 | `#93c5fd` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |
| 50 | `#2563eb` | `background:linear-gradient(100deg,#2563eb 16%,#93c5fd 38%,#2563eb 60%)` |

### admin-web/components/models/ModelGroupMemberRow.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 280 | `#366aff` | `border-color: #366aff` |
| 281 | `#fff` | `color: #fff` |
| 282 | `#366aff` | `background: #366aff` |
| 282 | `#366aff` | `border-color: #366aff` |

### admin-web/components/setup/SetupSearchStep.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 123 | `#9bb5f4` | `border-color: #9bb5f4` |
| 128 | `#fff` | `color: #fff` |
| 131 | `#e3eaf4` | `border: 1px solid #e3eaf4` |
| 135 | `#c2413d` | `color: #c2413d` |

### admin-web/views/models/ModelsPage.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 1276 | `#fff` | `color: #fff` |
| 1380 | `#366aff` | `border-color: #366aff` |
| 1399 | `#366aff` | `background: #366aff` |
| 1400 | `#fff` | `color: #fff` |

### user-web/components/browser/BrowserMiniView.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 133 | `#22c55e` | `background: #22c55e` |
| 133 | `#dcfce7` | `box-shadow: 0 0 0 3px #dcfce7` |
| 142 | `#2563eb` | `outline: 2px solid #2563eb` |
| 148 | `#fff` | `color: #fff` |

### user-web/components/code/WorkspaceContextPicker.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 168 | `#2563eb` | `outline:2px solid #2563eb` |
| 168 | `#fff` | `border: 1.5px solid #fff` |
| 168 | `#22c55e` | `background: #22c55e` |
| 168 | `#e2e8f0` | `box-shadow:0 0 0 1px #e2e8f0` |

### user-web/components/desktop/DesktopUpdateIndicator.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 80 | `#93c5fd` | `outline:2px solid #93c5fd` |
| 91 | `#fff` | `color: #fff` |
| 93 | `#1e3a5f` | `background: #1e3a5f` |
| 97 | `#334155` | `background: #334155` |

### user-web/research/ResearchPage.vue — 4 处

| 行 | hex | 声明 |
|---|---|---|
| 122 | `#1f2329` | `color: var(--text-1, #1f2329)` |
| 125 | `#646a73` | `color: var(--text-3, #646a73)` |
| 134 | `#fff` | `color: #fff` |
| 144 | `#d83931` | `color: #d83931` |

### admin-web/components/settings/SandboxStatusPanel.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 68 | `#64748b` | `color: #64748b` |
| 70 | `#e2e8f0` | `border: 1px solid #e2e8f0` |
| 73 | `#64748b` | `color: #64748b` |

### admin-web/components/setup/SetupDeploymentStatus.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 135 | `#f2a32b` | `background: #f2a32b` |
| 136 | `#27b386` | `background: #27b386` |
| 137 | `#748097` | `color: #748097` |

### admin-web/views/auth/InviteAcceptPage.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 208 | `#366aff` | `background: linear-gradient(145deg, #366aff 0%, #5d86ff 100%)` |
| 208 | `#5d86ff` | `background: linear-gradient(145deg, #366aff 0%, #5d86ff 100%)` |
| 209 | `#fff` | `color: #fff` |

### admin-web/views/knowledge/KnowledgeDocumentPreviewPage.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 1060 | `#fff` | `border: 1px solid #fff` |
| 1063 | `#fff` | `color: #fff` |
| 1345 | `#fff` | `color: #fff` |

### user-web/components/code/GitBranchSelector.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 128 | `#dbeafe80` | `box-shadow:0 0 0 3px #dbeafe80` |
| 128 | `#dbeafe` | `box-shadow:0 0 0 3px #dbeafe` |
| 128 | `#fff` | `color: #fff` |

### user-web/components/desktop/DesktopWindowChrome.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 272 | `#bfdbfe` | `outline:2px solid #bfdbfe` |
| 275 | `#fff` | `border: 1px solid #fff` |
| 275 | `#fff` | `color: #fff` |

### user-web/components/execution/ToolApprovalPrompt.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 74 | `#2563eb` | `outline:2px solid #2563eb` |
| 78 | `#fff` | `color: #fff` |
| 80 | `#fff` | `border-top-color: #fff` |

### user-web/components/knowledge/KnowledgeDetail.vue — 3 处

| 行 | hex | 声明 |
|---|---|---|
| 104 | `#edf0f5` | `border-top:1px solid #edf0f5` |
| 104 | `#edf0f5` | `border-bottom:1px solid #edf0f5` |
| 104 | `#8a94a5` | `color:#8a94a5` |

### admin-web/components/ContinuousPdfPreview.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 253 | `#fff` | `color: #fff` |
| 253 | `#d7deea` | `border: 1px solid #d7deea` |

### admin-web/components/search-provider/SearchProviderGuide.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 30 | `#dbe6f7` | `border: 1px solid #dbe6f7` |
| 40 | `#8a5a12` | `color: #8a5a12` |

### user-web/components/MySkillsPage.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 939 | `#fff` | `border: 1px solid #fff` |
| 1076 | `#fff` | `color: #fff` |

### user-web/components/browser/RecordingReviewDialog.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 133 | `#fff` | `color: #fff` |
| 135 | `#bfdbfe` | `outline: 3px solid #bfdbfe` |

### user-web/components/code/CodeTaskChangeCard.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 74 | `#dfe5ed` | `border: 1px solid #dfe5ed` |
| 75 | `#14532d` | `background: #14532d` |

### user-web/components/code/GitPublishStatus.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 42 | `#9a3412` | `border-color: #9a3412` |
| 42 | `#fed7aa` | `color: #fed7aa` |

### user-web/components/knowledge/PdfDocumentViewer.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 230 | `#fff` | `color: #fff` |
| 230 | `#d7deea` | `border: 1px solid #d7deea` |

### user-web/components/skills/SharedWithMePanel.vue — 2 处

| 行 | hex | 声明 |
|---|---|---|
| 157 | `#e4e9f2` | `border: 1px solid #e4e9f2` |
| 165 | `#8490a3` | `color: #8490a3` |

### admin-web/components/setup/SetupCompleteStep.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 45 | `#fff` | `color: #fff` |

### admin-web/views/position-roles/RoleCapabilityEditor.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 73 | `#667085` | `color: #667085` |

### admin-web/views/profile/ProfilePage.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 411 | `#fff` | `color: #fff` |

### admin-web/views/skills/SkillConfigPage.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 4138 | `#fff` | `color: #fff` |

### admin-web/views/tools/ToolEditPage.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 2389 | `#0f172a` | `background: linear-gradient(90deg, rgba(64, 109, 246, 0.1) 0, rgba(64, 109, 246,` |

### user-web/components/ChatWindow.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 2905 | `#fff` | `color: #fff` |

### user-web/components/MemoryViewTabs.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 27 | `#fff` | `color: #fff` |

### user-web/components/MyKnowledgePage.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 169 | `#e5484d` | `background:#e5484d` |

### user-web/components/browser/BrowserTabs.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 58 | `#93c5fd` | `box-shadow: inset 0 0 0 2px #93c5fd` |

### user-web/components/browser/BrowserTestButton.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 42 | `#bfdbfe` | `outline: 2px solid #bfdbfe` |

### user-web/components/code/BranchContextPicker.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 98 | `#93c5fd` | `outline:2px solid #93c5fd` |

### user-web/components/code/ProjectWorkspacePanel.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 39 | `#3b82f633` | `background:#3b82f633` |

### user-web/components/code/WorkspaceChoiceList.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 50 | `#2563eb` | `outline:2px solid #2563eb` |

### user-web/components/code/WorkspaceFileBrowser.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 44 | `#ffedd5` | `color: #ffedd5` |

### user-web/components/code/WorkspaceFilePreview.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 39 | `#ffedd5` | `color: #ffedd5` |

### user-web/components/desktop/DesktopToolTabBar.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 71 | `#93c5fd` | `outline:2px solid #93c5fd` |

### user-web/components/knowledge/KnowledgeDirectoryTree.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 69 | `#fff` | `color: #fff` |

### user-web/components/knowledge/PersonalKnowledgePreview.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 79 | `#fff` | `background:#fff` |

### user-web/components/scheduled-tasks/ScheduledTaskPage.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 680 | `#3b82f6` | `color: #3b82f6` |

### user-web/components/skills/SkillShareDialog.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 179 | `#18233b` | `color: #18233b` |

### user-web/components/skills/SkillShareInstallDialog.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 101 | `#101828` | `color: #101828` |

### user-web/components/skills/SkillViewTabs.vue — 1 处

| 行 | hex | 声明 |
|---|---|---|
| 25 | `#fff` | `color: #fff` |
