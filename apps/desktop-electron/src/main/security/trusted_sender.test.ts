import assert from 'node:assert/strict'
import test from 'node:test'
import type { BrowserWindow } from 'electron'
import { assertTrustedSender, isTrustedSender, trustedHandle } from './trusted_sender'

const UI_URL = 'http://127.0.0.1:45123/index.html'

function fixture(frameUrl: string | null = UI_URL, senderMatches = true, mainFrame = true) {
  const mainFrameRef: Record<string, unknown> = {}
  const frame = frameUrl === null ? null : (mainFrame ? mainFrameRef : {})
  if (frame && frameUrl !== null) (frame as { url?: string }).url = frameUrl
  const webContents = { mainFrame: mainFrameRef }
  const sender = senderMatches ? webContents : {}
  const window = { webContents } as unknown as BrowserWindow
  const event = { sender, senderFrame: frame } as Parameters<typeof isTrustedSender>[0]
  return { event, window }
}

test('accepts the main frame on the trusted UI origin', () => {
  const { event, window } = fixture()
  assert.equal(isTrustedSender(event, window, UI_URL), true)
  assert.doesNotThrow(() => assertTrustedSender(event, window, UI_URL))
})

test('rejects a foreign webContents sender', () => {
  const { event, window } = fixture(UI_URL, false)
  assert.equal(isTrustedSender(event, window, UI_URL), false)
})

test('rejects non-main frames and foreign origins', () => {
  assert.equal(isTrustedSender(fixture(UI_URL, true, false).event, fixture().window, UI_URL), false)
  const foreign = fixture('https://evil.example/page')
  assert.equal(isTrustedSender(foreign.event, foreign.window, UI_URL), false)
  const missing = fixture(null)
  assert.equal(isTrustedSender(missing.event, missing.window, UI_URL), false)
})

test('trustedHandle enforces the check before running the listener', async () => {
  const { event, window } = fixture('https://evil.example/page')
  const good = fixture()
  let registered: ((...args: unknown[]) => unknown) | null = null
  const ipcMain = {
    handle: (_channel: string, listener: (...args: any[]) => unknown) => { registered = listener },
  } as { handle: (channel: string, listener: (event: any, ...args: any[]) => unknown) => void }
  const handle = trustedHandle(ipcMain, good.window, UI_URL)
  let ran = 0
  handle('desktop:test', () => { ran += 1; return 'ok' })
  const invoke = registered as unknown as (...args: unknown[]) => unknown
  assert.equal(await invoke(good.event), 'ok')
  assert.equal(ran, 1)
  assert.throws(() => invoke(event), /Untrusted/)
  assert.equal(ran, 1)
})
