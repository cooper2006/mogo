# 第34轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round34-2026-12-22

## 范围
第34轮审计（基线 HEAD 4810964d）。承接第33轮留档与用户指向：admin-api skill_market/canary.py 的 scan_and_auto_rollback / scan_and_advance_ladder 用「读快照 → replace_one 整文档覆盖」；同文件族 routes/skill_canary.py 的 advance/shadow/rollback 三处亦为同类整文档覆盖。实时流量 record 端点（第29轮）已用 $inc 累加 call_count/error_count，扫描器或路由再用旧快照回写就会抹掉并发增量，导致灰度错误率失真、可能误回滚或误推进。

## 改动
- services/admin-api/app/services/skill_market/canary.py：新增 `_rollout_update_fields(rollout)`，取 `_rollout_to_row` 后剔除 skill_id / call_count / error_count，只留下决策自有字段（state、traffic_ratio、ladder、current_step、ladder_history、shadow_enabled、version、stable_version、target_tenants、updated_at）。
- scan_and_auto_rollback / scan_and_advance_ladder：由 `replace_one({skill_id}, _rollout_to_row(rollout))` 改为 `update_one({skill_id}, {"$set": _rollout_update_fields(rollout)})`，不再用旧快照回写计数。
- services/admin-api/app/api/routes/skill_canary.py：advance_rollout / toggle_shadow / do_rollback 三处同类 replace_one 也改为 update_one + $set（导入 helper）；create 的 upsert replace_one 保留（新建行）。
- 测试：test_canary_ratio.py 两处扫描器假集合 replace_one → update_one($set)，并新增 `test_scanners_do_not_overwrite_concurrent_counter_increments`：快照返回后模拟并发 $inc（call_count +7、error_count +1），回滚与推进后计数保持 107/51、107/3，且 $set 不含 call_count / error_count；test_skill_market.py 两处假集合同样改 update_one 并断言 $set 不含计数。

## 验证
- services/admin-api 全量 pytest：exit 0，2053 项无 failed。
- test_canary_ratio.py + test_skill_market.py：44 passed。
- check_python_static.py admin-api passed（silent-except 24/24 未增）；check_fail_open_patterns OK；check_default_tenant_literals OK；check_uuid_hex_usage OK。
