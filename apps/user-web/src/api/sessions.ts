import axios from 'axios'
import type { KnowledgeReference } from './knowledgeReferences'

/** 共享会话中一条消息的作者标识；与后端 ChatMessageAuthor 对应。 */
export type ChatMessageAuthor = {
  user_id: string
  display_name: string | null
  avatar_url: string | null
}

export type ChatMessage = {
  role: string
  content: string
  plan?: any
  progress?: { content: string; timestamp?: string }[]
  documents?: DocumentInfo[]
  images?: ImageInfo[]
  /** Server-minted id for this assistant turn (X-Message-Id from /chat/completions) */
  message_id?: string
  /** Persisted V3 events returned by GET /sessions/{id}; used for replay. */
  execution_events?: any[]
  trigger_source?: string
  scheduled_job_id?: string
  scheduled_run_id?: string
  created_at?: string
  /** T8 共享会话：发起人 user_id 与展示用作者信息。 */
  user_id?: string
  author?: ChatMessageAuthor
  /** T8：前端本地乐观行 id 与后端权威 id 的映射键。 */
  legacy_key?: string
  /** 快照内消息顺序号（后端递增），用于稳定排序。 */
  seq?: number
  /** T8：用户行附带的知识库引用。 */
  knowledge_references?: KnowledgeReference[]
  /** 用户提问卡片的结构化答案（回放用）。 */
  question_answers?: any[]
}

export type DocumentInfo = {
  type: 'pdf' | 'docx' | 'ppt' | 'pptx' | 'md' | 'xlsx'
  url: string
  relative_path?: string
  filename?: string
  title?: string
  object_path?: string
}

export type ImageInfo = {
  object_path?: string
  url?: string
  signed_url?: string
  relative_path?: string
  filename?: string
  content_type?: string
  size?: number
}

export type SessionSummary = {
  id: string
  user_id: string
  title: string
  created_at: string
  updated_at: string
  last_message_at?: string | null
  last_message_preview?: string | null
  message_count: number
  active_run?: {
    run_id: string
    message_id: string
    source: 'scheduled' | string
    /** T8：发起该运行的用户，用于判断外来运行是否属于自己。 */
    initiator_user_id?: string
    status: 'running' | 'suspended' | string
    scheduled_job_id?: string
    started_at?: string
  } | null
  scheduled_unread?: boolean
  pending_approval_count?: number
  last_scheduled_run?: { run_id: string; status: string; finished_at?: string } | null
  execution_location?: 'server' | 'desktop' | 'remote_sandbox'
  runtime_preset_id?: string
  model_instance_id?: string | null
  code_project?: { workspace_id: string; git_branch: string; worktree: boolean } | null
  /** 046 FR-011: 项目维度分组键；迁移期由后端兼容 project_id / workspace_id / "default"。 */
  project_id?: string
  /** 侧边栏扩展项：置顶时间戳（null/缺省 = 未置顶）。 */
  pinned_at?: string | null
  /** 侧边栏扩展项：是否已归档。 */
  archived?: boolean
  /** P3 三期-a 会话共享：access 是查看者视角的作用域；仅 shared 列表行与 detail 携带，owner 列表（_serialize_session_summary）省略。 */
  access?: 'owner' | 'shared'
  owner_user_id?: string
  participant_count?: number
  /** 查看者在 shared 行的未读态；owner 行不带此字段。 */
  shared_unread?: boolean
}

export type SessionDetail = SessionSummary & {
  messages: ChatMessage[]
  /** P3 三期-a：后端 SessionDetail 恒经 _serialize_session 输出（_serialize_session_summary 是列表轻量版），故 REQUIRED。 */
  access: 'owner' | 'shared'
  owner_user_id: string
  participant_count: number
  /** T6：会话 SSE 出控制帧时下发的续传游标；缺省表示需冷重连。 */
  live_cursor?: string
}

