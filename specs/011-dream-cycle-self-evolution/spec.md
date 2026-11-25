# Feature Specification: Dream Cycle Self-Evolution

**Feature Branch**: `011-dream-cycle-self-evolution`

**Created**: 2026-07-08

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 19/19 全勾）

**Input**: 补齐规划文档清单 7（P2，后置，"Agent 越用越聪明"）"Dream Cycle 自进化"：三层 ①经验沉淀（friction 触发）②周期扫描自动发现重复模式生成 Skill 草稿 + 自动建 MR ③低采纳率自动淘汰。与特性 004（SkillHub 沉淀闭环"会话→经验→Skill"）互补。

## User Scenarios & Testing *(mandatory)*

用户故事按优先级排列，每个独立可交付、可测试。

### User Story 1 (P1) — 经验沉淀（friction 触发）

Agent 执行中遇到 friction（重试、纠错、失败后成功、人工介入）时自动捕获经验片段（friction → lesson）；经验片段结构化存储，可被后续复用。

**Acceptance Scenarios:**
- 工具调用失败后成功 → 捕获经验（"该场景下应先 X 再 Y"）
- 人工纠正后 → 捕获纠正经验
- 经验片段 → 落库，含场景/动作/结果/时间

### User Story 2 (P1) — 周期扫描发现重复模式 → Skill 草稿

周期扫描（scheduled job）分析经验片段，发现重复模式后自动生成 Skill 草稿；草稿带元数据（触发条件/步骤/预期效果），不直接发布。

**Acceptance Scenarios:**
- 相似经验重复 N 次 → 生成 Skill 草稿（非直接上架）
- 草稿 → 进 Skill 生命周期（特性 004 草稿态），可人工审阅后发布
- 无重复模式 → 不生成草稿

### User Story 3 (P2) — 自动建 MR（草稿→代码变更）

生成的 Skill 草稿可自动创建 MR/PR（含草稿内容 + 测试 + 说明），供人工审阅合入。

**Acceptance Scenarios:**
- 草稿达到置信阈值 → 自动建 MR
- MR → 含 Skill 定义 + 触发测试
- 人工审阅合入 → Skill 生效
- 低置信 → 不自动建 MR，仅留草稿

### User Story 4 (P2) — 低采纳率自动淘汰

Skill 采纳率（被实际复用次数/推荐次数）低于阈值且长期 → 自动标记淘汰/下线，避免低质量 Skill 污染市场。

**Acceptance Scenarios:**
- Skill 长期低采纳 → 标记 deprecated
- 标记后 → 不再推荐，可人工恢复
- 淘汰事件 → 审计记录

### Notes / Assumptions
- 本特性补齐规划文档清单 7（P2 后置，工作量最大），属缺口新特性
- 现状：仓库无通用自进化（grep 无 learnings/dream/jaccard；"learning" 命中集中在 browser/engine/workflow_cache，属浏览器工作流缓存，非框架层）
- 与特性 004（skillhub-lifecycle）的关系：自进化产出 Skill 草稿进 004 生命周期；004 已声明"会话→经验→Skill 沉淀闭环"为后续范围，本特性即该闭环引擎
- 与特性 002（session-versioning）的关系：经验沉淀源来自会话（commit/share）
- 与特性 010（DAG 编排）的关系：自进化本身可作为周期任务编排
- 置信阈值、扫描周期、淘汰阈值需 clarify
- 属 P2 后置，优先级低于 001/007/008/009/010

## Functional Requirements

