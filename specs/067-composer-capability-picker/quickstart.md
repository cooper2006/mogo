# Quickstart: 会话内能力选择器（067-composer-capability-picker）

**Feature**: `specs/067-composer-capability-picker/spec.md`

## 背景

066 只交付默认值层（偏好 + 会话基线 + 轮级合并），会话过程中无法临时改能力。本特性在输入区 ⊕ 菜单新增「本轮能力」组：插件（多选）/ 知识（模式 + 库范围）/ 技能 / 本体（全部 or 指定）/ 记忆检索范围（单选）。

**作用域仅本轮**：不写回偏好，也不写回会话基线；下一轮自动回落基线。

## 变更摘要

| 项 | 要点 |
|---|---|
| R-1 | 请求体**顶层**新增 `selectedPluginIds` / `ontology{scope,ids}` / `memoryScope`（不进 `output_spec`；`knowledgeBaseIds` 沿用既有字段） |
| R-2 | 新增 `capability_preferences/turn_selection.py`：`TurnCapabilitySelection` + 归一化；空选择时 `turn_context()` 返回 `{}`（零回归） |
| R-3 | compiler 多值并集（基线 eager ∪ 轮级选中）并静默剔除不可见插件；`selected_plugin_id` 单值与 `PermissionError` 原样保留（065 零回归） |
| R-4 | 记忆范围在可见集**之后**收窄（绝不扩面）；本体 `scope=selected` 与 `visible_ontology_ids` 求交 |
| R-5 | 前端 `useComposerCapabilities.ts` + `ComposerCapabilityPanel.vue`；`toPayload()` 只带与基线不同的键，发送后 `restoreBaseline()` 回落 |

## 快速验证

```bash
# 单测（含本特新增的 test_turn_selection.py 18 项）
cd services/chat-api
./.venv/bin/python -m pytest tests/capability_preferences -q      # 111 passed

# 前端类型与构建
cd ../../apps/user-web
./node_modules/.bin/vue-tsc --noEmit
./node_modules/.bin/vite build
```

页面走查（`http://localhost:3000`，需真实账号登录）：

1. 新建会话 → 点 ⊕ → 应有两组：「上传」（上传图片 / 上传文档 / 仅基于内部知识）与「本轮能力」（插件 / 知识 / 技能 / 本体 / 记忆），底部提示「下一轮回到默认」。
2. 插件面板默认勾选 = 会话基线 `plugins.enabled`；取消其中 1 个，记忆切「项目记忆」。
3. 发送后在 DevTools 里看 `POST /askai-api/api/chat/completions` 请求体：应出现 `selectedPluginIds`（剩余项）与 `memoryScope:"project"`；`ontology` / `knowledgeBaseIds` 未改选时不出现。
4. 再发一条：上述两键**消失**（回落基线）；未改选时请求体键集合应与改动前完全一致（`modelId` / `knowledgeQaEnabled` / `timezone` / `messages` / `output_spec`）。
5. 换租户或换身份：选择清空（T-014）。

> **已知留白**（见 `tasks.md`）：T-008 记忆范围生效侧专项单测、T-012 chip 溢出折叠（`ComposerSelections.vue` 仍无引用）、T-003 页面级结构化日志子项。门户资产包（用户原话「资产」）为 Non-Goals；本体（ontology）在对话链路目前只有 `/business-index/search` 消费，面板选择对对话检索本身不生效。
