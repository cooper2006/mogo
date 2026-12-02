# 整体设计复审（业务流 / 数据流 / 审批流 / 通用）· 2026-12-02

> 只读复审，未改代码/数据。基线 HEAD `944cb5bc`、工作区 10 个其他会话在途改动未碰。
> 方法：三个独立子代理分维度审查 + 主审对高危发现逐条复验（shasum / grep / 源码精读 / 库查询）。

## 0. 结论

- **无 P0 运行故障**（当前栈功能正常），但有 **1 项 P0 潜在缺陷**（pg_compat 精度漂移可致 chat-api 聚合整页 500）；**4 项 P1**（提升后失效漏网、沉淀失败不重试、错误语义不一致、半解析回退误杀）；若干 P2/P3。
  - 后续进展：4 项 P1 中 3 项已真修、1 项（错误语义）复核不成立（§5）；另单列的 db=None 项复核为**非缺陷**、仅加 warning 日志（§6）。
- 一句话：**副本一致性靠人工同步、缺契约与回归护栏**是系统性根因（pg_compat 漂移、审计分裂、前端过时 TODO 都是它的表现）。

---

## 1. 数据流 / 双后端（P0 潜在）

### P0 · pg_compat 精度修复单向落地（chat-api 缺）
- `services/admin-api/app/core/pg_compat.py:1204` 用 `::numeric(38,10)`，并附 2026-11-30 实测注释「裸 numeric 等价 numeric(10,0)，毫秒时间戳 ~1.8e12 及大额 token 累加触发 overflow 致整页 500」。
- `services/chat-api/app/core/pg_compat.py:1200` 仍是裸 `::numeric`。
- 实测：`grep -c numeric(38,10)` admin=2 / chat=0；两文件同属提交 `3a0412db`，同步漏改。
- 影响：chat-api 侧 PanWeiDB 聚合遇毫秒时间戳或大额 token 会 500（与 admin 已修的 overview 500 同类）。
- 建议：把 admin 的精度修复同步到 chat（一行 + 注释），并加副本一致性守卫。

### P1 · 错误语义不一致（HTTP 200 裹 body code）
- `services/chat-api/app/api/endpoints/auth.py:69` `ApiResponse` 是纯 Pydantic（code/message/data），无 HTTP 状态码映射；`projects.py:234,296,298` 用 `return ApiResponse(code=400/404/403)` → 实际 HTTP 200。
- `services/admin-api/app/api/routes/portal_admin.py:601,604` 用 `HTTPException(404/403)` → 真实 HTTP 状态。
- 影响：`apps/admin-web/src/api/client.ts:41-58` 只按 HTTP 401 清会话，body 内 401/403 不触发。
- 建议：统一为 HTTPException；或前端拦截器识别 body code（改动面更小，但不治本）。

### ~~P1 · fail-open 降级（db=None 静默）~~ → 复核后**不成立**（非 fail-open）
- 原判：`services/chat-api/app/core/db.py:134-143` 无事件循环时 `return None`；`store.py:272-273` 转 False（promote 报 404）、`store.py:295-297` 转 []（列表空），疑为静默降级。
- **复核结论（2026-12-02 晚，运行时实证）：不是 fail-open，是有意的 fail-closed 兼容路径。** 三条证据：
  1. **PanWeiDB 后端走不到该分支**。容器内实测 `is_panweidb_backend()` 为真时，同步 `get_db()` 抛 `RuntimeError: PanWeiDB 连接池尚未初始化：启动时应 await app.core.db.init_backend()`（fail-fast），根本不执行 `return None`。
  2. **所有 db-None 下游都是 fail-closed**：`store.py` 返回 None/False/[]；`viewer.py:290` 返回未展开的 direct 集合（宁可少可见，不可多可见）；`im_gateway/bindings.py:273` 注释明写 "deny (fail-closed)"。
  3. **该分支只在 MongoDB backend + 无事件循环的同步调用（单测 / CLI）触发**，源码注释已写明是有意兼容设计；admin-api 无此分支。
- 实际改进（不改返回语义）：`except RuntimeError` 分支加 `logger.warning(...)`，让「生产误配置 mongo backend + 同步调用点」从静默变为可观测。详见 §6。

### P2 · 写并发保护不对等
- `store.py:274-278` promote 无条件 `$set`；`projects.py:293-325` 先读后写、审计 before 可陈旧。
- 对照 `portal_admin.py:361-365` 的 status CAS 是正确范式。

