# 变更说明：审批中心可用性修复与体验优化

| 项目 | 内容 |
|------|------|
| 日期 | 2026-11-25 |
| 基线版本 | `83e6b023` |
| 影响服务 | `admin-api`、`admin-web` |
| 影响数据 | `mogo_dev.approval_tickets`（一次性数据修复） |
| 部署镜像 | `localhost:5000/admin-api:83e6b023`、`localhost:5000/admin-web:83e6b023` |
| 变更性质 | Bug 修复 + 体验优化（无 API 契约破坏性变更，详见第四节） |

---

## 一、背景

起点是一个用户可见现象：**审批中心只能「查看」，无法「批准 / 拒绝」**。

顺着这条线索排查，实际暴露的是四个相互独立、层层掩盖的缺陷：后端方法签名不一致、时区比较崩溃、前端图标名未登记导致渲染中断、审批时间窗只有 5 分钟。任何一个没修，其他修复都无法被用户感知 —— 这也是本次排查反复「看起来修好了但用户仍看不到」的原因。

修复后补齐了完整闭环：工具测试 409 → 跳审批中心 → 批准 → 自动返回测试页 → 携带审批重试成功。

---

## 二、问题清单

| # | 用户可见现象 | 根因 | 严重性 |
|---|-------------|------|--------|
| 1 | 点批准/拒绝报 `TypeError: decide() got an unexpected keyword argument 'ticket_id'` | `admin-api` 的 `ApprovalKernel.decide()` 副本落后于 `common` 副本，缺 `ticket_id` 参数 | 阻塞 |
| 2 | 点批准报 409 Conflict | 1) 票据 TTL 硬编码 5 分钟，人工审批来不及；2) MongoDB 返回 naive datetime 与 aware datetime 直接比较抛 `TypeError` | 阻塞 |
| 3 | 操作列只有「查看」，无批准/拒绝 | **图标名 `check`/`close` 未登记在 `iconPaths`**，`iconPaths[icon].map()` 抛错使 Vue patch 中断，只保留已挂载的「查看」 | 阻塞 |
| 4 | 操作列即使修复仍可能被挤压 | 该列未设 `width`（全项目其他表格均设了），「来源 ID」列内容长会挤占 | 中 |
| 5 | 截止时间显示 `2026-11-26T10:19:33.049000` | 直接渲染后端 ISO 字符串 | 低 |
| 6 | 部署后新功能仍看不到 | `index.html` 未设缓存头，浏览器缓存了入口 → 引用旧 hash chunk | 中 |
| 7 | 批准后回不到工具测试页，状态全丢 | 跳转不带返回地址；`approvalPending` 是组件内 state；**审批按钮嵌在 `v-if="testResult"` 内** | 阻塞 |
| 8 | 409 提示是 `approval_kernel_approval.conflict` | `detail` 直接拼接错误码，未经翻译 | 低 |
| 9 | 统一待办排序不符合习惯 | `list_todos` 无 sort，按自然（最老在前）顺序 | 低 |
| 10 | 分页「永远只有一页」 | `:pagination="{ pageSize: 20 }"` 是内联字面量，每次渲染新建对象，页码无法写回（注：当前数据量本身也仅 18 条，1 页属正常） | 低（隐患） |
| 11 | 多个页面的时间列显示 `2026-11-19T13:10:21.130000` 或随浏览器变化的格式 | 未复用统一时区工具（admin-web 9 处 + user-web 6 处）；部分用 `toLocaleString()`，跟的是**浏览器本地时区**而非用户时区设置 | 低 |

---

## 三、详细变更

### 3.1 后端 `admin-api`

#### (1) `decide()` 支持 `ticket_id` 定位

`app/common/approval_kernel.py`

- 补齐 `token: str = ""` 默认值、新增 `ticket_id: str = ""` 参数
- 新增 `ticket_id` 定位分支（与 `token` 分支互斥，均带 `tenant_id` + `source` + `state` 约束，防越权定位）
- 同步到 5 个副本：`services/common`、`services/admin-api`、`services/chat-api/app/common`、`services/chat-api/app/governance`、`services/document-parser`

#### (2) 修复 naive/aware datetime 比较崩溃

