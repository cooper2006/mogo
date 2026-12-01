# MOGO 全量 QA 审计报告（standard 深度 · r9 复核轮）

- 审计时间：2026-12-01（r9 = r8 修复后的独立复核轮）
- 仓库 / 分支 / HEAD：`/Users/cooper/Github/mogo` · `main` · `1eef9ccd`
- 生产环境口径：**colima**（`docker context show = colima`），`MOGO_PROFILE=test` + `COMPOSE_PROFILES=test,sandbox`
- 方法：SDD 资产脚本化清点 → 治理守卫批量跑 → 四服务 pytest 全量 + 双端 `vue-tsc`/`vite build`/17 个前端脚本 → colima 生产栈 `--force-recreate` 重建 + 3 轮回归（33 项/轮）→ 缺陷修复并回归验证
- 勾选约定：`[x]` 本轮实测通过并留有证据；`[ ]` 未通过或未验证，**括号内写明原因**，不做假通过

---

## 1. 结论摘要

- 本仓 SDD 侧是齐的：67 个特性目录、五件套（spec/plan/tasks/quickstart/checklists）67/67、tasks 勾选 **1975/1987 = 99.40%**、Status 66 Implemented + 017 Design Baseline、版本 11 处统一 `0.2.10`、6 个治理守卫全绿、`approval_kernel.py` 4 个源码副本同 sha。
- 服务层：admin-api **1891 passed**、sandbox-manager **70 passed**、chat-api **4242 passed / 1 failed（环境性，venv 无 pip）**、document-parser **64 passed / 4 failed（OCR 依赖缺失）/ 7 skipped**；双端 `vue-tsc` 0 error、`vite build` 成功、user-web 17 个 `test:*` 脚本全过。
- colima 生产栈 13 容器统一 `1eef9ccd`，`--force-recreate` 重建后 3 轮回归各 **33/33 全绿**（含登录、15 条 admin 端点、6 条用户端端点、版本口径、容器健康面）。
- 本轮修复 **11 项**（其中 5 项为真实运行时缺陷，6 项为陈旧断言/工具缺陷），chat-api 失败数由 r8 的 12 降到 **1**（纯环境性）。
- **不构成"全绿可发布"**：`tools/openapi/generate.py --check` 的假通过已修，随即暴露三份 openapi artifact 与实现**全部不一致**；该门禁一修好 CI（`quality-gate.yml:592`）就会红，契约重生成必须作为发布前置。另有 2 个组织管理组件仍未接线（产品决策项）。

---

## 2. 审计范围（逐条勾）

### 2.1 D1 SDD 特性就绪度

- [x] 特性目录数 = 67（`ls -d specs/*/ | wc -l`）
- [x] `spec.md` 67/67
- [x] `plan.md` 67/67
- [x] `tasks.md` 67/67
- [x] `quickstart.md` 67/67
- [x] `checklists/requirements.md` 67/67（r8 记为 7 个缺口的 K7 项本轮实测已补齐）
- [x] tasks 勾选 1975 done / 12 open（`grep -h '^- \[x\]'` 与 `'^- \[ \]'`，分母 1987）
- [x] Status 口径：66 × `Implemented` + 1 × `**Design Baseline — 决策已闭环**`（017）
- [ ] 017 的 4 项未勾任务（43/47）：T031 浏览器 E2E（需凭据+起服）、T042 切换演练（需维护窗口）、T045 对账清理（依赖 T042）、T046 全量回归 B/C 组 —— **未验证：属演练类任务，本轮无维护窗口与双机房条件**

### 2.2 D2 治理守卫与一致性

