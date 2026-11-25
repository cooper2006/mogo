# Feature Specification: 广场模板分发（员工 / SOP 模板，复制改副本不动原件）

**Feature Branch**: `053-plaza-template-distribution`

**Created**: 2026-11-09

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 29/29 全勾）

**Input**: 整合方案 §4.4：资产中心 `asset_type` 扩展 `employee` / `sop` 两类模板；上架 → 广场展示 → 用户"复制到自己名下"（clone 语义：副本可改、原件不动）→ 副本走既有申领审批。SOP 模板发布前过 032 评估门禁；模板版本升级不强制覆盖副本。

> **设计来源**：本规约来自 `docs/MOGO-StaffDeck整合方案.md` §4.4（2026-11-09 代码级勘察结论）。StaffDeck 为 AGPL-3.0，**仅借鉴产品设计，不拷贝代码**。
>
> **性质说明**：**已实现（2026-11-09，tasks 29/29）**——模板类型扩展 + 管理端点 + 广场查询 + 克隆（深拷贝/凭证剥离/原件只读）+ SOP 副本落 `dag_definitions`（审批人重解析）+ 员工副本落 `employees` + 版本升级留快照 + US3 P2（副本申领 `require_asset_use` fail-closed / 调试标记 / 克隆数进 016）；双端 vue-tsc 0 错误；OQ-1~OQ-4 已按 spec 已定默认值消解并回填。
>
> **背景事实（代码级核实，2026-11-09）**：045 资产中心统一坐标 `(asset_type, asset_key)` + 四徽标（评级/上架/申领/在用），`GET /api/v1/capabilities/list`（`services/admin-api/app/services/capability_assets/registry.py`，现类型不含 employee/sop）；016 市场强化（质量分/灰度/回滚/低质标记）；001 上架与申领审批；002 版本化；032 评估门禁（publish 卡点已落地）；033 灰度发布；037 门户目录与申领；010 编排定义持久化 `dag_definitions`（`orchestration/store.py`）；051（本批次）提供 employee 实体。

## 定位（一句话）

把 mogo 资产市场从"Skill/能力资产"扩展为**模板广场**：员工与 SOP（编排定义）可作为模板上架分发，用户复制到自己名下得到可编辑副本（原件不可动），副本使用走既有申领审批；**不另建分发体系**——全部复用 045 坐标、016 市场、001 审批、032 门禁。

## 已定决策（2026-11-09，spec 撰写时拍板）

| # | 决策点 | 结论 | 落点 |
| --- | --- | --- | --- |
| 1 | 模板类型 | `asset_type` 扩展 `employee_template` / `sop_template` 两类（与 051 的 `employee` 运行实体区分：**模板是定义，员工/编排是实例**） | capability_assets |
| 2 | 复制语义 | clone = 深拷贝模板定义到克隆者名下新实体（员工 → 051 employees；SOP → dag_definitions 新定义），记录 `template_ref`（模板坐标 + 版本）；**副本可改、原件只读**；原件修改不影响已有副本 | clone 服务 |
| 3 | 版本升级 | 模板发新版本不强制覆盖副本；副本侧提示"源模板有新版本"，用户手动选择升级（升级 = 三方合并口径过复杂，首期**整份替换并保留旧副本快照**，002 版本化兜底） | 版本提示 |
| 4 | 上架门禁 | SOP 模板上架前 MUST 过 032 评估门禁（金标准测试集 + 阈值）；员工模板上架校验档案引用有效性（工具/Skill/知识库存在且上架者有权）；上架走 001 审批 | 发布卡点 |
| 5 | 可见性 | 模板上架后租户内广场可见（跨租户 fail-closed）；下架模板不影响已克隆副本（副本独立存活） | 广场查询 |
| 6 | 种子模板 | 首批 2–3 个可演示模板（如财务员工 + 合同审查 SOP），**数量不承诺**（041 连接器口径） | 运营 |
| 7 | 调试工作区 | SOP 模板发布前可在独立会话试跑（不产生生产副作用：工具调用走沙箱/只读标记）；首期试跑 = 既有会话 + 显式"调试"标记，不新建隔离环境（副作用边界已消解 → R-3：显式调试标记 + 只读/沙箱白名单子集） | 调试入口 |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 模板上架与广场展示 (Priority: P1) 🎯 MVP

