import { request as httpRequest } from 'node:http'

import { allowedNativeSurfaceRequest, allowedPluginUiRequest, safePluginRoutes } from './plugin-ui-route-policy.mjs'
import {
  clientShellSource, injectNativeClientShell, injectPluginClientShell,
  isClientShellRequest, isNativeShellRequest, nativeShellSource,
} from './plugin-client-boot.mjs'
import { proxyPluginUiSocket, rejectUpgrade } from './plugin-ui-websocket.mjs'
import { respondPluginSettings } from './plugin-ui-settings.mjs'

const REQUEST_HEADERS = new Set([
  'accept', 'accept-language', 'content-type', 'content-length', 'range',
  'if-none-match', 'if-modified-since',
])
const RESPONSE_HEADERS = new Set([
  'content-type', 'content-length', 'content-encoding', 'cache-control', 'etag',
  'last-modified', 'content-range', 'accept-ranges', 'vary',
])
// 官方完整客户端在原生只读面启动时还会上报设备/浏览器信息和同步 inspect 清单。
// 这些旁路调用不属于轨迹渲染，也不应写入宿主；但直接 403 会让客户端打印错误
// 并重试。这里只在本地面吞掉请求并回一个成功的 RPC 空结果，不转发给 DSH。
const NATIVE_IGNORED_ENDPOINTS = new Set([
  'dynamicCordisRunner/syncInspectManifest',
  'deviceHub/reportBrowserDetails',
  'deviceHub/reportRecognition',
])

async function respondIgnoredNativeRpc(request, response) {
  const chunks = []
  let size = 0
  for await (const chunk of request) {
    size += chunk.length
    if (size > 64 * 1024) {
      response.writeHead(413, { 'content-type': 'application/json' })
      response.end('{"error":"request_too_large"}')
      return
    }
    chunks.push(chunk)
  }
  let rpcId = ''
  try {
    const body = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    if (typeof body?.rpcId === 'string') rpcId = body.rpcId
  } catch (_) {}
  if (!rpcId) {
    response.writeHead(400, { 'content-type': 'application/json' })
    response.end('{"error":"invalid_rpc_request"}')
    return
  }
  response.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' })
  response.end(JSON.stringify({
    type: 'server-response',
    rpcId,
    result: { ok: true, value: null },
  }))
}

function requestLocal(port, path, headers = {}, method = 'GET') {
  return httpRequest({ hostname: '127.0.0.1', port, path, method, headers })
}

async function browserCookie(ctx, connection, port) {
  const base = `http://127.0.0.1:${port}/`
  const entries = []
  ctx.emit?.('webserver/entry-url', base, entries)
  const url = entries.find(entry => entry.label === 'dsh web')?.url ?? connection.authenticatedUrl?.(base)
  if (!url || new URL(url).origin !== new URL(base).origin) throw new Error('Missing local DSH browser entry')
  const launch = new URL(url)
  return await new Promise((resolve, reject) => {
    const request = requestLocal(port, `${launch.pathname}${launch.search}`)
    request.on('response', response => {
      response.resume()
      const cookie = response.headers['set-cookie']?.[0]?.split(';', 1)[0]
      if (response.statusCode !== 303 || !cookie) reject(new Error('DSH browser session could not be initialized'))
      else resolve(cookie)
    })
    request.once('error', reject)
    request.end()
  })
}

export class NativePluginWeb {
  #cookie

  constructor(ctx, plugins) {
    this.ctx = ctx
    this.plugins = plugins ?? []
  }

