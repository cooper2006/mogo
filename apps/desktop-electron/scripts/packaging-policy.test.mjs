import assert from 'node:assert/strict'
import test from 'node:test'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { resolveMogoSource } from './mogo-source.mjs'

const require = createRequire(import.meta.url)
const writeUpdateConfig = require('./write-update-config.cjs')

test('source resolves to this checkout without AskAI or a lock file', () => {
  const previous = process.env.MOGO_SOURCE_DIR
  delete process.env.MOGO_SOURCE_DIR
  try { assert.equal(resolveMogoSource(), resolve(fileURLToPath(new URL('../../..', import.meta.url)))) }
  finally { if (previous !== undefined) process.env.MOGO_SOURCE_DIR = previous }
})

test('packaging embeds only an explicitly selected update service', async () => {
  const root = await mkdtemp(join(tmpdir(), 'desktop-policy-'))
  const previous = process.env.MOGO_UPDATE_BASE_URL
  const context = {
    electronPlatformName: 'linux', arch: 1,
    packager: { getResourcesDir: () => root, appInfo: { updaterCacheDirName: 'test-cache' } },
  }
  try {
    delete process.env.MOGO_UPDATE_BASE_URL
    await writeUpdateConfig(context)
    await assert.rejects(readFile(join(root, 'app-update.yml')), { code: 'ENOENT' })
    process.env.MOGO_UPDATE_BASE_URL = 'https://updates.example.test/desktop/'
    await writeUpdateConfig(context)
    const config = await readFile(join(root, 'app-update.yml'), 'utf8')
    assert.match(config, /https:\/\/updates.example.test\/desktop\/linux\/x64/)
    assert.match(config, /^url: "https:\/\/updates.example.test\/desktop\/linux\/x64"$/m)
    assert.doesNotMatch(config, /aliyuncs|MOGO_NOTARY/)
    for (const invalid of [
      'http://updates.example.test/desktop',
      'file:///tmp/updates',
      'not a url',
      'https://user:secret@updates.example.test/desktop',
      'https://updates.example.test/desktop?token=1',
    ]) {
      process.env.MOGO_UPDATE_BASE_URL = invalid
      await assert.rejects(writeUpdateConfig(context), /MOGO_UPDATE_BASE_URL/)
    }
    delete process.env.MOGO_UPDATE_BASE_URL
    await writeUpdateConfig(context)
    await assert.rejects(readFile(join(root, 'app-update.yml')), { code: 'ENOENT' })
  } finally {
    if (previous === undefined) delete process.env.MOGO_UPDATE_BASE_URL
    else process.env.MOGO_UPDATE_BASE_URL = previous
    await rm(root, { recursive: true, force: true })
  }
})
test('windows update config requires the signing publisher name', async () => {
  const root = await mkdtemp(join(tmpdir(), 'desktop-win-policy-'))
  const previous = process.env.MOGO_UPDATE_BASE_URL
  const previousPublisher = process.env.MOGO_UPDATE_PUBLISHER_NAME
  const context = {
    electronPlatformName: 'win32', arch: 1,
    packager: { getResourcesDir: () => root, appInfo: { updaterCacheDirName: 'test-cache' } },
  }
  try {
    process.env.MOGO_UPDATE_BASE_URL = 'https://updates.example.test/desktop/'
    delete process.env.MOGO_UPDATE_PUBLISHER_NAME
    await assert.rejects(writeUpdateConfig(context), /MOGO_UPDATE_PUBLISHER_NAME/)
    process.env.MOGO_UPDATE_PUBLISHER_NAME = 'CN=Mogo'
    await assert.rejects(writeUpdateConfig(context), /MOGO_UPDATE_PUBLISHER_NAME/)
    process.env.MOGO_UPDATE_PUBLISHER_NAME = 'CN=Mogo, O=Example Co.'
    await writeUpdateConfig(context)
    const config = await readFile(join(root, 'app-update.yml'), 'utf8')
    assert.match(config, /^publisherName: "CN=Mogo, O=Example Co\."$/m)
  } finally {
    if (previous === undefined) delete process.env.MOGO_UPDATE_BASE_URL
    else process.env.MOGO_UPDATE_BASE_URL = previous
    if (previousPublisher === undefined) delete process.env.MOGO_UPDATE_PUBLISHER_NAME
    else process.env.MOGO_UPDATE_PUBLISHER_NAME = previousPublisher
    await rm(root, { recursive: true, force: true })
  }
})
