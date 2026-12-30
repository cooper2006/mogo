import { skillSelectionError } from '../locales/skillSelectionErrors'
import { preserveTaskChanges } from './code/taskChangeHistory'
import { desktopTurnBinding } from './code/desktopTurnBinding'
import type { DshCodeSession } from '../platform/types'
import type { KnowledgeReference } from '../api/knowledgeReferences'
import type { QuestionAnswerEntry } from '../components/chat/questionAnswerHistory'
import { computed, markRaw, reactive, ref } from 'vue'
import { fetchOrgBilling } from '../api/auth'
import type { UploadedDocument } from '../api/chat'
import { relativePath } from '../components/chat/attachments/files'
import { uploadAttachments } from './uploadAttachments'
import {
  getSession,
  type ChatMessage,
  type ChatMessageAuthor,
  type SessionDetail,
  type SessionSummary,
} from '../api/sessions'
import { ChatStreamHttpError, fetchChatMessageEvents, startChatStream, type ChatStreamHandle } from './useChatStream'
import {
  noteSessionLiveControlFrame,
  noteSessionLiveData,
  startSessionLiveStream,
  type SessionLiveAccessRevokedReason,
  type SessionLiveExecutionEvent,
  type SessionLiveStreamHandle,
} from './useSessionLiveStream'
import {
  applyEffectiveUserMessageId,
  bufferPreHeaderEvent,
  createPreHeaderBufferState,
  drainPreHeaderEvents,
  isManualOnlyConflict,
  mergeAuthoritativeMessages,
  shouldIgnoreSessionExecution,
  shouldReleaseToDurableRecovery,
  utf8ByteLength,
  withoutMessages,
  type PreHeaderBufferState,
} from './sessionLiveProjection'
import { foreignRunForViewer, type ForeignRun } from './sessionRunPresence'
import { getLocale, t } from './i18n'
import { resumeBrowserInterventionTaskUntilSettled } from './tasks/browserInterventionTaskFlow'
import {
  browserInterventionTransition,
  normalizeBrowserIntervention,
  type BrowserInterventionTransition,
} from './browser/browserInterventionProjection'
import type { ExecutionStoreV3 } from '../features/execution-v3/stores/executionStore'
import type { DshTaskChangeSet } from '../platform/types'
import { isExecutionEventV3, type ExecutionEventV3 } from '../features/execution-v3/domain/protocol'
import { ensureMessageExecutionV3, reconcileMessageExecutionSnapshot } from '../features/execution-v3/stores/messageExecution'
import { refreshAfterRun } from './chatRuntimeRefresh'
import { applyAssistantContentEvent } from '../features/execution-v3/domain/assistantContent'
import type { BrowserAssistanceHandoff } from './browser/useBrowserWorkspace'
import { stopChatGeneration, type ResumedRun } from './chatCancellation'
import { followRestoredTurn, ownsRestoredTurn } from './resumedTurnPolling'
import { recoverDesktopTurn } from '../platform/nativeAutomationBridge'

export type RuntimeDocumentInfo = {
  local_only?: boolean
  id?: string
  type: 'pdf' | 'docx' | 'ppt' | 'pptx' | 'md' | 'txt' | 'html' | 'xlsx' | 'presentation_preview_bundle' | 'generic'
  url: string
  relative_path?: string
  filename?: string
  title?: string
  object_path?: string
  signed_url?: string
  content_type?: string
  size?: number
  bundle?: Record<string, any>
}

export type RuntimeImageInfo = {
  object_path?: string
  url?: string
  signed_url?: string
  relative_path?: string
  filename?: string
  content_type?: string
  size?: number
}

export type RuntimeMessage = {
  role: 'user' | 'assistant'
  content: string
  plan?: any
  progress?: { content: string; timestamp?: string }[]
  _id?: string
  _execV3?: ExecutionStoreV3
  _provisionalTextByItem?: Record<string, string>
  /** 流被链路中断（非用户停止、非会话过期）的时刻，用于展示"连接已中断"。 */
  _connectionLostAt?: number
  _backendSid?: string
  message_id?: string
  execution_events?: any[]
  documents?: RuntimeDocumentInfo[]
  images?: RuntimeImageInfo[]
  evidence_bundles?: any[]
  evidenceBundles?: any[]
  trigger_source?: string
  scheduled_job_id?: string
  scheduled_run_id?: string
  created_at?: string
  _codeChanges?: DshTaskChangeSet
  /** T8：服务端权威行携带的作者与排序信息，投影时原样保留。 */
  user_id?: string
  author?: ChatMessageAuthor | null
  legacy_key?: string | null
  seq?: number | null
  knowledge_references?: KnowledgeReference[]
  question_answers?: QuestionAnswerEntry[]
}

export type PendingRuntimeDocument = {
  file: File
  kind: RuntimeDocumentInfo['type']
  /** 上游增量：附件可在发送前预上传，复用同一结果。 */
  uploaded?: UploadedDocument
  uploadPromise?: Promise<UploadedDocument>
}

export type RuntimeIntervention = {
  reason: string
  category: string
  url?: string
  domain?: string
  screenshot?: string
  suspension_id?: string
  run_id?: string
  node_id?: string
  browser_session_id?: string
  tab_id?: string
  resumable?: boolean
  handoff?: BrowserAssistanceHandoff
} | null

export type ChatRuntimePane = {
  key: string
  sessionId: string | null
  messages: RuntimeMessage[]
  running: boolean
  stopping: boolean
  lastActivatedAt: number
  resumedRun?: ResumedRun | null
  activeStream: ChatStreamHandle | null
  abortController: AbortController | null
  activeAssistantMessageId: string | null
  activeIntervention: RuntimeIntervention
  authResumeController: AbortController | null
  operationId: number
  activeAuthToken: string | null
  executionLocation: 'server' | 'desktop' | 'remote_sandbox'
  runtimePresetId: string
  modelInstanceId: string
  codeProject: { workspace_id: string; git_branch: string; worktree: boolean } | null
  /**
   * Session-level view tab (028): 'chat' = conversation, 'trajectory' = process.
   * Kept per-pane so switching sessions never leaks the selected tab.
   */
  activeView: 'chat' | 'trajectory'
  /** T7：该 pane 的会话实时流句柄（同一 pane 至多一个，唯一构造点）。 */
  liveStream: SessionLiveStreamHandle | null
  /** T7：单调世代；停止/替换时自增，用于丢弃过期的流回调。 */
  liveGeneration: number
  /** T7：该 pane 认领的实时凭据；失活或被清理时清空，迟到的回调据此失效。 */
  liveAuth: { userId: string; tenantId: string; authToken: string } | null
  /** T7：最近一次权威快照刷新序号，避免刷新风暴。 */
  liveRefreshSeq: number
  /** T8：本 pane 观察到的外来运行（他人发起）。 */
  foreignRun: ForeignRun | null
  /** T8：外来运行已结束但缺少实时载荷，需要用户手动刷新。 */
  foreignRunFinished: boolean
  /** 权威快照刷新中（宿主禁用重复刷新入口）。 */
  refreshingSession: boolean
  /** T7/T8：访问丢失闩锁，一经置位不再翻转。 */
  accessLost: boolean
  accessLostReason: SessionLiveAccessRevokedReason | null
  malformedFrameCount: number
  /** T2/T8：本地 POST 行在权威快照到达前的前置缓冲。 */
  preHeader: PreHeaderBufferState<SessionLiveExecutionEvent>
  /** T8：外来运行在快照行合并前到达的执行帧缓冲。 */
  pendingForeign: PreHeaderBufferState<SessionLiveExecutionEvent>
  /** T8：per-pane 瞬时提示（手动模式下他人正在运行），不进消息流。 */
  busyNotice: string | null
  busyNoticeToken: number
  /** T2：本地 POST 尚未拿到响应头的窗口内为 true。 */
  localPostPending: boolean
  /** T2：本地 POST 的乐观行 id，响应头回来后映射为权威 id。 */
  localPostMessageId: string | null
  /** T7：成员变更计数器，宿主据此只刷新当前会话的单实例。 */
  membersRevision: number
  /** 该会话是否以共享访问方式打开（access='shared'）。 */
  shared: boolean
}

type LiveAuth = { userId: string; tenantId: string; authToken: string }
type SendInput = {
  text: string
  images: File[]
  documents: PendingRuntimeDocument[]
  knowledgeQaEnabled: boolean
  /** 067 本轮能力选择（仅本轮，不落库）：插件多选 / 本体范围 / 记忆检索范围 / 知识库范围。 */
  selectedPluginIds?: string[]
  ontology?: { scope: 'all' | 'selected'; ids: string[] }
  memoryScope?: string
  knowledgeBaseIds?: string[]
  knowledgeDocumentIds?: string[]
  selectedSkillId?: string
  modelId?: string
  /** 会话归属的项目 ID；新建会话时由后端写入 session.project_id。 */
  projectId?: string
  /** 051 FR-003：新建会话时绑定的数字员工；已存在会话不可重绑。 */
  employeeId?: string
  /** T8：本机用户作为发起人时的作者信息，用于乐观行 person 展示。 */
  viewerAuthor?: ChatMessageAuthor | null
  /** T8：知识库引用，随发送一起落到用户行。 */
  knowledgeReferences?: KnowledgeReference[]
  authToken: string | null
  userId: string | null
  tenantId: string | null
  locale: 'zh' | 'en'
  timezone: string
  /** T8：本机发送被拒（会话忙/手动模式）时通知宿主回落草稿。 */
  onRejected?: () => void
}

