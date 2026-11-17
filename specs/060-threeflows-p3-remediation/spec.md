# Feature Specification: 三流复审未闭环项整改（060-threeflows-p3-remediation）

**Feature Branch**: `060-threeflows-p3-remediation`

**Created**: 2026-11-16

**Status**: Implemented（2026-11-16 落地，验收见下节；SC-2/A4 按 OQ2=B 延后）

**Input**: `deliverables/DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` 中尚未闭环的 6 组问题（P1×2、中×4）。P1/P2 已落地部分见 `98bd3e92`（D1/B2/A2）、`47faa0f3`（A1/A3副本/A4字段/A5/A7/B4/B5/B6/D2/D3）、`bf873de1`（D2 补完、A1 权威解析接线、B4 隔离测试、防漂移守卫等）。

## 背景与问题清单

| 组 | 报告条目 | 严重度 | 现状 | 遗留点 |
|---|---|---|---|---|
| G1 | B3/D5 | **P1** | 未动 | purge 三阶段非事务：mongo 先删、vector/files 失败仅留 archived → 「活跃但空数据」租户可被 restore |
| G2 | A3 + A4 后半 | 中 | 部分 | 056 `approval_kernel` 仅影子镜像（开关默认 False，与 spec「默认 True」矛盾）；生产判权仍走旧 `ApprovalRegistry`；回执 `ticket_id` 字段已加但无强制携带与 approved 校验 |
| G3 | B1 | 中 | 未动 | `turn_recovery.py:67-69` 调 `events.project(...)` 未传 `assistant_kind`，恢复回放正文判定与实时落库分叉（`projection.py` 缺省按 `final_answer`，而恢复侧 `_assistant_text` 只收 final_answer） |
| G4 | B5 残留 | 中 | 部分 | `agent_card.py` / `routing.py` / `binding_store.py` 已收敛；`im_gateway/bindings.py`（默认参数 + `:146` `or "default"`）、`llm/model_router.py:195-196`、`memory/store.py:62`、`cache/manager.py:362` 等裸字面量仍参与数据键/读路径 |
| G5 | D4 | 中 | 未动 | chat-api 审批内核审计降级业务库（`governance/approval_kernel.py:205-210`），重试失败仅记日志（`:239-251`）→ 审计可丢、与 admin-api `get_audit_db` 口径漂移 |
| G6 | A6 | 中 | 未动 | `check_fail_open_patterns.py:66-150` 仅认 `return True` 字面量与固定变量名，漏 `except: pass`、变量型 allow；模式 4 不保证逻辑连贯 |

### 关键证据（源码复核摘录）

- G1：`tenant_purge.py` mongo 阶段先于 vector/files；收尾仅保留 `archived`；B2 已加的 `purge_lock` 只解决并发互斥，不解决半途失败后的状态语义。
- G2：`approval_mirror.py:47` 开关默认 False；`approval.py:144,168,196,211` 旧 CAS 判权；`action_receipt.py:29` `ticket_id` 仅字段，生产写入方（browser `action_history.py:167`、tools `service.py:273`）均未携带。
- G3：实时 `turn_runner.py:148-165` 经 `classified_turn_events` 得到 `assistant_kind` 并透传；恢复路径 `native_events` 重放未分类。
- G4：报告只列 3 处证据，其中 2 处已修；同族残留见上表。
- G5：`chat-api` 无 `get_audit_db` 对应物；admin-api 侧已分离（`core/db.py:133`）。
- G6：CI 阻断已接入（`quality-gate.yml:279-281`），生产豁免 3 处。

## User Scenarios & Testing

### User Story 1 — purge 半途失败不再产生「活跃但空数据」租户（Priority: P1）🎯 MVP

运维对 archived 租户发起 purge；vector 或 files 阶段失败时，租户不得被 restore 为活跃状态（数据已没了）；要么可回滚语义、要么显式进入"purge 失败待处理"态并禁止 restore，直至重试成功。

**Why this priority**: B3/D5 是报告剩余唯一 P1，后果是用户直接可见的数据损坏级事故（空租户上线）。

**Independent Test**: 以 fake 依赖注入让 vector 阶段抛错，断言：(a) 租户终态不是可 restore 的 `archived`/`active`；(b) `restore_tenant` 在该状态下被拒；(c) 重试 purge 可恢复推进并最终 `purged`。

**Acceptance Scenarios**:

1. **Given** purge 已完成 mongo 阶段、vector 阶段失败，**When** 管理员尝试 restore，**Then** 返回 4xx 拒绝并携带可诊断原因。
2. **Given** purge 任一阶段失败，**When** 查看租户状态，**Then** 状态为约定的一致语义（OQ1 拍板：`purge_failed` 中间态 / 顺序反转 / 至少 restore 禁用），不得为「可 restore 的 archived 且业务数据已删」。
3. **Given** purge 全部阶段成功，**When** 收尾，**Then** 与现行为一致：`purged` 墓碑 + `purge_lock` 释放。

---

### User Story 2 — 056 审批内核参与生产判权，回执可证明「执行即所批」（Priority: P1，依赖 OQ2 拍板）

审批人通过 056 `approval_kernel.decide` 批准后，执行侧校验票据状态为 approved 且将 `ticket_id` 写入 ActionReceipt；影子开关从「默认关」翻为 spec 声明的「默认开」（或按拍板方案灰度）。

**Why this priority**: 056 治理承诺未兑现（报告定性「尚未直接放行，但影子状态使统一内核永不上线」）；A4 的强制校验依赖本项接线。

**Independent Test**: 开启开关后走一次 require_approval 工具调用：断言判权经由 kernel 产生票据、执行 receipt 携带该 `ticket_id`、且票据非 approved 时执行被拒。

**Acceptance Scenarios**:

1. **Given** 镜像/判权开关按拍板配置，**When** L3/L4 R2+ 工具触发审批，**Then** 票据由 056 kernel 签发并可在 `list_todos` 查询。
2. **Given** 票据状态为 pending/expired/rejected，**When** 执行请求携带该 ticket，**Then** 拒绝执行（fail-closed）。
3. **Given** 票据 approved，**When** 动作执行完成，**Then** 回执 `ticket_id` 非空且与票据一对一。

---

### User Story 3 — 重启回放与实时落库的正文判定一致（Priority: P2）

会话中断恢复后，commentary/final_answer 的归类与实时路径一致：恢复路径按持久化事件重建 `assistant_kind` 并透传给 `events.project(...)`。

**Why this priority**: 影响回显正确性（重启后正文可能与实时不一致），不直接损坏数据。

**Independent Test**: 构造含 commentary + final_answer 的事件序列，分别走实时与恢复路径，断言投影 item 分类逐条相等。

**Acceptance Scenarios**:

1. **Given** 持久化事件可恢复出 `assistant_kind`，**When** `ingest_once` 重放，**Then** `project(...)` 收到的 `assistant_kind` 与实时路径相同。
2. **Given** 持久化数据缺失该字段（历史数据），**When** 重放，**Then** 按拍板的缺省语义处理（OQ5），且行为有测试锁定。

---

### User Story 4 — 数据键上的租户口径统一收敛（Priority: P2）

chat-api 所有参与数据键/读路径的租户值经 `resolve_tenant_id()`；裸 `"default"` 字面量仅允许出现在常量定义与测试夹具。

**Why this priority**: G4 已修 3 处入口，剩余同族残留会在多租户流量下复现口径分叉。

**Independent Test**: 全树 grep 守卫测试：`services/*/app/**` 中 `"default"` 字面量只允许出现在 `core/tenant.py`（及显式豁免清单）。

**Acceptance Scenarios**:

1. **Given** `bindings.py` / `model_router.py` / `memory/store.py` / `cache/manager.py` 读路径收到空/缺失 tenant，**When** 组装查询键，**Then** 值等于 `resolve_tenant_id("")`。
2. **Given** 新增代码写死 `or "default"`，**When** CI 运行守卫，**Then** fail。

---

### User Story 5 — chat-api 审批审计不再静默丢失（Priority: P2，依赖 OQ4 拍板）

审批内核的审计写入要么进独立审计库（对齐 admin-api `get_audit_db`），要么以 outbox/重试保证不静默丢；失败必须可观测（告警计数），不得只记日志。

**Why this priority**: 合规链路完整性；当前失败面不可观测。

**Independent Test**: 注入审计写失败，断言：失败计数指标 +1、事件进入重放队列或拒绝主流程（按 OQ4 拍板语义）。

**Acceptance Scenarios**:

