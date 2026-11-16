# MOVO 通用设计复审报告（业务流 / 数据流 / 审批流）· 2026-11-16

- **复审对象**：现有代码与设计，从**业务流、数据流、审批流**三条通用设计主线切入（非测试通过率审计，与同日 `QA-AUDIT-STANDARD-2026-11-16.md` 互补）
- **复审深度**：设计层穿透——沿数据流追踪状态机与读写口径，验证跨服务契约、幂等、失败路径与不可变性承诺
- **基准**：HEAD `2408c710`（11-14 全量合并 A1 + `f172584d` 恢复上游实现之后）
- **方法**：三个只读子代理并行深挖三流 + 主审对每条高危发现做源码逐行复核（带 `文件:行号`）；**未修改任何产品代码**（本轮为复审定位，修复建议单列）
- **逐条勾说明**：每项带 `[ ]`，`[x]` = 复核确认合理 / 已闭合，`[ ]` = 确认缺口或需决策。判定用词：`合理` / `缺口` / `风险` / `已知保留`

---

## 0. 一句话结论

- [x] 三流的**主干设计成立**：对话执行、租户生命周期、审批矩阵的核心状态机与数据结构完整，32-hex 终态、`main_id`→`tenant_id` 迁移、fail-closed 的 R4 红线在代码层可证。
- [ ] 但存在 **3 项 P1 设计缺陷**与 **6 项 P2 缺口**，集中在「状态机互斥」「不可变审计链 vs 租户清除」「审批判权未接线」「失败开放」四类——**均是设计层决策问题，本轮未改代码，逐条给出修复方向供决策**。
- [ ] 最重要的一条：`audit_events` 全局哈希链被租户清除按 `tenant_id` 删除，**删除任一租户将永久破坏审计链完整性**，且与 ≥180 天留存承诺矛盾（D1）。

---

## 1. 业务流复审

### 1.1 核心对话流（请求 → 会话 → DSH 执行 → 投影 → 回显）

- [x] **合理**：主链路 `turn_runner` 事件投影 → `KernelEventWrite` → 持久化 → 前端 item 回显的结构清晰；`assistant_kind` 从 `turn_runner.py:161` 传入并在 `projection.py:66` 正确区分 commentary / final_answer。
- [ ] **缺口（B1，中）**：恢复路径未传 `assistant_kind`，与实时路径读写分叉。
  - 证据：实时 `services/chat-api/app/dsh_runtime/turn_runner.py:161-166` 传 `assistant_kind=...`；恢复 `services/chat-api/app/dsh_runtime/turn_recovery.py:67-69` 的 `self._events.project(...)` 未传 → `projection.py:66` 将该事件判为 `final_answer`，而恢复侧正文提取只收 final_answer（`turn_recovery.py:301` _assistant_text）。
  - **注意**：HEAD `2408c710` 只修了 `repository.project` 的签名转发，**未修恢复调用点**。后果：重启回放正文与实时落库可能不一致。
  - 修复方向：`ingest_once` 从持久化事件的 payload/binding 恢复 `assistant_kind` 后透传；需先确认恢复数据源是否保留该字段（涉及语义决策）。

### 1.2 多租户业务流（供给 → 归档 → 恢复 → 清理）

- [ ] **缺口（B2，P1）**：purge 与 restore 无互斥，活跃租户可被误清。
  - 证据：入口仅在请求时查一次 `archived`（`services/admin-api/app/api/routes/platform/tenants.py:244`），后台 `run_purge` 全程不复查状态（`tenant_purge.py:657` 起）；三阶段耗时期间 `restore_tenant`（`tenant_lifecycle.py:145-153`）可把行翻回 active；收尾墓碑 update 条件 `{status:{$ne:purged}}` 仍强改（`tenant_purge.py:721-724`）→ **已恢复的活跃租户数据被清空并标记 purged**。无 CAS / 租约 / 互斥锁。
  - 修复方向：purge 任务持租约或 status CAS（`archived → purging`），restore 见到 `purging` 即拒；收尾 update 带 `status:archived` 前置条件，失败即中止。
- [ ] **缺口（B3，P1）**：purge 三阶段非事务，失败不可回滚。
  - 证据：mongo 阶段先删全量业务数据（`tenant_purge.py:670-677`），vector/files 失败仅保留 archived（`:702-710,748-758`）；此时 restore 会造出「活跃但空数据」租户。
  - 修复方向：改为「先向量/文件、后 mongo」的不可逆顺序，或引入 purge 中间态 + 补偿任务；至少在向量失败时禁止 restore。

### 1.3 员工 / IM / A2A 入口流

