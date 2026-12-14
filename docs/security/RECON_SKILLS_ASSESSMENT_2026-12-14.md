# mogo 安全检测报告（recon-skills 映射）

- 日期：2026-12-14
- 基线提交：`1593cb37`
- 依据：`https://github.com/uphiago/recon-skills`（侦察与渗透测试技能包）中与本仓库技术栈相关的检查项：源码/历史凭据、JWT 与会话、认证绕过、IDOR、SSRF、XSS、LLM/MCP、CI/CD、容器边界。
- 微信原文 `https://mp.weixin.qq.com/s/esFeYlQNyZLzqBxyYthHSw` 返回环境验证页，未能取得正文；本轮不把未能读取的内容当作依据。
- 范围：`services/*`、`apps/*`、`.github/workflows`、`docker-compose.yml`、Git 历史中的 `.env`。检测阶段为只读审查与低风险验证；收到“加固 10 条”请求后已实施本地修复与回归，未推送远端、未执行破坏性操作。
- 方法：静态代码审计 + 项目脚本 + 不回显凭据的历史比对 + 一个不改变状态的本地 HTTP 探测；候选问题按“来源/入口/输入/绕过/影响/证据/是否独立问题”复核，剔除仅靠模式命中的误报。

## 结论摘要

| 级别 | 数量 | 总体判断 |
| --- | ---: | --- |
| 高危 | 5 | 历史凭据泄露、认证票据类型混淆、两处 XSS、已认证 SSRF |
| 中危 | 4 | 跨租户元数据、无认证日志级别端点、CI 脚本注入、容器边界过宽 |
| 低危/加固 | 1 | 本地明文部署环境文件 |
| 已剔除误报 | 4 | 见“误报与降级” |

当前工作树密钥扫描通过（退出码 0，仅一条 `pnpm-lock.yaml` 低置信提示）。但 Git 历史中完整 `.env` 仍被多个远端分支包含，必须按“已泄露”处理。

## 高危发现

### SEC-20261214-01 历史完整 `.env` 泄露且仍在多个远端分支可达

- 证据：完整 `.env` 于 `3d728ee2` 提交，`3af542f8` 仅停止跟踪，未清除历史。`git branch -r --contains 3d728ee2` 命中 `bonc/main`、`cnb/main`、`origin/main`。
- 泄露面：`PANWEIDB_PASSWORD`、`ASKAI_ADMIN_JWT_SECRET`、`ADMIN_BACKEND_SERVICE_TOKEN`、`END_USER_AUTH_SECRET`、DSH 与模型 API 凭据等配置文件键名；本报告不记录值。
- 当前状态：本地现用 `PANWEIDB_PASSWORD` 与历史值不同；`ASKAI_ADMIN_JWT_SECRET` 已不在当前 `.env`；其余曾在历史中出现的密钥仍应按已泄露处理。
- 影响：任何能读取仓库历史的人可尝试认证、伪造会话或访问外部服务。清除历史前，不能把“当前值不同”当作风险结束。
- 修复：
  1. 轮换历史中出现且仍在使用的一切凭据、Token 和 API Key。
  2. 用 `git filter-repo` 等工具清除历史并协调所有克隆与远端；若不能清除，则在安全公告中明确该仓库历史不可信。
  3. CI 增加针对 `git rev-list --objects --all` 的历史扫描，现有 `--all` 只扫当前工作树。

### SEC-20261214-02 门户 SSO 票据与 admin access token 类型混淆

- 签发侧：
  - `services/chat-api/app/core/config.py:196-210`：未配置 `PORTAL_SSO_SECRET` 时复用 `END_USER_AUTH_SECRET`，而生产运行时该值又与 admin JWT 密钥同源于 runtime secrets。
  - `services/chat-api/app/api/endpoints/auth.py:827-847`：SSO 票据仅含 `sub` 与 `exp`，无 `typ`/`iss`/`aud` 区分；签名算法为 HMAC-SHA256，结构与 admin token 一致。
  - `services/chat-api/app/core/portal_sso.py:72-79,115-121`：票据签发时即写入 `admin_sessions` 的 active 状态。
  - `services/chat-api/app/api/endpoints/auth.py:1123-1141`：票据有效期 60 秒。
