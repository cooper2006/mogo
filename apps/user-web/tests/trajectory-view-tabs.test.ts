import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import test from 'node:test'
import { collectTrajectoryRounds } from '../src/features/execution-v3/domain/trajectoryRounds'

// 028 — session-level "conversation / trajectory" tabs (route C).
// The aggregation is unit-tested for real; the runtime store and App wiring are
// contract-tested on source text, matching the established pattern for
// composables that pull in axios (see chat-cancellation-contract.test.ts).

const root = process.cwd()
const runtime = readFileSync(resolve(root, 'src/composables/useChatRuntimeStore.ts'), 'utf8')
const app = readFileSync(resolve(root, 'src/App.vue'), 'utf8')
const tabs = readFileSync(resolve(root, 'src/components/chat/ChatViewTabs.vue'), 'utf8')
const trajectory = readFileSync(resolve(root, 'src/features/execution-v3/components/SessionTrajectoryView.vue'), 'utf8')
const localeMessages = readFileSync(resolve(root, 'src/locales/messages.ts'), 'utf8')

// ---- pure aggregation: only assistant messages become rounds ----
test('only assistant messages become trajectory rounds', () => {
  const messages = [
    { _id: 'u1', role: 'user' },
    { _id: 'a1', role: 'assistant' },
    { _id: 'u2', role: 'user' },
    { _id: 'a2', role: 'assistant' },
    { _id: 'a3', role: 'assistant' },
  ]
  const rounds = collectTrajectoryRounds(messages)
  assert.equal(rounds.length, 3, 'non-assistant messages are skipped')
  assert.deepEqual(rounds.map((round) => round.index), [1, 2, 3])
  assert.deepEqual(rounds.map((round) => round.key), ['a1', 'a2', 'a3'])
  assert.equal(rounds[0].message._id, 'a1', 'the round keeps its source message')
})

test('empty or missing input never throws', () => {
  assert.deepEqual(collectTrajectoryRounds(undefined), [])
  assert.deepEqual(collectTrajectoryRounds([]), [])
  assert.equal(collectTrajectoryRounds([{ role: 'user' }]).length, 0)
})

test('rounds without an id get a stable positional key', () => {
  const rounds = collectTrajectoryRounds([{ role: 'assistant' }, { role: 'assistant' }])
  assert.deepEqual(rounds.map((round) => round.key), ['trajectory_round_1', 'trajectory_round_2'])
})

// ---- contract: the pane owns its tab, not global state ----
test('runtime store owns the per-pane view tab', () => {
  assert.match(runtime, /activeView: 'chat' \| 'trajectory'/, 'the pane must carry the view tab')
  assert.match(
    runtime,
    /function setPaneView\(key: string, view: 'chat' \| 'trajectory'\)/,
    'a per-pane setter must exist',
  )
  assert.match(runtime, /setPaneView,/, 'the setter must be exported')
  assert.match(runtime, /activeView: 'chat',/, 'a new pane must default to the conversation tab')
})