- [ ] **缺口（B4，P1）**：A2A 入站身份解析结果被丢弃 + task 无租户隔离。
  - 证据：`a2a.py:99-101` `await _resolve_session_user(authorization)` 的返回值未接收；`_lifecycle` 为模块级全局、键仅 taskId（`a2a.py:132-141`、`a2a/protocol.py` TaskLifecycle）→ 跨租户相同 taskId 可串号 / 重放；而出站却从 identity 取 tenant_id（`a2a.py:197`），口径分裂。
  - 修复方向：接收 principal 并绑定到 task；`TaskLifecycle` 键改为 `(tenant_id, taskId)`。
- [ ] **缺口（B5，中）**：`tenant_id` 入口口径分叉，无统一 principal 收敛。
  - 证据：A2A / IM 用字面量 `"default"`（`a2a/agent_card.py:65,98`、`im_gateway/binding_store.py:37`、`im_gateway/routing.py:44`），员工 Key 从 key 记录取（`employees/api_key_auth.py:49,68`）。多条入口各算各的 tenant_id。
  - 修复方向：入口统一走 principal resolver，禁止裸 `"default"` 字面量参与数据键。

### 1.4 定时任务流

- [ ] **缺口（B6，中）**：`running` 状态机断点，停机即永久悬挂。
  - 证据：run 先置 `running`（`scheduled_tasks/dsh_execution.py:197-206`），但恢复只认 `queued/dispatching`（`scheduler.py:194-195`）；停机直接 cancel observer（`dsh_execution.py:119-125`）→ `running` 的 run 无复核路径，永久悬挂。另 `delete_job` 不级联 RUNS（`repository.py:149-155`）。
  - 修复方向：启动时扫描超时 `running` 重置为 `queued`；`delete_job` 级联删除其 RUNS。

---

## 2. 数据流复审

### 2.1 主键与 ID 流

- [x] **合理**：32-hex 终态守卫清晰——`generate_hex32_id` / `is_valid_backend_id` / `to_backend_id`（`admin-api/app/core/ids.py:39,62-66`）；迁移脚本含 plan/apply/verify/rollback 与复合键白名单（`scripts/migrate_ids_to_hex32.py:51-68,421-437`）；`main_id` 生产代码已无 DB 字段读写（仅函数参数/局部变量）。

### 2.2 租户数据分区与清除闭环

- [ ] **缺口（D1，P1）**：`audit_events` 全局哈希链被按租户删除 → 链永久损坏。
  - 证据：`audit_events` 是全局单链——单一游标 `__chain_cursor__`（`security/audit_events.py:53,352-355`），`seq` 全局递增、每条 `prev_hash` 指向全局前一条（`:378-380`）；`verify_chain` 校验 seq 连续与 prev_hash（`:249-256`），且 `verify_chain(tenant_id=X)` 只取该租户子集（`:436-441`）。但 purge 把 `audit_events` 当普通租户集合按 `tenant_id` 删除（`tenant_purge.py:57,496`）。
  - **后果**：删中间任一租户事件 → 全局链 seq gap / prev_hash mismatch，任何租户的 `verify_chain` 都失败；且与自身 ≥180 天留存/TTL（`:40,345-350`）矛盾。
  - 修复方向：`audit_events` 从 `TENANT_SCOPED_COLLECTIONS` 移出走合规留存（同 `system_audit_logs`），或改为「每租户一条子链 + 全局链只记脱敏索引」。
- [ ] **缺口（D2，P1）**：带 `tenant_id` 的集合逃逸清除三清单，SC-005 残留无法归零。
  - 证据：`kernel_event_inbox`（`INBOX` 常量 + tenant_id 索引，`chat-api/app/dsh_runtime/events/repository.py:25,38,97`）不在清单，只收了 `kernel_event_projections`；`mesc_ontology_perm_audit`（写入带 tenant_id，`admin-api/app/ontology_permission/repository.py:48,58`）不在清单。根因：守卫只扫 `*_COLLECTION` 常量 + literal_only（`test_tenant_purge.py:356-450`），二者用 `INBOX` / `AUDIT_TABLE` 常量名且为单向校验。
  - 修复方向：加入清除清单 + 扩展守卫扫描常量名模式（不止 `*_COLLECTION`）+ 补显式断言（复用 11-16 QA 对 JOBS/RUNS 的做法）。
