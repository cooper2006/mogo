# 第31轮 ponytail-audit 收尾记录

- 幂等键：ponytail-audit-round31-2026-12-22
- 日期：2026-12-22
- 基线 HEAD：fcb7f53b6ab4812c748a23580ae431f632d748d6

## 1. 幂等键
ponytail-audit-round31-2026-12-22

## 2. 范围
全库只读审计（第31轮）。子代理首轮因 HTTP 429 全数失败，lead 亲自读码核验。
重点核验：auth.py 的 register/portal-ticket/portal-exchange/select-tenant 与口令策略、admin-api 的 directory/invite_history/invite_members/hooks/setup_repository、sandbox-egress/proxy 的 SSRF 防护、spreadsheets/portal requests 的 rows[0] 边界、静态模式（assert/mutable-default/naive datetime/secret 比较/TODO）。

## 3. 改动
- 修复（check-then-act 竞态）：services/chat-api/app/api/endpoints/auth.py 的 register 端点先用 find_one 检查邮箱，再经 PBKDF2 120000 轮哈希（耗时窗口大）才 insert_one；并发注册同一邮箱时第二个请求虽被 (tenant_id, login_name) 唯一索引兜底不会重复入库，但会抛未捕获 DuplicateKeyError → 500。rate limit 是 per-process per-IP，挡不住不同 IP 并发。修复：导入 pymongo.errors.DuplicateKeyError，insert_one 包 try/except，命中唯一键冲突时返回与预检一致的 ApiResponse(code=409, message="该邮箱在此组织下已注册，请直接登录")。
- 新增测试：services/chat-api/tests/api/test_auth_register_race.py::test_register_duplicate_insert_returns_409，内存假集合令 find_one 返回 None 但 insert_one 抛 DuplicateKeyError，打桩 register 全部模块依赖，断言返回 409 且确实调用了 insert_one。
- 明确无缺陷方向（已读码核验，勿重复扫描）：portal-ticket/portal-exchange 签名 fail-closed + mark_ticket_exchanged 条件更新 accept-once；directory._claim_invite 用 update_one({_id,status:active}) CAS 防并发多账号；invite_history revoke / invite_members list / hooks _own_rule 均带 tenant/purpose/user_id 收窄；setup_repository acquire/release 用 find_one_and_update CAS + lock_token 过滤；sandbox-egress CONNECT 与绝对 URL 均走 _public_destination（getaddrinfo + is_global + 排除保留网段）；spreadsheets.py:39 与 portal/requests.py:466 的 rows[0] 均有前置空判断。

## 4. 验证
- services/chat-api pytest tests/api/test_auth_register_race.py -q --tb=short -p no:warnings：1 passed
- services/chat-api pytest auth 相关 4 文件（含 test_auth_register_race / test_auth_sso_privilege_and_login_rate_limit / test_auth_portal_sso / test_auth_messages）：23 passed
- python3 scripts/check_python_static.py services/chat-api/app --service chat-api：passed（silent-except 61/64 冻结上限，非本轮引入）
- 工作区基线：仅其他会话 untracked（.aider-desk/、.rpi/、2026-12-18-v0.2.13-release.md、2026-12-21-intro-v4-html*.md），全程未触碰。