export type SessionSearchResult = SessionSummary & {
  match_type: 'title' | 'preview' | 'message'
  snippets: string[]
  matched_message_count: number
}

export type SessionListPage = {
  items: SessionSummary[]
  offset: number
  limit: number
  has_more: boolean
}

export type SessionSearchPage = {
  items: SessionSearchResult[]
  offset: number
  limit: number
  has_more: boolean
}

const client = axios.create({
  timeout: 120000,
})

function authHeaders(authToken?: string | null) {
  return authToken ? { Authorization: `Bearer ${authToken}` } : {}
}

export type DesktopProject = {
  /** 服务端文档 _id（= workspace_id；默认项目为 "default"）。 */
  _id?: string
  workspace_id: string
  tenant_id?: string
  /** 049 FR-003: 创建者 id；成员管理权归创建者。 */
  user_id?: string
  /** 049 FR-001: 项目成员（创建者不在此数组里）。 */
  member_user_ids?: string[]
  title: string
  worktree: boolean
  /** 046 FR-009: 项目状态；目录不存在 → archived，恢复 → active。 */
  status?: 'active' | 'archived'
  created_at: string
  updated_at: string
}

/** 049 FR-004: 项目成员候选（来自 end_users，可按部门子树过滤）。 */
export type ProjectMemberCandidate = {
  id: string
  name: string
  loginName: string
  mobile: string
  email: string
  departmentId: string
  departmentName: string
}

/** 049 FR-004: 成员候选分页结果。 */
export type ProjectMemberCandidatePage = {
  items: ProjectMemberCandidate[]
  total: number
  page: number
  pageSize: number
}

/** 049 FR-004: 成员弹窗左侧部门树节点（org_units 扁平表）。 */
export type ProjectDepartmentNode = {
  id: string
  name: string
  parentId: string
  depth: number
}

export async function createDesktopProject(
  payload: Pick<DesktopProject, 'workspace_id' | 'title' | 'worktree'>,
  authToken?: string | null,
): Promise<DesktopProject> {
  const response = await client.post('/askai-api/api/v1/projects', payload, { headers: authHeaders(authToken) })
  return response.data?.data
}

export async function listDesktopProjects(authToken?: string | null): Promise<DesktopProject[]> {
  const response = await client.get('/askai-api/api/v1/projects', { headers: authHeaders(authToken) })
  return Array.isArray(response.data?.data) ? response.data.data : []
}

/** 046 FR-009: 对账时自动归档/恢复项目。 */
export async function updateDesktopProjectStatus(
  projectId: string,
  status: 'active' | 'archived',
  authToken?: string | null,
): Promise<void> {
  await client.patch(`/askai-api/api/v1/projects/${encodeURIComponent(projectId)}`, { status }, { headers: authHeaders(authToken) })
}

/** 侧边栏扩展项：重命名项目标题（Web 端经 PATCH /projects/{id}）。 */
export async function updateDesktopProjectTitle(
  projectId: string,
  title: string,
  authToken?: string | null,
): Promise<DesktopProject> {
  const response = await client.patch(
    `/askai-api/api/v1/projects/${encodeURIComponent(projectId)}`,
    { title },
    { headers: authHeaders(authToken) },
  )
  return response.data?.data
}

/** 049 FR-001/FR-003: 保存项目成员（仅创建者；memberUserIds 为全量集合）。 */
export async function updateDesktopProjectMembers(
  projectId: string,
  memberUserIds: string[],
  authToken?: string | null,
): Promise<DesktopProject> {
  const response = await client.patch(
    `/askai-api/api/v1/projects/${encodeURIComponent(projectId)}`,
    { member_user_ids: memberUserIds },
    { headers: authHeaders(authToken) },
  )
  return response.data?.data
}