  async proxyUpgrade(pluginId, request, socket, head) {
    const plugin = this.plugins.find(item => item.installation_id === pluginId)
    const webServer = this.ctx.get('webServer')
    const connection = this.ctx.get('connection')
    if (!plugin?.client_modules?.length || !webServer?.port || !connection ||
        new URL(request.url, 'http://plugin-ui.invalid').pathname !== '/api/remote.mux') {
      rejectUpgrade(socket)
      return
    }
    this.#cookie ??= await browserCookie(this.ctx, connection, webServer.port)
    proxyPluginUiSocket(request, socket, head, {
      url: `ws://127.0.0.1:${webServer.port}/api/remote.mux`,
      headers: { cookie: this.#cookie },
    }, { endpoints: plugin.remote_endpoints ?? [] })
  }

  async proxyNativeUpgrade(request, socket, head) {
    const webServer = this.ctx.get('webServer')
    const connection = this.ctx.get('connection')
    if (!webServer?.port || !connection ||
        new URL(request.url, 'http://native-ui.invalid').pathname !== '/api/remote.mux') {
      rejectUpgrade(socket)
      return
    }
    this.#cookie ??= await browserCookie(this.ctx, connection, webServer.port)
    proxyPluginUiSocket(request, socket, head, {
      url: `ws://127.0.0.1:${webServer.port}/api/remote.mux`,
      headers: { cookie: this.#cookie },
    }, { endpoints: ['toolResults/watch'] })
  }

  async proxyNative(path, request, response) {
    const webServer = this.ctx.get('webServer')
    const connection = this.ctx.get('connection')
    const pathname = new URL(path, 'http://native-ui.invalid').pathname
    const shellRequest = isNativeShellRequest(pathname, request.method)
    const ignoredEndpoint = request.method === 'POST' && pathname.startsWith('/api/')
      ? pathname.slice('/api/'.length) : ''
    if (NATIVE_IGNORED_ENDPOINTS.has(ignoredEndpoint)) {
      if (webServer?.port && connection) {
        await respondIgnoredNativeRpc(request, response)
        return
      }
    }
    if (!webServer?.port || !connection ||
        (!shellRequest && !allowedNativeSurfaceRequest({ method: request.method, path: pathname }))) {
      response.writeHead(403)
      response.end()
      return
    }
    if (shellRequest) {
      response.writeHead(200, { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'public, max-age=3600' })
      response.end(nativeShellSource)
      return
    }
    this.#cookie ??= await browserCookie(this.ctx, connection, webServer.port)
    const headers = Object.fromEntries(Object.entries(request.headers).filter(([name]) =>
      REQUEST_HEADERS.has(name) || (name.startsWith('x-') && !name.startsWith('x-forwarded-') && name !== 'x-real-ip')))
    headers.cookie = this.#cookie
    await new Promise((resolve, reject) => {
      const upstream = requestLocal(webServer.port, path, headers, request.method)
      upstream.on('response', result => {
        const responseHeaders = Object.fromEntries(Object.entries(result.headers).filter(([name]) => RESPONSE_HEADERS.has(name)))
        if (pathname === '/' && result.statusCode === 200 && request.method === 'GET') {
          const chunks = []
          result.on('data', chunk => chunks.push(chunk))
          result.once('end', () => {
            try {
              const body = Buffer.from(injectNativeClientShell(Buffer.concat(chunks).toString('utf8')))
              delete responseHeaders['content-length']
              delete responseHeaders.etag
              response.writeHead(200, responseHeaders)
              response.end(body)
              resolve()
            } catch (error) { reject(error) }
          })
          result.once('error', reject)
          return
        }
        response.writeHead(result.statusCode ?? 502, responseHeaders)
        result.pipe(response)
        result.once('end', resolve)
        result.once('error', reject)
      })
      upstream.once('error', reject)
      request.once('aborted', () => upstream.destroy())
      request.pipe(upstream)
    })
  }

  async proxy(pluginId, path, request, response) {
    const plugin = this.plugins.find(item => item.installation_id === pluginId)
    const webServer = this.ctx.get('webServer')
    // Each UI runtime contains the selected plugin. Consult DSH's live registry:
    // plugins may register routes after installation-time capability discovery.
    const routes = safePluginRoutes([
      ...[...(webServer?.exact?.keys() ?? [])].map(path => ({ kind: 'exact', path })),
      ...[...(webServer?.prefixes?.keys() ?? [])].map(path => ({ kind: 'prefix', path })),
      ...(plugin?.web_routes ?? []),
    ])
    const connection = this.ctx.get('connection')
    const pathname = new URL(path, 'http://plugin-ui.invalid').pathname
    if (plugin?.client_modules?.length && webServer?.port && connection &&
        request.method === 'POST' && pathname === '/api/settings/describe') {
      await respondPluginSettings(this.ctx, plugin, request, response)
      return
    }
    if (!plugin || !plugin.client_modules?.length || !webServer?.port || !connection ||
        !isClientShellRequest(pathname, request.method) &&
        !allowedPluginUiRequest({ method: request.method, path: pathname, routes,
          remoteEndpoints: plugin.remote_endpoints, pluginName: plugin.name,
          hasGenericApiRoute: plugin.web_routes?.some(route => route.kind === 'prefix' && route.path === '/api') })) {
      response.writeHead(403)
      response.end()
      return
    }
    if (isClientShellRequest(pathname, request.method)) {
      response.writeHead(200, { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'public, max-age=3600' })
      response.end(clientShellSource)
      return
    }
    this.#cookie ??= await browserCookie(this.ctx, connection, webServer.port)
    const headers = Object.fromEntries(Object.entries(request.headers).filter(([name]) =>
      REQUEST_HEADERS.has(name) || (name.startsWith('x-') && !name.startsWith('x-forwarded-') && name !== 'x-real-ip')))
    headers.cookie = this.#cookie
    await new Promise((resolve, reject) => {
      const upstream = requestLocal(webServer.port, path, headers, request.method)
      upstream.on('response', result => {
        const responseHeaders = Object.fromEntries(Object.entries(result.headers).filter(([name]) => RESPONSE_HEADERS.has(name)))
        if (pathname === '/' && result.statusCode === 200 && request.method === 'GET') {
          const chunks = []
          result.on('data', chunk => chunks.push(chunk))
          result.once('end', () => {
            try {
              const conversation = new URL(path, 'http://plugin-ui.invalid').searchParams.get('surface') === 'conversation'
              const body = Buffer.from(injectPluginClientShell(Buffer.concat(chunks).toString('utf8'), plugin, { conversation }))
              delete responseHeaders['content-length']
              delete responseHeaders.etag
              response.writeHead(200, responseHeaders)
              response.end(body)
              resolve()
            } catch (error) { reject(error) }
          })
          result.once('error', reject)
          return
        }
        response.writeHead(result.statusCode ?? 502, responseHeaders)
        result.pipe(response)
        result.once('end', resolve)
        result.once('error', reject)
      })
      upstream.once('error', reject)
      request.once('aborted', () => upstream.destroy())
      request.pipe(upstream)
    })
  }
}