### P2 · 审计口径分裂
- 审批内核写 `gate_events` / `approval_audit_outbox`（`services/common/approval_kernel.py:70,73,902`），而系统审计视图查 `position_role_audit_logs`（`feature_audit_bridge.py:98`），两者无桥接。
- `grep "approval.*position_role_audit_logs"` 无匹配。

### P2 · 副本一致性（已验证 GPT 一致，但无守卫）
- `services/common/approval_kernel.py` / chat 的 `app/common/` + `app/governance/` 三份 SHA 全为 `e556dd8c…`（字节一致）✅。
- `app/common/*` 14 个文件 sha 全一致 ✅。
- 但 pg_compat 不在守卫范围 → 漂移发生（见 P0）。

### P2 · 我上轮引入的边界（如实登记）
- `traffic_allocations.py:638-641` `owner_by_id` 按 `_id` 取单一 owner，而 viewer 按 `(project_id, owner)` 二元组判可见。
- 实测库内 14 个项目、重复 `_id` 多 owner = 0，当前无影响；若将来同名 id 多 owner，映射会取最后一个 → 消歧退化。

---

## 2. 业务流（记忆生命周期）

### P1 · 提升为 department 后失效漏网
- `services/chat-api/app/memory/scope.py:246` promote 只改 scope/department_id，**保留 project_id/project_owner_id**；
- `services/chat-api/app/memory/offboarding.py:64-73` 失效 `$or` 只匹配 `{"scope":"personal",owner_id}` / `{"scope":"project",project_owner_id}`。
- 结果：已提升为 department 的记忆不再被离职/删号失效（`invalidated` 漏标）。
- 建议：失效查询补 department 分支（按 department_id 或提升来源 owner）。

### P1 · 沉淀失败无重试（会话永久丢失）
- `session_persistence_service.py:609` end_session 先写 `ended_at`、沉淀失败仅日志；
- `idle_sediment.py:89` 只扫 `ended_at: None`。
- 结果：一旦写入失败，该会话永不进入沉淀队列。
- 建议：失败时清 ended_at 或写 retry 标记 + 扫描纳入。

### P1 · 半解析回退 personal 却写入 project_id（迁移误杀）
- `sediment.py:180` 回退 personal 时仍保留 `project_id`；
- `migrate_017_scopes.py:315` S3 对「有 pid 无 owner」判归档。
- 结果：合法的回退 personal 记忆在迁移时被误判归档。
- 注：这与 `f2726bf2`（12-01）「回退 personal 保留 project_id 作溯源，不影响可见性」的设计意图冲突。

### P2 · 治理列表含 invalidated，审批可批「僵尸」
- `offboarding.py:64` 失效不清 `pending_department_id`；`admin-api memories.py:676` 治理列表不过滤 `invalidated`。
- 结果：全局不可见的记忆仍出现在待审批列表，可批准但批完仍不可见。

### P2 · admin 提升未走可见子树校验（D3）
- `admin-api memories.py:613` 只验同租户部门存在；`viewer.py:276-303` 核心可见集是「直接部门+后代、不含祖先」。
- 结果：管理员可提升到无权限部门（可见性判据不一致）。

### P2 · 反向迁移非成对
- `migrate_017_scopes.py:392` `--reverse` 不撤销 S4/S7 归档；`:687` 无条件删 `project_owner_id`。
- 正向幂等（`:360-363` / `:640-642`），`--self-test` 通过；但 GUI 口径「回滚必须成对」未完全满足。

---

## 3. 审批流

- [P2] 审计分裂（见数据流 P2）。
- [P2] 前端过时 TODO：`apps/admin-web/src/views/memories/MemoryApprovalDialog.vue:45` 称 `/api/v1/memories/admin/approvals` 待后端提供；实际 `router.py:69` prefix + `memories.py:599` + `main.py:328` 路径完整匹配，端点已存在。
- [P3] decide 重复决策非幂等：locator 限 decidable，二次 decide 抛 ApprovalNotFoundError→409；cancel 返回 already_settled 幂等（`approval_kernel.py:490,500,716`；`approval_todos.py:209`）。仅 cancel→decide 有测试（`test_approval_kernel.py:255`）。
- **闭环验证**：5 份副本 SHA 全一致；issue→decide→consume→receipt 闭环、判权 fail-closed（DENY、receipt ticket_id 强制）✅。

### 补充验证（2026-12-02 下午，两项"未验证"已落实）

