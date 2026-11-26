# 普通用户会话能力结合设计（MOGO 版 · 用户偏好方案）

> 蓝本：`movo_origin/SESSION_CAPABILITY_PREFERENCES_DESIGN.md`（movo 项目版）。
> 本文档基于 **MOGO 仓库当前代码**（`services/chat-api` / `apps/user-web`）逐条核实后改写；
> 与 movo 版的核心差异在 §1、§5、§13：MOGO 已上线记忆（017）、本体（030）、
> 资产门户（037）、数字员工（051）、广场（053）、编排（039）等能力面，
> movo 版均未覆盖，本文一并纳入设计边界。

## 1. 背景与问题

普通用户登录后发起会话时，系统已具备完整"能力运行时"，但**会话记不住用户为它选了哪些能力**：

- 技能（`selected_skill_id`）、知识库（`knowledgeBaseIds`）、记忆检索（`knowledge_qa_enabled`）都是每轮 `turn` 临时传入，关掉页面即丢失。
- 插件按"用户安装 + enabled"全量进 profile；命令选择是 turn 级不透明引用（`dsh_plugin_command:<installation_id>:<command>`，见 `dsh_runtime/profile/plugin_command_selection.py`），会话本身不保存选择。
- 工具没有独立选择入口，由技能/插件/岗位策略在编译期汇聚。

**MOGO 独有面同样没有"我的默认"表达**：

- **记忆（017）**：三范围 personal/project/department；检索走 `knowledge.search` 工具内置的 `progressive_memory_retrieval`（`enterprise_capabilities/runtime/adapters.py`），当前按 `resolve_viewer_from_identity` + 员工档案 `memory_scope` 决定可见面，**用户无法表达"我希望会话默认带上项目记忆"**；会话结束自动沉淀（`memory/sediment.py` L0/L1/L2）不可关。
- **本体（030）**：授权写入口仍只在管理端（`/api/v1/ontology-grants/mine` 端用户只读）；"我的本体"页展示的是当前用户被授予的本体，但普通用户不能从这些授权本体里挑"我常用/本轮用哪些"并落盘。检索侧 `business_semantic_index.py:178` 已有 `visible_ontology_ids` 过滤入参（默认 None 不过滤，enforce 由调用方决定）。
- **资产门户（037）/ 广场（053）**：申领开通的是资源可见性（`permission_grants`），不是会话能力；"我常用的技能/员工"没有快捷入口。
- **数字员工（051）**：建会话带 `employee_id` 会把档案快照物化进会话文档（KB 并集、`memory_scope`、`model_config`、harness），但与岗位策略取交集后行为对用户不透明，且**没有"我下次默认用哪个员工"的偏好表达**。

结果：用户每次新会话都要重新挑一遍技能、知识库、记忆范围、员工，体验割裂；没有一个统一地方表达"我这个用户常用什么"。

## 2. 目标与非目标

**目标**

1. 以**用户偏好**（跨会话生效）表达普通用户常用的技能、插件、知识库范围、记忆范围与沉淀开关、默认员工、工具开关，以及从授权本体中选出的常用本体范围。
2. 新建会话时自动把用户偏好注入为会话能力基线，后续轮次默认带上。
3. 支持会话内临时覆盖（`turn` 级）与显式钉选（会话级），并把常用组合一键提升为用户偏好。
4. 复用现有 `RuntimeProfileSnapshot` 编译与执行链路，不新建第二套运行时。
5. 全程遵守普通用户权限边界：编译期过滤 + 执行期二次鉴权。

**非目标**

- 不改变管理端的组织级能力管理、本体授权写入口（admin-api）。
- 不改变知识的检索/RAG 实现与引用持久化位置（§13 假设）。
- 不改变技能包、插件包、门户资产的安装与升级流程，只消费它们的 catalog 结果。
- 不把"本体授权"变成用户可写项——授权仍归管理端（admin-api）；用户侧落盘的是**从授权本体中做出的选择**（§5.1 `ontology` 段），不是授权行本身。

## 3. 现状（基于 MOGO 代码核实）

| 域 | 现状载体 | 关键路径 |
|---|---|---|
| 会话 | `chat_sessions`（无能力字段；可选 `employee_id` 物化档案） | `api/endpoints/sessions.py:89-91,683-701`；`services/session_persistence_service.py:355-420` |
| 运行时绑定 | `agent_kernel_bindings`，per-conversation + `current=True` 部分唯一索引 | `dsh_runtime/bindings/repository.py:16-148` |
| Profile 载体 | `RuntimeProfileSnapshot`（`tools/skills/plugins/writing_styles/...`，无 `deferred_plugins` 字段） | `dsh_runtime/profile/models.py:15-41` |
| 技能 | `MongoSkillCatalog.list_enabled`（个人 + 组织 + 资源 ACL + 岗位策略） | `dsh_runtime/profile/skills/catalog.py:22-80` |
| 工具 | `ToolProfileCompiler`（外部工具 + 内部 capability + 岗位策略 `allows_internal`） | `dsh_runtime/profile/tools.py:78-160` |
| 插件 | `dsh_plugin_installations`（`owner_user_id` 个人/组织；按 `name` 去重，个人优先）；命令选择 turn 级不透明引用 | `dsh_runtime/profile/plugins.py:12-51`；`dsh_runtime/profile/plugin_command_selection.py:37-52` |
| 岗位策略 | `EffectiveEmployeePolicy`（capability 五键 + tool/skill 白名单） | `governance/position_policy.py:11-65`；`EmployeePolicyResolver.resolve` |
| 记忆 | `memory` 集合，三范围 personal/project/department；检索入口 `knowledge_search` 内 `progressive_memory_retrieval`；会话结束 `sediment_session_end` L0/L1/L2 | `app/memory/{store,scope,retrieval,sediment}.py`；`enterprise_capabilities/runtime/adapters.py:85-135` |
| 本体 | 端用户 `/api/v1/ontology-grants/mine` 只读（tenant 兜底 + user 自身）；运行时 `visible_ontology_ids(tenant,user)` 四态展开含 org/role、fail-closed；检索过滤键 `visible_ontology_ids` 默认 None 不过滤；用户本体选择无持久化 | `api/endpoints/ontology_grants.py`；`services/ontology_permission.py:106,336`；`services/business_semantic_index.py:178-231` |
| 门户/广场 | `portal_listings` + `portal_requests` + `permission_grants`；广场模板只读查询 | `services/portal/{listings,requests}.py`；`api/endpoints/{portal,plaza_templates}.py` |
| 数字员工 | `employees` 档案；建会话绑定后快照物化（KB 并集 / memory_scope / model_config / harness），与岗位策略交集 | `employees/{model,injection,session_binding}.py`；`api/endpoints/dsh_chat.py:285-325` |
| 身份 | `end_users` + token → `ApiPrincipal(end_user)`；`_assert_end_user_scope` 校验自报身份 | `api/principal.py:68,188-208` |

