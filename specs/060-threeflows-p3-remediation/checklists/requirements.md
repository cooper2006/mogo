# Requirements Checklist: 三流复审未闭环项整改（060）

**Purpose**: 校验 060 规约的完整性、可测性与内部一致性（6 个 UQ / FR-1~6 / OQ1~6 / SC-1~5 及延后项口径）。
**Created**: 2026-11-25（r7 审计补齐；原规格 2026-11-16 落地）
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [quickstart.md](../quickstart.md)

**Note**: 本清单依据 spec/plan/tasks 与 spec.md「验收标准」节的 2026-11-16 机检结论生成，逐条对应真实条目。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## Content Quality

- [x] CHK001 无实现细节泄漏到「背景/用户故事」层：定位聚焦 6 个未闭环项的租户影响，落点在「需求规格」FR 表与 plan
- [x] CHK002 聚焦用户价值（purge 失败不留活租户、审批执行即所批、结算正文一致、租户口径统一），而非代码组织
- [x] CHK003 面向非技术干系人可读：每个 User Story 含 Priority、Why this priority、Independent Test、Acceptance Scenarios
- [x] CHK004 无 `[NEEDS CLARIFICATION]` 残留；OQ1~OQ6 于 2026-11-16 全部拍板（A/B 决议表）
- [x] CHK005 非目标显式声明：不改 D1 合规留存、不动 `audit_events` 全局链、不重构 056 之外旧审批 UI 语义

## Requirement Completeness

- [x] CHK006 FR-1~FR-6 逐项对应 G1~G6，且每条给出 OQ 依据与落点（purge 阶段顺序 / 056 接线 / assistant_kind 透传 / 字面量收敛 / 审计持久化 / 扫描器增强）
- [x] CHK007 6 个用户故事全部有可独立测试的验收点，与 FR-1~6 覆盖关系明确
- [x] CHK008 范围边界清晰：本轮 G2 仅做「影子对账先行」，ticket_id 强制（A4）明确延后，切换本身不在范围
- [x] CHK009 依赖与假设显式（依赖 056 kernel 与 061 承接 A4；不新增数据库拓扑）
- [x] CHK010 所有 FR 可测：spec「验收标准」节给出 SC-1/3/4/5 + G6 + G2 的机检结论与套件名
- [x] CHK011 SC-1~SC-5 均为可观测判据（restore 拒绝率、ticket_id 携带率、投影逐条一致、CI 拦截、审计失败可见）
- [x] CHK012 关键实体字段完整：`TenantPurgeJob`（锁/游标/失败态）、`ApprovalTicket`、`ActionReceipt.ticket_id`、`KernelEventWrite`

## Feature Readiness

- [x] CHK013 OQ 决议与验收口径一致：OQ1=A 对应 SC-1 阶段顺序反转、OQ3=B 对应 SC-4 全树收敛、OQ4=B 对应 SC-5 outbox
- [x] CHK014 延后项如实登记不代勾：SC-2 / A4 强制（ticket_id 必填 + 非 approved 拒绝）按 OQ2=B 留空，并注明由 061 承接、运行事实待运维翻开关后达成
- [x] CHK015 失败语义与回滚路径明确：purge 任一上游失败时租户数据完整可枚举、重试收敛；审计写失败落 outbox + 60s 重放 + dead letter
- [x] CHK016 跨特性衔接说明充分：A4 延后项的后续归属（061 + 运维轮）与 FR-9 会签语义承接已在 061 spec 记录，不静默丢失

## Constitution / Cross-feature

- [x] CHK017 CI 门禁守卫有落点：`check_default_tenant_literals.py` 接线 quality-gate.yml；`check_fail_open_patterns.py` 增 Pattern 5/6 且限 governance/approval 目录
- [x] CHK018 与 020 租户隔离、022 fail-closed、025 GET 无副作用等条线的约束已复核；字面量白名单豁免（core/tenant.py、显式豁免、测试夹具）范围收敛
- [x] CHK019 5 副本 byte-identity 守卫（`test_approval_kernel_copies.py`）保持全绿，kernel 变更不破坏 056 既有契约

## Notes

- 证据来源：spec.md「验收标准」节（2026-11-16 机检口径）、quickstart.md、tasks.md；复核时以这些落点为准。
- 唯一留空的需求质量点在运行事实（SC-2 的 100% 携带/拒绝证），属运维翻开关后的验证，本清单不代勾。