type RuntimeCallbacks = {
  onSessionMissing?: (sessionId: string) => void
  onSessionResolved?: (sessionId: string) => void
  onSessionUpdated?: (sessionId: string) => void | Promise<void>
  onQuotaRefresh?: () => void | Promise<void>
  onLoginRequired?: () => void
  /** T8：会话正忙（他人正在运行 / 手动介入模式），宿主应给出瞬时提示。 */
  onSessionBusy?: (sessionId: string | null, reason: SessionLiveBusyReason) => void
  /** P3 SSE：共享会话实时流检测到访问被撤销/成员退出（participant_removed /
   *  participant_left）。宿主应提示并退出该共享会话。 */
  onSharedAccessLost?: (sessionId: string, reason: SessionLiveAccessRevokedReason) => void
}

export type ExternalTurnHandle = {
  pane: ChatRuntimePane
  assistant: RuntimeMessage
  /** 把渲染端拿到的服务端消息 id 绑到本轮的 assistant 行，供会话执行帧按 id 归位。 */
  bindMessageId(messageId: string): void
  apply(event: ExecutionEventV3): boolean
  finish(reconcile?: boolean): void
  setCodeChanges(changes: DshTaskChangeSet): void
  discardPending?(): void
}

/** T8：本机发送被拒的原因（他人正在运行 / 手动介入模式）。 */
export type SessionLiveBusyReason = 'session_already_running' | 'manual_only'

/** T8：per-pane 瞬时提示的存活时间（手动模式下他人正在运行）。 */
const SESSION_BUSY_NOTICE_MS = 5000

/**
 * T7/T8：模块级统一回调面。会话实时流与闩锁都在模块作用域，宿主回调在
 * `useChatRuntimeStore` 初始化时写入这里，避免每个 helper 都透传参数。
 */
let runtimeCallbacks: RuntimeCallbacks = {}

export function setChatRuntimeCallbacks(callbacks: RuntimeCallbacks = {}): void {
  runtimeCallbacks = callbacks
}

const state = reactive({
  panes: [] as ChatRuntimePane[],
  activeKey: '',
  unreadSessionIds: new Set<string>(),
})

let localSeq = 0
let messageSeq = 0
const MAX_CACHED_PANES = 8
let selectionSeq = 0
const sessionLoadInflight = new Map<string, Promise<SessionDetail>>()

function nextLocalKey() {
  localSeq += 1
  return `local_${Date.now()}_${localSeq}`
}

function nextMessageId() {
  messageSeq += 1
  return `msg_${Date.now()}_${messageSeq}`
}

function ensureMessageId<T extends RuntimeMessage>(msg: T): T {
  if (msg._id) return msg
  return { ...msg, _id: nextMessageId() }
}

function normalizeMessages(raw: ChatMessage[] | RuntimeMessage[] | undefined): RuntimeMessage[] {
  if (!raw?.length) return []
  const result: RuntimeMessage[] = []
  for (const item of raw) {
    const role = item.role === 'user' ? 'user' : 'assistant'
    const msg = ensureMessageId({ ...(item as RuntimeMessage), role, content: item.content || '' })
    result.push(msg)
  }
  return result
}

function createPane(input: { key?: string; sessionId: string | null; messages?: ChatMessage[] | RuntimeMessage[]; running?: boolean }): ChatRuntimePane {
  return {
    key: input.key || nextLocalKey(),
    sessionId: input.sessionId,
    messages: normalizeMessages(input.messages),
    running: Boolean(input.running),
    stopping: false,
    lastActivatedAt: Date.now(),
    resumedRun: null,
    activeStream: null,
    liveStream: null,
    liveGeneration: 0,
    liveAuth: null,
    liveRefreshSeq: 0,
    foreignRun: null,
    foreignRunFinished: false,
    refreshingSession: false,
    accessLost: false,
    accessLostReason: null,
    malformedFrameCount: 0,
    preHeader: createPreHeaderBufferState<SessionLiveExecutionEvent>(),
    pendingForeign: createPreHeaderBufferState<SessionLiveExecutionEvent>(),
    busyNotice: null,
    busyNoticeToken: 0,
    localPostPending: false,
    localPostMessageId: null,
    membersRevision: 0,
    shared: false,
    abortController: null,
    activeAssistantMessageId: null,
    activeIntervention: null,
    authResumeController: null,
    operationId: 0,
    activeAuthToken: null,
    executionLocation: 'server',
    runtimePresetId: 'askai-enterprise',
    modelInstanceId: '',
    codeProject: null,
    activeView: 'chat',
  }
}

function findPaneByKey(key: string) {
  return state.panes.find((pane) => pane.key === key) || null
}

function findPaneBySessionId(sessionId: string) {
  return state.panes.find((pane) => pane.sessionId === sessionId) || null
}

function activePane() {
  return findPaneByKey(state.activeKey)
}

function setActivePane(pane: ChatRuntimePane) {
  pane.lastActivatedAt = Date.now()
  state.activeKey = pane.key
  // T7：视图切换后只有当前 pane 允许持有实时流，其余 pane 的流即时中止。
  syncPaneLiveStream()
}

function pruneInactivePanes() {
  const activeKey = state.activeKey
  const mustKeep = new Set<string>()
  for (const pane of state.panes) {
    if (pane.running || pane.key === activeKey) {
      mustKeep.add(pane.key)
    }
  }

  const keepBySession = new Set<string>()
  const sessionPanes = state.panes
    .filter((pane) => pane.sessionId)
    .sort((a, b) => b.lastActivatedAt - a.lastActivatedAt)
  for (const pane of sessionPanes.slice(0, MAX_CACHED_PANES)) {
    keepBySession.add(pane.key)
  }

  const kept: ChatRuntimePane[] = []
  for (const pane of state.panes) {
    if (mustKeep.has(pane.key) || keepBySession.has(pane.key)) {
      kept.push(pane)
      continue
    }
    // T7：被缓存淘汰的 pane 不得留下孤儿流。
    stopPaneLiveStream(pane)
    pane.liveAuth = null
  }
  state.panes = kept
}

function clearUnread(sessionId: string | null) {
  if (!sessionId || !state.unreadSessionIds.has(sessionId)) return
  const next = new Set(state.unreadSessionIds)
  next.delete(sessionId)
  state.unreadSessionIds = next
}

function markUnread(sessionId: string) {
  if (!sessionId) return
  const next = new Set(state.unreadSessionIds)
  next.add(sessionId)
  state.unreadSessionIds = next
}

function setPaneRunning(pane: ChatRuntimePane, running: boolean) {
  const wasRunning = pane.running
  pane.running = running
  if (!running) pane.stopping = false
  if (wasRunning && !running && pane.sessionId && pane.key !== state.activeKey) {
    markUnread(pane.sessionId)
  }
  if (!running) pruneInactivePanes()
}

/** 目标字段为空时，用另一个 pane 的同名字段填充（保留 keeper 已有运行态）。 */
function copyPaneFieldIfAbsent<
  K extends 'activeStream' | 'abortController' | 'activeAssistantMessageId' | 'activeIntervention' | 'authResumeController' | 'liveAuth' | 'resumedRun' | 'activeAuthToken',
>(keeper: ChatRuntimePane, removed: ChatRuntimePane, field: K): void {
  if (!keeper[field] && removed[field]) keeper[field] = removed[field]
}

/** 同会话两个 pane 合并：保留仍在运行的那一个，迁移运行态并从列表移除被丢弃者。 */
function mergeDuplicatePane(pane: ChatRuntimePane, duplicate: ChatRuntimePane, sessionId: string, callbacks: RuntimeCallbacks): void {
  const keepRunningPane = pane.running || !duplicate.running
  const keeper = keepRunningPane ? pane : duplicate
  const removed = keepRunningPane ? duplicate : pane
  keeper.sessionId = sessionId
  keeper.modelInstanceId = pane.modelInstanceId || keeper.modelInstanceId || duplicate.modelInstanceId
  keeper.lastActivatedAt = Math.max(keeper.lastActivatedAt, removed.lastActivatedAt)
  if (!keeper.messages.length && removed.messages.length) keeper.messages = removed.messages
  copyPaneFieldIfAbsent(keeper, removed, 'activeStream')
  copyPaneFieldIfAbsent(keeper, removed, 'abortController')
  copyPaneFieldIfAbsent(keeper, removed, 'activeAssistantMessageId')
  copyPaneFieldIfAbsent(keeper, removed, 'activeIntervention')
  copyPaneFieldIfAbsent(keeper, removed, 'authResumeController')
  copyPaneFieldIfAbsent(keeper, removed, 'liveAuth')
  // T7：被合并掉的 pane 的实时流由 keeper 接管，避免同一会话两条流。
  stopPaneLiveStream(removed)
  copyPaneFieldIfAbsent(keeper, removed, 'resumedRun')
  copyPaneFieldIfAbsent(keeper, removed, 'activeAuthToken')
  startPaneLiveStream(keeper)
  if (state.activeKey === removed.key) state.activeKey = keeper.key
  state.panes = state.panes.filter((item) => item !== removed)
  callbacks.onSessionResolved?.(sessionId)
}

