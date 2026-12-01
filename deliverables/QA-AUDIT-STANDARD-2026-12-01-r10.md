# MOGO 全量 QA 审计报告（standard 深度）— r10

> 审计对象：`/Users/cooper/Github/mogo`（branch `main`，HEAD `1eef9ccd`）
> 审计时间：2026-12-01 · 环境：colima / `MOGO_PROFILE=test` / `COMPOSE_PROFILES=test,sandbox` / 网关 `http://localhost:3000`
> 审计基线：r8（首轮 standard）→ r9（复核+增量修复）→ **r10（本轮：独立复跑 + 逐特性证据链下钻 + 4 轮生产回归）**
> 使用方式：每个 `- [x]` 为已实测通过项，`- [ ]` 为未达成项并给出原因与证据；**本轮未验证的一律不勾**。

---

## 1. 结论摘要

**本轮回答的用户断言**：「specs 下所有特性全流程已就绪，可进入 PR 评审与版本发布——库能力、生产接线与治理资产齐备」。

| 维度 | 结论 | 关键证据 |
|---|---|---|
| 库能力（代码+测试） | **达成** | 四服务 6267 passed（1891+4242+70+64），仅 5 项环境性失败 |
| 生产接线（colima 真实栈） | **达成** | 13 容器全 `1eef9ccd` healthy，4 轮回归 34/34 |
| 治理资产 | **达成** | 6 守卫 rc=0，版本 11 处一致，kernel 5 副本同 md5 |
| SDD 文档可追溯性 | **未完全达成** | 锚点缺失 51→23（本轮修 28），checklists 193 项未评审留痕 |
| 发布前置 | **未闭合** | openapi 三份 artifact 与实现不一致（`--check` rc=1，CI 必红） |

**判定**：可以进入 PR 评审；**不宜直接宣布版本发布就绪**——除非接受 CI 契约门禁转红并补齐文档债。

---

## 2. D1 — SDD 逐特性就绪度（67 个特性）

### 2.1 资产与流程计数

- [x] 特性目录 67 个（`specs/001`–`067`），无空目录、无编号断档
- [x] 五件套（spec/plan/tasks/quickstart + `checklists/requirements.md`）**67/67 齐备**
- [x] 任务完成度 **1975 / 1987 = 99.40%**
- [x] 未勾 12 项集中在 3 个特性，且**均有文档化原因**（非静默遗漏）：
  - `017-three-scope-memory` 4 项 — 演练类，需真实环境
  - `024-deployment-hardening` 7 项 — 远端维护窗口/异地机房动作
  - `066-session-capability-preferences` 1 项 — 口径已定、不阻塞
- [x] Status 分布：**66 Implemented + 1 Design Baseline**（`017`，决策已闭环）

### 2.2 本轮新增下钻：文档引用 → 实现锚点存在性

对每个 spec 的 `spec.md` / `plan.md` / `quickstart.md` 抽取反引号内的仓库路径，逐条核对文件是否存在：

- [x] 首次扫描：67 特性、**51 条锚点指向仓库中不存在的路径**（涉及 29 个特性）
- [x] 分类：`docs/` 前缀错误 15 条 / 目录迁移 17 条 / 全仓无同名文件 19 条
- [x] 已修 **28 条**（详见 §7），剩余 **23 条** 见附录 A
- [ ] 剩余 23 条锚点仍指向不存在路径（涉及 15 个特性）——属**文档-实现漂移**，需特性 owner 判定是改名、合并还是从未落地

### 2.3 本轮新增下钻：需求评审清单（checklists）留痕

- [x] 67 个 `checklists/requirements.md` 全部存在，条目合计 **1155**
- [ ] **193 条未勾选**，涉及 **12 个特性**，其中 **11 个特性 0 勾**（清单生成后从未执行/未回填）：

| 特性 | 已勾 | 未勾 |
|---|---|---|
| 003-document-ingestion-delivery | 0 | 20 |
| 004-skillhub-lifecycle | 0 | 18 |
| 005-knowledge-rag-research | 0 | 17 |
| 006-position-rbac-admin | 0 | 17 |
| 056-unified-approval-kernel | 0 | 14 |
| 057-pg-compat-capability-list | 0 | 7 |
| 058-identity-pricing-quota-consistency | 0 | 7 |
| 059-fail-closed-cross-service | 0 | 7 |
| 063-asset-approval-center-merge | 17 | 1 |
| 065-deferred-plugin-on-demand | 0 | 26 |
| 066-session-capability-preferences | 0 | 28 |
| 067-composer-capability-picker | 0 | 31 |

