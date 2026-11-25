# 工具测试 409 审批链断裂：诊断与修复（2026-11-25）

> 触发：管理端「工具测试」按钮 `POST /admin-api/api/v1/tools/{id}/test` 返回 409，浏览器控制台持续打印堆栈。
> 结论：**409 本身是预期门禁行为**；但排查中发现**两个真实缺陷**，导致用户既看不到拒绝原因、也无法发起审批，工具测试链路事实上走不通。二者均已修复、提交、推送并上生产。
> 关联提交：`ca20ebb3`（admin-web 前端）、`4267916c`（admin-api 后端）。

## 一、现象与用户观测

浏览器控制台（多次）：

```
POST http://localhost:3000/admin-api/api/v1/tools/799d7adfa391415ebf74fba243528c65/test 409 (Conflict)
  at vendor-http-058efe08.js  → tools-f082c48d.js → ToolEditPage-9b330ecf.js
```

生产日志一一对应：

```
POST /api/v1/tools/46a0f96d.../test → 409     （该工具现为 404，已删/不在租户）
POST /api/v1/tools/799d7adf.../test → 409 ×2
```

用真实 admin 账号（`1qaz2wsx#EDC`）直调确认 409 响应（修复前）：

```json
{"detail": {"layer": "approval", "reason": "矩阵 L3xR2=require_approval，已挂起等待审批"}}
```

## 二、诊断链（409 是预期，缺陷在"拒绝之后"）

### 2.1 409 的来源：001 六层门禁

`admin-api` 的 `POST /api/v1/tools/{id}/test`（`app/api/routes/tools.py:349`）在调用下游前先过 feature 001 六层门禁（`_enforce_gate`）。审批层（`app/governance/layers/approval.py:352-415`）按自主级别 × 风险等级矩阵判定：

- 本次 admin 账号 `autonomy=L3`、工具 `risk=R2` → 单元格 `L3xR2=require_approval`
- approval layer 签发一次性票据并挂起，返回：

```python
GateVerdict(
    decision=REQUIRE_APPROVAL, layer="approval",
    reason="矩阵 L3xR2=require_approval，已挂起等待审批",
    detail={"action_id": ..., "token": ticket.token, "ticket_id": ..., "cell": "L3:R2"},   # 扁平结构
)
```

- `_enforce_gate` 把非 ALLOW 的 verdict 映射为 HTTP 异常：identity/RBAC→403、approval pending→409、quota→429。**所以 409 是设计内行为，不是 bug**。
- 浏览器控制台的 "Failed to load resource: 409" 是浏览器对非 2xx 的默认打印；页面 `runDebug()` 有 try/catch，不会崩。

### 2.2 缺陷一（前端）：错误详情是对象，被读成 `[object Object]`

- 位置：`apps/admin-web/src/views/tools/ToolEditPage.vue` 的 `readErrorDetail`（L1498）。
- 原实现：`return String(detail || message || '')`，其中 `detail = response.data.detail`。
- 409 的 `detail` 是**对象** `{layer, reason, ...}`，`String(object)` → `"[object Object]"`。
- 后果：用户弹窗显示 `[object Object]`，看不到"已挂起等待审批"这一可执行原因。
- 对照：同项目 `SkillPublishDialog.vue` 已有正确范式 `detail?.reason || detail`。

### 2.3 缺陷二（后端）：审批凭据在响应组装时丢失

- 位置：`services/admin-api/app/api/routes/tools.py` 的 `_enforce_gate`（L415-425）。
- 原实现：

```python
approval_info = verdict.detail.get("approval") if isinstance(verdict.detail.get("approval"), dict) else None
if verdict.layer == "approval" and approval_info:
    if approval_info.get("token"):
        detail["approval_token"] = approval_info["token"]
```

- 根因：approval layer 返回的是**扁平 detail**（`{action_id, token, ticket_id, cell}`），而这里读的是 `verdict.detail["approval"]`（嵌套结构）。`Gatekeeper.evaluate`（`app/governance/gatekeeper.py:130-160`）原样返回 layer verdict，**从不产生** `detail["approval"]` 这一嵌套层。
- 后果：409 响应**丢失 `approval_token` / `ticket_id`**。请求方拿到拒绝却拿不到凭据，无法发起审批 → 工具测试**永远无法完成**。这是整条审批链断裂的真正卡点。
- 对照：`app/api/routes/gatekeeper_internal.py:175` 用的是正确范式 `detail = dict(verdict.detail or {})`，直接展开扁平 detail。属 tools 端点独有的接线错误。

## 三、修复

| # | 提交 | 文件 | 改动 |
|---|---|---|---|
| 1 | `ca20ebb3` | `apps/admin-web/src/views/tools/ToolEditPage.vue` | `readErrorDetail` 在 detail 为对象时优先取 `detail.reason`，其次字符串 detail，最后 axios message（L1498-1511）。与 `SkillPublishDialog` 同口径 |
| 2 | `4267916c` | `services/admin-api/app/api/routes/tools.py` | `_enforce_gate` 改为展开扁平 `verdict.detail`，兼容嵌套 `approval` 对象，映射 `token→approval_token`、`action_id→approval_action_id`，并补 `ticket_id→approval_ticket_id`（L415-431） |