function resolvePaneSession(pane: ChatRuntimePane, sessionId: string, callbacks: RuntimeCallbacks = {}) {
  if (!sessionId) return
  const duplicate = state.panes.find((item) => item !== pane && item.sessionId === sessionId)
  if (duplicate) {
    mergeDuplicatePane(pane, duplicate, sessionId, callbacks)
    return
  }
  pane.sessionId = sessionId
  callbacks.onSessionResolved?.(sessionId)
  syncPaneLiveStream()
}

/** 取（并惰性建立）消息的 execV3 执行态存储；合并时该 helper 被漏掉导致多处 ensureExecV3 未定义。 */
function ensureExecV3(msg: RuntimeMessage): ExecutionStoreV3 {
  return ensureMessageExecutionV3(msg)
}

function resetPanePreview(pane: ChatRuntimePane) {
  pane.activeIntervention = null
}
/**
 * T8：把权威快照里的 active_run 折算成本 pane 视角的外来运行。自己发起的运行
 * 由本地 POST 承载，不走 foreignRun（否则会出现两个"正在生成"）。
 */
function updateForeignRun(pane: ChatRuntimePane, activeRun: SessionSummary['active_run'], viewerUserId: string) {
  const next = foreignRunForViewer(activeRun, viewerUserId)
  if (next) {
    if (pane.foreignRun?.messageId !== next.messageId) pane.foreignRunFinished = false
  } else if (pane.foreignRun) {
    pane.foreignRunFinished = true
  }
  pane.foreignRun = next
}

/** T7：停止该 pane 的实时流并自增世代，使所有在途回调立即失效。 */
function stopPaneLiveStream(pane: ChatRuntimePane) {
  pane.liveGeneration += 1
  const handle = pane.liveStream
  pane.liveStream = null
  handle?.stop()
  noteSessionLiveData(pane.key)
}

/** T7：回调仍然属于"当前这个 pane 的当前这条流"才允许改状态。 */
function paneLiveCallbackValid(pane: ChatRuntimePane, generation: number, sessionId: string) {
  return findPaneByKey(pane.key) === pane && pane.liveGeneration === generation && pane.sessionId === sessionId
}

/**
 * T7：唯一一次权威快照刷新。成员/线程变更都收敛到这里：一次失效只发一个
 * GET；控制帧按 T6 上限退避后才重开新流，游标取自权威 GET 的 live_cursor。
 */
async function refreshPaneLiveState(pane: ChatRuntimePane, generation: number, sessionId: string, reopen: boolean) {
  const auth = pane.liveAuth
  if (!auth || !paneLiveCallbackValid(pane, generation, sessionId)) return
  const sequence = pane.liveRefreshSeq + 1
  pane.liveRefreshSeq = sequence
  const detail = await fetchAuthoritativeSession(pane, auth, sessionId)
  if (!detail) return
  if (!paneLiveCallbackValid(pane, generation, sessionId) || pane.liveRefreshSeq !== sequence) return
  adoptSnapshotRuntime(pane, detail)
  adoptSnapshotMessages(pane, detail, auth.userId)
  await refreshAfterRun(runtimeCallbacks, sessionId)
  if (!reopen || !paneLiveCallbackValid(pane, generation, sessionId)) return
  await reopenPaneLiveStream(pane, generation, sessionId, detail)
}

/** 权威 GET：失败只是"这次没刷新成"，消息与运行态保持原样。 */
async function fetchAuthoritativeSession(pane: ChatRuntimePane, auth: LiveAuth, sessionId: string) {
  pane.refreshingSession = true
  try {
    return await getSession(sessionId, auth.userId, auth.tenantId, auth.authToken)
  } catch {
    return null
  } finally {
    pane.refreshingSession = false
  }
}

/** 共享态：显式共享或仍有参与者都算共享会话。 */
function snapshotIsShared(detail: SessionDetail) {
  return detail.access === 'shared' || (detail.participant_count ?? 0) > 0
}

/** 快照里出现就覆盖运行时规格；缺省字段保持 pane 原值。 */
function adoptSnapshotRuntime(pane: ChatRuntimePane, detail: SessionDetail) {
  if (detail.execution_location) pane.executionLocation = detail.execution_location
  if (detail.runtime_preset_id) pane.runtimePresetId = detail.runtime_preset_id
  if (detail.model_instance_id !== undefined && detail.model_instance_id !== null) pane.modelInstanceId = detail.model_instance_id
  if (detail.code_project !== undefined) pane.codeProject = detail.code_project
  pane.shared = snapshotIsShared(detail)
}

/** 用权威快照收敛消息：assistant 行重建执行状态机，外来运行态一并更新。 */
function adoptSnapshotMessages(pane: ChatRuntimePane, detail: SessionDetail, viewerUserId: string) {
  pane.messages = mergeAuthoritativeMessages(pane.messages, detail.messages || []).messages
  for (const message of pane.messages) {
    if (message.role === 'assistant') reconcileMessageExecutionSnapshot(message)
  }
  updateForeignRun(pane, detail.active_run, viewerUserId)
  if (!pane.foreignRun) pane.foreignRunFinished = false
  // T8：快照可能刚把外来帧的目标行并进来，按流内顺序补应用（不建行、不重复）。
  flushPendingForeignExecutions(pane)
}

/** 权威快照里的续流游标；没有就返回 null。 */
function liveCursorOf(detail: SessionDetail) {
  return typeof detail.live_cursor === 'string' && detail.live_cursor ? detail.live_cursor : null
}

/** T6/T7：控制帧失效后的重开一律先退避，再用权威游标挂新流。 */
async function reopenPaneLiveStream(pane: ChatRuntimePane, generation: number, sessionId: string, detail: SessionDetail) {
  // T6：每次控制失效都计入三帧上限，即使权威载荷里没有可用的游标。
  const delay = noteSessionLiveControlFrame(pane.key)
  if (delay > 0) await new Promise<void>((resolve) => { setTimeout(resolve, delay) })
  const handle = pane.liveStream
  const cursor = liveCursorOf(detail)
  if (!handle || !cursor) return
  if (pane.liveStream !== handle || !paneLiveCallbackValid(pane, generation, sessionId)) return
  handle.openFreshStream(cursor)
}

async function reconcileFinishedMessage(pane: ChatRuntimePane, sessionId: string, attempt = 0): Promise<void> {
  const auth = pane.liveAuth
  const operation = pane.operationId
  if (!auth || pane.sessionId !== sessionId || findPaneByKey(pane.key) !== pane) return
  let detail: SessionDetail
  try {
    detail = await getSession(sessionId, auth.userId, auth.tenantId, auth.authToken)
  } catch {
    if (attempt < 4 && pane.sessionId === sessionId && pane.liveAuth === auth) {
      window.setTimeout(() => { void reconcileFinishedMessage(pane, sessionId, attempt + 1) }, 1000 * 2 ** attempt)
    }
    return
  }
  if (pane.operationId !== operation || pane.sessionId !== sessionId || pane.liveAuth !== auth || findPaneByKey(pane.key) !== pane) return
  pane.messages = mergeAuthoritativeMessages(pane.messages, detail.messages || []).messages
  for (const message of pane.messages) {
    if (message.role === 'assistant') reconcileMessageExecutionSnapshot(message)
  }
}

/**
 * T8 被移除成员的 404：401/404/410 关闭不带可撤销帧，因此该 pane 只做一次
 * 可读性探针——会话不可读则闩锁访问丢失，可读则重开一条新流。不循环、不弹
 * 提示，重连仍由传输层负责。
 */
async function handlePaneLiveStreamError(
  pane: ChatRuntimePane,
  generation: number,
  sessionId: string,
  status: number,
) {
  if (!paneLiveCallbackValid(pane, generation, sessionId)) return
  if (status !== 401 && status !== 404 && status !== 410) return
  const auth = pane.liveAuth
  if (!auth) return
  const detail = await fetchAuthoritativeSession(pane, auth, sessionId)
  if (!paneLiveCallbackValid(pane, generation, sessionId)) return
  if (!detail) {
    markAccessLost(pane.key, 'participant_removed')
    return
  }
  const handle = pane.liveStream
  if (!handle) return
  const cursor = liveCursorOf(detail)
  if (cursor) {
    handle.openFreshStream(cursor)
    return
  }
  // 可读但没有游标：冷重连，不要停在已经死掉的句柄上。
  stopPaneLiveStream(pane)
  startPaneLiveStream(pane)
}

