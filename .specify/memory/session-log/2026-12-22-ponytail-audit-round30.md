# 第30轮 ponytail-audit 收尾记录

- 幂等键：ponytail-audit-round30-2026-12-22
- 日期：2026-12-22
- 基线 HEAD：4544882c926885de4808a222818f9676d53f1153

## 1. 幂等键
ponytail-audit-round30-2026-12-22

## 2. 范围
全库只读审计（第30轮）。子代理 audit30-scheduled/admin-export/frontend-nav/infra-cicd 中 3 个因 HTTP 400 INVALID_REQUEST 失败，audit30-scheduled 长时间运行后返回报告；lead 亲自读码核验所有候选后定稿。
重点核验：scheduled_tasks（scheduler/runner/repository/dsh_execution/schedule/time_contract）、governance/approval_kernel、capability_preferences/store、knowledge_references/access、sandbox-manager 模块清单、skills.py 批量删除权限、auth.py refresh family 吊销。

## 3. 改动
- 修复 S1（关闭竞态）：services/chat-api/app/scheduled_tasks/scheduler.py 的 stop() 原只 cancel 调度循环 _task 并 await scheduled_dsh_execution.shutdown()，完全未引用 _run_tasks（dispatch_now 派生的手动运行任务）。手动「立即运行」任务在 stop() 后仍停在 runner.start()，若它在 shutdown() 之后才走到 dsh_execution.py 的 create_task(_observe)，该 observer 永远不会被取消，会在关停后继续写 RUNS/JOBS。修复：stop() 先 cancel 并 gather 所有 _run_tasks，再 shutdown observers。
- 新增测试：services/chat-api/tests/scheduled_tasks/test_scheduler_stop.py::test_stop_cancels_and_drains_manual_run_tasks，验证 stop() 取消并 drain 手动任务、_run_tasks 清空、shutdown 调用。
- 未修（按宁缺毋滥原则，附理由）：M1 once 任务失败即永久丢弃——属 at-most-once 设计语义，run 已标记 failed 可见，修复需改 runner.start 契约（返回/抛错）与调度推进逻辑，架构级；S2 陈旧 running 恢复双执行——需改心跳阈值对齐或查询 DSH active_turn 存活，架构级；N3 _recover_pending 内联阻塞 dispatcher——Nice 级性能，任务量小可忽略；N4 job_wall_time 对 aware datetime 剥离时区——正常路径存 naive，仅导入/迁移 aware 输入触发；N5 _status 把 unknown 判 failed——需 outcome 超 1000 条 FIFO 淘汰才触发，极低概率。
- 明确无缺陷方向（已读码核验）：approval_kernel 全套 revision CAS + 幂等重放 + fail-closed deadline + 审计 outbox；capability_preferences/store 版本乐观锁；knowledge_references/access 走 policy 收窄；skills.py:577-590 删除 skill 前的 find_one 带 tenant 收窄；auth.py:1245-1256 refresh family 吊销按 session_id=family_id 精确匹配；scheduler/repository 的 claim/fail/recover 均带 tenant 收窄。

## 4. 验证
- services/chat-api pytest tests/scheduled_tasks -q --tb=short -p no:warnings：15 passed（含新增用例）
- python3 scripts/check_python_static.py services/chat-api/app --service chat-api：passed（silent-except 61/64 冻结上限，非本轮引入）
- python3 -m py_compile scheduler.py：COMPILE_OK
- 新增测试文件 ast.parse：OK
- 工作区基线：仅其他会话 untracked（.aider-desk/、.rpi/、2026-12-18-v0.2.13-release.md、2026-12-21-intro-v4-html*.md），全程未触碰。