- [x] `check_uuid_hex_usage.py` （exit 0，存量主键 79 处基线内、允许场景 57 处）
- [x] `check_fail_open_patterns.py`（exit 0）
- [x] `check_default_tenant_literals.py`（exit 0）
- [x] `check_common_sync.py`（6 modules × 3 services 同步）
- [x] `check_pg_compat_cursor_methods.py`（supported=7 / unsupported=2 均登记）
- [x] `check_pg_compat_pipeline_stages.py`（exit 0）
- [x] `approval_kernel.py` 源码副本 4 处 sha 全 `2feabf740e4d0dea`（`.venv/site-packages` 两处为安装残留，非源码副本）
- [x] 版本声明 11 处全 `0.2.10`：`apps/{admin,user}-web/package.json:4`、`services/{admin,chat}-api/pyproject.toml:3`、`admin-api/app/main.py:149`、`chat-api/app/main.py:69`、`document-parser/app/main.py:31`、`chat-api/app/services/mcp_streamable_http.py:23`、`specs/025-*/openapi/*.json:6` × 3

### 2.3 D3 服务层测试与前端校验

- [x] admin-api：**1891 passed**（`ASKAI_ADMIN_MONGODB_URI=mongodb://127.0.0.1:27017 venv/bin/python -m pytest -o addopts='' -q`）
- [x] sandbox-manager：**70 passed**
- [x] chat-api：**4242 passed / 1 failed / 1 skipped**（109.78s）
  - [ ] 唯一失败 `tests/execution_isolation/test_task_runner.py::test_isolated_runner_loads_task_local_dependency_on_later_call` —— **环境性**：该 venv 由 uv 创建、`python -m pip` 不存在（实测 `No module named pip`），用例需要 pip 装依赖
- [x] document-parser：**64 passed / 4 failed / 7 skipped** —— 4 项失败全为 OCR 依赖缺失（实测 `import pytesseract` → ModuleNotFoundError），属环境性
- [x] admin-web：`vue-tsc --noEmit` 0 error；`vite build` 成功（11.13s）
- [x] user-web：`vue-tsc --noEmit` 0 error；`vite build` 成功（13.20s）；17 个 `test:*` 脚本全过
- [x] 串跑隔离复核：`tests/dsh_runtime tests/employees` **722 passed**（修复前该目录串跑 5 failed，见 §4.9）

### 2.4 D4 API 契约资产

- [x] `tools/openapi/generate.py --check` 的**假通过缺陷已修**（历史实现先覆盖 artifact 再比对，见 §4.11）
- [x] 修复后真实比对结果：admin-api、chat-api、document-parser **三份 artifact 均与实现不一致**（rc=1），artifact 未被改写（`git status` 0 变更）
- [ ] 三份 artifact 重生成并提交 —— **未执行，有意保留**：本次试跑 `--all` 产生 80143 insertions / 43749 deletions（`sort_keys` 全文件重排），不可人工审查；且生成器对 chat-api 在 `--all` 路径下未打印路径数（单独 `--check` 正常）。该 diff 需要单独一轮"契约重生成"评审
- [x] 契约门禁影响面已定位：`.github/workflows/quality-gate.yml:592` 逐服务跑 `--check` → **修好后 CI 必然变红**，发布前必须先重生成或暂时显式豁免

### 2.5 D5 生产接线（colima 三轮回归）

每轮同一套 33 项检查（`smoke.sh`）：

- [x] 第 1 轮（现状栈）：**33/33**
- [x] 第 2 轮（`COMPOSE_PROFILES=test,sandbox ./mogo up --force-recreate` 后）：**33/33**
- [x] 第 3 轮（13 容器 `docker restart` 后）：**33/33**
- [x] 覆盖项：gateway `/health`、`/admin/`、`/`；admin 登录（token 320 字符、tenantId `org-0139d0e31290b324f569e17ffa03e94c`）；用户端登录（userId `01a1a59dd5f8dcc964c01d2891c64c31`、tenant 与 admin 一致）；15 条 admin 端点（topic-admission 4 条 + `POST /test`、position-roles、directory 2 条、presentation、knowledge source、hooks rules、dsh-plugins、deployment status、models instances/providers、skills、employees）；6 条用户端端点（skills/selectable、sessions、memories、me/capability-preferences、dsh-plugins personal 2 条）；`deployment.version = 1eef9ccd`；13 容器 healthy、11 个业务镜像 tag 全 `1eef9ccd`

---