- FR-1: friction 事件（重试/纠错/失败后成功/人工介入）自动捕获经验片段；**默认捕获"失败后成功（重试≥1）"与"人工纠正/驳回"两类；"用户显式标记不顺"需用户主动标记**
- FR-2: 经验片段结构化存储（场景/动作/结果/时间）；**字段 = 场景特征向量 / 动作序列 / 结果 / 时间戳 / 来源会话 ID / 用户反馈内容**
- FR-3: 周期扫描发现重复模式，生成 Skill 草稿（非直接发布）；**模式发现 = Jaccard（场景特征向量）+ 编辑距离（动作序列）双指标**
- FR-4: 草稿进特性 004 Skill 生命周期（草稿态，可审阅后发布）
- FR-5: 达到置信阈值自动建 MR（Skill 定义 + 测试 + 说明）；**置信阈值 = Jaccard ≥ 0.7 且样本数 ≥ 5；MR 目标 = 当前租户 Skill 草稿目录（004 草稿态），人工审阅后发布；"测试" = 自动生成输入输出样例断言**
- FR-6: 低采纳率 Skill 自动标记淘汰/下线；**采纳率 = 被复用次数/推荐曝光次数，持续 14 天曝光 ≥ 20 次且采纳率 < 10% 标记 deprecated；与 016 共用 `skill_status.marked_low_quality` 标记位**
- FR-7: 自进化事件（捕获/生成/MR/淘汰）进审计
- FR-8: 扫描周期、置信阈值、淘汰阈值可配置；**扫描复用 `scheduled_tasks`（once/daily/weekly）**
- FR-9: 自动建 MR 前必须可人工审阅（不直接合入）
- FR-10: **草稿与 MR 的关系：草稿是扫描产出的中间态（全部低/高置信模式都生成草稿）；MR 仅高置信（Jaccard≥0.7 且样本≥5）在草稿基础上生成，二者非同一物**
- FR-11: **淘汰标记后"不再推荐"生效范围 = 标记所在租户（不跨租户）**；**淘汰可人工恢复，恢复后重置采纳计数并重新进入推荐**
- FR-12: **草稿堆积上限 = 每租户保留最近 N 份未发布草稿（默认 100，可配），超限清理最旧草稿**；**同一经验片段被多草稿引用时按 Jaccard 去重，仅保留最高置信草稿**
- FR-13: **自进化产物 Skill 的生成侧质量门槛 = 必须含可执行测试样例且预览运行通过，否则不生成草稿（避免污染 004 市场）**

## Non-Goals
- 不实现 Skill 自动合入（必须人工审阅）
- 不实现跨租户经验共享（数据隔离）
- 不实现 Skill 效果 A/B 打分（属 004 市场强化后续）
- 不改变现有 Skill 发布契约（仅在其上游加自进化）
- 不实现通用记忆系统（Memory 粒度属规划文档清单 13）

## Success Criteria
- friction 事件 100% 可捕获经验片段
- 重复模式 100% 生成草稿（非直接发布）
- 低置信 0 次自动建 MR（仅高置信）
- 低采纳 Skill 100% 可标记淘汰
- 自进化全链路 100% 进审计

## Further Details
- 技术实现（friction 检测、模式发现、草稿生成、MR 创建）由 plan.md 承载
- 与特性 004/002/010 的关系已述
- 阈值与周期需 clarify；P2 后置，落地节奏由路线图定

### 跨特性关系（被依赖方视角，2026-07-08 双向声明）
- **与 016（skill-market-hardening）**：011 与 016 **共用同一低质量标记位 `skill_status.marked_low_quality`**（避免双写）——011 从"低采纳沉淀侧"标记，016 从"市场运营侧"标记，同一位。
- **与 004（skillhub-lifecycle）**：011 生成的 Skill 草稿进 004 的草稿态（004 是下游生命周期承载）。
- **与 010（dag-orchestration）**：011 的周期扫描 job 复用 `scheduled_tasks`（once/daily/weekly），**不依赖 010 DAG 引擎**（纯调度任务）。

## Clarify 记录（/speckit-clarify，2026-07-08）

### OQ-1 friction 判定标准
- **决策**：friction 事件 = ①工具调用失败后成功（重试次数 ≥ 1）②人工纠正/驳回信号 ③用户显式标记"这里不顺"。默认捕获前两类，第三类需用户主动标记。

### OQ-2 模式发现相似度算法
- **决策**：**Jaccard（场景特征向量）+ 编辑距离（动作序列）双指标**，阈值由 OQ-3 置信度联动。仓库当前无相似度算法（grep 无 jaccard/similarity/cosine），需新建；首期不引入向量库（控制依赖），用集合/序列特征。

### OQ-3 自动建 MR 置信阈值与目标策略
- **决策**：Jaccard ≥ 0.7 且样本数 ≥ 5 才达"高置信"，触发自动建 MR；MR 目标为**当前租户的 Skill 草稿目录**（004 草稿态，非直接合入主干），人工审阅后发布。

### OQ-4 低采纳率淘汰阈值
- **决策**：持续 14 天推荐曝光 ≥ 20 次且采纳率 < 10% → 标记 deprecated；与 016 市场侧低质量标记共用同一标记位（避免双写）。

### OQ-5 P2 落地节奏
- **决策**：011 作为 P2 后置，**可独立延期，不影响 004/002 已交付能力**；自进化扫描 job 复用 `scheduled_tasks`（已支持 once/daily/weekly 调度）。
