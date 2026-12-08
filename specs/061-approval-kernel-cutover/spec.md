# Feature Specification: 审批内核生产判权切换与回执强制（approval-kernel-cutover）

**Status**: Implemented（2026-11-16 OQ 全部拍板落地：OQ1=A 替代+kernel 补多会签 / OQ2=A 双路由 / OQ3=A 仅开启路径强制 + OQ4=3日×3轮≥20票 / OQ5=A 修订056+runbook；tasks 14/14，r6 确认生产开关已开启，2026-11-25 统一状态口径）
**Created**: 2026-11-16
**Source**: `deliverables/DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` A3/A4 后半 + `specs/060-threeflows-p3-remediation/spec.md` SC-2（OQ2=B 延后项）+ `specs/056-unified-approval-kernel/spec.md` R-7 调用方迁移
**Branch**: main

## 背景

060 轮已落地影子对账作业（`scripts/reconcile_approval_kernel_shadow.py`）：kernel 与 legacy 状态机可在内存 fake 后端双跑并比对 (decision/tier/reason)。060 拍板 OQ2=B——**对账先行，连续零差异后人工翻开关**，切换与 A4 强制（SC-2）延后至本特性。

当前生产事实（2026-11-16 侦察口径）：
- 工具审批判权唯一走 legacy `ApprovalRegistry`（admin-api `gate_approvals`）：`ApprovalLayer.evaluate` 签发/消费（layers/approval.py:231-320），`/internal/gatekeeper/approvals/decide` 裁决（gatekeeper_internal.py:238-275），kernel 仅 `mirror_issue/mirror_decision` 影子双写（开关默认 False）。
- kernel **没有 consume**（approved→consumed 一次性消费）等价物；`ApprovalTicket.ticket_id` 与回执 `ActionReceipt.ticket_id`（A4 字段已持久化）之间没有生产链路——`action_history.record()`（chat-api，生产唯一回执写入方）不传 ticket_id。
- chat-api SOP 侧（`orchestration/human_approval.py`）与 portal 侧仍各自走旧状态机 + 影子镜像。

## User Scenarios & Testing

### User Story 1 — 对账作业接运维抽样（Priority: P1）

对账作业新增 `--sample N` 模式：连接真实库读取近期 `gate_approvals` 票据，还原为「签发参数 + 决策序列」case 后双跑对账，输出与 `--cases` 同构的 JSON 差异报表；每次运行向轮次台账追加一行（时间、样本数、差异数、差异摘要），供「连续多轮零差异」判定与翻开关决策留痕。

**Acceptance Scenarios**:

1. **Given** 库中存在 pending/approved/denied/expired/consumed 各态票据，**When** `--sample N` 运行，**Then** 每票还原为可重放 case（approvals[] → decide 序列；denied → 单条 deny；consumed → approve 后 consume），对账三元组正常产出。
2. **Given** 对账存在差异，**When** 运行结束，**Then** exit 非 0、差异明细入报表、台账行记录 `diff_count>0`。
3. **Given** 无 mongod 环境，**When** 运行 `--sample`，**Then** 明确报环境缺失退出码 2（不假绿），`--cases`/冒烟模式仍可离线运行。

### User Story 2 — 开关开启时 kernel 成为工具审批判权主源（Priority: P1，依赖 OQ1/OQ2 拍板）

`APPROVAL_KERNEL_ENABLED=true` 时，工具审批全链路（签发 → 裁决 → 执行消费）改由 `ApprovalKernel` 仲裁：`ApprovalLayer.evaluate` 经 kernel 签发并返回 kernel token；`/decide` 端点走 `kernel.decide`（保留 A2 自审拦截与审批人 RBAC）；resume 消费走新增的 `kernel.consume`（approved→consumed 一次性、actor 一致性、fail-closed）。开关关闭时行为与现状逐字节一致（legacy 路径）。

**Acceptance Scenarios**:

1. **Given** 开关开启、矩阵判 require_approval，**When** L3/L4 工具调用被挂起，**Then** 票据由 kernel 签发（`approval_tickets`，非 shadow），`list_todos` 可查，gate 409 响应携带 kernel token。
2. **Given** 审批人经 `/decide` 批准，**When** 请求方携 token resume，**Then** `kernel.consume` 成功且**仅一次**（重放第二次消费被拒），执行放行。
3. **Given** 开关开启前签发的 legacy 存量 pending 票据，**When** 其 token 在切换后 resume，**Then** 消费路由兜底 legacy（OQ2），票据 5min TTL 自然清零后不再触达。
4. **Given** 任意异常/不确定态，**When** 消费判权，**Then** fail-closed 拒绝执行（与现 legacy deny 语义一致）。

