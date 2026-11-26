# 插件按需装载（deferred plugin）升级设计

> 配套文档：`SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md` §13.3（本节是该处开放问题的展开立项设计）。
> 蓝本：movo 项目 `movo_origin/services/chat-api` 中已上线的 deferred 插件实现。
> 定位：**性能优化，非功能缺口**。现状（所有 enabled 插件 eager 进 profile）功能完整；
> 本课题解决的是"插件多时 host 启动成本 / prompt 占用"的规模化问题。

---

## 1. 定位与触发条件

- **不是功能缺口**：当前 MOGO 所有 enabled 插件全量 eager 进 `RuntimeProfileSnapshot`，
  `agent_kernel_bindings` 一绑定即常驻 host，功能正确，只是插件数量上来后：
  - host 侧每个会话都要加载全部插件运行时（启动慢、内存占用高）；
  - 插件契约（tool names / skills / UI routes）全量进 prompt，挤占上下文预算。
- **触发条件（立项闸门）**：普通用户侧 enabled 插件数量显著上升，经验值 **≥5–10 个常驻**
  拖慢 host 启动或挤占 prompt 才立项。未触发前按现状（全量 eager）跑，不提前做。
- **与偏好方案的关系**：本课题是"会话能力偏好"§13.3 的前置依赖。只有本课题上线后，
  偏好 `plugins` 段才能加 `mode: "eager" | "deferred"`（见 §6 第 4 步）。

## 2. 闸门判定（go/no-go，基于 2026-11-26 代码核实）

### 2.1 结论

**可行，需从 movo port 编排层 + 自建 host 镜像。** 不是被 dsh 上游卡死，
因为 deferred 编排是 **askai overlay 自定义逻辑**（不在 dsh 0.2.2-rc.5 train 内），
而 MOGO 的 host 是**自维护源码 build**，不是黑盒外部包。

### 2.2 核实依据（MOGO vs movo 逐项）

| 维度 | movo（有） | MOGO（现状） | 缺口 |
|---|---|---|---|
| 数据面 `deferred_plugins` 字段 | `profile/models.py:42` + `host_payload` 下发 `deferredPlugins` | 无（`models.py:15-41` 只有 `plugins`） | 加字段 |
| catalog 契约 | `plugins.py` 产出 `deferred_tool_contracts`（`plugin_placement.py`） | `plugins.py:12-51` 不产出 | 加契约 |
| 编译器分流 | `compiler.py:42-104`（`selected_plugin_id` + `on_demand`） | `compiler.py:33-95` 无入参 | 加分流 |
| 会话合并 | `turn_runner.py:125`（`*plugins, *deferred_plugins`） | 无 | 加合并 |
| host 惰性编排 | `deferred-plugin-tools.mjs` + `deferred-plugin-registry.mjs` | **无这两个文件** | port |
| host 惰性执行 | `kernel-runtime.mjs:520` / `container-plugin-runtime.mjs:181` / `runtime-http-server.mjs:253` 的 `callDeferredTool` | 四处均**无** `callDeferredTool` | port |
| 控制面 | `execution_isolation/runtime_policy.py::uses_on_demand_runtime` 查 `MOVO_SANDBOX_MANAGER_URL/v1/settings` 的 `runtime_mode` | `sandbox-manager/app/main.py:220` 的 `PUT /v1/settings` 只有 `max_pending` | 加 `runtime_mode` |

### 2.3 go/no-go 判定流程（实施第一步执行）

