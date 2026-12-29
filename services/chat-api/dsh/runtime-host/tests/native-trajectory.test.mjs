import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import vm from 'node:vm'
import WebSocket, { WebSocketServer } from 'ws'

import { NativePluginWeb } from '../src/native-plugin-web.mjs'
import { injectNativeClientShell } from '../src/plugin-client-boot.mjs'
import { allowedNativeSurfaceRequest } from '../src/plugin-ui-route-policy.mjs'

const OFFICIAL_IDS = [
  '@deepseek-ai/dsh-client-ui-layout',
  '@deepseek-ai/dsh-client-ui-conversation',
  '@deepseek-ai/dsh-client-ui-trajectory',
  'plugin-view',
]

test('native shell keeps every official module and appends the trajectory adapter', () => {
  const html = `<script>globalThis["__DSH_BOOT__"] = ${JSON.stringify({
    entries: OFFICIAL_IDS.map(id => ({ id, url: `/${id}.js`, inject: [] })),
    batches: [{ phase: 'bootstrap', entries: OFFICIAL_IDS }],
  })}</script>`
  const output = injectNativeClientShell(html)
  const boot = JSON.parse(output.match(/globalThis\["__DSH_BOOT__"\] = (.*?)<\/script>/s)[1])
  for (const id of OFFICIAL_IDS) {
    assert.ok(boot.entries.some(entry => entry.id === id), `keeps ${id}`)
  }
  const adapter = boot.entries.find(entry => entry.id === 'movo-native-trajectory-shell')
  assert.ok(adapter, 'adapter entry is appended')
  assert.equal(adapter.url.startsWith('/movo-native-trajectory.js?rev='), true)
  assert.ok(adapter.inject.includes('@deepseek-ai/dsh-client-ui-trajectory'))
  const batch = boot.batches.find(item => item.phase === 'application' && item.entries.includes(adapter.id))
  assert.ok(batch, 'adapter has an application batch')
  assert.equal(injectNativeClientShell(output).match(/movo-native-trajectory-shell/g).length,
    output.match(/movo-native-trajectory-shell/g).length, 'injection is idempotent')
})

test('native route policy allows read-only endpoints and rejects writes', () => {
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'HEAD', path: '/assets/app.js' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/plugins/x.js' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/session/list' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/toolResults/watch' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/workspace/checkResources' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/open-in-app/apps' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/manifest.webmanifest' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/remoteConnection/status' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/dynamicCordisRunner/inventory' }), true)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/settings/mutate' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/deviceHub/reportBrowserDetails' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/dynamicCordisRunner/syncInspectManifest' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/session/create', body: '{}' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/session/delete' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/unknown/read' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/api/session/list' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'POST', path: '/api/../session/create' }), false)
  assert.equal(allowedNativeSurfaceRequest({ method: 'GET', path: '/other' }), false)
})

test('native adapter applies theme and locale without writing host settings', async () => {
  const source = await readFile(new URL('../src/plugin-client-shell/native-trajectory.js', import.meta.url), 'utf8')
  const hostWrites = []
  const makeHost = (value) => ({
    getSnapshot: () => ({ value }),
    set: async (...args) => { hostWrites.push(args); return false },
    mutate: async (...args) => { hostWrites.push(args); return false },
  })
  const theme = {
    host: makeHost({ preference: 'light' }),
    preference: 'light',
    snapshot: null,
    setTheme(id) {
      this.preference = id
      const host = this.host
      this.pendingWrites = 1
      void Promise.resolve(host.set('theme', id)).finally(() => {
        this.pendingWrites -= 1
        const section = this.host.getSnapshot().value
        if (section !== undefined) this.preference = section.preference
      })
      this.publish()
    },
    publish() { this.snapshot = this.preference },
  }
  const locale = {
    host: makeHost({ preference: 'zh' }),
    active: 'zh',
    adopt(host) {
      const section = host.getSnapshot().value
      if (section !== undefined) this.active = section.preference
    },
    setLocale(id) {
      this.active = id
      void this.host?.set('locale', id)
    },
  }
  const lateSettingsHostChange = () => locale.adopt(makeHost({ preference: 'zh' }))
  let loaded
  const documentElement = { style: {}, dataset: {}, lang: '' }
  const sandbox = {
    URLSearchParams,
    location: { search: '?session=s1&theme=dark&locale=en' },
    document: {
      documentElement,
      querySelector: () => null,
      createElement: () => ({ dataset: {}, textContent: '' }),
      head: { appendChild: () => {} },
      getElementById: () => null,
    },
    parent: { postMessage: () => {} },
    MutationObserver: class { observe() {} },
    setTimeout,
    console,
  }
  sandbox.window = sandbox
  sandbox.window.__ModuleLoader__ = { load(module) { loaded = module } }
  vm.runInNewContext(source, sandbox)
  const plugin = loaded.factory(() => {})
  plugin.apply({
    sessions: {},
    uiWorkspace: { openSession() { throw new Error('stop after preference setup') } },
    theme,
    locale,
  })
  await new Promise(resolve => setImmediate(resolve))
  lateSettingsHostChange()
  assert.equal(theme.preference, 'dark')
  assert.equal(theme.snapshot, 'dark')
  assert.equal(locale.active, 'en')
  assert.equal(documentElement.style.colorScheme, 'dark')
  assert.equal(documentElement.lang, 'en')
  assert.deepEqual(hostWrites, [])
})

