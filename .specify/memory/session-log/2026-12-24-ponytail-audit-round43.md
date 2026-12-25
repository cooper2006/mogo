# 第43轮 ponytail-audit（2026-12-24）

幂等键：ponytail-audit-round43-2026-12-24
提交：见本轮 commit（fix(audit): 修复第43次审计 DLQ 对账重复扣点问题）

## 缺陷（audit42-chat-retry 只读审计确认 1 个高优 + 自查一致）

- services/chat-api/app/token_usage/dispatcher.py：`_run` 在 `_settle_billing(record, first_insert=True)` 成功后，若后续 `_push_service.push(record)` / `repo.mark_push_result(...)` 抛异常，外层 except 调 `_try_dlq_append` 把记录写成 `billing_status="pending"`；每小时 `_reconcile_token_usage` 重放时 upsert_for_billing 返回 first_insert=False（日志已存在），但 `known == "pending"` 又调一次 `_settle_billing(record_model, first_insert=True)` → `deduct_points_after_request`（billing.py:113-138，无 request_id 幂等）对 organizations.used_points 再 $inc 一次，双倍扣点。
- 同类第二条路径：对账 first_insert 首次落库并结算成功后，223-226 的 DLQ processed=true 更新失败/进程崩溃 → 下一轮 first_insert=False、billing_status 仍 pending → 再次结算 → 再次双倍扣点。
- 修法：token_usage_logs 增加 `billing_settled` 原子认领，只在 CAS 成功时扣点。
  - dispatcher.py 新增 `TokenUsageDispatcher._settle_billing_once(record)`：`logs.update_one({request_id, billing_settled: {$ne: True}}, {$set: {billing_settled: True, billing_settled_at: now}})`，matched_count==0 直接 return False；成功后 `_settle_billing(record, first_insert=True)`；结算抛错时用 `$set billing_settled=False` 回滚认领并 re-raise（留待 DLQ 对账重试）。
  - `_run`：仅当 `upsert_for_billing(record)` 返回 first_insert=True（本进程首次落库）时才调用 `_settle_billing_once(record)`；保留原 first_insert 语义，避免升级前无 billing_settled 字段的旧日志被重复提交时再次扣点；结算异常则把记录写 DLQ（认领已回滚，对账可补结算）。
  - `_reconcile_token_usage`：`if first_insert or record.get("billing_status") == "pending"` 时调用 `_settle_billing_once(record_model)`（认领保证已结算过的 request_id 不再扣点），随后统一把 DLQ 标记 processed/billing_status=settled。

## 同轮收尾

- 首次提交 2847ca53 的 `_run` 曾无条件调用 `_settle_billing_once`；收尾时收窄为仅 first_insert=True 时认领，防止旧日志重复提交再次扣点。重跑 tests/test_token_usage_dlq.py：15 passed，exit 0。

## 测试

- services/chat-api/tests/test_token_usage_dlq.py 追加 3 个回归：
  1. test_reconcile_does_not_resettle_after_settled_push_failure：结算成功后 push 失败转 DLQ pending，对账不再 $inc（仅 1 次）。
  2. test_reconcile_retry_after_processed_mark_failure_does_not_double_charge：对账结算后 DLQ 标记失败，下一轮仅 1 次 $inc 并最终 processed。
  3. test_settle_billing_claim_released_when_settlement_fails：结算抛错回滚 billing_settled=False，再次认领成功并只扣一次。
- 验证：tests/test_token_usage_dlq.py 15 passed；tests/token_usage（ignore 处另一个会话 untracked 的 test_usage_page.py）+ tests/llm/test_token_usage_submission.py + test_token_usage_dlq.py 全通过。
- 全量 chat-api pytest 因其他会话 untracked/在途文件 collection error（app.memory.context 等）无法整体跑，非本轮文件；本轮改动文件相关测试均通过。
- scripts/check_python_static.py services/chat-api/app --service chat-api passed（silent-except 61/64）。