管理员把一个编排定义（SOP）或员工档案发布为模板：过门禁与审批后上架，广场目录可见（分类/搜索/详情/版本），四徽标接入资产中心。

**Why this priority**: 上架是分发链路的起点；复用 045/016/001 既有机制，边际成本最低。

**Independent Test**: 发布 SOP 模板（评估通过）→ 审批通过 → 广场可见、`capabilities/list` 含 `sop_template` 条目；评估不通过 → 发布被拒（032 口径）。

**Acceptance Scenarios**:

1. **Given** 编排定义与评估测试集，**When** 申请上架且评估通过、审批通过，**Then** 模板上架、广场可见、审计记录。
2. **Given** 评估低于阈值，**When** 申请上架，**Then** 发布被拒（032 fail-closed）。
3. **Given** 员工模板档案引用了已下线 Skill，**When** 申请上架，**Then** 校验失败拒绝（决策 #4）。

---

### User Story 2 - 复制到名下并编辑副本 (Priority: P1)

用户在广场选择模板"复制到我的"：得到自己名下的副本（员工或编排定义），可任意编辑；原件不受影响；副本记录源模板坐标与版本。

**Why this priority**: "复制改副本、动不了原件"是 StaffDeck 广场分发的核心语义，也是模板与实例的边界证明。

**Independent Test**: 克隆 SOP 模板 → 断言克隆者名下新定义生成、`template_ref` 正确；编辑副本 → 断言原件内容哈希不变；原件作者修改原件 → 断言副本不受影响。

**Acceptance Scenarios**:

1. **Given** 已上架模板，**When** 用户克隆，**Then** 副本生成于克隆者名下（租户内）、`template_ref` 记录模板坐标 + 版本。
2. **Given** 副本已生成，**When** 克隆者编辑副本，**Then** 原件不变（内容哈希断言）；副本编辑权限归克隆者。
3. **Given** 非上架者/非管理员，**When** 尝试修改原件，**Then** 拒绝（原件只读语义）。
4. **Given** 模板下架，**When** 已克隆副本使用，**Then** 副本不受影响（独立存活）。

---

### User Story 3 - 副本申领使用与版本提示 (Priority: P2)

副本作为员工/编排使用时走既有申领审批（037/001）；源模板有新版本时副本侧出现提示，用户可手动升级（整份替换 + 旧副本快照保留）。

**Why this priority**: 完成"模板 → 副本 → 使用"闭环与版本生命周期；依赖 US1/US2。

**Independent Test**: 副本申领 → 审批通过后可用；模板发 v2 → 副本侧提示；用户升级 → 副本内容 = v2、旧副本快照可查（002）。

**Acceptance Scenarios**:

1. **Given** 副本未开通，**When** 尝试使用，**Then** 拒绝（申领审批 fail-closed，037 口径）。
2. **Given** 源模板发布新版本，**When** 副本 owner 查看，**Then** 见版本提示；不升级则副本行为不变（不强制覆盖）。
3. **Given** 用户选择升级，**When** 执行，**Then** 副本整份替换为新版本内容、旧副本留快照、`template_ref` 更新、审计记录。

---

### Edge Cases

