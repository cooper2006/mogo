import assert from 'node:assert/strict'
import test from 'node:test'

import { bindModelSelection } from '../src/model-selection-binding.mjs'

function agentWithModel() {
  const selections = []
  return {
    selections,
    handle: { agent: { model: { select: selection => selections.push(selection) } } },
  }
}

test('the profile route is recorded on the Agent', () => {
  const { handle, selections } = agentWithModel()
  assert.equal(bindModelSelection(handle, { provider: 'askai-model-gateway', model: 'sensenova/sensenova-6.8-flash-lite' }), true)
  assert.deepEqual(selections, [
    { provider: 'askai-model-gateway', model: 'sensenova/sensenova-6.8-flash-lite' },
  ])
})

test('a rotated Session records the new model over the inherited one', () => {
  // The predecessor's seed carried `model/selection` for the OLD model.
  // DSH prefers a recorded selection over the live AgentOptions, so the
  // successor must record its own route or the kernel keeps asking the
  // gateway adapter for a model the adapter does not serve.
  const { handle, selections } = agentWithModel()
  bindModelSelection(handle, { provider: 'askai-model-gateway', model: 'agnes/agnes-3.0-flash' })
  assert.deepEqual(selections.map(selection => selection.model), ['agnes/agnes-3.0-flash'])
})

test('an incomplete route is not recorded', () => {
  const { handle, selections } = agentWithModel()
  assert.equal(bindModelSelection(handle, { provider: 'askai-model-gateway', model: '' }), false)
  assert.equal(bindModelSelection(handle, { provider: '', model: 'agnes/agnes-3.0-flash' }), false)
  assert.equal(bindModelSelection(handle, undefined), false)
  assert.deepEqual(selections, [])
})

test('a handle without a model selection surface is tolerated', () => {
  assert.equal(bindModelSelection(undefined, { provider: 'askai-model-gateway', model: 'm' }), false)
  assert.equal(bindModelSelection({}, { provider: 'askai-model-gateway', model: 'm' }), false)
  assert.equal(bindModelSelection({ agent: {} }, { provider: 'askai-model-gateway', model: 'm' }), false)
  assert.equal(bindModelSelection({ agent: { model: {} } }, { provider: 'askai-model-gateway', model: 'm' }), false)
})
