# recon-skills 安全加固复测报告（2026-12-14）

- 复测时间：2026-12-14 11:23:41 CST
- 基线提交：`1593cb37`
- 复测对象：`docs/security/RECON_SKILLS_ASSESSMENT_2026-12-14.md` 中的 10 条发现及其加固实现
- 复测口径：`uphiago/recon-skills` 的“证据优先、先验证 sink 可达性再定级、负面对照、最少副作用”原则
- 范围：`services/*`、`apps/admin-web`、`apps/user-web`、`.github/workflows`、`docker-compose.yml`、Git 历史中的 `.env`
- 约束：未提交、未推送、未删除文件、未改写历史、未轮换凭据；`.specify/memory/session-log/2026-12-13.md` 的其他会话在途改动未触碰

## 复测口径与限制

1. 直接抓取 `github.com/uphiago/recon-skills` 与 `raw.githubusercontent.com` 被工具链拦截，错误均为 `Blocked internal address ... 127.0.0.1`；本轮改用 `web_search` 获取 README、SOUL 与相关 SKILL.md 摘要。微信原文仍返回环境验证页，未作为依据。因此本报告复核的是可检索到的检查口径，而非逐字逐条的完整技能包内容。
2. XSS 不以“出现 `v-html`/`innerHTML`”直接定罪：必须确认不可信数据能到达可渲染 sink。只读 debug、清空节点、DOMPurify 之后的输出均单独复核。
3. 未做完整动态利用测试；SSRF、XSS 结论来自 sink 可达性、源码级回归断言、单元测试与构建验证。
4. 所有历史凭据相关信息均脱敏，仅记录提交号、blob SHA、路径与状态。

## 结论摘要

| 编号 | 原发现 | 复测状态 | 结论 |
| --- | --- | --- | --- |
| SEC-20261214-01 | 历史完整 `.env` 泄露 | 部分加固 | 本地新增历史扫描门禁；远端历史仍可达，需用户确认历史清除与凭据轮换 |
| SEC-20261214-02 | SSO ticket 与 admin token 类型混淆 | 已修复 | claims、密钥、换票、MFA token 均完成隔离并通过测试 |
| SEC-20261214-03 | admin-web Markdown XSS | 已修复 | 先转义再生成标签，末端 DOMPurify；构建通过 |
| SEC-20261214-04 | user-web 二阶段 DOM XSS | 已修复（含本轮新残留） | 独立渲染器与本轮发现的 `ChatWindow.vue` 内联 fallback 均已改为 DOM API |
| SEC-20261214-05 | 已认证外部工具 SSRF | 已修复 | 统一出站策略、DNS 钉住、逐跳复检、响应体上限、跨源剥离凭证 |
| SEC-20261214-06 | A2A 跨租户元数据 | 已修复 | tenant 只取身份，query 不再参与授权或卡片构造 |
| SEC-20261214-07 | `/admin/log-level` 无认证 | 已修复 | 平台管理员双层守卫，生产禁止切 DEBUG |
| SEC-20261214-08 | CI PR body shell 注入 | 已修复 | PR 字段经 `env` 传入，YAML 检查 `bad_run_interpolations=0` |
| SEC-20261214-09 | 容器边界过宽 | 本地已修复 | PanWeiDB 去 privileged 改最小 capabilities；socket 可配置，生产代理仍需部署验证 |
| SEC-20261214-10 | 本地 env 权限 | 已修复 | 两个本地 env 文件均 `mode=600`，CI 缺失时跳过 |

复测中新发现 1 条同源残留（已在本轮修复）：`ChatWindow.vue` 中内联复制的 Mermaid/图表 fallback 仍把解码后的 `data-raw`/`data-chart` 拼入 `innerHTML`。修复后源码级回归断言已加入 XSS 单测。

## 逐条复测结果

### SEC-20261214-01 历史密钥泄露防护

- 现有门禁：`scripts/check_git_history_secrets.py` 扫描 `git rev-list --objects --all` 中路径精确为 `.env` 的 blob；基线内告警、新 blob 阻断。
- 本轮结果：`history_exit=0`，`Git history secret scan: known=3 new=0`；三个已知 blob SHA 与基线一致，未新增泄露。
- 当前工作树：`check_secrets_exit=0`，`✓ 未发现疑似密钥`。该脚本只覆盖当前工作树，不能替代历史扫描。
- 残留风险：`3d728ee2` 仍被多个远端分支包含，包括 `bonc/main`、`cnb/main`、`mogo/main` 等；历史不可视为清除。历史 rewrite、远端强推和凭据轮换属于不可逆/影响面大操作，本轮不执行。

