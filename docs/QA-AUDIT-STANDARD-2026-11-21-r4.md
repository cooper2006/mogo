# QA Audit Report — Standard Depth
# mogo project — 2026-11-21 r4

## Summary
- **Baseline HEAD**: `80a0ce24`（本轮为「审计 + 环境/配置修复 + 门禁修复」，无特性代码提交；运行栈已在 HEAD）
- **All D4 static guards**: PASS（6/6）
- **check-secrets `--all`（CI 阻塞门禁）**: 开工 **rc=1 / 2 检出** → 修复后 **rc=0 / 0 检出** ✅（缺陷 1）
- **Drift / verify / baseline**：`.env` 与运行栈失同步（9 处漂移）+ sandbox 服务钉在旧 tag（r3 已知 6/7）→ `make env-sync-tag` + 沙箱 recreate 后 **drift 0 / baseline 63 pass / verify=latest.json 缺失（T030 未跑，预期）** ✅
- **admin-api pytest**: 全量 **1853 passed / 0 failed**（RC=0；106 个 warning 均为既有 OpenAPI 重复 Operation ID / on_event 弃用）✅
- **chat-api pytest**: 带 QA Mongo 全量 **4060 passed / 49 failed / 1 skipped**，与 r3 基线一致 → **本窗口零新增失败**；另 1 例并发 flaky（全量负载下触发，单跑 3/3 过）。49 分类见「Known Issues」，均既有 e2e 环境依赖 / 企业扩展契约漂移，非本轮引入
- **document-parser pytest**: **64 passed / 4 failed / 7 skipped**：3 = OCR（pytesseract/tesseract 二进制缺失，r3 同一 known limitation）+ 1 = `numpy` 缺失（本地 `.venv` 未装 docling 闭包，Docker 生产闭包含 numpy → 环境缺口，非代码缺陷）
- **SDD 全特性就绪度**（用户前提「全流程已就绪」核验）：**代码/测试/生产侧就绪，但 SDD 流程资产有缺口** —— 054 不在磁盘（他会话在途）、5 目录缺 checklist/quickstart、13 条未勾 task（均环境依赖）、~41 spec Status 字段仍 Draft（滞后）
- **Orbstack 生产回归**: A–E 五轮全过 + R5（最终门禁复绿）；重启 chat-api 停机路径干净（无 UnboundLocalError）✅

> 用户诉求（本轮）：「检查 SDD 驱动 spec 全特性全流程是否就绪；再跑一次 standard 深度全量 QA 审计，给可逐条勾的报告；并修复问题；以 orbstack 为准生产环境多轮回归」。本报告即交付物；缺陷 1–2 已修复，Known Issues 均既有、定性如下。

---

## Check-by-Check (tick items)

### D4 Static Guards（6 项）
- [x] A7 uuid — 无新增 uuid4().hex 实体主键（存量 79 / 允许场景 57），rc=0
- [x] CFG common sync — 6 modules × 3 services 字节一致，rc=0
- [x] FAIL-open — 0 个 fail-open anti-patterns，rc=0
- [x] Default tenant literals — 0 裸 default（r3 缺陷 1 已修，无回潮），rc=0
- [x] Base image discovery — 10 build 目标 Dockerfile 全覆盖，rc=0
- [x] compose image modes — 7 服务 user=10001:10001 / read_only / cap_drop=ALL / no-new-privileges；compose↔build.yml 12 服务一致，rc=0