/** T7：全仓唯一的会话实时流构造点。 */
function startPaneLiveStream(pane: ChatRuntimePane) {
  if (pane.liveStream) return
  if (!pane.sessionId || !pane.liveAuth || pane.accessLost) return
  if (pane.key !== state.activeKey) return
  const sessionId = pane.sessionId
  const generation = pane.liveGeneration + 1
  pane.liveGeneration = generation
  // T8：终态 HTTP 错误后传输层即结算，每次关闭至多一次 onError，本标记再兜一层。
  let errorSuspicionFired = false
  const refresh = (reopen: boolean) => {
    void refreshPaneLiveState(pane, generation, sessionId, reopen).catch(() => undefined)
  }
  const liveProgress = () => {
    if (!paneLiveCallbackValid(pane, generation, sessionId)) return false
    noteSessionLiveData(pane.key)
    return true
  }
  const handle = startSessionLiveStream({
    sessionId,
    paneKey: pane.key,
    authToken: pane.liveAuth.authToken,
    onThreadChanged: () => { refresh(true) },
    onMembersChanged: (paneKey) => {
      // members.changed 是控制帧：计入上限（由控制帧刷新内部记账），
      // 不能用 liveProgress 重置连胜。
      if (!paneLiveCallbackValid(pane, generation, sessionId)) return
      notifyMembersChanged(paneKey)
      refresh(true)
    },
    onTurnStarted: () => { if (liveProgress()) refresh(false) },
    onExecution: (event) => { if (liveProgress()) consumeSessionExecution(pane, event) },
    onTurnCompleted: (event) => {
      if (!liveProgress()) return
      if (pane.foreignRun?.messageId === event.message_id) {
        pane.foreignRun = null
        pane.foreignRunFinished = true
      }
      refresh(false)
    },
    onAccessLost: (paneKey, reason) => markAccessLost(paneKey, reason),
    // T8：畸形帧只做诊断计数，不产生界面。
    onMalformedFrame: () => { pane.malformedFrameCount += 1 },
    onError: (error) => {
      if (errorSuspicionFired) return
      errorSuspicionFired = true
      void handlePaneLiveStreamError(pane, generation, sessionId, error.status).catch(() => undefined)
    },
  })
  pane.liveStream = markRaw(handle)
}

/** T7：只有当前 pane 允许持有实时流；切换视图即中止其余 pane 的流。 */
function syncPaneLiveStream() {
  const active = activePane()
  for (const pane of state.panes) {
    if (pane !== active && pane.liveStream) stopPaneLiveStream(pane)
  }
  if (active) startPaneLiveStream(active)
}

/** T7：members.changed 只递增 pane 计数器，绝不自己发请求。 */
function notifyMembersChanged(paneKey: string) {
  const pane = findPaneByKey(paneKey)
  if (pane) pane.membersRevision += 1
}

/** T7：按会话 id 取单实例计数器，供会话头部唯一调用点使用。 */
function membersRevisionFor(sessionId: string | null): number {
  if (!sessionId) return 0
  const pane = findPaneBySessionId(sessionId)
  return pane ? pane.membersRevision : 0
}

/**
 * T7 访问丢失闩锁——`accessLost` 的唯一写入者。对同一 pane key 只生效一次：
 * 同时中止会话实时流、本地 POST 句柄与恢复控制器；后续调用是空操作，不会
 * 二次触碰已经中止的句柄。T8 的 POST 路径复用同一动作，界面只读该标记。
 */
function markAccessLost(paneKey: string, reason: SessionLiveAccessRevokedReason) {
  const pane = findPaneByKey(paneKey)
  if (!pane || pane.accessLost) return
  pane.accessLost = true
  pane.accessLostReason = reason
  stopPaneLiveStream(pane)
  pane.activeStream?.abort()
  pane.activeStream = null
  pane.abortController?.abort()
  pane.abortController = null
  pane.authResumeController?.abort()
  pane.authResumeController = null
  const sessionId = pane.sessionId
  if (sessionId) runtimeCallbacks.onSharedAccessLost?.(sessionId, reason)
}

/** 把一条 V3 事件应用到某条消息上；返回 false 表示是重复事件。 */
function applyExecutionEventToMessage(
  pane: ChatRuntimePane,
  msg: RuntimeMessage,
  ev: ExecutionEventV3,
): boolean {
  if (!isExecutionEventV3(ev)) return false
  if (!applyRuntimeV3Event(ensureExecV3(msg), ev)) return false
  applyAssistantContentEvent(msg, ev)
  applyInterventionTransition(pane, browserInterventionTransition(ev))
  return true
}

/**
 * T8 归属：会话 SSE 的执行帧要等本地 POST 拿到响应头、确定归属之后再消费；
 * 此前先缓冲。外来帧的目标行还没并进快照时，进 pendingForeign 等快照补应用，
 * 而不是被静默丢弃。
 */
function consumeSessionExecution(pane: ChatRuntimePane, frame: SessionLiveExecutionEvent) {
  if (pane.localPostPending && !pane.localPostMessageId) {
    bufferPreHeaderEvent(pane.preHeader, frame, utf8ByteLength(JSON.stringify(frame)))
    return
  }
  if (shouldIgnoreSessionExecution(pane.localPostMessageId, frame.message_id)) return
  const target = pane.messages.find(
    (msg) => msg.role === 'assistant' && msg.message_id === frame.message_id,
  )
  if (target) {
    applyExecutionEventToMessage(pane, target, frame.event)
    return
  }
  bufferPreHeaderEvent(pane.pendingForeign, frame, utf8ByteLength(JSON.stringify(frame)))
}

/** T8：把缓冲的外来帧按流内顺序补应用到快照刚并进来的行上；仍旧没有行的丢弃。 */
function flushPendingForeignExecutions(pane: ChatRuntimePane) {
  for (const frame of drainPreHeaderEvents(pane.pendingForeign, pane.localPostMessageId)) {
    const target = pane.messages.find(
      (msg) => msg.role === 'assistant' && msg.message_id === frame.message_id,
    )
    if (target) applyExecutionEventToMessage(pane, target, frame.event)
  }
}

/** T8：响应头到达，认领本地 POST 归属并消费前置缓冲里的外来帧。 */
function adoptLocalPostMessageId(pane: ChatRuntimePane, messageId: string) {
  pane.localPostMessageId = messageId
  for (const frame of drainPreHeaderEvents(pane.preHeader, messageId)) {
    const target = pane.messages.find(
      (msg) => msg.role === 'assistant' && msg.message_id === frame.message_id,
    )
    if (target) applyExecutionEventToMessage(pane, target, frame.event)
  }
}


/** 判断输入是否包含可发送内容（文本、图片、附件或已选技能）。 */
function hasSendContent(input: SendInput, text: string): boolean {
  return Boolean(text || input.images.length > 0 || input.documents.length > 0 || input.selectedSkillId)
}

/** 具备发送所需基础身份（令牌、用户与非 default 空间）的发送输入。 */
type SendInputReady = SendInput & { authToken: string; userId: string; tenantId: string }

/** 判断当前输入是否具备发送所需的基础身份。 */
function hasSendIdentity(input: SendInput): input is SendInputReady {
  const hasBase = input.authToken && input.userId && input.tenantId
  return Boolean(hasBase) && input.tenantId !== 'default'
}

/** 额度或附件链路失败时写入错误消息并复位 running 状态。 */
function pushSendFailure(pane: ChatRuntimePane, operationId: number, input: SendInput, uploadErr: unknown): void {
  // 停止/重新发送后旧预检请求的失败不得污染新轮次（成功路径已有相同校验）。
  if (pane.operationId !== operationId) return
  input.onRejected?.()
  pane.messages.push({
    _id: nextMessageId(),
    role: 'assistant',
    content: `[Error: ${input.locale === 'zh' ? '附件上传失败' : 'Failed to upload attachments'}: ${uploadErr}]`,
  })
  setPaneRunning(pane, false)
  pane.activeAuthToken = null
}

/** 校验可用额度；不足时写入提示消息并复位 running，返回是否可继续发送。 */
async function checkSendQuota(pane: ChatRuntimePane, operationId: number, input: SendInputReady): Promise<boolean> {
  const quota = await fetchOrgBilling(input.authToken).catch((uploadErr) => {
    pushSendFailure(pane, operationId, input, uploadErr)
    return null
  })
  if (!quota || pane.operationId !== operationId) return false
  const remaining = Number(quota.data?.remainingPoints ?? 0)
  const unlimited = quota.data?.unlimited === true
  if (quota.ok && (unlimited || remaining > 0)) return true
  const isEnterprise = quota.data?.spaceType === 'enterprise'
  pane.messages.push({
    _id: nextMessageId(),
    role: 'assistant',
    content: isEnterprise
      ? '当前企业分派额度已用尽，请联系企业管理员调整额度。'
      : '个人赠送额度已用尽，请升级或切换到有可用额度的空间。',
  })
  setPaneRunning(pane, false)
  return false
}

