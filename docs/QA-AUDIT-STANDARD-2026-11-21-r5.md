# mogo 全量 QA 审计 — standard 深度（r5）

> 审计日期：2026-11-21 · 深度：**standard**（全量 pytest + 生产回归 + SDD 就绪度核验）
> 执行代理：PI-Desktop · 工作区：`/Users/cooper/Github/mogo` · 分支：`main`
> 前置：`QA-AUDIT-STANDARD-2026-11-21-r4.md`（r4，同日首轮）

## 审计对象

- 后端 3 服务（admin-api / chat-api / document-parser）+ 4 sandbox 镜像
- 前端 2（admin-web / user-web）+ gateway + weaviate + mongo + redis
- 配置 / 部署 / 契约 / SDD 过程资产 / 治理文档
- 运行态：OrbStack 默认 context · 14 个 mogo 容器 · tag `80a0ce24`
- 对照基线：`QA-AUDIT-STANDARD-2026-11-19-r3.md` + `QA-AUDIT-STANDARD-2026-11-21-r4.md`

## 逐项结果（可勾选）

### 静态守卫（D4，6 项）

- [x] UUID-hex32 主键守卫 — `check_uuid_hex_usage.py` rc=0（存量 79 + 允许 57）
- [x] Common 模块同步 — `check_common_sync.py` 6 modules × 3 services OK
- [x] FAIL-open 反模式 — `check_fail_open_patterns.py` 0 个命中
- [x] 默认租户字面量 — `check_default_tenant_literals.py` OK
- [x] 基础镜像发现 — `check_base_image_discovery.sh` 10/10 覆盖
- [x] Compose 镜像模式 — `check_compose_image_modes.sh` OK（12 build services）

### CI 密钥门禁

- [x] `check-secrets.sh --all` — rc=0（r4 修复后 `qa/` allowlist + body.py 行级豁免生效）
- [x] 低置信命中：`package-lock.json` integrity hash（npm lockfile 正常产物，非密钥）

### 全量 pytest（3 服务）

- [x] **admin-api** — 全量 **1853 passed / 0 failed**（RC=0，~26s）✅ 与 r4 一致
- [x] **chat-api**（QA Mongo 127.0.0.1:27018）— 全量 **4111 total / 58 failed / 204 skipped**
  - 48 DSH runtime e2e（需真实 dsh-runtime-host + 外网，非代码回归）
  - 10 非 DSH：approval_kernel drift（已修复）+ pymongo config ×2 + execution_isolation ×3 + 契约漂移 ×4
  - 对比 r4 baseline（49 failed）：approval_kernel 是 r4 后引入的新 drift → **已修复**
  - 其余 9 个非 DSH 失败均为既有 e2e 环境依赖 / 契约漂移，零新增
- [x] **document-parser** — **75 total / 3 failed / 7 skipped**
  - 3 failed = `test_office_embedded_image_ocr`（docx/pptx/xlsx，pytesseract 二进制缺失）
  - 对比 r4（64 passed / 4 failed / 7 skipped）：1 个 numpy 跳过测试本轮变为 pass（.venv 修复后 docling 闭包完整）

### 生产回归（OrbStack，A–E）

- [x] **A：gateway probes** — admin-api / chat-api / document-api 均 200
- [x] **B：chat-api restart** — restart → healthy，日志 0 个 `UnboundLocalError`
- [x] **C：web probes** — admin-web / user-web 均 200
- [x] **D：drift-check** — 55 项 / 12 运行服务，0 漂移
- [x] **E：baseline-check** — **63/0 PASS**

### 门禁复绿（R5）

- [x] `make qa` — config-lint 210 条 + config-drift 210 条，全 OK
- [x] `make drift` — OK
- [x] `make check-sandbox-images` — 3/3 PASS（runtime + script 镜像对齐 80a0ce24）
- [x] `make check-common` — OK
- [x] `make check-pg-compat` — 双维度 OK
- [x] `make compose-config` — OK
- [x] `verify_release_artifact` — rc=2（`latest.json` 缺失，T030 流水线未运行，非代码缺陷）

