# 第38轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round38-2026-12-24

## 范围
第38轮审计（基线 HEAD de67e164）。本轮修复 audit37-web 报告的 5 个确定性缺陷：CI 门禁失效（config_drift 敏感键检查被 codeRef 块吞掉且 --json 恒返回 0、verify_rollback_baseline 空基线 TypeError、check_pg_compat_pipeline_stages 大小写漏报 $replaceRoot/$bulkWrite）与 2 处前端异步乱序（OrganizationUsersPage 部门切换、useDesktopWorkspaceSummary 会话/事件刷新）。audit35-web 剩余 2 个竞态与 audit37-infra 的 5 个缺陷留待后续轮次。

## 改动
- scripts/config_drift.py：敏感键占位检查移出 codeRef 块对所有 item 执行；缺失/非法/越界/非字段声明行 codeRef 显式追加 failure；--json 分支有 failures 时返回 1。
- scripts/verify_rollback_baseline.py：base_val is None 单独返回 {"ok": False, "reason": "baseline unavailable"} 并置 all_ok=False；零基线分支仅处理数值 0；非 JSON 打印改为 m.get() 防 KeyError。
- scripts/check_pg_compat_pipeline_stages.py：extract_stages_from_string 与 extract_stages 集合内 "replaceRoot"/"bulkWrite" 改为小写 "replaceroot"/"bulkwrite"，修复 $replaceRoot 等违规漏报。
- apps/user-web/src/composables/desktop/useDesktopWorkspaceSummary.ts：workspaceSummaryRequest 统一覆盖 refresh 与 eventCount watch，await 后校验序号与当前 sessionId 才写 summary.value。
- apps/admin-web/src/views/organizations/OrganizationUsersPage.vue：新增 usersLoadSeq，loadUsers 在 await 后按序号收敛赋值 users.value。
- scripts/tests/test_round38_gate_fixes.py：新增 6 个 CI 门禁回归测试。
- apps/user-web/tests/desktop-workspace-summary-race.test.ts + apps/user-web/package.json：新增延迟 Promise 驱动的请求乱序回归测试及 test:desktop-workspace-summary script。

## 验证
- python3 -m pytest -q scripts/tests/test_round38_gate_fixes.py：6 passed。
- python3 scripts/config_drift.py --strict --json：210 checked 0 failures；python3 scripts/check_pg_compat_pipeline_stages.py：通过。
- apps/user-web：npm run typecheck 通过；npm run lint 0 errors（11564 warnings）；npm run test:desktop-workspace-summary 通过。
- apps/admin-web：npm run typecheck 通过；npm run lint 7 errors 均为存量复杂度/no-useless-assignment，本轮未新增。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。