**① 真实后端 CAS 并发竞态 → 机制安全，但发现一个必现 P1**

- 用 chat-api 容器内真实 PanWeiDB 后端（`ApprovalKernel(db=get_db())`）签发测试 SOP ticket，`asyncio.Barrier(2)` 同步并发两次 `decide()`：
  - 结果：`A=ApprovalConflictError`、`B=OK(approved)`；终态 `state=approved, revision=1`；测试票据已清理。
  - **结论：revision 乐观并发 CAS 在真实后端下有效，无双放行竞态。**
- 但过程中发现**新 P1 缺陷**：`decide()` 在 CAS 前调 `_to_aware_utc(doc["deadline"])`（`approval_kernel.py:518`），而 PanWeiDB 读回的 `deadline` 是 **字符串**（实测 `'2026-12-02 02:49:35.944829+00:00'`，`type=str`），`_to_aware_utc()`（`:55-62`）只接受 datetime（读 `dt.tzinfo`）→ 抛 `AttributeError: 'str' object has no attribute 'tzinfo'`。
  - 影响：**PanWeiDB 后端下 `decide()` 必现失败，根本走不到 CAS**。Mongo 后端（datetime）正常，所以单测未覆盖。
  - 修复方向：`_to_aware_utc` 兼容 ISO 字符串（与 admin/pg_compat 的时间归一化口径统一），5 份副本同步 + 加真实后端回归测试。
- 连带印证 P3：串行第二次 decide 抛 `ApprovalNotFoundError`（locator 限 decidable states），非幂等（用户重载审批页会 409）。

**② SOP 路径 cutover → 子代理误判，实际是有意的范围排除**

- 子代理称 `human_approval.py:399` 仍走内存 `ApprovalRuntime` 是 cutover 缺口。**核实后不成立**：
  - `specs/061-approval-kernel-cutover/spec.md:58,67,97` 明确写「**SOP/portal 两来源本特性不切换**」「OQ1=A 替代，先收敛 tool 流；portal/SOP 不在本特性切换」「portal / SOP 两来源的 kernel 切换（**后续特性**）」。
  - `human_approval.py` / `orchestration_runs.py` 不引用内核也不读开关，符合 061 范围声明；`approval_mirror.py` 的 `APPROVAL_KERNEL_ENABLED` 只用于影子镜像。
  - **结论：不是缺口，是 061 有意排除；后续需要单独的 SOP cutover 特性，届时还需同时修上面的 deadline 字符串 bug。**

---

## 4. 建议优先级

1. **P0** chat pg_compat 精度同步（一行 + 守卫）—— 防 500。
2. **P1** **审批内核 `_to_aware_utc` 兼容字符串（PanWeiDB 下 decide 必现失败，新增）** / promote 失效漏网 / 沉淀失败重试 / 半解析迁移误杀。~~错误语义统一~~（复核不成立，见 §5）。
3. **P2** 审计桥接、过时 TODO、并发 CAS 无需改（已验证安全）、D3 提升校验、反向迁移成对。
4. **P3** decide 幂等、我引入的 owner_by_id 边界（当前数据安全，可暂缓）。
5. **非缺陷** SOP 仍走 ApprovalRuntime 是 061 有意范围排除，勿当缺口修；`db=None` 分支是 fail-closed 兼容路径，勿当 fail-open 修（§6）。

## 5. P1 修复记录（2026-12-02，用户授权「修P1」）

按本轮摆出的五项处理，其中四项真修、一项复核后不成立：

| 项 | 处理 | 验证 |
|---|---|---|
| ① 审批 `_to_aware_utc` 兼容字符串 | 5 份副本同步（`services/common` + admin/chat/document 的 `app/common` + chat `app/governance`），支持 ISO 字符串 → aware UTC | SHA 全 `fd213fb9…`；容器内全 `b1fe0c2d…`；真实 PanWeiDB decide 端到端 `approved/rev=1`（**不再需要 monkeypatch**）；`test_approval_kernel.py` 15 passed |
| ② promote 后失效漏网 | `offboarding.py` 的 `$or` 补 `{"scope":"department","project_owner_id":user}` 分支 | 新增 `test_invalidate_user_memories_covers_promoted_department_memories`；`test_promotion_state_machine.py` 15 passed |
| ③ 沉淀失败无重试 | `session_persistence_service.py` 失败分支清 `ended_at` + 写 `sediment_retry_count`/`sediment_last_error`；更新原失败测试断言 | `test_session_end_lifecycle.py` 6 passed；`tests/memory/` 188 passed（仅剩用户已知的 MONGODB_URI 本机环境问题 1 项） |
| ⑤ 半解析回退误杀 | **不破坏溯源**：保留 sediment 的 `project_id`（f2726bf2 设计），改根因——`migrate_017_scopes.py` S3 加 `new_scope=="project"` 守卫，personal 的溯源 pid 不参与 S3 | `--self-test` 通过；新断言：personal+pid 无归档理由 / project 缺 owner 仍归档；`test_sediment.py` 全绿 |
| ④ 错误语义不一致 | **复核后不成立，未改**：全库无 `ApiResponse(code=401)`（401 全用 HTTPException）；403/400 用 body code 是 chat-api 项目端点既有设计，前端 T043 实测正常依赖它，改了反而引入回归 | grep 验证 + T043 实测证据 |