/** 049 FR-004: 成员候选列表（departmentId 非空时按部门及下级过滤）。 */
export async function listProjectMemberCandidates(
  departmentId: string | null | undefined,
  keyword: string,
  authToken?: string | null,
  page = 1,
  pageSize = 50,
): Promise<ProjectMemberCandidatePage> {
  const response = await client.get('/askai-api/api/v1/projects/member-candidates', {
    params: { department_id: departmentId || '', keyword: keyword || '', page, page_size: pageSize },
    headers: authHeaders(authToken),
  })
  const data = response.data?.data || {}
  return {
    items: Array.isArray(data.items) ? data.items : [],
    total: Number(data.total) || 0,
    page: Number(data.page) || page,
    pageSize: Number(data.pageSize) || pageSize,
  }
}

/** 049 FR-004: 成员弹窗部门树（本租户 active 部门）。 */
export async function listProjectDepartments(authToken?: string | null): Promise<ProjectDepartmentNode[]> {
  const response = await client.get('/askai-api/api/v1/projects/departments', { headers: authHeaders(authToken) })
  return Array.isArray(response.data?.data?.departments) ? response.data.data.departments : []
}

/** 侧边栏扩展项：置顶 / 取消置顶会话。 */
export async function pinSession(
  sessionId: string,
  userId: string,
  tenantId: string | undefined,
  pinned: boolean,
  authToken?: string | null,
): Promise<SessionSummary> {
  const response = await client.patch(`/askai-api/api/v1/sessions/${sessionId}/pin`, {
    user_id: userId,
    tenant_id: tenantId,
    pinned,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

/** 侧边栏扩展项：归档 / 取消归档会话。 */
export async function archiveSession(
  sessionId: string,
  userId: string,
  tenantId: string | undefined,
  archived: boolean,
  authToken?: string | null,
): Promise<SessionSummary> {
  const response = await client.patch(`/askai-api/api/v1/sessions/${sessionId}/archive`, {
    user_id: userId,
    tenant_id: tenantId,
    archived,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

/** 侧边栏扩展项：分叉会话（以源会话消息副本新建独立会话）。 */
export async function forkSession(
  sessionId: string,
  userId: string,
  tenantId: string | undefined,
  title: string | undefined,
  authToken?: string | null,
): Promise<SessionSummary> {
  const response = await client.post(`/askai-api/api/v1/sessions/${sessionId}/fork`, {
    user_id: userId,
    tenant_id: tenantId,
    title,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

export async function listSessions(userId: string, tenantId?: string, authToken?: string | null): Promise<SessionSummary[]> {
  const query = new URLSearchParams({ userId })
  if (tenantId) query.set('tenantId', tenantId)
  const response = await client.get(`/askai-api/api/v1/sessions?${query.toString()}`, {
    timeout: 15000, headers: authHeaders(authToken),
  })
  return response.data?.data || []
}

export async function listSessionsPaged(
  userId: string,
  tenantId?: string,
  options: { limit?: number; offset?: number; scope?: 'owner' | 'shared' } = {},
  authToken?: string | null,
): Promise<SessionListPage> {
  const limit = options.limit ?? 30
  const offset = options.offset ?? 0
  const query = new URLSearchParams({
    userId,
    paged: 'true',
    limit: String(limit),
    offset: String(offset),
  })
  if (tenantId) query.set('tenantId', tenantId)
  // P3 三期-a：scope=shared 列出分享给我（参与）的会话；后端 list_sessions 支持。
  if (options.scope) query.set('scope', options.scope)
  const response = await client.get(`/askai-api/api/v1/sessions?${query.toString()}`, {
    timeout: 15000, headers: authHeaders(authToken),
  })
  const data = response.data?.data || {}
  return {
    items: Array.isArray(data.items) ? data.items : [],
    offset: typeof data.offset === 'number' ? data.offset : offset,
    limit: typeof data.limit === 'number' ? data.limit : limit,
    has_more: Boolean(data.has_more),
  }
}

export async function searchSessions(
  userId: string,
  tenantId: string | undefined,
  queryText: string,
  options: { limit?: number; offset?: number } = {},
  authToken?: string | null,
): Promise<SessionSearchPage> {
  const limit = options.limit ?? 20
  const offset = options.offset ?? 0
  const query = new URLSearchParams({
    userId,
    q: queryText,
    limit: String(limit),
    offset: String(offset),
  })
  if (tenantId) query.set('tenantId', tenantId)
  const response = await client.get(`/askai-api/api/v1/sessions/search?${query.toString()}`, {
    timeout: 15000, headers: authHeaders(authToken),
  })
  const data = response.data?.data || {}
  return {
    items: Array.isArray(data.items) ? data.items : [],
    offset: typeof data.offset === 'number' ? data.offset : offset,
    limit: typeof data.limit === 'number' ? data.limit : limit,
    has_more: Boolean(data.has_more),
  }
}

export async function createSession(
  userId: string,
  tenantId?: string,
  title?: string,
  messages?: ChatMessage[],
  authToken?: string | null,
  employeeId?: string,
): Promise<SessionSummary> {
  const response = await client.post('/askai-api/api/v1/sessions', {
    user_id: userId,
    tenant_id: tenantId,
    title: title || 'New Chat',
    messages: messages || [],
    employeeId: employeeId || undefined,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

export async function getSession(sessionId: string, userId: string, tenantId?: string, authToken?: string | null): Promise<SessionDetail> {
  // 022 FR-15（T032）：GET 保持只读；已读标记由打开会话的宿主显式调用 markSessionRead。
  const query = new URLSearchParams({ userId })
  if (tenantId) query.set('tenantId', tenantId)
  const response = await client.get(`/askai-api/api/v1/sessions/${sessionId}?${query.toString()}`, { headers: authHeaders(authToken) })
  return response.data?.data
}

/**
 * 022 FR-15（T032）：把会话标记为已读（清除 scheduled_unread）。
 * 原先夹在 GET /sessions/{id} 里，GET 因此产生写副作用；现在显式 POST。
 */
export async function markSessionRead(
  sessionId: string,
  userId: string,
  tenantId?: string,
  authToken?: string | null,
): Promise<Record<string, unknown> | undefined> {
  const query = new URLSearchParams({ userId })
  if (tenantId) query.set('tenantId', tenantId)
  const response = await client.post(
    `/askai-api/api/v1/sessions/${encodeURIComponent(sessionId)}/read?${query.toString()}`,
    undefined,
    { headers: authHeaders(authToken) },
  )
  return response.data?.data
}

export async function deleteSession(sessionId: string, userId: string, tenantId?: string, authToken?: string | null): Promise<{ id: string }> {
  const query = new URLSearchParams({ userId })
  if (tenantId) query.set('tenantId', tenantId)
  const response = await client.delete(`/askai-api/api/v1/sessions/${sessionId}?${query.toString()}`, { headers: authHeaders(authToken) })
  return response.data?.data
}

export async function updateSessionTitle(
  sessionId: string,
  userId: string,
  tenantId: string | undefined,
  title: string,
  authToken?: string | null,
): Promise<SessionSummary> {
  const response = await client.patch(`/askai-api/api/v1/sessions/${sessionId}`, {
    user_id: userId,
    tenant_id: tenantId,
    title,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

export async function appendMessages(sessionId: string, userId: string, tenantId: string | undefined, messages: ChatMessage[], authToken?: string | null): Promise<SessionSummary> {
  const response = await client.post(`/askai-api/api/v1/sessions/${sessionId}/messages`, {
    user_id: userId,
    tenant_id: tenantId,
    messages,
  }, { headers: authHeaders(authToken) })
  return response.data?.data
}

export type SideConversation = { id: string; title: string }

export async function sideConversations(id: string, authToken: string, create: boolean): Promise<SideConversation[]> {
  const result = await client.request({
    method: create ? 'POST' : 'GET',
    url: `/askai-api/api/dsh/conversations/${encodeURIComponent(id)}/sides`,
    headers: authHeaders(authToken),
  })
  return create ? [result.data.data] : result.data.data
}