```
① 确认 host 镜像来源
   - 默认 compose `MOGO_DSH_RUNTIME_HOST_IMAGE: ghcr.io/mogoai/dsh-runtime-host:dsh-0.2.2-rc.5`（L29）
   - 但仓库内有 host 源码 `services/chat-api/dsh/runtime-host/`（tests + compatibility-matrix + versions.lock）
   → 结论：本课题要求把 host 切到"自建镜像"（`bash mogo build` 重建），
     即从"锁定外部 ghcr 镜像"改为"仓库源码 build 的镜像"。这是本次升级的固有成本。
   → go/no-go：若团队能接受"host 纳入本地 build 流水线"，则 GO；否则维持外部镜像 + 不立项。

② 确认 build 闭环
   - 记忆库既有结论：改 dsh-runtime-host 源码必须 `bash mogo build` 重建镜像
     + `docker compose up -d --force-recreate` 才生效；`restart` 不更新代码。
   - host 协议受 `dsh/compatibility-matrix.yaml`（active_release: dsh-0.2.2-rc.5）
     与 `dsh/versions.lock` 锁定；新增 overlay 字段需在 matrix 里登记。
   → go/no-go：确认能走 build + 矩阵登记流程，则 GO。
```

## 3. 设计原则

1. **不动 P1–P3**：本课题是独立的 P4+ 工作，不阻塞会话能力偏好的 P1–P3 交付；
   偏好 `plugins` 段在 §6 第 4 步才扩展 `mode`，之前保持"仅记录常用安装"。
2. **向后兼容 / 零回归**：`deferred_plugins` 字段默认空 `()`；未开 `runtime_mode`
   时编译行为与现状逐字段一致（对应"未声明员工/无偏好会话零回归"的同类硬约束）。
3. **fail-closed**：`runtime_mode` 查询失败 / 未知值 → 按 `off`（全量 eager）处理，
   与 movo `uses_on_demand_runtime` 的异常吞掉返回 False 口径一致。
4. **整段替换 schema**：偏好 `plugins` 段扩 `mode` 走整段替换 + `version` 乐观锁，
   不引入增量合并。

## 4. 四步详细设计（顺序不可乱）

> 每步标注：MOGO 落点、movo 参考文件（行号）、新增/改动测试。

### 第 1 步：控制面（sandbox-manager 加 `runtime_mode`）

**MOGO 落点**（Python，`services/sandbox-manager/app/`）：
- `main.py:220` `PUT /v1/settings`：现只接受 `UpdateSettingsRequest.max_pending`
  （`main.py:81-82`）。扩字段 `runtime_mode: Literal["off","on_demand","forced"] = "off"`。
- 新增 `GET /v1/settings` 返回当前 `runtime_mode`（供 chat-api 侧查询；movo 只有 PUT，
  MOGO 需补 GET，因为 `uses_on_demand_runtime` 是轮询读取）。
- `settings_store.py:11` `SettingsStore`：现持久化 `sandbox-settings.json`
  （只有 `max_pending`，`settings_store.py:13-25`）。加 `runtime_mode` 读写 + 校验。

**movo 可移植实现全文**：附录 A.4（`runtime_policy.py::uses_on_demand_runtime`，
查 `runtime_mode`，值域 `on_demand/forced`，2s 超时 + `_confirmed` 单调缓存）。
MOGO chat-api 侧已有 `execution_isolation/task_audit.py:57` 用 `SANDBOX_MANAGER_URL`，复用同一 env 前缀。

**测试**：
- `services/sandbox-manager/tests/test_settings_api.py`（既有）加 `runtime_mode` 读写 + 非法值 400 用例。

### 第 2 步：数据面（chat-api profile 加 `deferred_plugins` + 契约 + 分流）

**MOGO 落点**（`services/chat-api/app/dsh_runtime/profile/`）：
1. `models.py`：在 `plugins`（L41）附近加
   `deferred_plugins: tuple[dict[str, object], ...] = ()`；
   `execution_payload` 的 `additive_fields`（L56-59）加入 `deferred_plugins`；
   `host_payload`（L76-124）仿 movo 加 `deferredPlugins` 下发（有 `archive_id` 时要求 `plugin_gateway_url`）。
