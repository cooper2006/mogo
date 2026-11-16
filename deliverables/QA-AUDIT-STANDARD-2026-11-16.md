# MOGO SDD 全量 QA 审计报告（standard 深度）· 2026-11-16

- **审计对象**：`specs/` 下全部 **58 个特性**（001–053 + 055–059；054 资源中心由其它会话在途、磁盘未落地），核验宣称「全流程已就绪，可进入 PR 评审与版本发布——库能力、生产接线与治理资产齐备」
- **审计深度**：`standard`（对齐 QualityForge / 11-04 / 11-06 / 11-09 / 11-11 口径：需求门禁 → 设计 → 实现任务 → 代码 → 测试 → 生产接线 → 文档一致性 → 保留项）
- **审计日期**：2026-11-16
- **权威环境**：**orbstack**（`docker context show = orbstack`，Server 29.8.2 / overlayfs）。movo compose 栈 9 个业务容器全部 healthy，业务镜像 tag `2408c710` = HEAD，数据后端 mongo（`movo-mongo-1`）；网关 `:3000` 契约 200/200/200/200/401。与 11-11 的 k3s 口径不同，本轮**以 orbstack 为准**。
- **本轮换维**：11-11 验 54 特性 / k3s；11-14 发生全量合并（A1）与文档重组，HEAD 从 `83bd0973` 经 `f172584d`（恢复上游实现、测试收敛至 58 失败）、`54a3afd4`（文档重组）推进到 `2408c710`。本轮聚焦：① 新增 4 特性（056–059）的 SDD 链路与代码落点；② 合并后测试态（58 项遗留失败）的真实归因；③ 治理守卫在 orbstack 生产栈下的有效性；④ 跨服务租户清除面的再盘点。
- **逐条勾说明**：每项带 `[ ]`，reviewer 可逐项勾选。状态用词：`通过` / `保留` / `缺口` / `已修复` / `未修`。**未验证的项一律留空并写明原因，不假通过。**
- **配套数据**：`/tmp/qa-orb-20261116/`（三轮 A6 原始日志 R1/R2/R3 + A2/A3/A4）、`/tmp/qa-d1d3-20261116-RERUN.log`（58 特性重扫）。

---

## 0. 一句话结论

- [x] **文档层 / 治理资产 / 生产接线层：发布就绪**。SDD 五件套 58/58 齐备，tasks 1796/1811（99.17%），版本口径 0.2.8 六源一致，orbstack 网关与安全基线全绿。
- [ ] **测试层：未达「全绿」**。orbstack 三轮全量回归稳定存在 **58 项失败**（admin 0、doc 0，全部集中在 chat-api）+ 1 项并发时序波动。经归因，这 58 项是 `f172584d`（2026-11-16 14:43「恢复上游生产实现并收敛测试至 58 失败」）明确登记的**合并遗留技术债**，与本轮修复无关、本轮未引入。**因此「全流程已就绪、可进入版本发布」的宣称在测试层不成立**，须先清理这 58 项或由签字人显式接受风险。
- [x] 本轮共发现 **8 类问题**，**已修复 5 类、诚实登记 3 类**。最高危是 1 项 P1 跨服务租户清除缺口（`scheduled_jobs`/`scheduled_job_runs` 逃逸守卫），已修复并加永久守卫。
- [ ] **PR 评审可进入**（文档、代码落点、治理资产齐备）；**版本发布需先过测试层 58 项遗留**（详见 §7.2 / §9）。

---

## 1. 审计口径与基线

### 1.1 D1–D8 维度（每条可勾）

- [x] **D1 需求质量门禁** — 58 特性 `checklists/requirements.md` 存在性与勾选状态全量重扫
- [x] **D2 设计完备性** — 58 特性 `plan.md` 存在且非空
- [x] **D3 实现任务落地** — 58 特性 `tasks.md` 勾选率全量重扫（不沿用 11-11 旧数字）
- [x] **D4 代码落地与防回归** — 056–059 代码落点抽样 + 跨特性租户清除清单差集复核 + 历史 P0 修复防回归
- [x] **D5 测试全绿** — orbstack 三轮全量 pytest（admin/chat/doc 三服务，隔离库）+ A2/A4/A7
- [x] **D6 生产接线** — orbstack 运行态与 HEAD、网关契约、安全基线、治理守卫有效性
- [x] **D7 文档一致性与版本口径** — 版本六源 + README 中英 / INDEX / CHANGELOG / 特性数 / 勾选率口径
- [x] **D8 已知保留项与发布阻塞** — 诚实登记合并遗留 58 失败、环境类、人工凭据类

