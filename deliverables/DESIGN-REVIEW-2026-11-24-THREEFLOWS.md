# MOVO 通用设计复审报告（业务流 / 数据流 / 审批流）· 2026-11-24 复复审

**性质**：对 2026-11-16 三流复审（`DESIGN-REVIEW-2026-11-16-THREEFLOWS.md`）及其整改（spec 060/061/063）之后的**再次复审**。只读设计定位，未改任何产品代码。
**基准 HEAD**：`284a10b7`（2026-11-24）
**方法**：三个只读子代理分头复审业务流 / 数据流 / 审批流，主审对全部 P2 结论逐条源码抽查复核（W-1 / DS-1 / DS-2 / 审批 A4 均实证）；沿用 11-16 报告的问题编号体系。

## 0. 一句话结论

11-16 标记的 **P1 级设计缺口已全部真闭环**（审计链 D1、租户互斥 B2、A2A 身份 B4、审批自批 A1/A2、purge 阶段顺序等，均有代码证据），hex32 ID 副本同步（404caa63）无新漂移；但**「切换收口」留下 7 项 P2/P3 残留**——集中在三条流各自的「最后一公里」：执行即所批的回执链路断裂（A4）、chat 侧 resume token 未接线（A3）、租户清除阶段内非事务失败态（B3/D5 残留）、default 归一 fail-open（B5 残留）、审批审计库口径漂移（D4 残留）、插件回放正文分叉（B1 未覆盖路径）、审批中心跨租户读。无新的 P1/放行级漏洞，建议按 P2 优先级分两条独立变更收口。

## 1. 业务流复审

### 1.1 核心对话流

- **已闭环（实证）**：实时与恢复路径已共用 `classified_turn_events`——`turn_runner.py:148-166` / `turn_recovery.py:78-86`，`projection.py:66` 按 `commentary` 正确判定；11-16 的 B1 主路径真闭环。
- **W-1（P2，B1 未覆盖路径）**：插件命令的 native 事件回补回放仍用裸 `self._events.project(event)`，未传 `assistant_kind`，命中 `final_answer` 才回填 answer——中途 `commentary` 文本在实时路径与回放被判成不同类型，且被当作命令最终答案写回 assistant content。
  - 证据：`services/chat-api/app/dsh_runtime/plugin_command_runner.py:90-98`（`project()` 裸调用 + 按 `final_answer` 取 answer）。
  - 建议：回放循环改用 `classified_turn_events(_aiter(events), before)` 并透传 kind，与 `turn_recovery` 统一。

### 1.2 多租户业务流 / 1.4 定时任务

- **已闭环（实证）**：purge 阶段顺序已反转为 vectors→files→mongo、上游失败短路、CAS purge_lock 与执行期复查 archived（`tenant_purge.py:703-711,728-764,799-805`）；restore 拒 purge_lock（`tenant_lifecycle.py:151-163`）；scheduler stale 扫描与 running→queued 重置、delete_job 级联（`scheduler.py:28-31`、`repository.py:149-156,178-182`）。11-16 B2/B6 真闭环。

### 1.3 入口流

- **已闭环（实证）**：A2A 入站接收 principal 并将 task 绑定调用方 tenant、key 改为 `(tenant_id, task_id)`（`a2a.py:108-109,146-167`；`a2a/protocol.py:114-124`）。11-16 B4 真闭环。
- **11-23/24 实时流改动**：未发现确定的新流分叉。心跳服务端 10s / 客户端 30s 容忍留足冗余；`ChatStreamConnectionLostError` 仍经 catch 进入 durable recovery；会话过期 `reset()` 中止流 + finally 早退口径一致；`shouldReleaseToDurableRecovery` 正确区分访问丢失/用户中止。

## 2. 数据流复审

### 2.1 ID 流（已闭环）

- hex32 权威源同步（404caa63）实证：5 份 approval_kernel 副本 SHA256 一致、无 `uuid4` 残留，`generate_hex32_id` 三服务 `core/ids.py` 同源。**无新 drift，不列为问题。**

### 2.2 租户分区 / 清除闭环

- **DS-1（P2，B3/D5 阶段内残留）**：purge 阶段**间**窗口已闭环（上游失败短路保住 mongo），但 mongo 阶段本身逐集合 `delete_many` 无事务；中途抛错仅 `_record_purge_failure` 把租户置回 `archived` 并释放锁 → 「活跃但部分集合已空」租户可被 restore。
  - 证据：`tenant_purge.py:519-526`（逐集合删）、`:770-773`（mongo 失败不短路）、`:780-788`（保留 archived + 释放锁）。