### User Story 3 — SC-2/A4 强制：执行即所批（Priority: P1，依赖 OQ3 拍板）

审批参与的工具执行，其回执必须携带 `ticket_id` 且可被证明指向一张 approved/consumed 票据：gate 消费成功点把 kernel `ticket_id` 写入 verdict detail → `gatekeeper_client` 透传 → 执行侧写入 `ActionReceipt.ticket_id`；「经审批放行但回执缺 ticket_id 或票据状态不符」的请求按 fail-closed 拒绝执行。

**Acceptance Scenarios**:

1. **Given** 一次经 require_approval→approved→resume 的浏览器副作用执行，**When** `action_history.record` 落回执，**Then** `ticket_id` 非空且指向的 kernel 票据 state==consumed。
2. **Given** 执行请求声称经过审批但无法提供有效 ticket_id，**When** 强制校验（开关开启路径），**Then** 拒绝执行并返回稳定错误码。
3. **Given** 开关关闭（legacy 判权），**When** 同路径执行，**Then** 行为与现状一致，不强制（避免旧部署断裂，OQ3 判定）。

---

## 需求规格

- **R-1 抽样还原保真**：`--sample` 的 case 还原只用票据文档既有字段（action_id/tenant_id/user_id/tool/risk_level/reason/created_at/expires_at/approvals[]/status），不新增写路径；consumed 票据还原为 approve 序列 + consume 步骤（对账比较终态时 consumed≡approved 归一，避免必然假差异）。
- **R-2 台账格式**：JSON lines 追加（建议 `deliverables/approval-kernel-reconciliation-log.jsonl`）：`{ts, mode, sample_size, total, diff_count, exit_code, report_path?}`；台账只追加不改写。
- **R-3 kernel.consume**：新增 `consume(*, source, source_id, tenant_id, token, actor_id) -> ApprovalOutcome`：find token_hash+state==APPROVED → CAS `revision` 置 `CONSUMED`（新增状态）；过期/非 approved/actor 不符 → 抛既有异常类型（NotFound/Conflict），**fail-closed**；审计事件 `approval.{source}.consumed`。5 副本 byte-identical 同步 + 哈希守卫。
- **R-4 判权分支**：`ApprovalLayer.evaluate`、`/decide`、resume 消费点按 `approval_kernel_enabled()` 二选一；分支只读开关一次（同一请求内不漂移）；关闭分支代码路径与现状逐字节一致（回归面=0）。
- **R-5 存量宽限路由**（OQ2=A 时）：resume 消费先试 kernel（token 命中即由 kernel 裁决），kernel NotFound 时回退 legacy consume；两库皆无→拒。SOP/portal 两来源本特性**不切换**（范围控制：先收敛 tool 流，OQ1 拍板）。
- **R-6 回执链路**：verdict detail 增 `ticket_id`；`/internal/gatekeeper/evaluate` 响应体、`gatekeeper_client.GatePlan`、`turn_admission` 执行上下文透传至回执写入点；强制校验发生在**经审批 resume 的 ALLOW 路径**（fresh allow 不涉票据）。
- **R-7 错误码**：新增 `approval.consume_invalid`（消费失败）、`approval.receipt_ticket_missing`（强制拒绝）登记 `docs/error-codes.md`。
- **R-8 开关默认与 runbook**：代码默认仍 False；`docs/runbooks/` 增翻开关程序：连续 ≥N 轮（OQ4）`--sample` 零差异 + 人工确认 + 部署 env 变更 + 回滚指引（env 置 false 即回 legacy，kernel 已签发票据由 resolve_timeout 自然收敛）。

## Open Questions（已全部拍板，2026-11-16）