`app/common/approval_kernel.py`（及 4 个副本）

新增模块级辅助函数：

```python
def _to_aware_utc(dt: datetime | None) -> datetime | None:
    """MongoDB 驱动把 ISODate 解成 naive UTC，而 utc_now() 返回 aware，
    直接比较会抛 TypeError；比较前统一归一化。"""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
```

应用于两处 deadline 比较：`decide()` 的过期拦截、`consume()` 的批准后过期拦截。

#### (3) 审批时间窗改为可配置

| 文件 | 变更 |
|------|------|
| `app/governance/layers/approval.py` | `APPROVAL_TTL_MINUTES = 5` → `max(1, int(os.getenv("MOGO_APPROVAL_TTL_MINUTES", "1440")))` |
| `app/common/approval_mirror.py` ×4 副本 | `timedelta(minutes=5)` → 同一环境变量口径 |

默认值由 **5 分钟 → 24 小时**。可用 `MOGO_APPROVAL_TTL_MINUTES` 覆盖（单位：分钟，最小值 1）。

#### (4) 409 返回可读原因

`app/api/routes/approval_todos.py`

- **过期预检**：进入内核前先比对 `deadline`，已过期直接返回
  `409 {"detail": "审批票据已过期（审批时间窗已结束），请重新发起该操作以生成新票据后再审批。"}`
- **错误码翻译**：`except ApprovalError` 增加 code → 中文映射（`approval.conflict` / `approval.not_found` / `approval.actor_mismatch` / `self_approval`）
- 原始错误码移入响应头 `X-Approval-Error-Code`，供排查与前端分支判断
- **约束**：`detail` 必须保持字符串。若返回对象，前端 `String(detail)` 会渲染成 `[object Object]`（031 已踩过的坑）

#### (5) 统一待办排序

`list_todos()`（5 个副本）

```python
cursor = self._tickets().find(query)
if hasattr(cursor, "sort"):
    cursor = cursor.sort([("deadline", -1)])   # 截止时间倒序
rows = await cursor.to_list(length=500)
```

`hasattr` 兜底保证不支持排序的后端（panweidb 兼容门面）退化为自然顺序，不阻断列表。

### 3.2 前端 `admin-web`

#### (1) 图标表补登记（本次最关键修复）

`src/utils/tableActionIcons.ts`

- `TableActionIcon` 联合类型新增 `'check' | 'close'`
- `iconPaths` 新增两项：`check`（勾）、`close`（X）

`src/utils/tableActions.ts`

```ts
const paths = iconPaths[icon] ?? []        // 兜底：不再让 undefined.map 抛错
if (import.meta.env.DEV && !iconPaths[icon]) {
  console.warn(`[tableActions] 未登记的图标名 "${icon}"……可用：${Object.keys(iconPaths)}`)
}
```

#### (2) 操作列宽度

`src/views/approvals/ApprovalCenterPage.vue`

- 操作列补 `width: 250`（三个按钮实测约 230px）
- 其余列固定宽度：来源 110 / 来源 ID 200（`ellipsis.tooltip`）/ 审批人 120 / 截止时间 160 / 状态 100
- NDataTable 增 `:scroll-x="940"`，窄屏横向滚动而非相互挤压

#### (3) 截止时间格式化

复用项目统一时区工具，输出 `2026-11-17 14:00`：

```ts
import { formatAdminDateTime } from '@/composables/adminTimezone';
{ title: '截止时间', key: 'deadline', width: 160,
  render: (row) => formatAdminDateTime(row.deadline) }
```

该工具会为 naive UTC 补 `Z`，再按管理员时区渲染。

#### (4) 索引 HTML 缓存策略

`apps/admin-web/nginx.conf`

```nginx
location /static/ {            # Vite 产物带内容 hash，可长期强缓存
    expires 1y;
    add_header Cache-Control "public, max-age=31536000, immutable";
    try_files $uri =404;
}
location = /index.html {       # SPA 入口绝不能被缓存
    add_header Cache-Control "no-cache, no-store, must-revalidate" always;
    add_header Pragma "no-cache" always;
    expires -1;
}
```