### 1.2 总览基线（本轮脚本实测，非引用）

| 指标 | 本轮实测 | 与 11-11 对比 |
|---|---|---|
| 特性总数 | **58**（001–053 + 055–059；缺 054） | 11-11 为 54；新增 056–059 |
| 五件套 spec/plan/tasks/门禁/quickstart | **58/58** | 11-11 为 54/54 |
| `tasks.md` 勾选（全量 `- [x]`/`- [ ]` 行） | **1796/1811 = 99.17%** | 11-11 为 1681/1696（54 特性） |
| 100% 勾选特性 | **54** | 11-11 为 50 |
| 部分勾选特性 | **4**：017 41/46、024 112/119、049 23/25、051 29/30（共余 15 项） | 与 11-11 相同（均环境类保留） |
| 门禁清单严格口径 | **50 份 100%** + 003–006 四份 0 勾 + 017 四态表 + 056–059 四份 reviewer-owned 留白 | 11-11 为 49 份 |
| 版本来源（2 pyproject + 2 package.json + 3 main.py + MCP + 3 OpenAPI） | **全部 0.2.8**，与 `git tag v0.2.8` 对齐 | 11-11 为 0.2.7 |
| HEAD / 生产镜像 tag | `2408c710` / orbstack 业务镜像 `2408c710`（= HEAD） | 11-11 为 e883aab5 / k3s |
| A6 admin-api（R3，修复后） | **1750 passed / 1 skipped / 0 failed** | R1 修前 1746 passed / 3 failed |
| A6 chat-api（R2/R3） | **3934–3935 passed / 58–59 failed / 5 skipped** | 11-11 为 3378 passed / 0 failed（合并前） |
| A6 document-parser（R1） | **64 passed / 11 skipped / 0 failed** | 11-11 为 72/6 |
| A4 `deploy/tests` | **331 passed / 17 skipped**（rc=0） | 11-11 为 339/9 |
| A2 `./mogo baseline` | **63 pass / 0 fail** | 一致 |
| A3 契约工具 | path-naming OK、error-codes 0/15、validate 46/63/10 均 OK | 一致 |
| A7 32-hex 新增违规 | **0**（修复 2 处后 `--full` rc=0） | 本轮新增维度 |

### 1.3 方法学声明（诚实边界）

- [x] orbstack 为准：A6 在 `chat-api:test` 载体镜像（含 pytest 9.1.1 + 全依赖）内跑，**挂载工作区源码覆盖**，三服务分别用隔离库前缀 `mogo_qa_R{1,2,3}_*`，不污染 `mogo_dev`；chat 的 DSH Host e2e 挂载从 `dsh-runtime-host:2408c710` 导出的 linux node v24.21.0 + `/app/node_modules`（735MB）。
- [x] 三层口径分开记账：① 已提交 HEAD `2408c710`；② orbstack 运行镜像 `2408c710`（= HEAD，但不含本轮未提交的 QA 修复）；③ pytest 收集的是**工作区源码**（含本轮修复）。本轮修复尚未提交/重建镜像，故 §4 的 admin 转绿是**工作区源码口径**，非运行镜像口径。
- [x] `standard` 深度不要求 58 特性逐文件行级穿透；D4 采用「声明 + 抽样 + 防回归 + 全树扫描守卫」。
- [x] 三轮定义：R1 = 基线发现（载体未校准）；R2 = 载体校准后（完整 node）；R3 = 修复后稳定性复跑。R1→R2 的 1 项计数差为载体校准，不作产品回归解读。

---

## 2. D1–D3 逐特性状态表（58 行，全量重扫）

> 列：五件套 `OK` = 存在且非空；勾选 = 已勾/总数。数据源 `/tmp/qa-d1d3-20261116-RERUN.log`。

