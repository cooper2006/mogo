# Quickstart: 审批内核生产判权切换与回执强制（061-approval-kernel-cutover）

**Feature**: `specs/061-approval-kernel-cutover/spec.md`

## 背景

060 轮对账先行（OQ2=B）后，本特性完成剩余两步：`APPROVAL_KERNEL_ENABLED` 开启时 `ApprovalKernel` 成为工具审批判权主源（签发 → 裁决 → 执行消费），并强制「执行即所批」回执（`ActionReceipt.ticket_id`）。OQ1=A kernel 替代 + 补会签 / OQ2=A 双路由兜底 / OQ3=A 仅开启路径强制 / OQ4=3日×3轮≥20票零差异 / OQ5=A 修订 056 + runbook。

## 变更摘要

| 项 | 要点 |
|---|---|
| kernel 能力 | `kernel.consume`（approved→consumed 一次性、actor 一致性、fail-closed）+ CONSUMED 态 + `required_approvals` 会签 + 空 approver 语义 |
| 双路由 | resume 消费：开启先 `kernel.consume`，NotFound → legacy `registry.consume`（存量 ≤5min 窗口）；冲突/过期不回退 |
| 回执强制 | verdict detail 增 `ticket_id` → `gatekeeper_client` 透传 → `action_history.record(ticket_id=…)`；「ALLOW 且缺 ticket_id」→ 拒绝（`approval.receipt_ticket_missing`） |
| 对账作业 | `scripts/reconcile_approval_kernel_shadow.py --sample N` 真实库票据还原 + 台账 `deliverables/approval-kernel-reconciliation-log.jsonl`；无 mongod exit 2（不假绿） |
| 治理资产 | `docs/runbooks/approval-kernel-cutover.md`（零差异判定 / 翻开关 / 回滚）；056 spec「默认 True」矛盾更正注 |

## 快速验证

```bash
# 开关语义与消费链路（chat-api，需 QA Mongo）
cd services/chat-api
MONGODB_URI=mongodb://127.0.0.1:27018 ./.venv/bin/python -m pytest tests/ -k "approval_kernel or receipt" -q

# 对账作业离线冒烟（无 mongod 应 exit 2，不假绿）
python3 scripts/reconcile_approval_kernel_shadow.py --cases

# 运行态确认开关（生产栈）
kiri exec mogo-chat-api-1 sh -c 'env | grep APPROVAL_KERNEL_ENABLED'
```

## 翻开关

按 `docs/runbooks/approval-kernel-cutover.md`：连续 3 日 × 3 轮 ≥20 票零差异（OQ4）→ 置 `APPROVAL_KERNEL_ENABLED=true`（`.env` 已置 true，热生效）→ 观察 → 异常按 runbook 回滚（取消变量实时回退 legacy 路径）。