- [ ] **缺口（D3，中）**：`skill_rollouts` 级联键错误，永远删不到。
  - 证据：列入 ORPHANED（`tenant_purge.py:280`），级联删除统一用 `session_id` 匹配（`:531`）；实际文档按 `skill_id` + `target_tenants` 写入、无 `session_id`（`api/routes/skill_canary.py:170`）。
  - 修复方向：为 ORPHANED 项支持自定义匹配键，或对 `skill_rollouts` 用 `target_tenants` 包含匹配。

### 2.3 跨服务数据一致性

- [x] **合理**：`main_id` 迁移在生产代码无 DB 字段残留；唯一索引 + `DuplicateKeyError` 保证幂等（`scheduled_tasks/repository.py:67,183-186`）。
- [ ] **风险（D4，中）**：审计库分离仅 admin-api 有 `get_audit_db`（`admin-api/app/core/db.py:133`）；chat-api 审批内核审计降级到业务库（`chat-api/app/governance/approval_kernel.py:205-210`），重试失败仅记日志、与业务非同事务（`:239-251`）→ 审计可丢、口径漂移。

### 2.4 跨存储一致性窗口

- [ ] **风险（D5，中）**：purge 先删 mongo（`:496`）后逐文档删向量（`:552-598`）；向量阶段失败则 mongo 已删、不可回滚且残留部分向量（与 B3 同源）。

### 2.5 合规留存（合理，勿误判）

- [x] **合理**：`system_audit_logs` 带 tenant_id 索引但刻意不删，口径写明（`test_tenant_purge.py:472-484`）——属有意合规留存。

---

## 3. 审批流 / fail-closed 复审

### 3.1 风险分级与默认决策

- [ ] **缺口（A1，P1）**：未登记工具默认 R0，而 R0 在 L1–L5 全为 `allow` → 失败开放。
  - 证据：`DEFAULT_RISK_LEVEL = "R0"`（`admin-api/app/governance/risk.py:35`），DB 异常/未登记均返回 R0（`:90,97,99,101`）；`AUTONOMY_MATRIX` 中 R0 在 L1–L5 全 `allow`（`schema.py:32-38`）。**高风险新操作漏登记 `risk_tier` 即免审批执行。**
  - 权衡说明：代码注释明确「read-only default; no approval burden on unknowns」是有意设计（FR-2/US2），但与 059「未登记默认拒绝」治理承诺张力。
  - 修复方向：区分「读工具」（可 R0 默认）与「写/外联工具」（未登记默认 R2 require_approval），按工具能力类别给默认档；而非一刀切 R0。

### 3.2 审批判权与鉴权

- [ ] **缺口（A2，P1）**：工具审批 `/decide` 无审批人鉴权，可自批。
  - 证据：`gatekeeper_internal.py:184-212` 仅 `_require_service(service_token, scope=...)`；`actor` 只是审计字符串（无身份绑定），无自审批禁止（对比 `human_approval.py:355` 有禁自批）；`tenant_id=""` 硬编码（`:218`）。持 scope token 者可任意 actor 批准自己发起的票据。
  - 修复方向：`actor` 绑定真实 principal，加「审批人 ≠ 发起人」校验与 tenant_id 校验。
- [ ] **缺口（A3，中）**：056 统一审批内核未参与生产判权，仅影子镜像。
  - 证据：`decide/cancel/reassign/resolve_timeout`、`ApprovalConflictError` 仅见测试调用（`tests/governance/test_approval_kernel.py:134`）；生产仅影子镜像与只读待办（`approval_mirror.py:47`、`approval_todos.py:46,93`），开关默认 False（`:41`）与 spec「默认 True」矛盾；真实判权走旧 `ApprovalRegistry`（`approval.py:144,168,196,211` 的 CAS）。
  - 定性：设计层未接线，当前由旧状态机兜底，**尚未直接放行**，但 056 治理承诺未兑现。
- [ ] **缺口（A4，中）**：回执与票据无一对一关联，无法证明「执行即所批」。
  - 证据：`action_receipt.py:9-29` 无 `ticket_id` / approval 字段。
  - 修复方向：回执强制携带 `ticket_id` 并在执行时校验其状态为 approved。

### 3.3 拒绝 / 超时 / 撤销

- [x] **合理**：050 禁自审批、超时 fail-closed、先持久化后挂起（`human_approval.py:136-138,355,363-368,504-531`）；无「超时自动通过」路径（`resolve_timeout` → expired）；egress deny-by-default（`egress_guard.py:16,327`）。

### 3.4 fail-closed 守卫有效性