- 校验侧：
  - `services/admin-api/app/core/security.py:61-67`：只验签与 `exp`。
  - `services/admin-api/app/api/deps.py:21-35`：只要 `session_id` 对应 active session 即放行。
  - `services/admin-api/app/api/routes/auth.py:482-507`：登录响应返回同形 token。
- 影响：任何获得 60 秒 SSO 票据的人可把它当作 admin access token 使用；只要对应 session 仍 active，实际可用窗口由会话生命周期决定，而不是票据的 60 秒换票窗口。缺少 token 类型隔离属于认证边界缺陷。
- 修复：为 SSO ticket 与 access token 增加显式 `typ`/`aud`/`iss` 并强制校验；SSO 票据不应预先激活 admin session，应在专用换票端点核验后签发新 token；两类密钥物理分离。

### SEC-20261214-03 admin-web 分析页 Markdown 未净化直接 `v-html`

- 证据：`apps/admin-web/src/views/analytics/AnalyticsPage.vue:184-188` 使用 `v-html="renderMarkdown(msg.content)"`；`apps/admin-web/src/views/analytics/AnalyticsPage.vue:407-438` 中 `renderMarkdown` 从 `let html = text` 开始，纯字符串拼接，无转义或 DOMPurify。
- 影响：如果 `msg.content` 含攻击者可控内容（模型输出、被注入的文档/工具结果或后端文本），可通过 HTML 事件属性在管理员浏览器执行脚本，窃取管理端 token 或调用管理员权限 API。管理端 token 存于 localStorage，会放大后果。
- 修复：在 `v-html` 前使用与 user-web 相同的 DOMPurify 白名单； Markdown 渲染器应先转义原始文本再生成标签；禁止在白名单中放开 `on*` 事件属性与 `javascript:` URL。

### SEC-20261214-04 user-web DOMPurify 之后的二次 `innerHTML` 绕过

- 入口：`apps/user-web/src/utils/assistantMarkdown.ts:118-122` 最终 DOMPurify 白名单显式保留 `data-raw`、`data-chart` 与 `canvas`。
- 绕过 1：`apps/user-web/src/components/chat/mermaidRendering.ts:47-50` 在渲染失败时 `decodeURIComponent(block.dataset.raw)`，随后把未转义的 `preview` 写入 `block.innerHTML`。
- 绕过 2：`apps/user-web/src/components/chat/chartRendering.ts:246-270` 把 `data-chart` 解码后，将 `headers`/`rows` 未经转义拼入 `container.innerHTML`。
- 影响：DOMPurify 只净化第一轮 HTML；攻击载荷可放在允许保留的 data 属性中，在后续渲染阶段逃逸为可执行 HTML。用户端会话凭据因此可能被窃取。
- 修复：对 `data-raw`/`data-chart` 的解码结果再做 DOMPurify；表格单元格优先使用 `textContent`/DOM API 构建；不要在净化后再次用拼接字符串写 `innerHTML`。

### SEC-20261214-05 外部工具测试接口存在已认证 SSRF

- 认证边界：`services/chat-api/app/api/endpoints/external_tools.py:14` 的 router 级 `require_api_principal` 确实生效，因此不是未认证漏洞。
- 攻击面：
  - `services/chat-api/app/api/endpoints/external_tools.py:27-30,198-211`：`test-draft` 直接接受请求体中的完整 `tool` 定义并执行测试。
  - `services/chat-api/app/services/external_tools.py:226-234,1021-1028`：HTTP/MCP 执行路径从配置中取 `url`/`endpoint` 和 headers，并把解密后的凭证注入请求。
  - `services/chat-api/app/services/external_tools.py:410-415,670-687`：HTTP 路径 `follow_redirects=True`；MCP 路径同样由配置端点发起，未见 DNS/IP 白名单或私网/元数据地址拦截。
- 影响：已认证用户可让 chat-api 向内网服务或云元数据地址发起请求并读取响应，导致内网探测、凭据泄露或旁路访问。`test-draft` 比基于已存工具的 `test` 更危险，因为 URL 完全由请求体提供。
- 修复：仅允许保存后的、经资源授权的工具被测试；对目标做 DNS 解析与 IP 校验，拒绝私网/环回/链路本地/元数据地址；重定向后重新校验目标；限制超时、响应大小与出站端口；生产环境强制走受控 egress 代理。

