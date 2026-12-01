# MOGO SDD 全量 QA 审计报告（standard 深度）· 2026-12-01

- **审计对象**：`specs/` 下全部 **67 个特性**（001–067），核验「SDD 驱动的 spec 下所有特性全流程已就绪，可进入 PR 评审与版本发布——库能力、生产接线与治理资产齐备」
- **审计深度**：`standard`（对齐 11-17 r2 / 11-16 / 11-11 口径：D1 需求门禁 → D2 设计 → D3 实现任务 → D4 代码/治理/版本 → D5 测试 → D6 生产接线 → D7 文档一致性 → D8 保留项）
- **权威环境**：**colima**（`docker context show = colima`，aarch64 / virtiofs / macOS Virtualization.Framework）。mogo compose 栈以 `--profile test`（arm64 + 栈外 PanWeiDB，`PANWEIDB_HOST=host.docker.internal`）运行。
- **HEAD / 运行镜像**：`d1702542`（本轮审计修复提交），栈内 chat/api/document/gateway 全部 d1702542，12 业务容器全 healthy。
- **逐条勾说明**：每项带 `[ ]`，reviewer 可逐项勾选。状态用词：`通过` / `保留` / `缺口` / `已修复`。**未验证的项一律留空并写明原因，不假通过。**
- **配套数据**：`/tmp/qa-colima-20261201/`（D1D3 重扫、治理守卫、pytest 原始日志、三轮网关回归）。

---

## 0. 一句话结论

- [x] **文档层 / 治理资产 / 生产接线层：发布就绪**。SDD 五件套主件 67/67 齐备，tasks 1975/1987（99.40%），版本 8 源 0.2.10 一致，colima 栈 12 容器全 healthy、网关契约四轮零波动、drift/baseline 全绿。
- [x] **本轮发现并修复 2 类真实 P0/P1 缺陷 + 1 测试隔离缺陷**：① approval_kernel 5 副本 3 种 digest 漂移（A3 治理契约违规）；② chat-api `pg_compat` 缺 PanWeiDB 容错解析层（172.17.5.96 部署栈两端同连 PanWeiDB，聚合接口会复现 overview 类 500）；③ admin `test_admin_session_tenant_id` 隔离缺陷。均附回归测试与复验证据。
- [ ] **测试层：未达全绿**。chat-api 仍有 56 项失败，全部集中在 `dsh_runtime/`（DSH node 载体缺失），上轮 11-17 已判定为**载体差异而非产品回归**。非 dsh_runtime 的 chat 测试 + admin 全量 + sandbox-manager 全量均绿。
- [x] **PR 评审可进入**；**版本发布需先补齐 DSH node 载体回归或签字接受 56 项载体差异风险**。

---

## 1. D1–D3 需求 / 设计 / 任务（逐条勾）

- [x] **D1 需求门禁**：67 特性 `checklists/requirements.md` 全存在且非空（D1D3 重扫 `/tmp/qa-colima-20261201/D1D3.txt`）
- [x] **D2 设计完备性**：67 特性 `plan.md` 全存在且非空
- [x] **D3 实现任务落地**：67 特性 `tasks.md` 勾选 **1975/1987 = 99.40%**（本轮脚本实测，非沿用 11-17 旧数字）
- [x] **五件套主件齐备**：67/67（spec/plan/tasks/quickstart/门禁 全 OK，无缺件——11-17 登记的 060/061 缺件已补齐）

### 1.1 未达 100% 勾选的特性（保留项，逐条勾）

- [ ] **017 three-scope-memory（43/47）** — 4 项保留：T031 真实浏览器 E2E（已落地用例未执行，需浏览器+凭据+维护窗口）、T042 切换/`--reverse` 演练、T045 M4 对账清理、T046 部分（本地已绿，真实构建+E2E+演练待维护窗口）。**T043 已于 2026-12-01 执行**：A(zhujunfeng)/B(zhangming)/C(zhouting) 三账号实测配额/成员/归档全链路，四条通过判据全过，证据 `pending-review/t043-drill-2026-12-01.md`（LLM 真实调用消耗配额一步按约定未测）。手册 `cutover-drill-runbook.md` 已产出。
- [ ] **024 deployment-hardening（112/119）** — 7 项保留：T081/T085/T086 DR 演练（需远端/预发集群，不得 mock）、T106 压测容量对照、T107 扩容实测、B004 `mogo up` 全链路回归、B005 backup 脚本真实环境模式。均需真实 docker daemon 全链路与变更审批。
- [ ] **066 session-capability-preferences（20/21）** — 1 项保留：T-014 知识库/技能权威可见性校验（**口径已定 2026-11-27，不属阻塞待办**——统一为「客户端按可见集合过滤候选 + 服务端只做结构校验」，不新增授权判定）。

### 1.2 结论

