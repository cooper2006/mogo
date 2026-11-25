# Feature Specification: LLM Gateway Resilience

**Feature Branch**: `007-llm-gateway-resilience`

**Created**: 2026-07-08

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 25/25 全勾）

**Input**: 补齐规划文档清单 2（P0）"LLM 网关韧性"：主→备供应商故障转移 failover、降级链 degradation_chain（主模型失败逐级降档）、指数退避重试、用量/成本计量上报。改动集中在 `llm/model_router.py` + providers 模块，影响面可控。

> **生产接线说明（2026-11-03 更新，`dbaa5261`）**：
> LANDING_AUDIT（2026-10-03）判定本特性为 `partial`，核心缺口是**指数退避重试（US3 / FR-3）**只在 `get_llm_client_by_model_id` 的连通性测试路由上生效，**真实对话链路（`InstrumentedLLMClient.ainvoke` / `ainvoke_structured`）完全绕过**。
> 2026-11-03 的 `dbaa5261`（commit 信息：*fix(chat-api): 深度调研 429 限流根治——接入 429 退避重试并支持高配额模型路由*）把 `llm/resilience/retry.py::retry_with_backoff` 真正接入 `InstrumentedLLMClient`，使 429/5xx/超时按指数退避重试、401/403 立即失败，**对全栈 LLM 调用生效**（不只是模型连通性测试路由）。
> 退避参数与默认值仍由 FR-3 / OQ-2 约束（基数 1.5s / 上限 30s / 抖动 ±10% / 重试 3 次，沿用 `azure_gpt_image` 值）。
> 降级链（US2 / FR-2）与 failover（US1 / FR-1）在 `get_llm_client_by_model_id` 路径的行为不变。
> 该接线同时为 040 的高配额模型路由（`OPENAI_MODEL_RESEARCH` 场景，见 040 spec「运维补充」）提供退避兜底。

## User Scenarios & Testing *(mandatory)*

用户故事按优先级排列，每个独立可交付、可测试。

### User Story 1 (P1) — 主→备供应商故障转移（failover）

LLM 调用按配置的主/备供应商顺序执行；主供应商失败（超时/限流/服务不可用）时自动切换备用供应商重试，用户无感知；所有失败与切换事件记录日志。

**Acceptance Scenarios:**
- 主供应商 500/超时 → 自动切备用供应商，请求成功
- 主、备均失败 → 返回聚合错误（含各供应商失败原因）
- 切换事件 → 日志记录供应商、耗时、失败原因、最终命中供应商
- 仅配置单一供应商 → failover 不启用，按现有行为

### User Story 2 (P1) — 降级链 degradation_chain

主模型调用失败时按配置的降级链逐级降档（如 高性能 → 中档 → 轻量），直到某档成功或链耗尽；降档记录可追溯。

**Acceptance Scenarios:**
- 主档模型失败 → 降到链中下一档，成功则用该档结果
- 链逐级失败 → 链耗尽后返回降级链耗尽错误
- 降档事件 → 记录降级前/后模型与原因

### User Story 3 (P1) — 指数退避重试

对可重试错误（限流 429、瞬时 5xx、超时）按指数退避 + 抖动重试，最大次数与退避上限可配置；不可重试错误（鉴权失败 401/403）不重试直接失败。

**Acceptance Scenarios:**
- 429 限流 → 按退避间隔重试至成功或达上限
- 401 鉴权失败 → 不重试，立即返回
- 重试次数与间隔 → 日志可观测

### User Story 4 (P2) — 用量/成本计量上报

每次 LLM 调用记录 token 用量（输入/输出）与估算成本，按供应商/模型/租户/智能体维度聚合上报，供驾驶舱（特性 008）消费。

**Acceptance Scenarios:**
- 调用后 → 记录 TokenUsageRecord（模型、供应商、token、时间）
- 按维度聚合 → 成本可分摊到部门/智能体
- 计量数据 → 落库可查询，与特性 008 驾驶舱对接

### Notes / Assumptions
- 本特性补齐规划文档 §2.2 / 清单 2（P0 生产可用性直接受益），属缺口新特性
- 现有基础：`llm/model_router.py`（ModelRouter.resolve，仅多供应商选择 + config_fallback，无 failover/degradation_chain/退避/计量）
- 现有 provider：`llm/providers/`（azure_openai/azure_responses/azure_gpt_image/default_openai/qwen）
- 现有计量骨架：`token_usage/`（TokenUsageRecord 模型、push 上报、dispatcher）
- 与特性 008（驾驶舱）的关系：本特性的计量上报是驾驶舱成本看板的来源
- 与特性 001（gatekeeper）的关系：供应商凭据管理遵循 001 安全原则（不进仓库）
- 退避/重试默认值需 clarify（最大重试次数、退避基数、抖动幅度）

## Functional Requirements