async function startBridge() {
  const requests = []
  const native = createServer((request, response) => {
    requests.push({ url: request.url, method: request.method })
    if (request.url === '/?token=internal') {
      response.writeHead(303, { location: './', 'set-cookie': 'dsh_session=internal-cookie; path=/' })
      response.end()
      return
    }
    if (request.headers.cookie !== 'dsh_session=internal-cookie') {
      response.writeHead(401)
      response.end()
      return
    }
    if (request.url === '/' && request.method === 'GET') {
      response.writeHead(200, {
        'content-type': 'text/html',
        'set-cookie': 'should-not-leak=1',
      })
      response.end('<script>globalThis["__DSH_BOOT__"] = {"entries":[{"id":"@deepseek-ai/dsh-client-ui-trajectory","url":"/t.js","inject":[]}],"batches":[]}</script>')
      return
    }
    response.writeHead(200, { 'content-type': 'application/json', 'set-cookie': 'also-hidden=1' })
    response.end(JSON.stringify({ path: request.url, method: request.method }))
  })
  await new Promise(resolve => native.listen(0, '127.0.0.1', resolve))
  const ctx = { get: name => ({
    webServer: { port: native.address().port },
    connection: { authenticatedUrl: url => `${url}?token=internal` },
  })[name] }
  const bridge = new NativePluginWeb(ctx, [])
  const outer = createServer((request, response) => {
    bridge.proxyNative(request.url, request, response).catch(error => {
      response.writeHead(500)
      response.end(String(error))
    })
  })
  await new Promise(resolve => outer.listen(0, '127.0.0.1', resolve))
  return { native, outer, bridge, requests }
}

test('native surface serves the adapter, injects the shell and keeps cookies internal', async () => {
  const { native, outer, requests } = await startBridge()
  try {
    const base = `http://127.0.0.1:${outer.address().port}`
    const shell = await fetch(`${base}/movo-native-trajectory.js`)
    assert.equal(shell.status, 200)
    assert.match(shell.headers.get('content-type'), /javascript/)
    assert.match(await shell.text(), /movo-native-trajectory-shell/)

    const page = await fetch(`${base}/`)
    assert.equal(page.status, 200)
    const html = await page.text()
    assert.match(html, /movo-native-trajectory-shell/)
    assert.match(html, /@deepseek-ai\/dsh-client-ui-trajectory/)
    assert.equal(page.headers.get('set-cookie'), null)

    const read = await fetch(`${base}/api/session/list`, { method: 'POST', body: '{}' })
    assert.equal(read.status, 200)
    assert.deepEqual(await read.json(), { path: '/api/session/list', method: 'POST' })
    assert.equal(read.headers.get('set-cookie'), null)

    const write = await fetch(`${base}/api/session/create`, { method: 'POST', body: '{}' })
    assert.equal(write.status, 403)
    assert.equal((await fetch(`${base}/api/pluginManager/installBundle`, { method: 'POST' })).status, 403)
    assert.equal((await fetch(`${base}/other`)).status, 403)

    const beforeIgnored = requests.length
    for (const endpoint of [
      'dynamicCordisRunner/syncInspectManifest',
      'deviceHub/reportBrowserDetails',
      'deviceHub/reportRecognition',
    ]) {
      const rpcId = `rpc-${endpoint.replace('/', '-')}`
      const ignored = await fetch(`${base}/api/${endpoint}`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ type: 'client-request', rpcId, method: endpoint, payload: {} }),
      })
      assert.equal(ignored.status, 200)
      assert.deepEqual(await ignored.json(), {
        type: 'server-response',
        rpcId,
        result: { ok: true, value: null },
      })
    }
    assert.equal(requests.length, beforeIgnored, 'ignored side-channel RPCs are not forwarded to DSH')
    const invalidIgnored = await fetch(`${base}/api/deviceHub/reportBrowserDetails`, { method: 'POST', body: '{}' })
    assert.equal(invalidIgnored.status, 400)
  } finally {
    await new Promise(resolve => outer.close(resolve))
    await new Promise(resolve => native.close(resolve))
  }
})

test('native stream forwards read-only tool results and closes on write streams', async () => {
  const native = createServer((request, response) => {
    response.writeHead(303, { 'set-cookie': 'dsh_session=internal-cookie; path=/' })
    response.end()
  })
  const nativeSockets = new WebSocketServer({ noServer: true })
  native.on('upgrade', (request, socket, head) => {
    if (request.headers.cookie !== 'dsh_session=internal-cookie') { socket.destroy(); return }
    nativeSockets.handleUpgrade(request, socket, head, peer => {
      peer.on('message', data => peer.send(data))
    })
  })
  await new Promise(resolve => native.listen(0, '127.0.0.1', resolve))
  const ctx = { get: name => ({
    webServer: { port: native.address().port },
    connection: { authenticatedUrl: url => `${url}?token=internal` },
  })[name] }
  const bridge = new NativePluginWeb(ctx, [])
  const outer = createServer()
  outer.on('upgrade', (request, socket, head) => {
    bridge.proxyNativeUpgrade(request, socket, head).catch(() => socket.destroy())
  })
  await new Promise(resolve => outer.listen(0, '127.0.0.1', resolve))
  try {
    const client = new WebSocket(`ws://127.0.0.1:${outer.address().port}/api/remote.mux`)
    await new Promise(resolve => client.once('open', resolve))
    const received = new Promise(resolve => client.once('message', data => resolve(JSON.parse(String(data)))))
    client.send(JSON.stringify({ type: 'open', streamId: '1', endpoint: 'toolResults/watch', payload: {} }))
    assert.equal((await received).endpoint, 'toolResults/watch')
    const closed = new Promise(resolve => client.once('close', resolve))
    client.send(JSON.stringify({ type: 'open', streamId: '2', endpoint: 'session/create', payload: {} }))
    await closed
  } finally {
    for (const peer of nativeSockets.clients) peer.terminate()
    await new Promise(resolve => outer.close(resolve))
    await new Promise(resolve => nativeSockets.close(resolve))
    await new Promise(resolve => native.close(resolve))
  }
})