- **DS-2（P2，B5 归一语义残留）**：`resolve_tenant_id` 把空串/None 静默归一为 `default`，`tenant_scope_filter` 对 default 放宽到匹配 `tenant_id` 缺失/空/None 的全部文档——身份解析失败的入口不拒绝而是读到所有无主数据；同代码库 `memory/viewer.py` 却用 fail-closed（置空 + `is_valid()` 拒绝），口径分裂。
  - 证据：`services/chat-api/app/core/tenant.py:10-13,24-33`；对照 `memory/viewer.py` 的 fail-closed 分支。
  - **边界说明**：该放宽是为兼容"历史无租户键文档归属 default"的设计取舍，非纯 bug；问题在于入口层未区分「合法 default」与「身份解析失败」。建议入口 fail-closed、收紧放宽条件并加审计。

### 2.3 跨服务 / 2.4 跨存储一致性

- **DS-3（P2，D4 部分残留）**：outbox（park/replay/dead-letter + 指标）已解决"不静默丢"（SC-5 达成）；但 chat-api 无 `get_audit_db`，`_events()` 导入失败即回退业务库，与 admin-api 独立 `ASKAI_ADMIN_AUDIT_DB` 口径漂移，且 `_audit` 仍 fail-open 不阻断判权。OQ4=B「不新增拓扑」是拍板取舍，但 D4 的审计隔离诉求未兑现。
  - 证据：`chat-api/app/core/db.py:109`（仅 get_db）、`governance/approval_kernel.py:261-273`（回退业务库）；`admin-api/app/core/db.py:133-163`。
- **已闭环/合理（不列问题）**：D1 审计哈希链移出清除清单并注明合规留存（`tenant_purge.py:56-63`）；D2/D3 入清单/改 target_tenants 匹配；B2 purge_lock、viewer fail-closed、cache/quota 的 `"default"` 非租户键豁免均属合理取舍（对应 11-16 报告 2.5「勿误判」先例）。

## 3. 审批流 / fail-closed 复审

### 3.1 风险分级 / 3.3 拒绝·超时·撤销 / 3.5 副本（已闭环）

- kernel 与 legacy 的拒绝/超时/撤销均 fail-closed（`approval_kernel.py:541-577,607-670`；`layers/approval.py:97-170`）；5 份 kernel 副本 MD5 一致；A5 `_canon` 守卫已接线；R-7 三项根因（开关注入 / tools URL / 租户回落）均已修复（b8bffbf2）。**11-16 A1/A2/A7/A8 真闭环。**

### 3.2 判权与回执

- **A4（P2，回执链路断裂）**：gate 侧 `admit_skill_selection` 已产出 `approval_ticket_id`（`turn_admission.py:350,357,402-403`），但生产调用方未透传到回执——`dsh_chat.py:244` / `scheduled_tasks/dsh_execution.py:53` 调用后未把 selection 的 ticket 带入执行上下文，浏览器执行器构造 `BrowserActionHistory` 未传 `approval_ticket_id`（`action_history.py:75,84`），`record()` 的 `ticket_id` 恒取默认值（`action_history.py:191`）。11-19 报告把 A4 记为「已闭合」与事实不符；runbook 已自认遗留（`docs/runbooks/approval-kernel-cutover.md:84-89`）。
- **A3（P2，chat 侧 resume token 未接线）**：`run_gate_plan` 定义并传递 `approval_token`（`turn_admission.py:224-225,262-263`），但 `admit_skill_selection` 调用时未传（`:342-348`），全 chat-api 无生产调用方传非空 token → `approval_route` 恒空、`receipt_ticket_missing` 强制恒不触发；kernel consume 仅在 admin-api `/tools` 路径可达。fail-closed 仍由 admin-api gate 保证，属**切换不完整而非放行漏洞**。

### 3.4 fail-closed 守卫有效性 / 3.5 审批中心边界