> 未设此策略时，浏览器缓存旧 `index.html` → 引用旧 hash chunk → 新功能「看不见」。

#### (5) 类型收紧（把同类笔误挡在编译期）

`ApprovalCenterPage.vue`

```ts
// 改前：icon 退化为 string，绕过联合类型检查
const actions: Array<{ label: string; icon: string; tone: string; onClick: () => void }> = [...]
// 改后
const actions: TableAction[] = [...]
```

反向验证：临时插入 `{ icon: 'notARealIcon' }` 后 `pnpm run typecheck` 报
`TS2322: Type '"notARealIcon"' is not assignable to type 'TableActionIcon | undefined'`，确认防线生效（探针已移除）。

#### (6) 分页对象响应式化

```ts
const pagination = reactive({
  page: 1, pageSize: 20,
  showSizePicker: true, pageSizes: [10, 20, 50, 100],
  showQuickJumper: true,
});
```

模板由 `:pagination="{ pageSize: 20 }"` 改为 `:pagination="pagination"`。

#### (7) 审批后返回测试页闭环

**`src/views/tools/ToolEditPage.vue`**

- 新增常量 `APPROVAL_STASH_KEY = 'mogo:tool-approval-stash'`
- `goApprovalCenter()`：跳转前把 `{toolId, approval{token,actionId,ticketId}, returnTo, stashedAt}` 写入 **sessionStorage**，并携带 `return_to=route.fullPath`
  - `approval_token` 是一次性凭据，**不放 URL**（避免进入浏览器历史 / 访问日志 / Referer）
- 新增 `restoreApprovalStash()`：`onMounted` 中 `await loadTool()` 后调用
  - 校验项：同一 `toolId`、2 小时内；不满足则清键（避免串到其他工具页）
  - 恢复成功提示「审批上下文已恢复：确认审批已通过后，点击「携带审批重试」即可继续。」
- **新增独立审批挂起卡片** `v-if="approvalPending && !testResult"`
  - 原两个按钮嵌在 `<div v-if="testResult">` 内，返回后 `testResult` 为空 → 无任何可见入口，闭环断在此处
  - 新卡片显示「已挂起等待审批」+ 票据号 + 两个按钮；`!testResult` 条件避免与结果卡片内同名按钮重复

**`src/views/approvals/ApprovalCenterPage.vue`**

- 新增 `returnTo` computed，做站内校验（防开放重定向）：必须以单个 `/` 开头，拒绝 `//host`、`/\host`，拒绝指回 `/approvals-center`（防死循环）
- 顶部 NAlert 提示 + 「返回继续测试」按钮
- `handleDecide()` 成功后：存在 `returnTo` 则 `router.push(returnTo)` 直接回原页；否则照旧 `load()` 刷新列表
- 依据：路由 `/tools/:id/edit` 已存在（`src/router/routes.ts:173`）

#### (9) 时间显示统一走管理员时区

排查发现 9 处时间列未复用统一工具，分两类：

**A. 直接渲染原始 ISO**

| 文件 | 位置 | 变更 |
|------|------|------|
| `views/connectors/ConnectorMarketPage.vue` | 已安装连接器 · 安装时间 | `item.installedAt` → `formatAdminDateTime(item.installedAt, '—')` |
| `views/settings/MenuManagePage.vue` | 菜单管理 · 上次保存 | `menuStore.updatedAt` → `formatAdminDateTime(...)` |
| `views/AssetsPage.vue` | 资产 · 最近申领时间 | `granted_at \|\| decided_at` → `formatAdminDateTime(..., '—')` |
| `views/skills/SkillCanaryConfigPage.vue` | 灰度时间轴 · 进入/推进时间（3 处，含 `:time` 属性） | 全部包 `formatAdminDateTime` |

**B. 使用 `toLocaleString()`（浏览器本地时区，不遵守管理员时区偏好）**

| 文件 | 位置 |
|------|------|
| `views/portal/PortalListingPage.vue` | 发布时间列 |
| `views/approvals/PortalApprovalPanel.vue` | 申请时间 / 到期时间列 |
| `views/platform/TenantsPage.vue` | `formatDate()` |
| `views/skills/SkillPreparationDrawer.vue` | `formatTime()` |
| `views/offline-packages/OfflinePreparationRecords.vue` | `displayTime()` |

