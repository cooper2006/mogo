import { createApiClient } from './client'

const api = createApiClient({
  baseURL: '/askai-api/api/v1',
  timeout: 120000,
})

export type SkillType = 'writing_style' | 'workflow' | 'ordinary' | 'expert_package'

export interface ExpertPackageChild {
  slug: string
  name: string
  description: string
  version: string
}

export interface SkillPackageInfo {
  slug: string
  version: string
  digest: string
  files: Array<{ path: string; size: number; sha256: string }>
  warnings: Array<{ code: string; message: string; tool?: string; packageVersion?: string; skillVersion?: string }>
  kind: 'ordinary' | 'expert_package'
  children: ExpertPackageChild[]
}

export interface SkillInstallResult {
  id: string
  name: string
  slug: string
  description: string
  version: string
  type: 'ordinary' | 'expert_package'
  enabled: boolean
  duplicate: boolean
  updated: boolean
  fileCount: number
  digest: string
  warnings: Array<{ code: string; message: string; tool?: string; packageVersion?: string; skillVersion?: string; childSlug?: string; declaredName?: string; skillName?: string }>
  childCount: number
  children: ExpertPackageChild[]
  compatibility: {
    status: 'compatible' | 'warning'
    declaredTools: string[]
    referencedTools: string[]
    warnings: Array<{ code: string; message: string; tool?: string; packageVersion?: string; skillVersion?: string }>
  }
  upgrade?: SkillUpgradeInfo
  dependencyPreparation?: 'disabled' | 'not_required' | 'preparing' | 'ready' | 'failed' | 'unavailable'
}

export interface SkillUpgradeInfo {
  action: 'install' | 'duplicate' | 'upgrade' | 'replace' | 'downgrade'
  currentVersion?: string
  incomingVersion?: string
  currentName?: string
}

export interface SkillLifecycle {
  authoringMode: 'platform' | 'package'
  publicationStatus: 'draft' | 'published' | 'package'
  publishedVersion: string
  publishedReleaseId: string
  draftRevision: number
  hasUnpublishedChanges: boolean
}

export interface SkillFeedbackChannel {
  id: string
  role: 'owner' | 'member'
  commentCount: number
  unreadCount: number
  latestCommentAt: string
}

export interface SkillFeedbackSummary {
  commentCount: number
  unreadCount: number
  channels: SkillFeedbackChannel[]
}

export interface SkillItem {
  id: string
  tenantId: string
  name: string
  description: string
  scenario: string
  type: SkillType
  config: Record<string, any>
  enabled: boolean
  createdAt: string
  updatedAt: string
  packageSource?: {
    kind?: string
    mode?: string
    fileName?: string
    coordinate?: string
    sender?: { userId?: string; displayName?: string; username?: string }
    distributionId?: string
    releaseId?: string
  }
  distributionId?: string
  feedback?: SkillFeedbackSummary
  locallyModified?: boolean
  lifecycle?: SkillLifecycle
  package?: SkillPackageInfo | null
}

export interface SkillPayload {
  name: string
  description: string
  scenario: string
  type: SkillType
  config: Record<string, any>
  enabled: boolean
}

/** DSH 插件 selectable 接口（/dsh-plugins/personal/*）附带的可用性与来源字段。 */
export interface SelectableEntryMeta {
  available?: boolean
  unavailableReason?: string
  entryKind?: 'skill' | 'command'
  pluginName?: string
}

/** 技能业务标签：用于 Skills 页标签展示与组织筛选。 */
export interface SkillTag { id: string; name: string; color?: string }

export interface SelectableSkillItem extends SelectableEntryMeta {
  id: string
  /** /skills/selectable 返回 tenantId；插件项以 mainId 标识租户，故此处可缺省。 */
  tenantId?: string
  businessTags?: SkillTag[]
  name: string
  description: string
  scenario: string
  type: SkillType
  sourceScope: 'user' | 'organization'
  enabled: boolean
  updatedAt?: string
}

export interface SelectableSkillPage {
  businessTags?: SkillTag[]
  items: SelectableSkillItem[]
  nextCursor: string
  hasMore: boolean
}

/** 插件技能/命令项：后端（dsh_plugins.selectable_*）用 mainId 标识租户。 */
export interface SelectablePluginItem extends SelectableEntryMeta {
  id: string
  mainId: string
  name: string
  description: string
  scenario: string
  type: SkillType
  sourceScope: 'user' | 'organization'
  enabled: boolean
  updatedAt?: string
}