修复后 409 响应结构（实测）：

```json
{"detail": {
  "layer": "approval",
  "reason": "矩阵 L3xR2=require_approval，已挂起等待审批",
  "approval_token": "<32位一次性票据>",
  "approval_action_id": "gate-b0cac4111ad4",
  "approval_ticket_id": "01a2119e67de08442339544e8a03bdf2"
}}
```

## 四、验证

### 静态

- 前端：eslint 改动文件 **0 error**（268 warnings 均为既有）；`vue-tsc` ToolEditPage 相关 **0 新增错误**（全仓 48 错在未改文件）。
- 后端：admin-api `tool/gate/approval` 相关单测 **rc=0**（用全新 `--basetemp` 规避宿主 `pytest-of-unknown` EEXIST 环境噪声）。
- pre-commit 治理门禁（fail-open / uuid 主键）通过。

### 生产实测（dory / gateway :3000，真实 admin 账号）

1. 重建后再次调用同一端点，409 detail 含全部 5 个字段，`approval_token` 长度 32、ticket_id/action_id 齐全。
2. 前端刷新后错误区显示中文原因「矩阵 L3xR2=require_approval，已挂起等待审批」，不再是 `[object Object]`。
3. 回归门禁：drift-check **0 漂移**（55 项 / 12 服务）、baseline-check **63/0**、gateway 探针全 200、12 业务容器 healthy。

### 两端登录回归（同一账号体系）

- admin：`POST /admin-api/api/v1/auth/login` 200，`/auth/me`、`/tools`、`/settings/menus` 均 200。
- zhujunfeng：`POST /api/v1/auth/login` 200（`canAccessAdmin=false`），`/auth/me`、`/organizations/me`、`/models/available`、`/sessions` 均 200。

## 五、部署记录

| 步骤 | 结果 |
|---|---|
| `git push cnb main` / `git push bonc main` | 两个提交均已推送，cnb/bonc/local 三端一致 |
| `./mogo build admin-web` | `localhost:5000/admin-web:ca20ebb3`（tag=HEAD 可追溯） |
| `.env` `MOGO_ADMIN_WEB_IMAGE` | `8e993435` → `ca20ebb3`（备份 `.env.bak-r7-adminweb`） |
| `docker compose up -d --force-recreate --no-deps admin-web` | healthy，探针 200 |
| `./mogo build admin-api` | `localhost:5000/admin-api:4267916c` |
| `.env` `MOGO_ADMIN_API_IMAGE` | `8e993435` → `4267916c`（备份 `.env.bak-r7-adminapi`） |
| `docker compose up -d --force-recreate --no-deps admin-api` | healthy，409 凭据实测齐全 |

> `.env` 为 denylist、不入库：其它机器部署需自行对齐 tag。

## 六、端点口径（复用备忘）

- 管理端登录：`POST /admin-api/api/v1/auth/login`，body `{username, password, tenantId?}`，响应为**无 code 包裹**的 `{token, profile, refreshToken, ...}`。
- 用户端登录：`POST /api/v1/auth/login`，响应为 `ApiResponse` 信封 `{code:0, data:{token, profile, ...}}`，token 需从 `data` 取。
- 会话列表 `GET /api/v1/sessions` 必填 query `userId`（alias），`tenantId` 可选，`paged/limit/offset` 可选；缺 `userId` → 422（非缺陷）。
- 模型可用列表 `GET /api/v1/models/available`；组织信息 `GET /api/v1/organizations/me`（路径猜错会得到 404，非缺陷）。

## 七、遗留项（本次未越界改动）

1. **前端尚未接"发起审批"动作**：`ToolEditPage` 现在只展示中文原因，虽然 409 已带 `approval_token`/`ticket_id`，但页面没有用这些凭据发起审批的按钮/接线。若要"从测试页一键走审批"，需追加前端交互（另案）。
2. **审批中心可见性待确认**：管理端审批中心在 `/approvals-center`，但那是 063 的 portal 申领审批视图；工具审批票据（`approval_tickets` / kernel 票据）是否进入该视图未验证。
3. **宿主 pytest 临时目录冲突**：`pytest-of-unknown/root` EEXIST（WorkBuddy 沙箱 shim），用 `--basetemp` 规避，非项目缺陷。
4. **`46a0f96d7db0439a8b925c6fb89dff08`** 工具现为 404（已删/不在当前租户），其历史 409 记录不代表当前状态。

---
*幂等键：`2026-11-25-tool-409-approval-chain-fix`。会话日志：`.specify/memory/session-log/2026-11-25.md`。*
