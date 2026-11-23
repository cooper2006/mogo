// Thin wrapper around POST /chat/completions that pumps NDJSON lines into a callback.

import type { ExecutionEventV3 } from '../features/execution-v3/domain/protocol'
import { notifyAuthExpiredFromResponse, notifyAuthExpiredFromResponseAsync } from '../api/authExpiry'
import { createStreamReadiness } from './tasks/streamReadiness'
import { ChatStreamConnectionLostError, heartbeatDeadline } from './chatStreamHeartbeat'

/**
 * 非 2xx 的 chat-completions 响应。`code` 是 FastAPI dict-detail 里的错误码，
 * 调用方按 status + code 区分服务端契约，不要依赖展示文案。
 */
export class ChatStreamHttpError extends Error {
  status: number
  code: string | null

  constructor(status: number, code: string | null, message: string) {
    super(message)
    this.name = 'ChatStreamHttpError'
    this.status = status
    this.code = code
  }
}

export interface ChatStreamRequest {
  messages: any[]
  modelId?: string
  output_spec?: Record<string, any>
  knowledgeQaEnabled?: boolean
  knowledgeBaseIds?: string[]
  timezone?: string
}

export interface ChatStreamHandle {
  /** Backend session id (returned via X-Session-Id header on stream start) */
  sessionId: string | null
  /** Per-turn message id (returned via X-Message-Id header on stream start) */
  messageId: string | null
  /** Resolves after response headers are available, including failed requests. */
  ready: Promise<void>
  /** Promise that resolves when the stream finishes (or aborts cleanly) */
  done: Promise<void>
  /** Aborts the local fetch (does NOT inform backend; call cancelChat() for that) */
  abort: () => void
}

function buildChatStreamHeaders(opts: { authToken?: string | null }): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (opts.authToken) headers.Authorization = `Bearer ${opts.authToken}`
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
}): void {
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
}

/** 按行读取 NDJSON 响应体并逐条派发事件，尾部残行同样按完整事件处理。 */
async function pumpChatStreamBody(
  body: NonNullable<Response['body']>,
  onEvent: (ev: ExecutionEventV3) => void,
  heartbeat?: { received: () => void; expired: () => boolean } | null,
): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    let chunk: { done: boolean; value?: Uint8Array }
    try {
      chunk = await reader.read()
    } catch (error) {
      // 截止时间到期时我们在本地 abort，read() 只会抛出底层的 'aborted'。
      // 这种中止是我们自己触发的，必须还原成可识别的连接丢失错误，
      // 否则上游会把它当成用户主动停止而静默吞掉。
      if (heartbeat?.expired()) throw new ChatStreamConnectionLostError()
      throw error
    }
    if (heartbeat?.expired()) throw new ChatStreamConnectionLostError()
    const { done, value } = chunk
    // 任何字节都证明链路仍在传输，包括服务端的心跳注释行。
    heartbeat?.received()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''
    for (const line of lines) {
      const s = line.trim()
      if (!s) continue
      try {
        onEvent(JSON.parse(s) as ExecutionEventV3)
      } catch {
        console.warn('[chat-stream] bad line', s)
      }
    }
  }
  if (buffer.trim()) {
    try { onEvent(JSON.parse(buffer.trim()) as ExecutionEventV3) } catch { /* ignore */ }
  }
}

export function startChatStream(
  body: ChatStreamRequest,
  onEvent: (ev: ExecutionEventV3) => void,
  opts: {
    authToken?: string | null
    onSessionId?: (sid: string) => void
    onMessageId?: (mid: string) => void
  } = {},
): ChatStreamHandle {
  const ctrl = new AbortController()
  const readiness = createStreamReadiness()
  const handle: ChatStreamHandle = {
    sessionId: null,
    messageId: null,
    ready: readiness.ready,
    done: Promise.resolve(),
    abort: () => ctrl.abort(),
  }

  handle.done = (async () => {
    try {
      const resp = await fetch('/askai-api/api/chat/completions', {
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
      captureStreamHeaders(resp, handle, opts)
      readiness.settle()
      if (!resp.body) throw new Error('No response body')
      // 响应头声明了心跳间隔时，用它给读取加一道截止时间：服务端至少每
      // interval 秒发一行，静默超过阈值说明连接被中间代理切断，而不是
      // 任务仍在推理。此时主动 abort 并抛出可识别的连接丢失错误。
      const heartbeat = heartbeatDeadline(resp, ctrl)
      try {
        await pumpChatStreamBody(resp.body, onEvent, heartbeat)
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

export async function cancelChat(sessionId: string, authToken?: string | null): Promise<boolean> {
  if (!sessionId) return false
  try {
    const resp = await fetch('/askai-api/api/chat/cancel', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
      },
      body: JSON.stringify({ session_id: sessionId }),
      keepalive: true,
    })
    if (!resp.ok) return false
    const payload = await resp.json().catch(() => null)
    return payload?.code === 0
  } catch {
    return false
  }
}

export async function fetchChatMessageEvents(
  messageId: string,
  after: number,
  opts: { authToken?: string | null } = {},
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
  const resp = await fetch(`/askai-api/api/chat/messages/${encodeURIComponent(messageId)}/events?${query.toString()}`, {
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
  await fetch('/askai-api/api/chat/permission', {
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
