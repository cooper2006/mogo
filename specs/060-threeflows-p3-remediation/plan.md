# Implementation Plan: 三流设计复审 P3 收口（060-threeflows-p3-remediation）

**Branch**: `060-threeflows-p3-remediation` | **Spec**: [spec.md](./spec.md)
**Input**: `deliverables/DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` 中 P2 未闭环的六组事项（G1–G6）

## Summary

按复审报告与 060 spec 拍板决策，落地六组整改：G1 purge 阶段顺序反转（含向量清单 bug 修复）、G2 056 影子对账作业、G3 B1 断点恢复补 `assistant_kind`、G4 B5 全树 `"default"` 字面量收敛、G5 D4 审批业务库 outbox+指标、G6 A6 fail-open 扫描器扩展。MVP 为 G1（P1，唯一影响生产数据一致性的组）。

## Technical Context

**Language/Target**: Python 3.12 / FastAPI；admin-api + chat-api 两服务
**Portability**: 否 — 绑定现有 MongoDB / Weaviate / document-parser 拓扑
**Testing**: pytest（既有套件），新增行为测试按 US 验收场景
**Specialized Dependencies**: 无新增依赖；G5 outbox 复用现有 Mongo 业务库、G1/G2 复用现有 purge/audit sink

### Decisions（OQ 拍板落点）

| # | 决策 | 落点 |
|---|---|---|
| OQ1 | **A：purge 阶段顺序反转** | `run_purge()` 改为 vectors→files→mongo（mongo 置末）；反转同时修复 `_phase_vectors` 依赖 `knowledge_documents` 清单、却被 mongo 先删导致向量清理静默跳过的 bug |
| OQ2 | **B：056 影子对账后切换** | 本轮仅落「kernel vs legacy 对账作业 + 差异报表」；不改生产切换开关 |
| OQ3 | **B：B5 全树收敛** | 消除全树裸 `"default"` 字面量，统一走 `resolve_tenant_id()`；新增 CI grep 守卫 |
| OQ4 | **B：业务库 outbox + 指标** | chat-api 审批落审计失败 → 写业务库 outbox 集合 + 后台重试 + 失败计数指标，不引入新 DB 拓扑 |
| OQ5 | **A：缺省 final_answer** | 恢复路径派生/传入 `assistant_kind`；历史无该字段记录以 `final_answer` 缺省并注释说明 |
| OQ6 | **A：仅 governance/approval 目录启用** | A6 扫描器 `except: pass` 与变量形 allow 检测仅对治理/审批目录生效，避免全树噪声 |

## Project Type / Constitution Check

三服务 FastAPI 后端（本任务触及 admin-api + chat-api）。宪法合规：
- **III security-first**：G1 fail-closed 反转、G6 fail-open 扩展直接对齐。
- **IV test-first**：每组先写行为测试（含既有 red→green 两处）。
- 无 constitution 冲突需豁免。

## 各组实现要点（按优先级）

### G1（P1 · MVP）purge 阶段顺序反转 + 向量清单修复
文件：`services/admin-api/app/services/tenant_purge.py:676-745`
- 现状顺序：`_phase_mongo` → `_phase_vectors` → `_phase_files`。
- **两处问题**：
  1. 向量/文件阶段失败会遗留 Mongo 侧引用（顺序倒置的恢复语义要求 mongo 最后落 tombstone 前全部完成）。
  2. **连带 bug**：`_phase_vectors`→`_list_knowledge_document_ids`（`:575`）从 `knowledge_documents` 枚举 document id，但 `_phase_mongo` 已在 `:87` 删除该集合 → 反转前向量清理实际拿到空清单、静默 return，租户 chunk 残留 Weaviate。
- **改**：`run_purge` 重排为 vectors → files → mongo（mongo 最后）；模块头注释 `:5-12` 与 FR-033 段同步更新为「三阶段全绿才翻 purged」，mongo 阶段仍在最后成功才写 tombstone。
- **幂等性校验**：vectors 与 files 阶段删除天然可重入（document-parser delete / `shutil.rmtree` 前 `exists()` 判断 / rmtree avatar 前 `is_dir()`），失败重试收敛到已清除。mongo 放末位不破坏可重入（`delete_many` 幂等）。
- 测试：`services/admin-api/tests/test_tenant_purge.py` 新增阶段顺序断言（mock 三阶段调用次序）+ 向量清单在 mongo 删除前仍可见的回归用例。