**关键结论**

1. 能力不挂在 `chat_sessions` 文档上（员工档案快照除外），而在 per-conversation 的 binding/profile。本设计只在 binding 之前补一层"用户偏好"，不改会话主文档结构。
2. **修正 movo 版两处与 MOGO 不符的口径**：
   - MOGO 的 `RuntimeProfileSnapshot` **没有** `deferred_plugins` 字段（movo 版引用了该字段）；插件全量 enabled 进 profile，"deferred" 语义在 MOGO 无运行时支撑，见 §13 假设 3。
   - 插件"按会话单选"在 MOGO 实为 **turn 级命令引用**（`selected_command_id`），不存在会话级 `selected_plugin_scope` 字段；§6 的插件行按此改写。

## 4. 核心设计决策

### 4.1 能力来源五级优先级（低 → 高）

```
L1 岗位策略 agentPolicy        硬上限，不可被任何选择覆盖
L2 用户偏好 user preferences   跨会话基线（本方案新增）
L2.5 员工档案 employee snapshot 会话创建时物化（051 既有，KB 并集/memory_scope/model_config）
L3 会话绑定 conversation binding 会话级覆盖，新建时初始化自 L2
L4 本轮 turn 入参 ChatRequest   临时覆盖，最高优先，不落盘
```

- L1 在编译期最先过滤，被禁止的能力根本不进入 `RuntimeProfileSnapshot`。
- L2 是私人数据，不随会话分享；`employee`、`memory`、`model` 偏好只表达"下次默认"，不改变 L1 上限。
- L2.5 与 L2 的关系（MOGO 特有）：员工档案是**会话级**物化快照，偏好里的 `employee.default_employee_id` 在**建会话时**解析为档案并走既有 `bind_employee_to_session` 链路（零回归约束：未声明员工的会话行为不变，`employees/injection.py` FR-003）。偏好变更不回溯已建会话（与 §4.3 一致）。
- L3 是可分享的会话运行时状态，协作者看到的是会话绑定，不是某人的偏好。
- L4 用于"这次先换个技能试试""@一个材料"，不改变持久状态。

### 4.2 为什么工具不做独立绑定

与 movo 版一致：工具可用集合是「技能 `capability_refs` + 插件工具契约 + 岗位策略」的函数结果，单独存一份会与用户权限状态不同步。工具只在编译期汇聚，执行期由 `ToolGatewayClaims`（TTL 900s，`dsh_runtime/tool_gateway/token.py:14-30`）二次校验。偏好里仅保留 `tool_overrides` 作为**关闭某些默认工具**的减法开关，不提供加法授权。

### 4.3 偏好更新对已有会话的影响

默认**不回溯**：已建会话保留自己的 binding 副本。会话面板提供显式"同步最新偏好"动作（等价于用当前 L2 覆盖 L3），可撤回（保留旧 binding 快照）。员工档案例外：会话物化时即固定快照，偏好里 `default_employee_id` 变更不影响已建会话，与 FR-003 零回归一致。

### 4.4 MOGO 独有能力的纳入方式

| 能力 | 纳入方式 | 理由 |
|---|---|---|
| 记忆 017 | 偏好**可写**：`memory.scope`（personal/project/department）+ `memory.sedimentation`（bool） | 记忆是用户私人资产，"我希望会话默认带上项目记忆"是偏好语义；但可见性判定仍走 `visible_to` + 项目成员（049）服务端解析，偏好只选"我的哪个范围"，不能提权 |
| 本体 030 | 偏好**可写（选择，不是授权）**：`ontology.mode`（`all_visible`/`selected`）+ `ontology.selected_ids`（授权本体子集） | "我的本体"下已授权本体可由用户挑选常用/默认范围并落盘；授权写入仍归管理端；检索过滤键已就绪（`business_semantic_index.py:178`），enforce 开关由 P4 决定（§13 假设 4） |
| 门户/广场 037/053 | 不进偏好；偏好 API 返回的 catalog 段标注"来自门户开通"来源 | 门户管理的是资源可见性，不是会话能力；避免两套可见性口径 |
| 数字员工 051 | 偏好**可写**：`employee.default_employee_id`（可选，空 = 不用员工） | "下次默认用某员工"是明确的偏好语义；解析走既有 `resolve_bindable_employee` + 档案交集，不新建鉴权路径 |

## 5. 数据模型

### 5.1 `user_capability_preferences`（新增集合）

```javascript
{
  _id: ObjectId,
  tenant_id: String,        // main_id
  user_id: String,
  skills: [
    { skill_id: String, source: "personal" | "org", invocable: Boolean }
  ],
  plugins: [
    { installation_id: String }        // MOGO：无 deferred 运行时（§13 假设 3），mode 省略
  ],
  knowledge: {
    base_ids: [String],     // 默认知识库范围，空表示全部可见
    qa_enabled: Boolean
  },
  memory: {
    scope: "personal" | "project" | "department",  // 默认 personal（与 resolve_default_scope 现状一致）
    sedimentation: Boolean                        // 会话结束自动沉淀开关，默认 true（现状行为）
  },
  employee: {
    default_employee_id: String   // 空串 = 不绑定员工（现状）
  },
  model: {
    default_model_instance_id: String   // 空串 = 租户默认（现状）
  },
  tool_overrides: [
    { capability_ref: String, enabled: Boolean }   // 仅允许 enabled: false
  ],
  ontology: {
    mode: "all_visible" | "selected",              // 默认 all_visible
    selected_ids: [String]                         // ontology_uri；mode=selected 时为可见授权子集
  },
  version: Number,
  updated_at: Date
}
```

