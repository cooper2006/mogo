# 第39轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round39-2026-12-24

## 范围
第39轮审计（基线 HEAD 5f0e1f6b）。本轮修复 audit37-infra 报告的 5 个确定性缺陷：sandbox-manager 的 4 处并发/资源泄漏（execute 与 dispose/freeze 竞态、dispose 网络清理失败泄漏租约、plugin_runtimes.dispose 清理失败泄漏租约、Skill 构建失败泄漏 Docker 网络）与 document-parser 的终态 CAS 缺失（late-ACK 重投递把 succeeded 回退 running 并重复回调）。

## 改动
- services/sandbox-manager/app/task_containers.py：execute 取得 slot 后在 lease.lock 内校验租约身份，已释放则抛 RuntimeError("Sandbox task was disposed")；异常 dispose 移出 lease.lock；dispose/freeze 在 lease.lock 内复查租约身份；dispose 外层 try/finally 保证网络清理失败仍 pop 租约并保存状态。
- services/sandbox-manager/app/main.py：run_task_call 将 "Sandbox task was disposed" 与容器 404 HTTPStatusError 映射为 HTTP 409，其余 RuntimeError 保留 429。
- services/sandbox-manager/app/plugin_runtimes.py：dispose 用 try/finally 保证 _cleanup 抛错时仍移除租约并持久化。
- services/sandbox-manager/app/skill_environments.py：_build finally 用 try/finally 保证 disconnect_network 抛错仍执行 remove_network。
- services/document-parser/app/repositories/job_repository.py：mark_job_running 过滤 status $nin [succeeded, failed] 且 matched_count==0 早退；mark_job_succeeded/failed 过滤 status $ne succeeded。
- services/sandbox-manager/tests/test_round39_concurrency_fixes.py：新增 4 个并发/泄漏回归测试。
- services/document-parser/tests/test_round39_job_state_cas.py：新增 2 个终态 CAS 回归测试。

## 验证
- services/sandbox-manager：python3 -m pytest -q 91 passed。
- services/document-parser：python3 -m pytest -q tests/test_round39_job_state_cas.py 2 passed；全量仅 3 个 test_office_embedded_image_ocr 因环境缺 OCR 依赖失败（与本轮无关）。
- python3 scripts/check_python_static.py（sandbox-manager / document-parser）、check_fail_open_patterns.py、check_default_tenant_literals.py、check_uuid_hex_usage.py：均通过。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。