统一后全部输出 `2026-11-17 14:00` 形态（无秒，按管理员时区）。实测：

```
输入  2026-11-19T13:10:21.130000   （naive UTC）
输出  2026-11-19 21:10              （Asia/Shanghai）
```

> 注意语义差异：`toLocaleString()` 用浏览器时区，`formatAdminDateTime` 用 `localStorage['askai-admin-timezone']`（默认浏览器时区，可被用户设置覆盖）。后者才是项目的单一时间口径。

**C. user-web 侧（对称清理，6 处）**

user-web 有对应的 `composables/appTimezone.ts`（`formatAppDateTime` / `formatAppShortDateTime` / `formatAppTime`），同样存在未复用的地方：

| 文件 | 位置 | 变更 |
|------|------|------|
| `components/MyOntologyPage.vue` | 本体更新时间列 | `toLocaleString()` → `formatAppDateTime(row.updatedAt, '--')` |
| `components/MyKnowledgePage.vue` | `formatTime()` | 同上 |
| `components/knowledge/KnowledgeDetail.vue` | `formatTime()` | 同上 |
| `components/SessionVersioningDrawer.vue` | 版本创建时间 | `new Date(v.createdAt).toLocaleString()` → `formatAppDateTime(v.createdAt)` |
| `api/memories.ts` | `formatMemoryTime()` | 数字时间戳先 `toISOString()` 再格式化（`formatAppDateTime` 按字符串解析，直接喂时间戳会 Invalid Date） |
| `components/workflow/PersonalKnowledgeDocumentPicker.vue` | 文档更新时间 | `item.updatedAt.slice(0,10)` → `formatAppDateTime(...).slice(0,10)`（走时区后取日期） |

**有意保留的两处**：

- `components/scheduled-tasks/scheduledTaskTime.ts`：定时任务的「墙钟时间 ↔ 实际瞬间」互转，函数显式接收 `timeZone` 参数，语义比通用工具更精细，不应替换为通用格式化。
- `components/MyMemoriesPage.vue::isThisMonth()`：业务分组判断（是否本月），非展示逻辑。

`api/memories.ts` 的改法值得记录：`formatAppDateTime` 内部 `normalizeDateInput` 会给无时区后缀的字符串补 `Z`，而 `new Date("1732000000000Z")` 是非法日期 —— 所以时间戳必须先转成 ISO 字符串。

**D. 日期分隔符统一为 `-`**

`zh-CN` 的 `Intl.DateTimeFormat` 输出 `2026/11/19 21:10`，与产品规范 `2026-11-19 21:10` 不符。两个时区工具的 6 个格式化函数改为 **`formatToParts` 取分量后自行拼接**：

```ts
function zonedParts(date: Date): Record<string, string> {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: getAdminTimezone(),
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date);
  const map: Record<string, string> = {};
  for (const p of parts) if (p.type !== 'literal') map[p.type] = p.value;
  return map;
}

// formatAdminDateTime
return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
// formatAdminShortDateTime
return `${p.month}-${p.day} ${p.hour}:${p.minute}`;
// formatAdminTime
return `${p.hour}:${p.minute}:${p.second}`;
```

三点收益：

1. 分隔符不再受 locale 排版影响（zh-CN 的 `/`、en-US 的 `M/D/YYYY` 都不会再泄漏到界面上）
2. 显式 `hourCycle: 'h23'` 规避部分实现在 `hour12: false` 下把午夜渲染成 `24:00` 的问题（实测输出 `2026-11-20 00:00`）
3. 三个函数共用同一份分量提取，格式只在一处定义

同步处理 `components/scheduled-tasks/scheduledTaskTime.ts` 的 `formatScheduledWallTime` / `formatScheduledInstant`：原先按传入的 `locale` 输出（会随语言变化），改为统一的 `joinYmdHm()` 拼接。`locale` 参数保留以兼容既有调用方，不再影响输出。对应的 `test:scheduled-task-time` 用例（仅断言时间部分 `/09:15/`）通过。