## 中危发现

### SEC-20261214-06 A2A 能力卡片跨租户暴露

- `services/chat-api/app/api/endpoints/a2a.py:54-55` 从 query 读取 `tenant_id`，但 `:64-67` 查询 `a2a_exposed=True` 的工具时没有 `tenant_id` 过滤；`:67` 反而用 query 值构造卡片。
- 影响：不同租户之间已暴露能力元数据边界不清，可造成跨租户信息泄露或误导调用。未发现用户正文数据被该路径直接读取，故定为中危。
- 修复：从认证 principal 取 tenant_id，加入数据库过滤条件，禁止 query 覆盖；对跨租户访问返回 404。

### SEC-20261214-07 `/admin/log-level` 无认证可达（动态确认）

- `services/admin-api/app/main.py:210-226` 注册 `POST /admin/log-level`，无依赖鉴权，可把全局日志级别改为 `DEBUG`。
- 动态验证：本机网关 `POST /admin-api/admin/log-level` 发送非法级别返回 `400`（未发送合法值，未改变状态），证明端点在认证前可达。
- 影响：任意访问者可将日志切到 DEBUG，增加敏感数据进入日志和被噪声淹没的风险。
- 修复：加入平台管理员依赖；生产环境禁止运行时切到 DEBUG，或仅允许配置化启动参数。

### SEC-20261214-08 CI 工作流把 PR 正文插入 shell

- `.github/workflows/iac-gate.yml:55-61` 将 `${{ github.event.pull_request.body }}` 直接嵌入 `run:` 的 shell 字符串。
- `pull_request.base.sha`、`head.sha`、`number` 也为直接插值，但类型约束较强；风险集中在 `body`。
- 影响：PR 作者可通过正文注入 shell 命令，在 workflow 权限与 checkout 上下文中执行，可能影响 gate 结果或读取仓库内容。`GITHUB_TOKEN` 当前仅见 `contents: read` 与 `pull-requests: read`，因此未升级为高危。
- 修复：把 PR body 写入 `env`，在 shell 中以 `"$PR_BODY"` 引用；不要直接插值到 `run:`。

### SEC-20261214-09 容器边界过宽

- `docker-compose.yml:527`：PanWeiDB 容器 `privileged: true`。
- `docker-compose.yml:901-910`、`:926-963`：deployment-observer 与 sandbox-manager 挂载宿主机 Docker socket（可写），其中后者由 DinD 用途需要。
- 影响：Docker socket 实质等同于宿主机 root 权限；数据库容器的 privileged 模式也远超常规数据库运行所需。任一容器或调用链被攻破，都可能扩大为主机接管。这里是可信边界设计风险，本轮没有发现从外部到达这些能力的完整利用链。
- 修复：评估用 rootless Docker 或独立 dockerd 替代 socket 共享；对必须持有 socket 的服务限制 API 范围与网络访问；为数据库容器改为最小 capabilities，仅在确有/systemd 硬需求时保留 privileged 并留档理由。

## 低危/加固

### SEC-20261214-10 本地明文部署环境文件

- `deploy/production/remote.env` 已被 `.gitignore:478` 忽略且未被跟踪；目录扫描确认其存在。本轮未读取其值。
- 风险：明文凭据落在开发机，文件权限、备份和同步方式不受 Git 访问控制保护。
- 修复：确认权限为仅当前用户可读；优先改为密钥管理/运行时注入；不要复制到共享目录或聊天工具。

## 误报与降级

| 候选 | 结论 | 依据 |
| --- | --- | --- |
| 外部工具日志打印明文凭证 | 误报 | `services/chat-api/app/services/external_tools.py:363-374` 记录的是 `_serialize()` 结果；`:96-118` 中 `config` 经 `redact_credentials()`。已解密的 `runtime_tool` 没有被记录。 |
| `test-draft` 未认证 | 误报 | `services/chat-api/app/api/endpoints/external_tools.py:14` 的 router 级 `Depends(require_api_principal)` 覆盖该端点。 |
| `security-gate.yml` PR 标题/正文命令注入 | 误报 | 本分支不存在该文件；全仓 workflows 扫描只在 `iac-gate.yml` 发现不可信正文插值，已作为 SEC-20261214-08 记录。 |
| `deploy/production/remote.env` 已进 Git | 误报 | `git check-ignore -v` 与 `git ls-files` 均确认其未被跟踪；仅保留本地明文加固建议。 |