2. `plugins.py`：`list_enabled` 产出 `deferred_tool_contracts`（移植 movo `plugin_placement.py::deferred_tool_contracts`）。
3. `compiler.py:33-48` `compile()` 增加 `selected_plugin_id: str = ""` 入参 + `on_demand` 分支：
   - `on_demand = bool(user_id) and await uses_on_demand_runtime()`（移植第 1 步的查询 util）。
   - `selected_plugin_id` 命中 → `plugins=(selected,)`，`deferred_plugins=()`；
   - 否则 `on_demand` 且无 selection → `plugins=()`，全量进 `deferred_plugins`，标 `runtime_placement="enterprise-host"`。
   - 现有调用方不传即零回归（保持 `on_demand=False` 时行为不变）。
4. `turn_runner.py`：仿 movo L125，`session_plugins = (*plugins, *deferred_plugins)`。
5. `serialization.py`（若存在）：仿 movo `serialization.py:12-13`，空 `deferred_plugins` 不持久化。
6. `selected_plugin_scope.py`：移植 movo 同文件（`dsh_plugin_command:` / `dsh_plugin_skill:`
   前缀解析出 `selected_plugin_id`，复用 MOGO 既有 `require_plugin_command` / `require_plugin_skill` 口径）。

**movo 可移植实现全文**：附录 A.7（`compiler.py` 插件分流段）、A.6（`plugin_placement.py::deferred_tool_contracts`）、
A.8（`models.py` 字段 + `host_payload`）、A.5（`selected_plugin_scope.py`）。

**测试**：
- 可移植测试断言：附录 A.9（movo `test_model_profile_step3.py` L127/L425/L451-464 三态）。
- 新增零回归断言：`on_demand=False` 时 `deferred_plugins==()` 且 `plugins` 与现状一致。

### 第 3 步：host 面（port 惰性编排 + 执行）

**MOGO 落点**（`services/chat-api/dsh/runtime-host/src/`，需自建镜像）：
1. 新增 `deferred-plugin-registry.mjs`（port movo 同名文件）：
   `deferredToolOwners(plugins, occupied)` —— 按 `deferred_tool_contracts` 去重、
   跳过保留工具名与已占用名（依赖 `official-host/tool-name-policy.mjs`，MOGO 已有 `official-host/` 目录）。
2. 新增 `deferred-plugin-tools.mjs`（port movo 同名文件）：
   `registerDeferredTools`（把契约注册为 kernel 工具，`execute` 惰性触发）/
   `invokeDeferredTool`（按 `isolationKey = "deferred-plugin:" + sha256(isolationKey, installation_id)` 找/建独立 runtime）/
   `executeDeferredTool`。
3. 给 `container-plugin-runtime.mjs` 加 `callDeferredTool(runtimeId, body, signal)`
   （movo `:181`；MOGO 现有 `ContainerPluginRuntimePool` 有 `create`/`findByIsolation` 但缺此方法）。
4. 给 `kernel-runtime.mjs` 加 `callDeferredTool(sessionId, name, args, signal, operation)`
   （movo `:520`）。
5. `runtime-http-server.mjs` 加 callDeferredTool 路由（movo `:253`）。
6. `model-profile.mjs`：现已解析 `plugins`（L15/83-95），扩展解析 `deferredPlugins`。
7. `session-composer.mjs`（MOGO `official-host/composition.mjs` 或对应入口）：消费 `deferredPlugins`，
   调 `registerDeferredTools` 挂到 kernel。

**movo 参考**：`deferred-plugin-tools.mjs`、`deferred-plugin-registry.mjs`、
`kernel-runtime.mjs:520`、`container-plugin-runtime.mjs:181`、`runtime-http-server.mjs:253`、
`model-profile.mjs`、`session-composer.mjs`。

**矩阵登记**：`dsh/compatibility-matrix.yaml` 的 `active_release` / `supported_releases`
条目登记 `deferredPlugins` overlay 能力；`dsh/versions.lock` 若引入新 host 依赖需同步。

