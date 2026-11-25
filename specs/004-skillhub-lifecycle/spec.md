# Feature Specification: SkillHub Marketplace & Skill Lifecycle

**Feature Branch**: `004-skillhub-lifecycle`

**Created**: 2026-07-08

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 41/41 全勾）

**Input**: 回溯固化 MOGO 既有优势能力（规划文档 §1.2"SkillHub 市场 + ZIP 安装、知识闭环与生态分发已成型"）：组织级 Skill 生命周期（草稿→发布→版本回看→反馈）、SkillHub ZIP 安装与包校验、Skill 启用/停用与授权、Skill 更新与分享、以及 Skill 调用进入治理审计。

## User Scenarios & Testing *(mandatory)*

用户故事按优先级排列，每个独立可交付、可测试。

### User Story 1 (P1) — Skill 草稿与发布（组织级生命周期）

管理面可对组织 Skill 进行草稿编辑（initialize/save），草稿带版本号递增与"是否有未发布变更"标记；发布时生成不可变版本快照（digest + 快照 + release notes + 时间戳），版本号唯一约束；可回看历史版本列表（最近 20 条）。

**Acceptance Scenarios:**
- 初始化草稿 → 首次保存 revision=1，has_unpublished_changes=True
- 修改后保存 → revision 递增，digest 与已发布 digest 不一致时标记未发布
- 发布 → 生成新版本号，release 落 organization_skill_releases，skill 切到 published 态
- 同版本号重复发布 → 拒绝（该版本号已存在）
- 发布后改草稿 → 再次标记未发布，不影响已发布快照

### User Story 2 (P1) — Skill 版本回看

管理面可查看某 Skill 的历史版本（最近 20 条），含版本号、发布时间、release notes；回看时不改变当前已发布态。

**Acceptance Scenarios:**
- 列出 releases → 按时间倒序，最多 20 条
- 回看某版本 → 展示该版本快照与 notes
- 无发布历史 → 空态

### User Story 3 (P1) — Skill 反馈收集

管理面可查看 Skill 的调用/使用反馈（organization_skill_feedback），用于质量打分与迭代决策。

**Acceptance Scenarios:**
- 列出 feedback → 返回反馈记录
- 反馈与 Skill 版本可关联

### User Story 4 (P2) — SkillHub ZIP 安装与包校验

用户/Agent 可通过 SkillHub 安装 Skill ZIP 包；包经校验（结构/签名/版本约束）后安装到运行时；校验失败时明确报错，不半装。

**Acceptance Scenarios:**
- 合法 ZIP 包 → 校验通过并安装，运行时可加载
- 缺失必需字段的包 → 校验拒绝，错误定位到具体项
- 版本约束冲突 → 拒绝安装并提示

### User Story 5 (P2) — Skill 启用/停用与授权

组织可对 Skill 进行启用/停用与按角色授权；未授权的岗位角色不可调用该 Skill；启停与授权变更留审计。

**Acceptance Scenarios:**
- 停用某 Skill → 运行时不再提供该 Skill 给 Agent
- 授权岗位角色 → 该角色可调用
- 未授权角色调用 → 拒绝并审计（与特性 001 权限码联动）
- 启停/授权变更 → 写入审计通道

### User Story 6 (P2) — Skill 更新与分享

Skill 可被更新（新 ZIP/新版本）与在组织内分享；更新与分享行为留审计，版本可追溯。

**Acceptance Scenarios:**
- 更新 Skill → 生成新版本，旧版本可回看
- 分享 Skill 到组织内其他成员/租户 → 对方可见可装
- 更新/分享操作 → 审计记录操作者与版本

### Notes / Assumptions
- 本特性为**回溯固化**既有能力，目标是把现有行为写成可验收契约，防止回归
- Skill 生命周期服务：services/admin-api/app/services/skill_lifecycle.py + api/routes/skill_lifecycle.py
- Skill 包校验与安装：services/chat-api/app/enterprise_capabilities/skills/ + skill_packages/validator.py + api/endpoints/skill_package_install.py、skill_shares.py、skill_updates.py
- 组织级存储：MongoDB skills 集合 + organization_skill_releases（digest 去重）
- 版本快照不可变：发布后 release 文档不被修改
- 与特性 001（gatekeeper）联动：Skill 调用的授权/审计复用 001 权限码与审计落点
- 与特性 003（文档交付物）解耦：Skill 是能力单元，文档是数据/产物

