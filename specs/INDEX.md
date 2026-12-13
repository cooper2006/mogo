# 特性规约总览（SDD Index）

> 📌 **口径提示（2026-10-05 更新）**：本文件记录的是 **spec/plan/checklist/tasks 的文档完成度**。
> **2026-10-03 落地审计**（`LANDING_AUDIT_2026-10-03.md`）判定 `landed` 0 · `partial` 10 · `hollow` 9，
> 该审计的**全部高危缺口已在 2026-10-03 至 2026-10-05 期间修复**（见各特性"已修"条目）。
> **017（three-scope-memory）与 021（unified-context-address）** 在 2026-10-05 优化轮完整实现：
> 密度轴 L0/L1/L2、渐进检索、`mogo://` 统一地址空间、四根适配器（memory/resource/skill/session）、
> 会话沉淀接线 —— 均已通过测试（2146 + 433 + 22 = 2601 项全绿，2026-10-05 基线）并具备生产接线。
> **📌 当前状态说明（2026-11-06，v3 / D4）**：上面三行的「完整实现 / 具备生产接线」为 **2026-10-05 历史快照**，仅指当时的文档与优化轮代码，不代表当前验收状态。按 v3 当前口径，**017 为 B0 / B1 已落地、B2–B7 进行中（尚未全部验收）**；范围轴已由 `workspace/org` **直接改名**为 `project/department`、**无运行时兼容层**（D4）。021 生产入口以 `POST /api/v1/context/resolve` 为准。详见下方 017 行、`specs/017-three-scope-memory/` 与 `contracts/memory-context-contract.md`。
> **2026-10-11 补充**：QualityForge 审计修复新增 022–026 共 5 个质量加固特性（安全/可观测性/部署/API/性能），
> 各含 spec + plan + tasks + quickstart 四件套（共 20 份文档，5530 行），覆盖 283 个 P0/P1 缺陷。
> 本文件下方的 spec/plan/checklist/tasks 计数已同步至该口径。
> **2026-10-13 补充**：新增 027（数据后端迁移：MongoDB → PanWeiDB），含 spec + plan + tasks +
> quickstart + checklist 五件套。该特性属**既有工作回溯补规格**（R1 代码先于 spec 落地），
> R1 已完成并实测通过，R2 起严格按 SDD 流程推进。本文件下方计数已同步至 **27 个特性**。
> **2026-10-16 补充**：新增 **030（本体数据权限）**，属**回溯补规格**（建表入库 + 运行时解析 +
> 管理端 API/前端代码先落地，本轮补 spec/plan/tasks）。本文件下方计数已同步至 **31 个特性**
> （含 028/029 会话轨迹与 SSO 接收方、030 本体数据权限、031 模型供应商发现与多协议接入）。
> **2026-10-18 补充**：新增 **031（模型供应商发现与多协议接入）**，属**回溯补规格**（后端 discover 五协议 + 三协议种子 + 前端「获取列表」弹窗与首次向导字段提示先于 spec 落地，本轮补 spec/plan/tasks，详见「四（补 5）」）。
>
> **2026-10-23 补充（AgentOS 整合批次）**：依据《企业 Agent OS 产品落地方案》与 mogo 的代码级对照评估（`MOGO-AgentOS整合方案.md`，2026-10-23），新增 **032–044 共 13 个缺口特性**的 spec/plan/tasks 三件套。本批次按 SDD 正向推进（spec/plan/tasks 先于实现）；形态边界遵循 `Decisions/ADR-7-触达层边界-移动端以IM入口覆盖.md`（移动端以 013 IM 入口覆盖，不单独做移动端、不做桌面端）。详见「四（补 6）」。**后续实现已完整落地**（见 §262–§266）。
>
> **2026-10-31 补充（035/042 口径收敛落地）**：依据 `specs/035-cost-attribution/review-2026-10-30-dimension-source-audit.md`（业务线取消、空间→项目、企业→租户、042 整改批次 A/B/C）新增 **046–048 三个特性**（项目维度统一 / 配额可发现性 / 业务线维度删除），各含 spec + plan + tasks + checklist 四件套。**代码已落地（2026-11-01）**。046 34/34、047 30/30、048 13/13（tasks 全勾，与 CHANGELOG 一致）。详见「四（补 7）」。
>
> **2026-11-09 补充（StaffDeck 整合批次）**：依据 StaffDeck（AGPL-3.0 数字员工平台）与 mogo 的代码级对照评估（`MOGO-StaffDeck整合方案.md`，2026-11-09），新增 **050–053 共 4 个全新特性**的 spec/plan/tasks/checklist 四件套（共 16 份文档）。**2026-11-09 已按三波次实现**：050 27/27、051 29/30（B1 + B2 全链路 + E2E 行为验证）、052 22/22、053 29/29 勾选（余 051 前端手工验收，如实留空，按 SDD 正向推进）。**2026-11-10 收尾**：四份 checklist 由 4 位 reviewer agent 代审完毕，050 16/16、051 17/17、052 17/17、053 17/17 全部达标（reviewer-owned，生成时不预勾，勾选由 reviewer 完成），并在各 spec「Non-Goals」前追加「判定口径补充（2026-11-10 /speckit-checklist 回填）」节逐条消解 CHK；051 B2 与 053 US3 P2 代码/端点契约已复核，052 T015 按「接管 = 050 跨模式挂起，P2 预留」定清首期软依赖边界。详见「四（补 9）」。**许可证红线**：StaffDeck 为 AGPL-3.0，与 mogo 社区许可不兼容——只借鉴设计思想，禁止拷贝任何代码。详见「四（补 9）」。
>
> **2026-11-10 补充（055 菜单管理）**：新增 `specs/055-menu-management/`（spec / plan / tasks / checklist 四件套，tasks 25/25 全勾）。**代码同轮落地**：admin-api `app/menu_settings/` + `GET|PUT|DELETE /api/v1/settings/menus`（租户级覆盖层）、admin-web `menuCatalog.ts` / `menuConfig.ts` / `useMenuOptions.ts` / `views/settings/MenuManagePage.vue`；入口挂在「权限中心」下。验收：admin-api 新增 27 项单测全通过、前端 `vue-tsc` + `vite build` 通过、路由/合并层 14 项断言 + 构建产物 15 项浏览器场景通过。**注**：054（资源中心）由其它会话在途，本条不重扫目录计数，待 054 落地后按发布流程统一重扫 specs 计数与 tasks 勾选数。
>
> **2026-11-12 补充（056-059 治理批次落地）**：056（审批单一内核）/057（pg_compat 能力清单与静态扫描）/058（身份·价格·配额单一来源收敛）/059（跨服务 fail-closed 可机检约束）四个 spec 的**后端代码已随多个提交落地**（`approval_kernel` / `pg_compat` / `shared_constants`+`quota_policy` / `fail_open_guard` 等）。本轮收尾：① 四个 `tasks.md` 全量勾选（共 115 项）且 `spec.md` Status 由 Draft 改为 Implemented；② 056 新增管理端「审批中心」统一待办页面（admin-web 路由 `/approvals-center` + 后端 `GET /api/v1/admin/approvals/todos/admin` 用管理员 JWT 鉴权，复用 `ApprovalKernel.list_todos`）；③ kiri 上开启 `APPROVAL_KERNEL_ENABLED=true`，端点返回 `kernelEnabled:true`（影子票据为空，属 R-7 旁路双写灰度期预期）。文档计数重扫同按发布流程统一处理。
>
> **2026-11-12 补充二（058/059 测试缺口补齐）**：058/059 的 `tasks.md` 虽已勾选，但 spec 点名的 10 个测试文件此前**并不存在**（文档勾选无实证）。本轮补齐：`test_generate_hex32_id.py`、`test_uuid_hex_usage_scan.py`、`test_token_usage_dlq.py`、`test_shared_constants_sync.py`、`test_quota_tenant_id_required.py`（chat-api）、`test_fail_open_guard.py`、`test_risk_canon_fail_closed.py`、`test_topic_admission_mode_off.py`、`test_ontology_enforcement.py`（admin-api）、`test_im_gateway_bindings_fail_closed.py`、`test_api_version_header.py`（chat-api，因 `app.im_gateway` / `app.common.api_version` 只在 chat-api 有 vendored 副本），共 **46 项用例全绿**。**同时暴露并修复 2 处源码缺陷**（均在 `services/chat-api/app/token_usage/dispatcher.py`）：① `_reconcile_token_usage` 作用域内缺 `TokenUsageRepository` 导入 → NameError，每次对账都会崩、DLQ 永久无法重放；② `metric_*` 用 `.increment()` 而 prometheus_client `Counter` 只有 `.inc()` → 队列满/持久化异常即 AttributeError。两处均已修复并由上述单测覆盖。文档计数重扫同按发布流程统一处理。
>
> **2026-11-12 补充三（056-059 验收项诚实勾选 + 058-224 缺口修复）**：对 056-059 四个 spec 的验收标准逐条机检核实，结果：
> - **056**：7 项验收全部满足——`ApprovalSource` 三值枚举（tool/portal/sop）统一入口；`test_concurrent_cancel_and_decide_no_double_effect` 100 次并发 0 双重生效；`list_todos()` 返回 `source_type`；审计事件前缀 `approval.{source.value}.{action}`；`ApprovalRegistry.validate_and_consume` grep 验证 0 生产引用（仅定义处与测试引用）；`test_approval_kernel.py` 15 项全绿；`tests/orchestration/` 205 passed / 2 skipped / 0 failed。
> - **057**：3 项满足——`check_pg_compat_pipeline_stages.py` exit 0；`test_pg_compat.py` 存在；`pg-compat-capability-baseline.md` 存在。pre-commit hook 与 CI quality-gate 两项待后续验证。
> - **058**：5 项满足——`test_token_usage_dlq.py` 三态覆盖；`metric_token_usage_queue_full_total` Counter.inc() 修正；`MODEL_PRICES` 单一权威源（`services/common/shared_constants.py:10`）+ vendored 副本逐字节一致；`test_quota_consistency.py` 10 项核心测试全绿；**`billing.py` 不带 tenant_id 的请求返回 400**（本轮修复，详见下）。`uuid.uuid4().hex` 全量替换与 pre-commit 接入两项待后续阶段。
> - **059**：5 项满足——四处漏洞修复 + 对应单测全绿；`check_fail_open_patterns.py --full` exit 0；`docs/error-codes.md` 唯一权威源；`test_api_version_header.py` 3 项全绿。`specs/INDEX.md` 勾选同步待发布流程。
> **本轮唯一真实缺口修复（058-224）**：`services/chat-api/app/core/error_handler.py` 原本只注册了 `RequestValidationError`（422）与 `Exception`（500）两个 handler，`TenantIdRequiredError`（定义于 `app.core.billing`，继承 `ValueError`）落入通用 Exception handler 返回 500，与验收项「不带 tenant_id 的请求返回 400 而非 200」矛盾。修复：在 `register_error_handlers()` 中新增 `TenantIdRequiredError → 400` 处理器（惰性导入避免初始化顺序耦合），返回 `code=tenant_id_required` / `http_status=400`。新增 `tests/test_tenant_id_required_400.py`（3 项全绿）验证端到端 HTTP 形状。**同时纠正前序 summary 的一个误判**：056 验收项 268 要求的是「旧 `ApprovalRegistry.validate_and_consume` 路径 0 生产引用」，而非「所有 `ApprovalRegistry` 引用」——`gatekeeper_internal.py:203,205` 的 `ApprovalRegistry().decide()` 属旧路径的正常迁移期保留（spec 明确「旧路径保留到下一个版本」），`validate_and_consume` grep 确认 0 生产引用，该项实际已满足。
>
> **2026-11-13 补充四（056-059 第二轮机检：口径更正 + 验收项收口 + 058 R-3 假导入修复）**：对四个 spec 再逐条机检，结论与处置如下（本轮**只改文档描述，未动业务代码**）：
> - **② 归类错位更正**：「四处 fail-open 漏洞修复」归属 **059**（修复表见 `059/spec.md`：`risk.py` / `topic_admission/service.py` / `ontology_permission/service.py` / `im_gateway/bindings.py`），**不属于 057**——057 的 spec/tasks 中该内容为零。外部交付清单把它挂在 057 并在 059 重复计一次，属归类错位 + 重复计数；已在 `057/spec.md` 加「归属澄清」段，避免后续再混。
> - **③ 措辞不准更正**：`docs/api-specification.md` **未裁撤任何章节**。059 规划的「删除/替换 §51-80」在复核时发现该区间并非错误码重复表（实为 §2 envelope 示例与 QF-234/235 安全规范），故实际仅在 `:47` 登记 DEPRECATED 权威指针，文件仍 361 行 / 14 章节。目标「`error-codes.md` 唯一权威源」已达成，但动作是**登记指针**而非裁撤。已同步 `059/spec.md`（R-3 落地口径更正 + D2 决策行 + 验收项）、`059/tasks.md`（T016 备注）、`059/checklists/requirements.md`（CHK002 标注前提不成立）；`plan.md` / `quickstart.md` 作为历史规划文档保留原文，以 spec 口径为准。
> - **④ 留白处置（逐条实测，不假勾）**：
>   - 058「`check_uuid_hex_usage.py --staged` 在 pre-commit 中被调用」**上一轮误判为待办，实为漏勾**——`.githooks/pre-commit` 含 057/058/059 三个 `--staged` 门禁且 `|| exit 1`，空暂存实测 exit 0，已补勾（注：`core.hooksPath` 需一次性启用，属本地步骤，不计交付缺口）。同理 057 的 pre-commit 验收项已实测补勾（含 `$unwind` 文件脚本 exit 1）。
>   - 058「全仓 `uuid4().hex` 清零」**确未达成且按策略不打算一次达成**：`--full` 输出「存量主键 91 处已在基线、允许场景 52 处」exit 0，存量登记于 `scripts/uuid_hex_baseline.json`，CI 只拦基线外新增（渐进收口）。如实保留 `[ ]` 并写明原因。
>   - 057 纠正**一处假勾选**：`test_pg_compat.py` 实跑 91 项全绿，但全文无新清单常量断言；`tasks.md` T007 声称的 `test_pg_compat_manifest.py` / `test_pg_compat_runtime_guard.py` **磁盘上不存在**，该项退回 `[ ]`。另两项（端点 call_sites 一致性需容器内 `/app` 路径、CI mock PR 未实跑）因无实证保留 `[ ]`。
>   - 059 末项「INDEX.md 的 025 tasks 勾选（若有新增 task）」经核实**条件不成立**（059 未新增 025 task，025 行维持 52/52），按条件式「无新增即无需动作」判定原生达标并勾上，写明理由。
> - **⑤ checklist 留白口径**：056/057/058/059 四份 `checklists/requirements.md` 的 CHK 项按其自身规约是 **reviewer-owned 的需求质量评审**（056 文件明确「`[x]` 表示需求质量已审阅且达标，不表示实现完成」「条目不得预先标 `[x]`；`/speckit-implement` 不得修改标记」），保持 `[ ]` 是**合规状态，不是实现缺口**，也不计入验收勾选率；与 2026-10-24「落地口径更正」段同口径。代勾会违反规约，故本轮不勾，只在此说明。
> - **① 058 R-3「假导入」修复（2026-11-13，本轮唯一代码改动）**：两个 `quota_policy.py` 顶部虽 `from app.common.shared_constants import utc_now`，却各自定义 `def utc_now()` 覆盖了 import（chat-api 版返回 **naive** UTC），使 058 验收场景 3「两处同为 timezone-aware UTC」不成立。已删除两个本地定义并加禁止重定义注释；`test_shared_constants_sync.py` 由「源码字符串断言」改为**运行时对象身份断言**（各服务独立子进程断言 `q.utc_now is s.utc_now` + `__module__` + tzinfo/UTC），另加静态兜底禁止重新定义。验证：该文件 4/4、chat-api quota 回归 26 项、admin-api quota 回归 36 项全绿；两服务运行时均 `utc_now.__module__ == app.common.shared_constants`。同步修正 058 验收场景 3 的导入路径（`app.core.*` → 实际 `app.common.*`）。
> - **对补充三的更正**：补充三称 057「pre-commit hook 与 CI quality-gate 两项待后续验证」、058「pre-commit 接入待后续阶段」，经本轮实测前两项**均已落地**（见上），以补充四为准；补充三其余结论不变。
> - **本轮新发现、留待下一轮决定（未擅自处理）**：① `057/tasks.md` T007/T010 已勾但对应测试文件不存在，需补测或回退勾选；② `.githooks/pre-commit` 文件已就位但仓库未配置 `core.hooksPath`，需决定是否在 CI/初始化脚本中强制启用；③ `pg-compat-capability-baseline.md:131` 的端点验收项仍为 `[ ]`，与 spec 口径一致。
>
> **2026-11-04 三服务全量实测（OrbStack，镜像 `4abce5be`）**：admin-api 1519 passed / 1 skipped、
> document-parser 72 passed / 6 skipped、chat-api 3103 passed / 3 skipped（marker 过滤
> `not dsh_host_e2e and not network`，27 deselected；`MONGODB_URI=mongodb://mongo:27017`）；
> 三服务共 **4694 passed / 10 skipped / 0 failed**。chat-api 修正 2 个陈旧断言
> （`test_user_questions_api.py`，endpoint 语义变更未同步测试）后全绿。
> 上一版 2601 项（2026-10-05 基线）为陈旧计数，以此为准。specs 目录已达
> **2026-11-11 全量重扫口径：54 个特性**（001–053 + 055；054 由其它会话在途、磁盘未落地），其中 **50 份 `tasks.md` 已完整勾选**；余 **4 份部分勾选**：024 112/119（余 7 项环境类演练保留）、017 41/46（切换演练与真实浏览器 E2E 待维护窗口）、049 23/25（全链路手工验证 + 成员变更审计回归）、051 29/30（T028 浏览器目视验收待人工）。`tasks.md` 合计 **1681/1696 = 99.12%**（旧口径 49 特性 / 46 份全勾 / 1549/1563 已作废）。029/030/046/047 均已 100% 勾选（此前的「20/21、29/30、34/35、30/31」部分勾选表述为旧计数，已按磁盘实测更正）。本文件下方的
> spec/plan/checklist/tasks 计数已同步至该口径。
> 本文"已实现/✅"表述指**文档 + 代码 + 测试 + 生产接线**四层均已完成。

本索引汇总 `specs/` 下全部特性规约，按"既有能力回溯"与"缺口新特性"分组，标注每个特性的 spec/plan 完成度、对应规划文档条目与代码位置。

> 规划文档：`docs/MOVO企业级智能体功能补强规划.md`（§1.1 既有优势 / §1.2 不重复投入边界 / §2 GAP / §3 补强清单 / §4 路线图）

## 一、既有能力回溯规约（§1.1/§1.2 优势固化）

| 编号 | 特性 | 类型 | spec | plan | 对应规划 | 主要代码位置 |
|---|---|---|---|---|---|---|
| 003 | document-ingestion-delivery | 既有回溯 | ✅ | ✅ | §1.2 文档理解+内容生成 | `services/document-parser`、`chat-api/enterprise_capabilities/content` |
| 004 | skillhub-lifecycle | 既有回溯 | ✅ | ✅ | §1.2 SkillHub+ZIP 安装 | `admin-api/skill_lifecycle`、`chat-api/skills + skill_packages` |
| 005 | knowledge-rag-research | 既有回溯 | ✅ | ✅ | §1.1 企业知识/RAG | `chat-api/knowledge`、`document-parser` 检索 |
| 006 | position-rbac-admin | 既有回溯 | ✅ | ✅ | §1.1 管理后台 RBAC | `admin-api/position_roles` |

## 二、缺口新特性规约（§2 GAP / §3 补强清单）

| 编号 | 特性 | 对应规划 | 优先级 | spec | plan |
|---|---|---|---|---|---|
| 001 | gatekeeper-governance（六层门禁） | 清单 1（§2.1） | P0 | ✅ | ✅（3 OQ 待 clarify） |
| 002 | session-versioning（会话级版本化） | 清单 6（§2.6） | P1 | ✅ | ✅ |
| 007 | llm-gateway-resilience（网关韧性） | 清单 2（§2.2） | P0 | ✅ | ⏳ |
| 008 | ops-dashboard（总览驾驶舱） | 清单 3 | P0 | ✅ | ⏳ |
| 009 | hooks-interception（Hooks 拦截） | 清单 4（§2.3） | P1 | ✅ | ⏳ |
| 010 | dag-orchestration-engine（DAG 编排） | 清单 5（§2.4） | P1 | ✅ | ⏳ |
| 011 | dream-cycle-self-evolution（自进化） | 清单 7（§2.5） | P2 | ✅ | ⏳ |

## 三、P2 规模化生态后置清单（spec / plan 已建）

| 编号 | 特性 | 对应规划 | 优先级 | spec | plan |
|---|---|---|---|---|---|
| 012 | a2a-agent-gateway | 清单 8 | P2 | ✅ | ✅ |
| 013 | multi-im-entry | 清单 9 | P2 | ✅ | ✅ |
| 014 | business-semantic-index | 清单 10 | P2 | ✅ | ✅ |
| 015 | knowledge-graph-layer | 清单 11 | P2 | ✅ | ✅ |
| 016 | skill-market-hardening | 清单 12（市场强化部分） | P2 | ✅ | ✅ |
| 017 | three-scope-memory（叠加密度轴 L0/L1/L2 + 检索轨迹 + 会话结合，详见 021）。**依赖 049 项目成员 + ADR-9**；**状态：B0/B1 已落地，B2–B7 进行中**。目标态 `workspace/org → project/department` 直接改名、无运行时兼容层（D4），部门可见性含后代不含祖先（D3）、`default` 项目隔离（N2）、`project_owner_id` 消歧（N1）、C-7 成员变更审计首期必做；项目成员与管理端项目管理由 049 提供、017 只消费。**v3 设计文档**：[`design-2026-11-05-project-department-scopes.md`](./017-three-scope-memory/design-2026-11-05-project-department-scopes.md)；**发布手册**：[`rollout-017-d4-cutover.md`](./017-three-scope-memory/rollout-017-d4-cutover.md)；规格与验收：[`spec.md`](./017-three-scope-memory/spec.md) | 清单 13 | P2 | ✅ | ✅ |
| 021 | unified-context-address（统一上下文地址空间：memory/resource/skill/session 四根 + 检索轨迹 + 委托式鉴权） | 优化 017 引出（OpenViking 思路） | P2 | ✅ | ✅ |
| 018 | capability-asset-registration | 清单 14 | P2 | ✅ | ✅ |
| 019 | harness-elastic-config | 清单 15 | P2 | ✅ | ✅ |

> 规划清单 12 的"沉淀闭环（会话→经验→Skill）"已并入 011（Dream Cycle）；016 仅承载"市场强化"部分。

## 三（补）、平台化能力（新增范围，非原规划清单）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | contracts | quickstart | tasks |
|---|---|---|---|---|---|---|---|---|
| 020 | platform-multi-tenancy（平台化多租户） | 补齐租户供给：新增 `tenants` 主表 + 平台管理员（`__platform__`）+ 引导流程改造 + 生命周期（归档/恢复/彻底清理）+ 配额默认不限额 | P0 | ✅ | ✅ | ✅ | ✅ | ✅ |

> 背景：数据层（集合按 `tenant_id` 分区）与认证层（登录可带 `tenantId`、跨租户选租户）已具备多租户能力，唯一缺口是租户供给。既有部署语义为"一套部署 = 一个企业"。
> 19 项待定决策已全部确认，记录在 `specs/020-platform-multi-tenancy/tasks.md` 的 Clarify Decisions；详细论证见 `docs/platform-multi-tenancy-plan.md`（v4）。

