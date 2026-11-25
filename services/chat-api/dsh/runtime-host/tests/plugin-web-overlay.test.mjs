import assert from 'node:assert/strict'
import test from 'node:test'

import { buildAskaiHostOverlay } from '../src/official-host/overlay.mjs'

const options = {
  storageRoot: '/tmp/movo-overlay-test',
  askaiPresetRoot: '/tmp/movo-overlay-test/presets',
}

const rows = overlay => new Map(overlay.flatMap(patch => patch.insert ?? []).map(row => [row.id, row]))
const patches = overlay => new Map(overlay.filter(patch => patch.insert === undefined).map(row => [row.id, row]))

test('native DSH web rows come from dsh-web-app, not a hand-written overlay', async () => {
  const base = await buildAskaiHostOverlay(options)
  // 真实组合里 web-app 的 insert 行已在 occupiedIds 中（composition 传入），
  // 这里模拟同样条件，验证 overlay 只下发 config 补丁。
  const plugin = await buildAskaiHostOverlay({
    ...options,
    browserSurface: true,
    occupiedIds: new Set(['web-runtime']),
  })

  for (const overlay of [base, plugin]) {
    assert.equal(rows(overlay).has('plugin-web-server'), false)
    assert.equal(rows(overlay).has('plugin-client-connection'), false)
    assert.equal(rows(overlay).has('plugin-client-modules'), false)
  }
  // 面板依赖官方 web 平面的副作用被收紧：不打开浏览器、不打印带 token 的 URL。
  assert.equal(base.some(patch => patch.id === 'web-runtime'), false)
  assert.deepEqual(patches(plugin).get('web-runtime').config, {
    openBrowser: false,
    printUrl: false,
    surfaceContext: false,
  })
})