#### (8) 顺手修复：工具页图标缺失

`src/views/tools/ToolEditPage.vue`

- `ToolIconName` 新增 `'approval' | 'refresh'`，`toolIconPaths` 补对应图标
- 渲染加兜底 `(toolIconPaths[props.name] ?? [])`
- 影响：061 加的「前往审批中心」「携带审批重试」两按钮此前图标渲染会抛错；`typecheck` 错误数因此 22 → 20

### 3.3 数据变更（一次性）

`mogo_dev.approval_tickets`：14 条 `state=pending` 但 `deadline` 已过期的「僵尸待办」，统一延长 `deadline` 至 `now + 24h`。

- 原因：TTL 5 分钟配置导致签发即濒临过期，这些票据实际已不可审批，但尚未被清扫任务置为 `expired`
- **未改动** `state=expired` 的 3 条：保持终态，不破坏审计语义
- 可重复执行口径：`db.approval_tickets.updateMany({state:'pending', deadline:{$lt:now}}, {$set:{deadline: future}})`

### 3.4 配置变更

`.env`（不入版本库，备份 `.env.bak-nginx-cache`）

```diff
- MOGO_ADMIN_WEB_IMAGE=localhost:5000/admin-web:0b9563fd
+ MOGO_ADMIN_WEB_IMAGE=localhost:5000/admin-web:83e6b023
- MOGO_USER_WEB_IMAGE=localhost:5000/user-web:0b9563fd
+ MOGO_USER_WEB_IMAGE=localhost:5000/user-web:83e6b023
```

新增**可选**环境变量 `MOGO_APPROVAL_TTL_MINUTES`（默认 1440），未设置即使用默认值。

---

## 四、对外行为变更

| 变更 | 变更前 | 变更后 | 兼容性 |
|------|--------|--------|--------|
| `POST /admin/approvals/todos/{id}/decide` 冲突响应 | `409 {"detail":"approval_kernel_approval.conflict"}` | `409 {"detail":"<中文原因>"}`，原码移至响应头 `X-Approval-Error-Code` | ⚠️ 若前端依赖 detail 做判断需改为读 header |
| 审批票据有效期 | 5 分钟（硬编码） | 24 小时（可配） | 向后兼容，仅放宽 |
| 统一待办排序 | 无 sort（最老在前） | `deadline` 倒序 | 仅展示层 |
| 统一待办列表 `total` | 语义不变 | 不变 | 兼容 |

---

## 五、验证记录

### 5.1 单元测试

```
tests/test_admin_approval_decide.py
tests/test_approval_todos_scope.py
tests/test_approval_kernel_cutover_arbiter.py
tests/test_governance_approval_flow.py
→ 26 passed
```

新增/调整用例：

- `test_kernel_error_maps_to_409`：断言由机器码改为中文 detail + `X-Approval-Error-Code` 头
- `test_expired_ticket_returns_readable_409`（新增）：过期票据返回含「已过期」的中文 409

### 5.2 类型检查

```
pnpm run typecheck → 20 errors（全部为存量历史错误，涉及文件与本轮无关）
本轮改动文件（ApprovalCenterPage / ToolEditPage / tableActions / tableActionIcons）零错误
修复 ToolEditPage 图标后，错误数 22 → 20
```

### 5.3 端到端实测（admin 账号，经网关 `localhost:3000/admin-api`）

**a) 审批决策与过期提示**

```
列表 status=all → total=18，按 deadline 倒序（11-26 → 11-25 10:08 → 09:54 → 09:05）
批准 pending 票据        → 200 {"state":"approved","revision":1}
审批 expired 票据        → 409 {"detail":"审批票据已过期（审批时间窗已结束），请重新发起该操作以生成新票据后再审批。"}
```

**b) 工具测试 409 → 批准 → 携带 token 重试**

```
1) POST /api/v1/tools/{id}/test
   → 409 {"detail":{"layer":"approval","reason":"矩阵 L3xR2=require_approval，已挂起等待审批",
                     "approval_token":"...","approval_action_id":"gate-...","approval_ticket_id":"..."}}

2) POST /api/v1/admin/approvals/todos/{ticket}/decide
   → 200 {"state":"approved","revision":1}

3) POST /api/v1/tools/{id}/test  (携带 approvalToken + approvalActionId)
   → 200 {"success":true,"status":"passed","statusCode":200,
          "responseSummary":"{\"id\":1,\"name\":\"Leanne Graham\", ...}"}
```