## Functional Requirements

- FR-1: Skill 草稿可 initialize/save，revision 递增，标记未发布变更（digest 比对）
- FR-2: 发布生成不可变版本快照（digest + snapshot + release notes + 时间戳），版本号唯一
- FR-3: 历史版本回看（最近 20 条），不改变当前已发布态
- FR-4: Skill 反馈收集与版本关联
- FR-5: SkillHub ZIP 包安装前校验（结构/签名/版本约束），校验失败不半装
- FR-6: Skill 启用/停用 + 按角色授权，未授权不可调用
- FR-7: Skill 更新与组织内分享，版本可追溯
- FR-8: Skill 调用、启停、授权、更新、分享、安装全部进入审计通道
- FR-9: 组织级 Skill 存储于 MongoDB，release 用 digest 去重防重复版本
- FR-10: 已发布快照不可变（发布后 release 文档不被修改）
- FR-11: 组织 Skill ZIP 安装的跨服务调用 MUST 直连 `/api/v1/organization-skills/...` 权威路径，MUST NOT 依赖旧 `/api/*` 的 301/308 重定向（`urllib` 不处理 308，重定向响应会变成 `HTTPError` 并最终表现为 502）

## Non-Goals
- 不实现 Skill 全生命周期市场强化（版本灰度/回滚/低质量自动标记）——属规划文档 P2 第 12 项"Skill 市场强化"
- 不实现会话→经验→Skill 自动沉淀闭环（Dream Cycle，特性 004 之后范围）
- 不改变 DSH 运行时 Skill 加载语义
- 不实现 Skill 跨租户/跨组织分发（仅组织内）
- 不引入新的 Skill 包格式（仅 ZIP）

## Success Criteria
- Skill 草稿→发布→回看全链路 100% 可追溯，版本号无重复
- ZIP 安装校验失败 100% 报明确错误（不半装、不静默）
- 未授权岗位角色调用 Skill 拒绝率 100%（审计可查）
- 启停/授权/更新/分享操作 100% 进审计
- 已发布快照不可变性 100%（发布后 digest 不变）

## Further Details
- 技术实现（包校验细节、授权模型、审计落点）由 plan.md 承载
- 与特性 001（gatekeeper）的关系：Skill 调用授权与审计复用 001 权限码模型
- 与规划文档 P2 第 12 项的关系：本特性固化现有"SkillHub + ZIP 安装"，市场强化与沉淀闭环为后续独立特性

### 跨特性关系（被依赖方视角，2026-07-08 双向声明）
- **与 011（dream-cycle）**：004 的 Skill 生命周期**以 011 的自进化草稿为上游来源之一**——011 生成的 Skill 草稿进入 004 的草稿态，人工审阅后发布；004 提供草稿/发布/版本契约。
- **与 016（skill-market-hardening）**：004 的版本模型是 **016 市场侧监控/灰度/回滚/低质量标记的基础**——016 在 004 的 Skill/版本契约之上叠加市场强化，不改变 004 的草稿/发布契约（叠加层）。
- **与 018（capability-asset-registration）**：004 的 Skill **可引用 018 注册的能力资产**——018 的资产经 `skill_refs` 与 004 的 Skill 多对多关联（一个资产可被多 Skill 引用），资产化不改变 004 的 Skill 契约。
- **与 021（unified-context-address）**：004 的 Skill 暴露 `mogo://skill/<org>/<skillId>/<version>` 根（版本快照 digest + 元数据即 L0/L1），L0/L1 复用 004 能力描述；021 委托 004 角色授权（006）做可见性裁剪。

## 落地更正：Skill ZIP 安装代理改用权威路径（2026-11-17，`3b4157e0`）

**背景**：组织 Skill ZIP 安装经 admin-api 代理转发到 chat-api，此前代理请求走旧路径 `/api/organization-skills/install-zip`。按 025 FR-27 的版本化契约，旧 `/api/*` 由 `LegacyApiRedirectMiddleware` **308 永久重定向**到 `/api/v1/*`——而 `urllib.request` 的 `HTTPRedirectHandler` **不处理 308**（仅 301/302/303/307），重定向响应直接变成 `HTTPError`，最终在管理端表现为 **502**。