export interface SelectablePluginPage {
  items: SelectablePluginItem[]
  nextCursor: string
  hasMore: boolean
}

export interface WorkflowStepDraft {
  id?: string
  text: string
}

export type WorkflowNodeType =
  | 'read_material'
  | 'extract_resources'
  | 'understand_image'
  | 'extract_info'
  | 'compute_metric'
  | 'data_collect'
  | 'browser_automation'
  | 'internal_search'
  | 'external_search'
  | 'call_tool'
  | 'script_plugin'
  | 'generate_content'
  | 'translate_rewrite'
  | 'fill_table'
  | 'review_check'
  | 'export_delivery'

export interface WorkflowNodeDraft {
  id?: string
  type: WorkflowNodeType
  title: string
  description: string
  businessConfig?: Record<string, any>
  boundWritingSkillId?: string
  outputAlias?: string
}

export interface WorkflowCheckResult {
  pass: boolean
  logic: {
    label: string
    level: 'success' | 'warning'
    summary: string
  }
  coverage: Array<{ key: string; label: string; covered: boolean }>
  readiness: Array<{ key: string; label: string; ready: boolean }>
  suggestions: string[]
  conclusion: string
  source?: string
  message?: string
}

export interface ScriptPluginCheckIssue {
  level: 'error' | 'warning'
  code: string
  message: string
  line?: number | null
}

export interface ScriptPluginCheckResult {
  pass: boolean
  rulePass: boolean
  errors: ScriptPluginCheckIssue[]
  warnings: ScriptPluginCheckIssue[]
  llm?: {
    pass: boolean
    level: 'success' | 'warning'
    summary: string
    risks: string[]
    suggestions: string[]
  } | null
  source?: string
  message?: string
}

export interface WritingStyleDraft {
  publishChannel: string[]
  contentForm: string[]
  targetAudience: string[]
  preferredStyle: string[]
  targetLength?: {
    min?: number
    max?: number
    unit?: string
  }
  sectionStructure?: Array<Record<string, any>>
  requiredSections: string[]
  requiredElements: string[]
  forbiddenElements: string[]
  inputProfile?: Record<string, any>
  contractJson?: Record<string, any>
  skillMarkdown?: string
}

export interface SkillSourceUpload {
  object_path: string
  filename?: string
  [key: string]: unknown
}

export interface SkillDraftEnrichment {
  contract_json?: Record<string, any>
  skill_markdown?: string
}

export interface TemplateAnalysis {
  skill_markdown?: string
  resources?: Record<string, any>
}

function params(userId: string | null | undefined, tenantId: string | null | undefined) {
  return {
    userId: userId || '',
    tenantId: tenantId || 'default',
  }
}

function dataOf<T>(res: { data?: any }): T {
  return res.data?.data ?? res.data
}

export async function fetchSkills(userId: string, tenantId = 'default'): Promise<SkillItem[]> {
  const res = await api.get('/skills', { params: params(userId, tenantId), timeout: 15000 })
  return dataOf<SkillItem[]>(res) || []
}

export async function listSkills(userId: string, tenantId = 'default'): Promise<SkillItem[]> {
  return fetchSkills(userId, tenantId)
}

export async function fetchSelectableSkills(payload: {
  tagId?: string
  skillType?: string
  userId: string
  tenantId?: string
  scope?: 'all' | 'user' | 'organization'
  keyword?: string
  cursor?: string
  limit?: number
}): Promise<SelectableSkillPage> {
  const res = await api.get('/skills/selectable', {
    params: {
      ...params(payload.userId, payload.tenantId),
      scope: payload.scope || 'all',
      tagId: payload.tagId || undefined,
      skillType: payload.skillType || undefined,
      keyword: payload.keyword || '',
      cursor: payload.cursor || '',
      limit: payload.limit || 20,
    },
    timeout: 15000,
  })
  const data = dataOf<SelectableSkillPage>(res) || { items: [], nextCursor: '', hasMore: false }
  return {
    businessTags: Array.isArray(data.businessTags) ? data.businessTags : [],
    items: Array.isArray(data.items) ? data.items : [],
    nextCursor: String(data.nextCursor || ''),
    hasMore: Boolean(data.hasMore),
  }
}

export async function fetchSkill(id: string, userId: string, tenantId = 'default'): Promise<SkillItem> {
  const res = await api.get(`/skills/${id}`, { params: params(userId, tenantId) })
  return dataOf<SkillItem>(res)
}

