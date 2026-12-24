# 第37轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round37-2026-12-24

## 范围
第37轮审计（基线 HEAD 5920ee9b）。本轮修复 chat-api 的 5 个确定性后端缺陷：未开通企业 org_total=0 导致永久 402、fork 会话泄露内部压缩摘要、3 处唯一索引 check-then-insert 并发重复操作 500。audit35-web 剩余 2 个前端竞态与 audit37-web / audit37-infra 新发现的缺陷留待后续轮次。

## 改动
- services/chat-api/app/core/quota_policy.py：org_total<=0 视为不限层，remaining 仅按用户配额计算且 limiting_scope="user"，消除企业未开通时永久 402。
- services/chat-api/app/api/endpoints/sessions.py：fork 查询排除 message_type="context_summary" 与 compacted=True，避免内部压缩摘要泄露并被重建为普通消息。
- services/chat-api/app/services/resource_feedback/service.py：toggle_like / toggle_comment_like 的删除与新增均按完整唯一键执行，新增使用 update_one(..., upsert=True, $setOnInsert 生成 generate_hex32_id())，仅在 upserted_id 存在时写通知，消除并发双击点赞 500 与重复通知。
- services/chat-api/app/services/skill_sharing/distribution.py：record_accept 去掉 find_one，单次 update_one(..., upsert=True) 并生成 generate_hex32_id()，消除并发安装同一技能分享 500。
- services/chat-api/app/services/personal_knowledge/service.py：share 新增分支改 update_one(..., upsert=True) 并生成 generate_hex32_id()，保留原 can_reshare 分支语义，消除并发重复分享 500。
- services/chat-api/tests/services/test_resource_feedback.py / test_skill_sharing.py / test_personal_knowledge.py / test_direct_skill_sharing.py：升级 fake Collection 支持 upsert / $setOnInsert / upserted_id，并新增并发 upsert 回归测试。
- services/chat-api/tests/test_quota_unprovisioned_org.py：新增 org_total=0 时用户配额仍生效回归测试。
- services/chat-api/tests/test_round19_security_fixes.py：新增 fork 排除内部压缩消息回归测试。

## 验证
- python3 -m pytest -q（services/chat-api 全量）：全部通过，无失败。
- python3 scripts/check_python_static.py services/chat-api/app --service chat-api：passed（silent-except 61/64 未增）。
- python3 scripts/check_fail_open_patterns.py / check_default_tenant_literals.py / check_uuid_hex_usage.py：均通过（新增主键已统一使用 generate_hex32_id）。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。