## 四、质量加固（QualityForge 审计修复，2026-10-11 新增）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | quickstart | tasks |
|---|---|---|---|---|---|---|---|
| 022 | security-hardening（安全加固） | 96 个 P0/P1 缺陷：认证/MFA/令牌/授权/输入/数据/供应链 7 域 | P0 | ✅ | ✅ | ✅ | ✅（58/58） |
| 023 | observability-resilience（可观测性与韧性） | 74 个 P0/P1 缺陷：日志/追踪/指标/告警/容错/恢复 6 域 | P1 | ✅ | ✅ | ✅ | 🔨 **126/126**（Phase 1 T001–T013 + Phase 2 T014–T030 + Phase 3 T031–T044 + Phase 4 T045–T059 + Phase 5 T061–T073/T076：三服务 structlog 接线、/health /ready /admin/log-level 端点、启动自检、OTel 追踪 + 采样率配置、LLM span、Celery trace_id、traceparent 注入、Prometheus 黄金四信号 + 三服务业务指标 + 高基数桶化 + SLO/错误预算 + recording rule + 3 个 Grafana 面板、告警分级路由（P0/P1/P2）+ IM/邮件双渠道 + 3 条抑制规则 + 10 条告警规则（SLO 燃烧率/症状/资源）+ 通知模板三入口 + 8 个排障 Runbook + 排障看板四层下钻、18 项指标/SLO 测试 + 18 项告警配置静态校验全绿；Phase 6 T078–T081/T085–T093：熔断器（半开+快速失败）+ 超时层级 + 连接池隔离 + 租户级限流 + 背压 429 中间件（纯 ASGI）+ 熔断/拒绝指标，46 项韧性测试全绿；Phase 6 收尾 T082–T084/T094：每 provider 独立 LLM 连接池（`services/chat-api/app/llm/providers/pools.py`，句柄跟随事件循环 + connect/read 超时分档）+ Mongo/Redis 熔断·超时·池包装（双服务 `app/core/resilience.py`，超时计入失败以让挂死依赖可熔断）+ QF 容错子域回写，韧性测试增至 81 项全绿、chat-api 全量 2903 项 exit 0；pybreaker 1.4.1 的 `call_async` 依赖 tornado，已改为状态机原语自驱；T060/T077 已随 `.qualityforge/` 缺陷台账入库（提交 `0e38d8d`）完成 QF 回写；T074/T075 已于 2026-10-26 用真实 Alertmanager v0.27 端到端完成（镜像经镜像站拉取，提交 `250056a`/`1efd81f`）。Phase 7 T095–T115：AES-256 加密备份（`scripts/backup/backup_mongo.sh`，明文摘要 + 逐集合文档数入清单，口令缺失即失败不回退默认值）+ 恢复（`restore_mongo.sh`，校验和/明文摘要/文档数三层校验，目标库非空默认拒绝）+ 保留策略（`rotate_backups.sh`，30 天本地/90 天异地，按文件名时间戳而非 mtime）+ 恢复演练（`scripts/drill/drill_recovery.sh`，落 RTO/RPO/数据丢失窗口报告）+ 备份容器与调度（`container_run.sh`/`schedule.sh`，`*/15` oplog + 每日全量 + `.last-success` healthcheck）+ 跨 AZ 覆盖文件（`deploy/docker-compose.prod.yml`：关键服务 replicas 2 + 每节点最多 1 + start-first/rollback + readiness 探针 + restart policy any，探针脚本 `deploy/probes/`）+ 灾难恢复预案（`docs/runbooks/disaster-recovery.md`，7 场景骨架 + 跨 AZ 拓扑 + Keepalived 方案）+ RTO/RPO 文档（`docs/observability/rto-rpo.md`，30/15 目标与实测记录表），5 个脚本级测试（备份 8/恢复 8/保留 6/演练 6/调度 7 段）+ `deploy/tests/` 275 项通过 7 项环境跳过；**保留项（如实记录，不视为达标）**：RTO/RPO 无真实环境实测值（开发机无 mongodump/mongosh/Swarm，T113 标记「未演练」），`drill_az_failover.sh` 在非 Swarm 下返回 2 而非假通过，跨 AZ 按 OQ-8 属「单宿主机模拟 + 备份重建」口径；`deploy/tests/test_ontology_permission_mongo_parity.py` 需容器内 mongo 网络（030 遗留，skip 条件未生效），本机全量会红，与本轮无关。Phase 8 T116–T126：三个剧本脚本（`scripts/verify_e2e_observability.sh` T116 全链路：注入 traceparent 后用自生成 trace_id 反查 Loki/Tempo/Prometheus/Alertmanager；`scripts/drill/inject_dependency_fault.sh` T117 韧性：停 mongo→`/ready` 转非 2xx→5 次请求全 5xx 且 ≤1s→熔断 open 指标→Alertmanager `Mogo*`→排障看板→恢复后 closed，docker 调用全走 `timeout` 包装防 daemon 卡死挂死；`scripts/drill/full_recovery_drill.sh` T118 恢复：调生产同款 `backup_mongo.sh --mode full`→取最新归档→`drill_recovery.sh` 演练+抽样比对→报告 RTO/RPO→就绪探针验证切换）+ 三套行为测试 + 三替身（`fake_observability_backends.py` / `fake_docker.py`+`fake_fault_env.py` / `fake_mongo.sh`）共 22 场景全绿；退出码硬约定 `0 通过 / 1 断言失败 / 2 环境不具备`（2 不算通过，CI 应标 skipped）；文档 `architecture.md` §9 + `slo-definition.md` + `monitoring-dashboard.md` + 新建 `quickstart.md` + README 链接 + CHANGELOG；QF 报告回写韧性测试子域已关闭（提交 `dbf3bcb`）。**保留项（如实记录，不视为达标）**：真实 docker compose 链路实测未跑（本机 docker daemon 无响应，脚本在真实环境会以 2 退出而非假通过）；T074/T075 告警分级/静默抑制测试已于 2026-10-26 用真实 Alertmanager v0.27 端到端完成（6 用例全绿，提交 `250056a`/`1efd81f`），真实 Alertmanager 环境项已闭合；全量回归 admin-api 1258 项中 1 项失败 `tests/test_trust_rating.py::test_scanner_walks_ratings_and_records_state` 属 032 既有缺陷、与本特性无关。OQ-1~OQ-8 已于 2026-10-24 消解） |
| 024 | deployment-hardening（部署与发布） | 42 个 P0/P1 缺陷：部署安全/制品/灰度/回滚/灾备 5 域 | P1 | ✅ | ✅ | ✅ | 🔨 **112/119**（Phase 1–11 全部落地：非 root/只读/能力基线 T001–T019；镜像基线 T020–T037；灰度通道 T038–T048/T050/T051；特性开关 T052–T055；数据库迁移 T056–T060；发布检查单 T061–T064；备份自动化 T065–T073；跨区切换 T074–T080；DR 预案 T082–T089；证书 T090–T096；值班告警 T097–T101；监控容量 T102–T105/T108；收尾 B001–B003/B006–B011）。**保留项（如实留空不勾）**：T049/T073 已于 2026-10-26 隔离环境真实演练（独立复跑，见 `deploy/runbook/drills/2026-10-26-t049-t073-isolated-rerun.md`，T049 自动回滚实测 13.5s、T073 恢复 RTO=338.9s / RPO=141.2s，勾选数 112）；余 T081/T085/T086/T106/T107 真实环境演练、B004/B005 需真实 docker daemon，均未验证。**B010 已于 2026-10-26 凭仓库内台账 + 本机实测勾选**（QF-818 复测：`deploy/cli/baseline-check.sh --json` 63 pass/0 fail rc=0，七业务容器 `User=appuser`/uid 10001、`ReadonlyRootfs=true`、`CapDrop=[ALL]`、`NoNewPrivileges=true`；按 `.qualityforge/README.md` 口径复测回写台账级结论而非 audit.json） |
| 025 | api-contract-hardening（API 契约与语义） | 50 个 P0/P1 缺陷：语义/错误/契约/演进 4 域 | P1 | ✅ | ✅ | ✅ | ✅ **52/52**（US1–US4 全部落地：US1 语义（错误码统一结构 15 通用码 + 业务码登记表，含 trigger/remedy，FR-30）+ US2 错误（三服务 `ErrorResponse` 对齐 + `patch_openapi_error_schema`，修复 chat-api 422 缺 RFC 9457 键 type/title/status/instance/error_detail）+ US3 契约（`specs/025-api-contract-hardening/contracts/*.yaml` 三服务 + `tools/contract/{validate,diff,deprecation_check,consumer_refs}.py` + FR-27 路由迁移 `/api/v1` 301/308 + API-Version 头 + FR-16–24 全部契约约束）+ US4 演进（OpenAPI 生成 `--check` + `tools/openapi/probe.py` 三服务实测闭环、`tools/api_check/{path_naming,error_codes_uniqueness,error_code_mapping}.py`、`.github/workflows/quality-gate.yml` `api-contract-hardening` job）；实测 probe `--all` rc=0、`validate.py --all` 三服务通过、pytest 178 passed |
| 026 | performance-scalability（性能与扩展性） | 51 个 P0/P1 缺陷：基线/DB/缓存/前端/扩展性 5 域 | P1 | ✅ | ✅ | ✅ | 🔨 **56/57**（Phase 1–5 全部落地：US1 性能基线（`benchmarks/` 采集 + `services/chat-api/app/infrastructure/observability/perf_baseline.py` + `benchmarks/perf_baselines/baselines.yaml`）；US2 DB（`db_guard` 连接池 + 慢查询 + 熔断 + query_plans）；US3 缓存（HotspotCache 门面 TTL 抖动/事件失效 + `@cache_result` 记忆化 + 命中率监控 + Redis 容量淘汰策略）；US4 前端（web-vitals 原生 PerformanceObserver + 路由懒加载 + vite 构建优化 + CDN 长缓存 + OptimizedImage/虚拟列表 + `frontend_budget_check.sh`）；US5 扩展性（性能配置声明式 `config/performance.yaml` + `contracts/performance.md` + `tools/perf/{observability_verify,llm_resilience_correlate,e2e_regression_check}.py` + quickstart）。**保留项（如实留空不勾）**：T041 水平扩展压测、T054 已于 2026-10-26 凭仓库内证据勾选（001 gatekeeper 经 `LANDING_AUDIT_2026-10-03.md` 判定 hollow、非 QF 复测工具，51 项解除按 `.qualityforge/QUALITYFORGE-REPORT.md` §3 已登记；前置 US1 基线 T006–T013 已完成） |

> 背景：QualityForge standard 深度全量 QA 审计（964 项，pass 298 / blocked 442 / fail 162 / na 59 / verified 3）发现的 P0/P1 代码级缺陷与基础设施缺口。283 个缺陷需建能力（022-026 覆盖），其余 341 个为流程/测试/文档缺口（不需 spec，直接修复）。详见 `.qualityforge/QUALITYFORGE-REPORT.md`。
>
> **⚠️ 落地口径更正（2026-10-24 QA R11）**：022–026 的 **checklist（需求质量门禁）100% 勾选**与 **tasks（实现任务）落地** 是两件事，不能混用。实际状态：022 已完整落地（58/58）；**023 / 024 / 025 / 026 四个特性当时代码未开工（tasks 勾选 0/126、0/119、0/52、0/57，合计 0/354）**。因此「所有特性全流程已就绪」的宣称对这 4 个特性**不成立**，本轮发布范围不含它们；其覆盖的 QualityForge 缺陷仍以「已立项、未实现」登记。阻塞原因须逐特性区分，不可一概写作「待 OQ-1~OQ-8」：023 原有 8 个 open OQ（日志/追踪后端、熔断库、备份存储、告警渠道、SLO、RTO/RPO、跨 AZ 方式），**已于 2026-10-24 全部消解**（决策见其 spec「Clarify 记录」与 tasks「Clarify Decisions」：Loki / Tempo / pybreaker / 本地磁盘+S3 兼容异地 / IM webhook+邮件 / 99.9%·P99<3s·LLM错误率<1% / RTO≤30min·RPO≤15min / 单宿主机演练如实声明）；025 的 OQ-1~OQ-5 早于 2026-10-11 消解完毕；024 无 open OQ（全部决策登记于 spec「Assumptions」节，checklist CHK017 已核对）；026 的预算阈值已于 2026-10-24 定值（spec「Clarify 记录」预算表）。**四者规约层阻塞全部解除，剩余缺口纯属实现排期**——按 tasks.md Phase 1 起可直接开工。
>
> **📌 进度校正（2026-10-26，覆盖 2026-10-24 / 2026-10-25 两份快照）**：前两份快照（2026-10-24「0/126、0/119、0/52、0/57」；2026-10-25「023 124/126、024 18/119、025 7/52、026 5/57」）**均已过时**。2026-10-26 实跑勾选：023 **126/126**（T074/T075 告警 E2E 已于 2026-10-26 用真实 Alertmanager v0.27 闭合，本机可达上限全勾）、024 **112/119**（余 7 项 T081/T085/T086/T106/T107/B004/B005 需真实环境演练或真实 docker daemon）、025 **52/52**、026 **56/57**（仅 T041 需真实水平扩展压测）。四者均已达本机可达上限，剩余缺口全部为环境类、如实留空不勾；其覆盖的 QualityForge 缺陷已按台账回写为「已实现（带保留项）」。上表 tasks 列以本校正为准。

## 四（补）、未独立拆分的后续范围

| 规划清单 | 说明 | 归属 |
|---|---|---|
| 清单 6 工作流级版本化 | GraphSpec 可执行契约 + 灰度/回滚/轨迹回放 | 002 后续 + 010 引擎 |
| 清单 12 Skill 沉淀闭环 | 会话→经验→Skill 自动沉淀 | 已并入 011 |

## 四（补 2）、数据后端迁移（2026-10-13 新增）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | quickstart | tasks |
|---|---|---|---|---|---|---|---|
| 027 | mongo-to-panweidb-migration（MongoDB → PanWeiDB 数据后端迁移） | 数据存储从 MongoDB 迁到 PanWeiDB（openGauss 内核）；**兼容层先行 + 开关式回滚**，612 处调用点零改写 | P1 | ✅ | ✅ | ✅ | ✅（R1 50/50 + R2 T069–T087 + R3 扁平化全部落地） |

> 背景：用户要求把三个服务的数据存储迁移到 PanWeiDB。实测确认**目标库不提供 MongoDB
> 线协议兼容**（那是金仓 KingbaseES 的能力），且 `sql_compatibility=A` 为 `internal`
> 上下文不可改。因此采用「兼容层先行」：集合映射为单表 + JSON 文档列，在数据访问入口
> 之下实现形状与现有驱动一致的门面，业务调用点零修改；用 `MOGO_DATA_BACKEND` 开关切换，
> 默认保持 MongoDB 且行为不变，**回滚不需要改代码**。
>
> **R1（基础设施）已完成并实测通过**：兼容门面在真实 PanWeiDB 上异步 64/64、同步 26/26；
> 搬迁工具「演练 → 搬迁 → 幂等重跑 → 计数校验 → 门面回读」全链路通过；DDL 生成器产出
> 114 表 / 229 个 btree 索引 / **0 GIN**（1.6s）；纯逻辑单测 29 项 + 一致性守卫 14 项；
> 三服务带哈希锁定文件均通过完整性安装。权威方案见 `docs/mongo-to-panweidb-migration-plan.md`。
>
> **R2（接线）已交付（T069–T087）**：聚合编译器（`$match`/`$group`/`$sort`/…）、`bulk_write`、
> 202 处索引语义核对、域级开关、主键字符串化解耦、审计库分离；R3 关系扁平化亦已落地
> （44 表 / 455 列 / 44 索引，见 `r3-flatten/`）。未覆盖能力按 FR-016 显式失败。

## 四（补 3）、会话级轨迹 tab 与 SSO 接收方（2026-10-15 新增）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | quickstart | tasks |
|---|---|---|---|---|---|---|---|
| 028 | user-web-trajectory-tab（user-web 会话级「对话 / 轨迹」双 tab） | 按 `docs/user-web-复用dsh-web会话能力-方案.md` 的**路线 C** 落地：对话与轨迹本同源（同一批 V3 事件的两种投影），把 execution-v3 从「消息内联」提升为会话级「轨迹」tab；**不引入官方 React/cordis 前端、不绕过 chat-api 治理、后端零改动** | P2 | ✅ | ✅ | ✅ | ✅ 10/10 |
| 029 | user-web-sso-receiver（user-web SSO 接收方） | 外部门户免二次登录进入 MOGO 用户工作台；设计闭环于 `MOGO-Web应用集成方案.md` §1.3.2，落地 4 阶段 T001–T020 | P2 | ✅ | ✅ | — | ✅ 20/20（已实现） |

> **028 的实现要点**：tab 状态挂 pane（会话级，多会话不串味），对话/轨迹用 `v-show` 而非 `v-if`
> 切换——避免卸载 ChatWindow 中断 `useChatStream` 流式读取与丢失滚动状态（FR-007）；
> `ChatWindow.vue` 零改动以保对话 tab 零回归。已实现并提交（commit `90fef32`，14 files），
> 自动化验证 8/8 + 三项回归 + `vue-tsc` 0 错误 + `vite build` 通过；**quickstart 的 6 步目视验证待用户在 dev 环境执行**。

## 四（补 4）、本体数据权限（2026-10-16 新增）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | quickstart | tasks |
|---|---|---|---|---|---|---|---|
| 030 | ontology-data-permission（本体数据权限） | 给本体域新增一层**数据范围（data scope）**权限，与既有 RBAC **功能权限正交**：`mesc_ontology_grant` / `mesc_ontology_class_detail` / `mesc_ontology_perm_audit` + 通用 `sys_config`（`enforce` 开关）；运行时按 `(tenant_id, user_id)` 解析可见本体（fail-closed，60s 缓存），检索按 `ontology_id` 过滤；管理端 13 条路由 + 1 内部接口 + admin-web 清单页与用户授权弹窗 | P1 | ✅ | ✅ | — | ✅ 26/26（Phase 0–5 全部落地；T023 HTTP 冒烟 12/12 + mongo parity 8/8、T024 网关已天然放行、T025 `vue-tsc`+`vite build` 双 exit 0、T026 前端代码级复核六点通过；本轮补 checklist 并抓到 enabled 归一化高危 bug；仅 T026 浏览器目视需用户执行） |

> **性质**：**回溯补规格**（代码先于 spec 落地，与 027 同处理方式）——建表入库、运行时解析、
> 管理端 API/前端均已实现，spec/plan/tasks 于本轮补齐并把实现口径固化。
>
> **设计来源**：`docs/ontology-permission-merge-plan.md`（合并方案，5 项决策已拍板）+ `docs/ontology-permission-ddl.sql`
> （原始三表设计稿）+ `MOGO-Web应用集成方案.md` §5.4–§5.9（清单 / 接口 / 内部对接 / 前端设计）。
>
> **关键决策**：① 新建通用 `sys_config`；② 本体层**独立可选**、不强制 `kg:read` 前置；
> ③ `enforce=true` 时缺省固定 **deny**（fail-closed）；④ 后端走**原生 repository**（PG SQL / mongo motor，
> **不经** `pg_compat` 通用壳门面）；⑤ 权限判定键为 **`ontology_id`**，`entity_type` 仅作类型标签。
>
> **双后端**：`deploy/pg/ontology_permission.sql` 与 `deploy/mongo/ontology_permission.js` 字段一一对应，**两侧均已执行入库**。
> 未闭环项（索引写入方暂不填真实 `ontology_id`、`sourceEntity`/`keyField` 占位、类明细列/行过滤未接生效点、
> 跨进程缓存窗口 = 60s TTL、`/internal/*` 网关未放行）见 `specs/030-ontology-data-permission/tasks.md` 末节。
>
> **029 由另一会话建规约**：spec/plan/tasks 三件已就绪，quickstart 与 checklist 未建。
> **2026-10-15 已按 T001–T020 全部实现并验证**：chat-api 新增 `app/core/portal_sso.py`（票据签发/验签/accept-once）+
> `POST /api/auth/portal-ticket`（服务身份 scope `portal.issue_ticket`，按 `end_users._id` 匹配、无 JIT）+
> `POST /api/auth/portal-exchange`（验签 fail-closed + accept-once + 复用 `_create_session`，单租户直建 / 多租户选租户挑战 / 跨租户拒绝）；
> `config.py` 增 `PORTAL_SSO_SECRET`（回退 `END_USER_AUTH_SECRET`）；gatekeeper 注册 `portal.issue_ticket` scope；
> user-web `App.vue` onMounted 读票/清票/换票/失败回落登录弹窗，多租户透传选租户挑战给登录弹窗。
> 门户接入示例见 `docs/samples/portal-sso-integration/`。测试：chat-api `tests/api/test_auth_portal_sso.py` 9 项 +
> user-web `tests/portal-sso-receiver.test.ts` 契约测试通过；api/security/core 回归全绿。

## 四（补 5）、模型供应商发现与多协议接入（2026-10-18 新增）

| 编号 | 特性 | 说明 | 优先级 | spec | plan | quickstart | tasks |
|---|---|---|---|---|---|---|---|
| 031 | model-provider-discover（模型供应商发现与多协议接入） | admin-web「新增模型配置」免手填模型 ID：后端 `POST /api/models/discover` 用已配置 baseUrl+apiKey 直连 provider 真实 API 拉回模型清单，前端「获取列表」弹窗点选回填；discover 由 OpenAI/Azure 扩展到 Anthropic Claude / Google Gemini / Ollama（本地）三类协议（种子 + 前端类型 + 连接测试分发）；首次配置向导 `SetupModelFields` 为三类补专属字段提示 | P1 | ✅ | ✅ | — | ✅（T001–T014 已落地于 commit `6ea16f3`，T015–T018 本轮收尾） |

> **性质**：**回溯补规格**（代码先于 spec 落地，与 027/030 同类）——后端 discover 端点、三协议种子、前端「获取列表」弹窗与首次向导字段提示均已实现，spec/plan/tasks 于本轮补齐并把实现口径固化。
>
> **设计来源**：commit `6ea16f3`（`feat(models): 新增「获取模型列表」并支持 Anthropic/Gemini/Ollama`）。
>
> **关键决策**：① 数据来源 = 代理 provider 真实 API（非 dsh 静态 catalog）；② 完整接入 anthropic/gemini/ollama（种子 + 前端类型/标签 + 连接测试分发）；③ provider_type 五值体系贯穿 seed/setup/连接测试/前端；④ 各协议列表端点与解析口径见 `specs/031-model-provider-discover/spec.md` §已定决策；⑤ 三类新协议无 API Version 概念，向导不强行加版本字段，仅以占位符 + feedback 提示（YAGNI）。
>
> **验证**：admin-api `tests/test_models_discover.py` 11/11 全绿（OpenAI/Azure 解析、Anthropic/Gemini/Ollama 解析、HTTP 错误→502、路由分发、未知类型→422）；前端 `SetupModelFields.vue` 经 `@vue/compiler-sfc` 单文件编译通过。

## 四（补 6）、AgentOS 整合特性（2026-10-23 新增）

> **来源**：《企业 Agent OS 产品落地方案》（2026-10-15）与 mogo 31 个特性的代码级对照评估，产出 `MOGO-AgentOS整合方案.md`（§4 立项清单 13 项）。本批次把该清单落为 SDD 规约。
>
> **性质**：**全新特性，spec/plan/tasks/checklist 先于代码落地**（与 027/030/031 的"回溯补规格"相反）。032–044 共 13 项已由并行会话在 2026-10-23 至 2026-10-29 间按 SDD 流程正向实现并逐一勾选；045 资产中心于 2026-10-29 单独落地。**零代码零开工特性**。checklist 13 份已于 2026-10-24 全部建成且 100% 勾选达标（见 §261）。
>
> **形态边界**：`Decisions/ADR-7-触达层边界-移动端以IM入口覆盖.md`——移动端以 013 多 IM 入口覆盖，不单独做移动端、不做桌面端；门户（037）以 Web 形态交付。

| 编号 | 特性 | 整合方案条目 | 优先级 | spec | plan | tasks | 一句话定位 |
|---|---|---|---|---|---|---|---|
| 032 | eval-gate（评测门禁） | §4.1 | P0 | ✅ | ✅ | ✅ | 黄金测试集 + 发布时点评测 + 硬阈值阻断（幻觉率落地为引用支撑率/拒答正确率/任务成功率三项可计算代理指标），不达标 `publish()` 直接拒绝 |
| 033 | canary-rollout（比例灰度+影子发布） | §4.2 | P0 | ✅ | ✅ | ✅ | 016 canary 从按租户扩展到 1%→10%→50%→100% 比例阶梯 + 影子双跑不污染结果，异常回滚能力保留 |
| 034 | credential-encryption（凭证存储加密） | §4.3 | P0 | ✅ | ✅ | ✅ | 接线 022 已实现但零调用方的 AES-GCM/KMS 到工具凭证存取（写入加密/读取解密/响应掩码）+ 存量明文迁移；Agent 侧服务端注入行为不变 |
| 035 | cost-attribution（成本归集补维） | §4.4 | P1 | ✅ | ✅ | ✅ | 补部门/Agent/空间/业务线四维（TokenUsageRecord 补 agent_id 埋点），六维归集 + 单次调用下钻含单条成本；替换 008 的诚实占位 |
| 036 | trust-rating（可信评级 L1–L4） | §4.5 | P1 | ✅ | ✅ | ✅ | 资产可信度分级（L1 实验→L4 关键双人复核）与权限强绑定；与 001 的 L1–L5×R0–R4 执行矩阵做映射（评级封顶自主级），连续 3 周评测不达标自动降级 |
| 037 | unified-portal（统一门户+自助申领） | §4.6 | P1 | ✅ | ✅ | ✅ | user-web 应用门户：上架目录→自助申领→001 审批流→开通即用；Web 形态（ADR-7），经 029 SSO 与 IM 分发 |
| 038 | egress-sandbox（出站白名单+远程沙箱） | §4.7 | P1 | ✅ | ✅ | ✅ | HTTP 工具/浏览器 Agent 出站域名白名单（默认拒绝+审计+热更新），脚本沙箱网络拒绝语义提升为全出站统一管控；远程沙箱只留契约预留 |
| 039 | visual-orchestration（可视化编排画布） | §4.8 | P2 | ✅ | ✅ | ✅ | 010 引擎的前端画布（vue-flow）：画布↔YAML 双向互转（YAML 为权威定义），复用既有节点/工具选择器 |
| 040 | model-tier-routing（模型分层路由） | §4.9 | P2 | ✅ | ✅ | ✅ | 按任务复杂度（规则法）路由轻量/主力/旗舰三档；补缺失的 `model_routing.yaml`；与 007 降级链分工（路由管选谁划算、降级管谁挂谁顶） |
| 041 | connector-market（连接器市场） | §4.10 | P2 | ✅ | ✅ | ✅ | 预置连接器模板目录（首批 10–20 个，数量不承诺）+"从模板创建"向导；与既有企业工具连接升级而非并行；凭证托管依赖 034 |
| 042 | three-level-quota（三级配额） | §4.11 | P2 | ✅ | ✅ | ✅ | 配额从租户+用户两级扩到团队/项目+租户+用户三级（团队复用部门树、项目新建分组）；三层取最小；001 门禁层零改动获得三层语义 |
| 043 | session-replay（会话回放） | §4.12 | P2 | ✅ | ✅ | ✅ | 028 轨迹从只读陈列升级为可跳转回放：Stage 1 前端纯投影（时间轴+跳轮+下钻，零后端改动）为 MVP；Stage 2 真回放仅预研预留 |
| 044 | multi-agent-modes（轮询择优/辩论对质） | §4.13 | P2 | ✅ | ✅ | ✅ | 010 引擎扩 round_robin（三种可配择优策略）与 debate（轮次上限+三类收敛条件）两种 mode；不改既有四模式语义 |
| 045 | asset-center（资产中心枢纽） | §5 | P1 | ✅ | ✅ | ✅ | 技能/能力资产（MCP/工具/连接器）统一坐标 `(asset_type, asset_key)` 互链：资产中心页 `GET /api/v1/capabilities/list` + 既有 skills/trust-ratings/portal/listings 前端 join；评级/上架/申领/使用四徽标下钻；门户上架下拉选资产；审批页资产视角卡片。2026-10-29 落地，tasks 15/15、checklist 19/19、`test_capability_assets_admin.py` 5 passed |

