import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { PluginHistoryMaterializer } from '../src/plugin-history-materializer.mjs'

const tenantId = 'tenant-a'
const oldProfile = `rp-${'a'.repeat(24)}`
const newProfile = `rp-${'b'.repeat(24)}`
const sessionId = 'dsh-12345678-1234-1234-1234-123456789abc'

function profilePath(root, profile) {
  const hash = createHash('sha256').update(`tenant:${tenantId}:profile:${profile}`).digest('hex')
  return join(root, hash, '_no-cwd')
}

function profileRoot(root, profile) {
  const hash = createHash('sha256').update(`tenant:${tenantId}:profile:${profile}`).digest('hex')
  return join(root, hash)
}

test('copies a persisted session once into the current user profile', async () => {
  const root = await mkdtemp(join(tmpdir(), 'plugin-history-'))
  try {
    const source = join(profilePath(root, oldProfile), sessionId)
    await mkdir(source, { recursive: true })
    await writeFile(join(source, 'session.v4.jsonl'), 'persisted-session')
    const materializer = new PluginHistoryMaterializer(root)
    const input = { tenantId, targetProfileVersion: newProfile,
      sessions: [{ profileVersion: oldProfile, sessionId }] }
    assert.deepEqual(await materializer.hydrate(input), { copied: 1, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId] })
    assert.deepEqual(await materializer.hydrate(input), { copied: 0, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId] })
    assert.equal(await readFile(join(profilePath(root, newProfile), sessionId, 'session.v4.jsonl'), 'utf8'), 'persisted-session')
    await writeFile(join(source, 'session.v4.jsonl'), 'updated-session')
    const disposed = []
    assert.deepEqual(await materializer.hydrate(input, { beforeReplace: id => disposed.push(id) }), {
      copied: 0, refreshed: 1, unavailable: 0, availableSessionIds: [sessionId],
    })
    assert.deepEqual(disposed, [sessionId])
    assert.equal(await readFile(join(profilePath(root, newProfile), sessionId, 'session.v4.jsonl'), 'utf8'), 'updated-session')
    await assert.rejects(materializer.hydrate({ ...input, sessions: [{ profileVersion: '../other', sessionId }] }), TypeError)
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})

test('migrates a legacy current-profile session to its recorded cwd project', async () => {
  const root = await mkdtemp(join(tmpdir(), 'plugin-history-cwd-'))
  try {
    const legacy = join(profilePath(root, newProfile), sessionId)
    await mkdir(legacy, { recursive: true })
    const header = { type: 'session', version: 4, id: sessionId, createdAt: 1, isSeeded: false, delegationDepth: 0, agentPreset: 'askai-enterprise' }
    const event = { type: 'workspace-root/change', seq: 0, time: 2, data: { cwd: '/app' } }
    await writeFile(join(legacy, 'session.v4.jsonl'), `${JSON.stringify(header)}\n${JSON.stringify(event)}\n`)
    const materializer = new PluginHistoryMaterializer(root)
    const input = { tenantId, targetProfileVersion: newProfile, sessions: [{ profileVersion: newProfile, sessionId }] }
    const disposed = []
    assert.deepEqual(await materializer.hydrate(input, { beforeReplace: id => disposed.push(id) }), {
      copied: 1, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
    assert.deepEqual(disposed, [sessionId])
    await assert.rejects(readFile(join(legacy, 'session.v4.jsonl'), 'utf8'), { code: 'ENOENT' })
    const migrated = join(profileRoot(root, newProfile), '--app--', sessionId, 'session.v4.jsonl')
    const lines = (await readFile(migrated, 'utf8')).trimEnd().split('\n').map(line => JSON.parse(line))
    assert.equal(lines[0].cwd, '/app')
    assert.deepEqual(lines[1], event)
    assert.deepEqual(await materializer.hydrate(input), {
      copied: 0, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})

test('repairs legacy no-cwd headers while copying across profiles once', async () => {
  const root = await mkdtemp(join(tmpdir(), 'plugin-history-cwd-copy-'))
  try {
    const source = join(profilePath(root, oldProfile), sessionId)
    await mkdir(source, { recursive: true })
    const header = { type: 'session', version: 4, id: sessionId, createdAt: 1, isSeeded: false, delegationDepth: 0, agentPreset: 'askai-enterprise' }
    const event = { type: 'workspace-root/change', seq: 0, time: 2, data: { cwd: '/app' } }
    await writeFile(join(source, 'session.v4.jsonl'), `${JSON.stringify(header)}\n${JSON.stringify(event)}\n`)
    const materializer = new PluginHistoryMaterializer(root)
    const input = { tenantId, targetProfileVersion: newProfile, sessions: [{ profileVersion: oldProfile, sessionId }] }
    assert.deepEqual(await materializer.hydrate(input), {
      copied: 1, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
    const migrated = join(profileRoot(root, newProfile), '--app--', sessionId, 'session.v4.jsonl')
    const lines = (await readFile(migrated, 'utf8')).trimEnd().split('\n').map(line => JSON.parse(line))
    assert.equal(lines[0].cwd, '/app')
    assert.deepEqual(await materializer.hydrate(input), {
      copied: 0, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