- 唯一索引：`(tenant_id, user_id)`。
- 无偏好文档时按空偏好处理（等价当前行为：全部已启用能力 + 员工/记忆取现状默认）。
- 所有 id 写入与编译期都要过对应 catalog 的 `list_enabled` / `resolve_bindable_employee` 校验；失效引用静默跳过并在 UI 标记，`memory.scope` 非法值回退 `personal`。
- `ontology` 保存的是**用户选择**，不是授权行：`selected_ids` 去重、非空；候选来自"我的本体"页 `visible=true` 的授权本体（`ontologyId` / `ontology_uri`），写入时服务端再用 `visible_ontology_ids(tenant_id, user_id)`（四态展开、fail-closed）校验子集关系，越权返回 422。
- 授权变更不回写偏好；授权被撤销后，存量 `selected_ids` 在生效点与该用户的当前可见集合求交剔除，UI 标记"已失效"，不会因偏好残留而恢复访问。
- `mode=all_visible` 表示"当前全部可见授权本体"，`selected_ids` 必须为空；`mode=selected` 表示只使用 `selected_ids`。二者都不改变管理端授权，且只能收窄、不能扩面。

### 5.2 `conversation_capability_bindings`（新增集合）

```javascript
{
  _id: ObjectId,
  tenant_id: String,
  conversation_id: String,
  owner_user_id: String,
  from_preference_version: Number,   // 初始化自哪个偏好版本，用于"有更新"提示
  skills:   [{ skill_id, source, pinned: Boolean }],
  plugins:  [{ installation_id }],
  knowledge:{ base_ids: [String], pinned_references: [String] },
  memory:   { scope: String, sedimentation: Boolean },
  employee: { employee_id: String },  // 与会话文档 employee_profile 快照对齐的"选择"维度
  model:    { default_model_instance_id: String },
  tool_overrides: [{ capability_ref, enabled }],
  ontology: { mode: String, selected_ids: [String], pinned: Boolean },  // L2 初值 + L3 显式钉选
  updated_at: Date
}
```

- 唯一索引：`(tenant_id, conversation_id)`。
- 与 `agent_kernel_bindings` 平行存在：前者表达"选了什么"，后者表达"跑在哪个 runtime"。两者都按会话维度，互不替代。
- `employee` 字段与 `chat_sessions.employee_profile`（051 既有物化快照）的关系：binding 存"选了哪个"，会话文档存"物化结果"；P1/P2 期 binding 仅在偏好注入时写，不改 051 既有链路（零回归硬约束），P4 再评估是否收敛。
- `ontology.pinned=true` 表示用户在本会话显式钉选过本体范围（与从 L2 静默继承区分）；用户选择 L4 临时切换不写 binding，因此 `pinned` 不变。生效值仍须与当前 `visible_ontology_ids` 求交。

### 5.3 与现有模型的关系

```
end_users ──1:1── user_capability_preferences
                          │ 新建会话时注入（L2 → L3；employee → 既有 bind_employee_to_session）
                          ▼
chat_sessions ──1:1── conversation_capability_bindings
                          │ 编译期读取
                          ▼
agent_kernel_bindings ←── ModelProfileCompiler.compile ── 产出 RuntimeProfileSnapshot
                          ▲
                          └── 本轮 ChatRequest（L4）合并进来
（记忆检索）knowledge_search 工具内 progressive_memory_retrieval ← binding.memory.scope
（语义检索）business_semantic_index.search ← effective_ontology_ids = selected_ids ∩ visible_ontology_ids（现算）；all_visible 时取全部可见授权
```

## 6. 五类能力的结合方式

| 能力 | 进入会话的方式 | 持久化层级 | 说明 |
|---|---|---|---|
| 知识 | `knowledgeBaseIds` + `knowledge_qa_enabled`（L4）；默认范围来自偏好（L2/L3） | 消息级（引用）/ 偏好级（默认范围） | 服务端逐条鉴权后拼入 prompt；`dsh_chat.py:322` 既有员工 KB 并集逻辑保留，偏好 KB 并入同一并集 |
| 技能 | `selected_skill_id`（L4）→ 偏好/binding → `turn_context` | 偏好级 + 会话级 | 能力来自 `MongoSkillCatalog.list_enabled`（个人/组织/ACL/岗位策略四道过滤），以 `capability_ref` 引用工具 |
| 插件 | 全量 enabled 进 profile；命令 turn 级引用 `selected_command_id`（`dsh_plugin_command:` 不透明 id） | 安装级（enabled）+ 偏好级（常用集合标记） | MOGO 无"按会话单选"运行时；偏好的 `plugins` 段仅表达"常用/默认展开"，不改 profile 编译结果（§13 假设 3） |
| 工具 | 编译期从技能/插件/岗位策略汇聚 | 编译期（不落盘） | 执行期 `ToolGatewayClaims` TTL 900s 二次校验（`tool_gateway/token.py`）；`tool_overrides` 仅减法 |
| 记忆 | 检索：`knowledge_search` 内 `progressive_memory_retrieval`，viewer 由 `resolve_viewer_from_identity` 服务端解析；偏好 `memory.scope` 决定 L3 默认检索范围；沉淀：`sediment_session_end`，偏好 `memory.sedimentation` 开关 | 偏好级 + 会话级 | 可见性判定不变（`visible_to` + 049 项目成员），偏好只选"我自己的哪个范围"；沉淀关闭时仍保留 002 压缩摘要（不同层） |
| 本体 | `ontology.mode`/`selected_ids` 从 L2 注入 L3；L4 可临时改选；生效时与 `visible_ontology_ids` 求交后传给 `business_semantic_index.search` | 偏好级 + 会话级 | 只能从"我的本体"已授权本体中选择并落盘；授权写入仍归管理端；授权撤销后自动剔除，不报错也不扩权；P1-P3 不改 `search` 默认 None（§6.2） |