1. **Given** 审计库不可用，**When** 内核记录审批事件，**Then** 行为符合拍板方案（降级入 outbox / 阻断判权），不出现「业务成功 + 审计无痕」。
2. **Given** 审计写入最终成功，**When** 校验记录，**Then** 与 admin-api 口径同构（同一事件模型字段）。

---

### User Story 6 — fail-open 扫描器识别更多放行形态（Priority: P3，依赖 OQ6 拍板）

`check_fail_open_patterns.py` 增加 `except: pass`、变量型 allow 返回值检测；误报面以豁免清单控制，存量豁免不膨胀为新漏洞。

**Why this priority**: 属防未来回归的 CI 加固，非当前漏洞。

**Independent Test**: 用样例文件注入三类反模式（`return True` 字面量 / `except: pass` / `allowed = some_var; return allowed`），断言扫描全部命中。

**Acceptance Scenarios**:

1. **Given** 代码含 `except ...: pass` 包裹的审批/权限判定，**When** CI 扫描，**Then** 命中并报告。
2. **Given** 变量型 allow 且带 `# fail-open-exempt:` 注释，**When** 扫描，**Then** 忽略该行。

## 需求规格

- FR-1（G1）：purge 失败语义与 restore 门禁按 OQ1 拍板落地；新增行为测试与文档同步（`docs/tenant-lifecycle*` 若存在）。
- FR-2（G2）：056 接线按 OQ2；A4 强制 `ticket_id` + approved 校验依赖 FR-2 完成。
- FR-3（G3）：恢复路径 `assistant_kind` 透传按 OQ5；历史数据缺省语义显式化。
- FR-4（G4）：字面量收敛范围按 OQ3；建立 CI grep 守卫（白名单豁免含测试目录与 `core/tenant.py`）。
- FR-5（G5）：审计持久化方案按 OQ4。
- FR-6（G6）：扫描器增强按 OQ6，模式扩展 + 存量豁免复核。
- 非目标：不改 D1 合规留存策略；不再动 `audit_events` 全局链；不重构 `ApprovalRegistry` 之外的旧审批 UI 语义。

## Open Questions（已全部拍板，2026-11-16）

| OQ | 决议 |
|---|---|
| OQ1 | **A** purge 阶段顺序反转：vector/files 先行（幂等重试），mongo 最后（唯一不可逆动作殿后）；失败重试收敛至 purged |
| OQ2 | **B** 056 影子对账先行：新增 kernel vs 旧 CAS 判权对账任务与差异报表；连续零差异后人工翻开关（切换本身不在本特性范围） |
| OQ3 | **B** 全树收敛：im_gateway/bindings.py 全族 + llm/model_router + memory/store + cache/manager + quota_policy；CI grep 守卫启用（白名单=core/tenant.py 常量定义、显式豁免、测试夹具目录） |
| OQ4 | **B** 业务库 outbox + 重试指标：审计写失败落 outbox、后台重试、失败计数可观测；不新增数据库拓扑 |
| OQ5 | **A** B1 历史数据缺省按 final_answer（维持现状语义并注释锁定）；新数据恢复侧透传实时分类结果 |
| OQ6 | **A** 扫描器新增 `except: pass` 与变量型 allow 两类模式，仅对 governance/approval 相关目录启用 |

## 关键实体

- `TenantPurgeJob`（purge_lock / 阶段游标 / 失败态——OQ1 决定字段）
- `ApprovalTicket`（056 kernel 票据，状态机 pending→approved/rejected/expired/cancelled）
- `ActionReceipt.ticket_id`（已存在字段，FR-2 后强制非空于审批路径）
- `KernelEventWrite`（恢复路径需重建 `assistant_kind`）

## Success Criteria

- SC-1：注入 vector 失败后，restore 被 100% 拒绝且重试可收敛至 purged（对应 OQ1 方案）。
- SC-2：经 kernel 审批的动作回执 100% 携带 ticket_id；非 approved 票据执行请求 100% 被拒（OQ2=A/B 时）。
- SC-3：恢复与实时路径对同一事件序列投影逐条一致。
- SC-4：CI 守卫使新增裸 `"default"` 数据键字面量无法合入。
- SC-5：审计写失败不再无痕（指标或阻断，按 OQ4）。

## 验收标准

> **2026-11-16 机检口径（同 059 惯例）**：逐条按磁盘文件与命令实测勾选；不适用/延后项如实留空并写明理由，不代勾、不模糊化。

