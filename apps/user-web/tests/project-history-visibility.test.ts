import assert from 'node:assert/strict'
import { projectHistoryVisibility } from '../src/composables/code/projectHistoryVisibility'

const makeSession = (id: string, workspaceId?: string) => ({
  id, user_id: 'employee', title: id, created_at: '1', updated_at: '2', message_count: 1,
  ...(workspaceId ? { code_project: { workspace_id: workspaceId, git_branch: 'main', worktree: false } } : {}),
})
const workspaces = [
  { workspace_id: 'here', title: 'Local project', path: '/here', status: 'ok', session_ids: [], created_at: '1', updated_at: '2' },
  { workspace_id: 'away', title: 'Other computer', path: '', status: 'missing-dir', session_ids: [], created_at: '1', updated_at: '2' },
] as const

const result = projectHistoryVisibility(
  [makeSession('normal'), makeSession('local-history', 'here'), makeSession('remote-history', 'away'), makeSession('unknown-project', 'not-on-this-device')],
  workspaces, {},
)
assert.deepEqual(result.projects.map(group => group.workspaceId), ['here'])
assert.deepEqual(result.projects[0].items.map(item => item.id), ['local-history'])
assert.deepEqual(result.ordinary.map(item => item.id).sort(), ['normal', 'remote-history', 'unknown-project'])
assert.equal(result.unavailableIds.has('remote-history'), true)
assert.equal(result.unavailableIds.has('unknown-project'), true)
assert.equal(result.unavailableIds.has('normal'), false)

for (const active_run of [undefined, { status: 'running' as const }]) {
  const nativeChat = {
    ...makeSession('native-browser-chat'), execution_location: 'desktop' as const,
    runtime_preset_id: 'askai-desktop-native', active_run,
    code_project: { workspace_id: '', git_branch: '', worktree: false },
  }
  const nativeResult = projectHistoryVisibility([nativeChat], [], {})
  assert.deepEqual(nativeResult.ordinary.map(item => item.id), ['native-browser-chat'])
  assert.equal(nativeResult.projects.length, 0)
  assert.equal(nativeResult.unavailableIds.size, 0)
}

const archivedResult = projectHistoryVisibility(sessions, workspaces, { here: 'Original project' }, new Set(['here']))
assert.equal(archivedResult.projects.some(group => group.location === 'local' && group.workspaceId === 'here'), false)
assert.equal(archivedResult.projects.find(group => group.location === 'archived')?.title, 'Original project')
assert.equal(archivedResult.projects.find(group => group.location === 'archived')?.items.some(item => item.id === 'local-history'), true)
assert.equal(archivedResult.ordinary.some(item => item.id === 'local-history'), false, 'archiving never changes a Code conversation into ordinary chat')

const empty = projectHistoryVisibility([], workspaces, {})
assert.deepEqual(empty.projects.map(group => group.workspaceId), ['here', 'missing'])
assert.equal(empty.projects[1].unavailable, true)

import { desktopTurnBinding } from '../src/composables/code/desktopTurnBinding'

const fresh = desktopTurnBinding({ source_workspace_id: 'here', dsh_workspace_id: 'worktree', worktree: true })
assert.equal(fresh.runtimePresetId, 'code')
assert.equal(fresh.codeProject?.workspace_id, 'here')
assert.equal(fresh.codeProject?.worktree, true)
assert.equal(desktopTurnBinding().runtimePresetId, 'askai-desktop-native')
assert.equal(desktopTurnBinding().codeProject, null)