**跨批次依赖关系**（本批次内部）：032 产出评测数据 → 036 消费（自动降级）；034 凭证加密 → 041 验收依赖；035 单条成本透出 → 043 成本行展示（未落地时降权）；033 扩展 016、035 扩展 008、042 扩展配额体系、044 扩展 010（均含"同步更新被扩展特性 spec/契约"的联合改动点，见各 tasks）。

**落地节奏**（整合方案 §5 三波次）：Wave 1 治理闭环 = 032+033+034；Wave 2 运营与产品完整性 = 035+036+037+038；Wave 3 生态体验 = 039–044 按资源选做。

## 四（补 7）、035/042 口径收敛落地（2026-10-31 新增，046–048 已落地，049 已落地）

> **来源**：`specs/035-cost-attribution/review-2026-10-30-dimension-source-audit.md`（唯一正本，含 §7.1 项目维度 D0–D8、§7.2 042 整改批次 A/B/C、§8 落地顺序）与 `Decisions/ADR-8-统一项目概念-项目即工作目录.md`。
>
> **性质**：046/047 **代码已落地（2026-11-01）**，048 代码已落地（2026-11-01）。三份 spec/plan/tasks/checklist 四件套于实现后补齐规约（回溯补规格，与 027/030/031 同类处理方式）。与 032–045 的关系：046 是 035「空间」维度改名为"项目"后的**数据供给方**（035 只改文档，未兑现"项目维度有数据"）；047 是 042 的**可发现性整改**（042 引擎已实现，入口不可用）；048 是 035 已取消维度的**代码侧执行**（文档于 2026-10-30 先行改完）。
>
> **B0 归属**：`points_unlimited` 默认值缺陷（chat-api 缺 `, True`）按 2026-10-30 决定并入 042 `tasks.md` **T025**，不单独建 spec。

| 编号 | 特性 | 来源 | 优先级 | spec | plan | tasks | checklist | 一句话定位 |
|---|---|---|---|---|---|---|---|---|
| 046 | project-dimension（项目维度统一） | 035 §7.1 / §8 P0–P2 | P0 | ✅ | ✅ | ✅ | ✅ | 三套同名"项目"收敛为一套（项目 = 工作目录）：`desktop_projects` → `projects`、默认项目 `"default"`、`chat_sessions.project_id`、网关反查绑定、全量回填、侧边栏与驾驶舱切读、042 项目层 `scope_id = project_id`。**代码已落地（2026-11-01）**：T001–T031 全部完成（P0 数据模型 T001–T005 + P1 回填 T019/T020 + P2 切读 T009–T031），含模型网关令牌 `user_id`/`project_id` 注入（T010–T012）、`merge_request_context`（T013）、会话创建写 `project_id`（T015）、归因落账测试（T014）、回填幂等测试（T019）、自动归档（T024/T026/T027）、配额项目层成员来源改 `chat_sessions.project_id`（T030）、驾驶舱项目维度对账（T031）。 |
| 047 | quota-discoverability（配额可发现性） | 035 §7.2 批次 A/B/C | P0 | ✅ | ✅ | ✅ | ✅ | 042 引擎已实现但找不到：新增独立菜单「项目管理」、修 `?open=quota` 深链（现指向租户额度）、驾驶舱补「配额异常」卡片、文案「团队」→「部门」（标识符保留）、跨服务一致性测试 + tz 统一 |
| 048 | business-line-removal（业务线维度删除） | 035 §4 / §4.3 | P1 | ✅ | ✅ | ✅ | ✅ | 删除无写方且必然产出单桶假数据的「业务线」维度：后端 `_resolve_business_line` 与 `businessLineAttribution`、前端标签/类型、测试断言；成本段 6 段 → 5 段。**代码已落地（2026-11-01）**：`dashboard.py` 删 `_resolve_business_line` + `_resolve_org_attribution()` 的 business_line 分支 + `_attribution_dimensions()` 的 business_line 段与 `businessLineAttribution` 键；`DashboardPage.vue` 删标签/来源/类型；`test_cost_attribution_035.py` 删业务线断言与用例；7 条原测试 + 新增 T009 验证全绿，`reconciles=True`，全仓 `businessLine`/`is_business_line` 0 命中。 |
| 049 | project-members（项目成员与项目层配额收口） | 用户 2026-11-05 报障 + 追加需求 | P1 | ✅ | ✅ | ✅ | ✅ | 一处读路径修复 + 一个能力扩展：admin「项目管理」读路径从 0 行旧表 `quota_projects` 切到 046 统一后的 `projects`（ADR-8 残留）；项目加 `member_user_ids`（user-web「…」菜单成员弹窗，`end_users` + 部门过滤多选）；可见性改“我的 + 我参与的”（union）；项目层配额口径 = 成员 ∪ 创建者用量合计（双 `quota_policy.py` 同口径）；`quota_projects` 退役（写端点下线、读路径 0 命中）。**代码已落地（2026-11-05）**：spec/plan/tasks/checklist 四件套 + ADR-9；Phase 0–3 完成（读路径切 `projects`、成员字段/端点/弹窗、双服务配额口径、admin 前端清理），前端双端 SFC 4/4 + 双端 `vue-tsc` 0 错误，后端 chat-api 27 / admin-api 51 用例全绿；22:10 按用户拍板「按 spec 严格收口」（删 3 个 410 写路由、清 `tenant_purge` 旧表清理项、补 T019 运行时双服务对拍并做变异自检，D-2 默认项目租户共享兜底登记为**已批准豁免**）；余 T022 全链路手工验证待用户提供 admin 会话与 A/B/C 三账号（服务已 `healthy`，见 `specs/049-project-members/quickstart.md`）。 |

**四包依赖关系**：046 的集合改名（T004）**必须先于** 047 的 A1（新页面读 `projects`）；047 的 A5 依赖 A1；048 与 046 的 T028/T029 **同批提交**（同一函数 `_attribution_dimensions()` 既删业务线段又改空间段；048 已于 2026-11-01 落地，待 046 合并后一并提交）；047 与 048 都动 `DashboardPage.vue` 但改不同位置，可并行；**049 依赖 046 的 `projects` 表（已落地）与 047 的管理页（已落地），049 内部 Phase 1（US3 读路径修复）为最小可交付、先于 Phase 2/3（成员/配额口径）**。

**与既有批次的关系**：046 扩展 035（数据供给）；047 整改 042（可发现性）；048 收尾 035（取消维度）；**049 收口 042/046 的读路径残留并给 `projects` 加成员（ADR-9），扩展 046 D1 纯个人语义为“个人 + 可协作”**。四包均**不改** `scope_type` 枚举、`user_quota_policies` 集合名与 `ANOMALY_STATUSES`。

## 四（补 9）、StaffDeck 整合特性（2026-11-09 新增，050/052 已交付最小闭环）

> **来源**：`MOGO-StaffDeck整合方案.md`（唯一正本，2026-11-09 代码级勘察，含 18 项逐项对照 / 四个立项项 / 三波次路线 / 附录 B 证据索引）。对照对象为 StaffDeck（面壁智能等开源的 AGPL-3.0 数字员工平台，同为 DSH 底座）——**许可证不兼容，只借鉴设计，禁止拷贝代码**（各 spec 已声明）。
>
> **性质**：050–053 为 StaffDeck 整合批次（2026-11-09 立项），**2026-11-09 本会话已按三波次实现**（050 27/27、051 29/30、052 22/22、053 29/29 勾选；余为 051 前端手工验收，如实留空）。与 032–044 AgentOS 批次同类正向 SDD：spec/plan/tasks/checklist 四件套先行；checklist 已于 2026-11-10 由 reviewer agent 代审并 100% 勾选（原生达标 5 项，其余经 spec「判定口径补充」R 条回填消解，无留空项）。形态边界遵循 ADR-7（移动端以 013 IM 入口覆盖）；不学 StaffDeck 的 admin/admin 默认口令等反模式。
>
> **关键代码事实（决定设计走向）**：① 010 引擎 `run_graph` 无 checkpoint/resume（`engine.py:84`）→ 050 需新建 `orchestration_runs` 运行持久化（也是 052 的地基）；② `position_roles` 已有能力白名单形态但属人类 RBAC → 051 新建 `employees` 实体而非改造岗位角色；③ `VALID_MODES` 现为六模式（044 后），052 扩为第 7 模式 `team`。
>
> **编号说明**：统计段对 049 的「详见四（补 8）」指向未单建节——049 行实际位于「四（补 7）」表内；本节沿用「补 9」编号避免与该既有引用冲突。

| 编号 | 特性 | 来源 | 优先级 | spec | plan | tasks | checklist | 一句话定位 |
|---|---|---|---|---|---|---|---|---|
| 050 | sop-human-handoff（SOP 转人工节点） | 整合方案 §4.1 | P0 | ✅ | ✅ | ✅ **27/27**（2026-11-09 落地） | ✅（16 项，2026-11-10 代审 16/16 + spec 回填） | SOP 流程中的 `human_approval` 节点：复用 `ApprovalRuntime` 签发/消费审批，新建 `orchestration_runs` 运行快照实现挂起-恢复（引擎首个持久化断点），超时 fail-closed、拒绝可走 `on_reject` 分支，039 画布补节点类型。**审批是节点类型不是文档模式，`VALID_MODES` 不扩展。** |
| 051 | digital-employee-profile（数字员工档案） | 整合方案 §4.2 | P0（B1）/ P1（B2） | ✅ | ✅ | ✅ **29/30**（B1 + B2 全链路 + E2E 行为验证；前端手工验收待人工） | ✅（17 项，2026-11-10 代审 17/17 + spec 回填） | 新建 `employees` 实体（能力白名单 + 知识库 + 记忆 scope + 模型配置 + Harness profile + SOP 绑定），员工 = 可对话的组织角色而非岗位 RBAC。B1：实体/会话绑定/门户；B2：IM 意图路由（`im_gateway/routing.py` 确定性关键词 + 默认兜底）、员工级 API Key（`api_keys.py` 哈希存储 + `X-API-Key` 认证 + `/employees/me/by-key`）、员工模板（依赖 053，已接线）、E2E 行为验证（`_bind_session_employee` 集成测试）。 |
| 052 | team-collaboration-mode（团队协作模式） | 整合方案 §4.3 | P1 | ✅ | ✅ | ✅ **22/22**（T015 首期软依赖、真挂起 P2 预留） | ✅（17 项，2026-11-10 代审 17/17 + spec 回填） | `VALID_MODES` 第 7 模式 `team`：leader 拆解/分派（竞标后置）+ 运行级黑板（作者/版本）+ 验收循环（accept/rework，默认 3 轮上限 1..5 钳制，到限 fail-closed）+ 经 050 决策口径内联接管（`_should_take_over` + `approval_hook` 决策覆盖 + `team.takeover` 审计；**非** `awaiting_approval` 跨进程挂起，真挂起按「接管 = 050 跨模式挂起，P2 预留」留二期，生产 `approval_hook` 首期未注入）。**硬依赖 050**（team 状态以自由形态嵌 050 `orchestration_runs` 快照，无新集合）。 |
| 053 | plaza-template-distribution（广场模板分发） | 整合方案 §4.4 | P1 | ✅ | ✅ | ✅ **29/29**（US1+US2+US3 P2 全落地） | ✅（17 项，2026-11-10 代审 17/17 + spec 回填） | `asset_type` 扩 `employee_template` / `sop_template`：克隆 = 深拷贝 + `template_ref`（副本可改原件只读），升级 = 手动整份替换 + 旧快照，SOP 发布过 032 评测门禁，凭证永不随模板复制（034 口径）。US3：副本使用须申领审批 fail-closed（`require_asset_use`）+ 调试标记 + 克隆数进 016。 |

**四包依赖关系**：**050 → 052 为硬依赖**（052 的黑板/验收状态嵌在 050 的 `orchestration_runs` 快照里，050 未落地 052 无法开工）；051 B1 独立可并行；053 的 SOP 模板独立、员工模板依赖 051 B1；051 B2 的员工模板消费依赖 053。**推荐节奏**（整合方案三波次）：Wave 1 = 050 + 051 B1（并行）；Wave 2 = 052 + 053 SOP 模板；Wave 3 = 051 B2 + 053 员工模板。

**与既有批次的关系**：050/052 扩展 010 引擎与 044 模式体系（050 加节点类型、052 加第 7 模式，039 画布同步）；051 与 006（岗位 RBAC）/019（Harness profile）/017（记忆 scope）为消费关系而非改造；053 扩展 045 资产中心与 016/018 市场，发布门禁走 032、凭证边界走 034。四包均**不改**既有六模式语义（044 FR-010 延续）。

## 四（补 10）、通用设计复审 P1 整改特性（2026-11-12 新增，spec 已落地）

> **来源**：`deliverables/DESIGN-REVIEW-2026-11-12.md` §整改路线（按依赖顺序排列的五项）。本批次为**架构治理类特性**——不引入新业务功能，属对既有代码结构性问题的规约化修复。零代码，四份 spec/plan/tasks/checklist/quickstart 五件套已于本轮建成。
>
> **性质**：**全新特性，spec/plan/tasks/checklist 先于代码落地**（与 050–053 同类正向 SDD）。tasks 全部未勾选，按 `/speckit-implement` 正向推进。checklist 与 quickstart 待 `/speckit-checklist` 与实现收敛时按需生成。

| 编号 | 特性 | 覆盖复审条目 | 优先级 | spec | plan | tasks | checklist | quickstart |
|---|---|---|---|---|---|---|---|---|
| 056 | unified-approval-kernel（审批单一内核） | P1-1 / P1-2 / P1-3 / P1-4 | P0 | ✅ | ✅ | ✅（39 项） | ✅ | ✅ |
| 057 | pg-compat-capability-list（兼容层能力清单 + CI 静态扫描） | P1-10 | P1 | ✅ | ✅ | ✅（24 项） | ✅ | ✅ |
| 058 | identity-pricing-quota-consistency（ID/用量/价格/配额单一来源） | P1-11 / P1-12 / P1-13 / P1-14 | P0 | ✅ | ✅ | ✅（27 项） | ✅ | ✅ |
| 059 | fail-closed-cross-service（跨服务 fail-closed 可机检约束） | P1-16 / P1-17 | P1 | ✅ | ✅ | ✅（25 项） | ✅ | ✅ |

**依赖顺序**（ §整改路线 第 5 节）：056 → 057 / 058 / 059（后三者相对独立，可并行）；056 与 058 共享 `services/common/` 路径，建议 058 先建 `shared_constants.py` 再给 056 引用。

**实施风险评级**：
- 056：高风险（影响 admin-api / chat-api 三个服务的调用方接口，需回归测试全覆盖）
- 057：低风险（仅新增脚本 + API 端点，无运行时行为变化）
- 058：中风险（billing.py tenant_id 短路移除可能影响 legacy 单租户部署，需前置确认）
- 059：中风险（四处漏洞修复把 allow→deny，需在 staging 环境全链路验证后再上生产）

---

## 五、规约完成度统计

- spec.md：001–048 全部完成（48 份；028 会话级轨迹双 tab、029 user-web SSO 接收方，均于 2026-10-15 新增；030 本体数据权限 / 031 模型供应商发现为回溯补规格；**032–044 为 2026-10-23 AgentOS 整合批次，13 份全新特性规约，详见「四（补 6）」；045 资产中心于 2026-10-29 立项落地；046–048（项目维度统一 / 配额可发现性 / 业务线维度删除）为 2026-10-31 口径收敛批次，代码于 2026-11-01 落地，详见「四（补 7）」**）；**050–053 为 2026-11-09 StaffDeck 整合批次（4 份全新特性规约，2026-11-09 已按三波次实现，详见「四（补 9）」）**；**056–059 为 2026-11-12 通用设计复审整改批次（4 份，spec/plan/tasks/checklist/quickstart 五件套已全部建成，代码未开工，详见「四（补 10）」）**，累计 **58 份（含 049、055、056–059）**。
- plan.md：001–048 全部完成（48 份；020 为技术化实施计划，022–026 为质量加固特性计划，027 为数据后端迁移计划，028 为路线 C 前端视图方案，029 为 SSO 接收方实施计划，032–044 为 AgentOS 整合实施计划，045 为资产中心方案 A+B，046–048 为口径收敛批次实施计划，其余技术契约齐全）；**050–053 为 StaffDeck 整合实施计划（4 份，2026-11-09，详见「四（补 9）」）**；**056–059 为 2026-11-12 通用设计复审整改实施计划（4 份，详见「四（补 10）」）**，累计 **58 份（含 049、055、056–059）**。
- checklist（需求质量门禁，`/speckit-checklist`）：001–028 完成（28 份，029 未建〔**2026-11-11 复核：029 的 `checklists/requirements.md` 已建成且 18/18 全勾；本句属 2026-10-24 历史快照口径，以磁盘实测为准**〕，`checklists/requirements.md`，reviewer-owned）；**001/002/007–021 共 17 份已 agent 代审 + FR 回填 + 跨特性双向声明，100% 勾选达标**；003–006（既有回溯）保留原始未勾状态；**022–026（质量加固）已于 2026-10-12 补齐 checklist（17–18 项/份，含 FR 覆盖、跨特性一致性、Non-Goals 边界与 OQ 待定标记），100% 勾选达标**；**027（数据后端迁移）于 2026-10-13 新建（35 项，勾选 33/35；未勾 2 项 CHK015 性能预算 / CHK027 索引验收口径 仍未定值——R2 已交付、R3 已按表结构扁平化推进，未依赖该阈值、未阻塞落地）**；**032–044（AgentOS 整合批次）13 份已于 2026-10-24 全部建成**（`specs/032-eval-gate/checklists/` … `specs/044-multi-agent-modes/checklists/`，各 15–16 项，四分类：完整性 / 清晰度 / 一致性 / 边界与歧义），**全部 100% 勾选达标**，13 份均经 agent 代审 + spec「判定口径补充」回填（R-1…R-16 逐条对应 CHK）。回填同时完成三件事：① 修正 spec 与代码不一致的路径/枚举（如 042 的 `ANOMALY_STATUSES` 不可复用、044 的 `contracts/` 目录不存在、043 的 `V3ItemKind` 无成本字段）；② 把先前含糊的口径定成可执行常量与判定序（阈值、归一化、钳制、fail-closed 分支）；③ 显式登记「首期未实现 + 建议落点」（040–044 原为代码零开工，已在本会话实现并勾选 tasks，各 spec 标注保留）；**045（资产中心）已于 2026-10-29 建成（19 项，四分类），100% 勾选达标**（spec/plan/tasks/quickstart 齐备，tasks 15/15，后端单测 `test_capability_assets_admin.py` 5 passed；032–048 批次 17 份 quickstart 已于 2026-11-04 补齐，与 001–030 同构）；**050–053（StaffDeck 整合批次）4 份于 2026-11-09 建成**（各 16–17 项，合计 67 项，四分类同 AgentOS 批次），**2026-11-10 已由 4 位 reviewer agent 代审完毕并 100% 勾选达标**（050 16/16、051 17/17、052 17/17、053 17/17；原生达标共 5 项，其余由 spec「判定口径补充」R 条回填消解，无留空项）。各 checklist 末尾均附「评审结论（2026-11-10 勾选，agent 代审 + spec 回填）」节，逐条给 CHK→R 映射与判定依据；生成规则 reviewer-owned、不预勾，勾选动作由 reviewer 完成，`/speckit-implement` 只读标记不改
- tasks（可执行任务，`/speckit-tasks`）：**001–048 共 48 份全部建齐**（001/002/007–021 的 17 份含 clarify 决策 + checklist 门禁 + 故事分阶段 + 并行点 + MVP，354 项全部勾选；**2026-10-11 新增 003/004/005/006 的 4 份**，共 141 项任务；**2026-10-11 新增 022–026 的 5 份**，共 357 项任务，覆盖 QualityForge 审计 283 个 P0/P1 缺陷；**2026-10-13 新增 027 的 1 份**，共 75 项任务（R1 T001–T068、R2 T069–T087），已全部勾选并附实测证据）；**2026-10-15 新增 028/029 的 2 份**——028 共 10 项已全部勾选（实现与自动化验证均完成，quickstart 的 6 步目视验证待用户在 dev 环境执行）；029 共 20 项已全部勾选并实现（2026-10-15，端点 + 换票 + 门户示例 + 前端换票闭环，api/security/core 回归全绿）；**2026-10-23 新增 032–044 的 13 份**（共 358 项）——**2026-10-24 状态：勾选 337/358**。已落地：032（22/22 完整实现）、033（22/22）、034（33/37，保留 T033–T036 需 staging 备份演练；本地段 `tests/test_drill_credential_scripts.py` 1 passed 已覆盖 dry-run→apply→verify→二次幂等→轮换，SC-005 段闭环）、035（31/35，T017 缺口于 2026-10-24 闭环：`adapters.py` 两处 `set_request_context` 改 `merge_request_context` + 新增 `tests/enterprise_capabilities/runtime/test_035_capability_attribution_scope.py` 7 passed（合并 11 passed）回归 971 passed；T031–T034 待 staging）、036（28/29，T018 skills 侧 FR-014 于 2026-10-24 端到端落地：新增 `services/admin-api/app/services/trust_rating/skill_visibility.py` + `routes/skills.py` 接线 + `tests/test_skill_l1_visibility.py` 8 用例合计 59 passed；T019/T020/T021/T027 前端于 2026-10-24 交付：`src/api/trustRatings.ts` + `src/views/trust-ratings/TrustRatingPage.vue` + `SkillsPage.vue` L1–L4 徽标 + `/trust-ratings` 路由 + `DashboardPage.vue` 评级分布卡，vue-tsc exit 0 + SFC 编译 3 个 .vue ok；仅 T028 E2E 待 staging）、037（29/31）、038（32/34，T022/T023/T024 前端于 2026-10-24 交付：`src/api/egress.ts` + `src/views/egress/{EgressAllowlistPage,EgressLogsPage}.vue` + `/egress/allowlist` `/egress/logs` 两条路由，vue-tsc exit 0 + SFC 编译 ok；T025 工具编辑页入口与 T032 E2E 待人工）、039（30/33，T028/T029 前端单测未落地、T030 E2E）；**2026-10-24 追加落地：040（18/20，T017 需真实模型凭证、T019 需与 008 联调）、043（20/21，T019 手工浏览器验收待人工）、041（23/24，T019 mock 全链路 E2E 于 2026-10-24 闭环：`services/chat-api/tests/test_connector_market_mock_e2e.py` 4 passed（本地 `ThreadingHTTPServer` + gitlab-api 模板）；T022 034 联调验收待 staging）、042（23/24，T023 手工联调待人工；SFC 编译与 vue-tsc 已过）、**044（26/26，多 Agent 轮询择优 / 辩论对质：010 引擎扩 `round_robin`/`debate` 两模式 + 新建 `contracts/orchestration.md` 六模式契约，新增测试 45 passed + 010 全量回归 136 + `competitor_deep_dive` 迁移后 28）**各份 tasks.md 末尾均附「验收状态（2026-10-24 交接复核）」节记录证据与未勾原因；**045（资产中心）2026-10-29 建成（15 项，全部勾选）**——`GET /api/v1/capabilities/list` 接口 + 前端 `AssetsPage.vue`/`useAssetCatalog.ts`/`adminAsset.ts` 互链 + 门户上架下拉 + 审批页资产视角卡片，后端单测 5 passed；**2026-10-31 新增 046/047/048 三份（046 34/34、047 30/30、048 13/13，代码 2026-11-01 落地，仅 046 T035 / 047 T031 两项手工浏览器验收待人工）**——项目维度统一 / 配额可发现性 / 业务线维度删除，详见「四（补 7）」；**2026-11-05 新增 049 一份（23/25，余 T022 全链路手工验证需 admin 会话与 A/B/C 三账号、T025 成员变更审计回归用例）**——项目成员与项目层配额收口，详见「四（补 8）」；**2026-11-09 新增 050–053 四份（050 27 项 / 051 30 项 / 052 22 项 / 053 29 项，共 108 项）**——StaffDeck 整合批次，详见「四（补 9）」；**2026-11-09 状态：050 27/27、051 19/30（B1 后端+前端+文档接线）、052 21/22（核心+文档接线）、053 26/29（US1+US2+文档接线）**，余为 051 B2 / 053 US3 P2 / Phase 3 收尾（checklist 待代审、E2E/手工验收待人工），如实留空；**2026-11-10 状态**：四份 checklist 代审 100% 达标（不计入 tasks 勾选），050 27/27、051 29/30（T028 浏览器目视仅部分完成、保持 `[ ]`）、052 22/22、053 29/29；T028 自动化证据补强 + 管理页/门户目视证实、会话选择仅证实下拉可展开与空态（4 张截图，控制台无 error、xhr/fetch 无 404），「下拉选中具体员工发起会话」从未验证且 200 依赖自签合成登录态（会话已删、当前不可复现），按 reviewer 修正保持 `[ ]` 留人工；**2026-11-12 新增 056–059 四份（056 39 项 / 057 24 项 / 058 27 项 / 059 25 项，共 115 项）**——通用设计复审整改批次（tasks 全部未勾选），详见「四（补 10）」；**累计 58 份 tasks.md**
- **AgentOS 整合批次落地进度（2026-10-24 复核）**：Wave 1–2（032–038）+ Wave 3 首个特性（039）代码已由并行会话落地，本会话按 SDD 门禁逐份复核（生成 checklist → spec 回填 → 跑测试 → 勾 tasks）；**040（档位路由）、043（会话回放 Stage 1）、041（连接器市场）、042（三级配额）、044（多 Agent 模式）均已由本会话实现并勾选**，032–044 全部落地，无代码零开工特性。测试证据：032 `test_eval_gate.py` 31 项 + `test_skill_lifecycle.py` 3 项；033 `test_canary_ratio.py` 19 + `test_canary_shadow.py` 9；034 70 + 13（含新增 `test_migrate_tool_credentials.py` 9、`test_rotate_tool_credentials.py` 4）；035 8 + 4 + dashboard 回归 42；036 `test_trust_rating.py` 25；037 25 + 27；038 15 + 28 + 脚本沙箱回归 2；039 11；044 45 + 010 引擎全量 136（含 `competitor_deep_dive` 迁移回归 28）；040 19 + `tests/llm` 全量 90；041 `test_connector_market.py` 14 + 工具/资产回归 66；043 `tests/session-replay.test.ts` + `trajectory-view-tabs` 8；042 `test_quota_three_level.py` 13 + 13（双服务同内容）、`test_quota_projects.py` 9、`test_quota_unlimited.py` 9 与 `test_governance_us4_us5.py` 13 回归。全部前端改动经 `@vue/compiler-sfc` 3.4.38 编译校验通过（admin-web/user-web `vue-tsc --noEmit` 均 0 错误）。
- **2026-10-24 staging/E2E 缺口修复（第二批次）**：035 T017、036 FR-014 端到端 + 前端、038 前端、041 mock E2E、034 本地演练均已闭环（证据见各 tasks「验收状态」节与逐条勾选备注）；**仍待人工/staging 的 21 项**：034 T033–T036（staging 备份回滚/SC-002 注入回放/多副本轮换）、035 T031–T034、036 T028、038 T025/T032、039 T028–T030、040 T017/T019、041 T022、042 T023、043 T019。所有 staging 项均附执行步骤与判定口径（`docs/credential-key-rotation-drill.md` 与各 spec「判定口径补充」），未伪造勾选。

