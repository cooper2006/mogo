import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import test from 'node:test'
import { AUTH_EXPIRED_EVENT } from '../src/api/authExpiry'
import { startChatStream } from '../src/composables/useChatStream'

const root = process.cwd()
const runtime = readFileSync(resolve(root, 'src/composables/useChatRuntimeStore.ts'), 'utf8')
const chatStream = readFileSync(resolve(root, 'src/composables/useChatStream.ts'), 'utf8')

// -- 源码契约 -------------------------------------------------------------
// 会话过期会经由 handleAuthExpired -> chatRuntime.reset() 中止在途流。这类中止
// 不是网络故障，既不能展示"连接中断，正在恢复进度"，也不能再用已清空的凭据
// 去刷新侧栏/账单。

assert.match(
  runtime,
  /if \(error\?\.name !== 'AbortError' && !ctrl\.signal\.aborted\)/,
  'an aborted transport must skip disconnected-stream recovery entirely',
)
assert.match(
  runtime,
  /if \(pane\.operationId !== operationId \|\| !state\.panes\.includes\(pane\)\) return/,
  'a pane dropped by the login reset must not refresh with the cleared token',
)
assert.ok(
  chatStream.includes('await notifyAuthExpiredFromResponseAsync'),
  'a 401 must dispatch session expiry before the stream failure surfaces',
)

// -- 时序行为 -------------------------------------------------------------

type WindowStub = { dispatchEvent: (event: Event) => void }

function installWindow(dispatchEvent: (event: Event) => void): () => void {
  const previous = (globalThis as { window?: WindowStub }).window
  ;(globalThis as { window?: WindowStub }).window = { dispatchEvent }
  return () => {
    ;(globalThis as { window?: WindowStub }).window = previous
  }
}

function idleTimeoutResponse(): Response {
  return new Response(
    JSON.stringify({
      detail: {
        code: 'SESSION_TIMEOUT',
        reason: 'idle_timeout',
        message: '会话已因长时间无操作而失效，请重新登录。',
      },
    }),
    { status: 401, headers: { 'Content-Type': 'application/json' } },
  )
}

test('session expiry is dispatched before a 401 stream failure surfaces', async () => {
  const originalFetch = globalThis.fetch
  const order: string[] = []
  let handle: ReturnType<typeof startChatStream> | null = null
  const restoreWindow = installWindow((event) => {
    if (event.type !== AUTH_EXPIRED_EVENT) return
    order.push('expired')
    // App.vue 的 handleAuthExpired -> clearAuthenticatedState -> chatRuntime.reset()
    // 会在事件处理里同步中止在途流；这里用 handle.abort() 复刻同一效果。
    handle?.abort()
  })
  globalThis.fetch = (async () => idleTimeoutResponse()) as typeof fetch
  try {
    const stream = startChatStream({ messages: [] }, () => undefined, { authToken: 'token-a' })
    handle = stream
    await stream.ready
    await stream.done.catch(() => { order.push('rejected') })
    assert.deepEqual(
      order,
      ['expired', 'rejected'],
      'the runtime store must observe aborted before it handles the failure',
    )
  } finally {
    globalThis.fetch = originalFetch
    restoreWindow()
  }
})

test('a successful stream never announces session expiry', async () => {
  const originalFetch = globalThis.fetch
  const events: string[] = []
  const restoreWindow = installWindow((event) => { events.push(event.type) })
  globalThis.fetch = (async () => new Response('', { status: 200 })) as typeof fetch
  try {
    const stream = startChatStream({ messages: [] }, () => undefined, { authToken: 'token-a' })
    await stream.done
    assert.deepEqual(events, [])
  } finally {
    globalThis.fetch = originalFetch
    restoreWindow()
  }
})

test('an unauthenticated 401 stays silent', async () => {
  const originalFetch = globalThis.fetch
  const events: string[] = []
  const restoreWindow = installWindow((event) => { events.push(event.type) })
  globalThis.fetch = (async () => idleTimeoutResponse()) as typeof fetch
  try {
    const stream = startChatStream({ messages: [] }, () => undefined)
    await stream.done.catch(() => undefined)
    assert.deepEqual(events, [])
  } finally {
    globalThis.fetch = originalFetch
    restoreWindow()
  }
})