| ID | 特性 | spec | plan | tasks | quickstart | 门禁 | tasks勾选 | 门禁勾选 | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| 001 | gatekeeper-governance | OK | OK | OK | OK | OK | 32/32 | 18/18 | 通过 |
| 002 | session-versioning | OK | OK | OK | OK | OK | 22/22 | 16/16 | 通过 |
| 003 | document-ingestion-delivery | OK | OK | OK | OK | OK | 35/35 | 0/20 | 保留（门禁未审） |
| 004 | skillhub-lifecycle | OK | OK | OK | OK | OK | 41/41 | 0/18 | 保留（门禁未审） |
| 005 | knowledge-rag-research | OK | OK | OK | OK | OK | 32/32 | 0/17 | 保留（门禁未审） |
| 006 | position-rbac-admin | OK | OK | OK | OK | OK | 33/33 | 0/17 | 保留（门禁未审） |
| 007 | llm-gateway-resilience | OK | OK | OK | OK | OK | 25/25 | 15/15 | 通过 |
| 008 | ops-dashboard | OK | OK | OK | OK | OK | 27/27 | 15/15 | 通过 |
| 009 | hooks-interception | OK | OK | OK | OK | OK | 19/19 | 16/16 | 通过 |
| 010 | dag-orchestration-engine | OK | OK | OK | OK | OK | 22/22 | 16/16 | 通过 |
| 011 | dream-cycle-self-evolution | OK | OK | OK | OK | OK | 19/19 | 16/16 | 通过 |
| 012 | a2a-agent-gateway | OK | OK | OK | OK | OK | 12/12 | 15/15 | 通过 |
| 013 | multi-im-entry | OK | OK | OK | OK | OK | 12/12 | 15/15 | 通过 |
| 014 | business-semantic-index | OK | OK | OK | OK | OK | 13/13 | 15/15 | 通过 |
| 015 | knowledge-graph-layer | OK | OK | OK | OK | OK | 12/12 | 15/15 | 通过 |
| 016 | skill-market-hardening | OK | OK | OK | OK | OK | 18/18 | 15/15 | 通过 |
| 017 | three-scope-memory | OK | OK | OK | OK | OK | 41/46 | 四态表无 checkbox | 保留 |
| 018 | capability-asset-registration | OK | OK | OK | OK | OK | 14/14 | 15/15 | 通过 |
| 019 | harness-elastic-config | OK | OK | OK | OK | OK | 15/15 | 15/15 | 通过 |
| 020 | platform-multi-tenancy | OK | OK | OK | OK | OK | 62/62 | 28/28 | 通过 |
| 021 | unified-context-address | OK | OK | OK | OK | OK | 10/10 | 15/15 | 通过 |
| 022 | security-hardening | OK | OK | OK | OK | OK | 58/58 | 18/18 | 通过 |
| 023 | observability-resilience | OK | OK | OK | OK | OK | 126/126 | 18/18 | 通过 |
| 024 | deployment-hardening | OK | OK | OK | OK | OK | 112/119 | 17/17 | 保留（7 环境项） |
| 025 | api-contract-hardening | OK | OK | OK | OK | OK | 52/52 | 25/25 | 通过 |
| 026 | performance-scalability | OK | OK | OK | OK | OK | 57/57 | 18/18 | 通过 |
| 027 | mongo-to-panweidb-migration | OK | OK | OK | OK | OK | 75/75 | 35/35 | 通过 |
| 028 | user-web-trajectory-tab | OK | OK | OK | OK | OK | 10/10 | 18/18 | 通过 |
| 029 | user-web-sso-receiver | OK | OK | OK | OK | OK | 20/20 | 18/18 | 通过 |
| 030 | ontology-data-permission | OK | OK | OK | OK | OK | 29/29 | 21/21 | 通过 |
| 031 | model-provider-discover | OK | OK | OK | OK | OK | 20/20 | 17/17 | 通过 |
| 032 | eval-gate | OK | OK | OK | OK | OK | 22/22 | 15/15 | 通过 |
| 033 | canary-rollout | OK | OK | OK | OK | OK | 22/22 | 15/15 | 通过 |
| 034 | credential-encryption | OK | OK | OK | OK | OK | 37/37 | 15/15 | 通过 |
| 035 | cost-attribution | OK | OK | OK | OK | OK | 35/35 | 15/15 | 通过 |
| 036 | trust-rating | OK | OK | OK | OK | OK | 29/29 | 16/16 | 通过 |
| 037 | unified-portal | OK | OK | OK | OK | OK | 31/31 | 15/15 | 通过 |
| 038 | egress-sandbox | OK | OK | OK | OK | OK | 34/34 | 15/15 | 通过 |
| 039 | visual-orchestration | OK | OK | OK | OK | OK | 33/33 | 16/16 | 通过 |
| 040 | model-tier-routing | OK | OK | OK | OK | OK | 20/20 | 16/16 | 通过 |
| 041 | connector-market | OK | OK | OK | OK | OK | 24/24 | 16/16 | 通过 |
| 042 | three-level-quota | OK | OK | OK | OK | OK | 25/25 | 16/16 | 通过 |
| 043 | session-replay | OK | OK | OK | OK | OK | 21/21 | 16/16 | 通过 |
| 044 | multi-agent-modes | OK | OK | OK | OK | OK | 26/26 | 16/16 | 通过 |
| 045 | asset-center | OK | OK | OK | OK | OK | 15/15 | 19/19 | 通过 |
| 046 | project-dimension | OK | OK | OK | OK | OK | 34/34 | 23/23 | 通过 |
| 047 | quota-discoverability | OK | OK | OK | OK | OK | 30/30 | 19/19 | 通过 |
| 048 | business-line-removal | OK | OK | OK | OK | OK | 13/13 | 16/16 | 通过 |
| 049 | project-members | OK | OK | OK | OK | OK | 23/25 | 19/19 | 保留 |
| 050 | sop-human-handoff | OK | OK | OK | OK | OK | 27/27 | 16/16 | 通过 |
| 051 | digital-employee-profile | OK | OK | OK | OK | OK | 29/30 | 17/17 | 保留（T028 人工） |
| 052 | team-collaboration-mode | OK | OK | OK | OK | OK | 22/22 | 17/17 | 通过 |
| 053 | plaza-template-distribution | OK | OK | OK | OK | OK | 29/29 | 17/17 | 通过 |
| 055 | menu-management | OK | OK | OK | OK | OK | 25/25 | 20/20 | 通过 |
| 056 | unified-approval-kernel | OK | OK | OK | OK | OK | 39/39 | 0/14 | 通过（门禁 reviewer 留白） |
| 057 | pg-compat-capability-list | OK | OK | OK | OK | OK | 24/24 | 0/7 | 通过（门禁 reviewer 留白） |
| 058 | identity-pricing-quota-consistency | OK | OK | OK | OK | OK | 27/27 | 0/7 | 通过（门禁 reviewer 留白） |
| 059 | fail-closed-cross-service | OK | OK | OK | OK | OK | 25/25 | 0/7 | 通过（门禁 reviewer 留白） |