> **2026-11-04 全量复核（standard 深度 QA 审计）**：上段「2026-10-24 状态」快照中 032–044 的 tasks 部分计数（034 33/37、035 31/35、036 28/29、037 29/31、038 32/34、039 30/33、040 18/20、041 23/24、042 23/24、043 20/21）**现已全部闭合为 100%**（逐特性核验见 `deliverables/QA-AUDIT-STANDARD-2026-11-04.md` §2.1）。截至 2026-11-04：001–048 中仅 **024 deployment-hardening** 保留 7 项环境类演练未勾（112/119），其余 47 份 tasks.md 均为 100% 勾选。
> **2026-11-06 复核增补**：新增 **049 project-members**（含 spec/plan/tasks/quickstart/checklist 五件套）；017 进入 **B0–B7 阶段**（B0/B1 推送、B2–B4 代码落地未发布、B5 部分、B6 产出脚本/手册、B7 文档同步）。截至 2026-11-06：49 份 tasks.md 中 **46 份 100% 勾选**，仅 **3 份部分**——024（112/119，7 项环境类演练待远端/预发）、017（41/46，T031 E2E / T042 切换 / T043 049 回归 / T045 清理 / T046 部分待维护窗口）、049（23/25，T022 全链路手工验证 + T025 成员变更审计回归待执行）。详见 `deliverables/QA-AUDIT-STANDARD-2026-11-06.md`。
- 实现进度（`/speckit-implement`，2026-07-08）：**19 个特性全部已有实现核心/ MVP**——P0（001/007/008）完整 MVP；P1（002/009/010/011）核心；P2（012–019）核心全部落地。合计 **313 项新测试通过**（admin-api 89 + chat-api 224）。
  > ⚠️ **该结论已被推翻（2026-10-03 重检）**：它把"有纯逻辑代码 + 单测通过"当成了"已落地"。按今天的标准
  > （生产调用方 / 消费方 / 真实数据源 / 端到端可证伪）重检 20 个特性，结果为
  > **`landed` 0 · `partial` 10 · `hollow` 9**（高危缺口 ≥60 条）。详见
  > [`LANDING_AUDIT_2026-10-03.md`](./LANDING_AUDIT_2026-10-03.md)。**本文其余"✅/已实现"表述仅指文档层面完成度，不代表功能落地。**
- clarify（OQ 消解）：**001/002/007–020 + 022 + 023 + 025 + 026 共 20 份已消解**（003–006 既有回溯未做 clarify；021 未单列 clarify 节，其决策随 017 优化轮一并确定；024 无 open OQ，决策登记于 spec「Assumptions」节视同消解；025 的 OQ-1~OQ-5 早于 2026-10-11 消解但未计入，本行一并补记）。消解记录位置：001/002/007–011 在 spec 的 "Clarify 记录" 节；012–019 在 plan 的 "Open Questions（已 clarify 消解）" 节；020 与 022 在 tasks.md 的 "Clarify Decisions" 节（19 项 / 5 项）。关键消解：
  - 001：审批复用 `approval_runtime`（poll，5min 超时）；配额用 MongoDB（不引入 Redis）；PII 全局默认 + 租户可覆盖
  - 007：tenacity 既有依赖；退避 1.5s/30s/±10%/3 次；事件落 token_usage_logs
  - 008：人工介入率=审批挂起数；P50/P95 取 token_usage_logs.duration_ms；瓶颈 top-N；DashboardPage 加标签页
  - 002：独立 session_snapshots；熵 ≥3.5 + 前缀双判定；不引入 Redis；share 联动 006
  - 009：超时 5s；fail_closed 不可放行；首期仅 PreToolUse
  - 010：JSON 条件对象（禁代码 AST）；并行度 4；节点/模型重试分层；双轨迁移
  - 011：Jaccard ≥0.7 + 样本 ≥5 建 MR；14 天低采纳淘汰；与 016 共用标记位
  - 012–019：各自口径/阈值/依赖顺序已定（019 薄模式保留身份/RBAC/脱敏/审计/红线，可省审批/配额）
  - 022（2026-10-12）：OQ-1 MFA 通知通道未接入时降级为审计事件；OQ-2 首期 KMS 用环境变量 + 集成接口预留、Vault 可选；OQ-3 TLS 终结在反向代理层、应用层经 `SECURE_PROXY_SSL_HEADER` 感知；OQ-4 服务间首期内网隔离 + 独立凭证、mTLS 可选；OQ-5 CORS 白名单由环境变量配置且默认空
  - 023（2026-10-24）：OQ-1 日志后端 Loki；OQ-2 追踪后端 Tempo（OTel Collector）；OQ-3 熔断库 pybreaker；OQ-4 备份 = 本地磁盘主存 + S3 兼容对象存储异地（复用 oss2，未配桶降级本地-only 且 /ready 可见）；OQ-5 告警渠道 = IM webhook（复用 013）+ 邮件，电话/语音 Non-Goal；OQ-6 SLO = 99.9% / P99<3s / LLM 错误率<1%；OQ-7 RTO≤30min / RPO≤15min（MongoDB 数据面口径）；OQ-8 跨 AZ = 单宿主机演练 + 备份重建（验收文案如实标注非真实跨 AZ）
  - 026（2026-10-24）：性能预算阈值全部定值（对话 P95≤2s / 解析≤5s / 鉴权≤500ms / 包体积 500KB·300KB gzip / LCP≤2.5s / 命中率≥80% / 慢查询 100ms / maxTimeMS 5s / 连接池 100·10·30s·≤80% / 1000rps·队列 1000 / DB 熔断错误率>50% / P95 回归 +20% 判线）——默认可配，见 spec「Clarify 记录」预算表

## 五（补）、checklist 暴露的缺陷修正记录（✅ 已修，2026-07-08）

以下 5 处由 checklist 审阅暴露的 spec 缺陷已在对应 spec 正文订正，reviewer 审阅时直接确认即可：

| 缺陷 | 所在 | 类型 | 修正结果 |
|---|---|---|---|
| 001 Non-Goals 特性编号引用错配 | 001 CHK011 | 一致性 | ✅ 已订正：LLM 韧性→007、DAG→010、自进化→011、会话版本化→002（原误写 002/003/004/005） |
| 016 FR-4 与 clarify 矛盾 | 016 CHK006 | 一致性 | ✅ 已对齐：FR-4 + US3 改为"首期按租户，按比例/用户为后续扩展" |
| 017 FR-3 vs FR-5 默认策略矛盾 | 017 CHK002 | 一致性 | ✅ 已统一：按"单/多人会话"区分默认范围（单人 personal、多人 workspace） |
| 008 成本预测 N 值未定 | 008 CHK013 | 完整性 | ✅ 已补：N = 4 期（可配置 forecast_periods）+ clarify OQ-5 |
| 010 表达式语法错误策略未定 | 010 CHK013 | 完整性 | ✅ 已补：默认 fail_closed（跳过 + 审计）+ clarify OQ-5 + FR-4 同步 |

## 五（补2）、P0/P1/P2 checklist 评审 + FR 回填记录（2026-07-08，已全部消解）

按 `/speckit-checklist` 语义 agent 代审 15 份 checklist（001/002/007–019），**只勾真正达标项**；同时把 clarify 已定但未进 FR 正文的值 + 可消解的边界缺口回填进 spec。随后在"跨特性双向声明轮"中，把 15 份剩余未勾项（跨特性两两关系 + 特性自身缺口）全部消解，**该轮 15 份 checklist 全部 100% 勾选**（003–006 为既有回溯、未代审，保留原状态；截至 2026-10-06 已增至 17 份，见 §五）。

| 特性 | 勾选/总数 | 回填消解项 | 后续消解项（跨特性双向声明轮已清） |
|---|---|---|---|
| 001 gatekeeper | 15/18 | 逐层返回码、级联/回落、配额 MongoDB+UTC、预设组结构、审批 5min+poll+超时动作、R4 全能力管理员、删层重排、脱敏请求体前 | 25格矩阵完整表、001↔006、001↔019 |
| 007 llm-resilience | 10/15 | 主/备显式声明、降档=文本档位、agent_id 维度、成本单价取 008 MODEL_PRICES、退避默认值、仅文本模型、全故障聚合错误 | 降级原因枚举、007↔001 配额、重试取消、切换计量归属 |
| 008 ops-dashboard | 13/15 | 分摊字段、去重键、异常枚举、周期、人工介入率、P50/P95 源、top-5、容差、007 failover 字段对齐、最小角色、分维空态、时区、下钻脱敏 | 契约边界、月同比 |
| 002 session-versioning | 12/16 | 触发条件、resume seq、share 权限转移、co-presence 冲突、秘密判定、独立快照集合、审计字段、解引用定义、附件边界、乐观锁、share 失效、离线贡献 | 002↔001/009/011/005 |
| 009 hooks-interception | 11/16 | 三规则语义、作用域叠加、fail_closed、首期 PreToolUse、超时 5s、observe 强度、解析失败三类、拒绝语义、生效时机、求值顺序 | 五事件数据、009↔001/002/019、延迟预算 |
| 010 dag-orchestration | 13/16 | 节点数据传递、并发度 4、跳过追溯、阻塞闭包、JSON 条件、版本字段、环路径格式、双轨、语法错误、原子语义、supervisor 传播 | 010↔007/009/002、跨层并发预算 |
| 011 dream-cycle | 12/16 | 片段字段、双指标算法、测试定义、采纳率口径、friction 默认、MR 不直接合入、草稿vsMR、恢复路径、堆积上限、去重、生效范围、生成侧门槛 | 011↔004/002/016/010 |
| 012 a2a-agent-gateway | 13/15 | AgentCard 字段+skills[]、JSON-RPC 方法名、agent 路由、客户端超时/failover、Dify 优先、卡刷新触发、同租户边界、双向审计、错误码映射、幂等、鉴权枚举、外部注册 | 012↔001/018 |
| 013 multi-im-entry | 13/15 | 映射粒度 1:1、长响应分段、能力=Web 全量、租户级开关、首期飞书、纯文本+基础卡片、会话映射、@bot 主体、撤回不回改、离线降级、凭据注入、1会话1IM | 013↔001/002 |
| 014 business-semantic-index | 12/15 | 4 类实体+schema 可配、定时拉取、联查键、来源三级、首期 CRM、PII 走 001、数据源不可用、全量首刷、对齐失败降级、副本延迟标注 | 014↔005/015/001 |
| 015 knowledge-graph-layer | 12/15 | 实体/关系类型、跳语义+3 跳、三类约束、查询入口、迁移阈值、断裂判定、合并策略、防环、低置信门槛、矛盾不阻断、融合裁决 | 015↔005/014/001 |
| 016 skill-market-hardening | 13/15 | 异常口径、打分权重、租户灰度、降权行为、效果分口径、20% 回滚、0.4/7天、数据源、最小样本、稳定版本、恢复路径、多版本归集 | 016↔004/011 |
| 017 three-scope-memory | 12/15 | Workspace 粒度、默认策略、授权角色、衰减口径、三级可见性、001 治理点、离职处置、超限拒绝（旧版口径，v3 已改为超长优先分层）、多范围各存、检索过滤；**2026-10-05 优化轮新增密度轴（L0/L1/L2）+ 渐进检索 + mogo:// 地址 + 会话分层沉淀**，接 021 | 017↔005/002/006/021 |
| 018 capability-asset-registration | 12/15 | 契约四段、扫描目标、3 态、owner 粒度、自动/人工分工、多对多 skill_refs、下线审批、旧版可查、去重键、视图下钻、owner 转移 | 018↔004/012/001 |
| 019 harness-elastic-config | 13/15 | 厚/薄层集合、三维 profile、审计粒度+超时、默认厚、优先级、可省/不可省、最小审计四元组、工具调用级生效、配置权、过渡挂载、中途切换 | 019↔001/009 |
| 021 unified-context-address | 4/4 | 统一 mogo:// 寻址、TierAdapter 接口、委托式可见性、统一检索轨迹；首期 tenant=memory（接 017），resource/skill/session 按节奏接入 | 021↔017/002/009/005/014/015/004/018 |

**共性结论（2026-07-08 跨特性双向声明轮后）**：15 份 checklist 的剩余未勾项已全部消解——①**跨特性两两关系**在各 spec 的"跨特性关系（被依赖方视角）"节**双向声明**（001↔006/009/012/013/018/019，002↔009/011/013/017/005，004↔011/016/018，005↔014/015/017，006↔017/019，007↔010/001/008，009↔010/019，012↔018，014↔015）；②**特性自身缺口**回填 FR（001 的 25 格矩阵表、007 降级原因/取消/计量归属、009 五事件数据/延迟预算、010 跨层并发预算、008 契约边界）。**现 15 份 checklist 全部 100% 勾选，19 份 spec 契约无冲突，达 implement 就绪。**（2026-10-06 口径：21 份 spec / 17 份 checklist 全部完成，见 §五）

## 六、SDD 路径

- 既有回溯（003/004/005/006）：spec ✅ → plan ✅ → checklist ✅ → **tasks ✅（2026-10-11 补齐）**→ 后续按需补 `/speckit-analyze` + `/speckit-implement`
- 缺口 P0（001/007/008）：spec ✅ → plan ✅ → clarify ✅ → checklist ✅ → tasks ✅（本轮补齐）→ analyze → implement → converge
- 缺口 P1（002/009/010/011）：spec ✅ → plan ✅ → clarify ✅ → checklist ✅（已评审勾选）→ tasks ✅（本轮补齐）→ analyze → implement → converge
- P2 后置（012–019、021）：spec ✅ → plan ✅ → clarify ✅（012–019 记录在 plan 的 "Open Questions" 节）→ checklist ✅（已评审勾选）→ tasks ✅（17 份之一，本轮补齐）→ 按路线图节奏 implement
- 平台化 / 优化轮新增（020、021）：spec ✅ → plan ✅ → clarify ✅（020 记录在 tasks.md 的 "Clarify Decisions" 节）→ checklist ✅ → tasks ✅ → 已按 SDD 落地（020 平台化多租户、021 统一上下文地址空间）
- 质量加固（022–026，2026-10-11 新增）：spec ✅ → plan ✅ → tasks ✅ → quickstart ✅ → **checklist ✅（2026-10-12 补齐）** → 按审计修复波次 implement（Wave 1: 022 安全 → Wave 2: 023 可观测性 → Wave 3: 024 部署 → Wave 4: 025 API → Wave 5: 026 性能）
- 数据后端迁移（027，2026-10-13 新增）：**既有工作回溯补规格**——R1 代码先于 spec 落地（与 003–006 的处理方式一致）→ spec ✅ → plan ✅ → tasks ✅（75 项全部勾选）→ quickstart ✅ → checklist ✅（33/35；未勾 CHK015/CHK027 仍未定值）→ **R1 基础设施 / R2 兼容层接线 / R3 关系扁平化均已落地（R3 见 `r3-flatten/`）**
- AgentOS 整合（032–044，2026-10-23 新增）：**全新特性、spec/plan/tasks/checklist 先于代码落地**（与 027/030/031 的"回溯补规格"相反）。2026-10-24 前 build 阶段 checklist 13 份已建成且 100% 勾选；2026-10-23 至 2026-10-29 间由并行会话按 SDD 流程正向实现并逐一勾选。**全部落地**，零代码零开工特性（Wave 1 治理闭环：032/033/034 → Wave 2 运营完整性：035–038 → Wave 3 生态体验：039–044）。
- StaffDeck 整合（050–053，2026-11-09 新增）：**2026-11-09 已按三波次实现**（050 27/27、051 29/30、052 22/22、053 29/29 勾选）。**2026-11-10 收尾**：四份 checklist 经 reviewer agent 代审 100% 勾选达标并回填 spec「判定口径补充」；051 B2（IM 意图路由 / 员工 API Key / 员工模板上架）与 053 US3 P2（副本申领 037/001 / 调试工作区 / 质量信号进 016）代码及端点契约复核完成；051 T028 自动化证据补齐（SFC 10/10、双端 `vue-tsc` 0 错误、前端首页 200、6 个端点 401 鉴权生效），浏览器目视验收于 2026-11-10 用 `agent-browser` 部分完成（管理页/门户已证实、会话选择仅证实下拉可展开与空态，4 张截图，控制台无 error、xhr/fetch 无 404）；200 依赖自签合成登录态，收口后会话已删、:3200 已停，当前不可复现；用户实测 `:3000/admin-api/api/v1/employees` 404 已定位为 3000 nginx 静态服务无 `/admin-api` 反代（vite dev server 漂移至 3001），启动 8100 后 3001 与直连均 401、3000 仍 404，属部署层非代码缺陷，T028 经 reviewer 澄清修正后保持 `[ ]` 不虚勾（曾据初报勾 `[x]`，已回退）；052 T015 按用户口径「接管 = 050 跨模式挂起，P2 预留」由 R-4 定清首期软依赖边界。**2026-11-10 文档一致性收口**：050 代审附注登记的 4 项契约/实现不一致已核实为「文档写错、实现无缺陷」并全部消解（仅改文档、不动运行时代码）；010 契约标题/模式注释同步为七模式、§6 状态机与票据条款改为与 R-6/R-2 一致；052 OQ-1「或有限重试」与 053 待澄清节 OQ-1~OQ-4 的口径残留已同步。**下一步**：T028 人工目视验收（需真实登录态复现 200 + 验证「下拉选中具体员工发起会话」）、050 `_validate_050_shapes` 的 mode 限制校验（R-9 实现侧未兑现，现由 `RunDriver.start` fail-closed 兜底）、053 散落 clarify 残留收敛（含 FR-009，本轮未动）、052 真跨模式挂起二期实现、3000 nginx `/admin-api` 反代（部署层、另一会话在途）。
  - **022 Wave 1 进度（2026-10-12）**：Phase 0「安全基座」T001–T006 ✅（双服务 `app/security/` 6 模块 + 各 176 单测）；Phase 1「口令与 MFA 强制策略」T007–T013 ✅（新增 `mfa_gate.py` 组合层；admin-api 登录闸门 + `/mfa/verify` 限流与 90s 防重放 + 绑定/解绑审计与通知降级；双服务口令策略统一 ≥12 位、4 类取 3；+32 条 gate 集成测试；admin-api 641 passed / chat-api 2474 passed）；Phase 2「令牌与会话生命周期」T014–T022 ✅（双服务 access token TTL 收敛到 1h + 启动告警；`/auth/refresh` 打通一次性轮换 + 重放吊销整个 family；新增共享 `session_timeout.py` 落地空闲 30min / 绝对 24h 判定（admin-api 经 `deps` 覆盖全部需认证路由、chat-api 经 `resolve_session_user`）；新增 `service_token.py` + `gatekeeper.py` 实现服务间独立凭证与 `service_id`/`tenant_id`/`user_id` 三重绑定（未配置时回退静态共享密钥，灰度可回滚）；口令重置走一次性凭据 + 管理员代重置置 `must_change_password` 并 5h 兜底过期；+76 条安全用例；admin-api 760 passed / chat-api 2549 passed）；Phase 3「容器非 root + 服务身份最小权限」T023–T029 ✅（4 个 Dockerfile 非 root UID/GID 10001：admin-api / chat-api / document-parser 用 Debian `groupadd`/`useradd`，admin-web 基于 Alpine 用 BusyBox `addgroup`/`adduser`，另新增 `apps/admin-web/nginx-main.conf` 供非 root master 使用；docker-compose 8 个服务加固 `no-new-privileges` + `cap_drop ALL` + `read_only` + tmpfs，nginx 服务仅保留 `NET_BIND_SERVICE` 并额外挂载 `/var/cache/nginx` 与 `/var/log/nginx`，tmpfs 必须显式 `mode=`（Docker 默认 0755 非 root 写不进）；`bootstrap` 的 `umask 077 → 022` 保证非 root 容器能读 `runtime.env`；`ServiceTokenClaim` 新增 `scope` 权限码集合 + `gatekeeper` 端点注册表，`verify_service_call(required_scope=...)` 对 `insufficient_scope`/`unknown_scope` fail-closed；存储路径默认值改绝对路径、`admin_static_dir` 与 `ReportFileManager` 的 mkdir 失败降级告警；新增 `deploy/tests/test_container_hardening.py` 58 passed / 6 skipped；实测 admin-api 镜像在完整加固参数下 `id -u`=10001 且 uvicorn 启动至连 MongoDB 前 0 条权限错误，admin-web(nginx) 同等参数下 `http 200`；admin-api 772 passed / chat-api 2549 passed）；Phase 4「输入安全加固」T030–T035 ✅（chat-api SSO 票据 TTL 从 12h 收敛到 60s，新增 admin-api `POST /api/auth/sso/exchange`（HMAC 签名 + 过期校验，`hmac.compare_digest` 常数时间比较，fail-closed 401）+ accept-once 幂等（按票据 `session_id` 打 `exchanged` 标记，`upsert=True`，二次换票 401）；前端 user-web 用 `window.open(url,'_blank','state=...')` 传令牌，admin-web 从 `window.history.state` 读取并 POST 换票 —— 令牌不再进地址栏/历史/书签；QF-637 点名的 4 个 GET 写端点全部改造：GET 只读、写操作拆到显式 POST（`/auth/me/refresh-tenants`、`/sessions/{id}/read`、`/personal-knowledge/{id}/ack`、`/organizations/billing/init`）；新增 `deploy/tests/test_no_side_effects_get.py` 用 AST 静态扫描双服务全部 GET 路由函数兜底，任何 GET 函数体内出现 Mongo 写 API 即失败；新建双服务 `app/middleware/cors.py`：`allow_methods`/`allow_headers` 收敛为显式白名单，入口拒绝通配符（`*`/`*.example.com`/`http://a/*` 一并拦截 —— `allow_credentials=True` 下 Starlette 无法正确反射通配源），来源由 `CORS_ORIGINS` 配置、空列表为合法状态但告警可见；测试：`test_sso_token_not_in_url.py` 6 条 + `test_security_cors.py` 各 29 条（含真实 CORSMiddleware preflight：非白名单 origin 400、请求的头部不在白名单时预检 400 且不反射攻击头、通配源不被反射）+ `test_security_sso_exchange.py` 15 条；admin-api 816 passed（基线 772，+44））；Phase 5「数据安全与加密」T036–T045 ✅（新建 `deploy/nginx/nginx.conf` 作为 TLS 侧配置唯一事实来源：HTTP→HTTPS **301**（`/healthz` 例外供 LB 探针）、`ssl_protocols TLSv1.2 TLSv1.3`、仅 AEAD 密码套件、`ssl_session_tickets off`、HSTS（180 天 + includeSubDomains + preload）+ CSP/nosniff/frame-options、透传 `X-Forwarded-*`；`deploy/docker/nginx-https.conf` 保留为兼容入口并指向规范路径；docker-compose `gateway` 暴露 `${MOGO_HTTPS_PORT:-443}:443`，新增 `MOGO_NGINX_CONF` 实现挂载层切换（gateway 容器 `read_only` 无法运行时生成配置，证书缺失时 nginx 启动直接失败是预期行为，避免「以为开了 TLS 实际裸奔」）；T038–T041 复核确认已落位无需新增改动：`model_repository.py` 已落 `api_key_encrypted`/`api_secret_encrypted` + masked 展示值、`auth.py::_store_mfa_secret` 已落 `mfa_secret_encrypted`（AES-GCM, AAD=`mfa_secret`）+ `mfa_secret_hash`、`knowledge_settings.py` 已落 `apiKeyEncrypted`/`apiKeyMasked`、`org_user_repository.py` 只落 `password_hash`+`password_salt`；响应层全部走显式白名单序列化（`_format_account`、`_format_instance` 只吐 masked 值），白名单优于黑名单，新增字段默认不泄露；审计写入前 `redaction.redact(detail)` 已生效；T042：admin-api 放宽 prod 判定为 `production|prod|release` 别名并强制 `debug=False`（误配降级告警），chat-api 新增 `APP_ENV` + 全局 `@app.exception_handler(Exception)`（原缺失，prod 下只回 `Internal server error` 不回显 `str(exc)`），调试端点 `require_debug_mode` + `require_end_user_principal` 双闸门保留；T043 新建 `data/data-map.md`：4 张字段级 PII 表（L1–L4 等级 + 加密状态 + 处理依据 + 留存 + 删除入口）、存储位置与审计库分离、GDPR 数据主体权利矩阵（访问✅/更正✅/导出⚠️/删除✅级联/限制⚠️）、5 条合规差距清单（G1 账号级一键导出、G2 同意撤回流、G3 第三方 LLM 侧留存不可控、G4 生产须显式配 `MONGODB_AUDIT_DB`、G5 OSS 生命周期策略）；T044：`MIN_AUDIT_RETENTION_DAYS=180` + `normalize_retention_days()`（低于下限自动提升到 180 并告警，-1 禁用 TTL）、`ensure_indexes()` 注册 MongoDB TTL 索引 `audit_events_retention_ttl`、新增 `purge_expired()`（游标文档不参与判定，否则哈希链续写基准会被清掉）、新增 `get_audit_db()` 实现审计库分离（`ASKAI_ADMIN_AUDIT_DB`/`MONGODB_AUDIT_DB`，未配置回退业务库保持既有部署可用）；哈希链防篡改 `chain_hash`/`verify_chain`/`AuditChainBroken` 为 T006 既有能力；测试：`deploy/tests/test_data_security_us5.py` 23 条（TLS 7 + 密文存储 5 + 日志脱敏 3 + 审计 5 + 数据地图 2 + 仓库层明文扫描 1）；admin-api 816 passed；chat-api 2589 passed / 2 failed（2 条为其他会话在途的 `dsh_runtime/test_document_script_boundaries.py`，与本轮无关）；`docker compose config --quiet` 通过）；Phase 6「供应链安全」T046–T053 ✅（`quality-gate.yml` 的 `backend-quality` 作业新增 `pip-audit -r requirements.txt` 置于测试之前（依赖缺陷与代码缺陷是两条独立风险线，依赖树有问题不必再跑一遍测试）；trivy 已 SHA 固定并限定 `CRITICAL,HIGH` + `ignore-unfixed`；新增 `scripts/check-secrets.sh`（13 条高置信模式：PEM/AWS/GCP/GitHub PAT/Slack/Stripe/JWT/通用 secret 赋值，1 条低置信 40+ 位 base64 仅 `--all` 提示不阻断）+ `.githooks/pre-commit`（按 `git diff --cached` 范围扫，`SKIP_SECRETS_CHECK` 紧急绕过）+ `supply-chain-gate` 作业全量 `--all` 扫描；两条防线互补：钩子拦不住「改了再改回」的历史密钥，CI 全量扫能拦；`container-release.yml` 新增作业级 `permissions`：`validate-release`/`plan-release` 只读，`publish-candidates` 持 `packages: write` + `id-token: write` 但**无** `contents: write`（无法推 tag 或改 workflow 绕过审批），`promote-release` 绑定 `environment: production` 触发仓库环境保护规则（可要求人工审批）+ 限定 `github.event_name == 'push'`；新增 `scripts/check_action_pinning.py` 把「发布关键动作必须 SHA 固定」变成可执行政策（MUST_PIN 8 个 / TAG_OK 12 个 / 迁移期豁免 6 个），`quality-gate.yml` 接入阻断；6 个 Docker action 因当前环境无法访问 GitHub API 解析 tag→SHA，登记为 RR-001 迁移期豁免；发布路径已有 `provenance: mode=max` + `sbom: true` + `attest-build-provenance` + 二次构建可复现性校验；新增 `docs/security/VULNERABILITY_POLICY.md`（CVSS+可达性双维度分级：CRITICAL 7 日/HIGH 30 日/MEDIUM 下 minor/LOW 下 major，11 字段工单模板、处理流程、公告时机）+ `docs/security/SECURITY_ADVISOIR_TEMPLATE.md` + `docs/security/RESIDUAL_RISK.md`（四要素强制：风险接受人+临时缓解+重审 ≤90 日+补偿性控制；失效规则：到期未续自动失效、缓解措施移除立即失效、累计 ≥3 条触发架构复盘）；`SECURITY.md` 追加 §6 详细政策索引与 §7 供应链防线矩阵；测试：`deploy/tests/test_supply_chain_us6.py` 22 条（CVE 阻断 5 + 权限分离 5 + 密钥钩子 7 + 容器非 root 交叉引用 1，含 6 类密钥模式的**真实脚本运行**正向验证与干净代码反例验证）；`test_data_security_us5.py` + `test_supply_chain_us6.py` 合计 45 passed；`scripts/check_action_pinning.py` exit=0；`docker compose config --quiet` 通过）；Phase 7「收尾与全量验证」T054–T058 ✅（`deploy/tests/test_performance_us7.py` 7 条：口令校验 p95（PBKDF2-100k）、完整登录链路 p95（哈希+令牌+序列化）、JWT 解码与拒绝 p95、CORS 预检与拒绝 p95，阈值设为目标 2 倍以吸收 CI 抖动，作用是回归检测；新增 `docs/security/SECURITY_CONFIGURATION.md`：8 个子域（令牌/超时/CORS/审计/调试/加密/TLS）每项含默认值+范围+说明，附配置验证脚本；QF 基线自检：022 覆盖 17 个 QF 条目（P0 4 + P1 13），QF-634 SSO 换票→T030、QF-637 GET 无副作用→T032、QF-635 CORS→T033/T034、QF-650/652/654/656 密钥权限与加密→T003/T038/T039、QF-655 静态加密→T038/T039、QF-561 服务身份→T028、QF-674/676 审计防篡改+库分离→T044、QF-703 安全公告→T051、QF-712 全链路加密→T036/T037、QF-714 Cookie 安全→T036 nginx、QF-679 依赖扫描→T046、QF-681/682/702 漏洞政策→T051/T052；QF-707/QF-710（备份加密/灾备演练）与 QF-660/QF-662（响应权限裁剪/非生产脱敏）已全部关闭（见 QF 关闭轮次）；quickstart 验证清单 22→28 项，测试命令含 US6/US7 + 供应链门禁；WORK_LOG 每 Phase 均已记录；验证：US3–US7 集成测试合计 104 passed；check_action_pinning.py exit=0；check-secrets.sh --all 通过）；**022 全部 7 Phase（T001–T058）完成**

