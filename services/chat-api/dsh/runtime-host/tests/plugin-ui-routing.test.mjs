import assert from 'node:assert/strict'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import WebSocket from 'ws'

import { RuntimeHttpServer } from '../src/runtime-http-server.mjs'

const TOKEN = 'runtime-test-token-0123456789abcdef'

async function startHost(root) {
  const host = new RuntimeHttpServer({ storageRoot: join(root, 'storage'), authToken: TOKEN })
  const address = await host.start()
  const base = `http://${address.host}:${address.port}`
  const headers = { authorization: `Bearer ${TOKEN}`, 'content-type': 'application/json' }
  const created = await (await fetch(`${base}/v1/runtimes`, {
    method: 'POST', headers,
    body: JSON.stringify({ isolationKey: 'plugin-ui-route', profileVersion: 'rp-test' }),
  })).json()
  return { host, base, headers, runtimeId: created.runtimeId }
}

test('plugin panel requests reach the runtime instead of falling through to 404', async () => {
  const root = await mkdtemp(join(tmpdir(), 'askai-plugin-ui-route-'))
  try {
    const { host, base, headers, runtimeId } = await startHost(root)
    try {
      const panel = await fetch(`${base}/v1/runtimes/${runtimeId}/plugin-ui/owned/panel`, { headers })
      // 没有声明该插件 → 路由已接通，但策略拒绝
      assert.equal(panel.status, 403)
      const stream = await fetch(`${base}/v1/runtimes/${runtimeId}/plugin-ui/owned/api/remote.mux`, { headers })
      assert.equal(stream.status, 403)
    } finally {
      await host.stop()
    }
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})

function upgradeStatus(url, headers) {
  return new Promise(resolve => {
    const client = new WebSocket(url, { headers })
    const finish = status => { client.terminate(); resolve(status) }
    client.on('unexpected-response', (_request, response) => {
      response.resume()
      response.destroy()
      finish(response.statusCode)
    })
    client.on('error', () => finish(0))
    client.on('open', () => finish(101))
  })
}

test('plugin panel upgrade rejects unauthenticated callers and unknown runtimes', async () => {
  const root = await mkdtemp(join(tmpdir(), 'askai-plugin-ui-upgrade-'))
  try {
    const { host, base, headers, runtimeId } = await startHost(root)
    try {
      const url = `${base.replace('http://', 'ws://')}/v1/runtimes/${runtimeId}/plugin-ui/owned/api/remote.mux`
      assert.equal(await upgradeStatus(url, {}), 401)
      assert.equal(await upgradeStatus(url, { authorization: `Bearer ${TOKEN}` }), 403)
      const unknown = `${base.replace('http://', 'ws://')}/v1/runtimes/dsh-missing/plugin-ui/owned/api/remote.mux`
      assert.equal(await upgradeStatus(unknown, { authorization: `Bearer ${TOKEN}` }), 403)
    } finally {
      await host.stop()
    }
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