> 说明：`066` 的 28 项在 r8 已登记为 reviewer-owned 留白；本轮把同一事实扩展到 **12 个特性 / 193 项**，属新发现。
> 更正记录：本轮初查曾用 `grep -E '\[ \]'` 得到 202 项，该写法在 ERE 中把 `[ ]` 当字符类，判为误报，已用 `(?m)` 正则重算为 193。

### 2.4 仓库卫生

- [ ] `apps/admin-web/src/views/projects/ProjectsPage.vue.pending-review` **被 git 跟踪**（HEAD 内），是历史会话按「不删文件」纪律留下的痕迹；工程内 0 引用，故不阻塞构建，但 `.pending-review` 后缀文件入库属卫生问题
- [x] 该文件不影响 `vue-tsc`（0 error）与 `vite build`（成功）

---

## 3. D2 — 治理与一致性守卫

- [x] `check_uuid_hex_usage.py` rc=0
- [x] `check_fail_open_patterns.py` rc=0
- [x] `check_default_tenant_literals.py` rc=0
- [x] `check_common_sync.py` rc=0
- [x] `check_pg_compat_cursor_methods.py` rc=0
- [x] `check_pg_compat_pipeline_stages.py` rc=0
- [x] 版本声明 **11 处全部 `0.2.10`**（双端 package.json、双 pyproject、三 main.py、MCP_CLIENT_VERSION、三份 openapi）
- [x] `approval_kernel.py` **5 个副本 md5 全等**（`3b9f9721bc84cae00171023a752bb7a8`：common / 三服务 app/common / chat-api app/governance）

---

## 4. D3 — 服务层测试与前端构建

| 检查项 | 结果 | 判定 |
|---|---|---|
| admin-api 全量 pytest | **1891 passed** | [x] |
| chat-api 全量 pytest | **4242 passed / 1 failed / 1 skipped**（99.05s） | [x] 见下 |
| sandbox-manager 全量 pytest | **70 passed** | [x] |
| document-parser 全量 pytest | **64 passed / 4 failed / 7 skipped** | [x] 见下 |
| admin-web `vue-tsc --noEmit` | exit=0，0 error | [x] |
| user-web `vue-tsc --noEmit` | exit=0，0 error | [x] |
| admin-web `vite build` | 成功（8.73s） | [x] |
| user-web `vite build` | 成功（11.77s） | [x] |
| user-web `test:*` 脚本 | **17/17 PASS** | [x] |

单项失败判定（均为环境性，非代码缺陷）：
- [x] chat-api `test_task_runner::test_isolated_runner_loads_task_local_dependency_on_later_call` — venv 由 uv 创建、无 `python -m pip`，测试无法装依赖
- [x] document-parser 4 项 OCR 用例 — `import pytesseract` ModuleNotFoundError（缺二进制依赖）
- [x] 上述 5 项与 r9 完全一致，无新增失败，无 flaky 复现

---

## 5. D4 — API 契约资产（发布阻塞项）

- [x] `tools/openapi/generate.py --check` 门禁逻辑已修正（先比对后写，不再"先覆盖再比对"恒真）
- [ ] **admin-api / chat-api / document-parser 三份 artifact 与当前实现不一致**（`--check` 全部 rc=1）
- [x] 本轮未改写 artifact（`git status` 对 `specs/025*/openapi/` 为 0 变更），保持可审状态
- [ ] `.github/workflows/quality-gate.yml:592` 逐服务跑 `--check` → **修好门禁后 CI 必然转红**

> 决策：`--all` 重生成实测产生 80143 insertions / 43749 deletions（`sort_keys` 全文件重排，不可审），故不在此轮生成；须由用户决定"接受大 diff 重生成"还是"分服务、分 commit 重生成"。

---

## 6. D5 — colima 生产栈多轮回归（34 项/轮）

回归脚本 `smoke.sh` 覆盖：网关健康、admin/user 登录、15 条 admin 端点、6 条用户端端点、deployment 版本口径、容器面。

