import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtemp, mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises'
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

test('merges newer duplicate journal tails and quarantines stale project directories', async () => {
  const root = await mkdtemp(join(tmpdir(), 'plugin-history-duplicate-'))
  try {
    const header = { type: 'session', version: 4, id: sessionId, createdAt: 1, isSeeded: false, delegationDepth: 0, agentPreset: 'askai-enterprise' }
    const duplicateId = 'dsh-aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'
    const canonical = join(profileRoot(root, newProfile), '--app--', sessionId)
    const legacy = join(profilePath(root, newProfile), sessionId)
    const canonicalOther = join(profileRoot(root, newProfile), '--app--', duplicateId)
    const legacyOther = join(profilePath(root, newProfile), duplicateId)
    await Promise.all([canonical, legacy, canonicalOther, legacyOther].map(dir => mkdir(dir, { recursive: true })))
    const baseEvents = [
      { type: 'workspace-root/change', seq: 0, time: 2, data: { cwd: '/app' } },
      { type: 'turn/start', seq: 1, time: 3, data: {} },
    ]
    const tailEvents = [
      { type: 'turn/end', seq: 2, time: 4, data: {} },
      { type: 'session/end-seed', seq: 3, time: 5, data: {} },
      { type: 'model/selection', seq: 4, time: 6, data: { provider: 'askai-model-gateway', model: 'lmd/deepseek-flash' } },
    ]
    await writeFile(join(canonical, 'session.v4.jsonl'), [
      JSON.stringify({ ...header, cwd: '/app' }), ...baseEvents.map(item => JSON.stringify(item)),
    ].join('\n') + '\n')
    await writeFile(join(legacy, 'session.v4.jsonl'), [
      JSON.stringify(header), ...baseEvents.map(item => JSON.stringify(item)), ...tailEvents.map(item => JSON.stringify(item)),
    ].join('\n') + '\n')
    await writeFile(join(canonicalOther, 'session.v4.jsonl'), [
      JSON.stringify({ ...header, id: duplicateId, cwd: '/app' }), ...baseEvents.map(item => JSON.stringify(item)),
    ].join('\n') + '\n')
    await writeFile(join(legacyOther, 'session.v4.jsonl'), [
      JSON.stringify({ ...header, id: duplicateId }), ...baseEvents.map(item => JSON.stringify(item)), ...tailEvents.map(item => JSON.stringify(item)),
    ].join('\n') + '\n')
    const materializer = new PluginHistoryMaterializer(root)
    const input = { tenantId, targetProfileVersion: newProfile, sessions: [{ profileVersion: newProfile, sessionId }] }
    assert.deepEqual(await materializer.hydrate(input), {
      copied: 0, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
    const merged = (await readFile(join(canonical, 'session.v4.jsonl'), 'utf8')).trimEnd().split('\n').map(line => JSON.parse(line))
    assert.equal(merged[0].cwd, '/app')
    assert.deepEqual(merged.slice(3), tailEvents)
    await assert.rejects(readFile(join(legacy, 'session.v4.jsonl'), 'utf8'), { code: 'ENOENT' })
    await assert.rejects(readFile(join(legacyOther, 'session.v4.jsonl'), 'utf8'), { code: 'ENOENT' })
    const otherMerged = (await readFile(join(canonicalOther, 'session.v4.jsonl'), 'utf8')).trimEnd().split('\n').map(line => JSON.parse(line))
    assert.deepEqual(otherMerged.slice(3), tailEvents)
    assert.deepEqual(await readdir(join(profileRoot(root, newProfile), '--app--')).then(entries => entries.sort()),
      [duplicateId, sessionId].sort())
    assert.deepEqual(await readdir(profilePath(root, newProfile)), [])
    const quarantineRoot = join(root, '.duplicate-sessions', createHash('sha256').update(`tenant:${tenantId}:profile:${newProfile}`).digest('hex'), '_no-cwd')
    assert.equal((await readdir(quarantineRoot)).length, 2)
    assert.deepEqual(await materializer.hydrate(input), {
      copied: 0, refreshed: 0, unavailable: 0, availableSessionIds: [sessionId],
    })
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