### SEC-20261214-02 SSO / Token 类型隔离

- 新增 `typ`/`iss`/`aud`：`chat-api/app/core/token_claims.py`、`admin-api/app/core/token_claims.py`。
- `admin_sso` 票据不再预激活 `admin_sessions`；`portal_sso` 票据强制校验 claims；admin access token 与 refresh token 解码路径拆分；MFA pending token 独立解码且不能当 access token。
- 生产环境要求独立 portal SSO 密钥，校验发生在 secret-file 回退之后，避免空值比较绕过。
- SSO 换票使用 `$setOnInsert` + `exchanged != True` 条件更新，`matched_count` 保证并发下只有一个请求领取票据。
- 回归：`chat_exit=0`（81 passed）、`admin_exit=0`（79 passed），覆盖 portal SSO、配置隔离、token 生命周期、MFA claims 与 SSO exchange。

### SEC-20261214-03 admin-web Markdown XSS

- `apps/admin-web/src/views/analytics/AnalyticsPage.vue` 的 `renderMarkdown()` 已改为：暂存代码块 → 转义原始文本 → 生成 Markdown 标签 → 还原代码块 → `DOMPurify.sanitize()`。
- 复测确认固定 `v-html` 来源为净化结果；`npm run build` 在加固阶段已通过，本轮未改该文件。
- 结论：原“无净化直接 `v-html`”路径已关闭。

### SEC-20261214-04 user-web 二阶段 DOM XSS

- 已修复的两处：`apps/user-web/src/components/chat/chartRendering.ts` fallback 表格、`apps/user-web/src/components/chat/mermaidRendering.ts` fallback preview 均改走 DOM API + `textContent` + `replaceChildren`。
- 本轮新发现：`apps/user-web/src/components/ChatWindow.vue` 内联复制的两段 fallback 仍存在动态 `innerHTML`。`assistantMarkdown.ts` 的 DOMPurify 白名单保留 `data-raw`/`data-chart`，这些属性经 `decodeURIComponent` 后进入 `innerHTML`，构成可渲染 sink，按 recon-skills 口径确认是真实残留。
- 本轮修复：
  - `ChatWindow.vue:1598-1599`：Mermaid preview 改为 `pre.textContent = preview` + `block.replaceChildren(error, pre)`。
  - `ChatWindow.vue:1905-1921`：图表 fallback 表格改为逐单元格 `textContent = String(...)` + `container.replaceChildren(table)`。
- 回归：`apps/user-web/tests/render-xss.test.ts:57-77` 新增源码级断言，读取 `ChatWindow.vue` 并确认两段函数体不再含 `innerHTML =` 或 `rowsHtml`，且包含 DOM API 重建路径。
- 全量扫描：`apps/user-web/src` 中 `.innerHTML\s*=` 命中 0 处；仅剩 `innerHTML = ''` 清空节点。`v-html` 命中的助手 Markdown 来源为 `renderAssistantMarkdown()` 的 DOMPurify 输出。
- 结果：`npm run test:render-xss` 从 pass 2 增至 pass 3 / fail 0；`npm run typecheck` 退出码 0；`npm run build` 退出码 0。

### SEC-20261214-05 出站 SSRF

- 统一策略 `services/chat-api/app/services/outbound_url_policy.py`：只允许 `http`/`https`、拒绝 userinfo 与元数据地址、一次性 DNS 解析并钉住 IP、逐跳复检重定向、限制响应体大小、跨源重定向剥离凭证。
- 生产档位由 `APP_ENV` 显式注入；`MOGO_ALLOW_PRIVATE_OUTBOUND` 仅非生产生效。
- `external_tools.py` 与 `mcp_streamable_http.py` 均改走该策略；目标测试 81 passed，覆盖 DNS 钉住、Host/SNI 保留与跨源凭证剥离。
- 范围说明：仓库中还有其他 HTTP 客户端（如执行隔离、文档/图片工具、LLM provider），本轮只确认原 SEC-05 路径与既有 `ssrf_guard` 覆盖，未逐一动态验证。

### SEC-20261214-06 A2A 租户过滤

