import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { packageManagerEnvironment } from '../src/official-host/pnpm-offline-config.mjs'

test('DSH package manager points the imported pnpm store and cache into the mounted volume', async () => {
  const root = await mkdtemp(join(tmpdir(), 'movo-pnpm-offline-'))
  try {
    const environment = packageManagerEnvironment({ MOGO_OFFLINE_PACKAGE_ROOT: root })
    assert.equal(environment.pnpm_config_store_dir, join(root, 'pnpm'))
    assert.equal(environment.pnpm_config_cache_dir, join(root, 'pnpm-cache'))
    assert.equal(environment.pnpm_config_prefer_offline, 'true')
    assert.equal(environment.pnpm_config_offline, 'false')
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})

test('strict offline mode requires both the marker and a populated offline store', async () => {
  const root = await mkdtemp(join(tmpdir(), 'movo-pnpm-offline-'))
  try {
    await writeFile(join(root, 'offline-only'), '')
    // 只有标记、离线库为空：强制 offline 会让每次安装都以 ENOTCACHED 失败，因此不开。
    assert.equal(packageManagerEnvironment({ MOGO_OFFLINE_PACKAGE_ROOT: root }).pnpm_config_offline, 'false')
    await mkdir(join(root, 'pnpm'), { recursive: true })
    assert.equal(packageManagerEnvironment({ MOGO_OFFLINE_PACKAGE_ROOT: root }).pnpm_config_offline, 'false')
    await writeFile(join(root, 'pnpm', 'index.json'), '{}')
    assert.equal(packageManagerEnvironment({ MOGO_OFFLINE_PACKAGE_ROOT: root }).pnpm_config_offline, 'true')
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