export async function createSkill(userId: string, tenantId: string, payload: SkillPayload): Promise<SkillItem> {
  const res = await api.post('/skills', payload, { params: params(userId, tenantId), timeout: 90000 })
  return dataOf<SkillItem>(res)
}

// legacy skill 载荷（generate / update 两条路径共用）。
type LegacySkillPayload = {
  user_id?: string
  userId?: string
  tenant_id?: string
  tenantId?: string
  skill_type?: string
  type?: string
  name?: string
  description?: string
  summary?: string
  scenario?: string
  notes?: string
  config?: Record<string, unknown>
  input_profile?: Record<string, unknown>
  contract_json?: Record<string, unknown>
  skill_markdown?: string
  is_active?: boolean
  enabled?: boolean
}

// 归一化 legacy skill 载荷的配置对象：先铺原 config，再逐字段兜底。
function normalizeLegacyConfig(legacy: LegacySkillPayload): Record<string, unknown> {
  return {
    ...(legacy.config || {}),
    inputProfile: legacy.input_profile || legacy.config?.inputProfile || {},
    contractJson: legacy.contract_json || legacy.config?.contractJson || {},
    skillMarkdown: legacy.skill_markdown || legacy.config?.skillMarkdown || '',
  }
}

// 将 legacy skill 载荷归一化为服务端期望的 body。
function buildLegacySkillBody(legacy: LegacySkillPayload): SkillPayload {
  const skillType = String(legacy.skill_type || legacy.type || 'style')
  const type: SkillType = skillType === 'composite_task' || skillType === 'workflow' ? 'workflow' : 'writing_style'
  return {
    name: String(legacy.name || ''),
    description: String(legacy.description || legacy.summary || ''),
    scenario: String(legacy.scenario || legacy.notes || ''),
    type,
    config: normalizeLegacyConfig(legacy),
    enabled: legacy.is_active !== false && legacy.enabled !== false,
  }
}

export async function updateSkill(id: string, userIdOrPayload: string | any, tenantId = 'default', payload?: SkillPayload): Promise<SkillItem> {
  let userId = String(userIdOrPayload || '')
  let body = payload
  let resolvedTenantId = tenantId
  if (typeof userIdOrPayload === 'object') {
    const legacy = userIdOrPayload || {}
    userId = String(legacy.user_id || legacy.userId || '')
    resolvedTenantId = String(legacy.tenant_id || legacy.tenantId || 'default')
    body = buildLegacySkillBody(legacy)
  }
  const res = await api.put(`/skills/${id}`, body, { params: params(userId, resolvedTenantId), timeout: 90000 })
  return dataOf<SkillItem>(res)
}

export async function deleteSkill(id: string, userId: string, tenantId = 'default'): Promise<{ id: string }> {
  const res = await api.delete(`/skills/${id}`, { params: params(userId, tenantId) })
  return dataOf<{ id: string }>(res)
}

export async function setSkillEnabled(id: string, userId: string, tenantId: string, enabled: boolean): Promise<SkillItem> {
  const res = await api.patch(`/skills/${id}/enabled`, { enabled }, { params: params(userId, tenantId) })
  return dataOf<SkillItem>(res)
}

export async function installPersonalSkillZip(file: File, confirmReplace = false): Promise<SkillInstallResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('confirmReplace', String(confirmReplace))
  const res = await api.post('/skills/install-zip', form, {
    headers: { 'Content-Type': 'multipart/form-data' }, timeout: 90000,
  })
  return dataOf<SkillInstallResult>(res)
}

// Dependency preparation status for an installed Skill. A Skill that declares
// requirements.txt / package.json / apt-packages.txt gets an isolated build
// environment prepared for it; this reports where that build currently stands
// so the installer can poll until it settles.
export async function fetchSkillDependencyStatus(id: string): Promise<{ status: string }> {
  const res = await api.get(`/skills/${encodeURIComponent(id)}/dependency-status`)
  return dataOf<{ status: string }>(res)
}

export async function publishSkill(id: string, version = '', releaseNotes = ''): Promise<{ skill: SkillItem; release: { id: string; version: string; digest: string; releaseNotes: string; createdAt: string } }> {
  const res = await api.post(`/skills/${id}/publish`, { version, releaseNotes })
  return dataOf(res)
}

export async function fetchSkillReleases(id: string): Promise<Array<{ id: string; version: string; digest: string; releaseNotes: string; createdAt: string }>> {
  const res = await api.get(`/skills/${id}/releases`)
  return dataOf<{ items: any[] }>(res)?.items || []
}

