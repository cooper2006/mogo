import assert from 'node:assert/strict'
import test from 'node:test'
import { WebSocket } from 'ws'
import { CdpBrowserServer } from './cdp_browser_server'
import { FakeSessionProvider } from './fake_cdp_targets'

class RpcWsClient {
  private nextId = 1
  private readonly pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>()
  readonly events: Array<{ sessionId?: string; method: string; params: Record<string, unknown> }> = []

  constructor(readonly ws: WebSocket) {
    ws.on('message', (raw) => {
      const msg = JSON.parse(String(raw)) as {
        id?: number
        sessionId?: string
        method?: string
        params?: Record<string, unknown>
        result?: unknown
        error?: { message: string }
      }
      if (typeof msg.id === 'number') {
        const entry = this.pending.get(msg.id)
        if (!entry) return
        this.pending.delete(msg.id)
        if (msg.error) entry.reject(new Error(msg.error.message))
        else entry.resolve(msg.result)
      } else if (msg.method) {
        this.events.push({ sessionId: msg.sessionId, method: msg.method, params: msg.params ?? {} })
      }
    })
  }

  call<T = Record<string, unknown>>(method: string, params?: Record<string, unknown>, sessionId?: string): Promise<T> {
    const id = this.nextId++
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject })
      this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }))
    })
  }
}

async function openWs(url: string): Promise<WebSocket> {
  const ws = new WebSocket(url)
  await new Promise<void>((resolve, reject) => {
    ws.once('open', () => resolve())
    ws.once('error', reject)
  })
  return ws
}

test('CdpBrowserServer enforces token auth, isolates concurrent sessions, and multiplexes flat CDP sessions', async () => {
  const provider = new FakeSessionProvider()
  const server = new CdpBrowserServer(provider)
  const endpoint = await server.start()

  try {
    await assert.rejects(() => openWs(`${endpoint.baseUrl}/cdp/session/alpha?token=wrong`))
    await assert.rejects(() => openWs(`${endpoint.baseUrl}/invalid/path?token=${endpoint.token}`))

    const wsAlpha = await openWs(server.sessionWsEndpoint('alpha'))
    const wsBeta = await openWs(server.sessionWsEndpoint('beta'))
    const alpha = new RpcWsClient(wsAlpha)
    const beta = new RpcWsClient(wsBeta)

    const alphaTargets = await alpha.call<{ targetInfos: Array<{ targetId: string; url: string }> }>('Target.getTargets')
    const betaTargets = await beta.call<{ targetInfos: Array<{ targetId: string; url: string }> }>('Target.getTargets')
    assert.equal(alphaTargets.targetInfos.length, 1)
    assert.equal(betaTargets.targetInfos.length, 1)
    assert.equal(alphaTargets.targetInfos[0]?.url, 'https://alpha.example.com')
    assert.equal(betaTargets.targetInfos[0]?.url, 'https://beta.example.com')

    await alpha.call('Target.setDiscoverTargets', { discover: true })
    await alpha.call('Target.setAutoAttach', { autoAttach: true, flatten: true, waitForDebuggerOnStart: true })

    const attachedEvt = alpha.events.find((evt) => evt.method === 'Target.attachedToTarget')
    assert.ok(attachedEvt, 'expected Target.attachedToTarget event')
    const flatSessionId = String(attachedEvt.params.sessionId)

    const navResult = await alpha.call<{ frameId: string }>(
      'Page.navigate',
      { url: 'https://www.xiaohongshu.com/explore' },
      flatSessionId,
    )
    assert.equal(navResult.frameId, 'main-frame')

    await alpha.call(
      'Input.dispatchMouseEvent',
      { type: 'mousePressed', x: 50, y: 60, button: 'left', clickCount: 1 },
      flatSessionId,
    )

    const alphaDriver = provider.sessions.get('alpha')![0]!
    assert.equal(alphaDriver.url(), 'https://www.xiaohongshu.com/explore')
    assert.ok(alphaDriver.commands.some(command => command.method === 'Input.dispatchMouseEvent'))
    assert.ok(alphaDriver.activations() >= 2)
    assert.equal(alphaDriver.isDebuggerAttached(), true)

    const created = await alpha.call<{ targetId: string }>('Target.createTarget', { url: 'https://example.org' })
    assert.ok(created.targetId)
    assert.equal((await alpha.call<{ targetInfos: unknown[] }>('Target.getTargets')).targetInfos.length, 2)
    assert.equal((await beta.call<{ targetInfos: unknown[] }>('Target.getTargets')).targetInfos.length, 1)

    await assert.rejects(() => alpha.call('Page.navigate', { url: 'file:///etc/hosts' }, flatSessionId))
    await assert.rejects(() => beta.call('Target.attachToTarget', { targetId: alphaDriver.targetId, flatten: true }))

    wsAlpha.close()
    wsBeta.close()
    const detachDeadline = Date.now() + 1_500
    while (alphaDriver.isDebuggerAttached() && Date.now() < detachDeadline) {
      await new Promise((r) => setTimeout(r, 20))
    }
    assert.equal(alphaDriver.isDebuggerAttached(), false)
  } finally {
    await server.close()
  }
})

