import assert from 'node:assert/strict'
import test from 'node:test'
import { agentWebSocketUrl, enterpriseEndpoints } from './server_address'

test('derives enterprise endpoints from a public deployment address', () => {
  assert.deepEqual(enterpriseEndpoints('https://mogo.example.com/'), {
    service_url: 'https://mogo.example.com',
    backend_url: 'https://mogo.example.com/askai-api',
    agent_ws_url: 'wss://mogo.example.com/askai-api/api/v1/agent/connect',
    setup_status_url: 'https://mogo.example.com/admin-api/api/v1/setup/status',
  })
})

test('derives the browser agent socket from the same backend route', () => {
  assert.equal(
    agentWebSocketUrl('http://127.0.0.1:3000/askai-api'),
    'ws://127.0.0.1:3000/askai-api/api/v1/agent/connect',
  )
  assert.equal(
    agentWebSocketUrl('https://company.example.com/mogo/askai-api/'),
    'wss://company.example.com/mogo/askai-api/api/v1/agent/connect',
  )
})

test('supports a reverse-proxy path and removes pasted setup paths', () => {
  assert.equal(
    enterpriseEndpoints('https://company.example.com/mogo/admin/setup').service_url,
    'https://company.example.com/mogo',
  )
  assert.equal(enterpriseEndpoints('localhost:3000').service_url, 'http://localhost:3000')
})

test('rejects unsafe or ambiguous values', () => {
  assert.throws(() => enterpriseEndpoints('ftp://example.com'), /HTTP or HTTPS/)
  assert.throws(() => enterpriseEndpoints('https://user:pass@example.com'), /credentials/)
  assert.throws(() => enterpriseEndpoints('https://example.com?tenant=a'), /query parameters/)
})
