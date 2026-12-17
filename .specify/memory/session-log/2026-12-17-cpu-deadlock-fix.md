# 2026-12-17 Session Log — chat-api CPU 死循环修复

## 2026-12-17-CHAT-API-CPU-SPIN-FIX

- 幂等键: `chat-api-payload-limit-disconnect-spin-fix-2026-12-17`
- 目标: 定位并修复 user-web 发送任意对话消息后 chat-api 100% CPU 死循环、事件循环饿死的问题（用户 m02018）。
- 开轮基线: HEAD `59b09ff0`，`origin/main` 同；工作树已有他人未提交改动（三份 session-log、`.workbuddy-ai/memory/MEMORY.md`、`.rpi/`），本轮未触碰、未回滚、未提交。

### 根因（py-spy 实证）

- 容器内 `py-spy dump --pid 1 --native` 连续 5 次抓栈，主线程 (active+gil) 稳定卡在 `StreamingResponse.listen_for_disconnect` (starlette/responses.py:246) ← `PayloadLimitMiddleware.__call__.<locals>.cached_receive` (app/middleware/payload_limit.py:86)。
- `cached_receive()` 无条件立即返回 `{"type":"http.request",...}`，从不返回 `http.disconnect`；`listen_for_disconnect` 的 `while True: await receive()` 依赖 disconnect 才 break，退化为纯 CPU 忙循环。仅 SSE 对话流（StreamingResponse）触发；普通 JSON 响应不经过该循环。
- Starlette 官方 `middleware/base.py:33-58 wrapped_receive` 语义：缓存体消费后应阻塞等真实 disconnect，绝不无限重放 http.request。

### 本轮改动

- `services/chat-api/app/middleware/payload_limit.py`: `cached_receive` 增加 `body_sent` 标志——首次返回缓存 body，之后透传 `await receive()` 阻塞等真实客户端断开，非 disconnect 消息归一为 `http.disconnect`（防御）。
- `services/admin-api/app/middleware/payload_limit.py`: 同一缺陷一并修复（admin 当前无 SSE 未触发）。
- `services/chat-api/tests/test_round12_security_fixes.py`: 新增 `test_payload_limit_cached_receive_waits_for_disconnect` 回归测试。
- `services/admin-api/tests/test_payload_limit_t013.py`: 新增 `test_cached_receive_waits_for_disconnect` 回归测试。
- `.env`: `MOGO_CHAT_API_IMAGE` 指向 `localhost:5000/chat-api:59b09ff0-cpufix`，防止下次 `./mogo up` 回退到有缺陷镜像。

### 验证

- 本地 pytest：两个新增回归测试均通过（chat-api / admin-api）。
- 镜像构建：`localhost:5000/chat-api:59b09ff0-cpufix` 构建成功，镜像内源码确认含修复。
- 容器替换：`docker compose ... up -d --no-deps --force-recreate --pull never chat-api`，healthy，CPU 0.50%。
- 端到端（Playwright 登录 zhujunfeng + 发对话）：两轮发消息期间登录探针全程 200/429、页面正文正常渲染，无持续 100% CPU。
- 峰值抓栈：CPU 瞬时峰值 99% 时 py-spy dump 显示主线程 `idle` 于 `epoll_pwait → uv_run → asyncio.run_forever`（事件循环正常等 I/O），60 个采样点仅 1 个 >80%，证实死循环已消除（修复前为持续 100% 且栈卡在 listen_for_disconnect）。

### 状态

- 代码改动与本地镜像/容器已生效；**未提交、未推送**（用户本轮只要求定位并修复，未要求提交）。
- 需后续会话注意：`make env-sync-tag` 默认按 git HEAD 对齐（会忽略 `-cpufix` 后缀），若提交后重建镜像应统一 tag 并复查 `.env`。