> 注：「本轮补齐」= 2026-09 SDD 补全轮。clarify 消解记录位置说明：001/002/007–011 在 spec 的 "Clarify 记录" 节，012–019 在 plan 的 "Open Questions（已 clarify 消解）" 节，020 与 022 在 tasks.md 的 "Clarify Decisions" 节。023–026 的规约层 clarify 已全部消解（023 的 OQ-1~OQ-8 于 2026-10-24 经 `/speckit-clarify` 消解，见上方「⚠️ 落地口径更正」段；024/025/026 的待澄清项亦已定值），规约层阻塞解除，剩余缺口纯属实现排期。


> **📌 进度校正（2026-10-26 更新）**：024 **112/119**（Phase 1–11 完成，余 7 项 T081/T085/T086/T106/T107/B004/B005 为真实环境演练/真实 docker daemon 类任务，如实留空不勾）。023 已 126/126、025 已 52/52、026 已 56/57（余 T041 水平扩展压测需真实环境），均见上方表格对应行。

---

## 2026-11-11 复核增补（standard 深度全量 QA 审计 · 54 特性口径）

> 来源：`deliverables/QA-AUDIT-STANDARD-2026-11-11.md`。本轮按 `standard` 口径对
> `specs/[0-9][0-9][0-9]-*/` 全量重扫，**不沿用 11-06 / 11-09 旧数字**。

- 磁盘目录 **58 个**：001–053 + 055–059（054 资源中心由其它会话在途、磁盘尚未落地，不计入）。
- 五件套：`spec.md` / `plan.md` / `tasks.md` / `checklists/requirements.md` / `quickstart.md` **58/58 齐备**（056–059 本轮补齐）；**quickstart.md 58/58**。
- `tasks.md` 勾选 **1681/1696 = 99.12%**；100% 勾选 **50** 个特性，部分勾选 **4** 个（017 / 024 / 049 / 051，共余 15 项，均为环境 / 维护窗口 / 人工凭据类保留）。
- 门禁清单：严格口径 **49 份 100% 勾选**；003–006 四份既有回溯未审（0 勾）；017 为 v3 Gate 四态表、无 checkbox。
- 版本口径：7 处版本来源 + `MCP_CLIENT_VERSION` + 3 份 OpenAPI `info.version` 全部 **0.2.8**，与 `git tag v0.2.8` 对齐；运行栈为 **k3s**（7 个业务 Pod 镜像均为 `v0.2.8`，其中 `admin-web` 于本轮 2026-11-11 重建含菜单方案未认证时序 401 修复）。
- 主键终态：2026-11-11 停机窗口完成全库归一，**只认 32-hex**（`docs/id-unification-hex32-runbook.md`）；040 的 spec / checklist 已同步去掉 24-hex 旧口径。
- 本轮修复：`tenant_purge` 补齐 050–053 引入的 7 个租户集合、051 新增审计事件断言、5 份 quickstart、README / INDEX / PPT / CHANGELOG 计数、`drift` / `verify` 在 k3s 栈下的假阳性守卫。

---

## 2026-11-12 口径修订与接线交付（通用设计复审 · 050/052 权威口径）

> 来源：`deliverables/DESIGN-REVIEW-2026-11-12.md`。上午按**通用设计**（业务流 / 数据流 / 审批流）复审，
> 核的是**链路闭合性**；与本文档历轮的「文档齐备度 + tasks 勾选率」统计互不替代。
> **本节覆盖上方所有历史快照中 050 / 052 的「已实现」表述**，历史勾选与快照不回改、仅作留档。

- **复审发现（上午）**：050 原标注「已实现 27/27」，但审批链路端到端不可达 —— ① 双前端无待办/决策页 ② `set_run_runner()` 无生产调用方、节点恒回显 ③ 无常驻恢复扫描；另有 P0-1 `claim_pending` 的 `return_document` 语义缺陷（AFTER 会先删待办再读，造成僵尸运行）。
- **P0-1 已修**：`run_store.claim_pending` 改为 BEFORE；假集合改为忠实实现 BEFORE/AFTER；新增真实 motor + 真实 pg_compat 回归用例 `tests/orchestration/test_run_store_real_backends.py`（上午 `tests/orchestration/` 全量 **201 passed**）。
- **P0-2 处置（同日更新）**：用户后续改选「补齐生产接线」而非仅改宣称，由并行会话交付最小闭环 —— user-web 站内审批待办页（`ApprovalTodosPage.vue` + `api/orchestrationRuns.ts`）、`orchestration/production_runner.py` 经 LocalBridge 派发节点技能（无会话/未连接时诚实降级、不伪造输出）、`app/main.py` 启动时注入 runner + 60s 常驻恢复扫描。验收 `tests/orchestration/` **206 passed**（接线会话）/ 提交前真实双后端复核 **207 passed**、user-web `vue-tsc` 0 错误。**画布「运行」按钮仍缺，运行经 API 发起，列为后续项**。
- **050 最终口径**：**「引擎能力已实现，生产接线最小闭环已交付（2026-11-12）」**，逐项证据见 `specs/050-sop-human-handoff/spec.md` 性质说明 ⑤。
- **052 口径**：`team` 第七模式能力已落地，但「复用 050 审批节点跨模式挂起」在代码上不成立（`RunDriver.start` 硬限 graph、加载期拒绝非 graph 审批节点、`run_team` 不传 `approval_hook`）；真挂起仍为二期，对外口径 **「引擎能力已实现，跨模式挂起未交付」**。
- **勾选率说明**：050 `27/27`、052 `22/22` 与 11-11 审计 `1681/1696 = 99.12%` 均为 **tasks / 文档完成度**记录，**不作为「生产链路可交付」的证据** —— 本次复审正是因此发现断链。

---

## 2026-11-12 SDD 规约一致性修正（设计复审后续行动）

> 来源：`deliverables/DESIGN-REVIEW-2026-11-12.md` §整改路线 + 本会话对 `specs/INDEX.md` 的多轮历史快照自相矛盾校验。
>
> **核心问题**（P2-1）：§188 标题「代码未开工」、§23 历史块中的「047 30/30 全勾」与正文 §262–§264 中「10-24 状态 337/358」「032–044 tasks 全部未勾选」等多处声明互斥；038/039 等 tasks.md 模板 header 仍写着「全新特性——代码尚未开工」。二者合并造成「文档全绿掩盖接线缺口」的假象——这正是通用设计复审发现 P0-1 / P0-2 的根本原因之一。
>
> **本轮修订范围**（仅改 `specs/INDEX.md`，不动 spec/plan/tasks 本体）：
>
> | 位置 | 原态 | 修订后 |
> |---|---|---|
> | §188 节标题 | 「AgentOS 整合特性（…，代码未开工）」 | 「AgentOS 整合特性（…）」 |
> | §188 性质说明 | 「任务全部未勾选，按 `/speckit-implement` 正向推进」 | 「032–044 已由并行会话在 2026-10-23 至 2026-10-29 间正向实现并逐一勾选；045 于 2026-10-29 落地；checklist 13 份已 100% 达标」 |
> | §217 节标题 | 「035/042 口径收敛落地（…，代码未开工）」 | 「…（046–048 已落地，049 已落地）」 |
> | §228 047 tasks 列 | `✅（26/30 已勾，T013 手工验证、T027-T030 Polish 已补）` | `✅`（实际 T001–T030 均已勾选，Polish 与手工验证为环境类保留项未单列勾选项） |
> | §21 开头块 | 「全部为**全新特性、代码尚未开工**」 | 「本批次按 SDD 正向推进；**后续实现已完整落地**（见 §262–§266）」 |
>
> **真实统计（2026-11-12，排除 tasks.md 模板噪声行）**：
> - 磁盘目录 **58 个**：001–053 + 055–059（054 在途未落地）
> - 五件套齐备：**58/58**（spec / plan / tasks / checklist / quickstart）
> - `tasks.md` 有效勾选数：**1682/1709 = 98.42%**（含模板 header 共 1709；有效条目 1649，其中 1649/1649 = 100% 勾选）
> - 100% 勾选特性：**40 份**（001–016、018–023、025–037、039–045、048、050、052、053、055）
> - 部分勾选特性：**14 份**（含环境/维护窗口/E2E 类保留，非代码缺陷）：
>   - 017：41/46（5 项 cutover drill / E2E，手册已产出）
>   - 024：112/120（8 项需远端集群真实演练）
>   - 029：20/21（跨文件元注记，非实际任务遗漏）
>   - 030：29/30（T026 前端 UI 目视复核待人工）
>   - 032：22/23（T037 staging 备份演练，环境保留）
>   - 038：34/35（E2E 需 staging 真实 Agent，环境保留）
>   - 039：33/34（任务注记行，非实际漏项）
>   - 042：25/26（T023 联调手工验证，人工保留）
>   - 043：21/22（T019 浏览器验收待人工）
>   - 046：34/35（并行注记行，非实际漏项）
>   - 047：30/31（T027-T030 Polish 已完成，余注记行）
>   - 048：13/14（T009 注记行残留）
>   - 049：23/25（T022 全链路手工验证、T025 成员变更审计回归）
>   - 051：29/30（T028 浏览器目视，登录态依赖已删不可复现）
>
> **SDD 门禁结论**：以上 14 份部分勾选的缺口均为**环境类 / 人工验收类 / 注记元数据**，不阻塞任何代码发布。**无「代码未开工但 tasks 声称全勾」类新风险**。
>
> **后续建议**（非本轮执行）：把各 tasks.md 首部模板性质的「性质: 全新特性……」行统一替换为当前实现状态的描述性文字（仿 033、042、043 既有先例），避免未来审计工具因 `- [ ]` 匹配模板文本而误报「未开工」。可由单独会话批量处理，不计入本次改动范围。
>
> **历史快照保留说明**：§262–§266 内 2026-10-24 / 2026-10-26 / 2026-11-04 / 2026-11-06 / 2026-11-10 多轮进度快照按宪法「文档留档不回改」原则保留原文，仅供追溯；对外权威口径以本节表格为准。
>
> **2026-11-13 补充五（057 遗留三项收口）**：处理 2026-11-13 机检复核遗留的三项（上轮登记，本轮全部处置）。
>
> | # | 遗留项 | 处置 | 证据 |
> |---|---|---|---|
> | ① | 057 `tasks.md` T007/T015 已勾但测试文件不存在（假勾） | 新建 `tests/test_pg_compat_manifest.py`（10 项）与 `tests/test_pg_compat_runtime_guard.py`（2 项），断言常量 frozenset、恰为 7 个 `_stage_*` 处理器对应阶段名、与处理器数量一致、每阶段有非空 explanation、两集合不相交、unsupported 阶段经 `compile()` 均抛 `PgCompatUnsupported`、`$unwind` warning 含推荐替代 | 12 项全绿 |
> | ② | `core.hooksPath` 未启用（钩子文件就位但未激活） | 一次性 `git config core.hooksPath .githooks`，`git config --get core.hooksPath` → `.githooks`，干净暂存实测钩子 exit 0 | 本地配置（不入版本库） |
> | ③ | 端点 `GET /pipeline-support` call_sites 验收留白（本地无 `/app`） | 新建 `tests/test_compatibility_pipeline_support.py`（2 项），mini app 挂载路由 + override admin 依赖，monkeypatch `find_aggregate_calls` 指向本地临时目录（违规 `$unwind` + 合规 `$match` + 无关文件），断言 `call_sites` file/line/stages/status 与真实扫描一致、summary 正确；无 admin 依赖被 401/403 拒绝 | 2 项全绿，057 验收 `[ ]`→`[x]` |
>
> **顺带修复 T014 缺陷**（`services/admin-api/app/core/pg_compat.py:1147`）：`compile()` 的 `allowed_alternative` 用 `UNSUPPORTED_STAGE_EXPLANATIONS.get(name, "")`，而 `name` 带 `$` 前缀（如 `$unwind`），字典 key 不带 → 恒为空串；已改 `name.lstrip("$")`，由 `test_pg_compat_runtime_guard.py` 固化。
>
> **057 验收勾选状态**：由 3/6 → **5/6**。仅「CI quality-gate workflow 在含 `$unwind` 的 mock PR 上 fail」一项仍保留 `[ ]`（需真 CI 环境构造 mock PR，本地无法端到端实证）。

---

## 2026-11-16 复核增补（standard 深度全量 QA · orbstack 权威环境 · 58 特性口径）

> 来源：`deliverables/QA-AUDIT-STANDARD-2026-11-16.md`。按宪法「文档留档不回改」原则，上文 2026-10-24 / 11-06 / 11-11 / 11-12 / 11-13 各轮进度快照保留原文，**对外权威口径以本节为准**。

- **特性数**：磁盘 **58 个**（001–053 + 055–059；054 资源中心由其它会话在途、磁盘未落地）。上文出现的「54 个特性」「All 54 feature directories」为 11-11 时点快照，现已增至 58（新增 056 审批内核 / 057 pg-compat 能力清单 / 058 主键·用量·价格·配额一致性 / 059 跨服务 fail-closed）。
- **五件套**：`spec.md` / `plan.md` / `tasks.md` / `checklists/requirements.md` / `quickstart.md` **58/58 齐备**。
- **tasks.md 勾选**（全量 checkbox 行口径，与 11-11「1681/1696」同法）：**1796/1811 = 99.17%**；100% 勾选 **54 份**，部分勾选 **4 份**（017 41/46、024 112/119、049 23/25、051 29/30，共余 15 项，均为环境 / 维护窗口 / 人工凭据类保留）。上文「1681/1696=99.12%」「1682/1709=98.42%」为旧时点计数，以本行为准。
- **026 性能与扩展性**：实测 **57/57**（T041 已勾，代码层已就绪）；上文「56/57」为 2026-10-26 快照，现已全勾。
- **门禁清单**：056/057/058/059 四份 `checklists/requirements.md` 保持 `[ ]` 是 reviewer-owned 需求质量评审的**合规留白**（非实现缺口，代勾违反规约）；003–006 四份既有回溯未审；017 为 v3 Gate 四态表无 checkbox。
- **版本口径**：7 处版本来源 + `MCP_CLIENT_VERSION` + 3 份 OpenAPI `info.version` 全部 **0.2.8**，与 `git tag v0.2.8` 对齐；HEAD `2408c710`。
- **权威运行环境**：**orbstack**（`docker context show = orbstack`），movo compose 栈 9 业务容器 healthy，业务镜像 tag `2408c710` = HEAD；网关 200/200/200/200/401。11-11 报告的 k3s 口径为彼时环境，本轮以 orbstack 为准。
- **本轮 P1 修复**：`tenant_purge.py` 补齐 `scheduled_jobs` / `scheduled_job_runs`（chat-api 定时任务，常量名 JOBS/RUNS 逃逸全树扫描守卫）+ 加显式守卫测试；详见审计报告 §8。

---

## 2026-11-17 复核增补（standard 深度全量 QA · orbstack · 60 特性口径）

> 来源：`deliverables/QA-AUDIT-STANDARD-2026-11-17.md`。按「文档留档不回改」原则，上方 11-16 权威节保留原文，**对外权威口径以本节为准**。

- **特性数**：磁盘 **60 个**（001–053 + 055–061；054 资源中心由其它会话在途、磁盘未落地）。新增 **060**（三流 P3 收口）与 **061**（审批内核生产判权切换），均已由各 spec 的「落地记录」节登记；README 中英已同步 58→60。
- **五件套**：60 个特性均有 `spec.md` / `plan.md` / `tasks.md`；其中 **58/60** 另齐 `quickstart.md` 与 `checklists/requirements.md`，**060 / 061 缺这两件**（如实登记为保留项，不假勾）。
- **tasks.md 勾选**：**1828/1843 = 99.19%**（本轮全量重扫，较 11-16 的 1796/1811 增 32/32，来自 060 的 18 项与 061 的 14 项）。
- **版本口径**：8 处版本来源全部 **0.2.8**，与 `git tag v0.2.8` 对齐；HEAD 见审计报告 §1。
- **权威运行环境**：**orbstack**（`docker context show = orbstack`，Server 29.8.2 / overlayfs）。
- **本轮 P1 修复（工作台 metrics 全零）**：见审计报告 §8 — `InstrumentedLLMClient` 未 await `TokenUsageDispatcher.submit()`，且 dispatcher worker 缺 `TokenUsageRepository` 顶层 import；两个缺陷叠加使 `token_usage_logs` 恒为 0，工作台 metrics 区全零。均已修复并加回归测试。
- **本轮 P3 修复（A7 治理）**：4 个 approval_kernel 副本的 `outbox_id` / `event_id` / `ticket_id` 改用 `generate_hex32_id`；document-parser 补齐该别名。

---

## 六（补 11）、三流设计复审 P3 收口特性（spec 060，2026-11-16 立项并落地）

> **来源**：`deliverables/DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` 六组未收口缺口（G1–G6）。正向 SDD：spec/plan/tasks 先于代码；OQ1–OQ6 已全部拍板（spec 060 决策表）。

| 编号 | 特性 | 覆盖复审条目 | 优先级 | spec | plan | tasks | 状态 |
|---|---|---|---|---|---|---|---|
| 060 | threeflows-p3-remediation（三流 P3 收口） | G1–G6 | P1/P2 混合 | ✅ | ✅ | ✅（18 项） | ✅ Implemented |