**测试**：
- 移植/新增 `dsh/runtime-host/tests/` 下 deferred 用例（参考 movo host 测试）。
- 端到端：建会话（无 selection，`on_demand`）→ 插件不常驻；turn 触发某插件工具
  → 独立 runtime 按 isolation key 惰性拉起 → 执行完回收。

### 第 4 步：偏好 schema 扩展（`mode` 字段）

**前提**：第 1–3 步全部上线且回归通过。
**MOGO 落点**：
- `capability_preferences.py`（会话能力偏好方案 P1 产物）的 `plugins` 段加
  `mode: "eager" | "deferred"`（默认 `eager`，保持向后兼容）。
- 写入校验：`deferred` 模式仅在 `uses_on_demand_runtime()==True` 时接受，否则 422
  （避免写了 mode 但运行时不生效的静默失效）。
- 编译期：偏好 `mode=deferred` 的插件 → 走 `deferred_plugins` 分流；`eager` → 走 `plugins`。
- **整段替换式**：PATCH 偏好仍是整段替换 + `version` 乐观锁，不新增增量语义；
  已交付的 P1–P3（无 `mode`）不受影响（旧文档无 `mode` 字段 = 全部 eager）。

## 5. 端到端数据流（升级后）

```
sandbox-manager  runtime_mode=on_demand
        │  GET /v1/settings
        ▼
chat-api  compiler.compile(selected_plugin_id, on_demand=True)
        ├─ 有 selection → plugins=(selected,)           （该插件 eager 常驻）
        └─ 无 selection → plugins=() , deferred_plugins=(全量契约)
                │
                ▼  RuntimeProfileSnapshot.host_payload
        host 收到 { plugins: [], deferredPlugins: [...] , runtimePlacement: "enterprise-host" }
                │
                ▼  registerDeferredTools（契约 → kernel 工具桩）
        turn 触发某 deferred 工具 → invokeDeferredTool
                │ isolationKey = "deferred-plugin:" + sha256(isolationKey, installation_id)
                ▼
        pool.findByIsolation ?? pool.create（独立 plugin runtime 惰性拉起）
                → callDeferredTool → 执行 → 回收
```

## 6. 风险与回退

| 风险 | 缓解 |
|---|---|
| host 切自建镜像后与 ghcr 外部镜像漂移 | `compatibility-matrix.yaml` + `versions.lock` 锁 train；发布门禁拒混合 train（既有机制） |
| deferred 契约去重错配（同名工具跨插件） | `deferredToolOwners` 仅对"唯一 owner"生效（movo 口径：`matches.length==1`），重名即跳过并暴露给 host，不静默 |
| 控制面查询挂掉导致全量 eager | `uses_on_demand_runtime` 异常/超时按 `off` 处理（fail-closed），与现状行为一致，不影响正确性 |
| isolation key 泄漏跨会话插件态 | `deferred-plugin:` 前缀 + sha256(isolationKey, installation_id) 绑定到会话隔离域；turn 结束回收（对齐既有 runtime 回收策略） |
| 回退 | `runtime_mode=off` 一键回全量 eager；`deferred_plugins` 字段保留但恒空，profile 与现状等价 |

## 7. 验收标准

- 默认（`runtime_mode=off`）：profile 与现状逐字段一致（`deferred_plugins==()`），零回归测试全绿。
- `runtime_mode=on_demand` + 无 selection：`plugins==()` 且全量插件在 `deferred_plugins`；host 首帧不加载任何插件运行时。
- turn 触发某 deferred 插件工具：独立 runtime 按 isolation key 惰性拉起、执行成功、turn 后回收；重复触发复用（`findByIsolation` 命中）。
- 有 `selected_plugin_id`：该插件 eager 常驻，其余仍 deferred。
- 同名工具跨插件冲突：仅唯一 owner 生效，其余不注册（对照 movo 测试断言）。
- 偏好 `plugins.mode=deferred`：仅 `on_demand` 接受，否则 422；写入后该插件走 deferred 分流。
- `runtime_mode` 改回 `off`：全部插件回到 eager，行为与升级前一致（可回退）。