### 2.2 结论（逐条勾）

- [x] **D1** 58/58 门禁文件存在。50 份全勾；003–006 既有回溯未审；017 四态表无 checkbox；056–059 reviewer-owned 留白（文件明示「条目不得预先标 `[x]`」「`/speckit-implement` 不得修改标记」，保持 `[ ]` 是合规状态，非实现缺口）。
- [x] **D2** 58/58 `plan.md` 存在且非空。
- [x] **D3** 54/58 `tasks.md` 100% 勾选；017/024/049/051 余 15 项均为环境/窗口/人工类保留，非懒勾。
- [x] **版本驱动的新增特性均已闭合 SDD 链路**：056–059 五件套齐备，无 quickstart 缺口。
- [ ] 003–006 门禁清单仍为 0 勾（既有回溯，非本轮引入）。
- [ ] 054 资源中心由其它会话在途，磁盘无目录；落地后须重扫计数。

---

## 3. D4 代码落地、跨特性副作用与版本口径

### 3.1 新增 4 特性代码落点抽样（逐条勾）

- [x] **056** `services/chat-api/app/governance/approval_kernel.py`（ApprovalState/Ticket/Outcome 内联定义）、`approval_runtime.py`、`action_receipt_store.py`；测试 `tests/governance/test_approval_kernel.py` 等。tasks T006 声明的独立 `approval_kernel_types.py` 实际内联（见 §3.3 P3）。
- [x] **057** `services/admin-api/app/core/pg_compat.py` + 测试 `tests/test_pg_compat_manifest.py` / `test_pg_compat_runtime_guard.py`（11-13 补齐）；CI 静态扫描 `check_pg_compat_pipeline_stages.py` 已接线。
- [x] **058** `services/chat-api/app/token_usage/dispatcher.py`（`reconcile_token_usage` 内联）、`tests/test_token_usage_dlq.py` / `test_shared_constants_sync.py`；主键扫描 `check_uuid_hex_usage.py` 接入 CI。
- [x] **059** `services/common/fail_open_guard.py`、`check_fail_open_patterns.py`；测试 `test_im_gateway_bindings_fail_closed.py` / `test_fail_open_guard.py` 等。
- [x] 11-12 INDEX 记载的 058/059「tasks 勾选但 10 个测试文件不存在」缺口，本轮复核**已补齐**，46 项用例真实存在。