### 6.1 对话框能力选择交互（加号菜单）

> **交互形态参考**用户提供的截图（对话框输入区"+"分组菜单 + 已选能力 chip 行 + 输入区上方身份/模式选择器）。
> 截图仅作**交互形态**参考，具体条目按 MOGO 现有能力面落地，不照搬截图内容
> （截图的 Compare chat / Export chat / Projects / 输入设置 等管理型入口不进加号菜单，避免与侧边栏重复）。

**现有骨架**（可增量扩展，不推翻）：`apps/user-web/src/components/chat/ComposerAttachmentMenu.vue`（加号菜单，现含图片/文档/知识库三项）+ `ComposerSelections.vue`（已选 chip 行，现含知识库 + 技能）+ `ComposerSkillPicker.vue` + `ComposerModelPicker.vue` + `AppChatPane.vue`（输入区上方选择器）。

**三层写入路径（必须区分，否则 L4 与 L2 混淆）**：

| 用户动作 | 写入层级 | 端点/落盘 | 说明 |
|---|---|---|---|
| 在加号菜单勾选/切换某项 | **L4 本轮覆盖** | `ChatRequest` 入参（`selected_skill_id` / `knowledgeBaseIds` / `knowledge_qa_enabled` / `tool_overrides` / `ontology_scope` 等），**不落盘** | 只影响当前轮；下一轮回落 binding 默认值 |
| 在 chip 上点"钉选到本会话" | **L3 会话绑定** | `PATCH /api/v1/sessions/{id}/capabilities` | 覆写 binding（含 `ontology.pinned=true`）；不影响偏好；协作者可见会话绑定 |
| 在能力面板点"设为我的默认" | **L2 用户偏好** | `PATCH /api/v1/me/capability-preferences`（`version` 乐观锁） | 用当前 L3 覆盖 L2；下一新会话继承 |

**新会话预填链路**：建会话时 L2 → L3 注入（§7 ③，含 `ontology`），chip 行读取 binding 渲染勾选态——用户看到的是"已按你的默认勾好，可临时改"，而不是每次新会话从零开始。

**分组与条目映射**（按 MOGO 实际能力，非截图照搬）：

| 分组 | 条目 | 落地层级 | 约束 |
|---|---|---|---|
| 附件 | 图片 / 文档（现有） | L4 消息级 | 走既有上传链路 |
| 检索 | 联网搜索（`external_search` / `progressive_research`）、知识库范围（`knowledgeBaseIds`）、**记忆范围（MOGO 独有，personal/project/department）**、**本体范围（MOGO 独有，从"我的本体"授权项选择）** | L4 / L3 默认来自偏好 | 记忆/知识库/本体可见性均走服务端判定（`visible_to` / 049 项目成员 / catalog / `visible_ontology_ids`），勾选不提权；岗位策略 L1 禁止的项不显示勾选态 |
| 执行 | 技能（`selected_skill_id`）、浏览器/电脑操作（`browser.task@v1` / 执行位置）、**工具开关（减法）** | L4 / L3 | 工具勾选详见下方硬约束① |
| 身份 | **数字员工（MOGO 独有）**——置于输入区上方选择器（对应截图"Approve for me"位置） | L2.5 会话级物化快照 | 切换员工会重建会话绑定语义，属会话级动作，不进本轮 `turn` 入参 |

**三条硬约束**：

1. **工具勾选是减法，不是加法**：MOGO 的 `tool_overrides` 只允许 `enabled:false`（§5.1 / §9.4），偏好与菜单都不能提供"启用某工具"的加法授权。因此工具分组的 UI 语义是"本轮关闭哪些默认工具"，选项呈现为**默认常开 + 可关闭**，而非截图的"默认关闭 + 勾选启用"；反向勾选（试图启用）在 API 层 422 拒绝。
2. **本体是授权约束下的选择，不是自我授权**：授权写入口仍在管理端（030 FR-024）；用户在"我的本体"下勾选的是自己常用/本轮使用的本体范围，**可以落盘**。候选只取自该页 `visible=true` 的授权本体；服务端写入时再用 `visible_ontology_ids(tenant_id,user_id)` 校验子集，未授权项 422。加号勾选 = L4 本轮、chip 钉选 = L3 会话、"设为我的默认" = L2 偏好。授权撤销后生效点与当前可见集合求交剔除，UI 标失效，不自动扩权。
3. **入口分工**：加号菜单 = L4 本轮；chip pin = L3 会话；能力面板/设为默认 = L2 偏好；数字员工 = L2.5 会话级物化。四者同屏但写入路径不同，UI 文案须区分"本次 / 本会话 / 我的默认 / 该员工"。

### 6.2 本体选择的生效口径（MOGO 独有）

- **候选集合（UI）**：`GET /api/v1/ontology-grants/mine` 返回 `visible=true` 的本体（tenant 兜底 + user 自身），这就是"我的本体"下用户可操作的授权本体；该端点继续保持只读，不提供授权写入。
- **鉴权集合（服务端）**：写入与生效时以 `visible_ontology_ids(tenant_id, user_id)` 为准（展开 org/role、fail-closed）。`/mine` 的可见项是其子集，用户选得多也不会越权；org/role 授权的本体如需出现在"我的本体"列表，是 030 展示范围的独立演进，不在本方案内。
- **生效值**：
  ```
  mode=all_visible → effective_ontology_ids = 当前 visible_ontology_ids
  mode=selected    → effective_ontology_ids = selected_ids ∩ 当前 visible_ontology_ids
  无偏好/binding   → mode=all_visible，P1-P3 不向 search 传参（维持现状 None）
  ```
- **写入路径**：L4 `ontology_scope` 随 `ChatRequest` 传，不落盘；L3 写 `binding.ontology`（`pinned=true`）；L2 写 `preferences.ontology`。三层都走同一套子集校验。
- **撤销与刷新**：管理端撤销授权后不回写用户偏好；下一次读取/编译按当前可见集合求交，失效 id 在 UI 标灰但保留选择，便于授权恢复后恢复用户原意（仍不自动提权）。

