import assert from 'node:assert/strict'
import test from 'node:test'
import { NativeTurnCoordinator } from './native_turn_coordinator'

function makeCoordinator(options: {
  startTurn?: (sessionId: string, messageId: string) => Promise<void>
  streamNdjson?: () => Promise<void>
} = {}) {
  const projected: any[] = []
  const cancelled: string[] = []
  const nativeEvents: Array<{ sessionId: string; isLive: boolean }> = []
  let streamCount = 0
  const api: any = {
    request: async () => ({}),
    streamNdjson: async (_path: string, _listener: (evt: any) => void) => {
      streamCount += 1
      if (options.streamNdjson) await options.streamNdjson()
    },
  }
  const bindings: any = {
    startTurn: async (sessionId: string, messageId: string) => {
      if (options.startTurn) await options.startTurn(sessionId, messageId)
    },
    cancelTurn: async (sessionId: string, cause?: string) => { cancelled.push(`${sessionId}:${cause}`) },
    projectEvents: async (_sessionId: string, _messageId: string, events: any[]) => { projected.push(...events) },
  }
  const coordinator = new NativeTurnCoordinator(
    api, bindings, undefined,
    (sessionId, _conversationId, isLive) => nativeEvents.push({ sessionId, isLive }),
  )
  return { coordinator, projected, cancelled, nativeEvents, getStreamCount: () => streamCount }
}

const baseParams = (after: number, messageId: string) => ({
  runtimeId: 'rt-1', sessionId: 'sess-1', conversationId: 'conv-1', messageId,
  text: 'hello', after, onRoleRevoked: async () => {},
})

test('unexpected projection stream EOF emits a terminal run.failed event', async () => {
  const { coordinator, projected } = makeCoordinator({
    streamNdjson: async () => { throw new Error('EOF') },
  })
  try {
    await coordinator.beginProjectedTurn(baseParams(-1, 'm-eof'))
    for (let i = 0; i < 20 && !projected.some(e => e.type === 'run.failed'); i += 1) {
      await new Promise(resolve => setTimeout(resolve, 10))
    }
    const failure = projected.find(e => e.type === 'run.failed')
    assert.ok(failure, 'EOF must produce a terminal run.failed event')
    assert.equal(failure.v, 3)
    assert.equal(failure.payload.message, 'Event stream disconnected')
    assert.ok(failure.stream_seq >= 0)
  } finally {
    coordinator.clear()
  }
})

test('superseded beginProjectedTurn never cancels the newer active turn', async () => {
  let releaseFirst!: () => void
  const firstStart = new Promise<void>(resolve => { releaseFirst = resolve })
  const { coordinator, cancelled, nativeEvents } = makeCoordinator({
    startTurn: async (_sessionId, messageId) => {
      if (messageId === 'm-1') await firstStart
    },
  })
  try {
    const first = coordinator.beginProjectedTurn(baseParams(-1, 'm-1'))
    await Promise.resolve()
    const second = await coordinator.beginProjectedTurn(baseParams(10, 'm-2'))
    assert.ok(second)
    releaseFirst()
    assert.equal(await first, null)
    assert.deepEqual(cancelled, [], 'must not cancelTurn without messageId');
    (coordinator as any).dispatchNativeEvent('sess-1', {
      cursor: 11, nativeType: 'turn/end', time: Date.now(), data: { reason: 'stop' },
    } as any)
    assert.equal(nativeEvents.at(-1)?.isLive, true, 'newer turn liveTurnAfter must stay intact')
  } finally {
    coordinator.clear()
  }
})

test('renderer stream failure emits a contract-valid v3 run.failed event', async () => {
  const events: any[] = []
  const api: any = {
    request: async () => ({}),
    streamNdjson: async () => { throw new Error('renderer stream lost') },
  }
  const coordinator = new NativeTurnCoordinator(api, undefined)
  const stop = coordinator.subscribeRendererStream('rt-1', 'sess-1', 'conv-1', 5, e => events.push(e))
  for (let i = 0; i < 20 && !events.some(e => e.type === 'run.failed'); i += 1) {
    await new Promise(resolve => setTimeout(resolve, 10))
  }
  stop()
  const failure = events.find(e => e.type === 'run.failed')
  assert.ok(failure, 'renderer stream failure must emit run.failed')
  assert.equal(failure.v, 3)
  assert.equal(failure.stream_seq, 6)
  assert.deepEqual(failure.payload, { reason: 'desktop_runtime_error', message: 'Local event stream disconnected' })
})