## 8. 开放问题

1. **host 是否纳入本地 build 流水线**（§2.3 go/no-go 核心）：切自建镜像意味着放弃 ghcr 锁定镜像，
   需团队确认 build + 矩阵登记 + 发布门禁流程能兜住漂移。
2. **`forced` 模式语义**：movo `runtime_mode` 值域含 `forced`（强制独立 host 部署）。
   MOGO 是否要支持 `forced`，还是只做 `off / on_demand` 两态，P4 立项时定。
3. **契约去重与保留工具名清单**：依赖 `official-host/tool-name-policy.mjs` 的
   `DSH_CODE_RESERVED_TOOL_NAMES`（movo 同名）。MOGO 该文件需确认与 dsh 0.2.2-rc.5 的保留名一致。
4. **deferred 工具超时**：movo `registerDeferredTools` 固定 `timeoutMs: 180_000`。
   MOGO 是否改读 catalog 侧 `timeout_ms`（`tools.py` 已有字段），P4 定。

---

## 附录 A：movo 可移植实现全文

> 来源：`/Users/cooper/Github/movo_origin/services/chat-api`（2026-11-26 逐文件核实）。
> 以下为 movo 侧**已上线**的 deferred 实现原文，供 port 时直接对照。
> **移植必改点**（全文保留 movo 原貌，标注处为 MOGO 落地时需替换）：
> - env 名：`MOVO_SANDBOX_MANAGER_URL` / `MOVO_SANDBOX_MANAGER_TOKEN` → MOGO 的
>   `SANDBOX_MANAGER_URL` / `SANDBOX_MANAGER_TOKEN`（见 §4 第 1 步，MOGO `task_audit.py:57` 已用此名）。
> - 字段名：movo 用 `instance.get("main_id")`；MOGO `models.py` 用 `tenant_id`（`models.py:64`）。
> - host 子进程开关 env：movo `MOVO_DSH_PLUGIN_CHILD` → 改为 MOGO 对应 env（§8 开放问题 3 关联）。
> - 保留工具名清单 `DSH_CODE_RESERVED_TOOL_NAMES`：MOGO 需在 `official-host/tool-name-policy.mjs`
>   确认与 dsh 0.2.2-rc.5 一致（§8 开放问题 3）。

### A.1 host · `deferred-plugin-registry.mjs`（MOGO 无此文件，需新建）

```javascript
import { DSH_CODE_RESERVED_TOOL_NAMES } from './official-host/tool-name-policy.mjs'

export function deferredToolOwners(plugins, occupied = []) {
  const candidates = new Map()
  const blocked = new Set([...DSH_CODE_RESERVED_TOOL_NAMES, ...occupied])
  for (const plugin of plugins ?? []) {
    for (const tool of plugin.deferred_tool_contracts ?? []) {
      if (blocked.has(tool.name)) continue
      const matches = candidates.get(tool.name) ?? []
      matches.push({ plugin, tool })
      candidates.set(tool.name, matches)
    }
  }
  return [...candidates.values()].filter(matches => matches.length === 1).map(matches => matches[0])
}
```

> 语义：对每个 `deferred_tool_contracts` 工具名，只在**唯一 owner**（`matches.length===1`）
> 时返回；跨插件重名即全部丢弃（fail-closed，不静默吞掉冲突）。

### A.2 host · `deferred-plugin-tools.mjs`（MOGO 无此文件，需新建）