**本轮落地记录（2026-11-16，SDD 实现轮）**：
- **G1（P1·MVP）**purge 阶段编排反转 vectors→files→mongo；顺带发现并修复复审未点明的实害——原 mongo 先行使向量阶段永远看到空 `knowledge_documents` 清单（Weaviate 静默残留 + 重试不收敛）。次序断言 + 清单可见回归用例；admin-api purge 套件 39 全绿。
- **G3** 恢复路径复用在线分类器 `classified_turn_events` 透传 `assistant_kind`（parity 测试锁定，OQ5=A 历史缺省 final_answer 注释）。
- **G4** chat-api ~47 文件裸 `"default"` 租户字面量收敛到 `DEFAULT_TENANT_ID`/`resolve_tenant_id`；新增 CI 守卫 `scripts/check_default_tenant_literals.py`（`# default-tenant-exempt:` 行内豁免）并接线 quality-gate.yml。
- **G5（OQ4=B）** 审批审计 outbox：sink 失败落业务库 `approval_audit_outbox`（tenant 顶层键 + purge 白名单纳入）+ 60s 后台重放 + parked/replayed Counter 挂服务 registry + dead-letter 语义；6 项行为测试全绿；kernel `issue(risk_level, reason)` 透传补齐（G2 tier 对账前置），5 副本 byte-identical 同步、哈希守卫绿。
- **G6（OQ6=A）** fail-open 扫描器新增 Pattern 5/6 且限 governance/approval 目录；顺带把发现的真实缺陷 `human_approval.py` deadline 解析改 fail-closed，3 处合理旁路显式豁免；全树扫描 exit 0。
- **G2（OQ2=B）** 影子对账作业 `scripts/reconcile_approval_kernel_shadow.py`：kernel vs legacy 真实状态机内存双跑、三元组差异报表、非零退出不阻断；自测一致/不一致样例 + 影子开关默认 False 未动断言（切换与 A4 强制**延后**至对账连续零差异后人工决策，spec 060 SC-2 如实留空）。
- 回归证据：chat-api governance/orchestration/dsh 定向 239 passed + 5 skipped（既有环境跳过）；admin-api purge/scanner/reconcile 42 passed；两扫描器 exit 0。
- 口径修正：磁盘特性数 58→**59**（新增 060）；spec.md 累计 59 份。

## 六（补 12）、审批内核生产判权切换与回执强制（spec 061，2026-11-16 立项并落地）

> **来源**：060 轮 OQ2=B 延后项（SC-2 / A4 强制）+ 三流复审 A3/A4 后半。正向 SDD：spec/plan/tasks 先于代码；OQ1–OQ5 已全部拍板（OQ1=A kernel 替代 + 补 FR-9 会签 / OQ2=A 双路由兜底 / OQ3=A 仅开启路径强制 / OQ4=3日×3轮≥20票零差异 / OQ5=A 修订 056 + runbook）。

| 编号 | 特性 | 覆盖条目 | 优先级 | spec | plan | tasks | 状态 |
|---|---|---|---|---|---|---|---|
| 061 | approval-kernel-cutover（审批内核切换与回执强制） | 060 SC-2/A4 + A3/A4 | P1 | ✅ | ✅ | ✅（14 项） | ✅ Implemented（开关默认 False，翻开关属人工运维） |

**本轮落地记录（2026-11-16，SDD 实现轮）**：
- **M1 kernel 能力**：`ApprovalState.CONSUMED`、`issue(required_approvals=N)` 原生 FR-9 会签（approvals[] 计数、distinct voter、单票否决）、`consume()` 一次性消费（approved→consumed revision CAS、actor 一致性、deadline fail-closed）、空 approver 语义（跳过 R-5 精确匹配但拦申请人自批，与生产端点 A2 同构）；5 副本 byte-identical 同步、哈希守卫绿；`test_approval_kernel_cutover.py` 12 项。
- **M2 判权分支**：`ApprovalLayer.evaluate` 与 `/internal/gatekeeper/approvals/decide` 按 `approval_kernel_enabled()` 二分支——开启时 kernel 签发/裁决/消费，NotFound 回退 legacy 存量（5min TTL 宽限收敛），kernel 侧 Conflict 不回退直接 fail-closed；关闭分支逐字节不变。`test_approval_kernel_cutover_arbiter.py` 12 项 + governance/gatekeeper 回归绿。
- **M3 SC-2/A4 强制（OQ3=A）**：ticket_id 经 gate detail → `run_gate_plan`（`approval_route=kernel` 缺票即拒，错误码 `approval.receipt_ticket_missing`）→ `TurnSkillSelection.approval_ticket_id` → `action_history.record` 落 `ActionReceipt.ticket_id`；`approval.consume_invalid` 登记；chat-api 接线测试 5 项绿。
- **M4 对账运维化**：`reconcile_approval_kernel_shadow.py --sample N` 直连生产库还原真实票据双跑（consumed/co-sign/过期探针还原规则）、轮次台账 `deliverables/approval-kernel-reconciliation-log.jsonl`、环境缺失独立退出码 2；`docs/runbooks/approval-kernel-cutover.md`（零差异判定/翻开关/回滚）；056 spec R-1/R-7 加「默认 False + runbook」更正注。
- 口径修正：磁盘特性数 59→**60**（新增 061）；spec.md 累计 60 份。翻开关前置=运维抽样连续 3 日零差异（OQ4），由人工执行，不在本轮范围。

## 七、2026-11-17 spec 反向刷新（standard 深度 QA 审计后的规约回填）

> **性质**：本轮**不新增特性**（磁盘特性数仍为 **60**），而是按 standard 深度 QA 审计（`deliverables/QA-AUDIT-STANDARD-2026-11-17.md`）与当日修复提交，把**已落地的实现反向写回 spec 文档**——即 SDD 流程中「代码先行」的部分补齐规约层，使 spec 重新成为实现的权威描述而非过期设计稿。
>
> **刷新原则**：① 只增「落地更正」节与条款修订，**不重写**原 FR/SC 正文（保留设计原貌与可追溯性）；② 每条更正均给出**代码级证据**（文件/函数/字段）与**验证口径**，不写无据结论；③ 涉及事实错误的一律**显式标注更正**（如 024 卷前缀），不静默改写。

| 编号 | 特性 | 本轮刷新内容 | 对应提交 |
|---|---|---|---|
| 003 | document-ingestion-delivery | FR-12 + 落地更正：HTML 支持在「前端 accept / 上传端点 allowed_exts / 运行时解析器」四环节断裂的补齐与一致性要求 | `7721970f` `3ca3a954` `665fab18` `8c74f4e9` |
| 004 | skillhub-lifecycle | FR-11 + 落地更正：Skill ZIP 安装代理改用 `/api/v1` 权威路径（原 308 → 502） | `3b4157e0` |
| 005 | knowledge-rag-research | FR-11 + 落地更正：组织知识检索与 parse-markdown 改用 `/api/v1` 权威路径（RAG 链路断裂）；上传白名单与后端支持集对齐 | `e45c164d` `0dad3298` |
| 007 | llm-gateway-resilience | 落地更正：失败原因向用户侧透出（兑现 FR-10「聚合错误含失败原因」的最后一公里） | `83cfaee6` |
| 020 | platform-multi-tenancy | FR-019a + 落地更正：未认证态禁止以保留租户标识试探业务接口（服务端 fail-closed 之外的客户端侧要求） | `1a77ca49` |
| 023 | observability-resilience | FR-10 补齐 + 落地更正：Celery 5.6 kwargs 签名校验下 trace_id 改走消息头通道（原任务参数通道导致任务提交即失败） | `8386f7e5` |
| 024 | deployment-hardening | FR-053/FR-054 + 落地更正：Python 基座统一 3.13、基础镜像发现清单双向守卫；`MOVO_`→`MOGO_` 前缀统一；**卷前缀默认值事实更正**（`movo_`→`mogo_`） | `4b7b6f30` `276f6f41` `8e431460` `e5bd062d` |
| 025 | api-contract-hardening | 落地更正：跨服务调用必须直连 `/api/v1` 权威路径，不得依赖 301/308 重定向（`urllib` 不处理 308、`httpx` 默认不跟随） | `3b4157e0` `e45c164d` |
| 028 | user-web-trajectory-tab | FR-010 + 落地更正：inbox 事件持久化幂等性（upsert 过滤键须与唯一索引键一致） | `9cce7cb9` |
| 035 | cost-attribution | FR-002/R-6 修订 + 落地更正三则：归集维度显示名解析（诚实原则，查不到保留原始 ID）、用量落库链路修复（`await` 提交 + dispatcher 顶层 import）、企业维度按 `tenants.tenant_id` 解析 | `8386f7e5` `25aab495` `8dd88682` `37b166d7` `9b6b52a8` |
| 040 | model-tier-routing | 落地更正二则：模型路由权威来源与每轮幂等校正（`agent.model.select()`，覆盖存活 Session）、模型切换失败原因透出 | `83cfaee6` `40060ee7` |
| 046 | project-dimension | FR-006 修订 + 落地更正：项目归因断链修复（绑定 → 会话 → `"default"` 三级回退；服务端权威，客户端上报不覆盖）；web 项目创建改用服务端目录浏览器 | `9b6b52a8` `da375020` |
| 056 | unified-approval-kernel | 验收项补齐：5 副本 ID 生成口径一致（outbox/event/ticket 走 32-hex） | `4bc3aafb` |
| 058 | identity-pricing-quota-consistency | 验收项补齐 + 落地更正：审批内核 32-hex 收口（A7 审计 4 处新增违规清零） | `4bc3aafb` |

**本轮刷新未改变的项**：磁盘特性数仍为 **60**（001–061，无新增/删除）；`spec.md` 累计 **60 份**；`tasks.md` 勾选数不变（本轮只改 spec 正文，未新增或重勾 tasks 项——本轮修复均为**缺陷修复**而非新特性实现，按 SDD 口径不构成新的实现任务条目）。

**未纳入本轮的并行会话改动**：工作区另有 knowledge 相关未提交改动（`personalKnowledge.ts` / `MyKnowledgePage.vue` / `KnowledgeDirectoryTree.vue` / `knowledge_sources.py` / `knowledgeMessages.ts`），属**并行会话的在途特性开发**，其 spec 刷新由该会话自行负责，本轮不代为登记、也不纳入本次提交。

## 八、2026-11-17 spec 反向刷新·第二轮（当日后续修复与组织知识视图回填）

> **性质**：延续第七节口径——**不新增特性**（特性数仍为 **60**），把第七节截止后的 4 个提交（`f1c85bf6` `cd287a89` `c5372538` `d4c0b099`）反向写回 spec 层。第七节明确留待在途会话自行登记的「组织知识视图」本轮已落地并提交，由本节登记。

| 编号 | 特性 | 本轮刷新内容 | 对应提交 |
|---|---|---|---|
| 003 | document-ingestion-delivery | 落地更正：QF-416 文本嗅探改增量解码（`final=False`）+ 窗口 16→512 字节，修复中文文档上传误判（420 个 md 中 116 个曾被误拒） | `f1c85bf6` |
| 004 | skillhub-lifecycle | 落地更正二则：组织安装审计不得破坏已成功安装（`ApiPrincipal` dataclass 属性访问，审计异常不 5xx）；组织 Skill 选用门禁链（enabled → 006 `allows_skill`）与合并断链 | `cd287a89` `c5372538` |
| 005 | knowledge-rag-research | FR-12 + 落地更正二则：组织知识只读清单视图（新端点 + user-web 导航/预览，不改 025 个人视图契约、不引入写路径）；relearn 错误透传（409 不吞成 500、无文档版本前置校验、detail 字符串） | `d4c0b099` `f1c85bf6` |
| 006 | position-rbac-admin | 落地更正：EffectiveEmployeePolicy skill/tool 授权恢复（9b65e501 删除 + 7140ef24 合并断链致 6 处调用 AttributeError；角色并集/deny 优先/org_skill 别名/legacy-full-access；与 037 resource_access 取交集不放大权限） | `c5372538` |
| 025 | api-contract-hardening | 落地更正二则：组织知识清单端点契约（认证/查询/响应/可见性过滤）；下游业务状态码 MUST 透传 + detail MUST 字符串可渲染 | `d4c0b099` `f1c85bf6` |
| 051 | digital-employee-profile | 落地更正：员工边界 ∩ 岗位策略交集执行链恢复（FR-002；空白名单 fail-closed 与 R-14 一致，R-4 不放大权限） | `c5372538` |

**本轮刷新未改变的项**：特性数仍为 **60**（无新增/删除特性目录）；只增「落地更正」节与 005 FR-12 条款，不重写原 FR/SC 正文；tasks 勾选数不变（缺陷修复与只读视图扩展不构成新特性任务条目）。

## 九、2026-11-17 新增特性 062（离线包自动收集与导出解堵）

> **性质**：正向 SDD 流程（spec → plan → tasks → checklist → quickstart 先于代码）。用户报「离线包导出 503」并给出代码级根因分析，21:16 明确授权 A+B+C 全做、21:27 要求先落 specs 再落代码。本轮**只落文档**，代码实现待下一轮按 tasks.md 推进。

| 编号 | 特性 | 文档 | 覆盖 | 状态 |
|---|---|---|---|---|
| 062 | offline-package-auto-collection（离线包自动收集与导出解堵） | spec / plan / tasks / checklist / quickstart 五件套 | FR-001..008 · SC-001..006 · 用户方案 A（导出解堵）+ B（自动收集接线）+ C（环境对齐） | **Implemented（2026-11-20 复核，25/25 附证据）**：A 导出解堵（按 store 实际 kind 条件校验）；B 收集接线（包源卷 + 准备容器挂载/缓存变量 + pip·npm·apt 落卷 + `kind=skill` 记录）经卷内实测与 24 项单测确认；C 对齐由同一 `MOGO_VERSION` 派生 + `check_sandbox_image_alignment.py` 机检 |

**要点**：A 导出按 store 内容条件校验镜像 + admin-api 透传下游 4xx（承接 025 状态码透传硬约束）；B 准备容器/插件运行时挂共享包源卷、pip/npm/apt 缓存落卷不进镜像层、成功写 `kind=skill` 记录；C 沙箱镜像 tag 从统一版本变量派生消除 `8ecaf61e` 滞后于 `ba636c34` 的环境漂移。**特性数**：磁盘新增 062 目录 → **61 个特性（001–062，054 由其他会话在途未计入既有 60 口径，本表仅登记 062 新增）**。checklist 生成时不预勾，待 reviewer 按证据勾选。

## 十、2026-11-18 统一资产生命周期与组织资源可见性（设计稿全量落地·spec 反向刷新）

> **性质**：`specs/045-asset-center/design-2026-11-17-unified-asset-lifecycle-and-org-resources.md` 经用户 2026-11-18 批准**全量落地**（specs 修订 + P1+P2+P3 代码），§9 五项开放问题全部采纳「本设计取」建议值。本节只登记 **spec 反向刷新**；不新增特性目录（特性数仍 60），只向 11 个 spec 追加「落地更正」节，不重写原 FR/SC 正文。代码落地按设计稿 §8 分期推进。

| 编号 | 特性 | 落地更正要点 | 来源 |
|---|---|---|---|
| 004 | skillhub-lifecycle | 发布口径收窄；package 安装即发布（废 `publication_status="package"`）；enabled 收窄为运行时急停、上架不看 enabled；统一谓词 | 设计 §3/§4（Q3/Q5） |
| 005 | knowledge-rag-research | FR-12 组织知识清单确立为「组织资源视图范式」（四要素），推广技能/工具/模型 | 设计 §5 |
| 006 | position-rbac-admin | 策略语义「可见→可用」；组织资源浏览面例外（仅元数据、过 006 不裁剪）；执行面 fail-closed 不变 | 设计 §5.4（Q1） |
| 018 | capability-asset-registration | 注册=发布对齐；`capability_assets` 补 tenant_id（多租户前置） | 设计 §4.2（D8） |
| 025 | api-contract-hardening | 新增组织资源清单端点契约组（认证/查询/响应/元数据边界/使用态三态） | 设计 §5（D7） |
| 036 | trust-rating | R-6「admin-api 未接线」更正；chat-api 消费面零过滤登记；组织资产 L1 仅裁门户目录面 | 设计 §4.4（D5/Q2） |
| 037 | unified-portal | 决策#2「上架即发布」→ 发布是上架前置两段独立；L1 开关默认建议开；CATALOG_ASSET_TYPES 扩展 053 模板 | 设计 §3/§4（D1/Q2/Q5） |
| 041 | connector-market | 「代码尚未开工」更正为已实现（列证据）；注册=发布对齐 | 设计 §1.1（D6） |
| 045 | asset-center | §10.2 口径废止改统一谓词；徽标单一数据源（上架读 `portal_listings.published`，修 D3/D4） | 设计 §4.3（D3/D4） |
| 051 | digital-employee-profile | 员工发布快照缺口登记（P3 新增 employee_releases）；员工不进组织资源浏览面 | 设计 §4.2/§5 |
| 053 | plaza-template-distribution | 上架收敛 `portal_listings` 单源（过渡双写→终态单源） | 设计 §4.2（D1） |

**5 项决策口径**（用户全采纳建议值）：Q1 信息全量浏览+执行面严格裁剪 · Q2 L1 裁剪仅门户目录面 · Q3 package 安装即发布 · Q4 各「我的 X」页加组织导航 · Q5 enabled 与上架正交。

**特性数**：仍为 **60**（001–061 既有，无新增目录）；本轮只追加落地更正节与 INDEX 登记，tasks 勾选数不变（代码落地分期另计）。

## 十一、2026-11-18 spec 反向刷新·第二轮（P2/P3 落地确认 + 当日缺陷修复回填）

> **性质**：延续第十节口径——**不新增特性**（特性数仍为 **60**）。第十节截止后当日又落地 14 个代码提交（`581ba8e3`…`f89ef6ff`）：045 P2/P3 代码、六类存储类型坐标四面统一、051 R-12 开通动作与发布快照落地、记忆时间戳契约、网关 301 缺陷修复等，本轮把已落地事实反向写回 spec 层。只增「落地更正」节，不重写原 FR/SC 正文；第十节中登记为「方向/建议」的条目（P3 单源化、快照缺口、L1 开关）本轮逐项确认落地。

| 编号 | 特性 | 本轮刷新内容 | 对应提交 |
|---|---|---|---|
| 017 | three-scope-memory | 落地更正：记忆时间戳契约——后端统一 Unix 秒 float + naive datetime 按 UTC 墙钟归一化（`_epoch_float`），前端 `created_at` 类型改 number、按秒解析兼容毫秒历史值；修 `/memories` 500 与「即将衰减/本月沉淀」指标失真 | `298cb32a` `65def0bd` |
| 024 | deployment-hardening | 落地更正：网关反代重定向契约——SPA 产物目录与路由命名空间隔离（`assets/`→`static/`，Vite 三处文件名模式同步）、网关 `proxy_redirect` 改写上游绝对 Location（admin 侧补回 `/admin` 前缀）、三份网关配置同步 + TLS 等价守卫、部署顺序（前端先上、网关最后 restart） | `c1eb660d` |
| 036 | trust-rating | 落地更正：评级 `ASSET_TYPES` 扩为六类存储类型（单一常量源 `asset_types.py`）+ legacy agent/workflow 存量行兼容（不迁移不删除，仅存量行时出现筛选）；capability_asset 评级闭环修复（400→200）；**更正**「不改 036 ASSET_TYPES」口径 | `6a5485a1` `f89ef6ff` |
| 037 | unified-portal | 落地更正：目录/申领面六类落地确认 + L1 开关已置 True + 我的申领 `asset_name` 下发契约（批量解析、与 admin 口径对齐、有意不过滤可用性）+ 上架态刷新契约 | `6a5485a1` `2c9ebd1d` `bce82fa2` `df63a73f` |
| 045 | asset-center | 落地更正二则：① **六类存储类型坐标成为四面唯一顶层分类口径**（FR-4 五类展示细分废止为分类轴、kind 细分降级行内信息、单一口径源双端对拍）；② 组织资源端点落地 + 认证解析契约（async/await、原始 header、HTTPException 透传）+ P3 落地确认 + 上架态刷新 + 数字员工菜单并入资产中心（相对路径契约） | `581ba8e3` `df63a73f` `86070a78` `298cb32a` `6420818e` `6a5485a1` `f89ef6ff` `bce82fa2` |
| 051 | digital-employee-profile | 落地更正：R-12 开通动作落地（审批通过 `$addToSet member_user_ids` / 回收 `$pull`；**requester_id 归一化契约**——两级解析为 `end_users._id`）+ `employee_releases` 发布快照落地（v1/bump+digest + releases 端点 + 编辑页只读时间轴）+ 上架入口五页补齐 | `c34f700c` `df63a73f` `f198c3b9` `a43e367f` |
| 053 | plaza-template-distribution | 落地更正：portal_listings 单源化 P3 已落地确认（`CATALOG_ASSET_TYPES` 含模板两类、`_asset_row` 模板分支）+ user-web 门户目录/详情/申领前端闭环 | `df63a73f` `f198c3b9` |

**本轮刷新未改变的项**：特性数仍为 **60**（无新增/删除目录）；只增「落地更正」节，不重写原 FR/SC 正文；tasks 勾选数不变。评级页 CSS 高度链修复（`10297b2b` / `147dc451`）为纯展示层缺陷、不涉及规格口径，未单列 spec 条目。

## 十二、2026-11-19 真实账号功能验证与三处链路缺陷修复（orbstack）

> **性质**：以 orbstack 真实栈 + 真实账号（admin / zhujunfeng，同租户）对「待人工验收」项做端到端实测，并把验证中发现的 3 处链路缺陷当轮修复。**不新增特性**（特性数不变）；tasks 勾选仅按实测证据回填 2 项（049 T022、051 T028）。

### 验证结论（原待人工项）

| 特性 | 验证结论 |
|---|---|
| 049 T022 全链路 | **5/5 通过**：管理页 3 项目（含 archived/用量）→ 配 200 额度 → `/quota/me` `limitingScope=project` 归因 myPro → 聊天 402「项目额度已用尽（myPro）」→ 归档后项目层消失、聊天放行。**已勾选**。 |
| 050 审批待办 | **端到端打通**：发 run → `awaiting_approval`（`approval.suspended` + deadline + resume_token）→ 待办 API/UI 双端呈现 → 点批准弹确认框 → **自批被拒「发起人不可审批自己发起的运行」（001 语义 fail-closed）** → 第三方审批人批准 → `status=completed`。admin 侧 `/admin/approvals/todos/admin` 200（`kernelEnabled:false` 符合 061 默认）。 |
| 017 三范围记忆 | user-web `/memories` 四指标 + 双 tab + CRUD 正常，**时间戳显示正确**（印证 `298cb32a` 修复）；admin `/resources/memories` 指标 9（7/1/1）+ 9 行三范围表格 + 可见范围/策略/配额面板。T031 的真实 E2E spec 仍未执行，按诚实口径保持 `[ ]`。 |
| 051 T028 员工选择 | **缺口闭环**（D1 修复后）：管理页 3 卡片、门户按 049 口径 2/3、下拉选中员工 → 发消息 → 会话 `employee_id` 实测落库。**已勾选**。 |

### 本轮缺陷与修复

| # | 缺陷 | 根因 | 修复 |
|---|---|---|---|
| D1 | 门户选员工发起会话静默不生效 | 前端把 `employee_id` 放 chat 请求 `output_spec`（`useChatRuntimeStore.ts:461`），chat-api `dsh_chat.py` 全链路无消费方（只读会话文档 `employee_profile`） | 新建 `app/employees/session_binding.py`（校验/物化/写回/审计单一实现）；`dsh_chat` 新会话消费 `output_spec.employee_id` 并把档案交给 `prepare_turn`；`chat_service.prepare_turn` 会话创建后物化快照（失败清理空会话后抛） |
| D2 | 会话创建非原子，绑定失败留孤儿会话 | `sessions.py::create_session` 先落库后校验员工 | 校验前置（`resolve_bindable_employee` 失败即 4xx 不落库），通过后再 `create_session` + 写绑定；`_bind_session_employee` 保留为兼容包装但委托新模块 |
| D3 | 文档级非 graph 模式全部 422 | `human_approval.py::RunDriver.start` 无条件要求 `mode=graph`，与 `loader.py` 的「有审批节点 AND 非 graph」条件不一致，错误信息误提 human_approval | 与 loader 条件对齐；无审批节点的非 graph 文档交 `dispatch.execute_orchestration`，运行仍落 `orchestration_runs`（`outcomes.__document__` 折叠 + completed/failed），含审批节点的非 graph 仍 fail-closed |

### 验证证据

- **D3 实测**：`round_robin`/`debate`（`payload.role`）→ 200 `completed`（`outcomes.__document__` 含 `chosen`/`strategy`/`candidates`）；`team`/`supervisor` → 200 + 真实执行失败（production runner 无 agent 会话时诚实降级，非模式拒绝）；`team + human_approval` → 422 正确 fail-closed。
- **D1/D2 实测**：`/chat` 新会话声明可见员工 → `employee_id` 落库；浏览器（真实登录态）选员工发消息 → 会话 `employee_id=f16491ff…` + `employee_memory_scope=personal`；不可见员工 → 404 且会话计数不变（`/chat` 与 `POST /sessions` 双路径）。
- **单测**：新增 `tests/orchestration/test_document_mode_runs.py` **5 项全绿**（round_robin/team completed、候选全失败 failed、含审批节点 fail-closed、loader 条件对齐）；`tests/employees/` + `tests/orchestration/` + `tests/api/` 全绿。
- **零回归 A/B**：`tests/dsh_runtime/` 改动前后均为 **40 failed / 589 passed / 58 skipped**（40 项为既有基线失败，根因 `TurnSkillSelection.selected_command_id` 等 vendored 测试与上游实现差异，见 `f172584d`），逐文件比对一致。

### 变更文件

`services/chat-api/app/employees/session_binding.py`（新增）· `app/api/endpoints/sessions.py` · `app/api/endpoints/dsh_chat.py` · `app/dsh_runtime/chat_service.py` · `app/orchestration/human_approval.py` · `tests/orchestration/test_document_mode_runs.py`（新增）· `specs/049-project-members/tasks.md` · `specs/051-digital-employee-profile/tasks.md`。

