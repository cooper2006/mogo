# 统一资产生命周期与组织资源可见性设计

- **日期**：2026-11-17
- **状态**：**已批准落地**（2026-11-18 用户决策：全量落地 specs + P1+P2+P3；§9 五项开放问题全部采纳「本设计取」建议值，见 §9 决策回填）
- **性质**：跨特性设计文档，沿用 017 `design-2026-11-05-project-department-scopes.md` 惯例。不新增特性目录，特性数仍为 60。
- **涉及特性**：004 / 005 / 006 / 018 / 036 / 037 / 041 / 045 / 051 / 053 / 025
- **触发**：用户指示——① 资产按定义应统一为「发布 → 上架目录显示 → 申领审批」三段；② 连接器在系统中已实现，041 spec「代码尚未开工」表述过期；③ 资源类应类似组织知识页（`d4c0b099`），让普通用户看到组织提供的内容。

---

## 1. 现状盘点与问题

### 1.1 各资产类型生命周期现状（代码取证）

| 类型 | 「发布」现状 | 「上架」现状 | 「申领/授权」现状 | 运行开关 |
|---|---|---|---|---|
| 技能 platform | `publication_status: draft→published`，快照落 `organization_skill_releases`，发布过 032 评测门禁（`admin-api/app/services/skill_lifecycle.py:41-64`） | `portal_listings`（`portal_admin.py:354-397`） | `asset:use:<key>`（037） | `enabled`（创建默认 false） |
| 技能 package（ZIP） | **无发布步骤**，`publication_status="package"` 特值（`skill_lifecycle.py:101-106`） | 同上，但 `_is_active_asset` 对 package **恒 true**（`portal_admin.py:152-155`） | 同上 | `enabled`（安装默认 false，`installer.py`） |
| 能力资产 rest/mcp/tool/connector | 注册即 active，契约版本递增（018 FR-5）；连接器由模板安装**自动注册**（`connector_market.py:216`） | `portal_listings`，`state=active` 才可上架 | 同上 | `state` 三态 |
| 员工 employee | **无版本快照**，仅 `status=active`（`portal_admin.py:148-149`） | `portal_listings`（`CATALOG_ASSET_TYPES` 含 employee） | 认领审批（051 US3） | `status` + `deleted_at` |
| 编排 dag_definition | `status=published`（`portal_admin.py:150-151`） | `portal_listings` | 同上 | `status` |
| 广场模板（053） | **独立机制**：门禁→版本快照→published 标记（`templates/publish.py:117-140`），类型 `employee_template`/`sop_template` | 自带上架标记，**未走 `portal_listings`** | 克隆/安装（053） | — |
| 模型 | 无生命周期（045 明确排除） | 无 | 无 | 租户级默认可用（`/models/available` 仅按 tenant_id） |
| 知识文档 | 无发布/上架；学习状态 ready/failed | 无 | 无 | 组织知识 FR-12 只读清单（`d4c0b099`） |

### 1.2 口径分歧清单（统一对象）

- **D1「发布」一词三义**：004 = 版本快照冻结；037 决策 2 =「上架即发布」（把上架叫发布）；053 = 模板门禁+快照。同名不同物，跨特性阅读必然混淆。
- **D2 上架 active 判定前后端不一致**：后端 `_is_active_asset`（`portal_admin.py:142-156`）**不检查 `enabled`**、package 恒 true；前端 `isSkillActive`（`useAssetCatalog.ts:45-52`）**要求 enabled**。后端可上架已禁用技能，前端却拦截。
- **D3 资产中心技能「已上架」徽标不是真实上架态**：`listed: isSkillListed(s)`（`useAssetCatalog.ts:122`）= platform→published / package→true，**读的是发布态**；能力资产却读 `portal_listings.published`（`:140`）。同一列两种数据源，注释（`:7`）自认「技能按 authoring_mode 判定上架态」。
- **D4 `enabled` 与发布/上架正交但被混用**：045 spec §10.2「community 看 enabled」、运行时看 enabled、上架判定不看 enabled——三处三种口径。
- **D5 036 L1 裁剪半接线**：admin-api 列表已接（`skills.py:265` `hidden_l1_skill_ids`、`:512` `assert_skill_visible`）；chat-api `/skills/selectable`、运行时技能目录**无任何 trust 过滤**（grep 零命中）；门户 `PORTAL_L1_FILTER_ENABLED = False` 默认关闭（`portal/listings.py:36`）。036 R-6「admin-api 未接线」表述亦过期。
- **D6 041 spec 严重滞后**：自述「代码尚未开工」（`041/spec.md:13`），实际已全量实现——10+ YAML 种子模板（`admin-api/app/connector_templates/*.yaml`）、模板列表/详情/安装/安装计数（`connector_market.py`）、自动注册能力资产、admin-web `ConnectorMarketPage.vue`、契约测试。
- **D7 组织资源对普通用户不可见**：`MyToolsPage` 只调 `/external-tools/my`（仅个人工具）；`MySkillsPage` 只调 `/skills`（个人+共享）；组织技能仅出现在聊天选择器 `/skills/selectable`。门户只展示**已上架**资产——组织提供但未上架的资源，普通用户完全看不到。组织知识视图（`d4c0b099`）已补上知识一类，其余资源类缺位。
- **D8 `capability_assets` 无 tenant_id 过滤**（045 Assumptions 明示的单租户已接受限制）——统一生命周期推向多租户前必须处理。

