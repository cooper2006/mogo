# QA Audit Report — Standard Depth
# mogo project — 2026-11-19 r3 (final)

## Summary
- **Baseline HEAD**: b8a0b659 → c41c9731 → 2e57421c → 17fe1e67 → f849c52e → **41589fdf**（本轮提交链；并行会话 81bce17a 全栈统一重建夹在其间）
- **All D4 static guards**: PASS（6/6，含本轮修复的 default tenant literals）
- **Drift / verify / baseline**：f849c52e 与最终 docs-only HEAD 41589fdf 两轮全栈重建后均 drift 0、verify 0、baseline 63 pass / 0 fail ✅（docs 提交不改镜像层，retag 即归零）
- **Admin-api pytest**: 全量 RC=0 全绿（约 1850+ 用例；较 r2 的 624 随 045/062 特性增长）✅
- **Chat-api pytest**: 带 QA Mongo 全量 **49 failed**，其中 **本窗口零新增**（HEAD 53 ⊂ baseline 81bce17a 的 60，comm head-only=0），并已顺带修复 4 例（技能预取离线契约 3 + perf 基线路径 1）
- **Document-parser pytest**: 仅 3 failed = test_office_embedded_image_ocr（OCR 外部二进制缺失，与 r2 同一 known limitation），其余全过
- **Orbstack 生产回归**: A–E 五轮全过 + R5（最终 HEAD retag 重建复绿）；重启 chat-api 停机路径干净（无 UnboundLocalError）

> 用户诉求（m01615）：「standard 深度全量 QA 审计，产出可逐条勾的报告并修复问题；以 orbstack 为准生产环境多轮回归」。本报告即交付物；缺陷 1–7 见下，均已修复或定性。

---

## Check-by-Check (tick items)

### D4 Static Guards（6 项）
- [x] A7 uuid — 无新增 uuid4().hex 实体主键（存量 79 / 允许场景 57），rc=0
- [x] CFG common sync — 6 modules × 3 services 字节一致，rc=0
- [x] FAIL-open — 0 个 fail-open anti-patterns，rc=0
- [x] Default tenant literals — 修复后 0 裸 default（见缺陷 1），rc=0
- [x] Base image discovery — 10 build 目标 Dockerfile 全覆盖，rc=0
- [x] compose image modes — 7 服务 user=10001:10001 / read_only / cap_drop=ALL / no-new-privileges；compose↔build.yml 12 服务一致，rc=0

### 本轮修复的缺陷（Check-by-Check）
- [x] **缺陷 1（宪章 III / 060 SC-4 违规，P2）** 门户读侧 4 处裸 `"default"` 租户字面量（listings.py:246/249、requests.py:247/250）→ 归一到 `app.core.tenant.DEFAULT_TENANT_ID`；check_default_tenant_literals.py 由 FAIL→OK。提交 c41c9731
- [x] **缺陷 2（测试与默认漂移，P3）** test_catalog_l1_filter_soft_switch 仍断言旧默认 L1 过滤关闭，但 045 P3 已把 `PORTAL_L1_FILTER_ENABLED` 默认改为 True → 测试同步新默认（默认裁剪为空、显式 False 时含 skill-l1）。提交 c41c9731
- [x] **缺陷 3（运行时崩溃，P1）** chat-api `shutdown_event` 的 global 声明漏 `_token_usage_reconcile_task`（main.py:691），任何一次停机必抛 UnboundLocalError（45683f05 加入 startup 侧却漏改 shutdown 侧）→ 补齐 global；生产 4 服务停机根因链一环。修复被并行会话 757f92b1 吸收，本轮补回归守卫 test_main_shutdown_globals.py（3 passed）。提交 2e57421c
- [x] **缺陷 4（数据治理，P2）** admin-api `tenant_purge.py` 的 TENANT_SCOPED_COLLECTIONS 漏 `employee_releases`（045 发布快照集合）→ 租户注销漏删该集合。补入集合名，test_tenant_purge 39 passed。提交 17fe1e67
- [x] **缺陷 5（测试假件漂移，P3）** admin-api capability_assets 两处测试假件未同步 045 P3：`_matches` 不支持 `$or/$exists/Mongo缺失匹配`；`_AssetsCol` 缺 `update_one`（register 的 upsert 路径）→ 升级假件，32 passed。提交 17fe1e67
- [x] **缺陷 6（测试契约漂移，P3）** chat-api test_prepare_skill_offline.py 锚定已删除的 MOGO_OFFLINE_ONLY 硬离线接口（ad603035），062 批次（1e5ac454/e7fc9b83）已改为「在线安装+缓存落共享卷」→ 整文重写对齐新契约，4 passed。提交 f849c52e
- [x] **缺陷 7（测试路径 bug，P3）** chat-api test_perf_budget.py:187 benchmarks 根 `parents[3]→parents[4]`（指向仓库顶层 benchmarks/perf_baselines/baselines.yaml）→ 13 passed。提交 f849c52e