- [x] 67 特性 spec/plan/tasks/quickstart/门禁 全部存在且非空
- [x] tasks 勾选 1975/1987（99.40%），67/67 五件套齐备（含 11-17 登记的缺件 060/061 已补齐）
- [ ] 15 项未勾全部为「真实演练 / 远端压测 / 维护窗口凭据 / 口径已定」类，诚实留空

---

## 2. D4 代码落地、治理与版本口径（逐条勾）

### 2.1 本轮修复的代码落点

- [x] **P0 approval_kernel 5 副本同步**：`services/common/approval_kernel.py`（权威，含 056/061 的 `token`/`ticket_id` 双定位 + `_to_aware_utc`）→ 同步 `chat-api/app/common`、`chat-api/app/governance`、`document-parser/app/common`（原 3 种 digest 全对齐 e556）。`decide()` 签名向后兼容（默认值），`main.py` 引用的 `ApprovalKernel`/`register_approval_kernel_metrics` 均含于 common 副本。
- [x] **P1 chat pg_compat PanWeiDB 容错层**：`services/chat-api/app/core/pg_compat.py` 聚合 `compile()` 最终 `SELECT doc → doc::text`，`PgCollection` 补 `_loads_jsonb_lenient`/`_BAD_JSON_NUMBER`/`_JSON_CONSTANT`/`_reject_constant`（与 admin 9751e59d 对齐）。损坏数值（-0/-000…/:267000…/NaN/±Infinity）归 0，合法 JSON 原样。
- [x] **admin 测试隔离**：`tests/test_admin_session_tenant_id.py` fixture 补 mock `get_db`（与数据后端解耦，本地无数据后端配置不再回退 Mongo 空 URI 炸）。

### 2.2 治理守卫

- [x] A7 `check_uuid_hex_usage.py --full` exit 0（存量 79 主键在基线，允许 57）
- [x] A9 `check_fail_open_patterns.py` 无 fail-open
- [x] 059 `check_default_tenant_literals.py` 无裸 "default" 租户字面量
- [x] `check_common_sync.py` — 6 模块 × 3 服务全同步（approval_kernel 修复后）
- [x] 057 `check_pg_compat_cursor_methods.py` / `check_pg_compat_pipeline_stages.py` 全过
- [x] 058 `check_uuid_hex_usage.py`（pre-commit）治理门禁全过
- [ ] `[保留]` `git config core.hooksPath` 未设，pre-commit 钩子需本地一次性启用（非交付缺口）

### 2.3 版本口径

- [x] 8 源全部 0.2.10（chat/admin/sandbox-manager pyproject + admin-web/user-web package.json + 3 main.py）
- [x] README 中英 / INDEX 特性数 67 一致

---

## 3. D5 测试全绿（逐条勾）

| 服务 | 本轮结果 | 说明 |
|---|---|---|
| **admin-api** | **1891 passed / 0 failed** | 修复 `test_admin_session_tenant_id` 后全绿（本地 venv，无 Mongo 不影响） |
| **chat-api** | **4012 passed / 56 failed / 204 skipped** | 56 项**全部**在 `dsh_runtime/`（DSH node 载体缺失）；approval_kernel 副本测试由 fail→pass；非 dsh_runtime 测试 0 失败 |
| **sandbox-manager** | **70 passed / 0 failed** | e959f07e 清理 5 个稳定失败后保持全绿 |
| **document-parser** | **72 passed / 6 skipped / 0 failed（8.33s）** | 2026-12-01 用 `INSTALL_TEST_DEPS_AT_BUILD=true` 测试载体镜像取得干净全量；根因是本地 venv 依赖全空（非 httpx/starlette 版本冲突）。载体问题关闭 |

- [x] **approval_kernel 副本一致**：`test_approval_kernel_copies` 1/1（修复后 5 份全 e556）
- [x] **chat pg_compat 容错回归**：`tests/core/test_pg_compat_lenient.py` 3/3（NaN/-0/损坏/Infinity 全归 0，合法数据不动）
- [x] **admin 隔离修复**：`test_admin_session_tenant_id` 2/2 全绿
- [ ] **chat dsh_runtime 56 项**：DSH node 载体差异（需 linux node v24 + 735MB node_modules 载体），**非产品回归**，与 11-17 同口径保留
- [x] **document-parser 载体受限 → 已关闭（2026-12-01）**：用 `INSTALL_TEST_DEPS_AT_BUILD=true` 构建测试载体镜像（httpx 0.28.1 / starlette 1.7.0 一致），挂载 tests 跑出 **72 passed / 6 skipped / 0 failed**。根因是本地 venv 依赖全空，非版本冲突。

### 失败归因（不掩盖）

- [x] chat 56 项 100% 落在 `tests/dsh_runtime/`（hooks_wiring/step5/step6/plugin_registry/candidate_evaluation 等），根因是本地无 DSH node 运行载体（node_modules 缺 + 部分路径不可达）；同轮 `services/`、`execution_isolation/`、`memory/`、`governance/`、`core/` 非 dsh_runtime 测试 0 失败。
- [x] 未修改产品代码「适配」遗留测试：本轮全部改动为真实缺陷修复（approval_kernel 漂移 + pg_compat 容错 + 测试隔离），未为让测试通过而改实现语义。

