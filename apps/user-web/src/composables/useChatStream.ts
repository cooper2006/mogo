// Thin wrapper around POST /chat/completions that pumps NDJSON lines into a callback.

import type { ExecutionEventV3 } from '../features/execution-v3/domain/protocol'
import { notifyAuthExpiredFromResponse, notifyAuthExpiredFromResponseAsync } from '../api/authExpiry'
import { isChatStreamAccessRevokedEvent, type ChatStreamAccessRevokedEvent } from './sessionLiveProjection'
import { createStreamReadiness } from './tasks/streamReadiness'
import { ChatStreamConnectionLostError, heartbeatDeadline } from './chatStreamHeartbeat'

export {
  CHAT_STREAM_ACCESS_REVOKED,
  type ChatStreamAccessRevokedReason,
} from './sessionLiveProjection'
// 本模块内部要判定 access-revoked 行、并在签名里用该事件类型，故单独 import 后
// 原样再导出（不能塞进上面的 `export ... from`，否则同名绑定被声明两次）。
export { isChatStreamAccessRevokedEvent, type ChatStreamAccessRevokedEvent }

/**
 * 非 2xx 的 chat-completions 响应。`code` 是 FastAPI dict-detail 里的错误码，
 * 调用方按 status + code 区分服务端契约，不要依赖展示文案。
 */
export class ChatStreamHttpError extends Error {
  status: number
  code: string | null

  constructor(status: number, code: string | null, message: string, readonly disposition?: 'deferred') {
    super(message)
    this.name = 'ChatStreamHttpError'
    this.status = status
    this.code = code
  }
}

export interface ChatStreamRequest {
  messages: any[]
  modelId?: string
  reasoningLevel?: string
  output_spec?: Record<string, any>
  knowledgeQaEnabled?: boolean
  /** 067 本轮能力选择：插件多选 / 本体范围 / 记忆检索范围（未声明则不参与，服务端回落基线）。 */
  selectedPluginIds?: string[]
  ontology?: { scope: 'all' | 'selected'; ids: string[] }
  memoryScope?: string
  knowledgeBaseIds?: string[]
  knowledgeDocumentIds?: string[]
  timezone?: string
}

export interface ChatStreamHandle {
  /** Backend session id (returned via X-Session-Id header on stream start) */
  sessionId: string | null
  /** Per-turn message id (returned via X-Message-Id header on stream start) */
  messageId: string | null
  /** Effective user-message id: the X-User-Message-Id response header when the
   *  server returned one, otherwise the requested opts.userMessageId. Optional
   *  because non-chat resume handles (taskResume) never send the header. */
  userMessageId?: string | null
  /** Resolves after response headers are available, including failed requests. */
  ready: Promise<void>
  /** Promise that resolves when the stream finishes (or aborts cleanly) */
  done: Promise<void>
  /** Aborts the local fetch (does NOT inform backend; call cancelChat() for that) */
  abort: () => void
}

function buildChatStreamHeaders(opts: { authToken?: string | null; userMessageId?: string }): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (opts.authToken) headers.Authorization = `Bearer ${opts.authToken}`
  if (opts.userMessageId) headers['X-User-Message-Id'] = opts.userMessageId
  return headers
}

/**
 * 从失败响应体中提取错误码与人类可读文案；解析失败时回退到状态码文案。
 * `code` 兼容 FastAPI 的 dict-detail 与顶层两种契约，纯空白归一化为 null，
 * 供调用方按 status + code 判定服务端语义。
 */
async function readChatStreamError(resp: Response): Promise<{ code: string | null; message: string }> {
  const fallback = `Request failed: ${resp.status}`
  const normalizeCode = (value: unknown): string | null => {
    if (typeof value !== 'string') return null
    const trimmed = value.trim()
    return trimmed || null
  }
  try {
    if (String(resp.headers.get('content-type') || '').includes('application/json')) {
      const payload = await resp.json()
      const detail = payload?.detail
      const code = normalizeCode(detail?.code) ?? normalizeCode(payload?.code)
      if (typeof detail === 'string' && detail.trim()) return { code, message: detail.trim() }
      if (detail?.message) return { code, message: String(detail.message) }
      if (payload?.message) return { code, message: String(payload.message) }
      return { code, message: fallback }
    }
    return { code: null, message: (await resp.text()).trim() || fallback }
  } catch {
    // Ignore parse failures and keep the status-based fallback.
    return { code: null, message: fallback }
  }
}

