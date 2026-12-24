import assert from 'node:assert/strict'
import { nextTick, ref } from 'vue'

type Deferred = { resolve: (value: any) => void; reject: (error: any) => void }
const pending = new Map<string, Deferred[]>()
;(globalThis as any).__ASKAI_ELECTRON__ = {
  dshCodeSession: {
    summary: (sessionId: string) => new Promise((resolve, reject) => {
      const list = pending.get(sessionId) || []
      list.push({ resolve, reject })
      pending.set(sessionId, list)
    }),
  },
}

const { useDesktopWorkspaceSummary } = await import('../src/composables/desktop/useDesktopWorkspaceSummary')

function settle(sessionId: string, label: string) {
  const deferred = pending.get(sessionId)?.shift()
  assert.ok(deferred, 'pending summary expected for ' + sessionId)
  deferred.resolve({ label, git_available: true, files: [], dirs: [] })
}

const sessionId = ref<string | undefined>('A')
const eventCount = ref(0)
const latestEvent = ref<{ item_kind?: string; type?: string } | undefined>(undefined)
const workspace = useDesktopWorkspaceSummary({
  codeInspector: true,
  sessionId: () => sessionId.value,
  eventCount: () => eventCount.value,
  latestEvent: () => latestEvent.value,
})

await nextTick()
settle('A', 'A-init')
await nextTick()
assert.equal(workspace.summary.value?.label, 'A-init')

latestEvent.value = { item_kind: 'tool', type: 'item.completed' }
eventCount.value = 1
await nextTick()
assert.equal(pending.get('A')?.length, 1, 'tool completion triggers a summary refresh')

sessionId.value = 'B'
await nextTick()
assert.equal(workspace.summary.value, null, 'session switch clears the previous summary')
assert.equal(pending.get('B')?.length, 1, 'session switch triggers its own summary request')

settle('B', 'B-init')
await nextTick()
assert.equal(workspace.summary.value?.label, 'B-init')

settle('A', 'A-late')
await nextTick()
assert.equal(workspace.summary.value?.label, 'B-init', 'late tool summary from A must not overwrite B')

const refreshPromise = workspace.refresh()
await nextTick()
assert.equal(pending.get('B')?.length, 1, 'refresh triggers a summary request for the active session')
settle('B', 'B-refresh')
await refreshPromise
assert.equal(workspace.summary.value?.label, 'B-refresh')