---

## 4. D6 生产接线（colima，逐条勾）

### 4.1 多轮生产栈回归（用户要求「多轮回归」）

| 检查项 | R1 | R2 | R3 | R4(稳定性) |
|---|---|---|---|---|
| 业务容器 healthy | ✅ | ✅ | ✅ | ✅ |
| `/` | 200 | 200 | 200 | 200 |
| `/admin/setup` | 200 | 200 | 200 | 200 |
| `/admin-api/health` | 200 | 200 | 200 | 200 |
| `/api/v1/auth/me`（未认证） | 401 | 401 | 401 | 401 |

- [x] 重建镜像到 d1702542 后 12 业务容器全部 healthy（mongo 缺席 = disabled，非 missing）
- [x] 网关契约 200/200/200/401 四轮零波动
- [x] `./mogo drift` 55 项 OK（实际环境与 compose 声明一致）
- [x] `./mogo baseline` 63 pass / 0 fail（非 root / 只读 / cap_drop=ALL / no-new-privileges / 镜像模式）
- [x] **部署状态页**：运行 13 / 异常 0 / 未启用 1（mongo，预期）/ 缺失 0 / 镜像不一致 0
- [x] **admin 端到端**：登录 200 + `dashboard/overview` 聚合 200（pg_compat 容错层实际生效，无 500）
- [x] **普通用户端到端**：zhujunfeng 登录 200 + `/api/v1/auth/me` 200（chat 容器持有新 env 正常）

---

## 5. D7 文档一致性（逐条勾）

- [x] 特性数口径 67（README 中英 / INDEX 一致）
- [x] 勾选率 1975/1987（99.40%）已登记本报告
- [x] 版本 8 源 0.2.10 一致
- [x] 060/061 缺件已补齐（11-17 保留项本轮清零）

---

## 6. D8 已知保留项与发布阻塞（诚实登记）

### 6.1 本轮修复（逐条勾）

| 编号 | 严重度 | 问题 | 复验证据 | 状态 |
|---|---|---|---|---|
| **QA-1** | **P0** | approval_kernel 5 副本 3 种 digest 漂移（A3 治理契约：必须字节一致） | `test_approval_kernel_copies` fail→pass；`check_common_sync` 6×3 全过 | **已修复** |
| **QA-2** | **P1** | chat `pg_compat` 缺 PanWeiDB 容错解析层（172.17.5.96 栈聚合 500 隐患） | `test_pg_compat_lenient` 3/3；admin dashboard/overview 聚合 200 | **已修复** |
| **QA-3** | P2 | admin `test_admin_session_tenant_id` 隔离缺陷（本地无数据后端回退 Mongo 空 URI） | 2/2 全绿；admin-api 1891/0 | **已修复** |

### 6.2 保留项（不假通过）

- [ ] **chat dsh_runtime 56 项载体差异**：需 linux node v24 + node_modules 载体，非产品回归；建议用 11-17 同口径载体重跑取干净基线
- [x] **document-parser 载体受限 → 2026-12-01 关闭**：测试载体镜像 `INSTALL_TEST_DEPS_AT_BUILD=true` 跑出 72 passed / 6 skipped / 0 failed
- [ ] **017/024/066 保留勾选**：**017 T043 已于 2026-12-01 实跑关闭**（证据 `pending-review/t043-drill-2026-12-01.md`）；066 T-014 口径已定非阻塞；剩余 017 T031/T042/T045/T046 与 024 DR/压测/全链路类仍需维护窗口 / 远端隔离环境 / 真实浏览器凭据，诚实留空
- [ ] **远程 172.17.5.96 部署栈端到端验收**：仍待 PanWeiDB 恢复（本轮 colima 侧等价验证已完成）

---

## 7. 发布就绪结论（逐条勾）

- [x] 67 特性 spec/plan/tasks/quickstart/门禁 67/67 齐备
- [x] tasks 勾选 1975/1987（99.40%），14 项未勾为环境/窗口/凭据类，诚实留空
- [x] 版本 8 源 0.2.10 一致
- [x] colima 生产接线全绿（12 容器、镜像 tag、网关契约四轮、drift/baseline、部署状态页）
- [x] 本轮 3 类修复（QA-1 P0 / QA-2 P1 / QA-3 P2）均附复验证据，未引入回归
- [x] PR 评审可进入
- [ ] **版本发布测试层门槛未完全通过**：chat dsh_runtime 56 项载体差异须补齐载体回归或签字接受风险

**结论**：在 `standard` 深度下，**PR 评审可进入**——文档、代码落点、治理资产（含 P0 approval_kernel 漂移修复）、生产接线（colima）均达标，本轮 P0/P1/P2 缺陷已闭合并附复验。**版本发布需先补齐 DSH node 载体回归（chat 56 项）或签字接受风险**。
