# Tasks: 审批内核生产判权切换（061-approval-kernel-cutover）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)
**Tests convention**: test-first；kernel 改动必须同步 5 副本并通过哈希守卫。

## M1 — kernel 能力（R-3，前置全部）

- [x] T001 [P] kernel 行为测试先行（chat-api tests/governance）：consume 一次性/非 approved 拒/actor 一致性/过期；required_approvals=2 会签（distinct actor、单票否决、达数才 approved）；approver_id="" 时 decide 跳过 R-5 精确匹配但仍拦申请人自批（与 legacy 端点语义同构）；CONSUMED 态进 list_todos("all")。red。
- [x] T002 kernel 实现：`ApprovalState.CONSUMED`、`issue(required_approvals=1)`、`decide` 会签路径（approvals[] + 计数）与空 approver 语义、`consume()` + 审计；`__all__` 不变项核对。
- [x] T003 5 副本 byte-identical 同步；`test_approval_kernel_copies.py` + governance 全套绿。

## M2 — 判权分支（US2）

- [x] T004 [P] admin-api 测试先行：开关关闭时 `ApprovalLayer.evaluate`/`/decide` 行为与现状一致（沿用既有断言）；开关开启时 require_approval 由 kernel 签发票据（approval_tickets 非 shadow、detail 带 ticket_id）、/decide 走 kernel.decide、resume 走 kernel.consume 仅一次；存量 legacy pending 双路由兜底（kernel NotFound→legacy）。red。
- [x] T005 `ApprovalLayer.evaluate` + `gatekeeper_internal./decide` 按 `approval_kernel_enabled()` 二分支接线（同一请求内只读开关一次；关闭分支零改动）。
- [x] T006 admin-api governance 全套 + gatekeeper 回归绿；`check_fail_open_patterns.py` exit 0。

## M3 — 回执强制（US3，仅开启路径）

- [x] T007 [P] chat-api 测试先行：verdict detail ticket_id 经 `gatekeeper_client`→`turn_admission` 执行上下文→`action_history.record` 落 `ActionReceipt.ticket_id`；ALLOW+approval 但 ticket_id 缺失→拒绝 + 错误码 `approval.receipt_ticket_missing`；开关关闭路径不强制。red。
- [x] T008 透传接线 + `record(..., ticket_id=...)` + 强制校验；`docs/error-codes.md` 登记 `approval.receipt_ticket_missing` / `approval.consume_invalid`。
- [x] T009 chat-api governance/browser/turn_admission 相关测试绿。

## M4 — 对账运维化 + runbook（US1 / OQ4 / OQ5）

- [x] T010 [P] `reconcile_approval_kernel_shadow.py --sample N` 测试先行：fake 集合注入还原逻辑（approvals[]→decide 序列、consumed 还原含 consume 步、required_approvals 保真）；无 mongod 环境分支 exit 2；台账 JSON lines 追加字段齐全。red。
- [x] T011 实现 --sample + 轮次台账 `deliverables/approval-kernel-reconciliation-log.jsonl`；`--cases`/冒烟模式不回归。
- [x] T012 `docs/runbooks/approval-kernel-cutover.md`（零差异判定 3日×3轮≥20票、翻开关步骤、回滚=env false+resolve_timeout 收敛）；056 spec 加「默认 False + runbook」更正注。

## M5 — 收尾

- [x] T013 specs/INDEX.md 登记 061；spec 验收节机检勾选；session-log（幂等键 `2026-11-16-approval-kernel-cutover-061`）。
- [x] T014 定向回归（两服务治理/门禁/回执 + 扫描器 + 对账冒烟）；分组提交并推送 origin（用户已授权本轮提交推送模式，仍按次确认）。

## Dependencies

- T001→T002→T003（M1 前置一切）；T004→T005→T006；T007→T008→T009（依赖 M1 的 consume/ticket_id）；T010→T011（依赖 M1 会签/consume 语义）；T012 独立；M5 最后。