### 3.2 跨特性租户清除面（本轮 P1 发现，逐条勾）

- [ ] **修前**：`scheduled_jobs` / `scheduled_job_runs`（chat-api 定时任务）带标量 `tenant_id` 并建 `tenant_id` 索引，但① 未纳入 `tenant_purge.TENANT_SCOPED_COLLECTIONS`；② 常量名是 `JOBS`/`RUNS`（非 `*_COLLECTION`），全树扫描守卫正则 `[A-Za-z_]*COLLECTION` 扫不到 → 删除租户后定时任务数据残留，被同 ID 重建租户读到。见 F-1。
- [x] **修后**：两个集合加入 `TENANT_SCOPED_COLLECTIONS`；守卫测试 `literal_only` 登记 + 新增 `test_scheduled_task_collections_are_covered` 显式断言。定向 `test_tenant_purge.py` **31 passed**（原 30）。
- [x] `approval_tickets`（056）/ `token_usage_dlq`（058）已在清除清单（11-13 补）；050–053 七项齐全。
- [x] 历史 P0 修复防回归：`tenant_purge` 仅全部成功才写墓碑（FR-033）、chat-api 仅 active 租户可选（FR-024）、`member_limit` 缺省不更新，均仍有效（11-11 已验，本轮静态复核未回退）。

### 3.3 版本口径（逐条勾）

- [x] 六源 + MCP + 3 OpenAPI 全部 **0.2.8**，与 `git tag v0.2.8` 对齐。
- [x] `[保留]` `services/chat-api/dsh/runtime-host/package.json` = 0.1.0（内部组件独立版本，非发布口径）。
- [ ] **P3 脱节点**：3 个 tasks 勾选但声明的独立文件不存在（功能内联/改名）：056 `approval_kernel_types.py`、056 `test_approval_kernel_concurrency.py`、058 `dispatcher_dlq.py`。功能真实存在但文件结构与 spec 声明不符，属文档口径问题，不改代码（见 F-6）。

---

## 4. D5 测试全绿（orbstack 三轮实测）

### 4.1 A6 三服务全量 pytest（逐轮）

| 轮次 | admin-api | chat-api | document-parser |
|---|---|---|---|
| **R1（基线发现 / 载体未校准）** | 1746 passed / 3 failed / 1 skipped | 3934 passed / 59 failed / 5 skipped | 64 passed / 11 skipped |
| **R2（载体校准：完整 node）** | —（未重跑，见 R3） | 3935 passed / 58 failed / 5 skipped | — |
| **R3（修复后稳定性）** | **1750 passed / 1 skipped / 0 failed** | 3934 passed / 59 failed / 5 skipped | — |

- [x] **admin-api 修复转绿**：R1 的 3 项失败（陈旧测试：`main_id` 旧字段 / ObjectId 24-hex / inviteUrl 3000）已修，R3 全绿（1746→1750 passed，+4 含新增守卫测试）。
- [x] **chat-api 载体校准**：R1→R2 挂完整 linux node_modules 后 1 项 DSH e2e 转绿（59→58 failed），证实载体有效；R3 因 1 项并发时序波动回到 59（见 §4.3）。
- [ ] **chat-api 58 项遗留失败（核心发布阻塞）**：见 §7.2 / §8 F-7。