- **克隆时模板恰被下架**：克隆校验上架状态，已下架拒绝（fail-closed）。
- **模板含敏感配置**（凭证引用）：模板 MUST NOT 含凭证明文（034 口径）；克隆不复制凭证，副本需自行配置。
- **副本再分发**：副本默认不可再上架为模板（防止血缘失控）；如需分享走显式"发布为模板"重新过门禁（首期默认禁止，后端强校验，OQ-2 已消解 → R-14）。
- **同名克隆**：副本名称冲突自动后缀，不覆盖既有资产。
- **员工模板克隆**：副本员工的能力白名单引用按克隆者租户解析，跨租户引用失效则校验报错。
- **评估测试集缺失**：SOP 模板无测试集不得上架（032 口径，不豁免）。

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 资产中心 MUST 扩展 `employee_template` / `sop_template` 两类资产坐标，四徽标语义沿用；广场目录支持分类/搜索/详情/版本查看。
- **FR-002**: 模板上架 MUST 过门禁：SOP 过 032 评估（无测试集不得上架）；员工模板校验档案引用有效性；上架走 001 审批，全审计。
- **FR-003**: 克隆 MUST 深拷贝定义到克隆者名下新实体并记录 `template_ref`（坐标 + 版本）；副本可编辑、原件对非上架者只读；原件变更不影响副本。
- **FR-004**: 模板 MUST NOT 含凭证明文；克隆不复制凭证（034 口径）。
- **FR-005**: 模板新版本 MUST NOT 强制覆盖副本；副本侧提示 + 手动升级（整份替换 + 旧副本快照，002 版本化）；升级全审计。
- **FR-006**: 模板下架/删除 MUST 不影响已克隆副本；克隆时模板已下架 MUST 拒绝。
- **FR-007**: 副本使用 MUST 走既有申领审批（037/001），未开通 fail-closed。
- **FR-008**: 模板可见性 MUST 租户内（跨租户 fail-closed）；广场查询经既有鉴权。
- **FR-009**: （决策 #7）SOP 模板调试 MUST 以显式调试标记试跑，副作用边界按「判定口径补充」R-3 定值（OQ-1 已消解）；调试记录可查。
- **FR-010**: 前端 MUST 中英双语（宪法 IV）：广场页（user-web 门户侧）+ 模板管理（admin-web）。
- **FR-011**: 模板质量信号 MUST 接入 016 既有机制（克隆数/使用效果可统计，低质标记口径沿用），不新建评分体系。

### Key Entities

- **AssetTemplate**: 模板（类型 employee_template/sop_template、定义内容引用、版本序列、上架状态、门禁报告引用、上架者）。
- **TemplateClone**: 克隆记录（副本实体坐标、克隆者、template_ref、克隆时刻）。
- **TemplateVersion**: 模板版本（版本号/内容快照/发布时刻/门禁报告），002 版本化口径。
- **UpgradeRecord**: 副本升级记录（旧快照引用/新版本/操作者/时刻）。

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 上架 → 广场展示 → 克隆 → 编辑副本 → 申领使用全链路 E2E；原件不变性有哈希断言。
- **SC-002**: 门禁有效：评估不达标/引用失效/无测试集三类上架均被拒。
- **SC-003**: 版本生命周期：新版本不强制覆盖、手动升级留快照、下架不伤副本，各有契约测试。
- **SC-004**: 凭证零泄漏：模板内容与克隆产物无凭证明文（扫描断言）。
- **SC-005**: 首批 2–3 个种子模板可演示（数量不承诺，SC 以"至少 1 个员工模板 + 1 个 SOP 模板跑通全链路"为底线）。

## Assumptions

- 模板定义载体复用既有实体：SOP = dag_definitions 编排定义；员工 = 051 employees 档案（051 B1 未落地时员工模板类型可先建坐标、克隆挂起，顺序已消解 → R-4：坐标/上架/展示可用、克隆明确拒绝依赖未就绪）。
- 广场不另建前端应用：user-web 门户侧新增广场页（ADR-7 Web 口径）。
- 克隆数统计经 016 既有监控面，不新建埋点体系。
- 种子模板内容自行编写，不拷贝 StaffDeck（AGPL-3.0）素材。

## 待澄清（clarify 门禁）—— OQ-1~OQ-4 已消解（2026-11-10 回填，见「判定口径补充」）