```javascript
import { createHash, randomUUID } from 'node:crypto'
import { scopeOf } from '@deepseek-ai/dsh-scope'
import { validateJsonSchemaValue } from '@deepseek-ai/dsh-tools'
import { deferredToolOwners } from './deferred-plugin-registry.mjs'

export const DEFERRED_PLUGIN_PREFIX = 'deferred-plugin:'

export function registerDeferredTools(ctx, plugins, invoke) {
  if (!plugins?.length) return () => {}
  if (!invoke) throw new Error('Deferred plugin executor is unavailable')
  const unregister = deferredToolOwners(plugins, ctx.tools.schemas().map(tool => tool.name)).map(({ plugin, tool }) =>
    ctx.tools.register({
      name: tool.name,
      description: tool.description,
      parameters: tool.schema,
      output: { schema: {}, render: (_args, value) => value.content },
      timeoutMs: 180_000,          // ← 开放问题 4：MOGO 是否改读 catalog timeout_ms
      execute: async (args, exec) => {
        if (validateJsonSchemaValue(tool.schema, args, 'arguments').length) {
          throw new Error('Invalid deferred plugin tool arguments')
        }
        const result = await invoke(plugin, tool.name, args, exec)
        for (const context of result.additionalContexts ?? []) exec.deferContext(context)
        if (result.concluded) exec.concludeTurn()
        return { content: result.content }
      },
    }))
  return () => unregister.reverse().forEach(dispose => dispose())
}

export async function invokeDeferredTool(pool, prepareProfile, body, plugin, name, args, execution) {
  const { signal, context, operation } = execution
  signal?.throwIfAborted()
  const { runtimePlacement, deferredPlugins, ...profile } = body.modelProfile
  const { deferred_tool_contracts, ...declaration } = plugin
  const key = createHash('sha256').update(JSON.stringify([body.isolationKey, plugin.installation_id])).digest('hex')
  const isolationKey = DEFERRED_PLUGIN_PREFIX + key
  const modelProfile = await prepareProfile({ ...profile, plugins: [declaration] })
  const runtime = pool.findByIsolation(isolationKey) ?? await pool.create({ ...body, isolationKey, modelProfile })
  pool.get(runtime.runtimeId).profile = modelProfile
  signal?.throwIfAborted()
  return await pool.callDeferredTool(runtime.runtimeId, { name, args, context, operation }, signal)
}

export async function executeDeferredTool(ctx, agent, name, args, signal) {
  if (!ctx.tools.executable(name, scopeOf(agent.ctx))) throw new Error('Deferred plugin tool is unavailable')
  const batch = await ctx.tools.execute({
    agent,
    signal,
    calls: [{ type: 'tool-call', id: randomUUID(), name, arguments: JSON.stringify(args) }],
  })
  const result = batch.results[0]?.result
  if (!result || result.isError) throw new Error(result?.error?.message || 'Deferred plugin tool failed')
  return { content: result.content, additionalContexts: batch.additionalContexts, concluded: batch.concluded }
}
```

### A.3 host · `callDeferredTool` 三处挂载点（MOGO 三处均缺，需各加）

**(a) `container-plugin-runtime.mjs`** —— MOGO 现有 `ContainerPluginRuntimePool`
有 `create`/`findByIsolation`，需补 `callDeferredTool`（movo 原文 :181）：

```javascript
  async callDeferredTool(runtimeId, body, signal) {
    const entry = this.get(runtimeId)
    if (!entry) throw new Error('Deferred plugin Runtime is unavailable')
    const root = `/v1/runtimes/${runtimeId}`
    const sessionId = randomUUID()
    return await this.#reaper.use(entry, async () => {
      await requestJson(entry, 'POST', `${root}/trusted-session`, {
        sessionId, ...body.context,
      })
      try {
        const result = await requestJson(entry, 'POST', `${root}/sessions/${sessionId}/deferred-tool`, body, signal)
        return result.value
      } finally {
        await requestJson(entry, 'DELETE', `${root}/sessions/${sessionId}`).catch(() => {})
      }
    })
  }
```

**(b) `kernel-runtime.mjs`** —— 需补（movo 原文 :520）；并在 `dispose` 里释放
`this.#deferredToolDispose`（movo `dispose` 已有 `this.#deferredToolDispose?.()`）：