验证覆盖两个工具（客户信息查询、汇率实时查询），均触发 `矩阵 L3xR2=require_approval`。

### 5.4 前端产物校验

```
index-59919625.js
  ├→ ApprovalCenterPage-*.js           操作列 width:250 / 批准·拒绝 / return_to 校验 / 返回继续测试
  ├→ ToolEditPage-*.js                 mogo:tool-approval-stash / 审批上下文已恢复 / approval·refresh 图标
  └→ ConnectorMarketPage-561bbf72.js   安装时间走 formatAdminDateTime（import adminTimezone-0f98c230.js）

缓存头：
  /admin/           → Cache-Control: no-cache, no-store, must-revalidate
  /admin/static/*   → Cache-Control: public, max-age=31536000, immutable
```

时间格式化实测：

```
2026-11-19T13:10:21.130000  →  2026-11-19 21:10
```

user-web 产物：

```
static/index-Cf0HHGvY.js → MyOntologyPage-B8vAUkHH.js
  render: e => x(e.updatedAt, "--")     // x 即 formatAppDateTime
```

---

## 六、部署说明

```bash
# admin-api（时间窗、409 提示、排序）
docker build -t localhost:5000/admin-api:83e6b023 -f services/admin-api/Dockerfile services/admin-api/
docker push localhost:5000/admin-api:83e6b023
docker compose up -d --force-recreate --no-deps admin-api

# admin-web（需先本地构建 dist，再复用 dist 打镜像，避免容器内全量 vite build）
cd apps/admin-web && VITE_BASE_PATH=/admin/ VITE_ADMIN_API_BASE_URL=/admin-api pnpm run build && cd ../..
docker build --build-arg MOGO_PREBUILT_DIST=true -t localhost:5000/admin-web:83e6b023 \
  -f apps/admin-web/Dockerfile apps/admin-web/
docker push localhost:5000/admin-web:83e6b023
docker compose up -d --force-recreate --no-deps admin-web
```

**注意**：`docker compose build` 对本项目不生效（compose 无 `build` 上下文，镜像走 registry），必须按上面的 `docker build` + `push` 流程。

部署后请让浏览器**硬刷新**（`Cmd/Ctrl + Shift + R`）一次，以清掉此前缓存的旧 `index.html`；此后由新的缓存头策略保证不再复发。

---

## 七、已知遗留与建议

1. **构建流程不执行类型检查**
   `apps/admin-web/Dockerfile` 明确将 `typecheck` 排除在构建外（注释指向独立 CI）。因此 20 个存量类型错误可一路进入生产 —— 本次图标名笔误正是借此蒙混过关。
   建议：清掉存量错误后，把 `pnpm run typecheck` 纳入镜像构建或 pre-commit。

2. **审批内核存在 5 份手工同步副本**
   `common` / `admin-api` / `chat-api`×2 / `document-parser` 各持一份 `approval_kernel.py`。本次 Bug #1 就是副本漂移所致，修 Bug #2 又需改 5 处。
   建议：抽为共享包（或在 CI 加副本一致性校验）。

3. **`iconVNode` / `ToolIcon` 曾共用 `undefined.map` 崩溃模式**
   本次两处均加了 `?? []` 兜底。建议排查项目内其他 `xxxPaths[name].map(...)` 写法。

4. **存量数据修复为一次性操作**
   14 条僵尸票据的 deadline 已延长，但 `state=expired` 的 3 条保持终态。若生产存在同类数据，需按 3.3 的口径单独评估执行。

5. **`services/chat-api/dsh/runtime-host/entrypoint.sh` 的工作区改动**
   属于 DSH runtime host 的 pnpm symlink 修复，与本次审批中心变更无关，未含在本说明中。