### 4.2 其他回归集（逐条勾）

- [x] **A4** `deploy/tests`：**331 passed / 17 skipped**（rc=0）。
- [x] **A2** `./mogo --profile dev baseline`：**63 pass / 0 fail**（三轮一致）。
- [x] **A3** 契约工具：path-naming OK、error-codes 0 专属/15 通用、validate 46/63/10 interactions 全 OK。
- [x] **A7** 32-hex：`check_uuid_hex_usage.py --full` rc=0，无新增违规（修复 2 处短 ID 令牌后）。
- [x] **网关** 200/200/200/200/401。

### 4.3 失败归因（不掩盖）

- [x] **chat 58 项遗留**：全部来自 `f172584d`（2026-11-16 14:43「恢复上游生产实现并收敛测试至 58 失败」）。分两类：
  - **测试与合并后实现脱节**（陈旧断言）：`main_id`→`tenant_id` 参数名、方法/属性改名（`replace_missing_binding`/`selected_command_id`/`allows_external_tool`/`get_product_extension`/`assess_existing_installation`/`disable_apt_cleanup` 等）、24-hex→32-hex、locale 文案变化。
  - **DSH Host e2e 装配失败**：8 项 `DshRuntimeError: exited code 1`，即便挂完整 node 载体仍在（测试进程启动真实 DSH Host 的完整装配依赖）；另 `session_not_found` / stream timeout / 并发 500 等真实 e2e 边界。
- [x] **R3 波动项**：`test_concurrent_first_turns_on_never_bound_shared_session_do_not_500`（R2 过/R3 失败），并发时序敏感，非产品回归。
- [x] **R1 admin 3 项 / A7 2 项 / 文档口径**：本轮已修，R3 / 复验全绿。
- [x] **未修改产品代码来「适配」这些遗留测试**：本轮所有改动均为对齐已迁移实现的测试修正 + 真实缺口修复，未为掩盖失败改产品逻辑。

---

## 5. D6 生产接线（orbstack，逐条勾）

- [x] movo compose 栈 9 业务容器全部 healthy（gateway/admin-api/chat-api/document-api/document-worker/dsh-runtime-host/user-web/admin-web + mongo/redis/weaviate 基础设施）。
- [x] 业务镜像 tag `2408c710` = HEAD（镜像 sha256 已核：gateway `daaae00`、admin-api `fcbf0ea`、chat-api `d0b1917`、doc `0e30b70`、dsh `735e89b`）。
- [x] 网关 `/` 200、`/admin/setup` 200、`/admin-api/health` 200、`/admin-api/api/setup/status` 200、`/api/v1/auth/me` 401。
- [x] `./mogo --profile dev baseline` 63/0（非 root / read_only / cap_drop ALL / no-new-privileges / user 10001 全过）。
- [x] `./mogo check`：dev profile 非外部库，无检查项（正常）。
- [ ] `[保留]` 治理守卫 `./mogo drift` / `verify`：11-11 已修为「无运行中 compose 服务时 SKIP + rc=2」，本轮栈在运行但镜像 tag 由 `.env MOGO_VERSION=latest` 声明、运行为 commit tag，裸调会报口径漂移——沿用 11-11「以实际 tag 核对」口径，改由 §5 镜像 sha256 实测覆盖。

---

## 6. D7 文档一致性（逐条勾）

- [x] **特性数口径**：README 中英 / specs/INDEX 均为 58（001–053 + 055–059）；README.md L106「All 54 feature directories」→ 58 已修。INDEX 追加「2026-11-16 复核增补」权威节。
- [x] **勾选率口径**：INDEX 陈旧数字（1681/1696、1682/1709、026 的 56/57）以 11-16 权威节统一更正为 1796/1811（99.17%）、026 57/57；历史时点快照按「文档留档不回改」保留原文。
- [x] **版本口径**：六源 0.2.8 一致；11-11 报告的 0.2.7 为历史存档不动。
- [x] **054 在途口径**：各处「在途/磁盘未落地」与磁盘相符。
- [x] **门禁留白口径**：INDEX 已说明 056–059 保持 `[ ]` 是合规留白，不得代勾。
- [ ] `[保留]` README 中英 L111/177/94/160 及 INDEX L121/127/386 的「026 56/57」为 2026-10-26 历史快照，按规约保留原文；权威口径已在 INDEX 11-16 节更正。

