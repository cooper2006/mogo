import assert from 'node:assert/strict'
import test from 'node:test'
import { EventEmitter } from 'node:events'
import type { WebContents } from 'electron'
import { installMainWindowNavigationGuard } from './navigation_guard'

const UI_URL = 'http://127.0.0.1:45123/index.html'

function fixture() {
  const contents = new EventEmitter() as unknown as WebContents
  installMainWindowNavigationGuard(contents, UI_URL)
  const prevented: string[] = []
  const event = (url: string) => ({ preventDefault: () => prevented.push(url) })
  return { contents, prevented, event }
}

test('same-origin navigation and redirects stay allowed', () => {
  const { contents, prevented, event } = fixture()
  contents.emit('will-navigate', event('http://127.0.0.1:45123/settings'), 'http://127.0.0.1:45123/settings')
  contents.emit('will-redirect', event('http://127.0.0.1:45123/login'), 'http://127.0.0.1:45123/login')
  assert.deepEqual(prevented, [])
})

test('cross-origin navigation and redirects are blocked', () => {
  const { contents, prevented, event } = fixture()
  for (const url of ['https://evil.example/', 'http://127.0.0.2:45123/', 'file:///etc/passwd', 'about:blank']) {
    contents.emit('will-navigate', event(url), url)
  }
  contents.emit('will-redirect', event('https://attacker.example/landing'), 'https://attacker.example/landing')
  assert.equal(prevented.length, 5)
})