## 已验证存在的防护

- `bash scripts/check-secrets.sh --all` 退出码 0；唯一命中为 `pnpm-lock.yaml` 的低置信提示。
- 当前工作树中高置信凭据模式（AWS key、GitHub token、私钥、Slack token）仅出现在安全测试夹具或测试断言里。
- 历史泄露的 `PANWEIDB_PASSWORD` 已轮换，历史值未在当前 `.env` 中复用；`ASKAI_ADMIN_JWT_SECRET` 已不在当前 `.env`。
- `admin-api` 的 JWT 校验会检查 `exp` 与 active session，不是仅验签。
- user-web 主 Markdown 渲染链末端有 DOMPurify；问题在于后续二阶段渲染绕过，而不是完全没有净化。
- PanWeiDB 宿主端口默认绑 `127.0.0.1`（`docker-compose.yml:508-512`），未默认暴露到整个网段。
- sandbox 相关服务已有 `read_only: true`、`cap_drop: [ALL]`、`no-new-privileges:true`（`docker-compose.yml:896-898,930-932`）。

## 建议处置顺序

1. **立即**：轮换历史 `.env` 中所有仍有效的凭据；规划 Git 历史清除或正式声明历史泄露。
2. **立即**：给 SSO ticket 与 admin access token 增加类型隔离，并修复票据预先激活 session 的问题。
3. **立即**：修复 admin-web Markdown 与 user-web 二阶段 DOM XSS。
4. **尽快**：给外部工具测试增加目标地址白名单、私网拦截与重定向后复检。
5. **尽快**：给 `/admin/log-level` 加鉴权；给 A2A 加租户过滤；把 PR body 改为 env 传递。
6. **计划内**：收敛 Docker socket 与 PanWeiDB privileged 边界，保护本地部署环境文件。

> 说明：检测结论与风险定级保留原口径；加固实施与复测见下一节。历史清除、凭据轮换和远端写操作仍需用户明确确认。

## 加固实施与复测（2026-12-14）

### 10 条加固状态

| 编号 | 状态 | 加固要点 | 回归证据 |
| --- | --- | --- | --- |
| SEC-20261214-01 | 本地防护完成 | 新增历史 `.env` blob 扫描脚本与基线；存量泄露告警、新增泄露阻断；supply-chain-gate 拉全历史；新增本地 env 权限检查与 CI 步骤。 | `check_git_history_secrets.py` 退出码 0、`known=3 new=0`；无基线模拟 `new=3` 退出码 1；`check_local_env_permissions.sh` 退出码 0。历史清除与凭据轮换待用户确认。 |
| SEC-20261214-02 | 完成 | SSO ticket、admin access token、refresh token、MFA pending token 使用互不兼容的 `typ`/`iss`/`aud`；票据不再预激活 session；换票改为 `$setOnInsert` + 原子领取；生产强制 `PORTAL_SSO_SECRET` 独立配置，且 secret-file 回退先于隔离校验。 | `tests/test_security_sso_exchange.py`、`tests/test_token_lifecycle.py`、`tests/test_mfa_token_claims.py` 全过；admin-api 目标集 79 passed。 |
| SEC-20261214-03 | 完成 | `AnalyticsPage.vue` 先转义原始文本，再生成 Markdown 标签，末端 DOMPurify 净化；代码块先 stash 后还原。 | admin-web `npm run build` 成功。 |
| SEC-20261214-04 | 完成 | 图表 fallback 表格与 Mermaid fallback preview 改用 DOM API + `textContent` + `replaceChildren`，不再把解码后的 `data-raw`/`data-chart` 写回 `innerHTML`。 | `npm run test:render-xss`：pass 2 / fail 0；user-web `npm run build` 成功。 |
| SEC-20261214-05 | 完成 | 新增统一出站策略：仅 http/https、拒绝 userinfo、一次 DNS 解析并钉住 IP、逐跳复检重定向、元数据地址永拒、响应体 2 MiB 上限、跨源重定向剥离凭证。开发豁免仅非生产生效。 | `tests/services/test_outbound_url_policy.py` 等目标集全过；chat-api 目标集 81 passed。 |
| SEC-20261214-06 | 完成 | A2A AgentCard 与资产查询只使用认证身份的 tenant，移除 query `tenant_id`。 | `tests/a2a/test_a2a.py` 38 passed，含新增租户隔离用例。 |
| SEC-20261214-07 | 完成 | `POST /admin/log-level` 增加平台管理员依赖与端点内租户二次校验；生产环境禁止切到 DEBUG。 | `tests/observability/test_log_level.py` 覆盖无认证、非平台管理员、生产 DEBUG；admin 目标集全过。 |
| SEC-20261214-08 | 完成 | `iac-gate.yml` 把 PR body/sha/number 经 `env` 传入，shell 只引用环境变量；历史扫描 checkout 增加 `fetch-depth: 0`。 | YAML 解析通过；`run:` 中已无 `${{ github.event.pull_request... }}` 插值。 |
| SEC-20261214-09 | 完成本地加固 | PanWeiDB 去掉 `privileged`，改最小 capabilities（含实测必需的 `SYS_RESOURCE`）并 `cap_drop: ALL`、`no-new-privileges:true`；Docker socket 路径参数化为 `MOGO_DOCKER_SOCKET`。 | `docker compose --profile panweidb --profile sandbox config` 通过；此前实测 `panweidb_capcheck=ok`。未重启现有栈做端到端验证。 |
| SEC-20261214-10 | 完成 | 新增 `check_local_env_permissions.sh`，检查 `.env` 与 `deploy/production/remote.env` 的 group/other 权限位，并接入 CI。 | 实测两文件 mode=600；模拟 644 正确失败。 |