## 3. 与 r8 的差异（本轮把哪些"疑似"改判了）

| r8 登记 | r9 结论 | 依据 |
| --- | --- | --- |
| P1 会话撤权缺终止帧（2 项 session_live 失败） | **误判 → 实现正确，helper 有竞态** | scratch 探针实测 revoked→EOF 仅 51ms、`tail_is_revoked=True`；`_read_until` 用 `queue.get()` 与 `done.wait()` 赛跑，EOF 先到即判失败 |
| P2 dsh tool loop 4≠3 | **策略演进 → 陈旧断言** | `app/dsh_runtime/profile/enterprise_approval_policy.py:14` 明确 http/mcp 一律免审批，`371c98fb`(2026-11-12) 引入，晚于测试（`437aa5a1`，2026-10-03）；同仓 `tests/api/test_approval_initiator_scoping.py:114` 已记录该策略 |
| P2 写作规范提示词不随语言切换 | **已修**（接线 `style_skill_locale`） | `app/services/skills.py` `_compile_style_skill_md` |
| P1 技能包依赖未就绪仍 enabled / 升级推进 | **已修** | `app/services/skill_packages/installer.py` 新增 `requires_environment`、升级改 `pending_package` |
| P3 flaky `test_shared_binding_rotation` | **降级为"曾观察到"** | 单文件 3/3 通过；`tests/dsh_runtime` 串跑 722 passed（含 boundary 修复后） |
| P3 测试漂移 `test_session_list_scope` | **已修**（附 git 证据） | `f172584d` 恢复显式 `access`/`participant_count`，`ba1a07f5` 写入 `"access": access` |
| P2 契约资产未重生成 | **保留并升级为 P1** | 本轮证明 `--check` 是假通过；真实漂移确认，且 CI 门禁会随之变红 |
| P2 4 个组织组件未接线 | **保留** | `DepartmentImportDialog`、`InviteHistoryPanel` 全仓 0 引用；`InviteMemberDetail`/`InviteHistoryRow` 仅被孤儿互相引用 |

---

## 4. 本轮修复清单（11 项，逐条附证据）

1. [x] **`_read_until` EOF 竞态**（`services/chat-api/tests/api/test_session_live.py`）—— 改为 `asyncio.wait({queue.get(), done.wait()})` 先到先判，不再把正常 EOF 当失败。
2. [x] **`ensure_assistant_terminal` 不可恢复失败**（`app/dsh_runtime/conversation/repository.py`）—— 行不存在时原实现抛 `LookupError`，导致被拒准入的会话后续每次 `prepare_turn` 永久失败；改为 no-op 返回。
3. [x] **内网 host 被宿主代理劫持**（`app/dsh_runtime/transport.py`）—— 两处 `httpx.AsyncClient` 补 `trust_env=False`。
4. [x] **写作规范提示词语言**（`app/services/skills.py`）—— `_compile_style_skill_md` 接入 `app.services.style_skill_locale`（`source_style_language` / `style_body_language_instruction` / `style_description_fallback`）；确认 `skill_style_generation.py`/`skill_contracts.py`/`skill_template_generation.py` 全仓零引用（孤儿重构残留，不动）。
5. [x] **技能包依赖未就绪即启用**（`app/services/skill_packages/installer.py`）—— 新增 `requires_environment`（依据 `DEPENDENCY_FILES = {requirements.txt, package.json, apt-packages.txt}`），带依赖的新装个人技能落 `enabled/is_active=False` + `package_requires_environment=True`。
6. [x] **升级绕过就绪门**（同上）—— 带依赖的新版本不再覆盖活跃行，改写 `pending_package = {digest, fields}` 交给 `readiness.promote_if_ready`。
7. [x] **`test_session_list_scope` 陈旧快照**（`tests/api/test_session_list_scope.py:205-206`）—— 断言由 `"access" not in mine_wire` 改为 `mine_wire["access"] == "owner"`、`mine_wire["participant_count"] == 0`（git 证据见 §3）。
8. [x] **step5 审批 e2e 与免审批策略冲突**（`tests/dsh_runtime/test_step5_dsh_tool_e2e.py`）—— 写工具由 `source="http"` 改为 `source="internal"` + `capability_ref="org.approval.write@v1"`（不在 `UNAPPROVED_CAPABILITIES`），既符合现行策略又保住审批闭环覆盖；`_tool()` 增 `capability_ref` 形参。结果 **3 passed**。
9. [x] **`boundary.get_db` 被测试补丁永久污染**（`app/employees/boundary.py:15,49,81`）—— `from app.core.db import get_db` 改为 `from app.core import db as db_module` + 调用点 `db_module.get_db()`。根因实测：`test_gate_plan_wiring.py` 在 monkeypatch 窗口内首次 import `app.employees.boundary`，模块级引用被绑定成 `lambda: object()`，undo 只还原 `app.core.db.get_db`。修复前 `tests/dsh_runtime` 串跑 5 failed（`'object' object has no attribute 'chat_sessions'`），修复后 **722 passed**。
10. [x] **`test_runtime_host_e2e` 陈旧异常类型**（`tests/dsh_runtime/test_runtime_host_e2e.py:26,171`）—— host 的 `session ... not live` 自 `555bd2e0` 起归为 `DshAffinityError`（可恢复，coordinator 走 seed 重建），断言由 `DshTransportError` 改为 `DshAffinityError`，保留 `match="not live"`。该文件 **1 passed**。
11. [x] **OpenAPI 门禁假通过**（`tools/openapi/generate.py`）—— `--check` 分支前移到写文件之前（`_run_service` 顶部），避免"先覆盖 artifact 再比对"。修复后 `--check` 对 admin/doc/chat 均真实返回 rc=1 且不改写 artifact。

