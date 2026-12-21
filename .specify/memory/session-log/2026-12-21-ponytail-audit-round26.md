# 2026-12-21 第26轮代码库审计与修复

- 幂等键: ponytail-audit-round26-2026-12-21
- 日期: 2026-12-21

## 范围

用户要求审计整个代码库、修复问题并提交推送，多跑几轮。本轮 8 个只读审计子代理覆盖 chat-api 核心安全/dsh_runtime/LLM 计费、admin-api 认证与租户生命周期、document-parser/sandbox-manager、user-web/admin-web 前端、deploy 基础设施与 services/common 共享源；只修复确定性高、可复现、回归面小的问题，不重复前 25 轮已修类别。

## 改动

- admin-api 认证：`auth.py::_profile_from_user` 回传 `groupCode`；mfa_verify/exchange_sso_token 补账号状态、租户状态与强制改密校验；reset_with_recovery 先校验 expires_at/purpose 再原子消费；teens.py 弱密码 `public_message` 去括号；setup.py 的 `_request_public_base` 去客户端转发头反射。
- admin-api 租户生命周期：`tenant_lifecycle.archive_tenant` 改为带 `status in [active,disabled]` 与 `purge_lock != active` 条件的 CAS 更新，`matched_count == 0` 返回 409；`tests/test_tenant_lifecycle.py` 的 `_matches` 支持 `$in`，新增并发归档 CAS 用例。
- chat-api 共享状态：`im_gateway/webhook.py` 新增 `SharedNonceCache`（Redis `SET NX EX` 跨副本防重放，降级进程内 `NonceCache`），`im_gateway/__init__.py` 导出；`api/endpoints/im_gateway.py` 在 `DSH_KERNEL_REDIS_URL` 已配置时使用共享缓存；新增内存降级与 Redis NX 单测。
- chat-api LLM 计费：`instrumented_client.py` 取消/失败以 `BaseException` 记录 `cancelled`、稳定 `llm_request_id` 且不透传 provider；`providers/default_openai.py` 与 `azure_openai.py` 在取消/异常时也写 invocation meta；`model_gateway/service.py` 让空流重试共享同一 `llm_request_id`；`token_usage/dispatcher.py` 删除死代码 `_billing_claim`，结算失败入 DLQ，对账时对 `billing_status == pending` 的记录补结算并置 `settled`，DLQ 写全量快照。
- document-parser：三服务终态改为先 `mark_job_succeeded` 再失败仅记日志的回调；三路由入队失败补发失败回调。
- services/common：`resilience_middleware.py` 仅在 `decision.allowed` 时 finally 释放并发槽；`cache_manager.py`（及同步副本）Redis 命中读 `"v"` 字段；`batch_prefetch.py` 支持 `BULK_UPSERT`；sync_common 38 组一致。
- 前端：admin-web 路由守卫执行 `systemOperatorOnly`（要求 `groupCode === system_admin`，后端 `/auth/me` 已回传 `groupCode`）；`TrafficAllocationsPage.reload` 捕获错误并提示；user-web `App.vue` 租户切换中 `loadSessions` 失败不产生未处理 rejection；`KnowledgeDetail.loadGrants` 失败提示（新增 `knowledge.load_grants_failed` 中英文案）；`main.ts` 的 Research/Plaza 动态 import 失败显示可刷新兜底页。
- sandbox-manager：`skill_environments.ready_image` 对并发完成/被淘汰导致 `pending` 无键的情况改为回查镜像或抛 `DependencyPreparationError`，不再 KeyError 500。
- 测试：新增/扩展 `tests/llm/test_token_usage_submission.py`、`tests/dsh_runtime/test_model_gateway_empty_stream.py`、`tests/im_gateway/test_im_gateway.py`、`services/admin-api/tests/test_tenant_lifecycle.py`、`tests/test_token_usage_dlq.py`。

## 验证

- chat-api pytest：`tests/test_token_usage_dlq.py` 12 passed；`tests/llm` 4 passed；`tests/llm` + `tests/dsh_runtime` 全量 0 failed（部分 skip）；`tests/runtime/test_azure_openai_json_mode_input.py` + `tests/dsh_runtime/test_model_gateway_tool_call_id.py` 6 passed；`tests/im_gateway` + `tests/test_round22_security_fixes.py` 全通过。
- admin-api pytest：`tests/test_tenant_lifecycle.py` + `tests/test_tenant_purge.py` 全通过；`tests/test_admin_session_tenant_id.py` 2 passed；`tests/contract/test_admin_api.py` 7 passed。
- document-parser pytest：`tests` 全通过（部分 skip）。
- sandbox-manager：`tests/test_skill_environments.py` 12 passed。
- `python3 scripts/check_common_sync.py`：38 groups OK。
- 前端：`vue-tsc --noEmit` 两应用 0 error；`eslint` 修改文件 0 error（仅既有 warning）。

## 未做

- 未触碰其他会话在途改动（`.specify/memory/session-log` 旧文件、`deploy` 两脚本等）。
- 第27、28轮在后续提交中继续。