test('CdpBrowserServer close finishes while clients are still connected', async () => {
  const provider = new FakeSessionProvider()
  const server = new CdpBrowserServer(provider)
  const endpoint = await server.start()
  const ws = await openWs(server.sessionWsEndpoint('alpha'))
  const clientClosed = new Promise<void>((resolve) => ws.once('close', () => resolve()))

  const deadline = Date.now() + 1_500
  await server.close()
  assert.ok(Date.now() < deadline, 'server close hung on an open client connection')
  await clientClosed
  assert.equal(endpoint.port > 0, true)
})

test('CdpBrowserServer does not leak an adapter when a client closes during attach', async () => {
  const provider = new FakeSessionProvider()
  const originalGetTarget = provider.getTarget.bind(provider)
  let releaseTarget: (() => void) | undefined
  let requestedResolve: (() => void) | undefined
  const requested = new Promise<void>((resolve) => { requestedResolve = resolve })
  provider.getTarget = async (sessionId, targetId) => {
    requestedResolve?.()
    await new Promise<void>((resolve) => { releaseTarget = resolve })
    return originalGetTarget(sessionId, targetId)
  }
  const server = new CdpBrowserServer(provider)
  await server.start()
  try {
    const ws = await openWs(server.sessionWsEndpoint('alpha'))
    const client = new RpcWsClient(ws)
    const attachPending = client.call('Target.attachToTarget', { targetId: 'alpha-tab-1', flatten: true })
    void attachPending.catch(() => {})
    await requested
    ws.close()
    releaseTarget?.()
    const adapters = (server as unknown as { adapters: Map<string, unknown> }).adapters
    const deadline = Date.now() + 1_500
    while ((adapters.size > 0 || !provider.sessions.get('alpha')?.[0]) && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 20))
    }
    assert.ok(provider.sessions.get('alpha')?.[0], 'expected target resolution to finish')
    assert.equal(adapters.size, 0, 'expected abandoned adapter to be pruned')
    assert.equal(provider.sessions.get('alpha')?.[0]?.isDebuggerAttached(), false)
  } finally {
    releaseTarget?.()
    await server.close()
  }
})
test('CdpBrowserServer binds tokens to sessionId and rejects cross-session or foreign-origin upgrades', async () => {
  const provider = new FakeSessionProvider()
  const server = new CdpBrowserServer(provider)
  const endpoint = await server.start()
  try {
    const alphaUrl = server.sessionWsEndpoint('alpha')
    const alphaToken = new URL(alphaUrl).searchParams.get('token')!
    assert.notEqual(alphaToken, endpoint.token)
    // Master endpoint token must not unlock any specific session route.
    await assert.rejects(() => openWs(`${endpoint.baseUrl}/cdp/session/alpha?token=${endpoint.token}`))
    // A token issued for alpha must not unlock beta.
    await assert.rejects(() => openWs(`${endpoint.baseUrl}/cdp/session/beta?token=${encodeURIComponent(alphaToken)}`))
    await assert.rejects(() => new Promise<void>((resolve, reject) => {
      const ws = new WebSocket(alphaUrl, { headers: { Host: 'evil.example.test:443' } })
      ws.once('open', () => { ws.close(); resolve() })
      ws.once('error', reject)
    }))
    await assert.rejects(() => new Promise<void>((resolve, reject) => {
      const ws = new WebSocket(alphaUrl, { headers: { Origin: 'https://evil.example.test' } })
      ws.once('open', () => { ws.close(); resolve() })
      ws.once('error', reject)
    }))
    const valid = await openWs(alphaUrl)
    valid.close()
  } finally {
    await server.close()
  }
})
test('CdpBrowserServer shares one adapter when alias and canonical sessions resolve to the same tab', async () => {
  const provider = new FakeSessionProvider()
  const originalGetTarget = provider.getTarget.bind(provider)
  provider.getTarget = async (sessionId, targetId) => {
    const canonical = sessionId === 'alias' ? 'alpha' : sessionId
    return originalGetTarget(canonical, targetId)
  }
  const server = new CdpBrowserServer(provider)
  const endpoint = await server.start()
  try {
    const wsAlias = await openWs(server.sessionWsEndpoint('alias'))
    const wsCanonical = await openWs(server.sessionWsEndpoint('alpha'))
    const alias = new RpcWsClient(wsAlias)
    const canonical = new RpcWsClient(wsCanonical)
    const attached = await alias.call<{ sessionId: string }>('Target.attachToTarget', { targetId: 'alpha-tab-1', flatten: true })
    const flatSessionId = attached.sessionId
    const attached2 = await canonical.call<{ sessionId: string }>('Target.attachToTarget', { targetId: 'alpha-tab-1', flatten: true })
    const flatSessionId2 = attached2.sessionId
    assert.notEqual(flatSessionId, flatSessionId2)
    const driver = provider.sessions.get('alpha')![0]!
    try {
      await canonical.call('Runtime.evaluate', { expression: '1+1', returnByValue: true }, flatSessionId2)
      await alias.call('Runtime.evaluate', { expression: '1+1', returnByValue: true }, flatSessionId)
    } catch {
      // The fake driver may reject evaluate; the debugger must remain attached regardless.
    }
    assert.equal(driver.isDebuggerAttached(), true)
    const adapters = (server as unknown as { adapters: Map<unknown, unknown> }).adapters
    assert.equal(adapters.size, 1)
    wsAlias.close()
    wsCanonical.close()
  } finally {
    await server.close()
  }
})