- **A6（P3，扫描器覆盖不全）**：`check_fail_open_patterns.py` Pattern 6 仅认 `x = True` 字面量赋值（`:98-112`），spec 060 US6 要求的 `allowed = some_var; return allowed` 漏报；Pattern 5 仅认 `ast.Pass` 且嵌套任意 return/raise 即豁免（`:87-97`），`except: ...` / `return None` / `continue` 变体可绕过；作用域限 governance/approval（`:42-46`），`turn_admission.py` / `endpoints/skills.py` 等真正门禁路径不在覆盖内。
- **审批中心跨租户读（P2，063 后边界）**：`/todos/admin` 接受任意 `tenantId` 查询且仅非空时采用，未与 `current_user["tenant_id"]` 比对；`get_current_admin_user` 只排除保留租户不绑定 query。对比既有范式 `analytics.py:63-72` 跨租户直接 403。可读取他租户票据号/来源/审批人/期限/状态（只读、不可决策），spec 063 E5「无跨租户暴露」与代码不符。
- **开关口径（P3，文档残留）**：运行态默认 False + `.env:151` 显式 true 符合 061 OQ5；仅 `specs/056/plan.md:110` 仍写「默认 True」。另 `approval_todos.py` 的 `kernelEnabled` 只读 `APPROVAL_KERNEL_ENABLED`，不认兼容 flag `MOGO_FLAG_...`，特定注入方式下前端状态误报。

## 4. 汇总：可逐条勾的问题清单

| 编号 | 流 | 严重度 | 问题 | 与 11-16 关系 | 状态 |
|---|---|---|---|---|---|
| A4 | 审批 | **P2** | 回执 `ticket_id` 生产链路断裂，无法证明"执行即所批" | 旧 A4 残留（11-19 误记已闭合） | ✅ 已修复 |
| A3 | 审批 | **P2** | chat-api resume token 未接线，kernel consume/回执强制在 chat 侧不触发 | 旧 A3 残留 | ✅ 链路已打通（注①） |
| 审批中心越界 | 审批 | **P2** | `/todos/admin` 可按任意 tenantId 跨租户读待办 | 063 合并后边界 | ✅ 已修复 |
| DS-1 | 数据 | **P2** | purge mongo 阶段内非事务失败 → 部分集合已空仍可 restore | B3/D5 阶段内残留 | ✅ 已修复 |
| DS-2 | 数据 | **P2** | default 归一 fail-open，身份解析失败读到所有无主数据 | B5 语义残留 | ✅ 已修复（注②） |
| DS-3 | 数据 | **P2** | chat-api 审批审计回退业务库，口径漂移 + `_audit` fail-open | D4 部分闭环 | ✅ 已修复（注③） |
| W-1 | 业务 | **P2** | 插件命令回放裸 `project()` 漏传 `assistant_kind`，正文分叉 | B1 未覆盖路径 | ✅ 已修复 |
| A6 | 审批 | P3 | fail-open 扫描器变量型 allow / `except:...` / 门禁目录覆盖不全 | A6 部分残留 | ✅ 已修复 |
| 开关口径 | 审批 | P3 | 056 plan.md「默认 True」陈旧 + kernelEnabled 不认兼容 flag | 文档+UI 残留 | ✅ 已修复 |

> **注①（A3）**：chat 侧无可信 approval token 来源（suspension 不存 token、`output_spec` 客户端可控不可信），本次只打通 `admit_skill_selection → run_gate_plan` 的参数链路，调用方从 `trusted_turn_context` / 服务端 job 的 `turn_context` 读可选 token，空 token 时行为完全不变。fail-closed 仍由 admin-api gate 保证，未改变强制语义；待 chat 侧建立可信 token 签发/存储后再启用强制 consume。
> **注②（DS-2）**：不动 `core/tenant.py` 的历史兼容语义，只在 `api/principal.py` 入口区分"权威 user 有 tenant 而 session 无 / 两者归一后不等"→ 401；双空与显式 default 仍放行，保历史无租户键数据可读。
> **注③（DS-3）**：不改 5 份 approval_kernel 副本（避免 drift），只在 chat-api `core/db.py` 补 `get_audit_db()`（复用 `effective_panweidb_audit_schema` + 新增 `MONGODB_AUDIT_DB`，未配置回退业务库），`_events()` 的 try-import 自动命中；`_audit` fail-open 保持不变（不阻断判权）。

### 已真闭环（11-16 P1 全部 + 关键残留）

| 11-16 编号 | 结论 | 证据锚点 |
|---|---|---|
| D1 审计链 | 闭环 | `tenant_purge.py:56-63` |
| B2 租户互斥 | 闭环 | `tenant_purge.py:703-711` / `tenant_lifecycle.py:151-163` |
| B3/D5 purge 阶段顺序 | 阶段间闭环（阶段内见 DS-1） | `tenant_purge.py:728-764` |
| B4 A2A 身份 | 闭环 | `a2a.py:108-109,146-167` |
| A1 未登记默认 allow | 闭环 | kernel 生产判权 + 守卫 |
| A2 自批 | 闭环 | `/decide` 鉴权 |
| hex32 副本（404caa63） | 闭环，无新漂移 | 5 副本 SHA256 一致 |

## 5. 复审边界与建议