## 7. 端到端时序

```
① 登录
   POST /auth/login → token → resolve_session_user → ApiPrincipal(end_user, main_id, userId)
   body 自报身份不可信，_assert_end_user_scope 校验作用域（api/principal.py:68）

② 读取偏好
   GET /api/v1/me/capability-preferences → 偏好文档 + 可用能力目录（catalog 交集）
        + ontology.available（/mine 中 visible=true 的授权本体）
        + ontology.mode / selected_ids（用户选择，失效项标记）

③ 新建会话
   POST /api/v1/sessions（可选 employee_id；偏好有 default_employee_id 且请求未指定时
        由服务端解析——用户自报 body 的 employee_id 仍走既有 resolve_bindable_employee）
   → session_persistence_service.create_session（既有）
   → 既有 bind_employee_to_session 链路（051，未声明员工零回归）
   → capability_preference_service.init_binding(conversation_id, prefs)
   → 写入 conversation_capability_bindings（L2 快照，含 memory/employee/model/ontology）

④ 每轮对话
   POST /api/v1/dsh-chat（selected_skill_id / knowledgeBaseIds / knowledgeQaEnabled /
        selected_command_id / modelId / ontology_scope，均为 L4 可选入参）
   → 读取 binding（L3）
   → 合并 L4（未指定项回落 binding，再回落偏好默认语义）
   → turn_admission 校验 selected_skill_id / plugin 命令 / knowledge refs
   → ModelProfileCompiler.compile(tenant, user, model_instance_id, selection, agent_policy)
        ├─ ToolProfileCompiler.compile   （L1 岗位策略 + ACL 过滤）
        ├─ SkillProfileCompiler.compile  （L1+L2/L3 过滤）
        ├─ MongoPluginCatalog.list_enabled（全量 enabled，个人优先）
        └─ knowledge scope 注入（binding.knowledge.base_ids ∪ 员工 KB ∪ L4）
   → RuntimeProfileSnapshot → publish 到 agent_kernel_bindings → kernel 执行
   （检索期）knowledge_search 内记忆候选按 binding.memory.scope 取范围；
   business_semantic_index 按 effective_ontology_ids = selected_ids ∩ visible_ontology_ids 过滤（P4 才 enforce；P1-P3 保持 None）

⑤ 执行期
   EnterpriseToolService._authorize（enterprise_capabilities/tools/service.py:497）
   ToolGatewayClaims 绑定 tenant/user/profile/tool_names（TTL 900s）
   插件命令调用前再过一次 list_enabled + availability（plugin_command_selection.py:37）

⑥ 沉淀
   用户点"设为我的默认" → PATCH /api/v1/me/capability-preferences（用当前 L3 覆盖 L2）
   会话结束 → sediment_session_end（memory.sedimentation=true 时 L0/L1/L2；false 仅 002 摘要）
```

## 8. API 草案

