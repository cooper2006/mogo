# Ponytail Audit Round 29 — 员工档案跨租户越权与灰度计数竞态修复

幂等键：ponytail-audit-round29-2026-12-21

## 范围
- 第29轮由 audit29b-tenant 子代理返回 2 条确定性缺陷（其余首轮 8 个子代理因 HTTP 429 配额失败，改由 lead 亲自读码核验），两条均已亲自读码确认：
  1. services/chat-api/app/employees/boundary.py::session_employee_profile 仅按 _id 查 chat_sessions，缺 tenant/user 收窄；用户可控 session_id 可跨租户/跨用户读取他人员工档案快照，借他人 employee_id 绕过白名单（铁证：dsh_chat.py:322 同处已用 {user_id} 归属校验）。
  2. services/admin-api/app/api/routes/skill_canary.py record 端点用 find_one→record_calls→replace_one 整文档覆盖，并发上报灰度计数会互相覆盖丢更新（replace_one 整文档写回 call_count/error_count）。
- 本轮另有大量只读核验判定为安全/死代码/低风险，不计入缺陷（详见对话历史）：前端 v-html 经 DOMPurify/URL allowlist 净化；libreoffice subprocess 显式检查 returncode；script_backend subprocess 由 executor.py:205 检查 returncode；webhook SharedNonceCache SET NX EX 正确；计费 settle_points_reservation 与 reserve_quota_points 条件一致；stream_evaluation 无调用方（死代码）；setTimeout 无清理均为一次性 UI 延时。

## 改动
- services/chat-api/app/employees/boundary.py：session_employee_profile 签名加 tenant_id/user_id（keyword-only），查询改 add_tenant_scope({_id: oid, user_id: str(user_id)}, tenant_id)；enforce_employee_skill_boundary / enforce_employee_tool_boundary 两处调用点传 tenant_id/user_id。
- services/chat-api/tests/employees/test_employee_b1.py：所有 chat_sessions seed 补 tenant_id=TENANT/user_id=MEMBER；新增 test_employee_skill_boundary_ignores_foreign_session_profile，断言跨用户/跨租户均读不到档案且不写 gate_events；所有直接调用点补传参。
- services/admin-api/app/api/routes/skill_canary.py：新增模块级 _record_calls_atomically(db, skill_id, *, calls, errors)，用 update_one $inc{call_count, error_count} + 有增量 $set{state: RolloutState.RUNNING.value}；matched_count==0 或后续 find_one 为 None 抛 404 rollout_not_found；import RolloutState；record 端点改调该函数并 return data=data。
- services/admin-api/tests/test_canary_ratio.py：import _record_calls_atomically；新增 test_record_calls_endpoint_increments_atomically，_Coll 补 async find_one + update_one（$inc/$set 真累加并记 self.updated），_DB.__getitem__ 断言 skill_rollouts；asyncio.run 两次调用断言 10→14 累加、两次均带 $inc、state=running。

## 验证
- chat-api tests/employees：44 passed（pytest -q --tb=no -p no:warnings），含新增跨租户用例。
- admin-api 全量 pytest -q --tb=short -p no:warnings：100% 通过（含 test_canary_ratio / test_skill_market）。
- python3 scripts/check_python_static.py：chat-api passed（silent-except 61/64）、admin-api passed（24/24）。
- check_fail_open_patterns.py：No fail-open anti-patterns detected；check_default_tenant_literals.py：OK no bare default tenant literals；check_uuid_hex_usage.py：无新增 uuid4().hex 实体主键用法。
- 工作区仅 4 个本轮 tracked 文件改动（127 insertions/30 deletions）；其他会话在途文件与 session-log 全程未触碰。