- FR-1: LLM 调用支持主/备供应商 failover（**仅文本 LLM 调用**，图像走 `azure_gpt_image` 自身重试），失败自动切换并记录；**主/备由配置显式声明顺序**（非推断）
- FR-2: 支持 degradation_chain 逐级降档（**降档维度 = 文本模型档位：高性能→中档→轻量，仅文本**），链耗尽返回明确错误
- FR-3: 可重试错误（429/5xx/超时）指数退避 + 抖动重试；**默认退避基数 1.5s、上限 30s、抖动 ±10%、最大重试 3 次（均可配）**，沿用既有 `azure_gpt_image` 值避免行为漂移
- FR-4: 不可重试错误（401/403）不重试直接失败
- FR-5: 每次调用记录 token 用量（输入/输出）与估算成本；**成本 = token 单价 × 用量，单价取自 008 的 MODEL_PRICES 价格表（两边同一张表）**
- FR-6: 用量/成本按供应商/模型/租户/智能体维度聚合（**智能体维度取调用的 `agent_id` 字段**），供特性 008 驾驶舱消费
- FR-7: failover/降级/重试/计量事件全部日志可观测（**事件落 `token_usage_logs` 附加字段 `failover_from`/`failover_to`/`degradation_step`，不新增独立 collection**）
- FR-8: 供应商与降级链通过配置声明，不硬编码（扩展点）
- FR-9: 仅配置单一供应商时行为与现状一致（向下兼容，不破坏现有调用）
- FR-10: 所有供应商全故障（无可用备）→ 返回聚合错误（含各供应商失败原因），与"单供应商故障"区分
- FR-11: **降级事件"原因"枚举 = 上游 429 / 上游 5xx / 超时 / 手动切换（4 类枚举值，非自由文本），落 `token_usage_logs.degradation_reason`**
- FR-12: **重试响应取消信号：重试期间若收到会话取消/网关超时信号，立即中止重试并返回取消错误（不退避等待）**
- FR-13: **failover 切换成功时的计量归属：按实际命中供应商/模型分别记录（切换前的失败调用记 `failover_from`，成功调用记 `failover_to` 的实际用量与成本，不合并归到单一维度）**

## Non-Goals
- 不实现 LLM 响应缓存（属独立能力）
- 不实现多模态/图像模型的独立 failover（图像走 azure_gpt_image，本期仅文本模型韧性）
- 不改变现有 model_router 的选择语义（intent/stage/node 优先级保留）
- 不实现成本预算硬限流（配额由特性 001 门禁层负责）
- 不引入新的 LLM 供应商接入（本期韧性作用于既有 providers）

## Success Criteria
- 主供应商故障时 failover 成功率 100%（有备用供应商前提下）
- 降级链耗尽 100% 返回明确错误（不静默）
- 可重试错误按配置次数退避，不可重试错误 0 次多余重试
- LLM 调用计量记录覆盖率 100%（token + 成本）
- 单供应商配置场景行为与现状一致（回归 0 破坏）

## Further Details
- 技术实现（failover 调度器、退避参数、计量落库）由 plan.md 承载
- 与特性 008（驾驶舱）的关系：计量上报是成本/使用看板的来源
- 默认退避与重试参数需 `/speckit-clarify` 定值

### 跨特性关系（被依赖方视角，2026-07-08 双向声明）
- **与 010（dag-orchestration）**：007 的**模型调用级重试**被 010 的**节点级重试包裹**（分层）——010 节点失败重跑节点时，节点内模型调用走 007 的 provider failover + 退避；二者不重复退避（见 010 FR-5）。
- **与 001（gatekeeper）**：007 的配额维度是 **LLM 调用（token/成本）**，001 的配额是**工具调用次数**——二者维度不同但概念一致（都是用量配额，007 管 token 侧，001 管工具调用侧）；007 不做成本预算硬限流（限流决策由 001 治理层负责）。
- **与 008（ops-dashboard）**：007 写入 `token_usage_logs` 的韧性字段（`failover_from`/`failover_to`/`degradation_step`）供 008 质量看板归因（见 008 FR-8）。

## Clarify 记录（/speckit-clarify，2026-07-08）

### OQ-1 退避实现（plan 原 OQ-1）
- **决策**：引入 `tenacity`（`>=8.3.0`），不手写。
- **依据**：`services/chat-api/requirements.txt` / `pyproject.toml` 已含 tenacity；`llm/providers/azure_gpt_image.py` 已用 tenacity（`retry_base_seconds=1.5` / `retry_max_seconds=30.0` + `_post_with_retry`）。复用既有依赖，非新增。

### OQ-2 退避/重试默认参数（spec 原"需 clarify 定值"）
- **决策**（取既有 azure_gpt_image 实测值，保证与既有行为一致）：
  - 退避基数 `retry_base_seconds = 1.5`，退避上限 `retry_max_seconds = 30.0`
  - 抖动：±10%（tenacity 默认 + jitter）
  - 可重试错误：429 / 5xx / 超时；**不可重试**：401 / 403（立即失败）
  - 最大重试次数默认 3（可配置）