**未纳入本轮（超出摆出的五项）**：P0 pg_compat 精度同步、其余 P2/P3 未改。原单列的 P1「`db=None` fail-open 降级」已复核为**非缺陷**，见 §6。

**部署**：构建 `*:p1-fix-20261202` 三服务镜像并 force-recreate admin/chat/document-api/document-worker，四容器全 healthy；独立 tag 避免与其他会话的 `review-fix-20261202` / `ownerid-fix-20261202` 冲突。

> 本轮改了 7 个源码文件 + 2 个测试文件 + 本报告；未动数据；工作区其他会话在途改动未碰。

---

## 6. db=None 项收尾（2026-12-02 晚，用户单独授权）

原登记为「P1 fail-open 降级」，复核后判定**不成立**，只做可观测性增强。

| 项 | 处理 | 验证 |
|---|---|---|
| `db.py` db=None 分支 | 返回语义**不变**（仍 `return None`）；`except RuntimeError` 内加 `logger.warning`，说明这是 fail-closed 兼容路径 + 生产应走 PanWeiDB 或先 `await init_backend()` | `py_compile` OK；MongoDB backend 无 loop 调用仍返回 None 且 warning 正常输出（`FAIL-CLOSED NONE PRESERVED`）；`tests/core/` 62 passed |
| 运行时复核 | 容器内 PanWeiDB 后端同步 `get_db()` → 抛 `RuntimeError`（fail-fast），**证明确实走不到 `return None`** | 镜像 `localhost:5000/chat-api:dbguard-fix-20261202`，容器 healthy，`/health` 200（`dsh_host: healthy`），代码已进容器（`db.py:151` 可见 warning 文案） |
| 回归 | — | `tests/core` + `tests/memory` 合计 **251 passed / 1 failed**；唯一失败是 `test_rag_viewer_wiring.py::test_knowledge_search_surfaces_memory_candidates`，原因是本机无栈内 Mongo → `pymongo ConfigurationError: Empty host`，与本次改动无因果关系（用户已确认） |

**结论**：该项无需修代码逻辑，降级为「已复核、非缺陷」；warning 日志保留作为生产误配置的护栏。

---

## 7. P0 + P2/P3 处理记录（2026-12-02 晚，用户授权「P0 和其余 P2/P3 处理一下」）

### 7.1 P0 · pg_compat 精度三份对齐（含一条**结论纠偏**）

| 动作 | 内容 |
|---|---|
| 修复 | `_num()` 的 `::numeric` → `::numeric(38,10)` 同步到 chat-api 与 document-parser（此前只有 admin-api 有）。三份用 `scripts/pg/sync_pg_compat.py` 生成，**不是手工改**：`--check` 三份一致。 |
| 守卫 | `deploy/tests/test_pg_compat_parity.py` 新增 `test_numeric_accumulator_has_explicit_precision`（3 服务参数化）：断言含 `numeric(38,10)` 且不得出现 `::text)::numeric END`。守卫文件从 20 → **23 passed**。 |
| 纠偏（重要） | 原注释称「裸 `::numeric` 在 openGauss 默认 `numeric(10,0)`，毫秒时间戳必 overflow」。**2026-12-02 在当前 PanWeiDB 实例逐条实测未能复现**：`CASE … THEN (text)::numeric END`、`sum()`、`avg()`、`jsonb #> path → ::numeric` 在 1.8e12 量级全部正常；`pg_typeof` 返回裸 `numeric`（无精度上限），不是 `numeric(10,0)`。当年修掉 overview 500 的其实是同批提交里的 `doc::text` 取回 + `_loads_jsonb_lenient` 容错。注释已改为如实描述，并明确「不要据此断言不加就必 500」。 |
| 保留理由 | ① 显式精度严格不比裸 numeric 弱，且保留成本计算小数；② 不依赖具体 openGauss 版本的默认精度推断；③ 三份副本必须字节一致。 |
| 验证 | 编译 `$group/$sum` 管道输出含 `numeric(38,10)`；容器内真实 PanWeiDB 聚合返回 200（`chat_sessions` 60 行）；admin `test_pg_compat*` **116 passed**；chat `tests/core` **62 passed**。 |