type PreparedAttachments = { images: RuntimeImageInfo[]; documents: RuntimeDocumentInfo[] }

/** 上传本轮附件；失败时写入错误消息并复位 running，返回 null 表示不可继续。 */
async function prepareSendAttachments(
  pane: ChatRuntimePane,
  operationId: number,
  input: SendInputReady,
): Promise<PreparedAttachments | null> {
  try {
    const uploaded = await uploadAttachments(input.userId, input.images, input.documents, input.authToken,
      () => pane.operationId !== operationId)
    if (pane.operationId !== operationId) return null
    return { images: uploaded.images as RuntimeImageInfo[], documents: uploaded.documents }
  } catch (uploadErr) {
    pushSendFailure(pane, operationId, input, uploadErr)
    return null
  }
}

/** 组装本地乐观用户行（作者/知识引用随行带上，供 person 展示与重放对齐）。 */
function buildUserMessage(
  text: string,
  prepared: PreparedAttachments,
  input: SendInput,
  localUserMessageId: string,
): RuntimeMessage {
  const author: ChatMessageAuthor = input.viewerAuthor ?? {
    user_id: input.userId || '',
    display_name: null,
    avatar_url: null,
  }
  const message: RuntimeMessage = {
    _id: nextMessageId(),
    // T2：客户端用户消息 id 由本机生成并作为 X-User-Message-Id 上报，
    // 后端 409 user_message_id_conflict 时按手动模式撤销两条乐观行。
    message_id: localUserMessageId,
    role: 'user',
    content: text,
    user_id: author.user_id || input.userId || undefined,
    author,
    images: prepared.images as RuntimeImageInfo[],
    documents: prepared.documents,
    created_at: new Date().toISOString(),
  }
  if (input.knowledgeReferences?.length) message.knowledge_references = input.knowledgeReferences
  return message
}

/** 追加空的 assistant 占位消息并复位执行态，返回该消息。 */
function appendAssistantMessage(pane: ChatRuntimePane): RuntimeMessage {
  const assistantMsg: RuntimeMessage = { _id: nextMessageId(), role: 'assistant', content: '' }
  pane.messages.push(assistantMsg)
  pane.activeAssistantMessageId = assistantMsg._id || null
  ensureExecV3(assistantMsg).reset()
  resetPanePreview(pane)
  return assistantMsg
}

type ApiChatMessage = {
  role: RuntimeMessage['role']
  content: string
  images: RuntimeImageInfo[]
  documents: RuntimeDocumentInfo[]
  knowledge_references?: KnowledgeReference[]
}

function toApiChatMessage(m: RuntimeMessage): ApiChatMessage {
  const base: ApiChatMessage = { role: m.role, content: m.content, images: m.images || [], documents: m.documents || [] }
  if (m.knowledge_references?.length) base.knowledge_references = m.knowledge_references
  return base
}

/** 组装发给后端的聊天补全请求体。 */
function buildChatStreamRequest(pane: ChatRuntimePane, input: SendInput) {
  return {
    modelId: input.modelId || undefined,
    knowledgeQaEnabled: input.knowledgeQaEnabled,
    selectedPluginIds: input.selectedPluginIds?.length ? input.selectedPluginIds : undefined,
    ontology: input.ontology,
    memoryScope: input.memoryScope || undefined,
    knowledgeBaseIds: input.knowledgeBaseIds,
    knowledgeDocumentIds: input.knowledgeDocumentIds?.length ? input.knowledgeDocumentIds : undefined,
    timezone: input.timezone,
    messages: pane.messages.slice(0, -1).map(toApiChatMessage),
    output_spec: {
      user_id: input.userId || undefined,
      tenant_id: input.tenantId || undefined,
      task_id: pane.sessionId || undefined,
      selected_skill_id: input.selectedSkillId || undefined,
      manual_skill_selected: Boolean(input.selectedSkillId) || undefined,
      // 会话归属项目：新建会话时后端写入 session.project_id（默认 'default'）。
      project_id: input.projectId || undefined,
      // 051 FR-003：新建会话绑定的数字员工（backend SessionCreate 校验别名 employeeId/employee_id）。
      employee_id: input.employeeId || undefined,
    },
  }
}

/** 流首帧带回会话 id 时，同步 model 绑定并解析 pane 归属。 */
function handleStreamSessionId(pane: ChatRuntimePane, input: SendInput, assistantMsg: RuntimeMessage, sid: string, callbacks: RuntimeCallbacks): void {
  if (input.modelId) pane.modelInstanceId = input.modelId
  assistantMsg._backendSid = sid
  resolvePaneSession(pane, sid, callbacks)
}

/** 后端流的游标与终止态，供同一轮内的恢复逻辑共享。 */
type BackendStreamState = { cursor: number; terminalReceived: boolean }

function findRuntimeMessage(pane: ChatRuntimePane, messageId: string | undefined): RuntimeMessage | undefined {
  return pane.messages.find((item) => item._id === messageId)
}

/** 应用 V3 事件，返回 store 是否真的接受了它。 */
function applyRuntimeV3Event(store: ExecutionStoreV3, ev: ExecutionEventV3): boolean {
  const before = store.state.rawEvents.length
  store.applyEvent(ev)
  return store.state.rawEvents.length > before
}

function isTerminalRunEvent(ev: ExecutionEventV3): boolean {
  return ev.type === 'run.completed' || ev.type === 'run.failed' || ev.type === 'run.cancelled'
}

/** 记录后端流的终止事件，供 EOF 后判定是否需要主动恢复。 */
function markBackendTerminal(state: BackendStreamState, ev: ExecutionEventV3, fromBackend: boolean): void {
  if (fromBackend && isTerminalRunEvent(ev)) state.terminalReceived = true
}

/** 按事件流序列号推进后端游标。 */
function advanceBackendCursor(state: BackendStreamState, ev: ExecutionEventV3): void {
  const sequence = Number(ev.stream_seq_end || ev.stream_seq || 0)
  state.cursor = sequence > 0 ? Math.max(state.cursor, sequence) : state.cursor + 1
}

/** 按浏览器接管迁移结果更新 pane 当前干预。 */
function applyInterventionTransition(pane: ChatRuntimePane, transition: BrowserInterventionTransition): void {
  if (transition.kind === 'cleared') pane.activeIntervention = null
  if (transition.kind === 'activated') pane.activeIntervention = transition.intervention
}

/** 后端流失败且无法恢复时，向本地 assistant 消息写入错误事件。 */
async function recordLocalStreamError(
  assistantMsg: RuntimeMessage,
  ctrl: AbortController,
  input: SendInput,
  error: unknown,
  recovered: boolean,
): Promise<void> {
  if (recovered || ctrl.signal.aborted) return
  const detail = error as { message?: string } | null
  const errText = String(detail?.message || error || (input.locale === 'zh' ? '请求失败' : 'Request failed'))
  const localErrorId = 'err_' + Math.random().toString(36).slice(2)
  ensureExecV3(assistantMsg).applyEvent({
    v: 3,
    event_id: localErrorId,
    id: localErrorId,
    ts: Date.now(),
    type: 'item.failed',
    item_kind: 'error',
    item_id: 'local_error',
    revision: 1,
    payload: { message: errText },
  } as ExecutionEventV3)
}

/** 复位本轮流的运行态标记（调用前需确认操作未被后续操作取代）。 */
function cleanupStreamState(pane: ChatRuntimePane): void {
  pane.activeStream = null
  pane.abortController = null
  pane.activeAssistantMessageId = null
  const authCtrl = pane.authResumeController as AbortController | null
  if (authCtrl && authCtrl.signal.aborted) pane.authResumeController = null
  setPaneRunning(pane, false)
}

/** 将 execV3 的产物、事件与证据包写回 assistant 消息。 */
function finalizeAssistantArtifacts(assistantMsg: RuntimeMessage): void {
  const artifacts = assistantMsg._execV3?.state.artifacts || []
  const docs: RuntimeDocumentInfo[] = artifacts.map((a) => ({
    type: a.kind as RuntimeDocumentInfo['type'],
    url: a.url || '',
    signed_url: a.signed_url,
    object_path: a.object_path,
    filename: a.filename,
    title: a.title,
    content_type: a.content_type,
    size: a.size,
    bundle: a.bundle,
  }))
  if (docs.length) assistantMsg.documents = docs
  assistantMsg.execution_events = assistantMsg._execV3?.state.rawEvents || undefined
  assistantMsg.evidence_bundles = assistantMsg._execV3?.state.evidenceBundles || undefined
}

type ChatTurnContext = {
  pane: ChatRuntimePane
  input: SendInput
  callbacks: RuntimeCallbacks
  assistantMsg: RuntimeMessage
  operationId: number
  /** 本地乐观用户行（409 冲突时与 assistant 行一起移除）。 */
  userMessage: RuntimeMessage
  /** 本机为此轮生成的客户端用户消息 id（X-User-Message-Id）。 */
  localPostUserMessageId: string
}