---

## 2. 目标与非目标

**目标**
- **G1**：所有资产类型统一三段生命周期——**发布 → 上架目录 → 申领审批**，单一口径、单一数据源、前后端一致。
- **G2**：资源消费面与资产分发面分离。普通用户经「组织资源」只读视图浏览组织提供的内容（组织知识模式推广），**不以上架为前提**。
- **G3**：浏览 ≠ 可用。使用授权仍走 006 岗位策略 ∩ 037 grants ∩ 036 评级，fail-closed 不变。
- **G4**：spec 反向对齐——041/036 R-6/037 决策 2 等滞后或混淆表述在设计层面给出修订方向。

**非目标**
- 不落代码、不新增特性目录、不改 tasks 勾选。
- 不做跨租户资产市场（018/037 Non-Goal 延续）。
- 不把模型纳入资产中心（045 边界维持）；模型仅增只读信息视图。
- 不改 001 门禁语义、不改 025 `/personal-knowledge` 视图契约。
- 不做按部门/角色的目录裁剪（037 首期口径延续）。

---

## 3. 核心概念：两个面、三段、一个开关

```
资产面（分发）   draft ──发布──▶ published ──上架──▶ listed ──申领审批──▶ granted（按用户）
                  版本快照冻结        portal_listings 唯一权威      permission_grants
                                        │ 下架（即时）                  │ 回收（fail-closed）
                                        ▼                              ▼
                                     unlisted                       revoked

资源面（消费）   组织资源只读浏览（组织提供 ∧ enabled/active）──信息面，不授权
                 运行时调用 = enabled ∧ 006 策略 ∧ grants ∧ 036 评级 ──执行面，fail-closed

正交开关        enabled = 运行时急停（admin 随时启停），不是生命周期状态
```

- **发布**：把资产内容冻结为不可变版本快照（digest + version），是上架的**必要前置**。发布不改变可见性。
- **上架**：owner/管理员显式动作，写 `portal_listings`，目录即时可见。上架是**分发面**动作。
- **申领审批**：037 既有状态机（applied→approved→granted→revoked/expired），开通写 `permission_grants`，回收即失效。
- **enabled**：语义收窄为**运行时急停开关**，与生命周期正交。禁用不影响发布态与上架记录，但运行时拒绝调用，目录/清单行显示「已停用」徽标。

> 这一分离直接消解 D2/D4：上架判定只看资产面（published/active），运行时只看资源面（enabled ∧ 策略 ∧ 授权），两者不再互相冒充。

---

## 4. 统一资产生命周期模型

### 4.1 统一谓词（单一实现，跨服务契约测试锁定）

- `is_published(asset)`：存在不可变版本快照 ∧ 发布态有效。
- `is_listable(asset)`：`is_published` ∧ 资产状态 active ∧ 租户匹配 ∧ 036 裁剪（见 §4.4）。**不含 enabled**。
- `is_usable(asset, user)`：`enabled/active` ∧ 006 `allows_skill/allows_external_tool` ∧ （需申领的资产）有效 `asset:use` grant ∧ 036 评级门禁 ∧ 051 员工边界（若声明员工）。任一拒绝即拒绝。

后端 `portal_admin._is_active_asset` 与 chat-api `portal/listings.is_active_asset` 已是「同口径双实现 + 契约测试」模式（`portal_admin.py:15-27`），统一谓词沿用该模式，前端徽标改为读后端返回值，**不再前端自算**（消解 D3）。

### 4.2 各类型映射表