### code-reviewer 复核后的补充修复

- 生产档位显式注入 `APP_ENV`，避免生产误开私网出站豁免；PanWeiDB 增加 `cap_drop: ALL`。
- 生产 SSO 密钥隔离改由 `enforce_production_portal_sso_secret()` 在 secret-file 回退后执行；显式配置冲突仍由模型校验器拦截；secret-file 回退补齐 admin 密钥与独立门户密钥。
- 出站策略改为一次性 DNS 解析 + IP 钉住连接，保留原 Host/SNI；跨源重定向剥离 `authorization`、`proxy-authorization`、`cookie`、`x-api-key`、`api-key` 与请求体，禁用 client-level auth/cookies。
- 新增 DNS rebinding 与跨源凭证剥离测试；更新生产密钥测试断言以匹配“构造期/运行期”两层校验分工。
- supply-chain-gate checkout 增加 `fetch-depth: 0`，保证历史扫描能看到已删除 blob。
- 新增 MFA pending token 类型常量与 `decode_mfa_pending_token()`，与 access token 解码互不接受；`constant_time_bool()` 改走 `hmac.compare_digest`。
- SSO 换票使用 `$setOnInsert` + `matched_count` 原子领取，避免并发重放；测试假集合补齐 `$set`/`$setOnInsert`/`$ne` upsert 语义。
- 修复复核过程中引入的 `security.py` docstring 语法错误，以及新增测试里的假集合方法缩进错位；最终两套目标测试恢复全绿。

### 最终验证记录

- chat-api：`81 passed, 1 warning`。
- admin-api：`79 passed, 41 warnings`。
- 前端：admin-web build=ok；user-web build=ok；`test:render-xss` pass 2 / fail 0。
- 静态：`py_compile=ok`、`yaml=ok`、`git diff --check=ok`。
- 密钥与权限：`check-secrets --all` 退出码 0；历史扫描 `known=3 new=0` 退出码 0；本地 env 权限检查退出码 0。
- Compose：`docker compose --profile panweidb --profile sandbox config --format json` 通过；PanWeiDB capability smoke 此前实测通过。

### 仍需用户明确确认

1. Git 历史清除、远端强推与全部历史凭据轮换：属于不可逆/影响面大操作，本轮未执行。
2. 生产部署侧启用受限 docker-socket-proxy，并重启相关容器做端到端验证：本轮只完成本地配置与 compose 校验。
3. 未做完整动态利用测试；XSS/SSRF 结论主要来自回归测试与静态复核。
4. 本轮未提交、未推送；提交时只暂存本轮具体文件，其他会话在途改动保持原样。