/** 代理可能干净地关闭流（chunked 未收尾）：EOF 不是终态，先校验后端再决定。 */
async function recoverIfTransportClosedEarly(ctx: {
  pane: ChatRuntimePane
  assistantMsg: RuntimeMessage
  backendStream: BackendStreamState
  ctrl: AbortController
  recover: () => Promise<boolean>
}) {
  if (ctx.backendStream.terminalReceived) return
  const release = shouldReleaseToDurableRecovery({
    accessLost: ctx.pane.accessLost,
    paneAlive: findPaneByKey(ctx.pane.key) === ctx.pane,
    aborted: ctx.ctrl.signal.aborted,
  })
  if (!release) return
  // 代理可能干净地关闭流（chunked 未收尾）。先标记连接丢失，再校验后端是否真的
  // 到达终态，避免把 EOF 误判成任务完成。
  ctx.assistantMsg._connectionLostAt = Date.now()
  await ctx.recover()
}

/** 轮次结束后的浏览器接管续跑：事件回流、句柄替换与消息 id 收敛都在这里。 */
async function resumeTurnBrowserIntervention(ctx: {
  pane: ChatRuntimePane
  input: SendInput
  ctrl: AbortController
  backendStream: BackendStreamState
  assistantMsg: RuntimeMessage
  onEvent: (ev: ExecutionEventV3, options?: { fromBackend?: boolean }) => void
  onResumedHandle: (handle: ChatStreamHandle) => void
}) {
  const { pane, input, ctrl } = ctx
  if (!pane.sessionId || !input.userId || !input.authToken) return
  await resumeBrowserInterventionTaskUntilSettled({
    userId: input.userId,
    sessionId: pane.sessionId,
    authToken: input.authToken,
    modelId: input.modelId || undefined,
    locale: input.locale,
    signal: ctrl.signal,
    getIntervention: () => pane.activeIntervention,
    getMessages: () => pane.messages.slice(0, -1).map(toApiChatMessage),
    setWaitController: (controller) => { pane.authResumeController = controller },
    setRunning: (running) => setPaneRunning(pane, running),
    setActiveHandle: (resumed) => { ctx.onResumedHandle(resumed) },
    clearIntervention: () => { pane.activeIntervention = null },
    onEvent: (ev) => ctx.onEvent(ev, { fromBackend: true }),
    onMessageId: (mid) => {
      ctx.backendStream.cursor = 0
      ctx.backendStream.terminalReceived = false
      ctx.assistantMsg.message_id = mid
    },
  })
}

/** 409 提示顺手收敛一次外来运行态；侧边栏轮询也会收敛，这里只是不让提示过期。 */
async function refreshForeignRunAfterConflict(pane: ChatRuntimePane, input: SendInput) {
  if (!pane.sessionId || !input.userId) return
  try {
    const detail = await getSession(pane.sessionId, input.userId, input.tenantId || undefined, input.authToken)
    updateForeignRun(pane, detail.active_run, input.userId)
  } catch {
    // 侧边栏轮询会收敛可见的运行态。
  }
}

/** T8 归属：他人正在运行时本机不再发起；已丢失访问的 pane 也不再写。 */
function rejectSendWhenPaneBusy(pane: ChatRuntimePane, input: SendInput, callbacks: RuntimeCallbacks) {
  if (!pane.foreignRun && !pane.accessLost) return false
  input.onRejected?.()
  if (pane.foreignRun) callbacks.onSessionBusy?.(pane.sessionId, 'session_already_running')
  return true
}

/** 执行一次完整的后端聊天流：发起、事件回流、断线恢复与浏览器接管续跑。 */
async function executeChatStreamTurn(ctx: ChatTurnContext): Promise<void> {
  const { pane, input, callbacks, assistantMsg, operationId, userMessage, localPostUserMessageId } = ctx
  const ctrl = new AbortController()
  pane.abortController = ctrl
  const backendStream: BackendStreamState = { cursor: 0, terminalReceived: false }
  let activeHandle: ChatStreamHandle | null = null

  const applyAssistantEvent = (ev: ExecutionEventV3, options: { fromBackend?: boolean } = {}) => {
    const msg = findRuntimeMessage(pane, assistantMsg._id)
    if (!msg || !isExecutionEventV3(ev)) return
    // 收到后端事件即证明链路已恢复，撤掉"连接已中断"标记。
    if (options.fromBackend) msg._connectionLostAt = undefined
    const accepted = applyRuntimeV3Event(ensureExecV3(msg), ev)
    markBackendTerminal(backendStream, ev, Boolean(options.fromBackend))
    if (!accepted) return
    if (options.fromBackend) advanceBackendCursor(backendStream, ev)
    applyAssistantContentEvent(msg, ev)
    applyInterventionTransition(pane, browserInterventionTransition(ev))
  }

  const recoverDisconnectedStream = async (showRecoveryEvent = true): Promise<boolean> => {
    const messageId = assistantMsg.message_id || activeHandle?.messageId || ''
    if (!messageId) return false
    if (showRecoveryEvent) {
      applyAssistantEvent({
        v: 3,
        event_id: `recover_${messageId}`,
        id: `recover_${messageId}`,
        ts: Date.now(),
        type: 'item.completed',
        item_kind: 'commentary',
        item_id: `recover_${messageId}`,
        revision: 1,
        payload: {
          message: input.locale === 'zh' ? '连接中断，正在恢复进度' : 'Connection interrupted, recovering progress',
        },
      })
    }
    let after = backendStream.cursor
    while (!ctrl.signal.aborted) {
      try {
        const recovered = await fetchChatMessageEvents(messageId, after, { authToken: input.authToken })
        assistantMsg._connectionLostAt = undefined
        for (const ev of recovered.events) applyAssistantEvent(ev, { fromBackend: true })
        after = recovered.next_cursor
        backendStream.cursor = recovered.next_cursor
        if (!recovered.live && recovered.status !== 'live') return true
      } catch {
        // The recovery endpoint can be unavailable during the same network outage.
      }
      await new Promise((resolve) => setTimeout(resolve, 2000))
    }
    return false
  }

  // T8：本地 POST 尚未拿到响应头前，会话流的执行帧先进前置缓冲，避免误判归属。
  pane.localPostPending = true
  pane.localPostMessageId = null
  pane.preHeader = createPreHeaderBufferState<SessionLiveExecutionEvent>()
  try {
    const handle = startChatStream(
      buildChatStreamRequest(pane, input),
      (ev) => applyAssistantEvent(ev, { fromBackend: true }),
      {
        authToken: input.authToken,
        userMessageId: localPostUserMessageId,
        onSessionId: (sid) => handleStreamSessionId(pane, input, assistantMsg, sid, callbacks),
        onMessageId: (mid) => {
          // Publish the header through Vue's proxy so task controls observe the new identity.
          const live = pane.messages.find(row => row._id === assistantMsg._id)
          if (live) live.message_id = mid
          else assistantMsg.message_id = mid
          adoptLocalPostMessageId(pane, mid)
        },
        onUserMessageId: (mid) => { applyEffectiveUserMessageId(userMessage, mid) },
        onAccessRevoked: (event) => { markAccessLost(pane.key, event.reason) },
      },
    )
    activeHandle = handle
    pane.activeStream = handle
    ctrl.signal.addEventListener('abort', () => handle.abort())
    await handle.done
    await recoverIfTransportClosedEarly({
      pane,
      assistantMsg,
      backendStream,
      ctrl,
      recover: () => recoverDisconnectedStream(true),
    })
    await resumeTurnBrowserIntervention({
      pane,
      input,
      ctrl,
      backendStream,
      assistantMsg,
      onEvent: applyAssistantEvent,
      onResumedHandle: (resumed) => {
        activeHandle = resumed
        pane.activeStream = resumed
      },
    })
  } catch (error: any) {
    const skillError = error instanceof ChatStreamHttpError && skillSelectionError(error.code, input.locale)
    if (skillError) {
      pane.messages = withoutMessages(pane.messages, [userMessage._id, assistantMsg._id])
      notifySessionBusy(pane, error.code, skillError)
      input.onRejected?.()
    } else if (error instanceof ChatStreamHttpError && error.status === 409 && isManualOnlyConflict(error.code)) {
      // T8 手动模式的 409（并发运行 / 用户消息 id 冲突）：两条乐观行都撤掉，
      // 只保留会话顶部的一次性提示，输入框保持可用——不产生错误气泡、不重试、
      // 不入队。onRejected 让宿主把草稿还给用户，onSessionBusy 是全局提示面。
      pane.messages = withoutMessages(pane.messages, [userMessage._id, assistantMsg._id])
      input.onRejected?.()
      notifySessionBusy(pane, error.code)
      await refreshForeignRunAfterConflict(pane, input)
    } else if (error?.name !== 'AbortError') {
      // An aborted transport is never a network failure. Session expiry aborts the
      // stream via chatRuntime.reset(); recovering there would surface a bogus
      // "connection interrupted" row and re-poll with the already-cleared token.
      if (error?.name !== 'AbortError' && !ctrl.signal.aborted) {
        // 非 HTTP 错误才是链路问题；后端明确回错码时不该显示"连接已中断"。
        if (!(error instanceof ChatStreamHttpError)) assistantMsg._connectionLostAt = Date.now()
        const recovered = await recoverDisconnectedStream().catch(() => false)
        await recordLocalStreamError(assistantMsg, ctrl, input, error, recovered)
      }
    }
  } finally {
    // Returning here intentionally overrides any error/value from the try block
    // only when this operation was superseded or the pane was dropped by a login
    // reset. reset() clears state.panes without bumping operationId, so pane
    // identity is the only reliable signal; refreshing afterwards would fire
    // secondary requests with the token that reset just cleared.
    // eslint-disable-next-line no-unsafe-finally -- intentional early return when superseded
    if (pane.operationId !== operationId || !state.panes.includes(pane)) return
    // Transport completion owns the running flag. Clear it before any optional
    // refresh callback so a slow or failed sidebar/billing request can never
    // leave the composer stuck in its loading state.
    cleanupStreamState(pane)
    pane.localPostPending = false
    pane.localPostMessageId = null
    pane.preHeader = createPreHeaderBufferState<SessionLiveExecutionEvent>()
    finalizeAssistantArtifacts(assistantMsg)
    await refreshAfterRun(callbacks, assistantMsg._backendSid || pane.sessionId)
  }
}

