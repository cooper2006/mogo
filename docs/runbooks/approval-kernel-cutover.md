# Runbook：审批内核生产判权切换（APPROVAL_KERNEL_ENABLED）

> 061 approval-kernel-cutover · OQ4/OQ5 落地运维手册。
>
> 适用范围：admin-api 工具审批判权从旧 `ApprovalRegistry`（`gate_approvals`）
> 切换到 056 `ApprovalKernel`（`approval_tickets`）。切换由**人工执行**，
> 前置条件是运维抽样对账连续零差异（判定标准见 §2）。
> SOP（chat-api `human_approval`）与 portal 侧切换**不在本手册范围**，
> 仍走各自旧状态机 + 影子镜像。

## 1. 背景与开关语义

- 开关读取：`app/common/approval_mirror.py::approval_kernel_enabled()`，
  每次请求实时读环境变量 `APPROVAL_KERNEL_ENABLED`（兼容
  `MOGO_FLAG_APPROVAL_KERNEL_ENABLED`），truthy 取值 `1/true/yes/on`。
  **默认 False**——056 spec R-1/R-7 的"禁用/废弃旧 ApprovalRegistry"是目标态
  描述，实际生效以本开关为准（061 OQ5 更正注）。
- 开关开启后的判权路由（OQ1=A / OQ2=A）：
  - 签发：`ApprovalLayer.evaluate` 经 `ApprovalKernel.issue` 签票据；
  - 裁决：`POST /api/v1/internal/gatekeeper/approvals/decide` 优先按
    `token_hash` 查 kernel pending 票据，命中走 `kernel.decide`（保留 A2
    自审拦截）；未命中回退 legacy 存量票据（宽限期兜底）；
  - 消费：resume 路径先 `kernel.consume`（approved→consumed 恰好一次），
    `ApprovalNotFoundError` 才回退 legacy consume；kernel 侧其他
    `ApprovalError`（冲突/身份/过期）**不回退**，直接 fail-closed 拒绝。
- SC-2/A4 回执链路（OQ3=A，仅开启路径强制）：kernel 消费成功时 gate 响应
  detail 携带 `ticket_id` + `approval_route=kernel`；chat-api
  `run_gate_plan` 见 `approval_route=kernel` 而缺 `ticket_id` 即拒绝
  （`approval.receipt_ticket_missing`）；legacy 宽限期路由不强制。
  关闭态载荷与切换前逐字节一致。

## 2. 零差异判定（翻开关前置门槛，OQ4）

对账作业：`scripts/reconcile_approval_kernel_shadow.py`。

```bash
# 运维抽样：从生产 gate_approvals 读最近 N 条票据，双跑 kernel/legacy 判权
python3 scripts/reconcile_approval_kernel_shadow.py --sample 50
```

- 每次运行自动向台账 `deliverables/approval-kernel-reconciliation-log.jsonl`
  追加一行（`ts/mode/sample_size/total/diff_count/exit_code`，有差异时另附
  `report_path` 差异报表）。
- 判定标准：**连续 3 个自然日、每日 ≥1 轮 `--sample`、每轮 ≥20 票（不足
  20 票取全量）、台账 `diff_count=0` 连续成立**。
- 退出码：0 = 零差异；1 = 有差异（差异报表见 `deliverables/approval-kernel-reconciliation-report-*.json`）；
  2 = 连不上生产库（环境问题，不算差异，修复连接后重跑）。
- 已知合理差异需先归因再处理：kernel R-5 比 legacy 严格（票据指定审批人
  ap-1 时 legacy 忽略身份、kernel 拒绝 ap-2 裁决）。抽样出现
  `ApprovalActorMismatchError` 类差异时，按差异报表确认是否属该口径，
  属实质判权分歧则**不得翻开关**，回到 spec 061 议定。

## 3. 翻开关步骤

1. 确认 §2 门槛满足（台账最近 3 个自然日连续零差异），在发布记录里附台账
   截断行。
2. 部署侧设置环境变量（admin-api 服务进程）：
   `APPROVAL_KERNEL_ENABLED=true`，滚动重启或热生效（每次请求实时读取，
   无需重启即可生效，但建议随发布变更固化）。
3. 观察首轮（开启后 1 小时内）：
   - `python3 scripts/reconcile_approval_kernel_shadow.py --sample 20` 复跑
     对账（此时新票据产生于 kernel，legacy 存量仍在收敛）；
   - 抽一条真实 require_approval 工具调用走完整链路：409 挂起 → `/decide`
     批准 → resume 放行 → 执行回执 `ticket_id` 非空。
4. 存量 legacy pending 票据由双路由兜底继续可裁决/消费；工具票据 TTL 5 分钟
   （`APPROVAL_TTL_MINUTES`），正常半天内自然清零。清零前 `approval_route`
   出现 `legacy` 属预期，不算回退。

## 4. 回滚步骤

1. 设 `APPROVAL_KERNEL_ENABLED=false`（或取消该变量），实时生效。
2. 回滚后新签票据立即回到 legacy 路径；已落入 kernel `approval_tickets` 的
   pending 票据不再被生产判权触达，由其 deadline 自然过期。若要立即收敛，
   可对已知 `source_id` 调用 `ApprovalKernel.resolve_timeout`
   （fail-closed：悬而未决一律判 expired），或在下一轮对账报告中留痕。
3. 回滚不影响 legacy `gate_approvals` 数据——kernel 开启期间的票据签发/
   消费在 `approval_tickets` 独立集合，shadow 镜像（`mirror_issue` /
   `mirror_decision`，仅触达 `shadow:true` 文档）语义不变。
4. 回滚后记录现象与差异报表，回到 §2 重新积累零差异轮次。

## 5. 遗留与后续

- **SOP / portal 源切换**：061 范围外，各自旧状态机维持判权，kernel 仅镜像。
- **resume 路由审批票据载体**：`TurnSkillSelection.approval_ticket_id` 已就位
  （chat-api `turn_admission.py`），但生产调用方尚未把用户 `approval_token`
  传入 `run_gate_plan`；待该链路接线后，开启态下经审批放行的浏览器动作回执
  （`action_history.record`）才会普遍带上 `ticket_id`。当前强制仅覆盖
  admin-api 判权侧的 fail-closed 校验。
- **A4 全量强制（回执与票据一致性审计）**：依赖上项接线，延后独立特性处理。