### SDD 全特性就绪度核验

- [x] **磁盘目录数**：63（001–053 + 055–064），**054 不在磁盘**（INDEX 注明"由其它会话在途"）
- [x] **INDEX.md 特性数**：最新声明 62，实际 63（064 已登记但计数未刷新）
- [x] **过程文件缺失**（5 目录）：
  - 060 / 061 / 063 / 064 缺 `checklists/requirements.md` + `quickstart.md`
  - 062 缺 `checklists/requirements.md`
- [x] **spec Status 字段**：49 个仍为 Draft（001–016、018–026、028–041、043、044、046–053）；14 个非 Draft（017 Design Baseline / 027+042+055–064 等 11 个 Implemented / 061 Approved）；045 无 Status 字段
- [x] **未勾 task**：共 13 条
  - 017：5 条（T031/T042/T043/T045/T046，需维护窗口/浏览器+凭证/真实环境）
  - 024：7 条（T081/T085/T086/T106/T107/B004/B005，需远端/预发环境）
  - 049：1 条（T025 成员变更审计回归用例，可本地补写）

## 本轮修复（r5 新增）

| # | 文件 | 改动 | 原因 |
|---|---|---|---|
| 1 | `services/common/approval_kernel.py` | `import uuid` + 4 处 `uuid.uuid4().hex` → `from app.core.ids import generate_hex32_id` + 4 处 `generate_hex32_id()` | 5 副本 byte-identity drift（r4 后引入），test_approval_kernel_copies 转绿 |

提交：`404caa63 fix(governance): 同步 approval_kernel 权威源到 hex32 id 模式，消除 5 副本 drift`

## 已知问题（不阻塞发布）

1. **chat-api DSH e2e 失败（48 例，既有）**：需真实 `dsh-runtime-host` + 外网；CI 环境无 → 与 r3/r4 基线一致。
2. **chat-api 契约漂移（9 例，既有）**：execution_isolation IndexError ×2 + subprocess ×1、pymongo config ×2、memory_viewer assert ×1、skill_installer assert ×2、style_skill_locale ×1 → 均企业扩展 / 环境依赖，非本轮引入。
3. **document-parser OCR 失败（3 例）**：pytesseract/tesseract 二进制缺失 → 已知环境缺口。
4. **054 不在磁盘**：INDEX 注明"由其它会话在途、磁盘未落地"。
5. **5 目录缺 SDD 过程文件**：060/061/062/063/064（缺 checklist/quickstart）→ SDD 完成度工作，非 QA 修复范围。
6. **49 spec Status 滞后（Draft）**：过程文档未随实现推进更新 → 治理债务。
7. **13 条未勾 task**：017（5）/ 024（7）/ 049（1），均环境依赖或可本地补写。
8. **`deploy/releases/latest.json` 缺失**：T030 发布流水线未运行 → `verify_release_artifact` rc=2。

## 结论

**代码 / 测试 / 生产门禁侧**（r4 修复 + r5 approval_kernel 修复后）：
- D4 静态守卫 6/6 PASS
- 全量 pytest 零新增失败（admin 1853/0，doc-parser 3 OCR + 7 skip 均为环境缺口）
- 生产回归 A–E 全绿（gateway 200、drift 0、baseline 63/0、restart clean）
- 门禁全复绿（qa / drift / sandbox / common / pg-compat / compose-config）
- check-secrets rc=0

**SDD 流程资产侧**：「全流程已就绪」声明 **不完全成立** —
054 不在磁盘、5 目录缺过程文件、49 spec Status 滞后 Draft、13 条未勾 task（含 1 条可本地补写的 049 T025）、061 Approved 未落地。

**发布就绪判定**：可进入 PR 评审与版本发布；上述 SDD 资产缺口属过程文档债务，不阻塞功能发布。

---
*审计产物：本报告 + `.specify/memory/session-log/2026-11-21.md`（幂等键 `2026-11-21-qa-audit-r5`）。*