// T8：手动模式下的 409 只是会话顶部的瞬时提示，属于 pane 自己——绝不进消息流，
// 不产生错误气泡，不排队也不重试。token 让重复触发重启计时，避免被旧计时提前收走。
function notifySessionBusy(pane: ChatRuntimePane, code: string | null, notice?: string) {
  pane.busyNotice = notice || (code === 'session_already_running'
    ? t('app.chat.session_busy_notice')
    : t('app.sidebar.session_running'))
  pane.busyNoticeToken += 1
  const token = pane.busyNoticeToken
  window.setTimeout(() => {
    if (pane.busyNoticeToken === token) pane.busyNotice = null
  }, SESSION_BUSY_NOTICE_MS)
}

async function sendMessage(key: string, input: SendInput, callbacks: RuntimeCallbacks = {}) {
  const pane = findPaneByKey(key)
  if (!pane) return
  pane.authResumeController?.abort()
  pane.authResumeController = null
  if (pane.running) {
    await stopGeneration(key)
    return
  }

  const text = input.text.trim()
  if (!hasSendContent(input, text)) return
  if (!hasSendIdentity(input)) {
    callbacks.onLoginRequired?.()
    return
  }
  // T8 归属：他人正在运行时本机不再发起（外来运行由会话流消费），
  // 已丢失访问的 pane 也不再写；两种情况都把草稿还给用户。
  if (rejectSendWhenPaneBusy(pane, input, callbacks)) return

  pane.operationId += 1
  const operationId = pane.operationId
  setPaneRunning(pane, true)
  pane.activeAuthToken = input.authToken
  // T7：本地 POST 一旦发起就认领实时凭据，流随后由会话流续接（同一 pane 一条）。
  pane.liveAuth = {
    userId: input.userId,
    tenantId: input.tenantId,
    authToken: input.authToken,
  }
  startPaneLiveStream(pane)

  if (!(await checkSendQuota(pane, operationId, input))) return

  const prepared = await prepareSendAttachments(pane, operationId, input)
  if (!prepared) return
  if (pane.operationId !== operationId) return

  const localPostUserMessageId = nextMessageId()
  const userMessage = buildUserMessage(text, prepared, input, localPostUserMessageId)
  pane.messages.push(userMessage)
  const assistantMsg = appendAssistantMessage(pane)
  await executeChatStreamTurn({
    pane,
    input,
    callbacks,
    assistantMsg,
    operationId,
    userMessage,
    localPostUserMessageId,
  })
}
async function stopGeneration(key: string) {
  const pane = findPaneByKey(key)
  if (!pane) return false
  if (pane.stopping || pane.accessLost || !pane.running) return false
  const resumed = pane.resumedRun
  const stopped = await stopChatGeneration(pane, (running) => setPaneRunning(pane, running))
  if (stopped && resumed) {
    await reconcileFinishedMessage(pane, resumed.conversationId)
    await refreshAfterRun(runtimeCallbacks, resumed.conversationId)
  } else if (!stopped && resumed && pane.resumedRun === resumed) {
    notifySessionBusy(pane, null, t(resumed.requiresDesktop ? 'app.cancelOnDesktop' : 'app.cancelPending'))
  }
  return stopped
}

/**
 * 重新打开会话时接回 active_run 的事件流：按 active_run.message_id 找回 assistant
 * 行，再把执行状态机接回事件流。仅自己发起的运行（initiator_user_id === userId）
 * 设置运行态与停止句柄；外来运行或 legacy 无发起人记录只跟随进度，不提供停止。
 */
function startOwnedRunRecovery(
  pane: ChatRuntimePane,
  detail: SessionDetail,
  userId: string,
  authToken: string,
  callbacks: RuntimeCallbacks,
) {
  const activeRun = detail.active_run
  const messageId = activeRun?.message_id
  if (!messageId) return
  const assistant = [...pane.messages].reverse().find(
    (item) => item.role === 'assistant' && item.message_id === messageId,
  )
  if (!assistant) return
  const sessionId = detail.id
  const restoredStore = ensureExecV3(assistant)
  pane.activeIntervention = normalizeBrowserIntervention(restoredStore.state.intervention)
  const controller = new AbortController()
  pane.abortController = controller
  pane.activeAssistantMessageId = assistant._id || null
  const runInitiatorUserId = activeRun.initiator_user_id || ''
  if (runInitiatorUserId === userId) {
    pane.activeAuthToken = authToken
    pane.resumedRun = {
      conversationId: sessionId,
      messageId,
      stopDesktop: pane.executionLocation === 'desktop'
        ? () => recoverDesktopTurn(!pane.codeProject, sessionId, messageId, true)
        : undefined,
    }
    setPaneRunning(pane, true)
  }
  const applyIntervention = (event: ExecutionEventV3) => {
    const transition = browserInterventionTransition(event)
    if (transition.kind === 'cleared') pane.activeIntervention = null
    if (transition.kind === 'activated') pane.activeIntervention = transition.intervention
  }
  void (async () => {
    const store = restoredStore
    try {
      await followRestoredTurn(pane, controller, sessionId, messageId, assistant, store, authToken, applyIntervention)
      if (!controller.signal.aborted && pane.activeIntervention) {
        await resumeBrowserInterventionTaskUntilSettled({
          userId,
          sessionId,
          authToken,
          locale: getLocale(),
          signal: controller.signal,
          getIntervention: () => pane.activeIntervention,
          getMessages: () => pane.messages,
          setWaitController: (waitController) => { pane.authResumeController = waitController },
          setRunning: (running) => setPaneRunning(pane, running),
          setActiveHandle: (handle) => { pane.activeStream = handle },
          clearIntervention: () => { pane.activeIntervention = null },
          onEvent: (event) => {
            store.applyEvent(event)
            applyAssistantContentEvent(assistant, event)
            applyIntervention(event)
          },
          onMessageId: (nextMessageId) => { assistant.message_id = nextMessageId },
        })
      }
    } finally {
      if (!ownsRestoredTurn(pane, controller, sessionId, assistant)) return
      pane.abortController = null
      pane.resumedRun = null
      pane.activeAuthToken = null
      pane.activeAssistantMessageId = null
      setPaneRunning(pane, false)
      if (pane.sessionId) await reconcileFinishedMessage(pane, pane.sessionId)
      await refreshAfterRun(callbacks, pane.sessionId)
    }
  })()
}

