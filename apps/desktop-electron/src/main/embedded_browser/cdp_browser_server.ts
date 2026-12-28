import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto'
import { createServer, type IncomingMessage, type Server } from 'node:http'
import type { Duplex } from 'node:stream'
import { WebSocketServer } from 'ws'
import { CdpBrowserConnection } from './cdp_browser_connection'
import { CdpTargetAdapter } from './cdp_target_adapter'
import type { EmbeddedBrowserCdpEndpoint, EmbeddedBrowserCdpProvider } from './types'

type CdpTargetDriver = NonNullable<Awaited<ReturnType<EmbeddedBrowserCdpProvider['getTarget']>>>

const SESSION_ROUTE_PATTERN = /^\/cdp\/session\/([^/?#]+)$/

export class CdpBrowserServer {
  private readonly token = randomBytes(24).toString('base64url')
  // Keyed by driver identity: alias and canonical sessionIds resolving to the same
  // tab must share one adapter, otherwise two adapters detach each other's debugger.
  private readonly adapters = new Map<CdpTargetDriver, CdpTargetAdapter>()
  private readonly connections = new Set<CdpBrowserConnection>()
  private httpServer: Server | null = null
  private wsServer: WebSocketServer | null = null
  private endpointValue: EmbeddedBrowserCdpEndpoint | null = null

  constructor(private readonly provider: EmbeddedBrowserCdpProvider) {}

  endpoint(): EmbeddedBrowserCdpEndpoint | null {
    return this.endpointValue ? { ...this.endpointValue } : null
  }

  // Each session receives an HMAC-derived token bound to its sessionId. A leaked
  // wsEndpoint for session A cannot be rewritten to address session B, even when
  // multiple sessions share the same backend Desktop Native Runtime.
  private sessionToken(sessionId: string): string {
    if (!this.endpointValue) return ''
    return createHmac('sha256', this.endpointValue.token)
      .update(`cdp-session:${sessionId}`)
      .digest('base64url')
  }

  sessionWsEndpoint(sessionId: string): string {
    if (!this.endpointValue) {
      throw new Error('Embedded Browser CDP server has not started')
    }
    const encodedSession = encodeURIComponent(sessionId)
    const encodedToken = encodeURIComponent(this.sessionToken(sessionId))
    return `${this.endpointValue.baseUrl}/cdp/session/${encodedSession}?token=${encodedToken}`
  }

  async start(): Promise<EmbeddedBrowserCdpEndpoint> {
    if (this.endpointValue) return { ...this.endpointValue }
    const httpServer = createServer((_req, res) => {
      res.writeHead(404, { 'content-type': 'application/json' })
      res.end(JSON.stringify({ error: 'Not found' }))
    })
    const wsServer = new WebSocketServer({ noServer: true })
    httpServer.on('upgrade', (request, socket, head) => {
      this.handleUpgrade(wsServer, request, socket, head)
    })
    await new Promise<void>((resolve, reject) => {
      httpServer.once('error', reject)
      httpServer.listen(0, '127.0.0.1', () => {
        httpServer.off('error', reject)
        resolve()
      })
    })
    const address = httpServer.address()
    if (!address || typeof address === 'string') {
      throw new Error('Failed to bind loopback Embedded Browser CDP server')
    }
    this.httpServer = httpServer
    this.wsServer = wsServer
    this.endpointValue = {
      baseUrl: `ws://127.0.0.1:${address.port}`,
      token: this.token,
      port: address.port,
    }
    return { ...this.endpointValue }
  }

  async close(): Promise<void> {
    for (const connection of [...this.connections]) {
      connection.terminate()
    }
    this.connections.clear()
    for (const adapter of this.adapters.values()) {
      adapter.dispose()
    }
    this.adapters.clear()
    await new Promise<void>((resolve) => {
      if (!this.wsServer) return resolve()
      this.wsServer.close(() => resolve())
    })
    await new Promise<void>((resolve) => {
      if (!this.httpServer) return resolve()
      this.httpServer.close(() => resolve())
    })
    this.wsServer = null
    this.httpServer = null
    this.endpointValue = null
  }

  private handleUpgrade(
    wsServer: WebSocketServer,
    request: IncomingMessage,
    socket: Duplex,
    head: Buffer,
  ): void {
    const parsed = parseSessionUpgrade(request.url || '')
    if (!parsed) {
      socket.write('HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n')
      socket.destroy()
      return
    }
    const expectedHost = `127.0.0.1:${this.endpointValue?.port}`
    if (request.headers.host !== expectedHost || !this.isAllowedOrigin(request.headers.origin)) {
      socket.write('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n')
      socket.destroy()
      return
    }
    const expectedToken = this.sessionToken(parsed.sessionId)
    if (!expectedToken || !tokensMatch(parsed.token, expectedToken)) {
      socket.write('HTTP/1.1 401 Unauthorized\r\nConnection: close\r\n\r\n')
      socket.destroy()
      return
    }
    wsServer.handleUpgrade(request, socket, head, (ws) => {
      const connection = new CdpBrowserConnection(
        parsed.sessionId,
        ws,
        this.provider,
        (sid, targetId) => this.resolveAdapter(sid, targetId),
        (flatSessionId) => this.findAdapterByFlatSession(flatSessionId),
        () => this.pruneIdleAdapters(),
      )
      this.connections.add(connection)
      ws.on('message', (data) => {
        void connection.handleRawMessage(String(data))
      })
      const cleanup = () => {
        connection.close()
        this.connections.delete(connection)
        this.pruneIdleAdapters()
      }
      ws.once('close', cleanup)
      ws.once('error', cleanup)
    })
  }

  private isAllowedOrigin(origin: string | undefined): boolean {
    if (!origin) return true
    try {
      const parsed = new URL(origin)
      const port = String(this.endpointValue?.port ?? '')
      return (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') && parsed.port === port
    } catch {
      return false
    }
  }

  private async resolveAdapter(
    sessionId: string,
    targetId: string,
  ): Promise<CdpTargetAdapter | null> {
    const driver = await this.provider.getTarget(sessionId, targetId)
    if (!driver || driver.isDestroyed()) return null
    let adapter = this.adapters.get(driver)
    if (!adapter) {
      const created = new CdpTargetAdapter(driver)
      this.adapters.set(driver, created)
      let disposeDestroyed: (() => void) | undefined
      disposeDestroyed = driver.onDestroyed(() => {
        disposeDestroyed?.()
        created.dispose()
        this.adapters.delete(driver)
      })
      created.setDestroyedDisposer(() => disposeDestroyed?.())
      adapter = created
    }
    return adapter
  }

  private findAdapterByFlatSession(flatSessionId: string): CdpTargetAdapter | null {
    for (const adapter of this.adapters.values()) {
      if (adapter.ownsSession(flatSessionId)) return adapter
    }
    return null
  }

  private pruneIdleAdapters(): void {
    for (const [driver, adapter] of this.adapters.entries()) {
      if (!adapter.hasSubscribers()) {
        adapter.dispose()
        this.adapters.delete(driver)
      }
    }
  }
}

function parseSessionUpgrade(rawUrl: string): { sessionId: string; token: string } | null {
  try {
    const url = new URL(rawUrl, 'http://127.0.0.1')
    const match = SESSION_ROUTE_PATTERN.exec(url.pathname)
    if (!match?.[1]) return null
    const sessionId = decodeURIComponent(match[1]).trim()
    if (!sessionId) return null
    return {
      sessionId,
      token: url.searchParams.get('token') ?? '',
    }
  } catch {
    return null
  }
}

function tokensMatch(candidate: string, expected: string): boolean {
  const left = Buffer.from(candidate, 'utf8')
  const right = Buffer.from(expected, 'utf8')
  if (left.length !== right.length) return false
  return timingSafeEqual(left, right)
}