export async function generateWorkflowSteps(payload: {
  name: string
  description?: string
  scenario?: string
  existingSteps?: string[]
  maxSteps?: number
  mode?: 'generate' | 'optimize' | 'supplement' | 'supplement_step'
  supplement?: string
  nodeCatalog?: Array<{ type: WorkflowNodeType; name: string; usageDescription: string; usageExample: string }>
}): Promise<{ steps: WorkflowStepDraft[]; source?: string; message?: string }> {
  const res = await api.post('/skills/generate-workflow-steps', payload, { timeout: 60000 })
  return dataOf<{ steps: WorkflowStepDraft[]; source?: string; message?: string }>(res)
}

export async function generateWorkflowNodes(payload: {
  name: string
  description?: string
  scenario?: string
  existingNodes?: WorkflowNodeDraft[]
  maxNodes?: number
  mode?: 'generate' | 'optimize' | 'supplement' | 'supplement_step'
  supplement?: string
  nodeCatalog?: Array<{ type: WorkflowNodeType; name: string; usageDescription: string; usageExample: string }>
}): Promise<{ nodes: WorkflowNodeDraft[]; source?: string; message?: string }> {
  const res = await api.post('/skills/generate-workflow-nodes', payload, { timeout: 60000 })
  return dataOf<{ nodes: WorkflowNodeDraft[]; source?: string; message?: string }>(res)
}

export async function checkWorkflowNodes(payload: {
  name: string
  description?: string
  scenario?: string
  nodes: WorkflowNodeDraft[]
  steps?: string[]
}): Promise<WorkflowCheckResult> {
  const res = await api.post('/skills/check-workflow-nodes', payload, { timeout: 60000 })
  return dataOf<WorkflowCheckResult>(res)
}

export async function checkWorkflowLogic(payload: {
  name: string
  description?: string
  scenario?: string
  steps: string[]
  nodes?: WorkflowNodeDraft[]
}): Promise<WorkflowCheckResult> {
  const res = await api.post('/skills/check-workflow-logic', payload, { timeout: 60000 })
  return dataOf<WorkflowCheckResult>(res)
}

export async function checkScriptPlugin(payload: {
  code: string
  nodeTitle?: string
  nodeDescription?: string
}): Promise<ScriptPluginCheckResult> {
  const res = await api.post('/skills/check-script-plugin', payload, { timeout: 60000 })
  return dataOf<ScriptPluginCheckResult>(res)
}

export async function fixScriptPlugin(payload: {
  code: string
  nodeTitle?: string
  nodeDescription?: string
  issues?: Array<Record<string, any>>
}): Promise<{ code: string; notes: string[]; check?: ScriptPluginCheckResult }> {
  const res = await api.post('/skills/fix-script-plugin', payload, { timeout: 90000 })
  return dataOf<{ code: string; notes: string[]; check?: ScriptPluginCheckResult }>(res)
}

export async function generateScriptPlugin(payload: {
  processingInstruction: string
  nodeTitle?: string
  nodeDescription?: string
  skillName?: string
  skillDescription?: string
  scenario?: string
  selectedInputSource?: string
  selectedInputTypes?: string[]
  workflowNodes?: WorkflowNodeDraft[]
}): Promise<{ code: string; notes: string[]; check?: ScriptPluginCheckResult }> {
  const res = await api.post('/skills/generate-script-plugin', payload, { timeout: 90000 })
  return dataOf<{ code: string; notes: string[]; check?: ScriptPluginCheckResult }>(res)
}

export async function enrichWritingStyleDraft(payload: {
  userId: string
  tenantId: string
  name: string
  description?: string
  scenario?: string
  draft: WritingStyleDraft
}): Promise<{
  inputProfile: Record<string, any>
  contractJson: Record<string, any>
  skillMarkdown: string
}> {
  const res = await api.post(
    '/skills/enrich-writing-style',
    {
      name: payload.name,
      description: payload.description || '',
      scenario: payload.scenario || '',
      draft: payload.draft,
    },
    { params: params(payload.userId, payload.tenantId), timeout: 60000 },
  )
  return dataOf(res)
}

