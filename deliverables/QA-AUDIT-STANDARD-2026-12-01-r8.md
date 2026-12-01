# MOGO SDD 全量 QA 审计报告（standard 深度 · 本轮 r8）· 2026-12-01

- 审计对象：`/Users/cooper/Github/mogo`，基线 HEAD `1eef9ccd`（+ 本轮 28 个文件未提交改动）
- 环境：colima 0.10.3（context=colima），`MOGO_PROFILE=test`（栈外 PanWeiDB 172.17.5.145:17700）+ `COMPOSE_PROFILES=test,sandbox`
- 方法：静态资产扫描 → 治理守卫批量跑 → 四服务 pytest 全量 + 双端 `vue-tsc`/`vite build` → colima 生产栈重建 + 3 轮回归 → 缺陷修复并回归验证
- 图例：`[x]` 通过且有证据 · `[ ]` 未通过/保留项，均标注原因

---

## 0. 一句话结论

67 个特性 SDD 资产齐备（五件套 67/67、tasks 勾选 99.40%），治理守卫 6/6 绿、版本 11 处口径一致；本轮**修复 7 类真实缺陷**（前端租户字段错位、PPT 设置恒关闭、岗位角色编辑清空授权、外部搜索脏字段、后端路由重复注册、共享会话重绑缺守卫、1 条陈旧契约断言），colima 生产栈 13 容器统一 `1eef9ccd` 并完成 3 轮回归。但**不构成"全绿可发布"**：chat-api 仍有 11 项测试未过（其中 3 项疑似真实缺陷）、契约文件滞后 152 条路径、4 个组织管理组件仍是未接线的孤儿代码。

---

## 1. D1–D3 需求 / 设计 / 任务（逐条勾）

- [x] 特性目录数 **67**（001–067），与 `specs/INDEX.md` 权威口径一致
- [x] 五件套齐备 **67/67**：`spec.md` / `plan.md` / `tasks.md` / `quickstart.md` / `checklists/requirements.md` 均为非空文件，无缺件
- [x] `Status` 分布 Draft 0 / Implemented 66 / Design Baseline 1（017）
- [x] tasks 勾选合计 **1975/1987 = 99.40%**（脚本口径：`^\s*[-*]\s*\[[xX]\]`）
- [ ] 未勾 **12 项**，全部有逐条注明的原因，非漏记：
  - [ ] 017 `43/47`：T031 浏览器 E2E（需凭据+起服）、T042 切换演练（需维护窗口）、T045 对账清理（依赖 T042）、T046 全量回归 B/C 组
  - [ ] 024 `112/119`：7 项部署侧留白
  - [ ] 066 `20/21`：T-014 权威可见性校验（口径已定、非阻塞）
- [x] 065 `37/37`、067 `20/20`：本轮复核确认 067 原登记的三条未完成项（T-003/T-008/T-012）已关闭
- [x] `specs/INDEX.md` §SDD 资产计数与勾选口径已按本轮复核更新（见 §5）

---

## 2. D4 代码落地、治理与版本口径（逐条勾）

### 2.1 治理守卫（6 项全绿）

- [x] `check_uuid_hex_usage.py --full`：无新增 `uuid4().hex` 实体主键（存量 79 处在基线）
- [x] `check_fail_open_patterns.py`：无 fail-open 反模式
- [x] `check_default_tenant_literals.py`：无裸 `default` 租户字面量
- [x] `check_common_sync.py`：6 模块 × 3 服务 vendored 一致
- [x] `check_pg_compat_cursor_methods.py`：cursor 方法全登记（supported=7 / unsupported=2）
- [x] `check_pg_compat_pipeline_stages.py`：聚合阶段全支持

### 2.2 副本与版本

- [x] `approval_kernel.py` **5 副本 sha256 一致**（`2feabf740e4d0dea`…）：services/common、chat-api/app/common、chat-api/app/governance、document-parser/app/common、admin-api/app/common
- [x] 版本声明 **11 处均 0.2.10**：`apps/{admin,user}-web/package.json`、`services/{admin,chat}-api/pyproject.toml`、3 个 `main.py` 的 `FastAPI(version=)`、`services/chat-api/app/services/mcp_streamable_http.py` 的 `MCP_CLIENT_VERSION`、`specs/025` 三份 openapi 的 `info.version`

### 2.3 本轮新发现的代码缺陷（已修）

- [x] **admin-api 路由重复注册**：`app/api/router.py` 第 31 行与第 65 行对 `topic_admission.router` 以同一前缀 `include_router` 两次 → FastAPI 报 `Duplicate Operation ID test_policy_...`，OpenAPI 契约出现重复 operationId（客户端代码生成会错）。删第 65 行后 warning 消失，`/api/v1/settings/topic-admission/*` 6 条路径行为不变（生产栈 POST `/test` → 200 `{"allowed":false,"mode":"off"}`），admin-api 全量 1891 passed 无回归。

