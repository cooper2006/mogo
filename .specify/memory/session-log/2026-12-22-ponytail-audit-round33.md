# 第33轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round33-2026-12-22

## 范围
第33轮审计（基线 HEAD 4ef8d58d）。4 个只读子代理全部因配额 HTTP 429 失败，由 lead 亲自审计。承接第32轮留档的 Should：chat_file_previews 本地办公文件缺失时 `stat()` 抛 FileNotFoundError → 路由 500。修复 chat-api 服务与测试。

## 改动
- services/chat-api/app/services/chat_file_previews.py::get_or_start_preview：本地存储先 `is_file()` 判断，缺失返回 `{kind, status: "failed", error: "File not found"}`；读取阶段 `read_bytes` 增加 `except FileNotFoundError` 同样返回 failed，覆盖 stat 之后文件被并发删除的窗口。此前 `local_file_path(object_path).stat().st_size` 抛未捕获异常冒泡成 500。与 `_text_content` 已有的「缺失文件先判 404」一致。
- services/chat-api/tests/services/test_chat_file_previews.py：新增 `test_missing_local_source_returns_failed_preview`（文件根本不存在，未调用 read_bytes）与 `test_local_source_removed_before_read_returns_failed_preview`（stat 后读取前文件消失）。

## 验证
- `tests/services/test_chat_file_previews.py`：6 passed。
- chat-api 全量 pytest：exit 0，无 failed。
- check_python_static.py chat-api passed（silent-except 61/64 未增）；check_fail_open_patterns.py OK；check_default_tenant_literals.py OK。
- 未修（留档）：admin-api skill_market/canary.py 的 scan_and_auto_rollback / scan_and_advance_ladder 仍用 read→replace_one 整文档覆盖（与第29轮修的 record 端点同类，但为后台扫描器、需 CAS 重写，本轮未纳入）；projects upsert 并发 E11000（架构级）。
