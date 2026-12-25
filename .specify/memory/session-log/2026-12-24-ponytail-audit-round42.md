# 第42轮 ponytail-audit（2026-12-24）

幂等键：ponytail-audit-round42-2026-12-24
提交：见本轮 commit（fix(audit): 修复第42次审计终态作业重投递重复执行问题）

## 缺陷（自查：document-parser 终态作业重投递重复执行）

- 第39轮在 document-parser app/repositories/job_repository.py 的 mark_job_running 中，为 status 加了 `$nin [succeeded, failed]` 的 CAS 过滤，matched_count==0 时直接 return；但三个 Celery task（app/tasks/document_parsing.py、document_indexing.py、preview_conversion.py）都忽略了这个返回值继续执行。
- 触发：Celery 在 ack 丢失/worker 崩溃后重投递已终态（succeeded）的 job；task 再次 mark_job_running 命中 0 行但仍跑 run_document_parse / run_document_index，重复解析/索引；update_job_progress 未过滤终态，会把 progress 从 100 改成 25→90；成功后 post_callback 再次发 success 回调（注释已明示回调非幂等）。
- 修法：
  - app/repositories/job_repository.py：mark_job_running(job_id) -> bool，返回 result.matched_count > 0；update_job_progress 的 filter 增加 `status: {$nin: [succeeded, failed]}`。
  - app/tasks/document_parsing.py、document_indexing.py、preview_conversion.py：改为 `if not mark_job_running(job_id): return`。
  - tests/test_document_parse_task.py：两处 monkeypatch 的 lambda 由返回 None 改为返回 True。
  - 新增 tests/test_round42_terminal_redelivery.py：终态 mark_job_running 返回 False、update_job_progress 不改终态 progress、终态 task 重投递跳过解析与回调。

## 验证

- document-parser：PYTHONPATH=. ./.venv/bin/pytest tests/test_round42_terminal_redelivery.py tests/test_document_parse_task.py tests/test_round39_job_state_cas.py -q → 7 passed。
- document-parser 全量（--ignore=tests/test_wiki_pipeline.py）通过；tests/test_wiki_pipeline.py 是其他会话新建 untracked 文件且依赖缺失的 docs/knowledge-rag-upgrade-plan.md，非本轮问题，未触碰。
- scripts/check_python_static.py services/document-parser/app --service document-parser passed（silent-except 10/10）；check_default_tenant_literals.py 通过。
- check_fail_open_patterns.py 的 1 处（services/chat-api/app/connectors/dingtalk/stream_client.py:104）与 check_uuid_hex_usage.py 的 36 处 uuid4().hex 均为其他会话在途改动，非本轮文件。
