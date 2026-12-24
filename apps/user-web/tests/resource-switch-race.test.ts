import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'

import { resolve } from 'node:path'

const root = resolve(process.cwd(), '../..')
const feedback = readFileSync(resolve(root, 'apps/user-web/src/components/skills/SkillFeedbackPanel.vue'), 'utf8')
const drawer = readFileSync(resolve(root, 'apps/admin-web/src/views/memories/MemoryDetailDrawer.vue'), 'utf8')

test('SkillFeedbackPanel discards stale responses across resource switches', () => {
  assert.match(feedback, /let loadSeq = 0/)
  assert.match(feedback, /const resourceType = props\.resourceType, resourceId = props\.resourceId, seq = \+\+loadSeq/)
  assert.match(feedback, /const data = await fetchFeedback\(resourceType, resourceId, resolveCursor\(append\)\)/)
  assert.match(feedback, /if \(seq !== loadSeq \|\| resourceType !== props\.resourceType \|\| resourceId !== props\.resourceId\) return/)
  assert.match(feedback, /if \(seq === loadSeq\) settleLoading\(silent\)/)
  assert.match(feedback, /loadSeq \+= 1/)
  assert.equal((feedback.match(/resourceType !== props\.resourceType \|\| resourceId !== props\.resourceId/g) || []).length, 2)
  assert.equal((feedback.match(/resourceId !== props\.resourceId\) return/g) || []).length, 3)
})

test('MemoryDetailDrawer discards stale detail responses across record switches', () => {
  assert.match(drawer, /let requestSeq = 0/)
  assert.match(drawer, /const seq = \+\+requestSeq/)
  assert.match(drawer, /const memory = await fetchAdminMemory\(id\)/)
  assert.equal((drawer.match(/if \(seq !== requestSeq \|\| !props\.show \|\| props\.record\?\.memory_id !== id\) return/g) || []).length, 2)
  assert.match(drawer, /full\.value = memory/)
})