| 类型 | 发布触发点 | 快照载体 | active 字段 | 上架 asset_type | 备注 |
|---|---|---|---|---|---|
| skill platform | 显式 publish API（现状保留） | `organization_skill_releases` | `publication_status=published` | `skill` | 032 评测门禁保留 |
| skill package | **ZIP 安装成功 = 发布事件**：自动 1.0.0 快照，包 digest 即版本 digest | 同上（installer 已有 digest） | 统一 `published` | `skill` | 废除 `publication_status="package"` 特值；`authoring_mode=package` 保留为来源标记。消解「package 恒 active」 |
| capability_asset（rest/mcp/tool/connector） | **注册 = 发布**（018 FR-3/FR-5 契约版本快照） | `capability_assets` 契约+版本 | `state=active` | `capability_asset` | 连接器模板安装自动注册即自动发布（现状已如此，spec 补齐表述） |
| employee | 档案创建/变更发布快照（**现状缺口**，需新增版本序列） | 新增 `employee_releases`（设计） | `status=active ∧ ¬deleted` | `employee` | 051 R-5 档案快照已有会话级物化，可复用为发布快照基础 |
| dag_definition | 编排发布（现状 `status=published`） | 编排版本（现状） | `status=published` | `dag_definition` | 对齐谓词即可 |
| 053 模板 | 门禁+快照（现状保留） | 模板版本序列（现状） | published 标记 | **新增** `employee_template`/`sop_template` 进 `CATALOG_ASSET_TYPES` | 上架从自带标记**收敛到 `portal_listings` 单源**；过渡期双写，终态单源 |

### 4.3 字段收敛（设计层，迁移另立任务）

1. `publication_status` 统一枚举 `draft|published`（deprecated/offline 由 018 `state` 承载，不重复造态）；package 安装自动 published。
2. `enabled` 保留字段、收窄语义（运行时急停），所有「可上架/已上架」判定**移除 enabled 项**。
3. 资产中心四徽标（评级/上架/申领/在用）全部读后端统一 join：上架 = `portal_listings.published`，评级 = `trust_ratings`，申领 = `permission_grants` 计数——技能与能力资产**同列同源**（修 D3）。
4. 045 §10.2「platform 看 publication_status / community 看 enabled」口径废止，替换为 §4.1 谓词。

### 4.4 036 评级叠加

- **目录面（门户）**：L1 不进公共目录（037 决策 5）。现状 `PORTAL_L1_FILTER_ENABLED=False` 默认关——本设计建议**默认开启**，036 未就绪（无评级记录）时不裁剪，保持双向不阻塞。
- **管理面（admin-api 列表）**：L1 owner-only 已接线，维持；不可见统一 404（017 设计纪律④）。
- **消费面（chat-api selectable/运行时目录）**：现状零 trust 过滤（D5）——需补齐 L1 owner-only 判定，与 admin-api 同一谓词。
- **组织资产 L1 语义**（开放问题 Q2）：管理员安装的组织资产无个人 owner，默认 L1 与「组织提供」语义冲突。候选方案：组织资产（无 `owner_user_id`）的 L1 裁剪仅作用于门户目录面，组织资源浏览面（§5）按「组织提供」展示并带 L1 徽标；或组织资产发布时走显式评级升级。需决策。

---

## 5. 组织资源可见性（资源面，组织知识模式推广）

### 5.1 模式抽象（`d4c0b099` 先例，005 FR-12）

组织知识视图确立了可复用范式：
1. 只读清单端点，终端用户会话鉴权，租户取自会话；
2. 查询组织侧集合（`scope≠personal` / `visibility=organization`），经访问策略逐行过滤；
3. 前端在既有「我的 X」页加「组织 X」导航 + 列表 + 详情/预览；
4. **写操作仍限个人视图**，组织侧只读。

### 5.2 各类型组织资源视图（设计）

| 视图 | 数据源（新增只读端点，设计） | 过滤口径 | 展示 | 用户动作 |
|---|---|---|---|---|
| 组织知识 | `GET /knowledge/organization/documents`（**已落地**） | 租户 ∧ ¬personal ∧ access_policy | 名称/状态/分块/来源 | 预览 |
| 组织技能 | `GET /organization-skills/catalog` | 租户 ∧ `visibility=organization` ∧ enabled ∧ 类型可适配（org_skill_adapter 口径） | 名称/描述/版本/评级/使用态 | 详情；已上架→「去申领」跳门户；未上架→「未开放申领」提示 |
| 组织工具/连接器 | `GET /external-tools/organization` | 租户 ∧ `scope=organization` ∧ active | 名称/类型（http/mcp/connector）/状态/使用态；**凭证永不出现在响应** | 详情；同上 |
| 组织模型 | `GET /models/available`（**已租户级**，补只读视图） | 租户 | 名称/供应商/档位 | 纯信息展示，无申领（模型不入资产中心） |
| 组织插件 | MyPluginsPage 已有组织 scope | resource_access 交集（社区版无人员级 ACL，全放行） | 现状 | 对齐使用态徽标 |