| OQ | 问题 | 建议 |
|---|---|---|
| OQ1 | 开关语义：kernel **替代** legacy 成为 tool 审批唯一仲裁源（关闭时 legacy，二分支互斥），还是过渡期内 kernel 主 + legacy 影子双写继续？ | **A 替代**（影子期已验证，双写继续会让 gate_approvals 与 approval_tickets 双活更难对账）；portal/SOP 流不在本特性切换 |
| OQ2 | 存量 pending 票据：双路由兜底（kernel 未命中回退 legacy，5min TTL 窗口自然清零）vs 要求切换前人工确认无 pending？ | **A 双路由**（TTL 极短，代码简单；切换即宽限） |
| OQ3 | A4 强制范围：仅「开关开启」路径强制（旧部署不破坏）vs 全路径无条件强制？ | **A 仅开启路径**（开关就是灰度阀；关闭态行为不变是 056 回滚承诺） |
| OQ4 | 翻开关前「连续多轮零差异」判定标准？ | **3 个自然日、每日 ≥1 轮、每轮 ≥20 抽样票（不足取全量）**；连续 3 轮 diff_count=0 方可人工翻开关 |
| OQ5 | 056 spec「默认 True」与实现「默认 False」的矛盾文本如何处置？ | 修订 056 spec 记录「默认 False + runbook 翻开关」为最终口径（文档留痕注明 061 更正） |

## 落地口径更正（2026-11-16，OQ3=仅开启路径强制的最终表述）

SC-2 的「票据状态核验」由 **consume 的原子性**提供：kernel `consume()` 只在
state==APPROVED 且 revision CAS 命中时放行且**恰好一次**（重放第二次消费必被
拒），因此「ALLOW 已发生」本身即证明票据曾被 approved；执行热路径不再回查
票据状态（避免每调用一次库查），回执强制项收敛为**非空 ticket_id 透传**
（错误码 `approval.receipt_ticket_missing`）。与 060 原文「票据非 approved
即拒」语义等价，证明机制从「读时校验」改为「消费即证明」。

## 关键实体

- `ApprovalTicket`（新增 state=consumed；既有字段不变）
- `ReconciliationRound`（台账行：ts/mode/sample_size/diff_count）
- `ActionReceipt.ticket_id`（已存在；本特性接通生产写入 + 强制校验）

## Success Criteria

- SC-1：`--sample` 模式在真实库连续 3 轮零差异后方可进入翻开关流程（流程门槛，台账留痕）。
- SC-2：开关开启后，经 kernel 审批的动作回执 100% 携带 ticket_id；非 approved/consumed 票据的执行请求 100% 被拒。
- SC-3：开关关闭时全链路行为与 061 落地前逐字节一致（回归 0 差异）。
- SC-4：kernel/legacy 判权语义差异（如 required_approvals>1 双会签）在对账与报表中可见，且**明确记录**切换后 FR-9 会签语义的承接方式（kernel 单审批人 vs legacy 多人）——若选 OQ1=A，本条要求给出 FR-9 场景的处置决议，不得静默丢失。

## 范围外

- portal / SOP 两来源的 kernel 切换（后续特性）。
- 旧 `gate_approvals` 历史数据迁移（只读保留至 purge）。
- `validate_and_consume` 物理删除（沿用 DEPRECATED 标记）。
- 推送 origin、生产部署与 env 变更执行（人工）。

## 风险与回滚

- 主要风险：consume 语义与 legacy 差异（一次性消费 + actor 校验 + 过期判定）实现不一致 → 以对账 case 先行覆盖 consumed 态还原。
- 回滚：env 开关置 false → 立即回到 legacy 判权；kernel 在途 pending 票据由 `resolve_timeout` 5min 过期，不影响 legacy 新签发票据。

## 落地更正：审批中心决策闭环（2026-11-25）

**背景**：061 本体只覆盖「服务端判权切换 + 回执强制」。真机联调发现：`kernelEnabled:false` 的影子期与工具测试 409 门禁都缺**前端决策入口**——待办只能看不能批，用户被 409 拦住却无路可走。已落地：

- **统一待办可决策（`83e6b023` `04167c62`）**：`/approvals-center` 的 tool / sop 待办 MUST 支持批准与拒绝并即时刷新；时间显示统一口径（承 027 字符串时间契约）。
- **工具测试 409 闭环（`0b9563fd` `4267916c`）**：管理端「工具测试」触发 409 时 MUST 返回审批凭据（`ticket` / `approvalId`），前端据此定位审批中心对应待办；拒绝原因 MUST 展示中文文案而非 `[object Object]`（`ca20ebb3`）。
- **判权口径不变**：portal 申领仍走旧状态机（不切内核）；tool / sop 决策经 `ApprovalKernel.decide`；`APPROVAL_KERNEL_ENABLED` 默认值与翻开关仍属人工运维动作。
- **多副本同步（`d1702542`）**：`approval_kernel` 在 admin-api / chat-api / document-parser 等副本 MUST 逐字节一致，由同步脚本 + 测试守。
