import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, mkdir, writeFile, readlink, symlink, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { bootstrapKernelModules } from '../src/bootstrap-kernel-modules.mjs'

const TRAIN = '0.2.3-alpha.4'

async function makeAppRoot(layout) {
  const root = await mkdtemp(join(tmpdir(), 'dsh-kernel-bootstrap-'))
  await mkdir(join(root, 'node_modules', '@deepseek-ai'), { recursive: true })
  await mkdir(join(root, 'node_modules', '.pnpm'), { recursive: true })
  await writeFile(
    join(root, 'package.json'),
    JSON.stringify({ dependencies: { '@deepseek-ai/dsh': TRAIN } }),
  )
  for (const [name, version] of Object.entries(layout.hoisted ?? {})) {
    const dir = join(root, 'node_modules', '@deepseek-ai', name)
    await mkdir(dir, { recursive: true })
    await writeFile(join(dir, 'package.json'), JSON.stringify({ name: `@deepseek-ai/${name}`, version }))
  }
  for (const [entry, [name, version]] of Object.entries(layout.virtual ?? {})) {
    const dir = join(root, 'node_modules', '.pnpm', entry, 'node_modules', '@deepseek-ai', name)
    await mkdir(dir, { recursive: true })
    await writeFile(join(dir, 'package.json'), JSON.stringify({ name: `@deepseek-ai/${name}`, version }))
  }
  return root
}

const VIRTUAL = {
  [`@deepseek-ai+dsh-home-paths@${TRAIN}_@deepseek-ai+cordis@4.2.0-alpha.3`]: ['dsh-home-paths', TRAIN],
  [`@deepseek-ai+dsh-base@${TRAIN}_02892ebd1ea7c5c6b297735b31a7eb51`]: ['dsh-base', TRAIN],
  '@deepseek-ai+dsh-legacy@0.2.1-rc.3_abc123': ['dsh-legacy', '0.2.1-rc.3'],
  '@deepseek-ai+schemastery@3.19.0_x': ['schemastery', '3.19.0'],
}

test('exposes virtual-store kernel packages to isolate profiles', async t => {
  const root = await makeAppRoot({ hoisted: { 'dsh-llm': TRAIN }, virtual: VIRTUAL })
  t.after(() => rm(root, { recursive: true, force: true }))

  const summary = await bootstrapKernelModules({ appRoot: root })
  assert.equal(summary.created, 3)
  assert.deepEqual(summary.failed, [])

  const target = join(root, 'host-profile-home', 'node_modules', '@deepseek-ai')
  const linked = await readlink(join(target, 'dsh-home-paths'))
  assert.ok(linked.includes(`@deepseek-ai+dsh-home-paths@${TRAIN}`))
  // 非内核包各有自己的版本线，不受内核版本约束
  assert.match(await readlink(join(target, 'schemastery')), /schemastery@3\.19\.0/)
})

test('redirects kernel module links to a writable profile home', async t => {
  const root = await makeAppRoot({ hoisted: { 'dsh-llm': TRAIN }, virtual: VIRTUAL })
  const profileHome = await mkdtemp(join(tmpdir(), 'dsh-profile-home-'))
  t.after(() => rm(root, { recursive: true, force: true }))
  t.after(() => rm(profileHome, { recursive: true, force: true }))

  const summary = await bootstrapKernelModules({ appRoot: root, profileHome })
  assert.equal(summary.created, 3)
  const target = join(profileHome, 'node_modules', '@deepseek-ai')
  const linked = await readlink(join(target, 'dsh-home-paths'))
  assert.ok(linked.includes(`@deepseek-ai+dsh-home-paths@${TRAIN}`))
  await assert.rejects(readlink(join(root, 'host-profile-home', 'node_modules', '@deepseek-ai', 'dsh-home-paths')))
})

test('leaves already hoisted packages to the top-level node_modules', async t => {
  const root = await makeAppRoot({ hoisted: { 'dsh-llm': TRAIN }, virtual: VIRTUAL })
  t.after(() => rm(root, { recursive: true, force: true }))

  await bootstrapKernelModules({ appRoot: root })
  const target = join(root, 'host-profile-home', 'node_modules', '@deepseek-ai')
  await assert.rejects(readlink(join(target, 'dsh-llm')))
})

test('refuses to link a package from another release train', async t => {
  const root = await makeAppRoot({ hoisted: {}, virtual: VIRTUAL })
  t.after(() => rm(root, { recursive: true, force: true }))

  const summary = await bootstrapKernelModules({ appRoot: root })
  const target = join(root, 'host-profile-home', 'node_modules', '@deepseek-ai')
  await assert.rejects(readlink(join(target, 'dsh-legacy')))
  assert.ok(summary.skipped.some(reason => reason.startsWith('dsh-legacy:')))
})

test('keeps existing links and rebuilds stale ones', async t => {
  const root = await makeAppRoot({ hoisted: {}, virtual: VIRTUAL })
  t.after(() => rm(root, { recursive: true, force: true }))

  await bootstrapKernelModules({ appRoot: root })
  const target = join(root, 'host-profile-home', 'node_modules', '@deepseek-ai')
  const second = await bootstrapKernelModules({ appRoot: root })
  assert.equal(second.created, 0)
  assert.equal(second.kept, 3)

  const stale = join(root, 'stale-target')
  await mkdir(stale, { recursive: true })
  await rm(join(target, 'dsh-base'))
  await symlink(stale, join(target, 'dsh-base'))
  const third = await bootstrapKernelModules({ appRoot: root })
  assert.equal(third.replaced, 1)
  assert.ok((await readlink(join(target, 'dsh-base'))).includes(`dsh-base@${TRAIN}`))
})