6. **时间格式化缺少强制约束**
   本次清理了 9 处，但新代码仍可能再写出 `toLocaleString()` 或直接插值 ISO。
   建议：加 ESLint 规则（如 `no-restricted-syntax` 禁止 `new Date().toLocaleString()` 与模板内 `*At` 直插），或在 code review 清单中固化「时间一律用 `formatAdminDateTime`」。

---

## 八、文件清单

### 后端（Python）

| 文件 | 变更 |
|------|------|
| `services/admin-api/app/common/approval_kernel.py` | `decide(ticket_id=)`、`_to_aware_utc`、`list_todos` 排序 |
| `services/admin-api/app/api/routes/approval_todos.py` | 过期预检、中文 409、`X-Approval-Error-Code` |
| `services/admin-api/app/common/approval_mirror.py` | TTL 可配 |
| `services/admin-api/app/governance/layers/approval.py` | `APPROVAL_TTL_MINUTES` 可配 + `import os` |
| `services/admin-api/tests/test_admin_approval_decide.py` | 断言更新 + 新增过期用例 |
| `services/common/approval_kernel.py` | 同步（`_to_aware_utc`、排序） |
| `services/common/approval_mirror.py` | 同步 TTL |
| `services/chat-api/app/common/approval_kernel.py` | 同步（`_to_aware_utc`、排序） |
| `services/chat-api/app/common/approval_mirror.py` | 同步 TTL |
| `services/chat-api/app/governance/approval_kernel.py` | 同步排序 |
| `services/document-parser/app/common/approval_kernel.py` | 同步（`_to_aware_utc`、排序） |
| `services/document-parser/app/common/approval_mirror.py` | 同步 TTL |

### 前端（Vue / Nginx）

| 文件 | 变更 |
|------|------|
| `apps/admin-web/nginx.conf` | index.html no-cache、static immutable |
| `apps/admin-web/src/utils/tableActionIcons.ts` | 新增 `check` / `close` 图标与类型 |
| `apps/admin-web/src/utils/tableActions.ts` | `iconVNode` 兜底 + dev 告警 |
| `apps/admin-web/src/views/approvals/ApprovalCenterPage.vue` | 列宽、时间格式化、类型收紧、分页、return_to、自动返回 |
| `apps/admin-web/src/views/tools/ToolEditPage.vue` | 审批上下文暂存/恢复、独立审批卡片、`approval`/`refresh` 图标 |
| `apps/admin-web/src/views/connectors/ConnectorMarketPage.vue` | 安装时间格式化 |
| `apps/admin-web/src/views/settings/MenuManagePage.vue` | 上次保存时间格式化 |
| `apps/admin-web/src/views/AssetsPage.vue` | 最近申领时间格式化 |
| `apps/admin-web/src/views/skills/SkillCanaryConfigPage.vue` | 灰度时间轴 3 处时间格式化 |
| `apps/admin-web/src/views/portal/PortalListingPage.vue` | 发布时间统一时区 |
| `apps/admin-web/src/views/approvals/PortalApprovalPanel.vue` | 申请/到期时间统一时区 |
| `apps/admin-web/src/views/platform/TenantsPage.vue` | `formatDate` 统一时区 |
| `apps/admin-web/src/views/skills/SkillPreparationDrawer.vue` | `formatTime` 统一时区 |
| `apps/admin-web/src/views/offline-packages/OfflinePreparationRecords.vue` | `displayTime` 统一时区 |

### 前端（user-web）

| 文件 | 变更 |
|------|------|
| `apps/user-web/src/components/MyOntologyPage.vue` | 更新时间列统一时区 |
| `apps/user-web/src/components/MyKnowledgePage.vue` | `formatTime` 统一时区 |
| `apps/user-web/src/components/knowledge/KnowledgeDetail.vue` | `formatTime` 统一时区 |
| `apps/user-web/src/components/SessionVersioningDrawer.vue` | 版本创建时间统一时区 |
| `apps/user-web/src/api/memories.ts` | `formatMemoryTime` 统一时区（时间戳转 ISO） |
| `apps/user-web/src/components/workflow/PersonalKnowledgeDocumentPicker.vue` | 文档更新时间统一时区 |

### 未纳入版本库

- `.env`（镜像 tag 更新；备份 `.env.bak-nginx-cache`）
