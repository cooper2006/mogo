# SDD 过程债务清单：49 个 Draft spec（均已闭合）

> 生成日期：2026-11-25 · 口径：r7 全量 QA 审计（standard 深度）
> 工作区：`/Users/cooper/Github/mogo/specs`
> **闭合状态（2026-11-25）**：下列 49 份 spec 的 `Status` 已全部由 `Draft` 更新为 `Implemented`（每份仅改 1 行、正文零改动），本清单保留为审计留档。追加指令后 045（原无 Status）/ 061（原 Approved）亦统一为 Implemented。现全项目 Draft=0、Approved=0、缺失=0、Implemented=63、Design Baseline=1（017 合法态）。
> 说明：本清单登记的是**状态字段层面的过程债务**，不代表功能未实现。全部 64 个特性均已在磁盘落盘并通过 r7 的代码/测试/生产门禁。

## 一、054 资源中心 —— 已落盘（原在途项，本日闭合）

| 编号 | 特性 | 状态 | 出处 |
|---|---|---|---|
| 054 | 资源中心（resource center） | **已落盘**（2026-11-25 反向补齐五件套，Status=Implemented，tasks 17/17） | `specs/054-resource-center/` · `specs/INDEX.md` 第十八节 |

- 原状态：由其它会话在途、磁盘未落地（INDEX 多处历史记载）。代码实际已于 11-10 ~ 11-18 落地（提交 `3ec08f99`/`e5a5f447`/`f8521ce8`），仅 spec 目录缺失。
- 本轮按磁盘代码与提交记录反向落盘 spec/plan/tasks/quickstart/checklists 五件套，未改运行时代码。
- 磁盘目录数由 63 重扫为 **64**（001–064）；tasks 勾选率重扫 **1896/1908 = 99.37%**。

## 二、spec Status 曾为 Draft 的 49 项（已全部闭合为 Implemented）

下表 Status 列为**审计时（闭合前）原文**，取自各 `spec.md` 的 `**Status**:` 首行；带括号备注的 3 项当时已自述实现推进。2026-11-25 已统一更新为 `Implemented`（特殊注记见「四、判定与建议」），表格保留原值作为审计留档。

| # | 特性 | Status 原文 |
|---|---|---|
| 001 | gatekeeper-governance | Draft |
| 002 | session-versioning | Draft |
| 003 | document-ingestion-delivery | Draft |
| 004 | skillhub-lifecycle | Draft |
| 005 | knowledge-rag-research | Draft |
| 006 | position-rbac-admin | Draft |
| 007 | llm-gateway-resilience | Draft |
| 008 | ops-dashboard | Draft |
| 009 | hooks-interception | Draft |
| 010 | dag-orchestration-engine | Draft |
| 011 | dream-cycle-self-evolution | Draft |
| 012 | a2a-agent-gateway | Draft |
| 013 | multi-im-entry | Draft |
| 014 | business-semantic-index | Draft |
| 015 | knowledge-graph-layer | Draft |
| 016 | skill-market-hardening | Draft |
| 018 | capability-asset-registration | Draft |
| 019 | harness-elastic-config | Draft |
| 020 | platform-multi-tenancy | Draft |
| 021 | unified-context-address | Draft |
| 022 | security-hardening | Draft |
| 023 | observability-resilience | Draft |
| 024 | deployment-hardening | Draft |
| 025 | api-contract-hardening | Draft |
| 026 | performance-scalability | Draft |
| 028 | user-web-trajectory-tab | Draft |
| 029 | user-web-sso-receiver | Draft |
| 030 | ontology-data-permission | Draft（已落地部分代码，见 §「实现状态」） |
| 031 | model-provider-discover | Draft（已落地部分代码，见 §「实现状态」） |
| 032 | eval-gate | Draft |
| 033 | canary-rollout | Draft |
| 034 | credential-encryption | Draft |
| 035 | cost-attribution | Draft（2026-10-30 按五维修订） |
| 036 | trust-rating | Draft |
| 037 | unified-portal | Draft |
| 038 | egress-sandbox | Draft |
| 039 | visual-orchestration | Draft |
| 040 | model-tier-routing | Draft |
| 041 | connector-market | Draft |
| 043 | session-replay | Draft |
| 044 | multi-agent-modes | Draft |
| 046 | project-dimension | Draft |
| 047 | quota-discoverability | Draft |
| 048 | business-line-removal | Draft |
| 049 | project-members | Draft |
| 050 | sop-human-handoff | Draft |
| 051 | digital-employee-profile | Draft |
| 052 | team-collaboration-mode | Draft |
| 053 | plaza-template-distribution | Draft |

**合计：49 项**，占 64 个磁盘目录的 76.6%（审计时为 49/63 = 77.8%；054 落盘后分母变 64）。

## 三、口径对照（其余 15 项为何不在原 49 清单内）

| 类别 | 数量 | 编号 |
|---|---|---|
| 审计时非 Draft（Implemented / Design Baseline / 其它决议态） | 14 | 017、027、042、**054（本日落盘）**、055、056、057、058、059、060、061、062、063、064 |
| 审计时无 `Status` 字段 | 1 | 045（asset-center） |

> 追加指令后 045/061 亦统一为 Implemented；最终全项目 Status：Implemented 63 / Design Baseline 1（017）/ Draft 0 / 缺失 0。

## 四、判定与建议

- 这 49 个 Draft 字段滞后于实现，是**治理债务，不阻塞发布**（与 r6/r7 判定一致）。
- 030 / 031 / 035 的括号备注表明对应 spec 已自述"部分落地 / 修订"，更新 Status 时优先核对这三份的正文。
- 本轮按用户指令统一闭合：先逐份核实落地证据（tasks 勾选 / INDEX 批次总述 / 磁盘代码核查）再改，并对 024/030/031/035/036 保留特殊注记，避免"一律 Implemented"造成不实断言；045/061 亦在追加指令后按同样口径统一。
- 054 已由本轮反向落盘并闭合（Status=Implemented，不计入 Draft）；INDEX.md 已按口径重扫目录计数（63→64）与 tasks 勾选数（1896/1908）。