- [x] **第 1 轮（审计开始时现状栈）**：32/33 — 唯一失败项 `业务镜像 tag=1eef9ccd 期望 11 实得 0`
- [x] 该失败经查为**真实部署漂移**：容器镜像为 `d1702542`（HEAD 的祖先提交），`.env` 亦为 `d1702542`，而 git HEAD 为 `1eef9ccd` → 运行栈落后代码 2 个提交
- [x] 发现口径缺陷：`deployment.version` 取自宿主 `.movo-runtime/deployment.json`（记录文件），**不等于运行镜像**；observer 服务层 `versionMismatch` 已如实报 11 项（未假绿），但旧冒烟只看记录字段会误判"已部署 HEAD"
- [x] 已给冒烟加固：新增 `observer 镜像不匹配数 = 0` 断言（严格口径）
- [x] 已修正容器名匹配（重建后容器名带 hash 前缀，`^mogo-` 会漏计）
- [x] **第 2 轮（栈重建到 `1eef9ccd` + `make env-sync-tag`）**：**34/34**
- [x] **第 3 轮（13 容器 `docker restart`）**：**34/34**（全部健康 ~40s）
- [x] **第 4 轮（`./mogo up --force-recreate` 全量编排）**：**34/34**
- [x] 4 轮均验证：13 容器 healthy、11 业务镜像 tag 全 `1eef9ccd`、`observer 镜像不匹配数=0`

### 6.1 本轮操作事故（如实登记，非产品缺陷）

- 审计中误执行 `./mogo`（无参默认 `up`）并接 `| head -30`，SIGPIPE 打断编排，留下 `Created` 状态的残留容器；随后的 `./mogo up` 报
  `dependency failed to start: container ... has no healthcheck configured`。
- 核查结论：该容器 `Config.Healthcheck` **存在**（inspect 确认），手动 `docker start` 正常，健康检查可达 → 报错为 compose 对"未启动残留容器"的**误导性信息**，根因是我方中断，已恢复并重跑全绿。
- 建议（不属本轮修复范围）：compose 编排中断后的恢复提示可优化。

---

## 7. 本轮修复清单（28 条文档锚点，43 文件，纯路径替换 72 增/72 删）

类别 A：`docs/` 前缀错误 → 根目录事实源（43 处 / 29 文件）
- [x] `docs/MOGO-AgentOS整合方案.md` → `MOGO-AgentOS整合方案.md`
- [x] `docs/MOGO-StaffDeck整合方案.md` → 同名根文件
- [x] `docs/MOGO-Web应用集成方案.md` → 同名根文件
- [x] `docs/pg-compat-capability-baseline.md` → 同名根文件
- [x] `docs/error-codes-v2.md` → 同名根文件

类别 B：目录迁移（16 处 / 10 文件）
- [x] `services/admin-api/app/api/endpoints/` → `app/api/routes/`（admin-api 无 `endpoints/` 目录）
- [x] `deploy/docker-compose.yml` → `docker-compose.yml`（compose 在仓库根）
- [x] `tests/test_approval_kernel.py` → `tests/governance/test_approval_kernel.py`
- [x] `views/portal/PortalApprovalPanel.vue` → `views/approvals/PortalApprovalPanel.vue`
- [x] `enterprise_capabilities/browser/engine/turn_recovery.py` → `app/dsh_runtime/turn_recovery.py`

类别 C：缺失前缀/改名（10 处）
- [x] `services/organization_skill_feedback.py` → `services/admin-api/app/services/organization_skill_feedback.py`
- [x] `services/chat-api/enterprise_capabilities/` → `services/chat-api/app/enterprise_capabilities/`
- [x] `services/admin-api/app/deps.py` → `app/api/deps.py`
- [x] `services/admin-api/app/{skill_lifecycle,tenant_registry}.py` → `app/services/...`
- [x] `tests/test_im_gateway_fail_closed.py` → `tests/test_im_gateway_bindings_fail_closed.py`

验证：修复后重跑锚点扫描，缺失 51 → **23**；所有替换为纯文本路径（无 Markdown 链接形态），`git diff --stat specs/` = 43 files / 72+/72-。

---

## 8. 保留项与发布建议

### 必须处理（发布前）
- [x] openapi 三份 artifact 与实现不一致 → **已重生成并提交**（R11，见 §9；现三服务 `--check` rc=0）
- [x] chat-api `/plugin-ui/{path}` 的 6 个 operationId 随机重复 → **已修**（R11，拆成 6 个显式装饰器）
- [x] chat-api 并发首轮建绑定的 `DuplicateKeyError` 漏成 500 → **已修**（R11）

