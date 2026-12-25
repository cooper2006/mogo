import assert from 'node:assert/strict'
import test from 'node:test'

import {
  applyDesktopNativeCuaPatchConfig,
  buildDesktopNativeHostRows,
} from '../src/desktop-native/cua-platform-overlay.mjs'
import { ASKAI_DESKTOP_NATIVE_PRESET_ID } from '../src/desktop-native/desktop-native-preset.mjs'

const HELPER_PATH = '/Applications/MOGO.app/Contents/Resources/cua-helper/helper'

function cuaRuntimePatch() {
  return {
    insert: [
      {
        id: 'cua-runtime',
        name: '@deepseek-ai/dsh-cua/runtime-group',
        group: true,
        config: [
          { id: 'cua-provider-registry', name: '@deepseek-ai/dsh-computer-use', inject: ['cuaEnabled'] },
          {
            id: 'cua-macos',
            name: '@deepseek-ai/dsh-cua-macos',
            inject: ['cuaEnabled'],
            disabled: true,
            config: { agentPreset: 'ptc' },
          },
          {
            id: 'cua-windows',
            name: '@deepseek-ai/dsh-cua-windows',
            inject: ['cuaEnabled'],
            config: { agentPreset: 'ptc' },
          },
        ],
      },
    ],
  }
}

test('desktop-native overlay rewrites official CUA provider agentPreset without mutating input', () => {
  const original = [cuaRuntimePatch()]
  const patched = applyDesktopNativeCuaPatchConfig(original, {
    enabled: true,
    enableCua: true,
    cuaHelperPath: HELPER_PATH,
  })
  assert.notEqual(patched, original)
  assert.notEqual(patched[0], original[0])
  const rows = patched[0].insert[0].config
  assert.deepEqual(rows[1].config, {
    agentPreset: ASKAI_DESKTOP_NATIVE_PRESET_ID,
    helperPath: HELPER_PATH,
  })
  assert.deepEqual(rows[2].config, {
    agentPreset: ASKAI_DESKTOP_NATIVE_PRESET_ID,
  })
  assert.equal(rows[1].inject[0], 'cuaEnabled')
  assert.equal(rows[1].disabled, true)
  // 原始官方补丁保持 ptc，不被就地污染。
  assert.deepEqual(original[0].insert[0].config[1].config, { agentPreset: 'ptc' })
  assert.deepEqual(original[0].insert[0].config[2].config, { agentPreset: 'ptc' })
})

test('desktop-native overlay leaves official CUA patch untouched when disabled', () => {
  const original = [cuaRuntimePatch()]
  assert.equal(applyDesktopNativeCuaPatchConfig(original, { enabled: false }), original)
  assert.deepEqual(original[0].insert[0].config[1].config, { agentPreset: 'ptc' })
})

test('desktop-native standalone CUA rows request raw cua registration', () => {
  const rows = buildDesktopNativeHostRows({
    enabled: true,
    enableCua: true,
    cuaHelperPath: HELPER_PATH,
  })
  const cuaRows = rows.filter(row => row.id === 'cua' || row.id === 'cua-win32')
  for (const row of cuaRows) {
    assert.equal(row.config.agentPreset, ASKAI_DESKTOP_NATIVE_PRESET_ID)
  }
  if (process.platform === 'darwin') {
    const mac = rows.find(row => row.id === 'cua')
    assert.ok(mac, 'macOS CUA provider row is present')
    assert.equal(mac.config.helperPath, HELPER_PATH)
  }
})
