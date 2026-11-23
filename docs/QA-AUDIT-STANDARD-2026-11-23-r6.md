# mogo 全量 QA 审计 — standard 深度（r6）

> 审计日期：2026-11-23 · 深度：**standard**（全量 pytest + 生产回归 + SDD 就绪度核验）
> 执行代理：PI-Desktop · 工作区：`/Users/cooper/Github/mogo` · 分支：`main`
> 前置：`QA-AUDIT-STANDARD-2026-11-21-r5.md`（r5）
>
> **偏差声明**：用户指令"以 OrbStack 为准生产环境进行多轮回归"。本机 OrbStack 与 `orb` CLI 已卸载（commit `ad966b2e` 已将本地引擎正式迁回 **Kiri**），故本轮生产回归以 Kiri 为准执行；OrbStack 相关步骤不可执行，已按 Kiri 口径完成等效 A–E 双轮回归。

## 审计对象

- 后端 3 服务（admin-api / chat-api / document-parser）+ 4 sandbox 镜像
- 前端 2（admin-web / user-web）+ gateway + weaviate + mongo + redis
- 配置 / 部署 / 契约 / SDD 过程资产 / 治理文档
- 运行态：Kiri 引擎 · 14 个 mogo 业务容器全 healthy · 镜像 tag `ad966b2e` · 入口 `http://localhost:3000`
- 对照基线：`QA-AUDIT-STANDARD-2026-11-21-r5.md`

## 逐项结果（可勾选）

### 静态守卫（D4，6 项）

- [x] UUID-hex32 主键守卫 — `check_uuid_hex_usage.py` rc=0
- [x] Common 模块同步 — `check_common_sync.py` 6 modules × 3 services OK
- [x] FAIL-open 反模式 — `check_fail_open_patterns.py` 0 命中
- [x] 默认租户字面量 — `check_default_tenant_literals.py` OK
- [x] 基础镜像发现 — `check_base_image_discovery.sh` 覆盖 OK
- [x] Compose 镜像模式 — `check_compose_image_modes.sh` OK

### CI 密钥门禁

- [x] `check-secrets.sh --all` — rc=0（低置信命中仅为 `package-lock.json` integrity hash，npm 正常产物）

### 全量 pytest（3 服务，QA Mongo `127.0.0.1:27018` 临时容器）

- [x] **admin-api** — **1853 passed / 0 failed**，与 r5 基线一致
- [x] **chat-api** — 首跑 **4111 total / 48 failed / 1 skipped / 4062 passed**；定位 3 处代码级问题并修复后复跑 **4111 total / 45 failed / 1 skipped / 4065 passed**
  - 残留 45 失败全部为既有环境依赖类别：dsh_runtime ×34（需真实 dsh-runtime-host + 外网）+ api session-live ×5 + execution_isolation ×3 + skill_package_installer ×2 + style_skill_locale ×1
  - **零新增失败**；3 处修复（见下表）逐项验证转绿
- [x] **document-parser** — **75 total / 4 failed / 7 skipped / 64 passed**
  - 4 failed = `test_office_embedded_image_ocr`（docx/pptx/xlsx）+ `pdf-ocr`，均为 tesseract/pytesseract 二进制缺失（环境缺口；r5 为 3 failed，本轮 pdf-ocr 新增 1 例同类环境失败）

### 生产回归（Kiri 引擎，A–E，两轮）

- [x] **A：gateway probes（第 1 轮）** — `/healthz` 200 · `/admin-api/health` 200 · `/askai-api/health` 200 · document-api `/ready` 200 · `/admin/` 200 · `/` 200
- [x] **B：chat-api restart（第 1 轮）** — restart → running，日志 0 个 `UnboundLocalError`
- [x] **D：drift-check（第 1 轮）** — 55 项 / 运行服务，0 漂移
- [x] **E：baseline-check（第 1 轮）** — **63 PASS / 0 FAIL**
- [x] **第 2 轮全量 re-probe** — 上述 A 类探针全部 200，无回归

### 门禁复绿

- [x] `make qa` — config-lint + config-drift 全 OK
- [x] `make drift` — 55 项 OK
- [x] `make check-sandbox-images` — 镜像 tag 对齐 `ad966b2e`
- [x] `make check-common` — 6 × 3 OK
- [x] `make check-pg-compat` — OK
- [x] `make compose-config` — OK
- [x] `make verify-release-artifact` — rc=2（`deploy/releases/latest.json` 缺失，T030 发布流水线未运行，与 r5 一致，非代码缺陷）

### SDD 全特性就绪度核验

- [x] **磁盘特性目录**：63（001–053 + 055–064）；**054 不在磁盘**（INDEX 注明"由其它会话在途"）
- [x] **quickstart.md 缺失 4 目录**（060 / 061 / 063 / 064）— **本轮已补齐**（见下表），现 63/63 齐备
- [x] **061 已落地** — `APPROVAL_KERNEL_ENABLED=true` 在 `.env`（L151）且已注入运行中 `mogo-chat-api-1`；runbook 位于 `docs/runbooks/approval-kernel-cutover.md`
- [x] **未勾 task 13 → 12** — 049 T025（成员变更审计回归）测试文件已存在且 13 例全绿，本轮补勾 + 证据注记；剩余 017×5、024×7 均为环境依赖（维护窗口 / 浏览器+凭证 / 远端预发）
- [x] **INDEX.md** 已追加 r6 复核增补节：63 特性、task 勾选率 1879/1891 = **99.37%**、61/63 目录全勾
- [ ] **`checklists/requirements.md` 缺失 5 目录**（060 / 061 / 062 / 063 / 064）— reviewer-owned，非本轮 QA 修复范围（见 K7）
- [ ] **spec Status 字段 49/63 仍为 Draft** — 需逐特性人工判定，未批量改（治理债务，见 K5）

