# 第36轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round36-2026-12-24

## 范围
第36轮审计（基线 HEAD 17c1a399）。本轮修复 admin-api 的 3 个确定性后端缺陷：登录 challenge 并发重放、灰度接口非法数值 500、小时/分钟监控窗口 totals 少算。audit35-chat 产出的 5 个 chat-api 缺陷（配额短路、fork 泄露压缩摘要、3 处唯一索引 check-then-insert 500）留待第37轮修复；audit35-web 未修的 2 个前端竞态留待后续轮次。

## 改动
- services/admin-api/app/api/routes/auth.py：select_tenant 消费 challenge 的 update_one filter 增加 "status": "active"，并按项目既有 matched_count 兼容范式校验匹配数，未匹配时返回 409，阻止并发重放同一 challenge 签发多个租户会话。
- services/admin-api/app/api/routes/skill_canary.py：_parse_ladder 的 ratio / min_samples 与 create_rollout 的 version / stable_version / current_step、record_rollout_calls 的 calls / errors 均以 try/except (TypeError, ValueError) 捕获并返回 400，避免非法请求体触发 500。
- services/admin-api/app/services/skill_market/skill_monitoring.py：hour / minute 分支的 totals 直接汇总窗口内真实日桶（calls / success / errors），不再累计按整日 steps 分摊并四舍五入后的近似槽位，修复跨日窗口系统性少算；series 仍标 approximate=True。
- services/admin-api/tests/test_login_tenant_status.py：新增 select_tenant challenge 原子消费回归测试（第二次请求 409）。
- services/admin-api/tests/test_skill_canary_validation.py：新增灰度数值字段 400 校验测试。
- services/admin-api/tests/test_skill_monitoring.py：新增 hour 窗口 totals 使用真实日桶的回归测试。

## 验证
- python3 -m pytest -q（services/admin-api 全量）：全部通过，无失败。
- python3 scripts/check_python_static.py services/admin-api/app --service admin-api：passed（silent-except 24/24 未增）。
- python3 scripts/check_fail_open_patterns.py / check_default_tenant_literals.py / check_uuid_hex_usage.py：均通过。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。