### 2.4 契约资产滞后（保留项）

- [ ] admin-api：实现 **287** 路径 vs `specs/025/.../admin-api-openapi.json` **212** → 76 条实现路径未进契约文件
- [ ] chat-api：实现 **266** vs 契约 **190** → 76 条未进契约文件
- [ ] 反向漂移 1 条：契约里的 `/api/v1/traffic-allocations/projects/{project_id}` 在实现中不存在（`traffic_allocations.py` 无该路由）
- 说明：`document-parser` 的 live openapi 未取到（网关前缀非 `/doc-api`），本轮未做该项对比

---

## 3. D5 测试与静态检查（逐条勾）

### 3.1 后端

| 服务 | 命令 | 结果 | 判定 |
|---|---|---|---|
| admin-api | `venv/bin/python -m pytest -o addopts='' -q` | **1891 passed** | [x] |
| chat-api | `.venv/bin/python -m pytest -o addopts='' -q` | 4231 passed / **12 failed** / 1 skipped | [ ] 见 3.3 |
| sandbox-manager | `python3 -m pytest -q` | **70 passed** | [x] |
| document-parser | `.venv/bin/python -m pytest -q` | 64 passed / 4 failed / 7 skipped | [ ] 环境性 |

- [x] admin-api 1891（本轮 router 改动后复跑，无回归）
- [x] sandbox-manager 70
- [ ] document-parser 4 项失败 = `ModuleNotFoundError`（office/pdf OCR 依赖未装进本地 venv，`office_image_ocr.py:56` 记录 OCR failed），需 `INSTALL_TEST_DEPS_AT_BUILD=true` 的镜像环境复核，判定**环境性**而非产品缺陷

### 3.2 前端

- [x] `apps/admin-web`：`vue-tsc --noEmit` **0 error**（本轮修复前 **20 error**）
- [x] `apps/user-web`：`vue-tsc --noEmit` **0 error**（本轮修复前 **45 error**）
- [x] `apps/admin-web` / `apps/user-web`：`vite build` 均成功
- [x] user-web 16 个 `test:*` 脚本全通过（`test:code-platform` 原为陈旧断言，见 §6 第 7 条；其余 15 个原本就绿）

### 3.3 chat-api 12 项失败逐条归因（不掩盖）

- [x] ~~`tests/api/test_share_rejection_guards.py::test_rebind_refuses_while_the_conversation_has_an_active_participant`~~ → **本轮已修**（实现 409 `session_shared_rebind_blocked`；该文件 11 passed）
- [ ] `tests/api/test_session_list_scope.py::test_owner_scope_characterization_query_and_response_pinned`：特征化断言 `'access' not in session`，实现新增 `access` 字段 → **测试快照漂移**，需决定"更新快照 or 回退字段"
- [ ] `tests/api/test_session_live.py::test_membership_change_mid_stream_revokes_with_one_no_id_terminal_frame`：只收到 `session.access.revoked`，随后的流读取超时 → 疑似**真实缺陷**（缺终止帧，客户端可能挂住）
- [ ] `tests/api/test_session_live.py::test_member_removed_mid_stream_receives_no_later_execution_event`：同上（revoked 后无 terminate 帧）
- [ ] `tests/api/test_session_live.py::test_barrier_removal_between_precheck_and_claim_rolls_back_without_orphans`：`SimpleNamespace has no attribute 'discover_runtime'`（测试替身缺新依赖）→ **测试漂移**
- [ ] `tests/dsh_runtime/test_missing_session_transport.py::test_runtime_host_transport_ignores_process_proxy`：未通过，需 dsh runtime host 直连环境复核
- [ ] `tests/dsh_runtime/test_runtime_host_e2e.py::test_real_dsh_host_session_replay_cancel_isolation_plugin_and_crash`：`len(tool_calls) == 3` 实际 4 → 工具循环多出 1 次（疑似真实行为漂移，需比对 dsh 版本）
- [ ] `tests/dsh_runtime/test_step5_dsh_tool_e2e.py::test_real_dsh_tool_loop_http_mcp_approval_rejection_and_events`：同上 4≠3
- [ ] `tests/execution_isolation/test_task_runner.py::test_isolated_runner_loads_task_local_dependency_on_later_call`：`pip` 不存在于 uv venv → **环境性**（CI 用 `venv/bin/pip`）
- [ ] `tests/services/test_skill_package_installer.py::test_personal_skill_with_dependencies_starts_disabled`：`assert True is False`（依赖未就绪时技能仍 enabled）→ 需在含 pip 环境复核，可能是**真实安全边界缺陷**
- [ ] `tests/services/test_skill_package_installer.py::test_dependency_upgrade_preserves_active_version_until_ready`：`'2.0.0' == '1.0.0'` 不成立 → 同上
- [ ] `tests/services/test_style_skill_locale.py::test_style_skill_prompt_follows_document_language`：断言英文提示，实际中文 → 疑似**真实缺陷**（文档语言未驱动提示词）
- [x] 补充：`tests/dsh_runtime/test_shared_binding_rotation.py::test_concurrent_first_turns_on_never_bound_shared_session_do_not_500` 在全量运行中偶发失败，**单跑 2/2 通过** → 记为 **flaky（并发时序）**，非本轮改动引入