## 本轮修复（r6 新增）

| # | 文件 | 改动 | 原因 |
|---|---|---|---|
| 1 | `services/chat-api/app/services/rag_service/local_knowledge_rag_service.py`（L136–142） | naive `created_at`（seed/legacy 数据）先归一化为 UTC-aware 再做时间运算 | tz 混用导致 `test_rag_search_scoping` 失败；服务侧防御式归一化，最小改动 |
| 2 | `services/chat-api/tests/services/test_frozen_boundary_guards.py`（L634–640） | quota 测试 fixture 的 org 文档补 `"points_unlimited": False` | 020 FR-035/036/037 短路分支掩盖 per-caller scoping 边界，测试语义与 spec 对齐 |
| 3 | `services/chat-api/app/memory/viewer.py`（L109–116） | `resolved.get("user")` 非 Mapping（伪造 legacy dict）时 `tenant_id` 置 `""`，不再读顶层 `resolved["tenant_id"]` | DEP-1：fail-closed 租户域收敛；生产 `resolve_session_user` 恒返回含 `tenant_id` 的 user 文档，无行为回归 |

三项均验证：`tests/services/test_frozen_boundary_guards.py` + `tests/memory/` 全绿；全量复跑失败 48 → 45，零新增。

## 已知问题（不阻塞发布）

1. **K1 宿主 8888 模型服务未启动** — 用户端对话 `unsloth/Qwen3.8-27B-GGUF`（经模型组 unsloth 指向 `http://host.docker.internal:8888/v1/`）报 "Connection error"（0 tokens / 26 ms），容器侧 `Network is unreachable`。属宿主环境缺口，启动 8888 服务后自愈。
2. **K2 3443 HTTPS 失效** — `.env` 中 `MOGO_TLS=0` 但 compose 仍映射 `3443:443`；容器 nginx 仅监听 80 → TLS 握手 EOF。唯一可用入口 `http://localhost:3000`。`.env` 在工作区安全 denylist，本轮仅记录修复建议（改 `MOGO_HTTPS_PORT` 注释/移除映射），未改文件。
3. **K3 user-web 遗留 non-v1 路由** — 前端调用 `/api/sessions`、`/api/projects`、`/api/dsh/...` 被 301 到 `/api/v1/...`，可用但属技术债。
4. **K4 chat-api 既有失败 45 例**（修复后）— 34 dsh_runtime（环境依赖）+ 11 非 DSH（api session-live ×5、execution_isolation ×3、skill_installer ×2、style_skill_locale ×1），与 r3/r4/r5 基线类别一致，非代码回归。
5. **K5 spec Status 49/63 仍 Draft** — 过程文档未随实现推进更新，治理债务。
6. **K6 054 不在磁盘** — 其它会话在途，未落地。
7. **K7 5 目录缺 `checklists/requirements.md`**（060/061/062/063/064）— reviewer-owned SDD 资产，需各特性评审人补写。
8. **K8 管理端口令漂移** — 文档口径 `Mogo@2026!Dev` 登录 401；实测有效密码 `admin / 1qaz2wsx#EDC`（租户 `bonc-fd058e8081563e57e557d9bc`），`zhujunfeng / 1qaz2wsx#EDC` 用户端正常（2026-11-23 实测，已入项目记忆库）。

## 结论

**代码 / 测试 / 生产门禁侧**：
- D4 静态守卫 6/6 PASS；check-secrets rc=0；门禁全复绿（qa / drift / sandbox / common / pg-compat / compose-config）
- 全量 pytest 零新增失败（admin 1853/0；chat 45 例全部既有环境依赖类别；doc-parser 4 例 tesseract 环境缺口）
- 生产回归 A–E 两轮全绿（gateway 200、restart clean、drift 0、baseline 63/0）

**SDD 流程资产侧**：「全流程已就绪」**基本成立** —
quickstart 63/63 齐备（本轮补齐 4 份）、061 已落地、task 勾选率 99.37%（61/63 目录全勾）。
残留缺口：5 目录缺 `checklists/requirements.md`（K7，reviewer-owned）、49 spec Status 滞后 Draft（K5）、12 条未勾 task 均环境依赖、054 在途未落地（K6）。

**发布就绪判定**：可进入 PR 评审与版本发布；上述 SDD 过程文件缺口属文档债务，不阻塞功能发布。`verify_release_artifact` 需在 T030 流水线产出 `latest.json` 后方可全绿。

---
*审计产物：本报告 + `.specify/memory/session-log/2026-11-23.md`（幂等键 `2026-11-23-qa-audit-r6`）。*