**使用态徽标**（统一三态）：`可用`（is_usable 通过）/ `需申领`（已上架但无 grant）/ `未开放`（未上架或岗位未开通或已停用）。徽标是信息提示，**不授予任何权限**。

### 5.3 与资产门户的关系（避免两个目录打架）

- **组织资源视图**回答「组织提供了什么」——资源清单，enabled/active 即可见，**不以上架为前提**。
- **资产门户（037）**回答「什么可以申领」——分发目录，**以上架为前提**。
- 同一资产可同时出现在两处：组织资源视图显示使用态并互链门户；门户保持既有目录/详情/我的申领三视图不变。
- 入口形态：沿用组织知识先例，在各「我的 X」页加组织导航（心智模型一致、改动面小）；门户独立入口不变。统一「组织资源」聚合页列为备选（Q4）。

### 5.4 浏览面权限口径（需修订 006 语义，Q1）

006 US3 现把 `skillAccessMode` 表述为「可见面」（「角色 skillAccessMode=all → 该角色用户可见全部 Skill」）。本设计将 006 策略语义收窄为**可用性**判定：

- **浏览面**（组织资源视图）：租户成员即可浏览组织提供的资源**元数据**（名称/描述/版本/评级/使用态），不按 006 selected 裁剪——否则普通用户又回到「看不到组织提供了什么」的原点，违背 G2。
- **执行面**：006 策略 ∩ grants ∩ 036 ∩ 051 边界，fail-closed 一字不改。
- 安全边界：浏览面只暴露元数据，**不含配置、凭证、契约细节**；跨租户 404；L1 个人资产不进组织浏览面（组织浏览面只查组织侧集合，天然排除个人资产）。

> 这是本设计**唯一**放宽之处，且仅放宽「信息可见」，不放宽「调用可用」。006 spec 需显式修订 US3/FR-5 措辞（可见→可用），并登记组织资源浏览面例外。

---

## 6. spec 修订清单（设计方向，落地时反向刷新）

| spec | 条款 | 修订方向 | 对应问题 |
|---|---|---|---|
| 004 | FR-6、US5 | enabled 语义收窄为运行时急停；package 安装=发布；`publication_status` 统一 | D1/D2/D4 |
| 005 | FR-12 | 增「组织资源视图范式」声明，知识为首个实例，技能/工具/模型推广 | D7 |
| 006 | US3、FR-5 | 「可见面」→「可用性」；组织资源浏览面例外（仅元数据） | Q1 |
| 018 | FR-3/FR-5 | 注册=发布表述对齐；`capability_assets` 补 tenant_id（多租户前置） | D8 |
| 036 | FR-014、R-6 | 执行点清单更新（admin 已接/chat-api 未接/门户开关）；R-6 滞后表述更正；组织资产 L1 语义决策 | D5/Q2 |
| 037 | 决策 2、决策 5 | 「上架即发布」措辞更正为「发布是上架前置，两段独立」；L1 裁剪开关默认值；`CATALOG_ASSET_TYPES` 扩展 053 模板 | D1 |
| 041 | 性质说明、FR-006 | 「代码尚未开工」更正为已实现（列证据）；注册=发布对齐 | D6 |
| 045 | §10.2、FR-14 | 徽标单一数据源；`isSkillListed` 发布态冒充上架态修正 | D3/D4 |
| 051 | FR-001、R-5 | 员工发布版本快照缺口登记；员工不进组织资源浏览面（个性化资产，维持 049「我的∪我参与的」+门户认领） | — |
| 053 | 上架机制 | 收敛到 `portal_listings` 单源（过渡双写） | D1 |
| 025 | 契约 | 新增组织资源清单端点契约组（认证/查询/响应/过滤/元数据边界） | D7 |

---

## 7. 安全不变量（任何阶段不得破坏）

1. 浏览 ≠ 可用；组织资源视图不产生任何授权写入。
2. 执行面 fail-closed：006 ∩ grants ∩ 036 ∩ 051，任一拒绝即拒绝（051 FR-002/R-14）。
3. 挂载/档案不放大权限（051 R-4）；统一谓词只做交集，不做并集放行。
4. 凭证、配置、契约细节永不进入浏览面响应。
5. 跨租户 fail-closed 404；L1 个人资产不可见即 404，不泄露存在性（017 纪律④）。
6. 发布/上架/下架/申领/审批/回收/启停全审计（004 FR-8、037 FR-006、001 审计流）。