---

## 7. D8 已知保留项与发布阻塞（诚实登记）

### 7.1 环境类 / 维护窗口 / 人工凭据类（15 项，逐条勾）

- [ ] **017**（5 项）：T031 双端真实浏览器 E2E、T042 切换演练 + `--reverse` 对账、T043 049 手工全链路、T045 M4 对账清理、T046 B/C 组
- [ ] **049**（2 项）：T022 全链路手工验证（需 admin 会话 + A/B/C 三账号）、T025 成员变更审计回归确认
- [ ] **024**（7 项）：T081/T085/T086 DR 演练、T106 压测容量、T107 扩容实测、B004 `mogo up` 全链路、B005 备份恢复真实模式
- [ ] **051**（1 项）：T028「真实登录态 + 下拉选中具体员工发起会话」人工目视验收
- [ ] 003–006 门禁清单既有回溯未审

### 7.2 本轮发布阻塞（逐条勾）

- [ ] **F-7 测试层 58 项遗留失败（发布阻塞）**：合并遗留，须清理或由签字人显式接受风险后进入版本发布。PR 评审不受此限。
- [ ] **3 项门禁 reviewer 留白（056–059）+ 017 四态表 + 003–006 未审**：合规状态，发布说明须标注。
- [ ] **R3 并发时序波动 1 项**：`test_concurrent_first_turns_on_never_bound_shared_session_do_not_500`，建议单独排期复现。

---

## 8. 发现的问题清单（逐条可勾，含严重度）

| 编号 | 严重度 | 问题 | 位置 | 状态 |
|---|---|---|---|---|
| **F-1** | **P1** | `scheduled_jobs`/`scheduled_job_runs`（chat-api 定时任务，带 tenant_id 索引）未纳入租户清除清单，且常量名 JOBS/RUNS 逃逸全树扫描守卫 → 删除租户后残留、被同 ID 重建租户读到 | `services/admin-api/app/services/tenant_purge.py`、`tests/test_tenant_purge.py` | **已修复 + 永久守卫**（31 passed） |
| F-2 | P2 | admin 3 项陈旧测试：`main_id` 旧字段 ×2、ObjectId 24-hex vs 32-hex 终态 ×1，与 f172584d 迁移后实现不符 | `services/admin-api/tests/test_token_usage_chat_history.py` | **已修复**（定向 3 passed） |
| F-3 | P2 | inviteUrl 测试硬编码 `localhost:3000`，实现 `user_portal_base_url` 默认 `3100` | `services/admin-api/tests/test_invite_history_pagination.py` | **已修复**（定向 2 passed） |
| F-4 | P3 | A7 扫描 2 处 `uuid4().hex` 短 ID 令牌（recording id / preview attempt）被误判实体主键 | `browser_run_recovery.py`、`chat_file_previews.py` | **已修复**（加 exempt 注释，`--full` rc=0） |
| F-5 | P3 | 文档特性数口径 54→58、勾选率/版本陈旧（README/INDEX） | `README.md`、`specs/INDEX.md` | **已修复**（权威节统一更正） |
| F-6 | P3 | 3 个 tasks 勾选但声明文件不存在（功能内联/改名）：056 `approval_kernel_types.py`、056 `test_approval_kernel_concurrency.py`、058 `dispatcher_dlq.py` | `specs/056/tasks.md`、`specs/058/tasks.md` | **未修**（文档口径，功能已落地；最小改动不扩范围） |
| **F-7** | **发布阻塞** | chat-api 58 项遗留失败（f172584d 合并债务）：测试与实现脱节 + DSH Host e2e 装配失败 | `services/chat-api/tests/`（37 个文件） | **未修**（超出本轮标准审计最小改动边界，须单独工程清理） |
| F-8 | P3 | R3 并发共享会话 e2e 1 项时序波动 | `tests/dsh_runtime/test_shared_binding_rotation.py` | **未修**（偶发，单独排期） |

---

## 9. 修复记录与复验证据