### Service-level Pytest
- [x] **admin-api** — 全量 RC=0 全绿（约 1850+ 用例）；缺陷 4/5 修复后无残留失败
- [x] **chat-api** — 带 MONGODB_URI（一次性 QA Mongo 127.0.0.1:27018）全量 49 failed；三角验证：baseline 81bce17a 同环境 60 failed，HEAD 53（修复前）⊂ 60（head-only=0）→ **本轮零新增失败**。剩余 49 分类见「Known Issues」，均为既有环境依赖/企业扩展契约漂移，非本轮引入
- [x] **document-parser** — 仅 3 failed = OCR（pytesseract/tesseract 二进制缺失），与 r2 同一 known limitation；其余全过

### Orbstack Production Drift
- [x] 开工时 drift FAIL 5 处（:latest 声明 vs git-SHA 实测）→ 机理：drift-check 用 HEAD short SHA 注入声明镜像，运行态停留在旧 SHA。`./mogo up --build` 统一到 f849c52e 后 drift 0 / verify 0 / baseline 63 pass
- [x] 报告以 docs-only 提交落盘后 drift-check 按机理再次提示漂移（非缺陷）→ 最终 `./mogo up --build` retag 到最终 HEAD，**全栈源码服务统一 = 报告 HEAD，drift 0**（见 R5）
- [x] 停机 4 服务（chat-api/document-api/document-worker/gateway）根因：并行会话 10:16 重部署时缺陷 3 令 chat-api 停机崩溃 + admin-api 唯一索引冲突启动失败 → 已由 8e1d4afc/e7363498 修复，全栈重建后恢复 healthy

---