---

## 4. D6 生产接线（colima，多轮回归）

### 4.1 部署基线

- [x] `COMPOSE_PROFILES=test,sandbox ./mogo build`：9 个业务镜像全部产出 `1eef9ccd`（含 `dsh-runtime-host`）
- [x] 13 容器统一 `localhost:5000/<svc>:1eef9ccd`、全部 healthy（redis/weaviate 保持固定 tag）
- [x] 修掉上轮遗留的 **tag 漂移**：`sandbox-manager` / `sandbox-egress` 原为 `cfa37a62`，本轮拉齐到 `1eef9ccd`
- [x] `/admin-api/api/v1/deployment/status` 回报 `deployment.version = 1eef9ccd`、`upgradedAt = 2026-12-01T07:12:55Z`

### 4.2 三轮回归（逐轮勾）

**第 1 轮 — HEAD 镜像首启**

- [x] `docker ctx = colima`，13 容器 healthy
- [x] `gateway /health` 200、`/admin/` 200、`/` 200
- [x] admin 登录 200（token 320，tenant `org-0139d0e31290b324f569e17ffa03e94c`）
- [x] 用户端登录 200（`zhujunfeng`，userId `01a1a59dd5f8dcc964c01d2891c64c31`）
- [x] `/api/v1/skills/selectable` 返回项 `tenantId` = 用户租户（印证后端租户字段为 `tenantId`，即前端 `mainId` 错位的根因）

**第 2 轮 — 修复后重建**

- [x] 初次 `./mogo up` **未** recreate 全部容器（tag 名相同、compose 判定无变化，部分容器仍跑旧 image ID）→ 改用 `./mogo up --force-recreate` 后 13 容器全部指向新 `1eef9ccd`
- [x] admin 端点：`settings/topic-admission{,,/summary,/rules}`、`position-roles`、`directory/users`、`directory/departments/tree`、`settings/presentation`、`settings/knowledge/source`、`hooks/rules`、`dsh-plugins`、`deployment/status`、`settings/sandbox/status`、`settings/external-search/providers` 全部 200
- [x] `POST /settings/topic-admission/test` 200（去重后功能正常）
- [x] user 端点：`skills/selectable`、`sessions`、`memories`、`dsh-plugins/personal/selectable-skills`、`selectable-commands` 全部 200

**第 3 轮 — 重复性/幂等 + 产物校验**

- [x] 双端登录各 3 次均 200（无 5xx、无锁死）
- [x] admin 9 条核心路径 + user 5 条核心路径复测全 200（首次 401 系我脚本取 token 兜底写错，修正后全绿）
- [x] 镜像内含本轮后端修复：`chat-api` 内 `session_shared_rebind_blocked` 命中 1 处；`admin-api` 内 `topic_admission.router` 仅 1 处 include
- [x] user-web 产物含 `tenantId` 语义（3 个 bundle 文件命中）

---

## 5. D7 文档一致性（逐条勾）

- [x] `specs/INDEX.md` 更新：067 未完成项段落改写（三条已关闭）+ 勾选口径改为 `065 37/37 / 066 20/21 / 067 20/20`，并补全仓 `1975/1987` 与 12 项分布
- [x] 纠正上轮报告的失实表述：上轮写「双端 `vue-tsc --noEmit` 均 0 错误」，实测修复前为 **admin 20 / user 45**；`specs/INDEX.md` 067 节亦记载「48 个既有错误不变（新增/改动文件 0 错）」——正确说法一直是「**改动文件 0 错**」
- [ ] 三份 openapi 契约文件未重生成（实现侧已领先 152 条路径）
- [ ] `CHANGELOG` / 版本号未动（本轮均为缺陷修复，未发布）

---

## 6. 本轮修复清单（逐条勾，含证据）