- [x] **SC-1（OQ1=A 落地口径）**：purge 阶段编排为 vectors→files→mongo（`services/admin-api/app/services/tenant_purge.py` `run_purge`，附次序与理由注释）；`test_tenant_purge.py::test_run_purge_orders_vectors_files_before_mongo` 断言次序，`test_vector_phase_sees_documents_before_mongo_deletes_them` 锁定「向量阶段执行时 `knowledge_documents` 尚未删除」清单可见回归。mongo 殿后使任一上游失败时租户数据仍完整可枚举、重试收敛——「可 restore 的 archived 且业务数据已删」态由构造消除（restore 显式拒绝属中间态备选方案，OQ1=A 未采纳，不改 restore 路径）。套件 39 项全绿。
- [x] **SC-3**：恢复路径 `turn_recovery.py::ingest_once` 复用在线分类器 `classified_turn_events` 并透传 `assistant_kind`；`tests/dsh_runtime/test_turn_recovery_assistant_kind.py` 以同一事件序列对 live/recovery 两路投影逐条比对（含「中途文本回复落 commentary、不并入 final_answer」反例）；历史无 kind 记录按 `final_answer` 缺省（OQ5=A，注释锁定）。
- [x] **SC-4**：`scripts/check_default_tenant_literals.py` 已建并接线 `.github/workflows/quality-gate.yml`（admin-api 门位执行）；chat-api 全树收敛后守卫 exit 0；正反例自测 `tests/test_default_tenant_literal_guard.py` 2 项全绿；确需保留的非租户键字面量以 `# default-tenant-exempt:` 行内豁免（cache namespace / quota project_id 两处）。
- [x] **SC-5（OQ4=B）**：审计 sink 三次重试失败后事件落业务库 `approval_audit_outbox`（`_park_audit_event`，tenant_id 提升顶层并入 `TENANT_GOVERNANCE_COLLECTIONS` purge 白名单）；后台 `flush_audit_outbox` 每 60s 重放（`app/main.py` startup task，shutdown 取消）；`mogo_approval_audit_parked_total` / `mogo_approval_audit_replayed_total` 指标挂服务 registry；超 `OUTBOX_MAX_ATTEMPTS` 置 dead 记 `approval.audit_dead_letter`。行为测试 `tests/governance/test_approval_audit_outbox.py` 6 项全绿。
- [x] **G6（OQ6=A）**：`check_fail_open_patterns.py` 新增 Pattern 5（`except: pass`）/Pattern 6（变量型 allow），仅 governance/approval 目录启用；全树扫描 exit 0；目录作用域自测 `tests/test_fail_open_scanner_extra.py` 5 项全绿；命中整改：`human_approval.py` deadline 解析改 fail-closed，3 处合理审计旁路/代理点加显式豁免注释。
- [x] **G2（OQ2=B，本轮范围=对账先行）**：`scripts/reconcile_approval_kernel_shadow.py` 在内存 fake 后端双跑 kernel 与 legacy 真实状态机，比对 (decision/tier/reason) 三元组并输出 JSON 差异报表，差异>0 非零退出、不接 CI 阻断面；自测 `services/admin-api/tests/test_approval_shadow_reconcile.py` 一致/不一致样例各一组 + 影子开关默认 False 未改动断言，3 项全绿；5 副本哈希守卫 `test_approval_kernel_copies.py` 保持全绿（kernel 本轮新增 `issue(risk_level, reason)` 透传与 decide reason 保留，为对账 tier 前置）。
- [ ] **SC-2 / A4 强制（ticket_id 必填 + 非 approved 拒绝执行）**：按 OQ2=B 拍板**延后**至对账作业连续多轮零差异后人工翻开关，切换与强制均不在本特性范围。如实留空。
  > **2026-11-16 后续（spec 061 已交付实现）**：延后项的代码侧能力已由 `specs/061-approval-kernel-cutover` 落地——kernel `consume` 一次性判权 + 双路由兜底 + ticket_id 强制链路（`approval.receipt_ticket_missing`）+ 抽样对账 `--sample` 与轮次台账 + 切换 runbook（`docs/runbooks/approval-kernel-cutover.md`）。开关默认仍 False；本项「100% 携带/拒绝」的运行事实证须待运维按 OQ4（3 日×3 轮零差异）翻开关后达成，故按机检口径维持留空，验证归 061/运维轮。