**修复**：`services/admin-api/app/services/skill_package_proxy.py` 两处调用（ZIP 安装、Skill 依赖动作）改用 `/api/v1/organization-skills/...` 权威路径。

**口径**：本条是 025 FR-27 的**消费侧补齐**——重定向机制对浏览器与外部消费方仍然有效并保留；跨服务调用必须直连权威路径。详见 025 spec「落地更正：跨服务调用必须直连权威路径」。

**影响**：US4（SkillHub ZIP 安装与包校验）此前因代理路径错误整体不可用，安装链路恢复后 FR-5（校验失败不半装）才具备可验证前提。

## 落地更正：组织安装审计不得破坏已成功的安装（2026-11-17，`cd287a89`）

**背景**：组织 Skill ZIP 安装成功落库后，FR-8 审计行 `principal.get("user_id")` 抛 `AttributeError`——`ApiPrincipal` 是 frozen dataclass 而非 dict。接口返回 500 但安装本体已成功，用户见失败而重试，又命中 409 升级确认，形成「装上了却报失败」的误导。

**修复**：`services/chat-api/app/api/endpoints/skill_package_install.py` 组织安装审计改用 `str(principal.user_id or "")`。`admin_service` principal 无 user_id，`record_skill_event` 容忍空值。

**口径**：审计是安装成功的**后置副作用**——审计异常 MUST NOT 把已成功的安装变成 5xx 响应；principal 字段访问一律属性访问，不得用 `.get`。

## 落地更正：组织 Skill 选用门禁链与合并断链（2026-11-17，`c5372538`）

**口径**：`/skills/selectable` 的组织 Skill 门禁链为 **enabled 开关 → 006 岗位策略 `policy.allows_skill`**（运行时技能目录另与 037 resource_access 授权取交集，见 051 R-4）。组织 ZIP 安装默认 `enabled=False`（`installer.py`），管理员须显式启用；角色 `skillAccessMode=all` 或 `selected` 含该 ID 方可通过。

**背景**：9b65e501 删除 `EffectiveEmployeePolicy.allows_skill`/`allows_external_tool` 及授权字段，但合并 7140ef24 恢复了旧调用方而 `position_policy.py` 留在删减态——存在启用的组织 Skill 时 `/skills/selectable` 抛 `AttributeError` → 500，用户端技能选择器中组织技能整体不可见。

**修复**：详见 006 spec「落地更正：EffectiveEmployeePolicy skill/tool 授权恢复」（同一提交）。修复后经网关实测 `GET /api/v1/skills/selectable` 返回 200，组织技能出现在可选列表。

## 落地更正：统一资产生命周期口径（2026-11-18，`specs/045-asset-center/design-2026-11-17-unified-asset-lifecycle-and-org-resources.md`）

来源设计稿 §4/§6（用户 2026-11-18 批准全量落地，Q3/Q5 采纳建议值）。**只追加口径，不重写 FR/US 正文**：
- **发布（publish）** 口径收窄为「把资产内容冻结为不可变版本快照（digest+version），是上架的必要前置，不改变可见性」。技能 platform 的 032 评测门禁 + `organization_skill_releases` 快照维持现状。
- **package（ZIP）安装即发布**（Q3）：安装成功自动产出 1.0.0 快照（包 digest 即版本 digest）；废除 `publication_status="package"` 特值，`authoring_mode=package` 保留为来源标记。此前「package 无发布步骤」的缺口至此补齐。
- **`enabled` 语义收窄为运行时急停开关**（Q5），与发布/上架正交：禁用不影响发布态与上架记录，但运行时拒绝调用、目录带「已停用」徽标。**上架判定不再看 enabled**（修 D2 前后端不一致）。
- 统一谓词 `is_published`/`is_listable`/`is_usable`（设计稿 §4.1）为跨服务单一契约；`is_listable = is_published ∧ active ∧ 租户匹配 ∧ 036 裁剪`，**不含 enabled**。