### 7.2 P2 · 治理列表含 invalidated（僵尸审批）

两层修复，根因 + 防御：

| 层 | 改动 |
|---|---|
| 根因（chat-api） | `offboarding._invalidation_set` 在置 `invalidated` 的同时清 `pending_department_id`、把 `promotion_status` 收敛为 `rejected`、写 `promotion_resolved_reason="invalidated:<reason>"`。不新造 `cancelled` 状态（枚举封闭，前端与统计会漏判）。 |
| 防御（admin-api） | `list_pending_approvals` 过滤 `invalidated`（兜历史残留）；`approve_memory_promotion` 对 invalidated 记录返回 **409 `memory_invalidated`**，不再写出「approved 且 invalidated」的自相矛盾状态。 |
| 数据核查 | PanWeiDB 实查 `invalidated=true & promotion_status=pending` 残留 = **0**，全库 pending = **0**，无需清洗。 |
| 测试 | 新增 `test_invalidate_user_memories_cancels_pending_promotion` / `test_invalidate_project_memories_cancels_pending_promotion`；`test_promotion_state_machine.py` **17 passed**。 |

### 7.3 P2 · admin 提升的 D3 校验 —— 复核后**不改行为**（原判方向相反）

原报告写「管理员可提升到无权限部门」，复核后**不成立**：

- `scope.py::visible_to` 对 `is_full_access_admin` 是**租户内直接短路 `return True`**（D4/006：全权管理员治理租户内全部有效记忆，不受部门子树约束）。
- 因此不存在「无权限部门」；admin 侧「同租户存在」的校验与 `visible_to` 一致，是正确边界。
- 反过来，`chat-api::promote_to_department` 用 `department_id in visible_department_ids` 才是**偏严**的一侧：该集合来自 `end_user_org_relations`，一个**不属于任何部门**的全权管理员集合为空 → 「有权治理全租户」却被拒绝提升到任何部门（潜在误拒）。

处理：两侧**都不改行为**（放宽权限需产品决策），改为在代码里固化口径并登记风险——`admin-api/routes/memories.py::promote_memory` 写明「为什么不再套 D3 子树、要统一应放宽 chat 侧而非收紧这里」；`chat-api/memory/scope.py::promote_to_department` 写明该差异与误拒风险。

### 7.4 P2 · 反向迁移成对性

| 问题 | 修复 |
|---|---|
| `--reverse` **无条件**删 `project_owner_id` | 正向 S3 回填时打来源标记 `project_owner_id_source="017-s3"`；reverse 只删带标记的行。无标记的（017 前的原始值 / 打标记前跑过 S3 的存量）**保留不删**并写入 conflicts 提示人工核对。 |
| 为什么必须这样 | 实查当前库：313 条 memories 中 **49 条有 `project_owner_id` 但 0 条带标记**，且这 49 条全是 `scope=personal` 的溯源字段（f2726bf2 设计）。原实现会在回滚时把这 49 条的 owner 全部删掉——既毁数据又与 personal 可见性无关。 |
| S4/S7 的 `archived` | 保持不自动撤销（已文档化，避免放出已判定越权的记忆），维持原设计。 |
| **新发现：脚本后端不匹配** | `migrate_017_scopes.py` 是 **motor/MongoDB only**（`MONGODB_URI`/`MOGO_DB_NAME`），而生产已切 PanWeiDB。实测直跑连到空 `mogo` 库 → `tenants=0 documents=0`，会被误读成「无需处理」。已在 docstring 标注后端限制，并在 0 租户时打 WARN 明确提示「0 条不代表无需处理」。 |
| 验证 | `--self-test` 通过（新增 4 条断言：S3 打标记、reverse 删带标记、reverse 保留无标记、conflicts 提示）；dry-run 实测输出含新 WARN。 |

