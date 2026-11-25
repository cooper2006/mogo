import assert from 'node:assert/strict'
import test from 'node:test'

import { resolveSkillTurnContext } from '../src/skill-turn-selection.mjs'

const id = `dsh_plugin_skill:${'a'.repeat(24)}:${Buffer.from('paper-review').toString('base64url')}`
const profile = {
  plugins: [{
    installation_id: 'a'.repeat(24), name: 'paper-plugin',
    skills: [{ name: 'paper-review', provider: 'paper-plugin', source: 'bundled', userInvocable: true }],
  }],
}

test('a selected plugin Skill resolves only from the immutable authorized plugin profile', () => {
  const selected = resolveSkillTurnContext(profile, { selected_skill_id: id })
  assert.equal(selected.skillName, 'paper-review')
  assert.equal(selected.selectedSkill.pluginName, 'paper-plugin')
  assert.throws(() => resolveSkillTurnContext(profile, {
    selected_skill_id: `dsh_plugin_skill:${'b'.repeat(24)}:${Buffer.from('paper-review').toString('base64url')}`,
  }), /unavailable/)
  assert.throws(() => resolveSkillTurnContext(profile, {
    selected_skill_id: `dsh_plugin_skill:${'a'.repeat(24)}:${Buffer.from('other-skill').toString('base64url')}`,
  }), /unavailable/)
})

test('capability and governance turn context fields are stripped at the host boundary', () => {
  // Regression: chat-api forwards user_request / approval_ticket_id / language
  // (plus selected skill refs). The host allowlist must strip them so the strict
  // downstream turnContext validation never reports them as unknown fields
  // (e.g. "turnContext has unknown fields: approval_ticket_id" -> all turns 400).
  const selected = resolveSkillTurnContext(profile, {
    knowledge_qa_enabled: true,
    knowledge_base_ids: ['kb1'],
    images: [],
    documents: [],
    browser_resume: { mission: { objective: 'finish form' } },
    user_request: 'raw user request',
    approval_ticket_id: 'ticket-123',
    language: 'zh',
    selected_skill_id: id,
  })
  assert.equal(selected.skillName, 'paper-review')
  assert.deepEqual(Object.keys(selected.context).sort(), [
    'browser_resume', 'documents', 'images', 'knowledge_base_ids', 'knowledge_qa_enabled',
  ])
  assert.ok(!('user_request' in selected.context))
  assert.ok(!('approval_ticket_id' in selected.context))
  assert.ok(!('language' in selected.context))
  assert.ok(!('selected_skill_id' in selected.context))
  assert.ok(!('selected_writing_skill_id' in selected.context))
})

test('a writing style selection is resolved and carried as writing_style', () => {
  const styleProfile = {
    skillProfile: {
      writingStyles: [{ source_id: 'w1', name: 'formal', instructions: 'Be formal' }],
    },
  }
  const selected = resolveSkillTurnContext(styleProfile, {
    selected_writing_skill_id: 'w1',
    approval_ticket_id: 'ticket-123',
  })
  assert.deepEqual(selected.context.writing_style, { name: 'formal', instructions: 'Be formal' })
  assert.ok(!('approval_ticket_id' in selected.context))
  assert.ok(!('selected_writing_skill_id' in selected.context))
})
