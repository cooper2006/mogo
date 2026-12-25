import assert from 'node:assert/strict'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { KernelRuntime } from '../src/kernel-runtime.mjs'
import { sendText, waitFor, withModelServer } from './support/runtime-admission.mjs'

function turnEnded(runtime, sessionId) {
  return runtime.events(sessionId, -1).some(event => event.nativeType === 'turn/end')
}

/**
 * Changing a Conversation's model rotates its Runtime Profile: the successor
 * Session is created from the predecessor's event seed. That seed carries the
 * predecessor's `model/selection` event, and DSH prefers a recorded selection
 * over the live AgentOptions -- so the successor used to keep asking the
 * gateway for the OLD model and the turn died with
 * `profile model mismatch: <old model>` before any request was sent.
 *
 * The gateway records the model of every request it receives. A fixed build
 * records only the predecessor's model; a correct one records the successor's
 * model too.
 */
test('a rotated Session asks the gateway for the new model, not the inherited one', async () => {
  const requested = []
  await withModelServer(async (request, response) => {
    let body = ''
    for await (const chunk of request) body += chunk
    requested.push(JSON.parse(body).model)
    response.writeHead(200, { 'content-type': 'application/x-ndjson' })
    response.end('{"type":"text-delta","text":"ok"}\n{"type":"finish","reason":{"kind":"stop"}}\n')
  }, async (gatewayUrl) => {
    const root = await mkdtemp(join(tmpdir(), 'askai-model-rotation-'))
    const profileA = {
      profileVersion: 'profile-a',
      modelInstanceId: 'model-a',
      modelName: 'model-a',
      displayName: 'Model A',
      // DSH 0.4 prices the target route before a model switch; without a
      // context window the switch fails with MODEL_SWITCH_COMPACTION_FAILED.
      contextWindow: 128000,
      gatewayUrl,
      accessToken: 'rotation-token',
    }
    const profileB = {
      ...profileA,
      profileVersion: 'profile-b',
      modelInstanceId: 'model-b',
      modelName: 'model-b',
      displayName: 'Model B',
    }
    try {
      const predecessor = new KernelRuntime({
        runtimeId: 'runtime-a',
        isolationKey: 'tenant:runtime-a',
        profileVersion: 'profile-a',
        storageRoot: root,
        modelProfile: profileA,
      })
      await predecessor.start()
      await predecessor.createSession({ sessionId: 'parent', cwd: root })
      sendText(predecessor, 'parent', 'predecessor turn')
      await waitFor(() => turnEnded(predecessor, 'parent'), 'the predecessor turn did not finish')
      const seed = await predecessor.exportCompletedSeed('parent')
      assert.ok(seed.length > 0, 'the predecessor produced no seed')
      await predecessor.dispose()

      const successor = new KernelRuntime({
        runtimeId: 'runtime-b',
        isolationKey: 'tenant:runtime-b',
        profileVersion: 'profile-b',
        storageRoot: root,
        modelProfile: profileB,
      })
      await successor.start()
      await successor.createSession({
        sessionId: 'child',
        cwd: root,
        seed,
        parentSessionId: 'parent',
      })
      sendText(successor, 'child', 'successor turn')
      await waitFor(() => turnEnded(successor, 'child'), 'the successor turn did not finish')
      const selections = successor.events('child', -1)
        .filter(event => event.nativeType === 'model/selection')
      await successor.dispose()

      assert.deepEqual(requested, ['model-a', 'model-b'])
      // The successor records its own route exactly once: the turn-time
      // re-assertion must not append a second event for the same route.
      assert.equal(selections.length, 1)
      assert.equal(selections[0].data.model, 'model-b')
    } finally {
      await rm(root, { recursive: true, force: true })
    }
  })
})
