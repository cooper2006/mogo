const RESERVED = ['/api', '/plugins', '/assets', '/health', '/v1']
const STATIC_FILES = new Set(['/favicon.svg', '/favicon-dark.svg', '/manifest.webmanifest'])
// Read-only official browser routes needed to keep the embedded client quiet.
const NATIVE_READ_ROUTES = new Set(['/open-in-app/apps', '/manifest.webmanifest'])
const MAX_ROUTE_LENGTH = 256
const REMOTE_ENDPOINT = /^[A-Za-z0-9_$.-]+\/[A-Za-z0-9_$.-]+$/
const SESSION_READ_ENDPOINTS = new Set([
  'session/list', 'session/search', 'session/projections', 'session/page',
  'session/events', 'session/control', 'session/follow',
])
// 官方客户端服务（api-session-controller / ui-settings）在页面启动时就读取
// 会话目录与设置描述；面板页拿不到这些只读端点会一直重试并刷 403。
const HOST_READ_ENDPOINTS = new Set(['settings/describe'])

// 原生轨迹内嵌面以只读为边界：只放行官方客户端渲染会话与轨迹所需的只读 RPC，
// 不继承插件面板的 remote_endpoints 授权，也不开放任何写入/执行类端点。
const NATIVE_READ_ENDPOINTS = new Set([
  'session/list', 'session/search', 'session/searchStream', 'session/state',
  'session/observeState', 'session/observeProjections', 'session/observeEvent',
  'session/projections', 'session/page', 'session/events', 'session/control',
  'session/follow', 'session/attachment',
  'workspace/follow', 'workspaceFiles/changes', 'workspaceFiles/list',
  'workspace/checkResources', 'workspaceFiles/read', 'workspaceFiles/readBytes', 'workspaceFiles/search',
  'workspaceFiles/stat',
  'toolResults/watch', 'tools/list',
  'settings/describe', 'commands/list',
  'agentPresets/list', 'agentPresets/composed', 'agentPresets/read',
  'models/catalog', 'llm/listProviders', 'llm/listConfigurableProviders',
  'web/listProviders',
  'pluginManager/listBundles', 'pluginManager/listPlugins',
  'pluginManager/registries', 'pluginManager/readBundleDetail',
  'pluginManager/listVersions', 'pluginManager/inspect',
  'pluginManager/listVersionExemptions', 'pluginInventory/list',
  'permissionPresets/catalog', 'credentials/describe',
  'job/list', 'job/follow', 'sessionStatus/follow', 'remoteAccess/follow',
  'mcpManager/watch', 'connectorAccounts/watch', 'productAnalytics/enabled',
  'schedule/list', 'schedule/catalog', 'schedule/view', 'schedule/history',
  'remoteConnection/status', 'dynamicCordisRunner/inventory',
])

function normalizedPath(value) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.length > MAX_ROUTE_LENGTH) return undefined
  if (value.includes('\\') || value.includes('\0') || /%2f|%5c|%2e/i.test(value)) return undefined
  try {
    const url = new URL(value, 'http://plugin-ui.invalid')
    if (url.pathname !== value || value.includes('//') || value.split('/').includes('..')) return undefined
    return value
  } catch {
    return undefined
  }
}

function pluginRoute(route) {
  if (!route || !['exact', 'prefix'].includes(route.kind)) return undefined
  const path = normalizedPath(route.path)
  if (!path || path === '/') return undefined
  if (RESERVED.some(root => path === root || path.startsWith(`${root}/`))) return undefined
  return { kind: route.kind, path }
}

export function allowedPluginUiRequest({ method, path, routes = [], remoteEndpoints = [], pluginName = '', hasGenericApiRoute = false }) {
  const pathname = normalizedPath(path)
  if (!pathname) return false
  const namespace = typeof pluginName === 'string' && /^[A-Za-z0-9@._/-]{1,128}$/.test(pluginName)
    ? pluginName.replace(/^@/, '').replace('/', '-') : ''
  if (namespace && hasGenericApiRoute && pathname.startsWith(`/api/${namespace}/`)) {
    return ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE'].includes(method)
  }
  if (method === 'POST' && pathname.startsWith('/api/')) {
    const endpoint = pathname.slice('/api/'.length)
    if (SESSION_READ_ENDPOINTS.has(endpoint) || HOST_READ_ENDPOINTS.has(endpoint)) return true
    return REMOTE_ENDPOINT.test(endpoint) && remoteEndpoints.includes(endpoint)
  }
  if (method === 'GET' || method === 'HEAD') {
    if (pathname === '/' || STATIC_FILES.has(pathname)) return true
    if (pathname.startsWith('/assets/') || pathname.startsWith('/plugins/')) return true
  }
  return routes.some(candidate => {
    const route = pluginRoute(candidate)
    if (!route) return false
    return pathname === route.path ||
      (route.kind === 'prefix' && pathname.startsWith(`${route.path}/`))
  })
}

export function allowedNativeSurfaceRequest({ method, path }) {
  const pathname = normalizedPath(path)
  if (!pathname) return false
  if (method === 'GET' || method === 'HEAD') {
    return pathname === '/' || STATIC_FILES.has(pathname) ||
      NATIVE_READ_ROUTES.has(pathname) ||
      pathname.startsWith('/assets/') || pathname.startsWith('/plugins/')
  }
  if (method === 'POST' && pathname.startsWith('/api/')) {
    const endpoint = pathname.slice('/api/'.length)
    return REMOTE_ENDPOINT.test(endpoint) && NATIVE_READ_ENDPOINTS.has(endpoint)
  }
  return false
}

export function safePluginRoutes(routes) {
  return Array.isArray(routes) ? routes.map(pluginRoute).filter(Boolean) : []
}