所有端点挂 `require_end_user_principal`，并在 handler 内调用 `_assert_end_user_scope` 校验 `userId/mainId` 与 token 身份一致（与 037/030 既有口径一致：tenant_id 一律取自会话，不接受外部指定）。前缀按 MOGO 现行 `app.include_router(..., prefix="/api/v1")` 惯例挂到 `app/main.py`（`sessions.router` 同款注册处，`main.py:347` 附近）。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/me/capability-preferences` | 读偏好；返回可用能力目录（已与 L1 求交）+ `ontology.available`（"我的本体"中可见授权项）+ `ontology.mode/selected_ids`（含失效标记） |
| `PATCH` | `/api/v1/me/capability-preferences` | 更新偏好；`version` 乐观锁；非法/失效 id 返回 422 并列出原因 |
| `GET` | `/api/v1/sessions/{id}/capabilities` | 读会话能力合并视图（含 `from_preference_version` 与失效标记） |
| `PATCH` | `/api/v1/sessions/{id}/capabilities` | 会话级覆盖/钉选；不影响偏好；不触碰 `employee_profile` 物化快照（051 链路不变） |
| `POST` | `/api/v1/sessions/{id}/capabilities/sync-preferences` | 用当前偏好覆盖会话绑定（可撤回，保留旧快照） |
| `POST` | `/api/v1/sessions/{id}/capabilities/promote` | 把会话当前选择写入用户偏好（"设为我的默认"） |

`PATCH` 请求体采用整段替换 + `version` 乐观锁，避免增量合并的歧义：

```json
{
  "version": 3,
  "skills": [{ "skill_id": "docx", "source": "org" }],
  "plugins": [{ "installation_id": "65f..." }],
  "knowledge": { "base_ids": ["65a..."], "qa_enabled": true },
  "memory": { "scope": "project", "sedimentation": true },
  "employee": { "default_employee_id": "65b..." },
  "model": { "default_model_instance_id": "" },
  "tool_overrides": [{ "capability_ref": "browser.task@v1", "enabled": false }],
  "ontology": { "mode": "selected", "selected_ids": ["https://example.org/ontology#device"] }
}
```

校验规则：
- `memory.scope` 只能是三枚举值，且该范围对当前用户有效（project 需有 049 项目成员身份，department 需有部门归属），否则 422。
- `employee.default_employee_id` 必须过 `resolve_bindable_employee`（状态 active + 租户内），否则 422。
- `model.default_model_instance_id` 必须过 `ModelAccessPolicy.resolve_model_id`，否则 422。
- `tool_overrides` 仅接受 `enabled: false`；`enabled: true` 直接 422（防提权）。
- `ontology.mode` 只能为 `all_visible`/`selected`；`mode=all_visible` 时 `selected_ids` 必须为空。`mode=selected` 时 `selected_ids` 去重后必须全部属于当前用户可见授权集合（服务端以 `visible_ontology_ids(tenant_id,user_id)` 现算），空串/非法/未授权 id 返回 422。`GET /api/v1/ontology-grants/mine` 的既有边界不变：用户读得到"我的本体"，但该端点不提供授权写入；偏好 API 写入的只是用户选择（§6.2）。

**加号菜单三层写入对应的端点**（§6.1）：
- L4 本轮：不调用偏好/会话端点，随 `POST /api/v1/dsh-chat` 的 `selected_skill_id` / `knowledgeBaseIds` / `knowledge_qa_enabled` / `tool_overrides`（本轮关闭项）/ `ontology_scope` 入参传递；服务端按 L1 与本体可见集合过滤后合并，不落盘。
- L3 会话钉选：`PATCH /api/v1/sessions/{id}/capabilities` 整段替换 binding；工具段只接受 `enabled:false`，本体段写 `ontology` 且 `pinned=true`。
- L2 设为默认：`POST /api/v1/sessions/{id}/capabilities/promote` 或 `PATCH /api/v1/me/capability-preferences`（本体写 `ontology.mode/selected_ids`）。
- L2.5 数字员工：走既有 `employee_id` 会话绑定链路（`resolve_bindable_employee` + `bind_employee_to_session`），不新增端点。

## 9. 权限与安全

1. **身份唯一来源**：Bearer token → `resolve_session_user` → `ApiPrincipal`；body 自报的 `userId`/`mainId` 必须过 `_assert_end_user_scope`（`api/principal.py:68`，037/030 已在用的既有口径）。
2. **编译期过滤**：`MongoSkillCatalog` / `ToolProfileCompiler` / `MongoPluginCatalog` 的 `list_enabled` 都按 `(tenant_id, user_id)` 取"组织 + 本人"，个人版本优先；岗位策略禁止的能力剔除。偏好合并发生在这些过滤**之后**，只能收窄、不能扩面。
3. **执行期二次鉴权**：`EnterpriseToolService._authorize`（`enterprise_capabilities/tools/service.py:497`）+ `ToolGatewayClaims`（TTL 900s）+ 审批 once/session。
4. **偏好不可提权**：
   - `tool_overrides` 只允许 `enabled:false`；
   - 技能/插件/知识 id 必须存在于当前用户可见的 catalog，否则拒绝写入；
   - `memory.scope` 不能越过 `visible_to` 与 049 项目成员判定；
   - **本体授权不接受用户写**（030 FR-024 同源）；用户写入的是"从授权本体中选了哪些"，必须 ⊆ `visible_ontology_ids(tenant_id,user_id)`；生效时再求交，撤销授权即失效，不因偏好残留扩权（§6.2）。
5. **分享隔离**：分享会话时协作者读到的是 `conversation_capability_bindings` + 会话物化快照，不含 `user_capability_preferences`（偏好里的 memory/employee 段不随会话分享生效——协作者按自己的 viewer 解析）。
6. **组织级装配仍需 admin**：普通用户只能把"已安装的个人/组织插件、门户已开通的资产"纳入偏好，不能安装组织级插件（`api/endpoints/dsh_plugins.py` 既有边界不变）。

## 10. 生命周期

| 阶段 | 行为 |
|---|---|
| 创建 | 无偏好文档 → 空偏好；有 → 注入 binding，`from_preference_version` 记为当前版本 |
| 更新 | `PATCH` 整段替换 + `version` 递增；并发冲突返回 409 |
| 失效 | 能力被禁用/卸载/升级 → catalog 自然过滤；UI 显示"已不可用"，不主动删 binding 记录；`employee.default_employee_id` 指向已 disabled/archived 员工时按 422 拒绝写入，存量静默跳过 |
| 本体授权撤销 | 不回写偏好/binding；生效时 `selected_ids ∩ visible_ontology_ids` 自动剔除，UI 标"已失效"但不删用户选择；恢复授权后选择可自动恢复生效 |
| 偏好变更 | 已有会话不回溯；面板提示"偏好已更新（v4）"，用户可选同步 |
| 会话删除 | `DELETE /sessions/{id}`（`sessions.py:1502`）级联删除 binding（在既有 chat_messages/execution_logs/session_participants 级联处追加） |
| 用户删除 | 偏好随 `end_users` 清理；binding 随会话级联 |

## 11. 代码改动清单

**chat-api（后端）**

| 文件 | 改动 |
|---|---|
| `app/dsh_runtime/profile/capability_preferences.py` | 新增：偏好 + 会话绑定模型、repository、合并函数（含 memory/employee/model/ontology 段）；本体候选读 `/mine` 口径，写入/生效用 `visible_ontology_ids` 校验并求交 |
| `app/api/endpoints/capability_preferences.py` | 新增：`/api/v1/me/capability-preferences` 与会话能力端点；挂 `require_end_user_principal` + `_assert_end_user_scope`；本体候选复用 `/ontology-grants/mine` 的 `visible=true` 项，写入子集校验调 `visible_ontology_ids` |
| `app/main.py`（sessions.router 注册处，约 `main.py:347`） | 注册新路由（`prefix="/api/v1"`） |
| `app/services/session_persistence_service.py:355-420` | `create_session` 返回后调用偏好注入（binding init；员工走既有 `bind_employee_to_session` 不重复造轮子） |
| `app/api/endpoints/sessions.py:1502-1567` | 删除会话时级联删除 binding（追加在既有级联块） |
| `app/dsh_runtime/chat_service.py:140-230`（prepare_turn） | 读取 binding，合并 L4 后写入 `turn_context`（`knowledge_base_ids` / `knowledge_qa_enabled` / `memory_scope` 默认值） |
| `app/dsh_runtime/profile/compiler.py:33-95` | `compile()` 增加 `selection` 与 `agent_policy` 入参，保持向后兼容（现有调用方不传即零回归） |
| `app/dsh_runtime/turn_admission.py:33,305` | 校验钉选引用（含插件命令引用复用 `require_plugin_command` 口径） |
| `app/enterprise_capabilities/runtime/adapters.py:85-135`（`knowledge_search`） | 记忆检索范围：`binding.memory.scope` 取代/收紧当前 viewer 默认；`sedimentation=false` 时 009 SessionEnd 订阅跳过 017 分层沉淀（保留 002 摘要） |
| `app/services/business_semantic_index.py:178-231` | 生效点：P4 enforce 开启时由偏好/绑定服务传 `effective_ontology_ids`；P1-P3 不改默认 None，零回归 |

**user-web（前端）**

| 文件 | 改动 |
|---|---|
| `src/api/capabilityPreferences.ts` | 新增 API 封装（沿用 `api/memories.ts` 的 `/askai-api` 代理 + `require_end_user_principal` 会话鉴权惯例，不自报 userId/tenantId）；含 `ontology.mode/selected_ids` |
| `src/api/ontologyGrants.ts` | 保持只读语义与 `MyOntologyGrant` 类型；`ontologyId` 作为本体选择的权威 id 来源，不在此模块写偏好 |
| `src/components/MyOntologyPage.vue`（现有只读页） | 在 `visible=true` 的授权本体行增加"设为我的常用/取消默认"，写 L2 `ontology.selected_ids`；不提供授权开关或新增本体 |
| `src/composables/useCapabilityPreferences.ts` | 新增：偏好加载/保存/失效标记状态（含本体失效 id 标灰） |
| `src/components/session/SessionCapabilitiesPanel.vue` | 新增：技能选择、知识库多选、记忆范围/沉淀开关、默认员工/模型、插件常用标记、本体范围选择（`MyOntologyGrant` 类型口径）、"同步偏好"/"设为默认"；本体只列 `visible=true` 的授权项 |
| `src/composables/useChatStream.ts` | 发起会话时带上必要的 L4 入参 |
| `src/api/sessions.ts`（`SessionSummary`，57-104 行） | 类型增加 `capabilitiesVersion` 等轻量字段 |

**对话框能力选择交互（§6.1，增量扩展现有组件，不推翻）**

| 文件 | 改动 |
|---|---|
| `src/components/chat/ComposerAttachmentMenu.vue`（现有，80 行） | 加号菜单扩展分组：附件（现有）/ 检索（联网搜索、知识库范围、记忆范围、**本体范围**）/ 执行（技能、浏览器/电脑操作、工具开关减法）/ 身份（数字员工置于输入区上方选择器）；L1 禁止项不显示勾选态；工具项按"默认常开 + 可关闭"呈现，本体项只列 `visible=true` 授权项（§6.1 硬约束①②） |
| `src/components/chat/ComposerSelections.vue`（现有，64 行） | 已选 chip 行增加"钉选到本会话"动作（→ L3 `PATCH /api/v1/sessions/{id}/capabilities`）；chip 默认值由 binding 渲染（L2→L3 预填） |
| `src/components/chat/ComposerModelPicker.vue`（现有） | 输入区上方身份选择器扩展数字员工入口（L2.5，走既有 `employee_id` 绑定链路，不新增端点） |
| `src/components/session/SessionCapabilitiesPanel.vue`（新增，见上表） | 承载 L2 偏好设置 + L3 钉选 + 本体选择；与加号菜单、"我的本体"页共用能力目录数据源，避免两套口径 |
| `src/composables/useCapabilityPreferences.ts`（新增，见上表） | 同时供能力面板与加号菜单消费：能力目录、失效标记、写入层级（L4/L3/L2）分发 |

**测试**

- `services/chat-api/tests/dsh_runtime/test_capability_preferences.py`：五级合并优先级、失效引用、越权拒绝（含 memory scope 提权尝试、tool_overrides 加法尝试、ontology 未授权 id 422、授权撤销后求交剔除）。
- `services/chat-api/tests/services/test_semantic_search_ontology_filter.py`（既有）：增量验证 `effective_ontology_ids` 传入后命中过滤；空集仍 fail-closed，None 仍保持不过滤。
- `services/chat-api/tests/dsh_runtime/test_plugin_skill_selection.py`（既有）：插件命令引用与偏好的交互不回归。
- `services/chat-api/tests/dsh_runtime/test_conversation_profile_sync.py`（既有）：profile 轮换与 binding 并存不回归。
- `apps/user-web/tests/capability-preferences.test.ts`：面板状态与 API 调用（memory 三枚举值、员工 422、本体只列 `visible=true` + 未授权 id 前端拦截 + 失效 id 标灰）。

## 12. 分阶段实施

| 阶段 | 范围 | 验收 |
|---|---|---|
| P1 存储与 API | 两个集合 + 偏好端点 + 作用域校验 + 各段 422 规则 | 偏好 CRUD、乐观锁、越权 403/422、本体选择落盘与未授权 422、授权撤销后求交剔除 |
| P2 注入与编译 | 建会话注入 binding、`compile()` 合并 L1-L4、记忆检索范围接入 | 新会话无需重选即可用默认能力；未声明员工/无偏好会话零回归（FR-003 硬约束回归测试） |
| P3 前端能力面板 | 用户偏好设置 + 会话能力区（含记忆/员工/本体选择）+ "我的本体"页默认选择入口 | 用户可改默认、可临时覆盖、可一键同步；本体选中项只来自已授权列表 |
| P4 沉淀与加固 | promote/sync、失效标记、级联删除、`sedimentation` 开关接入 009 订阅、ontology enforce 评估 | 偏好更新不破坏进行中会话；失效引用不报错 |

## 13. 假设与开放问题

1. **知识保持消息级引用**（沿用 movo 口径）：偏好只承载默认 `base_ids` 与 `qa_enabled`；逐条 `@引用` 仍按消息持久化。
2. **会话级钉选保留**：偏好是 L2 基线，不是 binding 的替代品；分享与临时覆盖依赖 binding。
3. **插件无 deferred 运行时（MOGO 差异，需在实施前关闭）**：movo 版引用的 `RuntimeProfileSnapshot.deferred_plugins` 与"deferred 插件只发布契约、调用时拉起独立 runtime"在 MOGO 代码中**不存在**（`models.py` 无该字段，`dsh_runtime` 无 deferred 插件概念）。因此偏好的 `plugins` 段本期**不携带 mode**，仅记录"常用安装"；是否做插件按需装载属于独立课题（P4+ 单独立项，不与 P1-P3 混合），若做则先补 profile 字段与运行时，再扩偏好 schema。
   - **定位**：性能优化（多插件常驻时省 host 启动成本 / 省 prompt），不是功能缺口——现状"全量 enabled 插件 eager 进 profile"功能完整。
   - **触发条件**：普通用户侧 enabled 插件数量显著上升（经验值 ≥5-10 个常驻拖慢 host 启动或挤占 prompt）才立项。
   - **升级路径（四步依赖，顺序不可乱）**：
     1. **前置闸门：dsh-runtime-host 版本确认**——MOGO 用固定外部镜像 `dsh-runtime-host:dsh-0.2.2-rc.5`（`docker-compose.yml:29`），host 协议受 `services/chat-api/dsh/` 的 `compatibility-matrix.yaml` + `versions.lock` 锁定。需先查 dsh 发行版是否已含 `deferredPlugins` 惰性拉起能力；没有就得自行 patch host 并维护兼容性矩阵，这是最大不确定项，也是 go/no-go 判定点。
     2. **控制面**：`sandbox-manager` 新增 `runtime_mode`（`on_demand` / `forced`）设置端点（MOGO 现无此控制面；movo 对应 `execution_isolation/runtime_policy.py::uses_on_demand_runtime`，向 sandbox-manager `/v1/settings` 查询 + 结果缓存）。
     3. **数据面**：chat-api `models.py` 加 `deferred_plugins` 字段 + `host_payload()` 下发；`plugins.py` catalog 产出 `deferred_tool_contracts` / `standalone_ui_candidate` 契约字段；`compiler.py` 增加 `selected_plugin_id` 分流（选中则只装选中插件，否则全量进 `deferred_plugins` 并标记 `runtime_placement=enterprise-host`）。参考 movo `test_model_profile_step3.py` 的插件组合用例移植测试。
     4. **偏好 schema 扩展**：上三步上线后，`plugins` 段加 `mode: "eager" | "deferred"`（整段替换式 schema，不破坏 P1-P3 已交付内容）。
4. **本体 enforce 开关（开放）**：`business_semantic_index.search` 的 `visible_ontology_ids` 入参默认 None 不过滤（既有行为）。本方案 P1-P3 只落盘与计算用户选择，不改该默认值；是否在 P4 用 `effective_ontology_ids`（用户选择 ∩ 当前可见授权）强制过滤，需评估全部语义检索调用方。无论 enforce 是否开启，授权撤销后的求交剔除都必须在生效点保证。
5. **记忆 scope 与员工档案的关系（开放）**：`binding.memory.scope` 与 051 员工 `memory_scope` 同时存在时的合并规则，本设计取 **binding（用户显式选择）优先、员工档案兜底**；若产品要求员工档案覆盖用户选择，P2 实施前确认。
6. **默认员工注入时机（开放）**：`default_employee_id` 在"建会话未显式指定员工"时由服务端解析注入——这会改变 051 的 FR-003 零回归边界（未声明员工的会话原本零改动）。本设计把它限定为**偏好显式开启后才生效**（偏好文档不存在/段为空 = 行为与现状完全一致），请产品确认该边界。
7. **多设备同步**：偏好存 Mongo，天然跨设备；无本地缓存冲突问题。
8. **组织下发默认偏好**：暂不支持；若需要，可由 admin 写组织级偏好文档，在 `(tenant_id,user_id)` 查不到时降级读取（037 门户已验证该分发模式可行），改动点在 repository，不影响其余设计。
9. **"我的本体"范围口径**：本期 UI 候选沿用 030 端用户页既有口径（tenant 兜底 + user 自身，`visible=true`），服务端鉴权仍以运行时 `visible_ontology_ids`（四态展开含 org/role）为准；前者是后者的子集，不会越权。是否把 org/role 授权项也展示到"我的本体"页，是独立展示演进，不在本方案内。

## 14. 验收标准

- 普通用户 A 设置偏好（技能 docx + 知识库 K + 记忆 scope=project + 员工 E + 模型 M），新建会话后首轮无需任何入参即看到这些默认生效。
- 用户 A 在某轮 `@` 了另一个知识库材料，仅该轮生效，不污染偏好与会话绑定。
- 用户 A 把会话选择 promote 为偏好后，另一个新会话继承新偏好。
- 用户 B（同租户）无法读到 A 的偏好；分享会话给 B 时 B 只看到会话绑定能力与物化快照，看不到 A 的偏好（memory/employee 段按 B 自己的 viewer 解析）。
- 技能被禁用后，偏好中该项显示"已不可用"，编译与执行均不报错。
- 偏好 `memory.sedimentation=false` 时，会话结束不产生 017 分层记忆（L0/L1/L2），002 压缩摘要照常。
- 偏好 `memory.scope=project` 但用户无 049 项目成员身份 → 写入 422；存量非法 scope 静默回退 `personal`。
- 用户从"我的本体"中勾选两个已授权本体并设为默认，写入偏好后新建会话即自动带出这两个本体；换一个未授权本体 id 直接调 API 返回 422，不写入。
- 删除会话后 `conversation_capability_bindings` 无残留。
- **加号菜单三层路径**：用户在加号菜单切换某项（L4）只影响本轮、下一轮回落 binding；chip 钉选（L3）跨轮生效但不改偏好；"设为我的默认"（L2）后新会话 chip 预填新默认值。
- **工具减法语义**：加号菜单工具项只能关闭默认工具（提交 `enabled:false`），任何试图通过 UI/API 启用工具的请求被 422 拒绝；岗位策略 L1 禁止的项在菜单中不显示勾选态。
- **本体选择可落盘但不提权**：加号菜单/能力面板/"我的本体"页都能从已授权本体中选择；L4 只管本轮、L3 钉选到会话、L2 设为默认；管理端撤销某授权后，用户偏好中该 id 被标记失效且不再进入 `effective_ontology_ids`，恢复授权后按用户原选择恢复生效。
- **零回归硬约束**：无偏好文档、未声明员工的会话，P2 上线前后行为与现状逐字段一致（对照 `employees/injection.py` FR-003 回归测试）。
