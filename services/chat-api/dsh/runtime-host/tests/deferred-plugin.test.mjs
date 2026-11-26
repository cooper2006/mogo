import assert from 'node:assert/strict'
import test from 'node:test'

import { deferredToolOwners } from '../src/deferred-plugin-registry.mjs'
import { DEFERRED_PLUGIN_PREFIX, registerDeferredTools } from '../src/deferred-plugin-tools.mjs'
import { normalizeModelProfile } from '../src/model-profile.mjs'

const contract = (name) => ({ name, description: `${name} tool`, schema: { type: 'object' } })
const plugin = (id, tools) => ({
  installation_id: id,
  deferred_tool_contracts: tools.map(contract),
})

test('deferred registry publishes only unambiguous, non-reserved owners', () => {
  const one = plugin('p1', ['alpha', 'shared'])
  const two = plugin('p2', ['shared'])
  const owners = deferredToolOwners([one, two])
  assert.deepEqual(owners.map(({ tool }) => tool.name), ['alpha'])
  assert.equal(deferredToolOwners([plugin('p3', ['bash'])], []).length, 0)
  assert.deepEqual(
    deferredToolOwners([one], ['alpha']).map(({ tool }) => tool.name), ['shared'],
  )
})

test('registerDeferredTools registers unique contracts and disposes in reverse', () => {
  const registered = []
  const ctx = {
    tools: {
      schemas: () => [],
      register: (definition) => {
        registered.push(definition)
        return () => { definition.disposed = true }
      },
    },
  }
  const dispose = registerDeferredTools(ctx, [plugin('p1', ['alpha'])], async () => ({ content: 'ok' }))
  assert.equal(registered.length, 1)
  assert.equal(registered[0].name, 'alpha')
  assert.equal(registered[0].timeoutMs, 180_000)
  dispose()
  assert.equal(registered[0].disposed, true)
})

test('registerDeferredTools rejects invocation without an executor', () => {
  assert.throws(
    () => registerDeferredTools({ tools: { schemas: () => [] } }, [plugin('p1', ['alpha'])]),
    /executor is unavailable/,
  )
})

test('model profile admits deferred plugins and validates their contracts', () => {
  const profile = {
    profileVersion: 'p', modelInstanceId: 'm', modelName: 'x',
    gatewayUrl: 'http://127.0.0.1/g', accessToken: 't',
    deferredPlugins: [{
      name: 'one', version: '1', spec: 'one@1', source_scope: 'personal',
      tool_names: ['alpha'], deferred_tool_contracts: [contract('alpha')],
    }],
    runtimePlacement: 'deferred',
  }
  const normalized = normalizeModelProfile(profile, 'p')
  assert.equal(normalized.deferredPlugins.length, 1)
  assert.throws(
    () => normalizeModelProfile({ ...profile, runtimePlacement: 'bogus' }, 'p'),
    /runtimePlacement is invalid/,
  )
  assert.throws(
    () => normalizeModelProfile({
      ...profile,
      deferredPlugins: [{ ...profile.deferredPlugins[0], deferred_tool_contracts: [{ name: 'a' }] }],
    }, 'p'),
    /invalid deferred tool contract/,
  )
})

test('deferred isolation prefix is stable', () => {
  assert.equal(DEFERRED_PLUGIN_PREFIX, 'deferred-plugin:')
})