function captureStreamHeaders(resp: Response, handle: ChatStreamHandle, opts: {
  onSessionId?: (sid: string) => void
  onMessageId?: (mid: string) => void
  onUserMessageId?: (mid: string) => void
}, requestedUserMessageId?: string): void {
  const sid = resp.headers.get('X-Session-Id')
  if (sid) {
    handle.sessionId = sid
    opts.onSessionId?.(sid)
  }
  const mid = resp.headers.get('X-Message-Id')
  if (mid) {
    handle.messageId = mid
    opts.onMessageId?.(mid)
  }
  // 服务端回显的 id 优先；没有回显时退回请求里的 id，保证调用方总能拿到有效值。
  const umid = resp.headers.get('X-User-Message-Id') || requestedUserMessageId || null
  if (umid) {
    handle.userMessageId = umid
    opts.onUserMessageId?.(umid)
  }
}

/**
 * 按行读取 NDJSON 响应体并逐条派发事件，尾部残行同样按完整事件处理。
 *
 * `session.access.revoked` 是终态行：捕获后立刻停止读取并回调，且**不 cancel**
 * 底层 reader（服务端发完即 EOF，cancel 会打断后端收尾）。返回是否命中该终态。
 */
/** 解析一行 NDJSON，返回是否命中了 access-revoked 终态行。 */
function dispatchChatStreamLine(
  raw: string,
  onEvent: (ev: ExecutionEventV3) => void,
  onAccessRevoked?: (event: ChatStreamAccessRevokedEvent) => void,
): boolean {
  const s = raw.trim()
  if (!s) return false
  let parsed: unknown
  try {
    parsed = JSON.parse(s)
  } catch {
    console.warn('[chat-stream] bad line', s)
    return false
  }
  if (isChatStreamAccessRevokedEvent(parsed)) {
    onAccessRevoked?.(parsed)
    return true
  }
  try {
    onEvent(parsed as ExecutionEventV3)
  } catch {
    console.warn('[chat-stream] bad line', s)
  }
  return false
}
/**
 * 读一块数据；EOF 返回 null。
 *
 * 截止时间到期时我们在本地 abort，`read()` 只会抛出底层的 `aborted`。
 * 这种中止是我们自己触发的，必须还原成可识别的连接丢失错误，否则上游会把
 * 它当成用户主动停止而静默吞掉。
 */
async function readChatStreamChunk(
  reader: { read: () => Promise<{ done: boolean; value?: Uint8Array }> },
  heartbeat?: { received: () => void; expired: () => boolean } | null,
): Promise<Uint8Array | null> {
  let chunk: { done: boolean; value?: Uint8Array }
  try {
    chunk = await reader.read()
  } catch (error) {
    if (heartbeat?.expired()) throw new ChatStreamConnectionLostError()
    throw error
  }
  if (heartbeat?.expired()) throw new ChatStreamConnectionLostError()
  if (chunk.done) return null
  return chunk.value ?? new Uint8Array(0)
}

async function pumpChatStreamBody(
  body: NonNullable<Response['body']>,
  onEvent: (ev: ExecutionEventV3) => void,
  heartbeat?: { received: () => void; expired: () => boolean } | null,
  onAccessRevoked?: (event: ChatStreamAccessRevokedEvent) => void,
): Promise<boolean> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let accessRevoked = false
  try {
    while (!accessRevoked) {
      const chunk = await readChatStreamChunk(reader, heartbeat)
      if (!chunk) break
      // 任何字节都证明链路仍在传输，包括服务端的心跳注释行。
      heartbeat?.received()
      buffer += decoder.decode(chunk, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''
      for (const line of lines) {
        accessRevoked = dispatchChatStreamLine(line, onEvent, onAccessRevoked)
        if (accessRevoked) break
      }
    }
  } finally {
    if (accessRevoked) {
      // 终态行已收到：只释放本地锁，不 cancel 后端正在收尾的运行。
      try {
        reader.releaseLock()
      } catch {
        /* the reader is already released */
      }
    }
  }
  if (!accessRevoked && buffer.trim()) {
    accessRevoked = dispatchChatStreamLine(buffer, onEvent, onAccessRevoked)
  }
  return accessRevoked
}