> 四问已由「判定口径补充」R 条定值消解并回填，不再是待澄清项；保留原文供溯源，一律以 R 条为准：OQ-1→R-3、OQ-2→R-14、OQ-3→R-4、OQ-4→R-7。

- **OQ-1**: 调试工作区的副作用边界（调试会话的工具调用是全沙箱、只读标记还是白名单子集）。（已消解 → R-3）
- **OQ-2**: 副本"发布为模板"再分发首期是否开放（默认禁止）。（已消解 → R-14）
- **OQ-3**: 员工模板与 051 的落地顺序（051 B1 先行则员工模板克隆可用；否则首期仅 SOP 模板）。（已消解 → R-4）
- **OQ-4**: 升级"整份替换"对副本已编辑内容的冲突提示口径（覆盖前二次确认 + 旧快照，是否需要 diff 展示）。（已消解 → R-7）

## 跨特性关系（被依赖方视角，双向声明）

- **与 045（asset-center）**：资产坐标扩展，统一列表与四徽标不变。
- **与 016（skill-market-hardening）**：质量信号/低质标记沿用，不新建评分。
- **与 001/037**：上架审批与副本申领复用既有链路。
- **与 032/033**：SOP 上架门禁复用评估卡点；灰度可选（首期不强制接入 033 灰度发布）。
- **与 002**：模板版本与副本快照走版本化口径。
- **与 034**：凭证零明文约束。
- **与 051（本批次）**：员工模板克隆依赖 051 B1 员工实体（顺序定值见 R-4，OQ-3 已消解）；**SOP 模板不依赖 051，可先行**。
- **与 050（本批次）**：含转人工节点的 SOP 模板克隆后审批人按克隆者租户重新解析（原审批人引用不跨租户携带）。

## 判定口径补充（2026-11-10，`/speckit-checklist` 回填）

以下 15 条补齐 checklist 识别出的需求缺口，作为实现与验收的一等口径（与 FR 同效力）；并消解「待澄清」节 OQ-1~OQ-4 的定值（OQ-1→R-3、OQ-2→R-14、OQ-3→R-4、OQ-4→R-7）。本节只把悬空的需求口径冻结为可验收契约，不改变 053 的已实现事实，也不因代码是否实现而影响勾选判断。