### 建议处理（PR 评审内消化）
- [ ] 剩余 23 条文档锚点漂移（附录 A）
- [ ] 193 项 checklists 未评审留痕（12 特性）
- [ ] `ProjectsPage.vue.pending-review` 入库卫生问题

### 已确认无需处理
- [x] chat-api 1 项 / document-parser 4 项失败均为依赖缺失的环境问题，代码侧无缺陷
- [x] 12 项未勾 tasks 均有文档化真实原因，非遗漏

### 发布建议
| 场景 | 建议 |
|---|---|
| 进入 PR 评审 | **可以**（功能与回归证据充分；R11 已把契约确定性与并发缺陷修净） |
| 打 tag 发布 | **不建议**（本轮结论：走 PR 评审；两份 artifact 变更量大，需人工过一遍变更清单） |
| 对外宣称"67 特性全流程就绪" | **不建议**，应表述为"资产齐备、193 项评审留痕待补" |

---

## 9. R11 收尾：openapi 契约落地与两处 chat-api 缺陷修复

### 9.1 openapi 契约落地（4 个 commit，按用户选择"整体重生成 + 分服务分 commit + 变更清单"）

| commit | 内容 | 校验 |
|---|---|---|
| `25b6a326` | `fix(tools)`: `tools/openapi/generate.py --check` 改为语义比对 | 原实现逐字节比对，document-parser 仅因 artifact 缺末尾换行即 rc=1；语义比对后仍如实报真实差异 |
| `ccca4a94` | `chore(openapi)`: 重生成 admin-api artifact | paths **212→287**（+76 端点 / −1：`/traffic-allocations/projects/{project_id}` 实现已只保留 `/policy`）；schema +38 / −1（`ProjectPayload`），5 个已有 schema 字段变更 |
| `9a08ab40` | `chore(openapi)`: 重生成 chat-api artifact | paths **190→266**（+76 端点）；schema +25，6 个字段变更 |
| `fcdfabbf` | `docs(openapi)`: `deliverables/OPENAPI-ARTIFACT-REFRESH-2026-12-01.md`（288 行语义变更清单） | 供 PR 逐条评审 |

校验结果：`$ref` 悬空 0（admin 151 / chat 128 / doc 16）；`info.version` 三份均保持 `0.2.10`；现三服务 `--check` 全部 rc=0。

### 9.2 重生成暴露的真缺陷：chat-api operationId 非确定性（`280f687a`）

`services/chat-api/app/api/endpoints/dsh_plugin_ui.py` 用
`@router.api_route("/{path:path}", methods=["GET","HEAD","POST","PUT","PATCH","DELETE"])`
为 6 个方法注册**一条**路由。FastAPI 默认 `generate_unique_id` 对 `route.methods`（**set**）取 `list(...)[0]`，于是 `/plugin-ui/{path}` 的 6 个 operationId 全部随机共享同一个名字：

- 实测同代码多次生成分别得到 `..._get` / `..._patch` / `..._head`，`--check` 在 rc=0/1 之间抖动
- 同时违反 OpenAPI operationId 唯一性（6 个操作同名）

修复：改为 6 个显式装饰器（`@router.get/head/post/put/patch/delete`），功能等价、handler 逻辑不变，未改全局 `generate_unique_id_function`（避免改动全部 operationId）。

验证：本地连续 3 次生成逐字节一致；运行栈容器内 `app.openapi()` 统计 **304 个 operationId 全唯一、重复项 0**，`/plugin-ui/{path}` 6 个方法 operationId 各自独立；`tests/dsh_runtime -k "plugin_ui or plugin_page or dsh_plugin"` 24 passed。

### 9.3 并发首轮建绑定漏 500（`692f8af1`）

同一会话上两个并发首轮同时走"无绑定 → 建首个绑定"分支时，唯一索引 `one_current_kernel_binding_per_conversation` 只放行一个创建者。失败方在 `runtime_coordinator.create_binding` 内被 dispose 掉自己的 Kernel session 后**原样 re-raise `DuplicateKeyError`**，而 `chat_service.prepare_turn` 未捕获 → 直接漏成 500。

修复方式为按该用例 docstring 的设计意图处理：捕获 `DuplicateKeyError` 后重解析胜者的 binding 继续本轮（该 binding 取自库，故 `binding_is_new=False` 使其走既有 `restore` 注册路径）；若仍解析不到则抛 `ConversationBusyError`（既有 409 语义）。