export function useChatRuntimeStore(callbacks: RuntimeCallbacks = {}) {
  // T7/T8：会话实时流与闩锁在模块作用域，宿主回调在此认领一次。
  setChatRuntimeCallbacks(callbacks)
  const panes = computed(() => state.panes)
  const activeChatKey = computed(() => state.activeKey)
  const activeChatPane = computed(() => activePane())
  const runningSessionIds = computed(() => {
    const ids = new Set<string>()
    for (const pane of state.panes) {
      if (pane.running && pane.sessionId) ids.add(pane.sessionId)
    }
    return ids
  })
  const unreadSessionIdSet = computed(() => state.unreadSessionIds)
  const currentSessionId = computed(() => activePane()?.sessionId || null)

  function reset() {
    for (const pane of state.panes) {
      pane.activeStream?.abort()
      pane.abortController?.abort()
      pane.authResumeController?.abort()
      stopPaneLiveStream(pane)
      pane.liveAuth = null
    }
    state.panes = []
    state.activeKey = ''
    state.unreadSessionIds = new Set()
  }

  function startLocalSession() {
    const pane = createPane({ sessionId: null })
    state.panes = [...state.panes, pane]
    setActivePane(pane)
    pruneInactivePanes()
    return pane
  }

  // -- T7/T8：会话实时状态 ---------------------------------------------------
  // 实时流、闩锁与外来看起来都在模块层实现（唯一构造点 startPaneLiveStream）；
  // 这里只做宿主边界：凭据认领、权威刷新入口、会话列表的 active_run 同步。

  /** 认领凭据并拉一次权威快照（宿主侧手动刷新 / 列表轮询后的收敛点）。 */
  async function refreshSession(sessionId: string, userId: string, tenantId?: string, authToken?: string | null) {
    const pane = findPaneBySessionId(sessionId)
    if (!pane) return null
    if (authToken) pane.liveAuth = { userId, tenantId: tenantId || 'default', authToken }
    const auth = pane.liveAuth
    if (!auth) return pane
    try {
      const detail = await getSession(sessionId, auth.userId, auth.tenantId, auth.authToken)
      if (findPaneBySessionId(sessionId) !== pane) return null
      pane.shared = detail.access === 'shared' || (detail.participant_count ?? 0) > 0
      const refreshed = mergeAuthoritativeMessages(pane.messages, detail.messages || []).messages
      // 上游增量：Code 项目刷新时保留本地任务改动，避免权威快照覆盖掉在途 _codeChanges。
      if (pane.codeProject) preserveTaskChanges(pane.messages, refreshed)
      pane.messages = refreshed
      for (const message of pane.messages) {
        if (message.role === 'assistant') reconcileMessageExecutionSnapshot(message)
      }
      updateForeignRun(pane, detail.active_run, auth.userId)
      if (!pane.foreignRun) pane.foreignRunFinished = false
      flushPendingForeignExecutions(pane)
    } catch {
      // 网络/权限失败：保留现有消息，等待下一次触发。
    }
    return pane
  }

  /**
   * T8：会话列表的 active_run 是外来运行的第二来源（会话流可能不在本 pane）。
   * 只在"外来运行刚结束"时补一次权威刷新，把收尾载荷并进来。
   */
  function syncActiveRuns(list: SessionSummary[], viewerUserId: string) {
    for (const summary of list) {
      const pane = findPaneBySessionId(summary.id)
      if (!pane) continue
      const hadForeignRun = Boolean(pane.foreignRun)
      // T8：上次权威刷新失败时保留手动刷新兜底；摘要轮询显示运行已结束即自动重试一次。
      const needsRetry = pane.foreignRunFinished && !summary.active_run
      updateForeignRun(pane, summary.active_run, viewerUserId)
      const settled = (hadForeignRun && !pane.foreignRun) || needsRetry
      if (settled && pane.key === state.activeKey && pane.liveAuth) {
        void refreshPaneLiveState(pane, pane.liveGeneration, summary.id, false).catch(() => undefined)
      }
    }
  }

  async function selectSession(sessionId: string, userId: string, tenantId?: string, authToken?: string | null) {
    const seq = ++selectionSeq
    clearUnread(sessionId)
    const liveAuth = authToken ? { userId, tenantId: tenantId || 'default', authToken } : null
    const existing = findPaneBySessionId(sessionId)
    if (existing) {
      // T7：再次打开时重认凭据；流已失效则重新挂上，已在则保持唯一一条。
      existing.liveAuth = liveAuth
      setActivePane(existing)
      syncPaneLiveStream()
      return existing
    }
    const inflightKey = `${userId}:${tenantId || ''}:${sessionId}`
    let pending = sessionLoadInflight.get(inflightKey)
    if (!pending) {
      pending = getSession(sessionId, userId, tenantId, authToken)
      sessionLoadInflight.set(inflightKey, pending)
      void pending.finally(() => {
        if (sessionLoadInflight.get(inflightKey) === pending) sessionLoadInflight.delete(inflightKey)
      })
    }
    const detail: SessionDetail = await pending
    if (seq !== selectionSeq) return null
    if (findPaneBySessionId(sessionId)) return findPaneBySessionId(sessionId)
    const pane = createPane({
      key: `session_${detail.id}`,
      sessionId: detail.id,
      messages: detail.messages || [],
    })
    pane.executionLocation = detail.execution_location || 'server'
    pane.runtimePresetId = detail.runtime_preset_id || 'askai-enterprise'
    pane.modelInstanceId = detail.model_instance_id || ''
    pane.codeProject = detail.code_project || null
    pane.shared = snapshotIsShared(detail)
    pane.liveAuth = liveAuth
    updateForeignRun(pane, detail.active_run, userId)
    state.panes = [...state.panes, pane]
    setActivePane(pane)
    pruneInactivePanes()
    // T7：所有会话（含 owner）都挂一条会话实时流；所有者自己的运行由本地 POST
    // 承载，外来运行由 T8 归属规则消费，不会双写。
    startPaneLiveStream(pane)
    // 只有自己发起的运行才挂本地恢复循环；外来运行交给实时流 + 快照。
    if (authToken) startOwnedRunRecovery(pane, detail, userId, authToken, callbacks)
    return pane
  }

  function removeSession(sessionId: string) {
    const pane = findPaneBySessionId(sessionId)
    pane?.authResumeController?.abort()
    if (pane) {
      stopPaneLiveStream(pane)
      pane.liveAuth = null
    }
    state.panes = state.panes.filter((item) => item.sessionId !== sessionId)
    clearUnread(sessionId)
    if (currentSessionId.value === sessionId) {
      startLocalSession()
    }
    syncPaneLiveStream()
  }

  function sessionIsRunning(sessionId: string) {
    return runningSessionIds.value.has(sessionId)
  }

  function sessionIsUnread(sessionId: string) {
    return unreadSessionIdSet.value.has(sessionId)
  }

  function clearPaneIntervention(key: string) {
    const pane = findPaneByKey(key)
    if (pane) pane.activeIntervention = null
  }

  function setPanePreviewExpanded(_key: string, _expanded: boolean) {
    // Kept as an API boundary for future sidecar persistence; current expansion
    // remains local to ChatWindow because it is visual-only state.
  }

  /** Switch a pane between the conversation view and the trajectory view (028). */
  function setPaneView(key: string, view: 'chat' | 'trajectory') {
    const pane = findPaneByKey(key)
    if (pane) pane.activeView = view
  }

  /**
   * Renderer-neutral boundary for a Runtime owned by the desktop main process.
   * It deliberately reuses the authoritative message and V3 execution stores;
   * local Code must not grow a second chat/timeline implementation.
   */
  function beginExternalTurn(key: string, text: string, sessionId: string, project?: DshCodeSession, files?: File[]): ExternalTurnHandle {
    const pane = findPaneByKey(key)
    if (!pane) throw new Error('chat pane is unavailable')
    if (pane.running) throw new Error('chat pane already has an active turn')
    pane.operationId++
    Object.assign(pane, desktopTurnBinding(project))
    resolvePaneSession(pane, sessionId, callbacks)
    pane.executionLocation = 'desktop'
    pane.runtimePresetId = 'code'
    const user: RuntimeMessage = {
      _id: nextMessageId(), role: 'user', content: text, created_at: new Date().toISOString(),
      documents: files?.map(file => ({
        type: 'generic', url: '', local_only: true, relative_path: relativePath(file), filename: file.name, size: file.size,
      })),
    }
    const assistant: RuntimeMessage = { _id: nextMessageId(), role: 'assistant', content: '' }
    pane.messages.push(user, assistant)
    pane.activeAssistantMessageId = assistant._id || null
    ensureExecV3(assistant).reset()
    resetPanePreview(pane)
    setPaneRunning(pane, true)
    return {
      pane,
      assistant,
      bindMessageId(messageId: string) {
        assistant.message_id = messageId
      },
      apply(event: ExecutionEventV3) {
        if (!isExecutionEventV3(event)) return false
        const store = ensureExecV3(assistant)
        const before = store.state.rawEvents.length
        store.applyEvent(event)
        if (store.state.rawEvents.length === before) return false
        applyAssistantContentEvent(assistant, event)
        return true
      },
      finish(reconcile = false) {
        if (pane.activeAssistantMessageId !== assistant._id) return
        pane.activeAssistantMessageId = null
        setPaneRunning(pane, false)
        if (reconcile) void reconcileFinishedMessage(pane, sessionId)
        void refreshAfterRun(callbacks, pane.sessionId)
      },
      setCodeChanges(changes: DshTaskChangeSet) {
        const target = pane.messages.find(message => message._id === assistant._id)
        if (target) target._codeChanges = changes
      },
    }
  }

  return {
    panes,
    activeChatKey,
    activeChatPane,
    currentSessionId,
    runningSessionIds,
    unreadSessionIdSet,
    reset,
    startLocalSession,
    selectSession,
    refreshSession,
    syncActiveRuns,
    removeSession,
    sessionIsRunning,
    sessionIsUnread,
    clearUnread,
    clearPaneIntervention,
    setPanePreviewExpanded,
    setPaneView,
    beginExternalTurn,
    sendMessage: (key: string, input: SendInput) => sendMessage(key, input, callbacks),
    stopGeneration,
    // T7/T8：闩锁与单实例计数器是 store 级能力，宿主只做只读/单点写。
    markAccessLost,
    notifyMembersChanged,
    membersRevisionFor,
  }
}