- **R-1 模板定义存储形态与生命周期**：`AssetTemplate` / `TemplateVersion` 的版本内容 MUST 为**内嵌的不可变定义快照**（SOP 为编排 YAML 全文，员工为字段子集 `{name, role/persona, model_config, capability_whitelist, memory_scope, prompt}`），MUST NOT 仅引用 `dag_definitions` / 051 `employees` 的活动实体 ID——发布即做快照，源实体后续编辑/下架/删除 MUST NOT 反向影响已上架模板。会话态、运行态、实例 ID 等字段不入库模板；`TemplateVersion` 按 002 版本化口径只读追加。克隆时把该快照落为副本实体（`dag_definitions` 新定义 / 051 `employees`）。
- **R-2 克隆深拷贝范围与凭证剥离键表**：深拷贝 MUST 覆盖定义全部可配置结构——SOP 含条件/分支/重试/超时/工具绑定/提示词/**审批节点配置**，员工含 R-1 的六字段子集；节点运行态、实例 ID、审计流水、源实体的 `template_ref` MUST NOT 被复制（副本 `template_ref` 由 clone 重新写入、指向源模板坐标 + 版本，不继承"副本的副本"血缘）。凭证剥离键表：键名命中 `credentials` / `credential_ref` / `*_credential_ref` / `api_key` / `secret` / `*_secret_ref` / `token` / `access_token` / `service_token` / `connection_id` / `oauth_*` 的条目 MUST 一律不复制并置空，副本需自行配置（FR-004）；SC-004 扫描断言 MUST 对「键名 + 值形态」双向校验且同样适用于克隆产物。
- **R-3 调试试跑副作用边界与调试记录（消解 OQ-1）**：OQ-1 定值取「**显式调试标记 + 只读/沙箱白名单子集**」——沿用既有会话 + `debug=true` 标记、不新建隔离环境（决策 #7）；写类工具 MUST NOT 产生生产副作用（禁调用或强制 dry-run），仅允许只读类工具白名单子集；全沙箱隔离首期不采纳（Non-Goals）。调试 LLM 成本 MUST 计入调试发起租户的既有配额、不单列调试配额。调试记录 MUST 独立可查，字段固定为 `{debug_id, tenant_id, template_ref, operator, started_at, finished_at, side_effect_mode, tool_calls[], cost_tokens, quota_charged}`，MUST NOT 混入生产 `gate_events` 审计（FR-009）。
- **R-4 员工模板与 051 落地顺序（消解 OQ-3）**：OQ-3 定值：051 B1 未落地时，`employee_template` 坐标、上架（门禁校验通过）、广场展示 MUST 可用；克隆端点对该类型 MUST 返回明确的「依赖未就绪」拒绝，不静默生成半成品副本、不另建通道（Assumptions 口径）。051 B1 落地后自动放开克隆，无需改本 spec。SOP 模板链路不依赖 051、可先行。
- **R-5 原件只读权限判定主体**：已上架模板文档（含版本快照）的写/下架/删除权限 MUST 仅归 `publisher` 本人或租户管理员；`publisher` 离职/停用后写权归租户管理员代管，MUST NOT 落到克隆者或普通成员；非上述主体一律只读、越权修改 MUST 返回 403（FR-003）。对原件的「修改」实质是发新版本（R-8），不原地篡改已上架版本快照。
- **R-6 版本提示触达与判定时机**：版本提示 MUST 同时在广场详情页与「我的副本」列表页展示；判定为副本 `template_ref.version` 与模板「最新已上架版本」（R-8）在客户端打开时比对、不落库；`template_ref` 已指向最新已上架版本的副本 MUST 消除提示；模板连发多版时 MUST 只提示「最新已上架版本」一个，不逐版累积、不提示未过门禁的草稿版本（FR-005）。
- **R-7 升级整份替换与旧快照结构（消解 OQ-4）**：OQ-4 定值：覆盖前 MUST 二次确认，文案口径固定为「升级将用新版本整份替换当前副本，副本上的本地编辑将由旧快照保留但不再生效，是否继续」；首期 MUST NOT 交付 diff 展示与旧快照一键恢复入口（Non-Goals：不做三方合并），仅保证快照可查与审计。`UpgradeRecord` / 旧快照结构 MUST 为 `{upgrade_id, clone_ref, old_snapshot: 完整定义内容, old_version, new_version, operator, at}`，按 002 口径存档、内容不可变、可查。升级 MUST 整份替换副本内容、更新 `template_ref` 至新版本、落审计（FR-005）；升级 MUST NOT 自动重跑申领审批（副本申领态沿用，037 口径）。
- **R-8 模板版本序列只计已上架版本**：版本序列 MUST 仅对「通过 032 门禁 + 001 审批且成功上架」的版本递增；v2 评估未过 / 审批驳回 / 未上架的草稿版本 MUST NOT 计入序列，也 MUST NOT 触发副本侧版本提示（副本仍以当前最新已上架版本 v1 为基准，CHK014）。门禁报告引用随已上架版本存档，草稿版本的门禁失败报告仅供管理端回看。
- **R-9 克隆命名冲突规则**：同名克隆 MUST 自动追加后缀，格式固定为 `<原名>-copy-<n>`，`n` 从 1 起取当前 `(tenant_id, owner, entity_type)` 下同名副本的最大 n+1；MUST NOT 覆盖既有资产（Edge Case）；冲突重试上限 100，超限 MUST 返回 409 提示手动改名。名称唯一性在 `(tenant_id, owner, entity_type, name)` 维度判定。
- **R-10 032 门禁复用面与 SOP 测试集维度**：SOP 模板上架 MUST 复用 032 的判定口径（三项指标、fail-closed、无测试集/样本不足拒绝、审计事件、`min_cases=5`），但判定对象为 `sop_template`、测试集按 **`sop_template` 模板坐标维度**维护（与 032 的 `skill_id` 维度并列，复用 `skill_eval_cases` / `skill_eval_policies` 数据模型但以 `(tenant_id, asset_type, asset_key)` 为作用域键）。032 卡点挂在 `skill_lifecycle.publish()` 的 Skill 版本快照链路，编排定义不走该链路——故 053 MUST **复用判定器口径、不复用 `publish()` 挂载函数**，由 `templates/publish.py` 独立接线；本特性中「复用 032」一律指判定语义而非挂载点（FR-002）。
- **R-11 审批人跨租户重解析（与 050 契约）**：含转人工/审批节点的 SOP 模板，定义中审批人 MUST 以**岗位角色标识（role key）**存储，MUST NOT 存具体用户 ID（原用户 ID 引用一律在克隆时剥离、不跨租户携带）。克隆时 MUST 按克隆者租户的「岗位角色 → 成员」映射重新解析为具体审批人；映射不到（该租户无对应岗位成员）时 MUST 报错并拒绝生成可用副本（fail-closed，不允许空审批人副本）。与 050 的联动契约：050 侧 MUST 以 role key 形态提供审批人引用，050 形态冻结后按本契约对齐；053 不假设 050 的用户 ID 形态（跨特性关系节、plan Structure Decision）。
- **R-12 克隆数进 016 监控桶与 adopted 语义**：016 既有监控面 MUST 扩展接受 `employee_template` / `sop_template` 两类非 Skill `asset_type`（FR-011），按 `(tenant_id, asset_type, asset_key)` 维度写入既有监控桶、不新建评分体系。计数语义固定：克隆成功记 `clone_count`；副本经申领审批通过、进入在用状态记 `adopted`（仅克隆未申领不计 adopted）。低质标记对模板的行为 MUST 为「标记 + 广场降权/隐藏候选」，首期 MUST NOT 自动下架（下架须运营审批），以免误伤已克隆副本（FR-006 下架不伤副本）。
- **R-13 克隆并发与配额**：克隆为一次性深拷贝、MUST NOT 引入分布式锁或去重合并（与 032 并发取舍同构，正确性由 R-9 命名唯一性兜底）；首期 MUST NOT 对同一用户短时间大量克隆做硬限流。但副本作为实体 MUST 计入 042 三级配额的**租户级资产数**配额；配额耗尽时克隆 MUST 按 042 口径返回拒绝并提示清理，MUST NOT 静默生成超限副本。
- **R-14 副本再分发执行点与血缘重置（消解 OQ-2）**：OQ-2 定值：首期默认禁止副本再上架为模板（Non-Goals）。执行点 MUST 为**后端强校验**——「发布为模板」端点对 `template_ref` 非空的实体一律拒绝；前端隐藏入口仅为可选体验，后端 MUST NOT 依赖隐藏作为唯一拦截（Edge Case）。若后续显式开放「发布为模板」，MUST 重置血缘：生成全新 `(asset_type, asset_key)` 坐标、清空并新建根血缘（不继承副本旧 `template_ref`），且 MUST 重新过 032 门禁 + 001 审批、不豁免（与 FR-002 一致）。
- **R-15 员工模板白名单引用失效处置**：克隆时能力白名单引用 MUST 按克隆者租户解析；跨租户引用一律失效 → MUST 校验报错、拒绝克隆（Edge Case，fail-closed）。同租户内被引资产已下架时 MUST 同样报错拒绝克隆，MUST NOT 静默剥离降级（避免生成引用悬空的半成品副本）；该判定与 051 OQ-2 的失效引用口径一致。上架校验（决策 #4 档案引用有效性）MUST 采用同一失效判定函数，保证上架与克隆两处口径一致。

## Non-Goals

- 不承诺模板数量（首批 2–3 个演示，运营目标不写对外承诺）。
- 不做三方合并式升级（整份替换 + 快照，YAGNI）。
- 不做跨租户模板市场（租户内广场）。
- 不做模板付费/计量分发（community 版无计费口径）。
- 不拷贝 StaffDeck（AGPL-3.0）代码与素材。
## 落地更正：上架机制收敛 portal_listings 单源（2026-11-18，`specs/045-asset-center/design-2026-11-17-unified-asset-lifecycle-and-org-resources.md`）

来源设计稿 §4.2/§6（D1）。**登记上架机制变更方向，不重写原条款**：
- 053 模板现走独立机制（门禁→版本快照→published 标记），**未走 `portal_listings`**（D1）。统一生命周期要求上架走 `portal_listings` 单源：`CATALOG_ASSET_TYPES` 纳入 `employee_template`/`sop_template`，模板上架写 `portal_listings`。
- **过渡期双写**（模板自带 published 标记 + portal_listings），**终态单源**（portal_listings.published 为权威）。发布（门禁+快照）维持现状，是上架前置。
- P3 实现；验收见设计稿 §8 P3——053 模板在门户目录可见可申领。

## 落地更正：单源化 P3 已落地 + 门户申领前端闭环（2026-11-18，`df63a73f` / `f198c3b9` / `6a5485a1` / `f89ef6ff`）

对上节登记的「方向」确认落地，并补登记申领前端：
- **`CATALOG_ASSET_TYPES` 已纳入模板两类**（`df63a73f`）：模板发布**双写** `portal_listings`（过渡期口径如上节）；`portal_admin._asset_row` 补模板分支（`asset_templates`/`template_id` 坐标解析），管理端清单/上架/审批对模板的名称解析、可用性判定与六类坐标对齐（修复前模板行名称回落 key、徽标错显「能力资产」、可用性恒 false）。
- **类型坐标统一**：模板两类进入四面统一的六类存储类型坐标系（见 045 spec 落地更正）——资产中心可筛选、上架页类别下拉含「员工模板/SOP 模板」、评级可评、门户可按类型筛选。
- **门户申领前端闭环**（`f198c3b9`）：user-web `PortalAssetType` 扩模板两类；`PortalCatalog` 类型筛选加两类 + `catalogTypeLabel()` 映射（未知回落能力资产）；`PortalDetail` 标签同口径；i18n 补 `portal.type.employee_template`/`sop_template` 中英 key。后端目录/详情/申领三端点本就支持两类（`CATALOG_ASSET_TYPES`），本条补的是前端入口。
- **验收确认**：053 模板在门户目录可见、详情可申领（设计稿 §8 P3 判据达成）；管理端「员工模板」类别下可列出并上架模板资产（tpl_… 坐标）。

## 落地更正：上架二次写 `_id` 冲突（code 66）修复 + 门禁原因可发现性（2026-11-18，`fafc9e20` / `5334132c`）

- **缺陷**：模板上架是对 `create` 已写入文档的**二次写**（`save_template` → `replace_one(upsert=True)`）。`hex32_db` 门面为「新建时避免 ObjectId」无脑给 replacement 注入随机 `_id`，整体替换时与库中原 `_id` 冲突 → MongoDB code 66（immutable field）→ 员工模板上架恒 500。修复：门面在 upsert 且 filter 无 `_id` 时先查现有文档——**存在则沿用原 `_id`（含历史 ObjectId 原样保留），真新建才生成 hex32**（admin-api/chat-api 两份门面同步，5 项回归测试）。这是 027 id-unification 门面的通用缺陷，非 053 专属，但首次在模板 publish 路径暴露。
- **门禁 409 属预期（不修）**：SOP 模板无黄金测试集时 032 门禁 fail-closed 拒绝上架（`PublishBlocked` 409），符合 R-10 / FR-002「无测试集不得上架，不豁免」——不视为缺陷。
- **可发现性修补**（`5334132c`）：此前 409 的前端提示只有 "Request failed with status code 409"，用户看不到后端 `detail` 的可执行指引。新增 `templateErrorReason()` 从 `response.data.detail/message` 提取业务原因，模板管理页错误提示统一改用——SOP 上架被拒时直接显示「请先创建黄金测试集再上架（032 口径，不豁免）」。

## 落地更正：032 评测网关链路修复 + SOP 模板实测上架（2026-11-18，`bc97dec7` / `dfea0c49`）

对「门禁 409 属预期」的进一步闭环——按用户选择「补真实评测链路」让 SOP 模板真正通过门禁，取证中发现两处**阻断 032 评测从未走通**的既有缺陷（非 053 专属，但首在模板 publish 暴露）：
- **网关 token 签名算法漂移**（`dfea0c49`）：admin-api `issue_model_gateway_token` 对原始 JSON bytes 算 HMAC，chat-api `ModelGatewayTokenService.verify` 对 b64url(payload) 的 ASCII 字节算 HMAC——签名输入不同，token 恒 401。修为对 encoded 做 HMAC，与 chat-api 严格对齐；既存自验单测用同样错误算法、从未发现漂移，一并修正为按 chat-api 真实算法验签。
- **签名密钥读取源不一致**（`bc97dec7`）：admin-api settings 带 `ASKAI_ADMIN_` 前缀读不到共享卷裸名 `DSH_MODEL_GATEWAY_SIGNING_SECRET`，回落自身 JWT secret → 验签不一致。`_resolve_secret` 改为优先裸名 env（与 chat-api 同源）+ 2 单测。
- **评测模型配置**：compose admin-api environment 增 `ASKAI_ADMIN_EVAL_GATE_PROFILE_VERSION` / `..._MODEL_INSTANCE_ID`（读 `.env` 的 `MOGO_EVAL_GATE_*`，环境特定 id 不硬编码入库），否则网关 400 model_configuration_invalid。
- **真实上架验证（非绕过）**：补 skill 评测载体 1 条 + 经 `test_sets.create_case` 建 5 条黄金用例（032 阈值 min_cases=5、三项 ≥0.6 未调松）→ 真实 API 重放 publish 耗时 65s、5 用例真实调 LLM、`gate_report.passed=true` / `task_success=1.0` / `runId=01a1edfe…`，`skill_eval_runs` 落库 case_count=5，模板 state=draft→published。浏览器确认「合同审查标准作业流程」显示已上架。

## 落地更正：发布/上架职责分离 + 上架态单一数据源（2026-11-18，`99456a11`）

**更正「过渡期双写」口径（提前收敛到 045 终态单源，不重写原条款）**：
- **模板发布不再双写 portal_listings**：`publish_template` / `unpublish_template` 删除对 `portal_listings` 的写操作，只管 032 门禁 → 版本快照 → `asset_templates.state` → 审计。模板页的「发布」只让模板进入「可用」(state=published)，**不等于上架**。
- **上架/下架统一由 037/045 资产上架菜单负责**（`portal_admin.publish_listing` / `unpublish_listing`），与所有其他资产类型同路径。模板页 UI 不再出现上架/下架按钮，仅保留「发布」（draft/offline 态）与「克隆」（published 态）。
- **上架态 MUST 取 portal_listings.published**（045 §4.3 D3 单一数据源）：`list_templates` 新增 `listed` 字段，一次批量读 `portal_listings`（`$in` 两类模板），`unpublished_at` 空=已上架，与 `portal_admin._serialize_listing` 同口径。模板列表的「上架状态」列读 `listed`，「发布状态」列读 `state`——两者独立（实测：下架后 state 仍 published、listed=false）。这纠正了此前用模板 `state==published` 冒充上架态的口径。
- **可上架前置不变**：`_is_active_asset` 对模板仍要求 `state==published`，故新模板必须先「发布」(过门禁) 才能在资产上架页上架——链路不断。