```javascript
  async callDeferredTool(sessionId, name, args, signal, operation = "tool") {
    return executePluginInvocation(this.#ctx, this.#requireAgent(sessionId),
      this.modelProfile?.plugins, name, args, signal, operation)
  }
```

> 注意：`executePluginInvocation` 是 movo host 内部既有函数，MOGO 若已有等价
> 插件调用桥接（`managed-plugin-bridge.mjs` 的 `ManagedPluginBridge`）则复用，否则一并 port。

**(c) `runtime-http-server.mjs`** —— 需补 `deferred-tool` 路由（movo 原文 :245-253）：

```javascript
      if (request.method === 'POST' && parts[5] === 'deferred-tool' && parts.length === 6 &&
          process.env.MOVO_DSH_PLUGIN_CHILD === '1' &&   // ← 改为 MOGO 对应 env
          runtime.isolationKey.startsWith(DEFERRED_PLUGIN_PREFIX)) {
        const controller = new AbortController()
        response.once('close', () => controller.abort())
        const { name, args, operation } = await readJson(request)
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(120_000)])
        return sendJson(response, 200, { value: await runtime.callDeferredTool(sessionId, name, args, signal, operation) })
      }
```

### A.4 数据面 · `runtime_policy.py`（MOGO `execution_isolation/` 无此文件，需新建）

```python
"""Resolve server Runtime placement from the sandbox control plane."""

import os
from time import monotonic

import httpx

_confirmed: dict[str, tuple[float, bool]] = {}


async def uses_on_demand_runtime() -> bool:
    # ← 移植改 env 名为 MOGO 的 SANDBOX_MANAGER_URL / SANDBOX_MANAGER_TOKEN
    base = os.environ.get("MOVO_SANDBOX_MANAGER_URL", "").strip().rstrip("/")
    token = os.environ.get("MOVO_SANDBOX_MANAGER_TOKEN", "")
    if not base or not token:
        return False
    started = monotonic()
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            response = await client.get(f"{base}/v1/settings", headers={"Authorization": f"Bearer {token}"})
            response.raise_for_status()
            mode = response.json().get("runtime_mode")
            if mode in ("on_demand", "forced") and started >= _confirmed.get(base, (0, False))[0]:
                _confirmed[base] = (started, mode == "on_demand")
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    return _confirmed.get(base, (0, False))[1]
```

> 语义：2s 超时，查询失败/未知值 → 返回 `False`（全量 eager，fail-closed，与现状一致）；
> `_confirmed` 单调推进，避免每次 turn 都打控制面（性能关键）。

### A.5 数据面 · `selected_plugin_scope.py`（MOGO 无此文件，需新建）

```python
"""Authorize explicit plugin invocations before choosing a Runtime profile."""

from .plugin_skill_selection import PREFIX as SKILL_PREFIX, require_plugin_skill
from .plugin_command_selection import PREFIX as COMMAND_PREFIX, require_plugin_command


async def selected_plugin_scope(tenant_id, user_id, skill_id=None, command_id=None):
    if command_id and command_id.startswith(COMMAND_PREFIX):
        plugin, _ = await require_plugin_command(
            tenant_id=tenant_id, user_id=user_id, selected_id=command_id,
        )
        return {"selected_plugin_id": plugin["installation_id"]}
    if skill_id and skill_id.startswith(SKILL_PREFIX):
        plugin, _ = await require_plugin_skill(
            tenant_id=tenant_id, user_id=user_id, selected_id=skill_id,
        )
        return {"selected_plugin_id": plugin["installation_id"]}
    return {}
```

> MOGO 已有 `plugin_command_selection.py`（`require_plugin_command`，见
> 偏好方案 §3 核实）；`plugin_skill_selection.py` 需确认 MOGO 是否存在，无则一并 port。

### A.6 数据面 · `plugin_placement.py`（MOGO 无此文件，需新建；产出契约）

