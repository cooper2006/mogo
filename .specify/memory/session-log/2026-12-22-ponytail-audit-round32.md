# 第32轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round32-2026-12-22

## 范围
第32轮审计（基线 HEAD 5a60cb3b），子代理 audit32-quota / audit32-admin-resource 报告 + lead 亲读核验后确认 3 个确定性缺陷；修复 chat-api、admin-api 共 5 个源文件（含 1 新增测试文件），跨端 quota 逻辑同步。未触碰其他会话在途的 untracked 文件。

## 改动
- 配额短路（S1，chat-api + admin-api quota_policy.py）：org/user total 均为 0 但存在有限 team/project scoped 层时，原无限额短路条件 `org_total<=0 and user_total<=0` 会把有限 scoped 层误判为 unlimited 并放行无限请求。改为先计算 `has_finite_scoped`（scoped_layers 中任一 total>0），短路条件追加 `and not has_finite_scoped`；threshold_ratio 与 _scoped_layers 提前以支撑判断。
- 跨租户/已删除文档读取收窄（chat-api context_space/adapters/resource.py）：_load_doc 查询增加 `deleted_at: None`，避免读取已被逻辑删除的文档分片。
- 解析回调竞态（Must-1，admin-api knowledge_documents.py）：document_parse_callback 在写 chunks 前用 update_one 原子认领（`_id`+`parse_job_id`+`deleted_at:None`，$set status=running），matched_count==0 立即返回 success；终态 settled 更新同样带 deleted_at:None，若 matched_count==0（回调期间被并发删除）则清理刚插入的 chunks 并跳过 index 更新，防止已删除文档被复活。
- 新增测试：chat-api / admin-api 各加 `test_zero_org_user_total_with_finite_team_is_limited`（有限 team 层不应判 unlimited）；admin-api 新增 `test_knowledge_parse_callback_race.py`（并发 DELETE 时 chunks 不写入）。

## 验证
- chat-api 全量 pytest：exit 0（100%，含 16 skipped 基线）。
- admin-api 全量 pytest：exit 0（100%）。
- check_python_static.py：chat-api passed（silent-except 61/64）、admin-api passed（24/24）。
- check_fail_open_patterns.py / check_default_tenant_literals.py / check_uuid_hex_usage.py：均 OK。
- 新增并发竞态测试单独运行：1 passed。
- 未升级项（留待后续轮次）：chat_file_previews 本地文件缺失未捕获 500（Should）、projects upsert 并发 E11000（Should，架构级）、admin parse 回调客户端可直写 status（Should）均属低风险/架构级，控制本轮范围未纳入。