- [ ] **风险（A5，中）**：059 `enforce_fail_closed` 生产零调用（仅 tests/spec/自身定义），守卫形同虚设；被替换点 `_canon`（`risk.py:134-151`）有自有 deny 兜底，暂未致绕过（`topic_admission.py:34-39` 豁免已注明零生产引用）。
- [ ] **风险（A6，中）**：扫描器 `check_fail_open_patterns.py:66-150` 仅认 `return True` 字面量与固定变量名，漏 `except: pass`、变量型 allow；模式 4 自认「不保证逻辑连贯」。已接入 CI 阻断（`quality-gate.yml:279-281`）为正面，生产豁免仅 3 处且有理由。

### 3.5 人工介入 / 副本一致性

- [ ] **风险（A7，中）**：DSH 接管 `begin_recorded_human_handoff` 失败仅记 warning 仍继续挂起（`browser_run_recovery.py:195-213`），首次人工点击落入所有权竞态窗口。
- [ ] **风险（A8，中）**：5 份 `approval_kernel.py` 副本漂移，`chat-api/app/common`(694 行) 与 `governance`(688 行) 的 `list_todos` 查询语义不同。

---

## 4. 汇总：可逐条勾的问题清单

| 编号 | 流 | 严重度 | 问题 | 状态 |
|---|---|---|---|---|
| **D1** | 数据 | **P1** | `audit_events` 全局哈希链被 purge 按租户删除 → 链永久损坏 + 与 180 天留存矛盾 | 缺口·需决策 |
| **B2** | 业务 | **P1** | purge 与 restore 无互斥，活跃租户可被误清 | 缺口·需决策 |
| **B3/D5** | 业务/数据 | **P1** | purge 三阶段非事务，失败不可回滚 | 缺口·需决策 |
| **B4** | 业务 | **P1** | A2A 入站身份丢弃 + task 无租户隔离（串号/重放） | 缺口·需决策 |
| **A1** | 审批 | **P1** | 未登记工具默认 R0 allow → 失败开放 | 缺口·需决策 |
| **A2** | 审批 | **P1** | 工具审批 `/decide` 无审批人鉴权，可自批 | 缺口·需决策 |
| D2 | 数据 | P1 | `kernel_event_inbox` / `mesc_ontology_perm_audit` 逃逸清除清单 | 缺口·可修 |
| B1 | 业务 | 中 | 恢复路径漏传 `assistant_kind`，投影读写分叉 | 缺口·需决策 |
| B5 | 业务 | 中 | tenant_id 入口口径分叉（裸 `"default"`） | 缺口·需决策 |
| B6 | 业务 | 中 | 定时任务 `running` 状态机断点 + delete_job 不级联 | 缺口·可修 |
| D3 | 数据 | 中 | `skill_rollouts` 级联键错误，永远删不到 | 缺口·可修 |
| D4 | 数据 | 中 | chat-api 审批审计降级业务库，可丢 | 风险·需决策 |
| A3 | 审批 | 中 | 056 内核未参与生产判权（影子） | 缺口·需决策 |
| A4 | 审批 | 中 | 回执无 ticket_id，无法证明执行即所批 | 缺口·可修 |
| A5/A6 | 审批 | 中 | 059 守卫死代码 + 扫描器漏报 | 风险·需决策 |
| A7 | 审批 | 中 | 人工接管失败仍续跑，竞态窗口 | 风险·可修 |
| A8 | 审批 | 中 | 5 份 approval_kernel 副本语义漂移 | 风险·需决策 |

---

## 5. 复审边界与建议

- [x] 本轮为**设计复审定位**，未改任何产品代码。逐条证据均已源码复核（主审复核了 D1/A1/A2/B1/B2/B4/D2 等全部 P1 项）。
- [x] 判定为「可修」的项（D2/B6/D3/A4/A7）可在独立变更中处理；判定为「需决策」的项涉及架构语义（审计链模型、互斥机制、默认风险档、审批判权归属），须先定设计方向再实现。
- [ ] **建议优先级**：① D1 审计链（数据不可变性，合规硬约束）；② A1/A2 审批放行（安全边界）；③ B2/B3 租户互斥与回滚（数据损坏风险）；④ B4 身份隔离；⑤ 其余中等级。
- [ ] 与同日 QA 报告的关系：QA 报告管「测试是否全绿」，本报告管「设计是否正确」；本报告的问题多数不会被现有测试覆盖（如审计链删除、purge 竞态、审批自批），需补专门设计级测试。
- [ ] 工作区当前有 9 个未提交改动（同日 QA 修复），本轮复审未触碰；如需实施本报告修复，建议先收口上一轮改动或开独立 worktree，避免提交边界混淆。

---

*复审数据：三个只读子代理（业务流 / 数据流 / 审批流）+ 主审逐行复核；证据落点见各条 `文件:行号`。*