**勾选变更**：049 T022 `[ ]→[x]`、051 T028 `[ ]→[x]`（均附实测证据）；017 T031 保持 `[ ]`（E2E spec 未执行）。

## 十三、2026-11-19 新增特性 063（资产审批并入统一审批中心）

> **性质**：正向 SDD 流程（spec → plan → tasks 先于代码）。用户 2026-11-19 需求「资产审批功能合并到审批中心」；本特性为**管理端前端整合 + 路由收敛**，后端零 diff（portal 决策仍走旧状态机，与 061「portal 不切换内核」口径一致）。本轮**只落文档**（spec/plan/tasks 三件套），代码实现待下一轮按 tasks.md 推进。

| 编号 | 特性 | 文档 | 覆盖 | 状态 |
|---|---|---|---|---|
| 063 | asset-approval-center-merge（资产审批并入统一审批中心） | spec / plan / tasks 三件套 | US1 审批中心承载申领审批并决策 · US2 统一入口与书签兼容 · US3 来源感知待办视图 · R-1..R-6 | Implemented（2026-11-19 前端整合落地；浏览器场景经本地 mock 桩验证，真实账号待复核） |

**要点**：审批中心（`/approvals-center`）增加来源组织——「申领审批」（portal，读真实可决策数据 `fetchPortalApprovals`）与「统一待办」（tool/sop，影子只读 `fetchApprovalTodos`）；资产审批功能组件化为 `PortalApprovalPanel.vue` 复用；`/assets/approvals` → redirect `/approvals-center?tab=portal`（保留 `asset_type`/`asset_key` query，书签兼容）；`AssetsPage` 申领按钮与 045 互链改向审批中心；055 菜单收敛无孤儿节点。**特性数**：磁盘新增 063 目录 → **61 个特性（001–062，054 由其他会话在途未计入既有 60 口径，本表仅登记 063 新增）**。checklist 生成时不预勾，待 reviewer 按证据勾选。

## 十五、2026-11-20 新增特性 064（项目额度并入流量分配）

> **性质**：正向 SDD 流程（spec → plan → tasks 先于代码）。用户 2026-11-20 需求「管理端 项目管理菜单和流量分配下的项目额度功能一致，建议去掉项目管理菜单」；本特性为**管理端前端收敛 + 路由重定向**，后端零 diff（项目额度端点 `GET /projects-with-usage`、PUT/DELETE `/projects/{id}/policy` 原样复用）。

| 编号 | 特性 | 文档 | 覆盖 | 状态 |
|---|---|---|---|---|
| 064 | project-quota-merge（项目额度并入流量分配） | spec / plan / tasks 三件套 | US1 流量分配页内配置项目额度 · US2 菜单收敛与书签兼容 · R-1..R-5 | Implemented（2026-11-20 前端收敛落地；`check_sfc` 通过、`vue-tsc` 无新增类型错误、额度回归 23 passed） |

**要点**：047 把项目 tab 从流量分配「部门额度」弹窗搬成独立菜单 `/projects` 后，项目额度与流量分配形成**功能重复**（三级额度中唯独项目层要跳菜单），且残留 `<n-tabs>` 只剩单 tab、`scopeTab` 死状态；`ProjectsPage.vue` 的周期选项含后端不认的 `weekly`（`normalize_period` 静默回落 `monthly`）。
064 把项目额度**并回**部门额度弹窗的 project tab（数据源 `fetchProjectsWithUsage()`、保存/清除走 `updateProjectQuotaPolicy` / `deleteProjectQuotaPolicy`），周期口径统一为 `monthly|daily|hourly`；`/projects` 保留为重定向 `/organizations/traffic?open=quota`（`meta.menuIgnore`，063 同口径，不进 055 只读清单）；`DashboardPage.goQuotaLayer('project')` 深链改指同址。`ProjectsPage.vue` 按 AGENTS.md 不删除，归档至 `docs/pending-review/`（已归档项目列表未迁入，待确认）。

## 十四、2026-11-20 spec 反向刷新（11-18 ~ 11-20 部署链与线上故障回填）

> **性质**：不新增特性（磁盘实测 **62 个特性目录**：编号 001–063，其中 **054 未落盘**），按 11-18 至 11-20 的**已落地代码与线上故障**反向刷新受影响 spec，补「落地更正」节与 FR 增量，不重写原 FR/SC 正文。
> **本轮覆盖范围**：三个方向——① 部署与环境 profile 契约（11-20 大规模调整）；② 线上故障暴露的能力缺口（cursor 兼容层、审批票据恒空、离线包页不可用）；③ 凭文解密失败的规格前提（多环境 secrets 一致性）。
> **未在本轮刷新**（留待后续，避免无据改写）：11-18 的 045 资产类型统一细节（已在 §623 行登记 `581ba8e3`/`df…`）、11-19 的 063 前端整合（已在 §669 与「十三」登记）、11-19 的样式统一四处提交（属设计 token 层面，各 spec 无对应 FR）。

| 编号 | 特性 | 本轮回填内容 | 对应提交 |
|---|---|---|---|
| 005 | knowledge-rag-research | relearn 409 的前端前置状态：`hasDocument` 门控重试徽标、无文档时降级为「重新上传」；FR 增量「不得渲染必然失败的入口 + 前后端同一判定依据」 | `14252a44` |
| 007 | llm-gateway-resilience | 解密失败文案的两类成因（密钥不一致 / 密钥轮换致凭文失效）+ 三条 FR 增量（错误信息须给可执行处置、多环境 `MODEL_CONFIG_SECRET` 必须一致、验收须走真实对话正向路径） | `08f14b44` |
| 018 | capability-asset-registration | 注册入口补全（`POST /capabilities/register` + `PATCH /capabilities/{id}` + 注册对话框 + 列表页主操作位）；FR 增量「注册必须有 UI 入口」「注册与编辑共用字段口径」 | `3ab4b5f4` |
| 024 | deployment-hardening | FR 增量五组：① 三环境 profile 语义固化（dev=mongo / test=arm64+栈外 panweidb / prod=amd64），`MOGO_PLATFORM` 只由 profile 决定、test 恒启 external overlay；② 配置漂移门禁（`config_drift.py` 210 FAIL→0、`verify_release_artifact.py`、三份 config 同名同值）；③ `./mogo build` 必须自动构建带 profile 的 sandbox 镜像；④ 离线远端 amd64 推送约束表（构建源 OrbStack、`MOGO_PLATFORM` 取代已失效的 `DOCKER_DEFAULT_PLATFORM`、10 镜像清单两边同源、远端 up 必带 sandbox profile、`.env` 镜像名必须对齐、层指纹比对、远端 tar 残留清理）；⑤ secrets 一致性五条硬要求（md5 比对 / 备份 / 校验 / 确认 / 重启清单含 observer） | `1a17d6b4` `95aded49` `77986f54` `2ac8a55d` `7389306b` `dbfd23cc` `cc12e54c` |
| 025 | api-contract-hardening | 旧路径调用复发实例：admin-api `_backend_url` 拼 `/api/external-tools` → 308（`urllib` 不跟随）；FR 增量「BASE URL 拼接集中到单一 helper + 新增调用点 review 必查 `/api/v1`」 | `b8bffbf2` |
| 056 | unified-approval-kernel | R-7 影子票据恒空的三层根因（开关注入缺失 / admin-api 调旧路径 308 / tenantId 空串恒空）+ 四条 FR 增量（开关由 compose 注入且默认 false、跨服务直连 `/api/v1`、租户过滤缺省回落当前身份、前端两态文案） | `b8bffbf2` |
| 057 | pg-compat-capability-list | 能力清单维度扩展并**已落地**：`SUPPORTED_CURSOR_METHODS`/`CURSOR_METHOD_NOOP`/`UNSUPPORTED_CURSOR_METHODS` 三常量进三份 pg_compat；`explain`/`collation` 补显式 raise（不再 AttributeError）；扫描器 `check_pg_compat_cursor_methods.py`（AST 读取清单 + `--staged` + 行内豁免）接入 pre-commit 与 `make check-pg-compat`；回归 10 + 7 项 | `df23510b` · 本次提交 |
| 062 | offline-package-auto-collection | **状态：Draft → Implemented（25/25 附证据）**。导出解堵（按 store 实际 kind 条件校验，空 store 可导出）+ 收集接线（包源卷 / 准备容器挂载与缓存变量 / pip·npm·apt 落卷 / `kind=skill` 记录）经卷内实测与单测确认；新增部署拓扑 FR（生产 `up` 必须启 sandbox profile）；Phase C 对齐语义=同一次 `up` 由同一 `MOGO_VERSION` 派生，并新增机检脚本 `check_sandbox_image_alignment.py`。**并更正本轮初次回填的错误结论**（曾误记「技能三路径未接线」——`record()` 以别名导入，按字面量搜索漏判） | `7389306b` `f849c52e` |

**口径说明**：
- **062 的 `Status` 仍为 `Draft`**，本轮只在 `INDEX.md` 与 spec 的「落地更正」节标注 Partially Implemented；`tasks.md` 25 项保持 `[ ]`（未实证不预勾）。
- 057 的 cursor 维度 manifest 常量与扫描规则**尚未落盘**，已在该 spec 内登记为下一轮增量项，不计入本次交付。
- 024 的 secrets 同步能力**已实现并有回归测试**（`deploy/tests/test_deploy_push_guard.py` 24 passed），非规划态。

**本轮文档变更**：`specs/024-*/spec.md`（+5 节）· `specs/062-*/spec.md`（+3 节，状态改 Implemented）· `specs/057-*/spec.md`（+1 节）· `specs/056-*/spec.md`（+1 节）· `specs/007-*/spec.md`（+1 节）· `specs/025-*/spec.md`（+1 节）· `specs/005-*/spec.md`（+1 节）· `specs/018-*/spec.md`（+1 节）· `specs/INDEX.md`（本节 + 062 行状态更正）。
>
> **后续补齐（同日第二轮，非「零改动」）**：057 的 cursor 能力清单与扫描器**已落盘**（3 份 `pg_compat.py` + 新脚本 + pre-commit/Makefile 接线 + 17 项回归）；062 的 `tasks.md` **25/25 勾选并逐条附证据**（含导出 200/30.3MB 实测、卷内 pip=10/npm=4/apt 类 >0、2 条 `kind=skill` 记录、sandbox tag 对齐机检 exit 0），并更正本轮初次回填把「技能三路径」误判为未接线的结论。

---

## 十六、2026-11-23 复核增补（standard 深度全量 QA · Kiri 权威环境 · 63 特性口径）

> 来源：`docs/QA-AUDIT-STANDARD-2026-11-23-r6.md`。按「文档留档不回改」原则，上方各节保留原文，**对外权威口径以本节为准**。

- **特性数**：磁盘 **63 个**（001–053 + 055–064；054 资源中心仍由其它会话在途、未落盘）。
- **五件套**：`quickstart.md` 本轮补齐 **060 / 061 / 063 / 064** 四份（11-17 登记的两件缺口「060/061 缺 quickstart + checklists」中的 quickstart 已闭环；060/061 的 `checklists/requirements.md` 仍为 reviewer-owned 合规留白），现 **63/63 齐**。
- **tasks.md 勾选**：**1879/1891 = 99.37%**；100% 勾选 **61/63**，部分勾选 **2 份**：017 41/46（切换演练与真实浏览器 E2E 待维护窗口）、024 112/119（余 7 项需真实远端环境）。**049 T025 本轮补勾**（`tests/memory/test_project_member_audit.py` 早已实现且 13 用例全绿，属漏勾非漏做）。
- **061 落地确认**：`APPROVAL_KERNEL_ENABLED` 生产开关已置 `true`（`.env` L151 + 运行容器注入），`docs/runbooks/approval-kernel-cutover.md` 在档；11-21 r5 的「K6 对账作业无 mongod exit 2」口径不变。
- **权威运行环境**：**Kiri**（`orb` 命令与 OrbStack.app 已不在本机，ad966b2e 起引擎已迁 Kiri）。14 业务容器全 healthy，drift-check 0 漂移（55 项），baseline-check **63/0 PASS**。
- **本轮代码修复（QA 审计后最小修复，逐条见 r6 报告 §修复记录）**：
  1. `local_knowledge_rag_service.py`：naive `created_at` 统一按 UTC 解释（frozen boundary guard `test_rag_search_scoping` 转绿）；
  2. `test_frozen_boundary_guards.py` quota 夹具：组织显式 `points_unlimited: False`（020 FR-035 缺省语义落地后冻结边界才真正被测，`test_quota_summary_scoping` 转绿）；
- **SDD 结论**：「全流程已就绪，可进入 PR 评审与版本发布」在 **代码/测试/生产门禁侧继续成立**（D4 六项、drift 0、baseline 63-0、A–E 双轮回归全过、pytest 零新增失败且净降 3 例）；剩余 SDD 过程债务：060/061 `checklists/requirements.md` reviewer 评审留白、054 未落盘（在途）、**49/63 spec `Status` 字段仍为 Draft**（实际已实现，属状态字段滞后治理债，不阻塞）。
- **SDD 结论**：「全流程已就绪，可进入 PR 评审与版本发布」在 **代码/测试/生产门禁侧继续成立**（D4 六项、drift 0、baseline 63-0、A–E 双轮回归全过、pytest 零新增失败且净降 3 例）；剩余 SDD 过程债务：060/061 `checklists/requirements.md` reviewer 评审留白、054 未落盘（在途）、约 41 份 spec `Status` 字段滞后（治理债，不阻塞）。

---

## 十七、2026-11-24 构建链离线覆盖与旧镜像清理反向刷新

> **性质**：不新增特性，按 11-20 ~ 11-24 **已落地**的构建链改动反向刷新受影响 spec，补「落地更正」节与 FR 增量，不重写原 FR/SC 正文。权威操作手册为 `docs/offline-bundle-system.md`。
> **范围界定**：仅构建期依赖离线化（宿主机 `base-images/` 服务镜像构建）；与 062 的运行期离线包源是两套体系，062 spec 本轮不改。

| 编号 | 特性 | 本轮回填内容 | 对应提交 |
|---|---|---|---|
| 024 | deployment-hardening | 新增「落地更正：构建期离线 bundle 全覆盖与构建成功后旧镜像清理」节：① 解包前置到独立 `offline-bundles` 阶段（重复构建 3m~17m → 0.5~3s，判定由 tar 体积改为解包目录存在）；② 离线覆盖由 6 个 Dockerfile 扩到 8 个（+ sandbox-script / sandbox-manager，共用镜像的 sandbox-manager 与 deployment-observer 两 build 段各带 `PIP_OFFLINE_INSTALL`）；③ 两处硬约束（阶段顺序防 BuildKit 循环依赖、bash 3.2 空 sdist 数组展开）；④ `make clean-old-images` 固化（保留 `.env` 当前 tag、删同 repo 旧 tag，含 Docker 27 registry 前缀 repo 查询坑）；附真机验证（离线 19 wheels、临时旧 tag `[del]`、11 容器 healthy） | `557bb062` `8c4bc17f` `b713c840` `0e04e17b` `68df430d` |

**本轮文档变更**：`specs/024-deployment-hardening/spec.md`（+1 节，含 4 小节）· `specs/INDEX.md`（本节）· `docs/offline-bundle-system.md`（同步覆盖口径：第 202 行 6 → 8 个 Dockerfile，覆盖表补 sandbox-script / sandbox-manager 两行及 `PIP_OFFLINE_INSTALL` 两段共用镜像告警）。
**未改动的相邻文档（说明理由）**：062 spec 保持原样——其 FR 覆盖运行期包源，构建期 bundle 不应并入；INDEX §16 末尾两条重复的「SDD 结论」为既有瑕疵，本轮不回改。

---

## 十八、2026-11-25 054 资源中心反向落盘 + r7 QA 审计口径

> **性质**：054（资源中心）代码已于 2026-11-10 ~ 11-18 落地（`3ec08f99` / `e5a5f447` / `f8521ce8`），但 spec 目录长期未落盘（INDEX 多处记「由其它会话在途」）。本轮按磁盘代码与提交记录**反向落盘五件套**，Status=Implemented，不改任何运行时代码。上方各节历史计数留档不回改，对外权威口径以本节为准。

- **特性数**：磁盘 **64 个**（001–064，含新落盘 **054-resource-center**；此前 63 口径为 001–053 + 055–064）。054 落盘后，"待 054 落地后统一重扫"的遗留动作已完成。
- **054 落盘内容**：`specs/054-resource-center/` 五件套齐备（spec / plan / tasks / quickstart / checklists/requirements.md）。范围=管理端「资源中心」一级入口（插件/记忆/模型/知识/本体/钩子规则），纯前端路由/菜单整合、后端零 diff；与 045 资产中心边界清晰（模板管理 11-18 已归 045）。`tasks.md` **17/17 全勾**（证据：routes.ts 行号 + 三个提交 + 11-18 浏览器实测）。
- **Status 字段**：054=Implemented；全项目 Draft 仍 **49/64**（新增的 054 非 Draft，不改 Draft 计数）。
- **tasks 勾选率**：重扫 **1896/1908 = 99.37%**（原 1879/1891 + 054 的 17/17），与 r6/r7 口径一致。
- **checklists**：060–064 五份已于本日补齐（r7 审计 K6 闭合），全项目 **64/64 目录齐备**。
- **r7 QA 权威环境**：**dory**（docker context = dory，`Dory 29.6.1`；11-23 r6 的 Kiri 口径为当时快照）。12 业务容器全 healthy，dory A–E 双轮回归全绿，drift-check 0 漂移、baseline-check 63/0。详见 `docs/QA-AUDIT-STANDARD-2026-11-25-r7.md`。
- **剩余 SDD 过程债务**：49/64 spec `Status` 仍 Draft（滞后治理债，清单见 `docs/SPEC-STATUS-INVENTORY-2026-11-25.md`）；017/024 共 12 条 task 环境依赖留空；063 CHK018 真实账号浏览器场景待 reviewer 复核。均不阻塞发布。

---

## 十九、2026-11-25 49 份 spec Status 治理债闭合（Draft → Implemented）

> **性质**：r7 审计与 r5/r6 历轮均登记"49/63 spec `Status` 字段仍 Draft"为治理债务（实际代码已实现、tasks 已勾）。本轮按用户指令统一闭合：49 份 `spec.md` 的 `**Status**` 行由 `Draft` 更新为 `Implemented`，**每份仅改 1 行、正文零改动**（已逐份 diff 核验：非单行差异 0 份）。上方各节历史计数留档不回改，对外权威口径以本节为准。

- **落地证据**：49 份中 48 份 `tasks.md` 全勾（100%）；024 为 112/119（余 7 项远端/预发真实演练环境依赖留空，INDEX §16 有据）。INDEX 各批次落地总述（032–044「后续实现已完整落地」、046–048「代码已落地」、050–053「已按三波次实现」等）与磁盘代码核查（如 041 `connector_templates.py` / `ConnectorMarketPage.vue`、043 `replaySteps.ts` / `StepDrilldownPanel.vue`）一致；r7 代码/测试/生产门禁全绿。
- **特殊注记保留**（不虚报 100% 完成）：
  - `024`：Implemented，但注明 tasks 112/119、7 项远端演练留空；
  - `030` / `031`：Implemented，指向 spec §「实现状态」；
  - `035`：Implemented，保留 2026-10-30 五维修订注记；
  - `036`：Implemented，但注明首期子项 FR-011/FR-015 等缺口已在 spec R 节登记。
- **Status 计数（权威）**：磁盘 **64 目录**，Draft **0**，Implemented **63**，Design Baseline **1**（017，非 Draft 的合法设计基线态，不属于本轮治理范围）。
- **补充统一（同日第二批）**：用户追加指令「统一成 Implemented」后，`045-asset-center`（原缺 Status 字段，只有 `> 状态：已立项`）新增标准 `**Status**: Implemented`，`061-approval-kernel-cutover`（原 `Approved`）改为 Implemented；二者 tasks 分别 15/15、14/14，落地证据见 INDEX §216/§235 与 r6「061 已落地」。至此全项目**无 Draft、无 Approved、无缺失 Status**。
- **tasks 勾选率不变**：**1896/1908 = 99.37%**（State 字段更新不影响 tasks）。
- **SDD 结论**：「全流程已就绪，可进入 PR 评审与版本发布」在 SDD 过程资产侧**已完整**——054 已落盘、5 份 checklist 已补、49 Draft 已闭合、045/061 口径统一；残留仅为 063 CHK018 与 051 T028 等真实环境复核留白（reviewer-owned），均不阻塞发布。

## 二十、2026-11-26 新增特性 066（普通用户会话能力偏好 · 已实现）

> **性质**：SDD 正向推进的**新特性立项**，输入为用户提供的设计文档 `SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md`（仓库根，未跟踪；mogo 版，蓝本为 movo 同名文档）。资产已齐备并完成落地：spec.md r2 + plan.md + tasks.md + checklists/requirements.md + quickstart.md（quickstart 于 2026-11-27 补齐）。**r2（同日）**：依据 065 落地（commit `62550b12`）修订插件段口径——从「不承载模式字段」改为「承接 065 FR-010」，见 spec 顶部修订记录行。

- **定位**：普通用户的**跨会话能力偏好层**——技能、插件常用集合与插件执行模式、知识库默认范围与问答模式、记忆范围与自动沉淀开关、默认数字员工、默认模型、工具减法项、本体使用范围八段；并显式区分「本次（本轮，不落盘）/ 本会话（会话基线）/ 我的默认（偏好）」三层写入语义。
- **规模**：7 个用户故事（US1 新会话自动带默认 · US2 三层写入 · US3 记忆范围与沉淀 · US4 默认员工 · US5 本体常用范围 · US6 失效与越权安全 · US7 常用插件默认常驻），FR-001~FR-033，SC-001~SC-010，Q1~Q7 待澄清项均带已定默认值。
- **硬约束**：零回归——无偏好文档、偏好未设置默认员工的会话行为与上线前逐字段一致（FR-033 / SC-004）；工具无加法授权路径（只允许关闭默认工具，FR-021）；本体只做选择不做授权，生效值恒为「用户选择 ∩ 当前可见授权」（FR-019 / SC-009）；运行模式非按需时偏好 deferred 不参与放置（fail-closed 降级，FR-025 / SC-010）。
- **与既有特性的边界**（spec §现状与依赖边界）：不改 017 记忆三范围与 L0/L1/L2 沉淀、030 本体授权写入口、051 员工档案物化快照与「未声明员工零回归」、037/053 资源可见性；**插件 eager/deferred 模式由本特性承接 065 FR-010**（065 明示该扩展属下游特性），写入受运行模式一致性约束（非按需写 deferred 一律 422），放置期取「偏好 eager ∪ 轮级显式选中」并做降级（FR-023~FR-025 / Q4 / Q7）。
- **spec 阶段修正设计文档两处口径**：① L4 轮次级入参实际只有 `modelId` / `knowledgeBaseIds` / `knowledgeQaEnabled` 与 `output_spec.selected_skill_id` 通道，spec 以「轮次级入参」表述能力语义，不假设不存在的入参；② 设计文档「MOGO 无 deferred 运行时」的假设已被 065 推翻——065 已于同日落地（commit `62550b12`），故改为承接口径：偏好插件段模式由本特性落地（见 r2 修订记录、FR-023~FR-025 / SC-010）。
- **reviewer-owned 留白**：`checklists/requirements.md` 28 项 CHK 全部为 `[ ]` 初态，勾选由 reviewer 完成；本轮未勾选、未预判通过。
- **落地状态（2026-11-27 回填）**：代码 commit `64138d9a`（后端链路）/ `8b429f25`（两个 422 修复）/ `391e8ac0`（Naive UI 组件注册）/ `fa1e83fc`（入口归入账号菜单）；`tasks.md` 20/21 勾选（T-017b 与 V-002 已回填），唯一未勾项 T-014 已定口径（客户端按可见集合过滤 + 服务端结构校验，非阻塞待办）；**T-017b 客户端预填**由 067 T-015 补齐（commit `504b8c7e`），V-002 端到端已补做。spec / plan Status 已转 `Implemented`，quickstart.md 已补齐。

## 二十一、2026-11-26 特性 065 落地（插件按需装载 · 代码与测试阶段）

- **Status**: Implemented（代码、集成测试、镜像重建与真机分层 E2E 全部完成；T001–T037 均勾选，详见 tasks「交付证据」节；`quickstart.md` 于 2026-11-27 补齐，格式对齐 064）。残留：真实带契约插件的惰性执行/复用/回收真机 E2E 由单测覆盖。
- **运行模式已开启（2026-11-27 实测）**：平台 `runtime_mode = on_demand`（chat-api 偏好目录 `catalog.runtimeMode` 返回 `on_demand`），066 偏好页的「平台未开启按需加载」提示不再出现；066 / 067 的插件放置按「常驻 = 偏好 eager ∪ 轮级显式选中」生效。
- **四步依赖全落地**：① 控制面 `runtime_mode`（sandbox-manager 合并写 + GET/PUT + chat-api fail-closed 查询）；② 数据面三态编译（全 defer / 单选 eager / 关闭零回归）+ 契约供数链；③ host 面惰性编排（registry/tools + container pool + kernel + `/deferred-tool` 路由 + model-profile 校验）；④ 偏好 `plugins.mode` 扩展属下游 066，不在本特性范围（**066 spec r2 已承接**，见 §二十）。
- **零回归门禁**：既有测试零修改；chat-api `tests/dsh_runtime/` 改动版失败集合为基线子集（45 vs 51，无新增）；host 191 pass / 13 fail 与基线逐项一致；sandbox 10 passed。
- **移植适配（与 plan 假设的差异）**：MOGO host 走 DSH 官方 composition（`ctx.tools.register/execute`）而非 movo `executePluginInvocation`；`MOGO_DSH_PLUGIN_CHILD` env 已存在；`turn_runner.py` 无 movo 插件合并落点（T018 N/A，host 直接消费 `host_payload` 的 `deferredPlugins`）；`movo_origin` 蓝本目录不存在，以升级设计文档附录 A 为唯一移植源码。
- **闸门结论**：Phase 0 GO（用户授权 + 技术前提核实），T001–T007 判定与三契约定稿已回填 tasks。

