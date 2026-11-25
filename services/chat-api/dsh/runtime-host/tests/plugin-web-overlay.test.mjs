import assert from 'node:assert/strict'
import test from 'node:test'

import { buildAskaiHostOverlay } from '../src/official-host/overlay.mjs'

const options = {
  storageRoot: '/tmp/movo-overlay-test',
  askaiPresetRoot: '/tmp/movo-overlay-test/presets',
}

const rows = overlay => new Map(overlay.flatMap(patch => patch.insert ?? []).map(row => [row.id, row]))

test('native DSH web services are composed only for plugin runtimes', async () => {
  const base = await buildAskaiHostOverlay(options)
  const plugin = await buildAskaiHostOverlay({ ...options, pluginWeb: true })

  assert.equal(rows(base).has('plugin-web-server'), false)
  assert.equal(rows(base).has('plugin-client-connection'), false)
  assert.equal(rows(base).has('plugin-client-modules'), false)
  assert.equal(rows(plugin).get('plugin-web-server').name, '@deepseek-ai/dsh-host-webserver')
  assert.equal(rows(plugin).get('plugin-web-server').config.host, '127.0.0.1')
  assert.equal(rows(plugin).get('plugin-web-server').config.port, 0)
  // clientModules 服务缺失时能力快照的 clientModules 恒为空，
  // 插件面板会被判为「无独立前端」而无法发起。
  assert.equal(rows(plugin).get('plugin-client-modules').name, '@deepseek-ai/dsh-client-modules')
  assert.equal(rows(plugin).get('plugin-client-connection').name, '@deepseek-ai/dsh-client-connection')
  // 0.2.x 内核没有 webRuntime 服务（由 dsh-web-app 提供 webApp），
  // 沿用旧版 inject 会让连接行永远等不到服务。
  assert.equal(rows(plugin).get('plugin-client-connection').inject, undefined)
})