对照实测 `test_concurrent_first_turns_on_never_bound_shared_session_do_not_500`：

| 版本 | 重复运行 | 失败次数 |
|---|---|---|
| 未修复（`git show HEAD~…` 还原） | 25 次 | **5 次** |
| 修复后 | 25 次 | **0 次** |

回归：该文件 11 passed（带 `MONGODB_URI` 时不再 skip）；`tests/dsh_runtime` **679 passed**；chat-api 全量 **4242 passed / 1 failed / 1 skipped**（失败仍为既有环境性 pip 用例，与基线一致）。

### 9.4 colima 生产栈回归（3 轮 × 34 项，全绿）

镜像与容器统一到 `692f8af1`（`./mogo build` + `COMPOSE_PROFILES=test,sandbox ./mogo up --force-recreate` + `make env-sync-tag`，11 行业务镜像同步）：

| 轮次 | 场景 | 结果 |
|---|---|---|
| 1 | 全量重建并重新编排 | **34/34** |
| 2 | 13 容器 `docker restart` | **34/34** |
| 3 | `--force-recreate` 再次全量编排 | **34/34** |

每轮同时校验：13 容器 healthy、11 个业务镜像 tag = HEAD、`deployment.version` = HEAD、observer 镜像不匹配数 = 0、admin/user 登录与核心端点 200。

运行时定向验证（本轮改动专属）：

| 探测 | 结果 | 判定 |
|---|---|---|
| `GET/HEAD/POST/PUT/PATCH/DELETE /askai-api/plugin-ui/probe-test` | 全部 **403** | 路由已注册、鉴权生效（405 才是未注册） |
| `OPTIONS` / `TRACE` 同路径 | 全部 **405** | 对照组，证明探测能识别未注册方法 |
| 容器内 `app.openapi()` | 304 operationId 全唯一、`info.version=0.2.10` | 契约确定性与版本口径一致 |

### 9.5 提交边界

本轮共 6 个 commit（`25b6a326`、`ccca4a94`、`9a08ab40`、`fcdfabbf`、`280f687a`、`692f8af1`）。R8/R9 的 33 项修复与 43 个 specs 锚点修复**仍未提交**，留在工作区待定夺；`deliverables/` 报告未跟踪。

---
## 附录 A — 剩余 23 条锚点缺失（需特性 owner 判定）

| 特性 | 文件 | 引用路径 | 推断 |
|---|---|---|---|
| 003 | spec.md | `apps/user-web/src/components/chat/useComposerAttachments.ts` | 组件改名（现为 `ComposerAttachmentMenu.vue`） |
| 005 | spec.md | `services/personal_knowledge/errors.py` | 路径简写 |
| 010 | spec.md | `tools/pdf.py` | 简写（实际 `services/chat-api/app/tools/pdf.py`） |
| 022 | quickstart.md | `services/{admin,chat}-api/.env` | 服务级 `.env` 设计未落地 |
| 022 | quickstart.md | `.../routes/sso.py`、`app/security/audit.py` | 与 `auth.py` 合并或未落地 |
| 022 | quickstart.md | `.github/workflows/{ci-security,release}.yml` | 实际为 `quality-gate.yml`、`container-release.yml` |
| 023 | quickstart.md | `deploy/grafana/.../platform-overview.json`、`alert-history.json` | 实际为 gold-signals/business-metrics/slo-overview/troubleshooting |
| 028 | spec.md | `docs/user-web-复用dsh-web会话能力-方案.md` | 全仓不存在 |
| 034 | spec.md | `scripts/drill/credential_key_rotation.py` | `scripts/drill/` 下仅有 4 个 `.sh` |
| 038 | spec.md | `tools/service.py` | 简写 |
| 042/049/064 | spec/plan | `apps/admin-web/src/views/projects/ProjectsPage.vue` | 已由 064 合并进 `views/organizations/TrafficAllocationsPage.vue` |
| 056 | plan.md | `governance/approval_kernel_types.py`、`tests/test_approval_kernel_concurrency.py` | 类型并入 `approval_kernel.py`，并发用例并入现有测试 |
| 057 | plan.md | `app/core/pg_compat_manifest.py` | 实际 `app/core/pg_compat.py` |
| 058 | plan.md/quickstart.md | `token_usage/dispatcher_dlq.py`、`services/common/shared_constants` | 未单列文件 |
| 059 | quickstart.md | `docs/fail-open-exemptions.md` | 全仓不存在 |