## Regression Rounds（Orbstack 生产，五轮）
| Round | 条件 | 结果 |
|-------|------|------|
| A | 81bce17a 全栈 healthy 基线探测 | 网关 3000 /healthz→200、/→200；镜像内 shutdown 守卫生效；日志无 UnboundLocal ✅ |
| B | docker compose restart chat-api（81bce17a） | 停机干净：Waiting for application shutdown → Application shutdown complete → Finished server process，8s 回 healthy ✅ |
| C | 网关路由/端点功能探测 | 关键路径可达 ✅ |
| D | f849c52e 全栈重建后功能探测 | 网关 /healthz、/、/admin/ 均 200；portal/* 经网关 401（鉴权墙，符合预期）；chat-api /health 容器内 200 ✅ |
| E | f849c52e restart chat-api 停机路径 | 无 UnboundLocalError/Traceback，shutdown complete，12s 回 healthy ✅ |
| R5 | 41589fdf（docs-only）重建 retag | drift 0（60 项/13 服务）、verify 0（12 服务）、baseline 63 pass；13 源码服务 healthy。发现观察 6：sandbox profile 门控服务不在 drift 视野 |

---

## Known Issues（记录但不阻塞发布）
1. **verify-artifact.sh digest 缺口**（延续 r2）：镜像比对仅字符串匹配 Config.Image，未校验真实 digest；旧镜像残留风险，治理待办。
2. **chat-api 企业扩展契约漂移**（既有）：test_model_access_extension.py 要求 available_models 端点有 principal 参数 + list_chat_model_options/get_product_extension 模块级符号 + policy.filter_options 过滤；现实端点无 principal/无政策消费（社区版 policy=None 行为不变）。改 wiring 属企业契约变更，超 standard 修复范围。resolve_model_id(main_id=…) vs 测试断言 tenant_id、dsh_plugins 缺 assess_existing_installation、skills 无 resource_access_policy 同类。
3. **chat-api e2e 环境依赖失败**（既有）：dsh 真实运行时的 stream read timeout、SessionReadDeniedError、dsh_runtime_unavailable 等（约 21 例），及空库断言差异（AssertionError 类）；CI 需真实 dsh runtime + Mongo 才能转绿。
4. **doc-parser OCR 依赖**（延续 r2）：test_office_embedded_image_ocr 需 pytesseract + Tesseract 二进制，CI/qa 镜像缺失致 3 例必败，应补依赖或标 known limitation。
5. **_panwei_init_backend async fixture**（延续 r2）：sync test 依赖 autouse async fixture，需 pytest-asyncio 或重构——本轮 chat-api 已在 QA Mongo 下跑通主体，此项影响面收窄但未根除。
6. **drift-check 对 sandbox profile 门控服务失明（假绿面，机理确诊）**：sandbox-manager/sandbox-egress 由 `profiles: ["sandbox"]` 门控，`./mogo drift` 的 `docker compose config`（未带 --profile）声明集里根本没有这两个服务 → 运行容器不参与比对。实测 mogo-sandbox-manager-1 运行 81bce17a 而 drift 判 OK；共享同一镜像的 deployment-observer 因未被门控已统一到 41589fdf（81bce17a..41589fdf 区间无 sandbox 源码提交，镜像内容一致，无实际行为风险）。建议：drift-check 增加 `--all-profiles` 声明集或对「在运行但不在声明集」的项目容器做 orphan 警告；或按现行惯例显式声明 sandbox 服务钉版策略。
7. **`./mogo up --build` 默认 profile 不重建 sandbox-manager/sandbox-egress**：与观察 6 同源——统一 tag 时它们天然掉队，previous session「第三方钉版不纳入统一 tag」的口径与工具行为一致但未文档化，建议写入 deploy 文档。

---

## Files Changed This Round
```
services/chat-api/app/services/portal/listings.py          | DEFAULT_TENANT_ID 归一（缺陷1）
services/chat-api/app/services/portal/requests.py          | DEFAULT_TENANT_ID 归一（缺陷1）
services/chat-api/tests/test_portal_requests.py            | L1 软裁剪测试同步新默认（缺陷2）
services/chat-api/tests/test_main_shutdown_globals.py      | 新增：shutdown/startup global 一致性守卫（缺陷3）
services/admin-api/app/services/tenant_purge.py            | TENANT_SCOPED_COLLECTIONS 补 employee_releases（缺陷4）
services/admin-api/tests/test_capability_assets_admin.py   | 假件 _matches 支持 $or/$exists/Mongo缺失（缺陷5）
services/admin-api/tests/test_capability_assets.py         | 假件 _AssetsCol 补 update_one upsert 合并（缺陷5）
services/chat-api/tests/services/test_prepare_skill_offline.py | 整文重写对齐 062 缓存落卷契约（缺陷6）
services/chat-api/tests/observability/test_perf_budget.py  | benchmarks 根路径 parents[3]→[4]（缺陷7）
docs/QA-AUDIT-STANDARD-2026-11-19-r3.md                    | 本报告
```
注：main.py 的缺陷 3 生产修复由并行会话 757f92b1 落盘（吸收了本轮工作区补丁）；本轮负责守卫测试与全量回归。

---

## Commits This Round（origin/main 推送链）
- c41c9731 fix(chat-api): 门户读侧租户值经 DEFAULT_TENANT_ID 归一 + L1 软裁剪测试同步新默认（缺陷 1/2）
- 2e57421c fix(chat-api): shutdown_event 补齐 _token_usage_reconcile_task 的 global 声明（缺陷 3 守卫测试）
- 17fe1e67 fix(admin-api): 租户清除补 employee_releases + 能力资产测试假件同步 045 P3（缺陷 4/5）
- f849c52e test(chat-api): 技能预取离线测试对齐 062 缓存落卷契约 + 性能基线路径修正（缺陷 6/7）
- 41589fdf docs(qa): standard 深度全量 QA 审计报告 r3 + 当日 session-log

---

## Verdict
✅ **Ready for PR review & release** — standard 深度全量 QA 审计完成：
- D4 六项静态守卫全绿（含本轮修复的 default 租户字面量）；
- admin-api 全量 RC=0、chat-api 零新增失败、document-parser 仅 OCR known limitation；
- Orbstack 生产回归 A–E + R5 全过，全栈源码服务统一到最终 HEAD，drift 0 / verify 0 / baseline 63 pass；
- 7 个缺陷全部修复或定性（缺陷 1–5 为代码/配置，缺陷 6–7 为测试契约同步）。

发布后跟进（不阻塞）：Known Issues 1–7（verify digest、企业扩展契约、e2e 环境依赖、OCR 依赖、async fixture 根除、drift 对 sandbox profile 失明、sandbox 服务钉版口径文档化）。
