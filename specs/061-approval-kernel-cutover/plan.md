# Implementation Plan: 审批内核生产判权切换（061）

**Input**: [spec.md](./spec.md)（OQ1=A 替代+多会签 / OQ2=A 双路由 / OQ3=A 仅开启路径强制 / OQ4=3日×3轮 / OQ5=A 修订056+runbook）
**Tests convention**: test-first（constitution IV）；kernel 任何改动必须 5 副本 byte-identical 同步。

## 决策 → 代码落点

| 决策 | 落点 |
|---|---|
| OQ1=A kernel 成 tool 审批唯一仲裁源 | `ApprovalLayer.evaluate`（admin-api layers/approval.py:231-320）与 `/decide` 端点（gatekeeper_internal.py:225-275）按 `approval_kernel_enabled()` 二分支；关闭分支逐字节不变 |
| OQ1=A FR-9 多会签 | kernel `issue(required_approvals=n)` + `decide` 记录 `approvals[]`（distinct actor 计数，达数才 APPROVED；deny 单票否决）；`approver_id=""` 的票据跳过 R-5 精确匹配（审批人权威在端点 RBAC，与 legacy 同构），非空仍严格匹配 |
| OQ1=A consume | kernel 新增 `ApprovalState.CONSUMED` + `consume(source, source_id, tenant_id, token, actor_id)`：find token_hash+state==APPROVED → CAS revision → consumed；过期→expired；NotFound/Conflict/ActorMismatch 异常族复用；审计 `approval.{source}.consumed` |
| OQ2=A 双路由 | resume 消费：开关开启先 `kernel.consume`，捕获 NotFound → legacy `registry.consume`（存量 ≤5min 窗口）；kernel 冲突/过期不回退（fail-closed） |
| OQ3=A 仅开启路径强制 | verdict detail 增 `ticket_id`（kernel 分支才有）；`gatekeeper_client.GatePlan` → `turn_admission` 执行上下文透传；`action_history.record(..., ticket_id=...)` 写回执；「ALLOW 且 detail 带 approval 且缺 ticket_id」→ 拒绝（错误码 `approval.receipt_ticket_missing`）。票据状态证明由 consume 原子性提供（消费即终态），回执不落热查库 |
| OQ4=3日×3轮 | `scripts/reconcile_approval_kernel_shadow.py --sample N`（真实库 `gate_approvals` 近期票据 → case 还原：approvals[]→decide 序列、consumed→末次批准后加 consume 步）+ 台账 `deliverables/approval-kernel-reconciliation-log.jsonl`（JSON lines 追加）+ 无 mongod exit 2 |
| OQ5=A | 056 spec「默认 True」矛盾处加更正注（口径：代码默认 False，runbook 人工翻）；`docs/runbooks/approval-kernel-cutover.md`：零差异判定标准、翻开关步骤、回滚步骤 |

## 落地口径补充（规划期发现，已并入 tasks）

- **空 approver 语义**：工具审批票据签发期审批人未知（`mirror_issue` 传 `approver_id=""`，
  由 /decide 端 RBAC 决定），与 kernel R-5 严格 `actor_id == approver_id` 冲突。
  口径：`doc.approver_id` 为空时 `decide`/`consume` 跳过精确匹配，但申请人（created_by）
  自批仍拒（与 legacy A2 拦截同构）；非空 approver 保持严格匹配，既有 kernel 测试不受影响。
- **状态证明**：SC-2「票据已消费」由 consume 原子性（APPROVED + revision CAS 恰好一次）
  提供，热路径不回查票据状态；A4 强制仅落非空 ticket_id 透传（spec「落地口径更正」节）。

## 里程碑

- **M1 kernel 能力**（R-3）：consume + CONSUMED 态 + required_approvals 会签 + 空 approver 语义；单测先行；5 副本同步 + 哈希守卫；`ApprovalOutcome`/list_todos 视图补 consumed。
- **M2 判权分支**（US2）：evaluate/decide 端点双路由接线；admin-api 测试先行（开关关闭回归 0 diff 断言 + 开启后全链 fake-db 用例）。
- **M3 回执强制**（US3）：verdict→client→执行上下文→record 透传 + 强制校验 + 错误码登记；chat-api 测试先行。
- **M4 运维化**（US1+OQ5）：--sample + 台账 + runbook + 056 更正注。
- **M5 收尾**：tasks 勾选 + INDEX 登记 + session-log（幂等键 `2026-11-16-approval-kernel-cutover-061`）+ 定向回归 + 分组提交。

## 风险与守护

- 关闭态行为漂移 → M2 测试对 `approval_kernel_enabled()==False` 路径跑既有断言（governance 全套 + gatekeeper 测试）；SC-3 口径。
- 会签语义与 legacy 不齐 → 对账 case 还原覆盖 required_approvals=2 样例（M1 测试直接双跑比对，复用 reconcile 逻辑）。
- consume 竞态（批准后立即双消费）→ revision CAS + 状态 filter 双条件，仅一次 modified_count==1。
- kernel token 与 legacy token 混淆 → 双路由先 kernel 后 legacy，token_hash 各自独立；均无 → 拒（fail-closed）。