- **影响**：`llm/resilience/retry.py` 直接沿用这组默认值，避免与既有 provider 行为漂移。

### OQ-3 降级链是否作用于多模态/图像（spec 原 OQ-3）
- **决策**：**仅文本模型**。spec Non-Goals 已声明"图像走 azure_gpt_image，本期仅文本模型韧性"；degradation_chain 仅对文本 LLM 调用生效，图像调用走既有 provider 自身重试。

### OQ-4 failover 事件落点（plan 原 OQ-4）
- **决策**：复用 `token_usage_logs` 附加字段（`failover_from` / `failover_to` / `degradation_step`），**不新增独立 collection**。理由：计量与韧性事件同源，合并落库避免双写；驾驶舱（008）查询 token_usage_logs 即可聚合。

## 落地更正：失败原因向用户侧透出（2026-11-17，`83cfaee6`）

**背景**：本 spec FR-10 要求「所有供应商全故障 → 返回聚合错误（含各供应商失败原因）」，但**失败原因在跨服务投影链路上被丢弃**——调用侧只看到通用的「任务未正常完成」，既看不到供应商/模型/错误码，也无法判断是重试耗尽、降级链耗尽还是路由本身不匹配。

**根因**：`turn.completed` 的 reason 里带着真实失败原因（`{"kind":"error","error":{"message":...,"code":...}}`），但 chat-api 的事件投影只保留 `reason.kind`，`run.failed` 的 payload 变成裸的 `{"reason":"error"}`，`message` 与 `code` 全丢。前端 `ExecutionViewV3` 读的正是 `payload.message`。

**修复**：
- chat-api `dsh_runtime/events/projection.py` 透传 `reason.error` 的 `message` / `code` 到 `run.failed.payload`——`run.failed` 的 payload 白名单**本就允许**这两个字段，实时流与持久化两条路径同时受益，未新增字段、未放宽白名单边界。
- user-web `failureMessageKey` 识别 `profile model mismatch`（模型路由不匹配）；补上 locale 中一直缺失的 `execution.v3.failed_session_missing`（测试引用了该 key 但 locale 未定义）。

**与本 spec 条款的关系**：本修正兑现的是 FR-10「聚合错误含各供应商失败原因」的**最后一公里**——错误在 provider 层已分类完整（`degradation_reason` 4 类枚举、failover/degradation 事件），断的是从 kernel 事件到用户界面的透传。FR-7「事件全部日志可观测」同样受益：日志侧原本可查，用户侧原本不可查。

**测试**：`tests/dsh_runtime/test_step4_projection.py` 新增失败原因透传用例（含公开事件白名单断言）；`apps/user-web/tests/failure-message.test.ts` 新增 model mismatch 断言。


## 落地更正：模型凭文解密失败的用户侧文案与多环境 secrets 前提（2026-11-20，`08f14b44`）

> 原文案把解密失败单因归结为「backend 与 admin 使用相同的 `ASKAI_ADMIN_JWT_SECRET`」，在**密钥轮换**场景下误导排查方向。

### 事实

- 2026-11-20 实测故障：用户端对话直接失败，报「模型 API Key 解密失败」。真实根因是**部署后密钥轮换**（迁移重建 `deployment-secrets` 卷），存量模型 Key 密文对当前 `MODEL_CONFIG_SECRET` 已失效——与服务间密钥不一致无关。
- 修正（`08f14b44`）：`services/chat-api/app/llm/configured_models.py` 的解密失败文案改为列出**两类常见原因**并给出处置指引：
  ① backend 与 admin 的 `MODEL_CONFIG_SECRET` / `ASKAI_ADMIN_JWT_SECRET` 不一致；
  ② 部署后密钥曾轮换（如迁移重建 secrets 卷），存量 Key 密文失效 → 在管理端「模型中心」**重新录入**该实例的 API Key。
- 管理端「Key 状态」侧文案（admin-api `routes/models.py`：「请重新保存模型配置」）本就是正确指引，未改。

### FR 增量

1. **FR-增量-1**：模型凭文解密失败的错误信息 MUST 覆盖「密钥不一致」与「密钥已轮换、凭文失效」两类成因，并 MUST 给出可执行处置（重新录入 Key），不得只提示某一环境变量。
2. **FR-增量-2**：多环境共享同一数据后端时，`MODEL_CONFIG_SECRET` MUST 全环境一致；否则任一侧重录的凭文必然在另一侧失效。部署脚本 `deploy-remote-push.sh` 已内置比对与 `--sync-secrets`（详见 `specs/024-deployment-hardening/spec.md` 落地更正 §5）。
3. **FR-增量-3**：端到端验收 MUST 覆盖「解密成功」正向路径——仅校验接口 200 不足，需发出真实对话并收到模型回复（2026-11-20 即以此口径确认修复）。