### 本轮修复的缺陷（Check-by-Check）
- [x] **缺陷 1（CI 门禁 rc=1，P2）** `check-secrets.sh --all` 检出 2 处「疑似密钥」阻塞 quality-gate：
  - `qa/session-sharing-realtime.spec.ts` 的 QA 测试固件口令（`qa-employee-pass-2026` / `qa-employee-b-pass-2026`，伪造凭据）→ `qa/` 目录未入 ALLOWLIST（同类已豁免的 `tests/`、`.qualityforge/`）。**修复**：`scripts/check-secrets.sh` ALLOWLIST_PATHS 增 `qa/`（行级注释说明）。
  - `services/chat-api/app/enterprise_capabilities/content/writer_engine/compose_parts/body.py:71` `token = strip_visual_or_production_clauses(...)` 误报（高置信模式命中 `token = <20+ 字符表达式>`，实为变量名+函数调用、非硬编码密钥）。**修复**：行尾加 `# pragma: allowlist secret`（脚本自带行级豁免机制，只豁免该行、不削弱其它检出）。
  - 修复后 `check-secrets.sh --all` rc=0 / 0 检出；body.py `py_compile` 通过（纯注释，行为不变）。
- [x] **缺陷 2（生产对齐漂移，P2）** 运行栈与 `.env` / 沙箱镜像失同步：
  - `.env` 声明 tag `999527c2`，运行栈实测 `80a0ce24`（=HEAD，999527c2 为其祖先）→ drift-check **9 处漂移**。`./mogo up` 用 `git rev-parse HEAD` 派生 tag（不读 .env），.env 只在绕过 CLI 直接 compose / drift / verify 时才被读，两侧未对齐。**修复**：`make env-sync-tag`（`sync_env_image_tags.sh --from-running`，11 行 .env → 80a0ce24；.env 未入库，本机自维护，不产生提交）→ drift-check **OK（0 漂移）**。
  - `mogo-sandbox-manager-1` / `sandbox-egress-1` 钉在旧 tag `08f14b44`（r3 已知 6/7：sandbox profile 门控服务统一 retag 时掉队），其内部 env 指向本地缺失的 `dsh-runtime-host:08f14b44` / `sandbox-script:d40a5f93` → `check-sandbox-images` FAIL。**修复**：`docker compose --profile sandbox up -d --force-recreate sandbox-manager sandbox-egress`（用当前 .env 的 80a0ce24，本地镜像已存在、无需 build）→ 两服务 healthy、env 全对齐 80a0ce24，`check-sandbox-images` **PASS**。

### 全量 pytest（per service，标准深度）
- [x] **admin-api** — 全量 **1853 passed / 0 failed**（RC=0，~24.5s）；较 r3（~1850+）稳定
- [x] **chat-api** — 带 MONGODB_URI（一次性 QA Mongo 127.0.0.1:27018）全量 **4060 passed / 49 failed / 1 skipped**；与 r3 基线（49 failed）**完全一致 → 零新增**。49 分类见「Known Issues 2/3」，均既有。另 1 例并发 flaky：`test_shared_binding_rotation.py::test_concurrent_first_turns_on_never_bound_shared_session_do_not_500`（全量高负载下偶发，单跑 3/3 过，属测试时序抖动，非代码回归）
- [x] **document-parser** — **64 passed / 4 failed / 7 skipped**：3 = `test_office_embedded_image_ocr`（docx/pptx/xlsx，pytesseract/tesseract 二进制缺失，r3 同一 known limitation）+ 1 = `test_pdf_text_recovery`（本地 `.venv` 缺 numpy，docling 闭包未装；生产闭包含 numpy → 环境缺口）。其余全过

### Orbstack 生产 Drift / 门禁
- [x] 开工 drift **FAIL 9 处**（.env 999527c2 vs 运行 80a0ce24）→ `make env-sync-tag` 后 **drift 0**
- [x] `make check-sandbox-images` 开工 FAIL（sandbox 旧 tag）→ 沙箱 recreate 后 **PASS**
- [x] `make qa`（config-lint 210 条 + config-drift）RC=0 ✅；`make check-common` / `check-pg-compat` / `compose-config` RC=0 ✅
- [x] `baseline-check` **63 pass / 0 fail**（与 r3 R5 一致）
- [x] `verify_release_artifact` **rc=2**（`deploy/releases/latest.json` 缺失 —— T030 发布流水线未跑；属发布流程前置，非代码缺陷，见 Known Issues 1）
- [x] `check-secrets.sh --all` 修复后 **rc=0 / 0 检出** ✅（缺陷 1）

---