export function startChatStream(
  body: ChatStreamRequest,
  onEvent: (ev: ExecutionEventV3) => void,
  opts: {
    authToken?: string | null
    /** Sent as X-User-Message-Id so the server can key the user row to this id. */
    userMessageId?: string
    onSessionId?: (sid: string) => void
    onMessageId?: (mid: string) => void
    onUserMessageId?: (mid: string) => void
    onAccessRevoked?: (event: ChatStreamAccessRevokedEvent) => void
  } = {},
): ChatStreamHandle {
  const ctrl = new AbortController()
  const readiness = createStreamReadiness()
  const handle: ChatStreamHandle = {
    sessionId: null,
    messageId: null,
    userMessageId: opts.userMessageId || null,
    ready: readiness.ready,
    done: Promise.resolve(),
    abort: () => ctrl.abort(),
  }

  handle.done = (async () => {
    try {
      const resp = await fetch('/askai-api/api/v1/chat/completions', {
        method: 'POST',
        headers: buildChatStreamHeaders(opts),
        body: JSON.stringify(body),
        signal: ctrl.signal,
      })
      // Await the expiry dispatch: handleAuthExpired aborts this very stream, and
      // the caller must observe aborted before it classifies the failure below.
      await notifyAuthExpiredFromResponseAsync(resp, Boolean(opts.authToken))
      if (!resp.ok) {
        const { code, message } = await readChatStreamError(resp)
        throw new ChatStreamHttpError(resp.status, code, message)

      }
      captureStreamHeaders(resp, handle, opts, opts.userMessageId)
      readiness.settle()
      if (!resp.body) throw new Error('No response body')
      // 响应头声明了心跳间隔时，用它给读取加一道截止时间：服务端至少每
      // interval 秒发一行，静默超过阈值说明连接被中间代理切断，而不是
      // 任务仍在推理。此时主动 abort 并抛出可识别的连接丢失错误。
      const heartbeat = heartbeatDeadline(resp, ctrl)
      try {
        await pumpChatStreamBody(resp.body, onEvent, heartbeat, opts.onAccessRevoked)
      } finally {
        heartbeat?.close()
      }
      if (heartbeat?.expired()) throw new ChatStreamConnectionLostError()
    } finally {
      readiness.settle()
    }
  })()

  return handle
}

export async function cancelChat(sessionId: string, authToken?: string | null, messageId?: string | null): Promise<boolean> {
  return await requestChatCancellation(sessionId, authToken, messageId) === 'stopped'
}

export async function requestChatCancellation(
  sessionId: string, authToken?: string | null, messageId?: string | null,
): Promise<'stopped' | 'pending' | 'bound_device'> {
  if (!sessionId) return 'pending'
  try {
    const resp = await fetch('/askai-api/api/v1/chat/cancel', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
      },
      body: JSON.stringify({ session_id: sessionId, expected_message_id: messageId || undefined }),
      keepalive: true,
    })
    const payload = await resp.json().catch(() => null)
    if (resp.status === 409 && payload?.detail?.code === 'desktop_cancel_requires_bound_device') return 'bound_device'
    return resp.ok && payload?.code === 0 ? 'stopped' : 'pending'
  } catch {
    return 'pending'
  }
}

export async function fetchChatMessageEvents(
  messageId: string,
  after: number,
  opts: { authToken?: string | null; signal?: AbortSignal } = {},
): Promise<{
  events: ExecutionEventV3[]
  next_index: number
  next_cursor: number
  status: string
  live: boolean
}> {
  const headers: Record<string, string> = {}
  if (opts.authToken) headers.Authorization = `Bearer ${opts.authToken}`
  const query = new URLSearchParams({ after_cursor: String(Math.max(0, after || 0)) })
  const resp = await fetch(`/askai-api/api/v1/chat/messages/${encodeURIComponent(messageId)}/events?${query.toString()}`, {
    signal: opts.signal,
    method: 'GET',
    headers,
  })
  notifyAuthExpiredFromResponse(resp, Boolean(opts.authToken))
  if (!resp.ok) throw new Error(`Recover failed: ${resp.status}`)
  const payload = await resp.json()
  const data = payload?.data || {}
  return {
    events: Array.isArray(data.events) ? data.events : [],
    next_index: typeof data.next_index === 'number' ? data.next_index : after,
    next_cursor: typeof data.next_cursor === 'number'
      ? data.next_cursor
      : (typeof data.next_index === 'number' ? data.next_index : after),
    status: String(data.status || 'live'),
    live: Boolean(data.live),
  }
}

export async function resolvePermission(
  sessionId: string,
  requestId: string,
  decision: 'allow' | 'deny' | 'always_allow',
  extras: { reason?: string; updated_args?: Record<string, any> } = {},
): Promise<void> {
  await fetch('/askai-api/api/v1/chat/permission', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId,
      request_id: requestId,
      decision,
      reason: extras.reason || '',
      updated_args: extras.updated_args || {},
    }),
  }).catch(() => { })
}