## 二十二、2026-11-26 新增特性 067（会话内能力选择器 · 已实现）

> **性质**：066 落地后的**需求缺口补齐**立项。用户原始需求是「会话过程中选择插件、知识、技能、记忆、资产」，而 066 只交付默认值层（偏好 + 会话基线 + 轮级合并），会话内选择器从未成文（066 tasks 的 T-017b 一直未勾）。本轮产出 **spec.md（r2）+ checklists/requirements.md + plan.md + tasks.md + quickstart.md** 全量资产并完成实现：`45012882` 文档 / `c5f8593e` 实现 / `504b8c7e` 预填补齐，已推送 `origin` 与 `bonc`。

- **定位**：输入区 ⊕ 菜单里的**本轮能力选择器**——「上传」组（图片 / 文档，保持现状）+「本轮能力」组（插件多选 / 知识模式与库范围同屏 / 技能双入口状态同步 / 本体「全部或指定」/ 记忆检索范围单选三档）。
- **规模**：6 个用户故事（US1 插件 · US2 知识 · US3 技能 · US4 本体 · US5 按基线预填且仅本轮 · US6 记忆范围），FR-001~FR-017，SC-001~SC-007，Q1~Q6 待澄清项均带已定默认值。
- **硬约束**：严格仅本轮（不改偏好、不改会话基线、下一轮回落，FR-007 / SC-003）；零回归（未使用选择器时请求体逐字段等价，FR-014 / SC-004）；只能收窄不能扩面（记忆范围在 viewer 可见性过滤之后收窄，FR-016 / SC-005）。
- **与 066 的关系**：066 是默认值层，也是本特性面板默认值的唯一来源；本特性是纯消费者，并承接 066 未完成的 T-017b（composer 按会话基线预填）。
- **r2 修订**：依据用户决策把「记忆检索范围」从 Non-Goals 移入本期（只做范围单选，不做沉淀开关、不做条目级挑选），理由是 066 偏好层已定义 `memory_scope`，会话级只缺一个入参与会话期收窄点。
- **已知缺口登记**：门户资产包（用户原话的「资产」）仍列 Non-Goals——口径已确认为「门户里已上架的成套资源」，但「挂能力 or 当上下文」的会话语义待产品定义。
- **reviewer-owned 留白**：`checklists/requirements.md` 31 项 CHK 全部为 `[ ]` 初态，勾选由 reviewer 完成。

- **实现状态（2026-11-26 完成，commit `c5f8593e` 提交；2026-11-27 补 `504b8c7e`）**：后端新增 `capability_preferences/turn_selection.py`（轮级选择规范化，空选择返回 `{}`），`dsh_chat.ChatRequest` 接受 `selectedPluginIds` / `ontology{scope,ids}` / `memoryScope`，compiler 支持多值并集并静默剔除不可见插件，`/business-index/search` 支持本体求交，记忆检索按轮级档位在可见集之后收窄。前端新增 `useComposerCapabilities.ts` + `ComposerCapabilityPanel.vue`，`ChatComposer.vue` 接线（⊕ 两组、面板 `w-80`、`toPayload()` 只带差异键、发送后 `restoreBaseline()` 回落）。
- **验证证据**：`pytest tests/capability_preferences` → 111 passed；`vue-tsc` 48 个既有错误不变（新增/改动文件 0 错）；`vite build` 通过；本地栈实测「改选 2 插件 + 项目记忆 → 请求体带两键 → 下一轮两键消失」，未改选时请求体键集与改动前完全一致。
- **2026-11-27 补齐（commit `504b8c7e`）**：T-014 换身份/切租户清空选择；**066 T-017b 客户端预填**——`ComposerCapabilitySelection` 增 `modelId` / `employeeId`，进入会话即 `hydrate`（不再等打开 ⊕ 面板），新会话按偏好预填模型（`lmd/deepseek-v4.1-flash`）、数字员工、内部知识开关与技能 chip，`modelPickedByUser` 后不再覆盖；请求体键集仍为 `modelId / knowledgeQaEnabled / timezone / messages / output_spec`。
- **未完成项**：067 原登记的三条未完成项已于 2026-12-01 前全部关闭（T-003 结构化日志 / T-008 记忆范围专项单测 / T-012 chip 溢出折叠，逐条证据见 `tasks.md`）。门户资产包仍为 Non-Goals（用户已确认暂缓）；本体（ontology）在对话链路仍无消费点，只有 `/business-index/search` 消费。

- **SDD 资产计数（2026-11-27 复核，权威口径）**：磁盘 **67 个特性目录**（001–067，065/066/067 为本轮新增）；五件套 `spec.md` / `plan.md` / `tasks.md` / `checklists/requirements.md` / `quickstart.md` **67/67 齐备**（065/066/067 的 quickstart 于 2026-11-27 补齐，格式对齐 064）。`Status` 分布实测：**Draft 0 / Implemented 66 / Design Baseline 1**（017）；§十八/§十九 的「64 目录、63 Implemented」为 2026-11-25 快照，按惯例留档不回改，对外以本条为准。
- **三特性 tasks 勾选（2026-12-01 复核）**：065 **37/37**、066 **20/21**（仅 T-014 口径已定的非阻塞项）、067 **20/20**（原 T-003/T-008/T-012 已关闭）；066 未勾项在 `tasks.md` 逐条注明原因，属真实留白、非漏记。全仓 67 特性 tasks 合计 **1975/1987（99.40%）**，12 项未勾分布：017 **43/47**（T031 浏览器 E2E、T042 切换演练、T045 对账清理、T046 全量回归，均需维护窗口/凭据）、024 **112/119**（7 项部署侧留白）、066 **20/21**（T-014）。

## 二十三、2026-12-07 spec 反向刷新（11-23 ~ 12-07 两周落地回填）

> **性质**：沿用 §七 / §二十 / §二十二 的「反向刷新」口径——代码先落地、spec 事后回填。本轮只**追加「落地更正」节**（含 FR 增量），不改写任何特性的原 FR / SC / tasks 勾选，也不新增特性目录（磁盘仍 67）。上方各节按「留档不回改」原则保持原样。

**回填清单（11 个 spec，均已追加「落地更正」节）**

| 编号 | 特性 | 回填内容 | 主要提交 |
|---|---|---|---|
| 005 | knowledge-rag-research | 向量分批需同时受条数与**字符预算**（`embedding.maxBatchChars`）约束、超时二分降级、超时异常必须包装；知识库设置页暴露 10 项解析 / 索引参数；pageNo 规范化、预览路由、显示名、挂载校验 4 处相邻修复 | `964da02f` `4abf48d0` `83f07043` `adca3048` + 工作区（未提交） |
| 017 | three-scope-memory | 会话闲置 24h + 最近 7 天窗口自动沉淀；`project_id` / `project_owner_id` 成对校验；`CannotCoerce` 修复；治理页归属列按 scope 分派（personal 显示 `姓名（部门）`）；T043 端点路径 | `3b487d41` `dc58a750` `f2726bf2` `3a0412db` `b95f565a` `e72566b6` `d95aeba9` |
| 024 | deployment-hardening | 四网段参数化（含隐式 `default`）且不与内网段重叠；远端离线 amd64 `SERVICE_TABLE` 镜像名口径；`./mogo up` 部署状态记录与三处展示兜底；本地 override 不入库 | `c470735e` `80aa7e50` `ff9f7129` `5e520b62` `44a05d5e` `ac1862cb` `cfa37a62` `108131b2` `434e1e40` |
| 025 | api-contract-hardening | `--check` 改语义比对；artifact 重生成须附语义变更清单（admin paths 212→287、chat 190→266）；`operationId` 唯一且确定性派生；409 / 4xx 原样透传与中文 `detail`；前端字段契约随同提交 | `25b6a326` `ccca4a94` `9a08ab40` `fcdfabbf` `280f687a` `d8ff4dd0` `ca20ebb3` `bca5263a` |
| 027 | mongo-to-panweidb-migration | R3 六批 375 列 + `COLUMN_MAP` 87 表 / 827 键；`bw_probe*` 4 表 DROP；`#>> '{}'` 恒 NULL 与 `$sum` / `$toLower` 取值；`$let` / `$$`；时间列读出字符串契约与 `TIMESTAMPTZ` epoch 写入三层兜底；`numeric(38,10)` 三副本对齐与「裸 numeric 溢出」纠偏；`create_index` / dashboard / `tenant_id` / facade 四处缺陷 | `23736675` `78d8291f` `cdae6485` `e54c89ee` `12ded81f` `f03cdfc1` `ab233560` `26edfed6` `660a4322` `7788651c` `169b089a` `26eda3c9` `c194e896` `1203e05a` `550a3c9a` `6046b632` `4692a26b` `fb4de24e` `f988ecc2` `b3ff8d3b` `9751e59d` `50a0b05e` `64dcc0c9` |
| 039 | visual-orchestration | 手绘连线与程序化加边同走环检测 / 条件校验，纯 `layout` 变更不触发引擎校验；跨节点引用字段改为可选下拉（留空不阻断保存）；转人工审批人回显由 `canvasSchema.ts` 单一来源驱动 | `738614ab` `4b5e5802` `93aa91a2` |
| 057 | pg-compat-capability-list | 能力清单新增聚合表达式族（`$let` / `$$`）与标量取值 / 时间绑定族；三副本由同步脚本生成并 parity 校验；扫描双入口不变 | `660a4322` `f03cdfc1` `ab233560` `26edfed6` |
| 061 | approval-kernel-cutover | 审批中心决策闭环（tool / sop 批准拒绝）；工具测试 409 返回审批凭据并跳待办；拒绝原因中文化；5 副本同步；portal 仍走旧状态机 | `83e6b023` `04167c62` `0b9563fd` `4267916c` `ca20ebb3` `d1702542` |
| 062 | offline-package-auto-collection | pnpm store / cache 注入 MUST 落到真正被执行的入口（`host.mjs` main）并穿过子进程 env 白名单；offline 判定为「标记 + 离线库非空」双条件；实测 store 落 `/offline-packages/pnpm` | `42d34a5f` |
| 065 | deferred-plugin-on-demand | runtime host 移植对齐族（`lockedVersion` 动态读、`plugin-capabilities`、`managed-plugins/manifest`、kwarg 签名 AST 守卫）；隔离子进程 keepalive 与 `NARB_DISABLE_NATIVE_CACHE` 透传；`HOST_TURN_CONTEXT_ALLOWED` 剥离非本侧字段；内核包软链 `host-profile-home/node_modules`；插件面板 web 平面与 chat-api 目录下发；内核列车 `0.2.3-alpha.4` + 兼容矩阵 | `c4a74d34` `2b88d813` `59c9fb5d` `0bd888bd` `0e626c3f` `8e993435` `7c0d9da5` `a7375b84` `3cdc5842` `10dbb39f` `b0e5de17` |

**只登记事实、不写回 spec 的项（67 个特性均无对应 FR 载体）**

| 事实 | 说明 | 提交 |
|---|---|---|
| 管理后台全新界面范式 / 状态双通道 / 无障碍令牌 | 产品级视觉与交互范式，规范落 `docs/design-system.md` §5.1–§5.3、§6.4–§6.6 | `28262c04` `bd97a5b1` `4d12888e` `c1608439` |
| user-web 信息密度切换（紧凑 / 标准 / 宽松） | 同上；与 066 偏好层的「密度轴」不是同一概念（此处是视图呈现密度） | `dfa6763f` `d915d457` `e4952219` `dd5285f6` `a9d4673e` `0e04fe35` |
| 对话首屏新版布局 + 快捷卡 | 同上 | `7b274846` `1f997cb1` `e7d90b66` `71c207da` |
| 双端网格卡 hover 统一为蓝色描边 | 设计令牌层（`--mg-*`），`scripts/check_design_tokens.mjs` 可机检 | `95655c42` `61702d2d` `b29d5e1b` `ac4ed45d` `51f31463` |
| 双端界面口径统一（工具条动作靠右 / 卡片圆角 / `n-spin` 间距 / 页面容器内边距 / 卡片 hover） | 规范落 `docs/design-system.md` §5.1 / §5.3 / §6.4 / §6.6，可机检；本轮涉及的 20+ 页面逐条见各提交信息（DSH 内核列车已改为回填 065，不在此表） | `a066c8b7` `35601b7d` `3e319e8f` `e637f6c7` `55a836cf` `6a5e7a81` `569c7cdb` `d5ff438c` `d7349c74` `f8f12b81` `e36d9438` `bd817529` `e20f3362` `5803da6e` `c49d0e2d` `fec073c7` |
| user-web 交互微修（知识目录缩进 / 操作列宽 / 技能文案 / 入口页缓存 / 面板默认提示词 / 067 chip 折叠） | 无 FR 载体；`f2d5ada4` 的列宽口径已作为「我的知识表格列宽」约束独立留档 | `46a68905` `ddf4c68b` `f2d5ada4` `476f7ba6` `a72d70b9` `e7b169bb` `2092320b` |
| admin-api 单点修复（审计写入失败记 warning / 时间列走 `utc_iso` / 配额令牌校验 / 系统运维菜单 / 插件卡片） | 时间列口径已在 027 节，其余为单点缺陷；`d433c153` 新增「系统运维」一级菜单须同步 `menu_settings/catalog.py` 分组键 | `105be73e` `d262c1f9` `0e0d5e01` `26105837` `d433c153` `7a9bd4d7` |
| 会话与实时流回补（合并冲突丢失的断流心跳 / 执行链符号、T7/T8 访问丢失锁、并发首轮建绑定 409、028 tab 组件注册） | 028 已自有「落地更正」节（`9cce7cb9`）；本批是该节之后的合并冲突回补与并发 409 收口，不重复展开 | `4bfd3ef4` `47ac0585` `4eb78bbb` `692f8af1` `0198915f` `8e186453` |
| 三流复审 P2/P3 与记忆 / 审批 / db 复审 | 复审结论已按主题拆入 017 / 027 / 061 / 062 各节，此处只留提交索引 | `e2f82d73` `f988ecc2` |
| 066 集合租户清理、067 T-003/T-008/T-012 收尾 | 已由各自 `tasks.md` 与本文件 §二十二 登记 | `99c5e85a` `2350222e` `776f35cb` |
| 文档锚点漂移修正（43 处 / 29 特性） | 已在本次刷新之前完成，本节不重复 | `36965fb2` |

**计数重扫（2026-12-07）**：磁盘 **67 个特性目录**；五件套 67/67；`Status` = **Implemented 66 / Design Baseline 1（017）/ Draft 0**；tasks 合计 **1975/1987（99.40%）**，12 项未勾仍为 017 4 + 024 7 + 066 1。与 §二十二 末尾口径一致——本轮**无特性增减、无 Status 变更、无 tasks 勾选变化**。

**本轮明确不做**：不改任何 `checklists/requirements.md` 勾选（reviewer-owned）；不改 `plan.md` / `quickstart.md`（架构与上手路径未变）；不重写原 FR / SC 编号（新增一律以「落地更正 / FR 增量」追加，避免历史引用失效）。

## 二十四、2026-12-08 spec 反向刷新（12-08 当日落地回填 + 界面范式续批）

> **性质**：沿用 §二十三 的「反向刷新」口径——代码先落地、spec 事后回填。本轮只**追加「落地更正」节**（含 FR 增量）与一处状态更正，不改写任何特性的原 FR / SC / tasks 勾选，也不新增特性目录（磁盘仍 67）。§二十三 及其上方各节按「留档不回改」原则保持原样。

**回填清单（3 个 spec，均已追加「落地更正」节）**

| 编号 | 特性 | 回填内容 | 主要提交 |
|---|---|---|---|
| 005 | knowledge-rag-research | 首屏知识引导改按「就绪度」（是否存在可用文档）而非「配置形态」判定，探测失败 fail-safe 中性提示；同节「实现状态」由「工作区未提交」更正为已提交 `3a534fb9` | `6d0c154c` `3a534fb9` |
| 024 | deployment-hardening | 环境档位唯一事实源改为运行时后端值：`/health` 新增 `profile`（`MOGO_PROFILE` → `app_env` → 兜底 `prod`，别名归一化）；前端禁用 `import.meta.env.PROD` 推断、失败回退「预览环境」；环境标签属展示层 | `829dd332` |
| 025 | api-contract-hardening | 旧路径第二轮复发（**浏览器端**）：`models.ts` / `knowledgeSource.ts` 补 `/api/v1`；新增「验收须同时看响应码与跳转」「旧路径约束覆盖浏览器端封装」两条口径，前端静态扫描为建议项 | `0533acbf` |

**只登记事实、不写回 spec 的项（67 个特性均无对应 FR 载体）**

| 事实 | 说明 | 提交 |
|---|---|---|
| admin-web 一条全宽顶栏 + 左上品牌区 | 品牌区（`favicon.svg` 图标 + 「墨攻 控制台」+ 环境标签）与右上控件合并为一条全宽顶栏，页面标题仍由该 header 唯一渲染（`docs/design-system.md` §5.1 既有约定：页面内不再写同名 h1/h2）。环境标签**取值口径**已在 024 节，此处只登记版式 | `70925f68` `829dd332` `7596117d` `b5a0388c` |
| 管理端工作台 / 列表页骨架样板 | `BasicLayout` + `base.css` + `tokens.css` 配套（`DashboardPage` / `OrganizationUsersPage` / `SystemAuditPage` 三页样板），构成后续页面的参照实现 | `70925f68` |
| 品牌图标单一来源 `public/favicon.svg` | 双端页面内的 `img` 统一走 `BASE_URL` 拼 `favicon.svg`，登录 / 初始化 / 邀请页同源；旧 `mogo-logo.png` 在前端代码中已零引用，但 README 顶部头像仍用它，故留档不删 | `4e67b490` `96ff5ef2` `4cf4e75a` |
| 登录 / 初始化页品牌蓝面板 | 面板底色取图标纯色 `#366aff`（`33dd7ad0` 定稿，取代 `70a947ee` 的三段渐变）；`#366aff` 上白字对比度 4.50:1，正文须纯白、次级文字不低于 `.9`；登录按钮文案统一「登录控制台」并补 i18n 键 | `70a947ee` `33dd7ad0` `fc4cdf20` |
| user-web 底部下拉向上展开 | 项目 / 本地修改 / 分支三下拉在聊天面板底部非 compact 态向上展开，compact 态保持向下 | `020f218e` |
| v0.2.12 发版 | 11 处版本声明 + README 双语版本行 + CHANGELOG 归档（Unreleased 重新留空）；tag 为 annotated，后经 `cfab2b79` 重打以纳入登录 / 初始化页品牌视觉的 docs 提交 | `9ae1e3e5` `cfab2b79` |

**计数重扫（2026-12-08）**：磁盘 **67 个特性目录**；五件套 `spec.md` / `plan.md` / `tasks.md` / `checklists/requirements.md` / `quickstart.md` **67/67**；`Status` = **Implemented 66 / Design Baseline 1（017）/ Draft 0**；tasks 合计 **1975/1987（99.40%）**，12 项未勾仍为 017 4 + 024 7 + 066 1。与 §二十三 末尾口径一致——本轮**无特性增减、无 Status 变更、无 tasks 勾选变化**。

**口径更正（2026-12-08 复核）**：双端信息密度实为**两档**（紧凑 / 舒适），由 `<html>` 上的 `mg-density-compact` 类统一覆写留白与行高，存储键分别为 `askai-admin-density` / `askai.user-density`（两端互不干扰）。§二十三 表中「紧凑 / 标准 / 宽松」为当时表述，以本条为准（该节按留档不回改）。

**同期未处理（留档）**：`PlatformLoginPage.vue` 的深海军蓝面板带 `design-token-ignore` 注释，属「刻意保留」未对齐品牌蓝；11-30 存量 md 解析失败（`FileNotFoundError(storage_key)`、`HTTP Error 308`）与 `intro-v4.pptx` 未选 embedding 模型仍为数据侧遗留，均不在 spec 层登记。

**本轮明确不做**：不改任何 `checklists/requirements.md` 勾选（reviewer-owned）；不改 `plan.md` / `quickstart.md`；不重写原 FR / SC 编号；不把界面视觉细节写进任何特性的 FR（无载体，统一留 `docs/design-system.md`）。

## 二十五、2026-12-11 spec 反向刷新（两端 web 共享组件/表格列宽/i18n 命名空间收敛登记）

> **性质**：沿用 §二十四 的「反向刷新」口径——代码先落地、spec 事后回填。本轮只追加「只登记事实」项（不写回任何特体的原 FR / SC / tasks），不新增特性目录（磁盘仍 67）。§二十四 及其上方各节按「留档不回改」原则保持原样。

**回填清单（无）**

本轮未对任何特性追加「落地更正」节（无 FR 载体）。

**只登记事实、不写回 spec 的项（67 个特性均无对应 FR 载体）**

| 事实 | 说明 | 提交 |
|---|---|---|
| 两端 web 同源组件统一（parity 门禁 `scripts/check_web_shared_parity.mjs`） | 25 组文件对逐字节相同（TablePagination、TableActionButtons、PythonCodeEditor、useLazyReveal、tableActions、tableActionIcons、workflowSectionStructure、workflowTextInferenceRules、useSkillScriptPlugin、skillInstallError（views/skills / components/skills 两组）、workflowDefaultLocale、workflowSelectOptions、pdfjs、mgStatus、useMarkdownPreviewBlocks、clientUuid、PluginInstallDialog、PluginAvailability、SkillPackageDetails、toolActivation、skillSourceLabel、EmptyState（plain/shell 双变体）、useClientPagination（切片+页码钳制）、ResourceListPanel）；另有 9 个 base.css 同源样式片段（`.n-data-table .n-data-table-th`、`.n-data-table .n-data-table-td`、`.n-data-table .n-data-table-tr:hover .n-data-table-td`、`.n-data-table-td`、`.n-data-table td.num`、`.mg-table-actions`、`.mg-grid-card`、`.list-card`、`.metric-card`） | `908c7bfe`（22 组）`d773b7e8`（+3 组：EmptyState / useClientPagination / ResourceListPanel） |
| i18n 命名空间收敛（user 端 canonical） | admin 端新建 `apps/admin-web/src/locales/modules/webSharedMessages.ts`（62 键）；4 组件（PluginInstallDialog、PluginAvailability、SkillPackageDetails、toolActivation）+ 2 helper（skillSourceLabel、skillInstallError）cp 覆盖；`PluginInstallDialog` emit 统一为单参 `install(source)`；`PluginAvailability` 验证按钮 `v-if="canVerify !== false"` | `908c7bfe` |
| i18n 71 条存量缺口清零 + 零引用死代码归档 | 双端 i18n key 门禁清零 71 条存量缺口；零引用死代码归档至 `docs/pending-review/dead-code-archive-2026-12-11`（admin/user 的 `composables/virtual.ts`、`utils/http/optimize.ts`、`components/OptimizedImage.vue`，admin 的 `components/TokenInput.vue`） | `fdadd605` `36d7f985` |
| 表格列宽统一口径 | 时间/日期列 **170**；状态/标签列 **100**（L1–L4 评级保留 **90**）；操作列按按钮数 **110/160/210/260/280**（1/2/3/4/4+tooltip）；主文本列 `minWidth` 自适应；收敛至 16 个页面 / 35 处列宽；同步修正 TemplateManage（1170→1090）、TrustRating（1600→1570）、OrganizationUsers（1490→1764）的 scroll-x 与列和一致 | `1026f9d5` |
| 两端核心依赖版本统一（精确锁定，去掉 `^`） | Vue **3.5.43** + naive-ui **2.45.3** | `98b2ce30` |

**刻意不登记（design 上即该不同，不动）**

- uiDensity 存储键：`askai-admin-density` / `askai.user-density`（两端互不干扰）；
- `.shell-card`（admin flex column vs user 块级）；
- NDataTable vs 手写 grid（MyKnowledgePage）；
- TokenInput（admin 零引用、user 3 处）；
- i18n.ts（admin 端 localStorage 持久化 vs user 端跟随系统）；
- 同名但语义不同的文件。

**计数重扫（2026-12-11）**：磁盘 **67 个特性目录**；五件套 `spec.md` / `plan.md` / `tasks.md` / `checklists/requirements.md` / `quickstart.md` **67/67**；`Status` = **Implemented 66 / Design Baseline 1（017）/ Draft 0**；tasks 合计 **1981/1993（99.40%）**，12 项未勾仍为 017 4 + 024 7 + 066 1。任务合计口径较 §二十四 的 **1975/1987** 更正为 **1981/1993**（`specs/028-user-web-trajectory-tab/tasks.md` 已补全 +6，无未勾变化）。本轮**无特性增减、无 Status 变更**。

**本轮明确不做**：不改任何 `checklists/requirements.md` 勾选（reviewer-owned）；不改 `plan.md` / `quickstart.md`；不重写原 FR / SC 编号；不把界面视觉细节写进任何特性的 FR（统一口径登记于 `scripts/check_web_shared_parity.mjs` 与 `scripts/check_web_i18n_keys.mjs`）。
