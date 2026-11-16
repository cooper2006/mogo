# Tasks: 三流设计复审 P3 收口（060-threeflows-p3-remediation）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)
**Tests convention**: test-first（constitution IV）；未受影响模块不重复全量测试。

## Phase 1 — G1 purge 阶段顺序反转（P1 · MVP）

- [x] T001 [P] 在 `services/admin-api/tests/test_tenant_purge.py` 新增 red 测试：mock `_phase_mongo/_phase_vectors/_phase_files`，断言 `run_purge` 调用次序为 vectors→files→mongo；并断言向量阶段执行时 `knowledge_documents` 尚未被 mongo 阶段删除（清单可见回归）。 —— ✅ `test_run_purge_orders_vectors_files_before_mongo` + `test_vector_phase_sees_documents_before_mongo_deletes_them`（red→绿）。
- [x] T002 修改 `services/admin-api/app/services/tenant_purge.py` `run_purge()`：阶段编排重排为 vectors→files→mongo；更新模块头注释与 FR-033 段描述；确认失败路径（FR-033 `_record_purge_failure`）语义不变。 —— ✅ `run_purge` 重排 + 模块头/理由注释；失败路径语义未动。
- [x] T003 运行 purge 相关测试全绿（含 T001 转绿）；失败重试收敛用例（vectors 失败后重跑，document 清单仍在 mongo、二次成功）。 —— ✅ purge 套件 40 项全绿（守卫测试同时覆盖新增 outbox 集合）。

## Phase 2 — G3 / G4 / G6 一致性组（P2/P3）

- [x] T004 [P] [G3] `services/chat-api/tests/.../test_turn_recovery.py` 新增 red parity 测试：恢复投影调用 `events.project` 时携带 `assistant_kind`，断言恢复文本进入 final_answer（与 `turn_runner` 在线路径同构断言）。 —— ✅ 实落 `tests/dsh_runtime/test_turn_recovery_assistant_kind.py`（parity 双路比对，plan 中 test_turn_recovery.py 磁盘不存在）。
- [x] T005 [G3] 修改 `turn_recovery.py:67-69`：按 event 派生/传入 `assistant_kind`；历史无字段记录以 `final_answer` 缺省并注释（OQ5=A）。 —— ✅ `ingest_once` 复用 `classified_turn_events`；OQ5=A 缺省注释。
- [x] T006 [P] [G4] 全树盘点裸 `"default"` 租户字面量命中点（`rg '"default"' services/chat-api/app`），列出需收敛清单；确定豁免（`core/tenant.py` 常量定义 + `# default-tenant-exempt:` 注释）。 —— ✅ 命中盘点 + 豁免两处（cache namespace / quota project_id）。
- [x] T007 [G4] 逐点替换为 `DEFAULT_TENANT_ID` / `resolve_tenant_id()`：`im_gateway/bindings.py`、`llm/model_router.py:195-196`、`memory/store.py:62`、`cache/manager.py:362`、`quota_policy.py:239` 等。 —— ✅ ~47 文件收敛（脚本化 + import 审计）；链式回退改 `resolve_tenant_id`。
- [x] T008 [G4] 新增 CI 守卫 `scripts/check_default_tenant_literals.py`（AST/正则扫描，豁免规则 + exit code），并自测正反例。 —— ✅ 守卫脚本 + quality-gate.yml 接线 + 正反例自测 2 项；全树 exit 0。
- [x] T009 [P] [G6] `scripts/tests`（或就近测试）新增 fail-open 扫描器新模式用例：`except: pass`、变量形 allow，且仅 governance/approval 目录生效（OQ6=A）——red。 —— ✅ `tests/test_fail_open_scanner_extra.py` 5 项。
- [x] T010 [G6] 扩展 `scripts/check_fail_open_patterns.py:66-150`：新增两类模式 + 目录作用域限定；保持 `# fail-open-exempt:` 豁免。 —— ✅ Pattern 5/6 + `_in_governance_scope`；human_approval deadline fail-closed 实修 + 3 处显式豁免。
- [x] T011 [P] 运行 chat-api 受影响测试（turn_recovery、tenant 相关、governance）全绿。 —— ✅ governance/orchestration/dsh 定向 239 passed / 5 skipped（既有环境跳过）。

## Phase 3 — G2 / G5 新增作业组（P2）

- [x] T012 [P] [G5] chat-api 新增 `approval_audit_outbox` 行为测试（red）：审计 sink 抛错时 outbox 落一行 + 指标递增；重试成功后出箱。 —— ✅ `tests/governance/test_approval_audit_outbox.py` 6 项（park/replay/attempts/dead/lost 不抛）。
- [x] T013 [G5] 实现审批审计 outbox：失败分支写业务库集合（payload/重试计数/状态）+ 后台重试 + 失败计数指标；不新增 DB 拓扑。 —— ✅ outbox + `flush_audit_outbox` 60s 循环 + parked/replayed 指标挂 registry + dead-letter；tenant 顶层键入 purge 白名单；5 副本同步。
- [x] T014 [P] [G2] 新增 `scripts/reconcile_approval_kernel_shadow.py`：对同一输入跑 kernel vs legacy，比对 decision/tier/reason，输出 JSON 差异清单；差异>0 非零退出不阻断。 —— ✅ `scripts/reconcile_approval_kernel_shadow.py`：真实双状态机内存重放、三元组报表、非零退出不接 CI 阻断。
- [x] T015 [G2] 对账作业自测（一致/不一致样例各一组）；确认 056 影子开关默认 False 未被改动、5 副本哈希守卫仍绿。 —— ✅ `tests/test_approval_shadow_reconcile.py` 一致/不一致样例 + 影子开关默认 False 断言；copies 守卫绿。

## Phase 4 — 收尾

- [x] T016 更新 `specs/INDEX.md`（060 登记）与 spec.md 验收勾选（按实测，机检口径同 059）。 —— ✅ INDEX「六（补 11）」登记 + spec 验收节机检口径 + Status Implemented（SC-2 按 OQ2=B 如实留空）。
- [x] T017 写 `.specify/memory/session-log/2026-11-16.md` 本轮 session（幂等键 `2026-11-16-threeflows-p3-sdd-060`）。 —— ✅ session-log `2026-11-16-threeflows-p3-sdd-060` 段落。
- [x] T018 全量回归本轮触及模块；记录遗留失败（区分 pre-existing）。 —— ✅ 触及模块定向回归全绿；pre-existing 环境失败沿用 P2 轮 worktree 结论区分记录。

## Dependencies（顺序）

- T001→T002→T003（G1 独立可先行、可独立提交 M1）
- T004→T005；T006→T007→T008；T009→T010（G3/G4/G6 互不依赖，可并行）
- T012→T013；T014→T015（G2/G5 互不依赖）