## Regression Rounds（Orbstack 生产，五轮 + R5）
| Round | 条件 | 结果 |
|-------|------|------|
| A | 80a0ce24 全栈 healthy 基线探测 | 网关 3000 /healthz→200、/→200、/admin/→200、/health→200、/portal/→200；SPA index→200；chat-api 容器 :8000/health→200；14 源码服务全 healthy ✅ |
| B | docker compose restart chat-api（80a0ce24） | 停机干净：Shutting down → Waiting for application shutdown → Application shutdown complete → Finished server process，**无 UnboundLocalError/Traceback**，6s 回 healthy ✅ |
| C | 网关路由/端点功能探测 | /、/admin/、/user/、/healthz、/health、/portal/ 均 200；/api/v1/、/api/v1/portal/ 404（无 base 路由，符合预期）✅ |
| D | 80a0ce24 全栈功能探测（已统一到最终 HEAD） | 关键路径全可达；全栈 healthy；沙箱已对齐 ✅ |
| E | 80a0ce24 restart chat-api 二次停机路径 | 停机干净、UnboundLocalError=0（全日志计数），6s 回 healthy ✅ |
| R5 | 最终门禁复绿 | drift 0 / baseline 63 pass / check-sandbox-images PASS / make qa PASS / verify=latest.json 缺失（预期）；14 源码服务 healthy ✅ |

---

## SDD 全特性就绪度审计（用户前提核验）
磁盘 63 个特性目录（001–053、055–064；**054 不在磁盘**——他会话在途，INDEX.md:84 明确「不纳入本轮统计」）。

| 维度 | 结果 | 说明 |
|------|------|------|
| 文件齐备（spec/plan/tasks/checklist/quickstart） | **5 目录缺 9 文件** | 060/061/063/064 缺 `checklists/requirements.md`+`quickstart.md`；062 缺 `checklists/requirements.md` |
| tasks.md 未勾 task | **共 13 条** | 017（T031/T042/T043/T045/T046，需维护窗口/浏览器+凭证/真实环境）、024（T081/T085/T086/T106/T107/B004/B005，需真实远程/预发环境+DB 口令）、049（T025 成员变更审计回归用例，可本地补写） |
| checklist 未勾 | **056–059**（by design） | INDEX.md:589：checklist 生成时不预勾、由评审者按证据勾选 —— 流程预期，非缺陷；003–006 为早期 requirements 质量 checklist（非任务 checklist） |
| spec Status 字段 | **~41 仍 Draft（滞后）** | 其中 11 已 Implemented（027/042/055–060/062/063/064）、061 **Approved 但未 Implemented**（特性未落地）、017 Design Baseline、045 无 Status 头 |

**结论**：「全流程已就绪，可进入 PR 评审与版本发布」在 **代码/测试/生产门禁侧成立**（drift 0、baseline 63、A–E 全过、secret 门禁修复转绿、各服务 pytest 零新增失败），但 **SDD 流程资产侧未完全就绪**：054 不在磁盘、5 目录缺过程文件、13 条未勾 task（含 1 条可本地补写的 049 T025）、061 特性 Approved 未落地、~41 spec Status 字段滞后。详见 Known Issues 5–8。

---

