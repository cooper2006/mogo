import { createServer } from 'node:http'

import { validBearerToken, assertSecureHost } from './host-auth.mjs'
import { HOST_STATES, runtimeHealth } from './host-protocol.mjs'
import { readBody, readJson, routeParts, sendJson } from './http-utils.mjs'
import { createDirectory, DirectoryBrowseError, ensureWorkspaceRoot, listDirectory } from './directory-browser.mjs'
import {
  findOwner,
  findOwnerByIsolation,
  forwardRequest,
  HOP_HEADER,
  parsePeers,
  shouldForward,
} from './replica-forward.mjs'
import { RuntimeManager } from './runtime-manager.mjs'
import { readCompletedHistory } from './mogo-session-handoff.mjs'
import { requiresIsolatedRuntime, usesEnterpriseHost } from './runtime-placement.mjs'
import { invokeDeferredTool, DEFERRED_PLUGIN_PREFIX } from './deferred-plugin-tools.mjs'
import { sealSeed } from './session-seed.mjs'
import { IsolatedPluginRuntimePool } from './isolated-plugin-runtime.mjs'
import { ContainerPluginRuntimePool } from './container-plugin-runtime.mjs'
import { admitSessionBody } from './session-admission.mjs'
import { handleCuaRuntimeRoute } from './desktop-native/cua-http-routes.mjs'
import { PluginArchiveMaterializer } from './plugin-archive-materializer.mjs'
import { PluginHistoryMaterializer } from './plugin-history-materializer.mjs'
import { proxyPluginUiSocket, rejectUpgrade } from './plugin-ui-websocket.mjs'

const DRAIN_WAIT_MS = 30_000

export class RuntimeHttpServer {
  #server
  #manager
  #isolated
  #pluginArchives
  #pluginHistory
  #started = false
  #state = HOST_STATES.ready
  #draining = false
  #peers = []
  #selfUrl = ''
  #upgradeSockets = new Set()