// Compatibility for older components that are no longer used by /skills.
export async function uploadSkillSource(userId: string, file: File): Promise<SkillSourceUpload> {
  const form = new FormData()
  form.append('user_id', userId)
  form.append('file', file)
  const res = await api.post('/skills/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return dataOf<SkillSourceUpload>(res)
}

export async function analyzeTemplate(file: File): Promise<TemplateAnalysis> {
  const form = new FormData()
  form.append('file', file)
  const res = await api.post('/skills/analyze_template', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return dataOf<TemplateAnalysis>(res)
}

// 解析 generate 载荷的 type 字段：composite_task / workflow 归为 workflow，其余按写作风格。
function resolveSkillType(payload: LegacySkillPayload): SkillType {
  const rawType = String(payload?.skill_type || payload?.type || 'style')
  return rawType === 'composite_task' || rawType === 'workflow' ? 'workflow' : 'writing_style'
}

// 组装 generate 路径的配置对象。
function buildGenerateConfig(payload: LegacySkillPayload): Record<string, unknown> {
  return {
    inputProfile: payload?.input_profile || {},
    contractJson: payload?.contract_json || {},
    skillMarkdown: payload?.skill_markdown || '',
  }
}

// 组装 generate 路径的标量字段（不含 config / enabled，以保持字段顺序）。
function buildGenerateHead(payload: LegacySkillPayload): Pick<SkillPayload, 'name' | 'description' | 'scenario' | 'type'> {
  return {
    name: String(payload?.name || ''),
    description: String(payload?.description || payload?.summary || ''),
    scenario: String(payload?.scenario || payload?.notes || ''),
    type: resolveSkillType(payload),
  }
}

export async function generateSkill(payload: any) {
  const userId = String(payload?.user_id || payload?.userId || '')
  const tenantId = String(payload?.tenant_id || payload?.tenantId || 'default')
  const head = buildGenerateHead(payload)
  return createSkill(userId, tenantId, {
    ...head,
    config: buildGenerateConfig(payload),
    enabled: payload?.is_active === true,
  })
}

export async function enrichSkillDraft(payload: any): Promise<SkillDraftEnrichment> {
  const res = await api.post('/skills/enrich_draft', payload)
  return dataOf<SkillDraftEnrichment>(res)
}

// P2 组织资源视图（045 design §5）
export interface OrgSkillItem {
  id: string
  name: string
  description: string
  category: string
  tags: string[]
  sourceScope: 'personal' | 'organization'
  skillVersion?: string
}

export async function fetchOrgSkills(keyword = '', category = '', page = 1, pageSize = 20): Promise<{ items: OrgSkillItem[]; total: number }> {
  const res = await api.get('/organization-skills/catalog', {
    params: { keyword, category, page, pageSize },
    timeout: 15000,
  })
  return dataOf<{ items: OrgSkillItem[]; total: number }>(res) || { items: [], total: 0 }
}

/**
 * DSH 插件提供的技能（P 系列 plugin runtime）。
 * 与 fetchSelectableSkills 分开：插件技能走 /dsh-plugins/personal/*，
 * 由插件事先声明可用性，前端在 7140ef24 合并中丢失了这两个入口。
 */
export async function fetchSelectablePluginSkills(payload: {
  scope?: 'all' | 'user' | 'organization'
  keyword?: string
  cursor?: string
  limit?: number
}): Promise<SelectablePluginPage> {
  const res = await api.get('/dsh-plugins/personal/selectable-skills', {
    params: {
      scope: payload.scope || 'all',
      keyword: payload.keyword || '',
      cursor: payload.cursor || '0',
      limit: payload.limit || 20,
    },
    timeout: 15000,
  })
  const data = dataOf<SelectablePluginPage>(res) || { items: [], nextCursor: '', hasMore: false }
  return {
    items: Array.isArray(data.items) ? data.items : [],
    nextCursor: String(data.nextCursor || ''),
    hasMore: Boolean(data.hasMore),
  }
}

/** DSH 插件提供的斜杠命令，路由与规格同 fetchSelectablePluginSkills。 */
export async function fetchSelectablePluginCommands(payload: {
  scope?: 'all' | 'user' | 'organization'
  keyword?: string
  cursor?: string
  limit?: number
}): Promise<SelectablePluginPage> {
  const res = await api.get('/dsh-plugins/personal/selectable-commands', {
    params: {
      scope: payload.scope || 'all',
      keyword: payload.keyword || '',
      cursor: payload.cursor || '0',
      limit: payload.limit || 20,
    },
    timeout: 15000,
  })
  const data = dataOf<SelectablePluginPage>(res) || { items: [], nextCursor: '', hasMore: false }
  return {
    items: Array.isArray(data.items) ? data.items : [],
    nextCursor: String(data.nextCursor || ''),
    hasMore: Boolean(data.hasMore),
  }
}