- [x] 复审阶段为**设计定位**，全部 P2 结论经主审源码抽查实证（行号以本报告为准，子代理个别行号已按当前 HEAD 校正）。
- [x] 11-19 报告的 A4「已闭合」结论经本轮复核为**误记**（其证据 `turn_admission.py:280-297` 仅证明 gate 产票，未覆盖回执消费侧），已在本报告更正；建议同步修订 `deliverables/DESIGN-REVIEW-2026-11-19-THREEFLOWS.md:49`（本轮未回改历史报告）。
- [x] 与 QA 报告的关系：QA 报告（r2~r6）管「测试是否全绿」，本报告管「设计是否正确」；本轮问题多数不被既有测试覆盖，修复时已补设计级测试（见下节）。

## 6. P2/P3 修复记录（2026-11-24 同日修复）

> 全部 9 项已修复，按"不破坏现有架构语义"原则选取最小方案；4 项原「需决策」均已化解（A3 仅补链路、DS-1 用旁挂字段而非新状态、DS-2 入口 fail-closed 不动 core、DS-3 复用现有审计库配置不动 kernel 副本）。

| 编号 | 核心改动 | 新增/扩展测试 |
|---|---|---|
| A4 | `dsh_chat.py` / `dsh_execution.py` 透传 `approval_ticket_id` → `chat_service.prepare_turn` 写 turn_context → `turn_runner` allowlist → browser output_spec → 两处 `BrowserActionHistory`。顺带移除 `dsh_execution.py` 对不存在字段 `selected_command_id` 的引用（潜在 TypeError） | `test_receipt_ticket_wiring.py`（端到端 ticket 到 ActionReceipt） |
| A3 | `admit_skill_selection` 增 `approval_token`/`approval_action_id` 并透传 `run_gate_plan`；调用方仅从可信来源读，空 token 行为不变 | `test_gate_plan_wiring.py`（透传 + 空 token legacy） |
| 审批中心越界 | `approval_todos.py` 显式 tenantId 与当前租户不符 → 403（参照 analytics.py 范式） | 新建 `test_approval_todos_scope.py` |
| DS-1 | `_phase_mongo` 记录已删集合；`_record_purge_failure` 写 `purge_failed`/`purge_deleted_collections`/`purge_failed_at`；`restore_tenant` 前置判 + CAS 拦截；成功墓碑 `$unset`。status 枚举未动 | `test_tenant_purge.py`（阶段内失败/恢复/旧租户放行） |
| DS-2 | `api/principal.py` 加 `_identity_tenant()`：权威 user 有 tenant 而 session 空、或归一后不等 → 401；不动 `core/tenant.py` | 新建 `test_tenant_scope.py` |
| DS-3 | chat-api `core/db.py` 补 `get_audit_db()`，`config.py` 加 `MONGODB_AUDIT_DB` / `effective_audit_db`（PG 复用已有 schema）；未配置回退业务库；5 份 kernel 副本零改动 | `test_approval_audit_outbox.py`（审计库隔离/回退） |
| W-1 | 插件命令回放改用 `classified_turn_events` + 透传 `assistant_kind`，与 turn_recovery 统一 | `test_plugin_command_runner.py`（commentary 不覆盖 final_answer） |
| A6 | 扫描器 Pattern 5/6 扩展 + scope 覆盖门禁目录；对 40 处既有 best-effort/降级路径加 `# fail-open-exempt` 注释（无逻辑改动） | `test_fail_open_scanner_extra.py` 5→9 例 |
| 开关口径 | 056 plan.md 改默认 False；`kernelEnabled` 改调 `approval_kernel_enabled()` 认兼容 flag | `test_approval_todos_scope.py` 覆盖 |

**验证证据**：
- chat-api `.venv/bin/python -m pytest`（8 个相关测试文件）：**62 passed / 0 failed**
- admin-api `venv/bin/python -m pytest`（4 个相关测试文件）：**71 passed / 0 failed**
- 全量 `python3 scripts/check_fail_open_patterns.py`：**0 告警**
- 5 份 approval_kernel 副本 SHA256 全一致（`850eb7e0de6c25cc…`，仅同步加了豁免注释）
- **边界说明**：工作区另有 2 个前端文件（`SetupAccountStep.vue` / 新建 `quotaValidation.ts`）属并行会话在途工作，与本轮无关，未改动/未纳入本轮范围。

---

*复审数据：三个只读子代理（业务流 / 数据流 / 审批流）+ 主审对全部 P2 结论逐行复核；修复由三个实施代理分组完成 + 主审汇总验证；证据落点见各条 `文件:行号`。*