---

## 8. 分期建议与验收（设计层）

**P1 口径统一（资产面）**
- 统一 `is_published/is_listable` 谓词，前后端单源；资产中心徽标修 D3；package 安装自动发布；041/036 R-6/037 决策 2 spec 更正。
- 验收：同一技能在资产中心/门户上架页/后端 API 三处「已上架」判定一致；禁用技能可上架但目录带「已停用」徽标且运行时拒绝；package 技能有 1.0.0 快照。

**P2 组织资源视图（资源面）**
- 组织技能/组织工具/组织模型只读端点 + 前端组织导航（组织知识范式）；使用态三态徽标；门户互链。
- 验收：普通用户（selected 角色）在「我的技能/我的工具」看到组织提供清单与使用态，但调用仍被 006 拒绝；浏览响应无凭证；跨租户 404。

**P3 深度收敛**
- 053 模板上架单源化；036 chat-api 消费面接线 + 门户 L1 开关默认值；员工发布快照；`capability_assets` 租户化。
- 验收：053 模板在门户目录可见可申领；L1 资产在 selectable/运行时目录对非 owner 不可见；员工档案变更有版本可回看。

---

## 9. 开放问题 → 已决策（2026-11-18 用户拍板，全部采纳「本设计取」建议值）

> 决策方式：用户 2026-11-18 明确「全部采纳设计稿建议值」。以下各项从「开放」转为**既定口径**，作为 P1/P2/P3 实现与 spec 反向刷新依据。

- **Q1 浏览面是否过 006 selected 裁剪 → 决策：否**。浏览面信息全量（仅元数据）+ 使用态徽标；执行面严格按 006 ∩ grants ∩ 036 ∩ 051 裁剪，fail-closed 不变。006 US3/FR-5 措辞「可见→可用」修订，登记组织资源浏览面例外（只暴露元数据）。
- **Q2 组织资产 L1 语义 → 决策：L1 裁剪仅作用门户目录面**。组织资源浏览面按「组织提供」展示并带 L1 徽标（不因默认 L1 隐藏）；门户目录面按 037 决策 5 裁 L1。
- **Q3 package 安装=自动发布 → 决策：安装即发布（快照自动 1.0.0），上架仍显式**。废除 `publication_status="package"` 特值，`authoring_mode=package` 保留为来源标记。
- **Q4 组织资源入口形态 → 决策：各「我的 X」页加组织导航**（组织知识先例），门户独立入口不变；统一聚合页列为备选不做。
- **Q5 enabled 是否为上架前置 → 决策：否，正交 + 停用徽标**。enabled 收窄为运行时急停，上架判定只看资产面（published/active），目录/清单显示「已停用」徽标，运行时拒绝调用。

---

## 附录：证据索引

| 主题 | 位置 |
|---|---|
| 组织技能发布/快照 | `services/admin-api/app/services/skill_lifecycle.py:41-64,101-106` |
| 个人技能发布 | `services/chat-api/app/services/skill_lifecycle/service.py:93-152` |
| 上架 active 判定（后端） | `services/admin-api/app/api/routes/portal_admin.py:142-156,354-397` |
| 门户目录 active/L1 开关 | `services/chat-api/app/services/portal/listings.py:36,53` |
| 资产中心徽标口径 | `apps/admin-web/src/composables/useAssetCatalog.ts:7,45-60,122,140` |
| 连接器市场实现 | `services/admin-api/app/api/routes/connector_market.py:81-284`、`app/connector_templates/*.yaml`、`apps/admin-web/src/views/connectors/ConnectorMarketPage.vue` |
| 036 admin 接线 | `services/admin-api/app/api/routes/skills.py:265,512`、`app/services/trust_rating/skill_visibility.py` |
| 053 模板发布 | `services/admin-api/app/services/templates/publish.py:108-140`、`model.py:24-25` |
| 用户端页面数据源 | `apps/user-web/src/api/skills.ts:253`（/skills）、`api/tools.ts:53`（/external-tools/my）、`App.vue:66-81` |
| 组织知识先例 | `services/chat-api/app/api/endpoints/knowledge_sources.py:51-95`、005 FR-12、025 落地更正（`d4c0b099`） |
| 006 授权聚合 | `services/chat-api/app/governance/position_policy.py`（`c5372538` 恢复） |
| resource_access 社区版语义 | `services/chat-api/app/product/resource_access.py:17-21` |