  constructor({ host = '127.0.0.1', port = 0, storageRoot, authToken = '', instanceId = '', peers = '', selfUrl = '' }) {
    if (!Number.isInteger(port) || port < 0 || port > 65535) throw new TypeError('port must be an integer from 0 to 65535')
    if (authToken && authToken.length < 32) throw new TypeError('authToken must contain at least 32 characters')
    assertSecureHost(host, authToken)
    this.host = host
    this.port = port
    this.authToken = authToken
    this.instanceId = instanceId || process.env.DSH_INSTANCE_ID || ''
    // Cross-replica hand-off (§方案 1). DSH_RUNTIME_PEERS is the pool's own
    // membership list, used only to locate the replica that holds a runtime
    // when the sticky LB hands us a request we cannot serve.
    this.#selfUrl = selfUrl || process.env.DSH_RUNTIME_SELF_URL || ''
    this.#peers = parsePeers(peers || process.env.DSH_RUNTIME_PEERS || '', this.#selfUrl)
    this.#isolated = process.env.MOGO_SANDBOX_MANAGER_URL
      ? new ContainerPluginRuntimePool({
          managerUrl: process.env.MOGO_SANDBOX_MANAGER_URL,
          managerToken: process.env.MOGO_SANDBOX_MANAGER_TOKEN,
        })
      : new IsolatedPluginRuntimePool(storageRoot)
    this.#manager = new RuntimeManager({
      storageRoot,
      idleMs: this.#isolated.idleMs,
      readIdleMs: this.#isolated instanceof ContainerPluginRuntimePool ? () => this.#isolated.idleMs : undefined,
    })
    this.#pluginArchives = new PluginArchiveMaterializer(storageRoot)
    this.#pluginHistory = new PluginHistoryMaterializer(storageRoot)
    this.#server = createServer((request, response) => {
      if (request.url?.startsWith('/v1/sandbox-relay/')) {
        if (typeof this.#isolated.relay !== 'function') {
          sendJson(response, 404, { error: { code: 'not_found' } })
          return
        }
        this.#isolated.relay(request, response).catch(error => {
          if (!response.headersSent) sendJson(response, 502, { error: { code: 'relay_failed', message: String(error) } })
          else response.destroy(error)
        })
        return
      }
      if (!validBearerToken(request.headers.authorization, this.authToken)) {
        response.setHeader('www-authenticate', 'Bearer realm="askai-dsh-runtime"')
        sendJson(response, 401, { error: { code: 'unauthorized', message: 'valid runtime bearer token required' } })
        return
      }
      this.#dispatch(request, response).catch(error => {
        // A hand-off may have already relayed a response before a later error
        // surfaced; writing again would trip ERR_HTTP_HEADERS_SENT and kill
        // the process. Only answer when nothing has been sent yet.
        if (response.destroyed || response.writableEnded) return
        if (response.headersSent) { response.destroy(error); return }
        sendJson(response, 400, {
          error: {
            code: 'kernel_request_failed',
            message: error instanceof Error ? error.message : String(error),
          },
        })
      })
    })
    // 插件面板的 WebSocket（/api/remote.mux）走 upgrade 通道：
    // 父进程只做握手转发，端点白名单由真正持有 DSH web 平面服务的运行时执行。
    this.#server.on('upgrade', (request, socket, head) => {
      this.#upgradeSockets.add(socket)
      socket.once('close', () => this.#upgradeSockets.delete(socket))
      if (!validBearerToken(request.headers.authorization, this.authToken)) {
        rejectUpgrade(socket, 401)
        return
      }
      const match = /^\/v1\/runtimes\/([^/]+)\/plugin-ui\/([^/]+)\/api\/remote\.mux$/.exec(
        new URL(request.url, 'http://runtime-host.local').pathname,
      )
      const nativeMatch = /^\/v1\/runtimes\/([^/]+)\/native-ui\/api\/remote\.mux$/.exec(
        new URL(request.url, 'http://runtime-host.local').pathname,
      )
      if (nativeMatch) {
        const runtime = this.#manager.findByRuntimeId(nativeMatch[1])
        if (runtime === undefined) { rejectUpgrade(socket); return }
        request.url = '/api/remote.mux'
        runtime.proxyNativeUpgrade(request, socket, head)
          .catch(() => { if (!socket.destroyed && !socket.writableEnded) rejectUpgrade(socket) })
        return
      }
      if (!match) { rejectUpgrade(socket); return }
      const [, runtimeId, pluginId] = match
      const isolated = this.#isolated.get(runtimeId)
      if (isolated !== undefined) {
        if (typeof this.#isolated.upgradeTarget !== 'function') { rejectUpgrade(socket); return }
        proxyPluginUiSocket(request, socket, head, this.#isolated.upgradeTarget(isolated, request.url))
        return
      }
      const runtime = this.#manager.findByRuntimeId(runtimeId)
      if (runtime === undefined) { rejectUpgrade(socket); return }
      // 面板侧只认 /api/remote.mux 这一个流入口。
      request.url = '/api/remote.mux'
      runtime.proxyPluginUiUpgrade(decodeURIComponent(pluginId), request, socket, head)
        .catch(() => { if (!socket.destroyed && !socket.writableEnded) rejectUpgrade(socket) })
    })
  }

  async start() {
    if (this.#started) return this.address()
    await this.#manager.probe()
    // Bring up the browsable workspace root early: a misconfigured
    // MOGO_WORKSPACE_ROOT (e.g. on the read-only root filesystem) then shows up
    // in the startup logs instead of only when the first browser request fails.
    // Non-fatal — the rest of the host must keep serving even if browsing is down.
    try {
      const root = await ensureWorkspaceRoot()
      console.log(`[directory-browser] workspace root ready at ${root}`)
    } catch (error) {
      console.warn(`[directory-browser] workspace root unavailable: ${error instanceof Error ? error.message : String(error)}`)
    }
    await new Promise((resolvePromise, reject) => {
      const onError = error => reject(error)
      this.#server.once('error', onError)
      this.#server.listen(this.port, this.host, () => {
        this.#server.off('error', onError)
        resolvePromise()
      })
    })
    this.#started = true
    return this.address()
  }

  address() {
    const address = this.#server.address()
    if (address === null || typeof address === 'string') throw new Error('DSH Runtime Host is not listening')
    return { host: this.host, port: address.port }
  }

  async stop() {
    if (!this.#started) return
    this.#started = false
    // R1 two-phase shutdown: first drain (stop accepting new work, let
    // in-flight turns finish up to a bound) so a rolling upgrade no longer
    // force-cancels active sessions; then close connections and dispose.
    await this.#drain()
    const closed = new Promise(resolvePromise => this.#server.close(() => resolvePromise()))
    await this.#isolated.disposeAll()
    await this.#manager.disposeAll()
    this.#server.closeAllConnections()
    // 升级过的连接不再由 HTTP server 跟踪，closeAllConnections 不会碰它们；
    // 不显式销毁会拖住关闭流程。
    for (const socket of this.#upgradeSockets) socket.destroy()
    this.#upgradeSockets.clear()
    await closed
  }

  // Phase 1 of shutdown: reject new work, wait for in-flight turns to settle.
  async #drain() {
    if (this.#draining) return
    this.#draining = true
    this.#state = HOST_STATES.draining
    await this.#manager.whenSessionsIdle({ intervalMs: 200, timeoutMs: DRAIN_WAIT_MS })
    // Any session still busy after the timeout is disposed in phase 2; its
    // state is persisted so a later resume can recover it.
  }

  // Explicit drain trigger (R1): operations or the container's preStop hook
  // can call POST /drain to start draining without killing the process,
  // e.g. to let an active turn finish before a planned restart.
  async #drainNow() {
    await this.#drain()
  }

  get state() {
    return this.#state
  }

  /**
   * Relay a runtime-scoped request this replica cannot serve to the replica
   * that holds the runtime. Returns the response, or null when no peer holds
   * it (caller then falls through to the local "runtime not found" error, so
   * a genuinely unknown runtime still fails honestly).
   */
  async #handOff({ request, response, runtimeId, parts, query, body }) {
    const path = `/${parts.join('/')}`
    if (!shouldForward({ request, selfUrl: this.#selfUrl, path })) return null
    if (this.#peers.length === 0) return null

    const authorization = request.headers.authorization ?? ''
    let targetParts = parts
    // Prefer the isolation key: it is carried on every runtime/session call
    // and stays valid after a replica restart, whereas the runtime id changes
    // when chat-api rebuilds the binding.
    const isolationKey = request.headers['x-isolation-key']
    let target = null
    if (typeof isolationKey === 'string' && isolationKey !== '') {
      target = await findOwnerByIsolation({
        peers: this.#peers,
        isolationKey,
        authorization,
        instanceId: this.instanceId,
        selfUrl: this.#selfUrl,
      })
      if (target && target.runtimeId !== runtimeId) {
        // The owning replica minted its own runtime id; rewrite the path so
        // the peer serves its own runtime rather than the stale id.
        targetParts = parts.slice()
        targetParts[2] = target.runtimeId
      }
    }
    if (target === null) {
      target = await findOwner({
        peers: this.#peers,
        runtimeId,
        authorization,
        instanceId: this.instanceId,
        selfUrl: this.#selfUrl,
      })
    }
    if (target === null) return null

    const search = query.toString() === '' ? '' : `?${query.toString()}`
    const hops = Number.parseInt(request.headers[HOP_HEADER] ?? '0', 10) || 0
    // A peer that is draining refuses new sessions (R1 drain guard). That is
    // correct for the peer, but relaying its 503 to the caller would fail a
    // request another replica could still serve — so try the next owner.
    const attempted = new Set()
    while (target !== null) {
      attempted.add(target.url)
      let targetTargetParts = targetParts
      if (target.runtimeId && target.runtimeId !== runtimeId) {
        targetTargetParts = parts.slice()
        targetTargetParts[2] = target.runtimeId
      }
      const result = await forwardRequest({
        targetUrl: target.url,
        request,
        path: `/${targetTargetParts.join('/')}`,
        search,
        hops,
        body,
      })
      const draining = result.status === 503
        && result.body?.error?.code === 'service_draining'
      if (!draining || result.forwarded === false) {
        if (result.forwarded) {
          response.setHeader('x-dsh-forwarded-to', target.instanceId ?? target.url)
        }
        return sendJson(response, result.status, result.body)
      }
      target = await this.#nextTarget({ peers: this.#peers, attempted, isolationKey, runtimeId, authorization })
    }
    return null
  }

  /** Find another peer that holds the runtime, skipping already-tried ones. */
  async #nextTarget({ peers, attempted, isolationKey, runtimeId, authorization }) {
    const remaining = peers.filter(peer => !attempted.has(peer))
    if (remaining.length === 0) return null
    if (typeof isolationKey === 'string' && isolationKey !== '') {
      const byKey = await findOwnerByIsolation({
        peers: remaining,
        isolationKey,
        authorization,
        instanceId: this.instanceId,
        selfUrl: this.#selfUrl,
      })
      if (byKey) return byKey
    }
    return findOwner({
      peers: remaining,
      runtimeId,
      authorization,
      instanceId: this.instanceId,
      selfUrl: this.#selfUrl,
    })
  }

  async #dispatch(request, response) {
    const { parts, query } = routeParts(request)
    if (request.method === 'GET' && parts.join('/') === 'health') {
      // /health stays 200 while draining so the sticky LB does not evict the
      // replica mid-turn; the state field is the signal for operators and for
      // chat-api's aggregation to treat the replica as unavailable for new
      // work.
      return sendJson(response, 200, runtimeHealth(
        [...this.#manager.inventory(), ...this.#isolated.inventory()],
        this.instanceId, this.#state,
      ))
    }
    if (request.method === 'POST' && parts.join('/') === 'drain') {
      await this.#drainNow()
      return sendJson(response, 200, {
        state: this.#state,
        activeSessions: this.#manager.activeSessionCount(),
      })
    }
    // Drain guard: once the host is draining it must not take on new work.
    // Existing sessions keep their in-flight turns (send/resume/cancel/
    // events) so a rolling upgrade never force-cancels them; only new
    // runtimes, new sessions and new workspaces are refused.
    if (this.#state === HOST_STATES.draining && request.method === 'POST') {
      const path = parts.join('/')
      if (path === 'v1/runtimes'
        || /^v1\/runtimes\/[^/]+\/sessions$/.test(path)
        || /^v1\/runtimes\/[^/]+\/workspaces$/.test(path)) {
        return sendJson(response, 503, {
          error: { code: 'service_draining', message: `host is draining; new work is not accepted on ${path}` },
          instanceId: this.instanceId,
        })
      }
    }
    if (request.method === 'POST' && parts.join('/') === 'v1/plugin-archives/materialize') {
      const body = await readJson(request)
      const spec = await this.#pluginArchives.materialize(body)
      return sendJson(response, 200, { spec })
    }
    // Directory browsing for the pure-web client: it lists one level of the
    // browsable workspace root so the browser can drive a directory picker
    // the way the DSH desktop drives its native OS chooser.
    if (parts[0] === 'v1' && parts[1] === 'directories') {
      try {
        if (request.method === 'GET' && parts.length === 2) {
          const listing = await listDirectory(query.get('path') || undefined)
          return sendJson(response, 200, listing)
        }
        if (request.method === 'POST' && parts.length === 2) {
          const body = await readJson(request)
          const created = await createDirectory(body.path, body.name)
          return sendJson(response, 201, { path: created })
        }
      } catch (error) {
        if (error instanceof DirectoryBrowseError) {
          return sendJson(response, 400, {
            error: { code: error.code, message: error.message, path: error.path },
          })
        }
        throw error
      }
    }
    if (request.method === 'POST' && parts.join('/') === 'v1/runtimes') {
      const body = await readJson(request)
      body.modelProfile = await this.#pluginArchives.prepareProfile(body.modelProfile)
      const needsPersonalRuntime = requiresIsolatedRuntime(body.modelProfile)
      const runtime = needsPersonalRuntime && process.env.MOGO_DSH_PLUGIN_CHILD !== '1'
        ? await this.#isolated.create(body)
        : await this.#manager.create(body, {
          invokeDeferredTool: this.#isolated instanceof ContainerPluginRuntimePool
            ? (plugin, name, args, execution) => invokeDeferredTool(
              this.#isolated, profile => this.#pluginArchives.prepareProfile(profile),
              { ...body, modelProfile: execution.modelProfile }, plugin, name, args, execution,
            )
            : undefined,
        })
      const health = runtimeHealth([], this.instanceId, this.#state)
      return sendJson(response, 201, {
        runtimeId: runtime.runtimeId,
        kernel: health.kernel,
        kernelVersion: health.version,
        protocolVersion: health.protocolVersion,
        instanceId: health.instanceId,
        profileVersion: runtime.profileVersion,
        isolationKey: runtime.isolationKey,
      })
    }
    if (request.method === 'GET' && parts.join('/') === 'v1/runtimes') {
      const isolationKey = query.get('isolationKey')
      if (isolationKey === null) return sendJson(response, 200, { runtimes: [...this.#manager.inventory(), ...this.#isolated.inventory()] })
      const runtime = this.#manager.findByIsolation(isolationKey) ?? this.#isolated.findByIsolation(isolationKey)
      return sendJson(response, 200, { runtime: runtime === undefined ? null : this.#manager.describe(runtime) })
    }
    if (parts[0] !== 'v1' || parts[1] !== 'runtimes' || parts[2] === undefined) {
      return sendJson(response, 404, { error: { code: 'not_found', message: 'route not found' } })
    }
    const runtimeId = parts[2]
    const isolated = this.#isolated.get(runtimeId)
    if (isolated !== undefined) {
      if (['trusted-session', 'seed-export'].includes(parts[3])) {
        return sendJson(response, 404, { error: { code: 'not_found' } })
      }
      if (request.method === 'DELETE' && parts.length === 3) {
        await this.#isolated.dispose(runtimeId, { purge: query.get('purge') === '1' })
        return sendJson(response, 200, { disposed: true })
      }
      if (request.method === 'POST' && parts[3] === 'sessions' && parts.length === 4) {
        const body = await admitSessionBody(await readJson(request), this.#seedSource())
        return sendJson(response, 201, await this.#isolated.createSession(isolated, body))
      }
      return await this.#isolated.forward(isolated, request, response)
    }
    // Runtime-ownership probe used by cross-replica hand-off: answers for the
    // runtime itself (not a session), so a peer can be located before any
    // session exists there. Always 200 so probing never stops early.
    if (request.method === 'GET' && parts[3] === 'holds' && parts.length === 4) {
      const local = this.#manager.findByRuntimeId(runtimeId)
      return sendJson(response, 200, {
        holds: local !== undefined,
        instanceId: this.instanceId,
        runtimeId,
      })
    }
    if (request.method === 'DELETE' && parts.length === 3) {
      await this.#manager.dispose(runtimeId, { purge: query.get('purge') === '1' })
      return sendJson(response, 200, { disposed: true })
    }
    // Cross-replica session probes (§12.4) run *before* the runtime is
    // resolved: a replica that does not hold the runtime must answer
    // "owned: false" (B) or "seed: null" (A) instead of 400 "runtime not
    // found", otherwise the pool-wide probe stops at the first replica it
    // asks.
    if (parts[3] === 'sessions' && parts[4] !== undefined) {
      const sessionId = decodeURIComponent(parts[4])
      if (request.method === 'GET' && parts[5] === 'owner' && parts.length === 6) {
        const local = this.#manager.findByRuntimeId(runtimeId)
        return sendJson(response, 200, {
          owned: local !== undefined && local.ownsSession(sessionId),
          instanceId: this.instanceId,
          runtimeId,
          sessionId,
        })
      }
      if (request.method === 'GET' && parts[5] === 'export-seed' && parts.length === 6) {
        const local = this.#manager.findByRuntimeId(runtimeId)
        if (local === undefined) {
          return sendJson(response, 404, { seed: null, instanceId: this.instanceId })
        }
        try {
          const seed = await local.exportCompletedSeed(sessionId)
          return sendJson(response, 200, sealSeed(
            this.authToken,
            this.instanceId,
            sessionId,
            seed,
          ))
        } catch (error) {
          if (/session is not live/.test(String(error))) {
            return sendJson(response, 404, { seed: null, instanceId: this.instanceId })
          }
          throw error
        }
      }
    }
    let runtime = this.#manager.findByRuntimeId(runtimeId)
    if (runtime === undefined) {
      // The sticky LB handed this request to a replica that does not hold the
      // runtime. That happens when consistency-hash membership changes (most
      // visibly while a replica restarts). Instead of failing the caller with
      // 400 "runtime not found", locate the owning replica and relay the
      // request — the client then sees a normal answer across the remap.
      //
      // The body is buffered first: the hand-off may need it, and if no owner
      // exists the local path still has to parse it. Reading the stream twice
      // is impossible, so both paths share one buffer.
      const buffered = await readBody(request)
      const handoff = await this.#handOff({ request, response, runtimeId, parts, query, body: buffered })
      if (handoff !== null) return handoff
      request._bufferedBody = buffered
      runtime = this.#manager.get(runtimeId)
    }
    if (request.method === 'GET' && parts.length === 3) return sendJson(response, 200, this.#manager.describe(runtime))
    return this.#manager.handle(runtimeId, request,
      () => this.#dispatchRuntime(runtime, request, response, parts, query))
  }

  async #dispatchRuntime(runtime, request, response, parts, query) {
    const { runtimeId } = runtime
    if (request.method === 'GET' && parts.length === 4 && parts[3] === 'idle') {
      return sendJson(response, 200, { idle: await runtime.canRetire() })
    }
    // 插件前端面板：路径形如 /v1/runtimes/{runtimeId}/plugin-ui/{pluginId}/{path}，
    // 转发给该运行时内的插件 web 平面服务（路由白名单按插件声明校验）。
    if (parts[3] === 'plugin-ui' && parts[4] !== undefined) {
      const url = new URL(request.url, 'http://runtime-host.local')
      const prefix = `/v1/runtimes/${parts[2]}/plugin-ui/${parts[4]}`
      const path = `${url.pathname.slice(prefix.length) || '/'}${url.search}`
      return await runtime.proxyPluginUi(decodeURIComponent(parts[4]), path, request, response)
    }
    // 原生轨迹内嵌面：/v1/runtimes/{runtimeId}/native-ui/{path}，
    // 保留完整官方前端，代理层只放行只读接口。
    if (parts[3] === 'native-ui') {
      const url = new URL(request.url, 'http://runtime-host.local')
      const prefix = `/v1/runtimes/${parts[2]}/native-ui`
      const path = `${url.pathname.slice(prefix.length) || '/'}${url.search}`
      return await runtime.proxyNative(path, request, response)
    }
    // 插件面板需要看到该用户在同一租户下的历史会话：把旧 profile 的会话目录
    // 迁移到当前 profile，再尝试恢复。
    if (request.method === 'POST' && parts[3] === 'plugin-history' && parts[4] === 'hydrate' && parts.length === 5) {
      const body = await readJson(request)
      if (runtime.isolationKey !== `tenant:${body.tenantId}:profile:${body.targetProfileVersion}`) {
        throw new TypeError('plugin history target does not match runtime')
      }
      const result = await this.#pluginHistory.hydrate(body, {
        beforeReplace: sessionId => runtime.disposeSession(sessionId),
      })
      let resumeFailures = 0
      for (const sessionId of result.availableSessionIds) {
        try {
          await runtime.resumeSession(sessionId)
        } catch (error) {
          resumeFailures++
          console.warn('Plugin history session resume failed', { sessionId, error: String(error) })
        }
      }
      return sendJson(response, 200, { ...result, resumeFailures })
    }
    if (process.env.MOGO_DSH_PLUGIN_CHILD === '1' && request.method === 'POST' &&
        parts[3] === 'seed-export' && parts.length === 4) {
      const { sessionId, side } = await readJson(request)
      return sendJson(response, 200, { seed: await runtime.exportCompletedSeed(sessionId, side) })
    }
    if (process.env.MOGO_DSH_PLUGIN_CHILD === '1' && request.method === 'POST' &&
        parts[3] === 'trusted-session' && parts.length === 4) {
      const body = await admitSessionBody(await readJson(request), this.#seedSource(), { trusted: true })
      return sendJson(response, 201, await runtime.createSession(body))
    }
    if (parts[3] === 'cua') {
      return await handleCuaRuntimeRoute(request, response, runtime, parts.slice(4))
    }
    if (parts[3] === 'workspaces') {
      if (request.method === 'GET' && parts.length === 4) {
        return sendJson(response, 200, { workspaces: await runtime.listWorkspaces() })
      }
      if (request.method === 'POST' && parts.length === 4) {
        return sendJson(response, 201, await runtime.createWorkspace(await readJson(request)))
      }
      if (parts[4] !== undefined && request.method === 'PATCH' && parts.length === 5) {
        return sendJson(response, 200, await runtime.renameWorkspace(decodeURIComponent(parts[4]), await readJson(request)))
      }
      if (parts[4] !== undefined && request.method === 'DELETE' && parts.length === 5) {
        return sendJson(response, 200, await runtime.deleteWorkspace(decodeURIComponent(parts[4])))
      }
    }
    if (request.method === 'PUT' && parts[3] === 'model-credential' && parts.length === 4) {
      return sendJson(response, 200, runtime.refreshModelCredential(await readJson(request)))
    }
    if (request.method === 'PUT' && parts[3] === 'tool-credential' && parts.length === 4) {
      return sendJson(response, 200, runtime.refreshToolCredential(await readJson(request)))
    }
    if (request.method === 'POST' && parts[3] === 'sessions' && parts.length === 4) {
      const raw = await readJson(request)
      // code / desktop-native 的权限策略统一由 session-admission 的
      // codePermissionPolicy 校验（6e62f33c 引入）；此前遗留的“强制 workspace-write”块
      // 会拒绝合法的 danger-full-access+never 与 workspace-write+auto_review 组合。
      const body = await admitSessionBody(raw, this.#seedSource())
      return sendJson(response, 201, await runtime.createSession(body))
    }
    if (parts[3] === 'sessions' && parts[4] !== undefined) {
      const sessionId = decodeURIComponent(parts[4])
      if (request.method === 'POST' && parts[5] === 'governed-tool' && parts.length === 6) {
        const { name, args, permitId } = await readJson(request)
        if (typeof permitId !== 'string' || !/^[a-f0-9]{64}$/.test(permitId)) throw new Error('Invalid governance permit')
        const controller = new AbortController()
        response.once('close', () => controller.abort())
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(120_000)])
        return sendJson(response, 200, { value: await runtime.executeGovernedTool(sessionId, name, args, signal, permitId) })
      }
      // Deferred tool execution is admitted only in a plugin child Runtime,
      // for a Runtime whose isolation key is the derived deferred identity.
      if (request.method === 'POST' && parts[5] === 'deferred-tool' && parts.length === 6 &&
          process.env.MOGO_DSH_PLUGIN_CHILD === '1' &&
          runtime.isolationKey?.startsWith(DEFERRED_PLUGIN_PREFIX)) {
        const controller = new AbortController()
        response.once('close', () => controller.abort())
        const { name, args, operation, governancePermitId = '' } = await readJson(request)
        if (governancePermitId && !/^[a-f0-9]{64}$/.test(governancePermitId)) throw new Error('Invalid governance permit')
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(120_000)])
        return sendJson(response, 200, {
          value: await runtime.callDeferredTool(sessionId, name, args, signal, operation, governancePermitId),
        })
      }
      if (request.method === 'GET' && parts.length === 5) return sendJson(response, 200, await runtime.describeLiveSession(sessionId))
      if (request.method === 'GET' && parts[5] === 'context' && parts.length === 6) {
        return sendJson(response, 200, await runtime.contextUsage(sessionId))
      }
      // chat-api 插件安装器在安装前后各取一次 session 能力快照做差分；
      // 上游 runtime-http-server 有该路由，本地重构漏接导致安装报
      // "route not found"。能力快照由 kernel-runtime 的
      // managedSessionCapabilities 提供（sessionPluginCapabilities）。
      if (request.method === 'GET' && parts[5] === 'plugin-capabilities' && parts.length === 6) {
        return sendJson(response, 200, await runtime.managedSessionCapabilities(sessionId))
      }
      if (request.method === 'GET' && parts[5] === 'plugin-tool-contracts' && parts.length === 6 &&
          runtime.isolationKey?.startsWith('plugin-install-validation:')) {
        const { modelTools } = await runtime.upgradeContractInventory(sessionId)
        return sendJson(response, 200, { tools: modelTools })
      }
      if (request.method === 'POST' && parts[5] === 'resume') {
        const body = await readJson(request)
        return sendJson(response, 200, await runtime.resumeSession(sessionId, body.cursorFloor ?? 0, body.executionHost))
      }
      if (parts[5] === 'steering' && parts.length <= 7) {
        return runtime.steering(request,response,sessionId,parts[6],query)
      }
      if (request.method === 'POST' && parts[5] === 'compact' && parts.length === 6) {
        return sendJson(response, 202, await runtime.compact(sessionId))
      }
      if (request.method === 'POST' && parts[5] === 'plugin-command' && parts.length === 6) {
        const body = await readJson(request)
        return sendJson(response, 200, await runtime.executePluginCommand(sessionId, body.selectedId, body.line))
      }
      if (request.method === 'POST' && parts[5] === 'send') {
        return sendJson(response, 202, await runtime.send({ sessionId, ...await readJson(request) }))
      }
      if (request.method === 'POST' && parts[5] === 'cancel') {
        const body = await readJson(request)
        return sendJson(response, 202, await runtime.cancel(sessionId, body.cause ?? 'cancelled'))
      }
      if (request.method === 'GET' && parts[5] === 'events') {
        // O(1) attach probe for the chat-api turn runner: after a resume the
        // journal is rebuilt by resetFromSession (cursors renumbered from 1),
        // so the durable binding cursor may point inside reimported history.
        // The runner probes the CURRENT head before send and subscribes after
        // it, so only the new turn's events flow live.
        if (query.get('head_only') === '1' || query.get('headOnly') === '1') {
          return sendJson(response, 200, { head: runtime.headCursor(sessionId) })
        }
        const snapshot = query.has('steering_run') && runtime.recoveredTurn?.(sessionId,query.get('steering_run'))
        if (snapshot) return sendJson(response, 200, { events: snapshot, snapshot: true })
        return sendJson(response, 200, { events: runtime.events(sessionId, Number(query.get('after') ?? -1)) })
      }
      if (request.method === 'GET' && parts[5] === 'approvals' && parts.length === 6) {
        return sendJson(response, 200, { approvals: runtime.pendingApprovals(sessionId) })
      }
      if (request.method === 'GET' && parts[5] === 'questions' && parts.length === 6) {
        return sendJson(response, 200, { questions: runtime.pendingQuestions(sessionId) })
      }
      if (request.method === 'POST' && parts[5] === 'questions' && parts[6] !== undefined && parts[7] === 'answer') {
        const body = await readJson(request)
        return sendJson(response, 200, runtime.answerQuestion(
          sessionId, decodeURIComponent(parts[6]), body.answers,
        ))
      }
      if (request.method === 'POST' && parts[5] === 'approvals' && parts[6] !== undefined && parts[7] === 'decision') {
        const body = await readJson(request)
        return sendJson(response, 200, runtime.decideApproval(
          sessionId, decodeURIComponent(parts[6]), body.outcome, body.grantScope ?? 'once',
        ))
      }
      if (request.method === 'GET' && parts[5] === 'event-stream') {
        const writeEvent = event => response.write(`${JSON.stringify(event)}\n`)
        const subscription = runtime.subscribeEvents(sessionId, Number(query.get('after') ?? -1), writeEvent)
        response.writeHead(200, {
          'content-type': 'application/x-ndjson; charset=utf-8',
          'cache-control': 'no-cache, no-transform',
          connection: 'keep-alive',
          'x-accel-buffering': 'no',
        })
        for (const event of subscription.replay) writeEvent(event)
        const heartbeat = setInterval(() => {
          if (this.#manager.findByIsolation(runtime.isolationKey) !== runtime) {
            clearInterval(heartbeat)
            response.end()
            return
          }
          response.write('\n')
        }, 2_000)
        const cleanup = () => {
          clearInterval(heartbeat)
          subscription.unsubscribe()
        }
        request.once('close', cleanup)
        response.once('close', cleanup)
        return
      }
      if (request.method === 'DELETE' && parts.length === 5) {
        return sendJson(response, 200, await runtime.disposeSession(sessionId))
      }
    }
    if (usesEnterpriseHost(runtime.modelProfile) &&
        ['plugins', 'managed-plugins'].includes(parts[3]) && request.method !== 'GET') {
      return sendJson(response, 403, { error: { code: 'forbidden', message: 'plugin operations require an isolated Runtime' } })
    }
    if (parts[3] === 'plugins') {
      const body = request.method === 'GET' ? {} : await readJson(request)
      if (request.method === 'GET' && parts.length === 4) {
        return sendJson(response, 200, { plugins: runtime.pluginInventory() })
      }
      if (request.method === 'POST' && parts[4] === 'load') return sendJson(response, 200, await runtime.loadPlugin(body.specifier))
      if (request.method === 'POST' && parts[4] === 'probe') return sendJson(response, 200, await runtime.probePlugin(body.specifier))
      if (request.method === 'POST' && parts[4] === 'unload') return sendJson(response, 200, await runtime.unloadPlugin(body.specifier))
    }
    if (parts[3] === 'managed-plugins') {
      if (request.method === 'GET' && parts.length === 4) {
        return sendJson(response, 200, await runtime.managedPluginList())
      }
      const body = await readJson(request)
      if (request.method === 'POST' && parts[4] === 'inspect' && parts.length === 5) {
        return sendJson(response, 200, await runtime.managedPluginInspect(body.spec, body.registry))
      }
      if (request.method === 'POST' && parts[4] === 'manifest' && parts.length === 5) {
        return sendJson(response, 200, await runtime.managedPluginManifest(body.name))
      }
      if (request.method === 'POST' && parts[4] === 'install' && parts.length === 5) {
        return sendJson(response, 200, await runtime.managedPluginInstall(body.spec, body))
      }
      if (request.method === 'POST' && parts[4] === 'enable' && parts.length === 5) {
        return sendJson(response, 200, await runtime.managedPluginEnable(body.name, body.enabled))
      }
      if (request.method === 'POST' && parts[4] === 'remove' && parts.length === 5) {
        return sendJson(response, 200, await runtime.managedPluginRemove(body.name))
      }
    }
    return sendJson(response, 404, { error: { code: 'not_found', message: 'route not found' } })
  }

  #seedSource() {
    return {
      storageRoot: this.#manager.storageRoot,
      authToken: this.authToken,
      readCompletedHistory: (key, id, preset) => readCompletedHistory(this.#manager.storageRoot, key, id, preset),
      exportCompletedSeed: async (runtimeId, sessionId, side) => this.#isolated.get(runtimeId)
        ? await this.#isolated.exportCompletedSeed(runtimeId, sessionId, side)
        : await this.#manager.exportCompletedSeed(runtimeId, sessionId, side),
    }
  }
}