```python
"""Separate declared plugin capabilities from their on-demand execution."""

from collections.abc import Mapping

RESERVED_TOOL_NAMES = frozenset("""
    bash read write edit glob grep job_output job_list job_kill skill
    ask_user_question web_search web_fetch read_image present todo_write get_goal
    create_goal update_goal send_message interrupt_agent list_agents workflow ralph
    exit_plan_mode subagent subagent_fork run_code
""".split())


def deferred_tool_contracts(capabilities: Mapping, names: list, requirements: Mapping) -> list:
    """Publish only verified unique contracts; never load a plugin to fill gaps during chat."""
    contracts = capabilities.get("toolContracts") or []
    result = []
    for name in names:
        if name in RESERVED_TOOL_NAMES:
            continue
        matches = [item for item in contracts if isinstance(item, dict) and item.get("name") == name]
        if len(matches) == 1 and isinstance(matches[0].get("description"), str) and isinstance(matches[0].get("schema"), dict):
            result.append(matches[0])
    return result
```

> 供 `plugins.py::list_enabled` 调用，往插件行塞 `deferred_tool_contracts` 字段
> （§4 第 2 步 ①）。`requirements` 参数 movo 传 `tool_requirements(...)`，MOGO 若无则传空。

### A.7 数据面 · `compiler.py` 插件分流段（MOGO `compiler.py:33-95` 无此逻辑，需插入）

```python
        plugins = await self._plugin_catalog.list_enabled(tenant_id, user_id) if self._plugin_catalog else ()
        on_demand = bool(user_id) and await uses_on_demand_runtime()          # ← A.4
        selected_plugin = None
        if selected_plugin_id:                                                # ← compile() 新增入参
            selected_plugin = next((p for p in plugins if p["installation_id"] == selected_plugin_id), None)
            if selected_plugin is None:
                raise PermissionError("Selected plugin is unavailable")
        deferred_plugins = plugins if conversation and on_demand and selected_plugin is None else ()
        if selected_plugin is not None:
            plugins = (selected_plugin,)
        elif conversation and on_demand:
            plugins = ()
        plugins = tuple({key: value for key, value in plugin.items()
                         if key not in {"standalone_ui_candidate", "deferred_tool_contracts"}}
                        for plugin in plugins)
        ...
        # payload 组装后：
        if not plugins and on_demand:
            payload["runtime_placement"] = "enterprise-host"
        if deferred_plugins:
            payload["deferred_plugins"] = deferred_plugins
        if plugins:
            payload["plugins"] = plugins
            payload["plugin_versions"] = plugin_versions(plugins)
```

### A.8 数据面 · `models.py` 字段 + `host_payload` 下发（MOGO 需补）

```python
    # 字段（放在 plugins 旁）：
    deferred_plugins: tuple[dict[str, object], ...] = ()
    # execution_payload 的 additive_fields 加入 "deferred_plugins"
    # host_payload 内（plugins 下发段旁）：
    if self.deferred_plugins:
        if any(item.get("archive_id") for item in self.deferred_plugins):
            if not plugin_gateway_url:
                raise ValueError("Plugin archive Profile has no gateway")
            payload["pluginGatewayUrl"] = plugin_gateway_url
        payload["deferredPlugins"] = [dict(item) for item in self.deferred_plugins]
```

### A.9 可移植测试（movo `tests/dsh_runtime/test_model_profile_step3.py` 关键断言）

```python
# L127 断言字段存在；L425/451/457/464 三态：
def test_all_plugin_combinations_are_deferred_without_package_declarations(monkeypatch):
    ...
    assert len(lazy.deferred_plugins) == 3          # on_demand + 无 selection：全量 deferred
    assert selected.deferred_plugins == ()          # 有 selection：只 eager 选中，无 deferred
    assert forced.deferred_plugins == ()            # forced：全 eager，无 deferred
```

> 移植时补 MOGO 侧零回归断言：`on_demand=False`（`runtime_mode=off`）时
> `deferred_plugins == ()` 且 `plugins` 与现状逐字段一致。