- `services/chat-api/app/api/endpoints/a2a.py` 不再从 query 读取 `tenant_id`；改为从认证 principal 解析身份租户。
- 资产查询使用 `add_tenant_scope({"a2a_exposed": True}, caller_tenant_id)`，AgentCard 也使用身份租户。
- `tests/a2a/test_a2a.py` 更新假库匹配 `$and`/`$or`/`$exists`，新增身份租户隔离用例；随 81 passed 一并通过。

### SEC-20261214-07 日志级别端点鉴权

- `services/admin-api/app/main.py` 的 `POST /admin/log-level` 增加 `get_current_platform_admin` 依赖，并在端点内二次校验平台租户。
- 生产档位下 `level == "DEBUG"` 返回 `403 debug logging is disabled in production`。
- `tests/observability/test_log_level.py` 覆盖无认证、非平台管理员、生产 DEBUG；随 79 passed 一并通过。

### SEC-20261214-08 CI 注入

- `.github/workflows/iac-gate.yml` 将 `BASE_SHA`、`HEAD_SHA`、`PR_BODY`、`PR_NUMBER` 通过 `env` 传入，shell 只引用环境变量。
- 本轮 YAML 解析 9 个 workflow 全通过，扫描所有 step 的 `run:` 字段，`bad_run_interpolations=0`。
- `quality-gate.yml` supply-chain-gate 的 checkout 增加 `fetch-depth: 0`，历史扫描在 CI 可见完整历史。

### SEC-20261214-09 容器边界

- `docker-compose.yml` 中 PanWeiDB 移除 `privileged: true`，改为 `cap_drop: ALL` + 最小 `cap_add`（含实测必需的 `SYS_RESOURCE`）与 `no-new-privileges:true`。
- deployment-observer / sandbox-manager 的 Docker socket 挂载改为 `${MOGO_DOCKER_SOCKET:-/var/run/docker.sock}`，可指向受限代理。
- `docker compose --profile panweidb --profile sandbox config --format json` 退出码 0；PanWeiDB capability smoke 此前实测 `panweidb_capcheck=ok`。
- 残留：生产侧实际启用 docker-socket-proxy 并重启容器做端到端验证，未在本次本地复测完成。

### SEC-20261214-10 本地 env 权限

- `scripts/check_local_env_permissions.sh` 检查 `.env` 与 `deploy/production/remote.env` 的 group/other bits，CI 缺文件时跳过。
- 本轮结果：`env_perm_exit=0`，两个文件均 `mode=600`。

## 本轮验证证据汇总

| 检查 | 结果 |
| --- | --- |
| `apps/user-web` `npm run test:render-xss` | exit 0，`pass 3 / fail 0` |
| `apps/user-web` `npm run typecheck` | exit 0 |
| `apps/user-web` `npm run build` | exit 0（仅有既有 chunk/empty-chunk 警告） |
| chat-api 目标 pytest | `chat_exit=0`，`81 passed, 1 warning` |
| admin-api 目标 pytest | `admin_exit=0`，`79 passed, 41 warnings` |
| `python3 -m py_compile`（5 个关键 Python 文件） | `py_compile_exit=0` |
| YAML 解析与 PR 插值扫描 | `yaml_files=9 yaml=ok`，`bad_run_interpolations=0` |
| `docker compose --profile panweidb --profile sandbox config --format json` | `compose_exit=0` |
| `git diff --check` | `git_diff_check_exit=0` |
| `bash scripts/check-secrets.sh --all` | `check_secrets_exit=0` |
| `python3 scripts/check_git_history_secrets.py` | `history_exit=0`，`known=3 new=0` |
| `bash scripts/check_local_env_permissions.sh` | `env_perm_exit=0`，两文件 `mode=600` |
| `git branch -r --contains 3d728ee2` | 仍命中 `bonc/main`、`cnb/main`、`mogo/main` 等远端分支 |
| `apps/user-web/src` `\.innerHTML\s*=` 扫描 | 0 处 |

## 仍需用户明确确认

1. Git 历史清除（如 `git filter-repo`）与协调所有克隆/远端强推。
2. 轮换历史中出现且仍可能有效的凭据、Token 与 API Key。
3. 生产侧启用受限 docker-socket-proxy，并重启相关容器做端到端验证。

## 本轮变更边界

- 新增本文件；更新 `.specify/memory/session-log/2026-12-14.md`。
- 修复 `apps/user-web/src/components/ChatWindow.vue` 的两处内联 fallback。
- 增强 `apps/user-web/tests/render-xss.test.ts` 的源码级回归断言。
- 未提交、未推送、未删除文件、未改写历史、未轮换凭据。