| # | 文件 | 问题（真实影响） | 判定 |
|---|---|---|---|
| 1 | `apps/user-web/src/components/AccountMenu.vue` 等 6 处 | 读 `tenant.mainId`，而后端租户候选只有 `tenantId` → 多租户菜单 key 为 undefined、切换/进入管理台传 undefined，**切换租户功能失效** | [x] 改为 `tenantId` |
| 2 | `apps/user-web/src/components/chat/useComposerSkillPicker.ts`、`useSkillWritingStyle.ts` | `fetchSelectableSkills({mainId})` / 建技能未传 `tenantId` → 后端回落 `tenantId='default'`，**租户过滤失效、技能列表可能空或串租户** | [x] 改传 `tenantId` |
| 3 | `apps/user-web/src/components/AppFeaturePages.vue`、`PersonalizationDialog.vue` | 向子组件传 `:main-id`，而子组件 prop 名为 `tenantId` → 子页拿到 undefined | [x] 改 `:tenant-id` |
| 4 | `apps/user-web/src/composables/code/useDshCodeRuntime.ts` | 桌面端 Code 发送时 `ExternalTurnHandle` 无 `bindMessageId` → **必抛 TypeError** | [x] 补齐实现/类型 |
| 5 | `apps/admin-web/src/components/settings/PresentationSettingsPanel.vue` | `enabled` 计算漏 `visionModelId` → 仅配视觉模型时 **PPT 能力恒显示为未启用** | [x] 补字段 |
| 6 | `apps/admin-web/src/views/position-roles/PositionRolesPage.vue` | 编辑回填丢 `tool*` / `skill*` → **保存后授权被清空（数据丢失）** | [x] 补回填与默认值 |
| 7 | `apps/admin-web/src/views/settings/ExternalSearchSettingsPage.vue` | 提交体带后端不认识的 `maxChunksPerDocument` → 多余字段 | [x] 移除 |
| 8 | `apps/admin-web/src/api/directory.ts` | 缺 `commitDepartmentImport` / `previewDepartmentImport` / `downloadDepartmentImportTemplate` / `fetchOrgInviteHistory` / `revokeOrgInvite` / `fetchInviteMembers` 及 3 个类型；后端 `directory_import.py` / `invite_history.py` / `invite_members.py` 已实现 → **前端功能断线**（对应 4 个组件） | [x] 按后端契约补齐 |
| 9 | `services/admin-api/app/api/router.py` | `topic_admission.router` 重复 include → 重复 operationId，契约生成错误 | [x] 删重复行 |
| 10 | `services/chat-api/app/api/endpoints/dsh_chat.py` | 共享会话被重绑到个人桌面 runtime，**参与者永久无法发送**（plan todo 17 的 failing-first 用例） | [x] 加 409 `session_shared_rebind_blocked` 守卫 |
| 11 | `apps/user-web/tests/code-platform-contract.test.ts` | 断言 `absolute bottom-9 left-0`，实现自 `c5f8593e`（067）已改为 `absolute bottom-9 z-20 ml-2 w-80` → 陈旧契约断言 | [x] 断言对齐现状（附 git 证据） |

验证：`vue-tsc` 双端 0 error、`vite build` 双端成功、admin-api 1891 passed、`test_share_rejection_guards` 11 passed、user-web 16 个脚本全过、colima 三轮回归全绿。

---

## 7. 保留项与发布建议（诚实登记）

- [ ] **P1 疑似真缺陷**：会话成员被移除时只发 `session.access.revoked`，缺终止帧 → 客户端流可能挂住（2 项 session_live 用例）
- [ ] **P1 疑似真缺陷**：技能包依赖未就绪时仍 `enabled=True`、依赖升级未就绪时 `active_version` 已推进（2 项，需含 pip 环境复核）
- [ ] **P2 疑似真缺陷**：写作规范提示词未随文档语言切换（style_skill_locale）
- [ ] **P2 行为漂移**：dsh tool loop 工具调用次数 4≠3（2 项，需比对 `@deepseek-ai/dsh` 版本契约）
- [ ] **P2 契约资产**：三份 openapi 未重生成（实现领先 152 条路径 + 1 条反向漂移）
- [ ] **P2 功能未接线**：`DepartmentImportDialog` / `InviteMemberDetail` / `InviteHistoryPanel` / `InviteHistoryRow` 仍无任何入口引用（API 层已补齐，UI 入口需产品决策；`vite` 产物中确无这些 chunk）
- [ ] **P3 测试漂移**：`test_session_list_scope` 特征化快照、`test_session_live` 替身缺 `discover_runtime`
- [ ] **P3 环境性**：document-parser 4 项 OCR 依赖缺失、execution_isolation 1 项缺 pip
- [ ] **P3 flaky**：`test_shared_binding_rotation` 并发用例（单跑稳定通过）
- [ ] **流程**：本轮 28 个文件改动**未提交**，按 `AGENTS.md` 并行会话纪律只做了最小改动、未 `git add -A`

**结论**：可进 PR 评审（改动均已通过双端类型检查/构建、四服务测试、colima 三轮回归）。**版本发布**建议先关掉 2 项 P1 疑似真缺陷与契约文件重生成，否则「全流程已就绪」的表述会与实测不符。