### G2（P2）056 影子对账作业（OQ2=B）
文件：`services/common/approval_kernel.py`（5 副本其一为源，其余同步）、新增对账脚本 `scripts/reconcile_approval_kernel_shadow.py`
- 影子模式开关默认 False（`approval_mirror.py:41/47`）保持不变。
- 对账作业：对同一批 approval 输入分别跑 kernel 与 legacy，比对决策三元组（decision/tier/reason），输出 JSON 差异清单 + 人类摘要；差异>0 时非零退出但**不阻断生产**。
- A4 强制（ticket_id 必填 + approved 校验）**延后**至对账连续多轮零差异后，本轮仅落对账。
- 测试：既有 5 副本哈希守卫 `test_approval_kernel_copies.py` 保持全绿；对账作业新增最小自测（喂入一致/不一致样例）。

### G3（P2）B1 断点恢复补 assistant_kind（OQ5=A）
文件：`services/chat-api/app/enterprise_capabilities/browser/engine/turn_recovery.py:67-69`
- 现状：恢复路径 `self._events.project(event, message_id=..., tool_presentations=...)` 未传 `assistant_kind`，与在线路径 `turn_runner.py:148-165`（经 `classified_turn_events`）不一致。
- **改**：恢复路径按 event 派生 `assistant_kind` 后传入 `events.project(..., assistant_kind=...)`；历史无该字段的持久化记录以 `final_answer` 缺省（`projection.py:66` 已是该缺省），加注释说明 OQ5=A 决策。
- 关键：`_assistant_text` 仅收集 `final_answer`，恢复路径若不带 kind 会被丢弃 → 断点续传文本丢失。
- 测试：`test_turn_recovery.py` 新增「恢复投影带正确 assistant_kind、文本进入 final_answer」parity 用例，与在线路径断言同构。

### G4（P2）B5 全树 `"default"` 字面量收敛（OQ3=B）
文件（chat-api 为主）：`app/im_gateway/bindings.py`、`app/llm/model_router.py:195-196`、`app/memory/store.py:62`、`app/cache/manager.py:362`、`app/.../quota_policy.py:239` 等
- **改**：裸 `"default"` → `DEFAULT_TENANT_ID` 常量引用 + 构造点经 `resolve_tenant_id()` 归一（同 `agent_card.py`/`routing.py` 已落模式）。
- 白名单：`app/core/tenant.py` 中常量定义行本身豁免。
- CI 守卫：新增 grep 扫描（可并入 G6 的 `check_fail_open_patterns.py` 或独立 `scripts/check_default_tenant_literals.py`），命中裸字面量且不在白名单/豁免注释内则 fail。
- 测试：各消费点既有测试保持绿；守卫脚本自测（正/反例）。

### G5（P2）D4 审批审计 outbox + 指标（OQ4=B）
文件：`services/chat-api/app/governance/...`（审批落审计处）
- **改**：审批决策写审计失败时，将审计记录写入业务库 `approval_audit_outbox` 集合（含 payload + 重试计数 + 状态），后台任务重试至成功；暴露失败计数指标。
- 不引入新 DB 拓扑（复用现有业务库）。
- 测试：模拟审计 sink 抛错 → outbox 落一行 + 指标递增；重试成功 → 出箱。

### G6（P3）A6 fail-open 扫描器扩展（OQ6=A）
文件：`scripts/check_fail_open_patterns.py:66-150`
- 现状仅覆盖 4 类模式（`except:return True` 等）。
- **新增**：`except ...: pass`（吞异常）、变量形 allow（`x = True` 后直接 return 的兜底）。
- **作用域限定 OQ6=A**：仅对 governance / approval 目录树生效，其余目录不报，避免全树噪声。
- 保留 `# fail-open-exempt:` 豁免。
- 测试：新增模式的正/反例 AST 用例。

## Milestones / 提交边界

1. **M1（MVP）**：G1 完成并回归 purge 测试全绿 → 可独立提交。
2. **M2**：G3 + G4 + G6（低风险一致性组）。
3. **M3**：G2 + G5（需要作业/后台任务的新增组）。
- 提交遵循 AGENTS.md：只 `git add` 本轮改动文件，不使用 `-A`；推送 origin 需显式征得用户同意。

## 风险与回滚

- **G1 顺序反转**：若线上有依赖「先删 mongo」的隐含逻辑，需回归确认；tombstone 仍在三阶段全绿后写，语义不变，仅阶段次序变。回滚 = 还原 `run_purge` 次序。
- **G4 全树替换**：字面量替换面广，靠 CI 守卫 + 既有测试兜底；逐点替换、保留豁免注释。
- **G2/G5 新增作业**：默认不改生产行为路径（影子开关仍 False、outbox 仅在既有失败分支追加），回归面可控。

## Complexity Tracking

无 constitution 违例需豁免；各组均为最小改动，不新增框架/抽象。G5 outbox 若发现需新集合迁移，走既有 collection 声明模式，不引入迁移框架。