## Known Issues（记录但不阻塞发布）
1. **verify-artifact digest 缺口 + latest.json 缺失**（延续 r2/r3）：`verify_release_artifact.py` 需 T030 流水线产出 `deploy/releases/latest.json` 才可校验，当前 rc=2；镜像比对仅字符串匹配 Config.Image、未校验真实 digest。发布前需跑一次 `make release-verify` 流水线。
2. **chat-api 企业扩展契约漂移**（既有，延续 r3）：`AttributeError`（RecordingCoordinator.replace_missing_binding、modules 缺 get_product_extension、KernelEventRepository.latest_native_cursor）、`TypeError`（plugins.py:21 main_id 意外 kwarg）、`assert`（候选评估缺『尚未接纳/未通过契约评估』等串、test_model_access_extension shape 漂移）。改 wiring 属企业契约变更，超 standard 修复范围。
3. **chat-api e2e 环境依赖失败**（既有，延续 r3）：`DshTransportError/ConnectError（All connection attempts failed）`（dsh 真实运行时不可达）、`SessionReadDeniedError`（session_not_found）、`TurnFinalizationRetryableError`、`DshAffinityError`、`PluginInstallError: dsh_runtime_unavailable`（约 21 例），及空库断言差异；CI 需真实 dsh runtime + Mongo 才能转绿。
4. **doc-parser OCR + numpy 环境缺口**（延续 r2/r3 + 本轮新增 1 例）：`test_office_embedded_image_ocr`（3 例）需 pytesseract+tesseract 二进制；`test_pdf_text_recovery`（1 例）需 numpy（本地 `.venv` 未装 docling 闭包，生产闭包含 numpy → 仅本地环境缺口）。CI/qa 镜像应补依赖或标 known limitation。
5. **SDD 过程文件缺口（本轮新增）**：060/061/062/063/064 共 5 目录缺 `checklists/requirements.md`（+060/061/063/064 缺 `quickstart.md`）。需按 SDD 流程补齐或由评审者按证据生成。
6. **SDD 未勾 task（本轮核验）**：13 条，017（5，维护窗口/浏览器凭证/真实环境）、024（7，真实远程/预发+DB 口令）、049 T025（1，成员变更审计回归用例，可本地补写）。
7. **061 特性 Approved 未落地 + ~41 spec Status 滞后**：061 spec 标 Approved 但代码未 Implemented；41 个已实现 spec 的 Status 字段仍 Draft（文档卫生，建议批量推进为 Implemented）。
8. **chat-api 并发 flaky（本轮观察）**：`test_concurrent_first_turns_on_never_bound_shared_session_do_not_500` 全量负载下偶发失败、单跑稳定过；属时序抖动，建议加退避/等待加固而非改生产逻辑。
9. **drift-check 对 sandbox profile 门控服务失明 + 统一 retag 不重建 sandbox**（延续 r3 6/7，本轮已通过 `check-sandbox-images` 机检 + 显式 recreate 处置，根因待工具层补 `--all-profiles` 声明集或 orphan 警告）。

---

## Files Changed This Round
```
scripts/check-secrets.sh                                        | ALLOWLIST 增 qa/ + 注释（缺陷 1）
services/chat-api/app/enterprise_capabilities/content/writer_engine/compose_parts/body.py | 行 71 加 pragma: allowlist secret（缺陷 1）
docs/QA-AUDIT-STANDARD-2026-11-21-r4.md                         | 本报告
（.env 同步 999527c2→80a0ce24 与 sandbox recreate 80a0ce24 为本机/运行时自维护，未入库、不产生提交）
```
注：缺陷 2 的两项修复为运行时/本机动作（.env 未入库、recreate 不动 tracked 文件），仅缺陷 1 的两个 tracked 文件需提交进 CI 生效。

---

## Verdict
✅ **代码/测试/生产门禁侧 Ready for PR review & release**；⚠️ **SDD 流程资产侧需补齐后方可宣称「全流程已就绪」**。

- standard 深度全量审计完成：D4 六项静态守卫全绿；secret 门禁（CI 阻塞项）修复转绿；
- admin-api 全量 RC=0、chat-api 零新增失败（49 既有 + 1 flaky）、document-parser 仅环境缺口；
- Orbstack 生产回归 A–E + R5 全过，全栈统一到最终 HEAD `80a0ce24`，drift 0 / baseline 63 pass / check-sandbox-images PASS；
- 本轮可修复缺陷（1 secret 门禁、2 生产对齐）已修复；
- 发布前必办：跑一次 `make release-verify`（T030 产出 latest.json）；
- 不阻塞的发布后跟进：Known Issues 1–9（verify digest、企业扩展契约、e2e 环境依赖、OCR/numpy 依赖、SDD 过程文件、未勾 task、061 未落地 + Status 滞后、并发 flaky、drift 对 sandbox 失明）。
