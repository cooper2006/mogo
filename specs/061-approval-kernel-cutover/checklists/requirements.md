# Requirements Checklist: 审批内核生产判权切换与回执强制（061）

**Purpose**: 校验 061 规约的完整性、可测性与内部一致性（R-1~R-8 / OQ1~OQ5 / SC-1~SC-4 及范围外与回滚）。
**Created**: 2026-11-25（r7 审计补齐；原规格 2026-11-16 OQ 全部拍板）
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [quickstart.md](../quickstart.md)

**Note**: 本清单依据 spec 的 R-1~R-8、OQ 决议表、SC 与「落地口径更正」节生成，逐条对应真实条目。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## Content Quality

- [x] CHK001 无实现细节泄漏到「背景/用户故事」层：定位聚焦「kernel 成为 tool 审批主源 + 回执强制」，技术落点在 R-1~R-8
- [x] CHK002 聚焦用户价值（对账可信、判权单一仲裁源、执行即所批），而非代码组织
- [x] CHK003 三个用户故事均含 Priority、Why、Independent Test 与 Given/When/Then 场景
- [x] CHK004 无 `[NEEDS CLARIFICATION]`；OQ1~OQ5 于 2026-11-16 全部拍板（A 替代 / A 双路由 / A 仅开启路径强制 / 3日×3轮≥20票 / A 修订056+runbook）
- [x] CHK005 范围外显式声明：portal/SOP 不切换、`gate_approvals` 历史数据只读保留、`validate_and_consume` 不物理删除、推送/部署/env 变更人工执行

## Requirement Completeness

- [x] CHK006 R-1~R-8 完整覆盖：抽样还原保真、台账 JSONL、kernel.consume（CAS + CONSUMED + fail-closed）、判权分支（开关只读一次）、存量双路由兜底、回执 ticket_id 透传、错误码登记、开关默认与 runbook
- [x] CHK007 关键实体齐备：`ApprovalTicket`（新增 state=consumed）、`ReconciliationRound`、`ActionReceipt.ticket_id`（接通生产写入 + 强制校验）
- [x] CHK008 OQ3 最终口径在「落地口径更正」节明确：证明机制由「读时校验」改为「消费即证明」（consume 原子性 + CAS 恰好一次），并声明与 060 原文语义等价；FR-9 会签语义承接须显式记录（SC-4），不得静默丢失
- [x] CHK009 所有 R 可测：R-3 有 5 副本 byte-identical 哈希守卫，R-4 有「关闭态逐字节一致」回归判据，R-8 有 3 轮零差异门槛
- [x] CHK010 SC-1~SC-4 可观测：台账轮次留痕、ticket_id 100% 携带、关闭态 0 差异、判权差异报表可见
- [x] CHK011 错误码具体：`approval.consume_invalid`、`approval.receipt_ticket_missing` 要求登记 `docs/error-codes.md`

## Feature Readiness

- [x] CHK012 开关策略完整：代码默认 False、翻开关门槛（连续 3 自然日 × 每日 ≥1 轮 × 每轮 ≥20 抽样，diff_count=0）、人工确认 + 部署 env 变更 + 回滚指引（env false 即回 legacy，在途票据由 5min resolve_timeout 自然收敛）
- [x] CHK013 风险与回滚对症：consume 语义差异（一次性消费/actor 校验/过期判定）以对账 case 覆盖 consumed 态还原先行；在途票据不阻塞 legacy
- [x] CHK014 与 060 的衔接明确：060 的 SC-2/A4 延后项由本特性承接，运行事实（100% 携带/拒绝）待运维按 OQ4 翻开关后达成——需求质量层面口径已闭环

## Constitution / Cross-feature

- [x] CHK015 fail-closed 约束落实：非 approved/过期/actor 不符一律抛既有异常类型（NotFound/Conflict），不引入放行分支
- [x] CHK016 回归面控制显式：开关关闭分支代码路径与现状逐字节一致（回归 0 差异），portal/SOP 两来源不切换（061 口径一致）
- [x] CHK017 文档一致性处理有留痕：OQ5 要求修订 056 spec 记载「默认 False + runbook 翻开关」最终口径，消除 spec 与实现的矛盾文本

## Notes

- 证据来源：spec.md「Open Questions」「落地口径更正」「范围外」「风险与回滚」节；复核时以这些落点为准。
- 本清单校验需求质量；开关翻启动作与 3 日×3 轮零差异的运行事实验证属运维轮，不在本清单勾选范围。
