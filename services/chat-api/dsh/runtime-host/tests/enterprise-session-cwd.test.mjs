import assert from 'node:assert/strict'
import { mkdtemp, readdir, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { KernelRuntime } from '../src/kernel-runtime.mjs'

test('enterprise sessions without a workspace record the runtime cwd in their header', async () => {
  const root = await mkdtemp(join(tmpdir(), 'askai-enterprise-cwd-'))
  const runtime = new KernelRuntime({
    runtimeId: 'enterprise-cwd-runtime', isolationKey: 'tenant:user:enterprise-cwd',
    profileVersion: 'enterprise-cwd-profile', storageRoot: root,
    modelProfile: {
      profileVersion: 'enterprise-cwd-profile', modelInstanceId: 'model-1', modelName: 'model-1',
      displayName: 'Model', gatewayUrl: 'http://127.0.0.1:9/model', accessToken: 'ephemeral',
    },
  })
  try {
    await runtime.start()
    const session = await runtime.createSession({ sessionId: 'enterprise-cwd-session' })
    assert.equal(session.workingDirectory, process.cwd())
    const projects = await readdir(runtime.storageRoot, { withFileTypes: true })
    assert.ok(projects.some(entry => entry.isDirectory() && entry.name !== '_no-cwd' && entry.name.startsWith('--')))
  } finally {
    await runtime.dispose()
    await rm(root, { recursive: true, force: true })
  }
})