| 修复 | 文件 | 复验证据 |
|---|---|---|
| F-1 补 2 集合 + 永久守卫 | `tenant_purge.py`、`test_tenant_purge.py` | 定向 `test_tenant_purge.py` 31 passed（含新增 `test_scheduled_task_collections_are_covered`）；R3 admin 全量 1750 passed |
| F-2 main_id→tenant_id / 32-hex | `test_token_usage_chat_history.py` | 定向 3 passed；R3 admin 全量转绿 |
| F-3 inviteUrl 3100 | `test_invite_history_pagination.py` | 定向 2 passed |
| F-4 2 处 exempt | 2 个 chat 源码文件 | `check_uuid_hex_usage.py --full` rc=0；py_compile OK |
| F-5 文档口径 | `README.md`、`specs/INDEX.md` | INDEX 11-16 权威节；全量重扫 58 特性 / 1796/1811 |

- [x] 全部修复均为**本地最小改动**，集中在本轮发现的 8 个文件；**未提交、未重建镜像**（工作区改动，待 reviewer 确认后按发布流程收口）。
- [x] 未触碰其它会话在途文件；开工基线（15:10 `git status`）仅 1 个文件 `repository.py` 改动，其后被并行会话提交为 HEAD `2408c710`，本轮未覆盖它。
- [x] 修复未引入回归：admin R1→R3 失败 3→0，chat 失败集合与本轮修复文件零交集（§4.3）。

---

## 10. 发布就绪结论（逐条勾）

- [x] 58 特性 spec/plan/tasks/quickstart/门禁五件套 **58/58** 齐备
- [x] 54/58 `tasks.md` 100% 勾选；15 项未勾均为环境/窗口/凭据类，诚实留空
- [x] 版本口径六源 + OpenAPI + tag = 0.2.8 一致
- [x] orbstack 生产接线全绿（9 容器 healthy、镜像 tag = HEAD、网关 200/200/200/200/401、基线 63/0）
- [x] 本轮 5 类已修复问题均附复验证据，未引入回归
- [x] D4 跨服务租户清除 P1 缺口已闭合 + 永久守卫
- [ ] **测试层未达全绿**：chat-api 58 项合并遗留失败（F-7）+ 1 项时序波动（F-8）
- [ ] F-6 文档脱节点、15 项环境保留、门禁留白须在发布说明标注

**结论**：在 `standard` 深度下，**PR 评审可进入**——文档层、代码落点、治理资产、生产接线（orbstack）均达标，本轮 P1 租户清除缺口已闭合。**但版本发布的测试层门槛未通过**：chat-api 58 项合并遗留失败须清理或经签字人显式接受风险。11-11「全流程已就绪可发布」的宣称在本轮 orbstack 全量回归下**不再成立**（彼时 0 失败，合并后 58 失败）。

---

## 11. 本轮未修 / 需用户决定

| 项 | 为什么没修 | 建议动作 |
|---|---|---|
| **F-7 chat 58 项遗留失败** | f172584d 合并债务，涉及 37 个测试文件的语义对齐（main_id→tenant_id、方法/属性改名、DSH Host e2e 装配），远超 QA 标准审计的最小改动边界；强行改会污染合并会话的实现决策 | 单独工程清理；或由签字人显式接受风险后发版 |
| **F-6 3 个声明文件不存在** | 功能已内联/改名落地，仅文档结构与 tasks 声明不符；改代码会引入无意义拆文件 | 后续文档整理会话统一更正 tasks 声明 |
| **F-8 并发时序波动** | 偶发（R2 过/R3 失败），非稳定缺陷 | 单独排期复现与加固 |
| **15 项环境/窗口/凭据保留** | 需真实环境演练、远端集群、真实浏览器、A/B/C 账号凭据 | 见 §7.1；发布说明标注 |
| **本轮 8 个文件的改动** | 工作区未提交，按规约需 reviewer 确认 | 确认后按发布流程提交 + 决定是否重建 orbstack 镜像使修复进入运行态 |

---

*审计数据落点：`/tmp/qa-orb-20261116/`（R1/R2/R3 全量 pytest + A2/A3/A4 原始输出）、`/tmp/qa-d1d3-20261116-RERUN.log`（58 特性重扫）、`/tmp/dsh-runtime-linux/`（DSH node 载体导出）。*
