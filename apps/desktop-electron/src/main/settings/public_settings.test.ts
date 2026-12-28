import assert from 'node:assert/strict'
import test from 'node:test'
import type { Settings } from '../../shared/contracts'
import { mergeTrustedSettings, publicSettings } from './public_settings'

const trusted: Settings = {
  service_url: 'https://enterprise.example',
  server_configured: true,
  backend_url: 'https://enterprise.example',
  agent_ws_url: 'wss://enterprise.example/ws',
  user_id: 'employee-a',
  auth_token: 'main-process-token',
  auto_start_agent: true,
  language: 'zh',
  timezone: '',
}

test('publicSettings never exposes the renderer auth token', () => {
  const rendered = publicSettings(trusted)
  assert.equal(rendered.auth_token, '')
  assert.equal(rendered.backend_url, trusted.backend_url)
  assert.equal(rendered.user_id, trusted.user_id)
  assert.notEqual(rendered, trusted)
})

test('mergeTrustedSettings ignores renderer-supplied tokens', () => {
  const incoming: Settings = { ...publicSettings(trusted), auth_token: 'renderer-injected', language: 'en' }
  const merged = mergeTrustedSettings(trusted, incoming)
  assert.equal(merged.auth_token, trusted.auth_token)
  assert.equal(merged.language, 'en')
})