// ---- contract: App mounts the switcher and the native DSH trajectory ----
// 2026-12-29: the trajectory tab replaces the conversation in the main content
// area with the native DSH trajectory iframe (DshTrajectoryView). ChatWindow
// stays mounted (plain wrapper v-show) so the conversation keeps its state.
test('App mounts the tab switcher and the native trajectory view', () => {
  assert.match(app, /<ChatViewTabs/, 'the tab switcher must be mounted per pane')
  assert.match(app, /chatRuntime\.setPaneView\(pane\.key, view\)/, 'the switcher must drive pane state')
  assert.match(app, /<DshTrajectoryView/, 'the native trajectory view must be mounted')
  assert.match(app, /:conversation-id="pane\.sessionId(\s*\?\?\s*'')?"/, 'the native view launches for the current conversation')
  assert.doesNotMatch(app, /<SessionTrajectoryView/, 'App must no longer mount the legacy Vue trajectory directly')
  assert.doesNotMatch(app, /mg-trajectory-sidecar/, 'the legacy 320px sidecar must be gone from App')
  assert.doesNotMatch(app, /lg:w-\[320px\]/, 'the sidecar layout must be gone')
  assert.doesNotMatch(app, /lg:w-\[calc\(100%-320px\)\]/, 'the conversation must no longer yield width to a sidecar')

  // Regression guard (found by the 2026-10-15 visual check): `v-show` placed on
  // an async component (defineAsyncComponent) is silently dropped once the
  // component resolves. ChatWindow is still always mounted (hidden via a plain
  // wrapper div on the trajectory tab), so keep that structure.
  const chatWindowBlock = app.slice(app.indexOf('<ChatWindow'), app.indexOf('/>', app.indexOf('<ChatWindow')) + 2)
  assert.doesNotMatch(chatWindowBlock, /v-show=/, 'the always-mounted ChatWindow must not carry v-show')
  assert.match(app, /v-show="pane\.activeView !== 'trajectory'"/, 'a plain wrapper div hides the conversation on the trajectory tab')
  assert.match(app, /v-if="pane\.activeView === 'trajectory'"/, 'the native trajectory iframe is mounted lazily on the trajectory tab')
})

// ---- contract: the trajectory view reuses the shared store, read-only ----
test('trajectory view reuses the execution store without approvals', () => {
  assert.match(trajectory, /collectTrajectoryRounds\(props\.messages\)/, 'rounds come from the pure domain helper')
  assert.match(trajectory, /ensureMessageExecutionV3\(/, 'each round reuses ChatWindow\'s execution store')
  assert.match(trajectory, /<ExecutionViewV3 /, 'stage 1 renders the existing per-message timeline')
  assert.doesNotMatch(trajectory, /resolve-permission/, 'approval stays in the conversation tab')
})

// ---- contract: the switcher is a controlled, accessible component ----
test('tab switcher emits the selected view', () => {
  assert.match(tabs, /'update:view'/, 'the switcher must emit the new view')
  assert.match(tabs, /role="tablist"/, 'the switcher must expose a tablist role')
  assert.match(tabs, /:aria-selected=/, 'each tab must expose its selected state')
})

// ---- contract: bilingual copy ----
test('trajectory copy exists in both locales', () => {
  assert.match(localeMessages, /'chat\.view\.chat': \{ zh: '对话', en: 'Chat' \}/)
  assert.match(localeMessages, /'chat\.view\.trajectory': \{ zh: '轨迹', en: 'Trajectory' \}/)
})

// ---- regression guard (2026-12-03): 标签未注册会静默渲染成裸元素 ----
// 4eb78bbb 把 App.vue 重构为 AppChatPanes 时删掉了 `import ChatViewTabs`，
// 但模板里的 `<ChatViewTabs>` 保留，于是浏览器 DOM 里只剩
// `<chatviewtabs view="chat">`，「对话 / 轨迹」两个 tab 整体消失。
// vue-tsc 不报错、上面的文本断言也测不出来，所以这里单独守一道。
test('App resolves every PascalCase component it mounts', () => {
  const template = app.slice(app.indexOf('<template>'))
  const tags = [...new Set([...template.matchAll(/<([A-Z][A-Za-z0-9]+)/g)].map((m) => m[1]))]
  const resolved = new Set<string>([
    ...[...app.matchAll(/import\s+([A-Za-z0-9_]+)\s+from/g)].map((m) => m[1]),
    ...[...app.matchAll(/import\s*\{([^}]+)\}\s*from/g)].flatMap((m) =>
      m[1].split(',').map((s) => s.trim().split(/\s+as\s+/).pop() ?? ''),
    ),
    ...[...app.matchAll(/const\s+([A-Z][A-Za-z0-9]+)\s*=\s*defineAsyncComponent/g)].map((m) => m[1]),
  ])
  const unresolved = tags.filter((tag) => !resolved.has(tag))
  assert.deepEqual(
    unresolved,
    [],
    `App.vue 里每个 PascalCase 标签都要有 import 或 defineAsyncComponent 来源，否则会渲染成裸元素：${unresolved.join(', ')}`,
  )
})