> 另有 r8 轮已落地的 11 项前端/后端修复（`mainId→tenantId` 系列、`bindMessageId`、`PresentationSettingsPanel`、`PositionRolesPage` 回填授权、`ExternalSearchSettingsPage` 脏字段、`directory.ts` 6 函数、`admin-api router.py` 重复注册、`dsh_chat.py` 重绑守卫、契约断言等）继续保留在工作区，本轮复跑无回归。

---

## 5. 保留项与发布建议（诚实登记）

- [ ] **P1 契约资产**：三份 openapi artifact 与实现不一致（admin 212→287 路径、chat 190→266、doc 有差异），且 `--check` 已修真、CI 会因此变红。**发布前必须**：单独一轮重生成 + 评审（建议先让生成器确定性，再提交；本次试跑 8 万行不可审）
- [ ] **P1 环境性阻塞**：chat-api 1 项需 pip、document-parser 4 项需 `pytesseract`，本地 venv 不带 pip/OCR 依赖 → 这两处**不能算代码通过**，需在带完整依赖的 CI 镜像里复跑确认
- [ ] **P2 功能未接线**：`DepartmentImportDialog`、`InviteHistoryPanel` 全仓 0 引用（另 2 个仅被孤儿引用）—— API 层齐备，UI 入口属产品决策
- [ ] **P2 孤儿模块**：`skill_style_generation.py` / `skill_contracts.py` / `skill_template_generation.py` 全仓零引用，本轮只做生产链路接线，不清删（按 AGENTS 不删文件）
- [ ] **P3 flaky**：`test_shared_binding_rotation` 并发用例曾整包跑失败、单跑稳定，未定位顺序敏感根因
- [ ] **流程**：本轮改动 **33 个文件未提交**，按 `AGENTS.md` 并行会话纪律只做最小改动、未 `git add -A`；`.bone-project-wiki/`、`.pi/` 未跟踪文件保持原样

**结论**：**可以进 PR 评审**（双端类型检查/构建、四服务测试、colima 三轮回归均有本轮实测证据，chat-api 失败仅剩 1 项环境性）。**不建议现在就宣称"版本发布就绪"**：openapi 契约重生成与 CI 门禁转红是硬前置，另需在带 pip/OCR 的镜像里把 5 项环境性失败复跑成绿。