### 7.5 P2 · promote 写并发保护（CAS）

| 位置 | 改动 |
|---|---|
| `store.py::update_fields` | 新增 `expect` 参数：把查询变成一次 CAS。未匹配时区分三态——无 `expect` → False（原语义）；文档存在但条件不满足 → 抛 `MemoryStateConflict`；文档不存在 → False。新增异常类 `MemoryStateConflict`。 |
| chat `/promote` | `expect={promotion_status: {$ne: approved}, invalidated: {$ne: true}, archived: {$ne: true}}` → 冲突 409 `promotion_conflict`。该端点可从 none/pending/rejected 直接提升，故不能把条件写死成 pending。 |
| chat `/promote/request` | `expect={promotion_status: {$in: [none, rejected]}, invalidated: {$ne: true}}` → 409。把状态机的合法起点也写进写条件。 |
| admin `/approvals`（直接提升） | `update_one` 加 `promotion_status $ne approved` + `invalidated/archived $ne true`，未匹配 → 409。 |
| admin `/{id}/approve`（审批队列） | 条件为 `promotion_status == pending` + 未失效，未匹配 → 409。 |
| 测试 | chat 新增 `test_concurrent_request_loses_cas_returns_409`；admin 新增 `test_duplicate_approval_is_cas_conflict` / `test_approval_of_invalidated_memory_is_rejected`。 |
| 顺带修 fake | `test_promote_request_endpoint.py` 的 `_FakeStore.get` 原来返回同一对象引用，而真实 store 每次从库反序列化；共享引用会让 `request_promotion` 的原地改写污染 CAS 判据。改为返回深拷贝，fake 行为与生产对齐。 |

### 7.6 P3 · decide 幂等

| 改动 | 内容 |
|---|---|
| 行为 | `decide()` 的 locator 带 `state in _DECIDABLE_STATES`，票一旦决策完就查不到 → 原来抛 `ApprovalNotFoundError`，网关超时重发/用户双击会被当成「票不存在」。现在去掉 state 再查一次：**同一决策方向** → 返回赢家结果（`ok=True`、原 revision、`detail.idempotent_replay=True`）；**相反方向** → `ApprovalConflictError`。 |
| 边界（关键） | 只有 `approved`/`denied` 两个**决策终态**才谈幂等。`cancelled`/`expired`/`consumed` 仍抛 `ApprovalNotFoundError` —— 它们不是「同一决定被重发」，返回上次结果会掩盖真实冲突。这一点决定了 `test_cancel_then_decide_is_idempotent` 等既有契约不被破坏。 |
| 5 副本 | `services/common` + admin/chat 的 `app/common` + chat `app/governance` + document-parser `app/common` 全量复制，SHA 唯一（1 个 distinct）。 |
| 测试 | 新增 `test_decide_replay_is_idempotent` / `test_decide_opposite_direction_after_decision_conflicts`；修正 `test_concurrent_cancel_and_decide_no_double_effect` 的口径——「双重生效」应统计**实际状态转换**（排除 replay），并额外断言所有 replay 的 revision/state 与赢家一致。`tests/governance` **52 passed**。 |

### 7.7 P3 · owner_by_id 边界

`traffic_allocations.py` 的 `owner_by_id` 原按 `_id` 直接取最后一个 owner。改为：先按 `_id` 聚合 owner 集合，**唯一**才给 `ownerId`，多 owner 时留空 + `logger.warning` 列出前 5 个冲突 id。前端 `resolveProjectName()` 因此退化为按 id 匹配（保守），而不是消歧到错误项目。

测试新增 `test_ambiguous_project_id_leaves_owner_id_empty`（`dup` 多 owner → `""`，`solo` → 正确 owner）。

### 7.8 回归与部署

| 套件 | 结果 |
|---|---|
| chat-api 全量 | **4036 passed / 21 failed / 201 skipped**；21 failed 全部同一根因 `pymongo ConfigurationError: Empty host`（本机无栈内 Mongo），与本次改动无关 |
| admin-api 全量 | **1895 passed / 0 failed** |
| `deploy/tests/test_pg_compat_parity.py` | **23 passed** |
| `scripts/migrate_017_scopes.py --self-test` | 通过 |

镜像 `*:p2p3-fix-20261202`（chat-api / admin-api / document-parser）构建并 force-recreate。

> 本轮改动：12 个源码/脚本文件 + 5 个测试文件 + 本报告。未改任何业务数据。
