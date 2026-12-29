// apps/user-web/src/composables/useComposerCapabilities.ts
// 067 — 会话内能力选择器（specs/067-composer-capability-picker）
//
// 职责：⊕ 菜单面板开合 + 五类能力（插件 / 知识 / 技能 / 本体 / 记忆范围）的**本轮**选择状态 +
// 会话基线预填。
//
// 只读契约（FR-006 / FR-007）：
//   * 只调用 `GET /sessions/{id}/capability-baseline` 与 `GET /me/capability-preferences`；
//   * 绝不调用任何 PUT（偏好 / 基线都不写），改选只留在内存，下一轮回落会话基线；
//   * `toPayload()` 只带「与基线不同」的键，未使用选择器时请求体与改动前等价（FR-014）。
//
// 候选目录（不新建端点，全部复用 066 偏好页已验证的五处调用）：
//   * 插件：`GET /me/capability-preferences` 的 `catalog.plugins`（插件 installation id）；
//   * 知识库：`fetchPersonalKnowledge('mine', 'all', '', 1, 50)`；
//   * 技能：`fetchSelectableSkills`（ChatComposer 既有技能下拉同一接口）；
//   * 本体：`fetchMyOntologyGrants()` 的 `visible` 项；
//   * 记忆：固定三档 personal / project / department，仅 `catalog.memoryScopes` 里的档位可选。
//
// 降级（FR-010）：任一类目录拉取失败只把该类 `degraded` 置 true（面板禁用 + 提示），
// 不影响其余面板，也不阻塞消息发送。

import { computed, reactive, ref } from 'vue'
import {
  fetchCapabilityPreferences,
  fetchSessionCapabilityBaseline,
  normalizeCapabilityPreferences,
  type CapabilityCatalog,
  type CapabilityPreferences,
} from '../api/capabilityPreferences'
import { listDshPlugins } from '../api/dshPlugins'
import { fetchMyOntologyGrants } from '../api/ontologyGrants'
import { fetchOrganizationKnowledge, fetchPersonalKnowledge } from '../api/personalKnowledge'
import { fetchSelectableSkills } from '../api/skills'
import { getLocale } from './i18n'

/** 五类能力面板名；'' 表示全部收起（同一时刻只展开一个，FR-001）。 */
export type ComposerCapabilityPanelName = 'plugins' | 'knowledge' | 'skill' | 'ontology' | 'memory'
export type ComposerCapabilityOpenPanel = ComposerCapabilityPanelName | ''
export type ComposerOntologyScope = 'all' | 'selected'
/** '' = 本轮不声明记忆范围（沿用会话基线，FR-015）。 */
export type ComposerMemoryScope = 'personal' | 'project' | 'department' | ''

/** 面板里的一项候选。`hint` 用于灰显原因 / 补充说明。 */
export interface CapabilityOption {
  label: string
  value: string
  disabled?: boolean
  hint?: string
}

/** 本轮选择（只在内存，不落库、不进消息持久化）。 */
export interface ComposerCapabilitySelection {
  pluginIds: string[]
  knowledgeQaEnabled: boolean
  knowledgeBaseIds: string[]
  skillId: string
  ontologyScope: ComposerOntologyScope
  ontologyIds: string[]
  memoryScope: ComposerMemoryScope
  /**
   * 默认模型 / 默认数字员工（066 FR-027 客户端预填）。
   * 只影响新建会话界面的初始态，发送仍走既有 `modelId` / `employeeId` 字段，
   * 不进 `toPayload()`，因此不影响请求体零回归（067 FR-014）。
   */
  modelId: string
  employeeId: string
}

/** 五类候选目录。 */
export interface ComposerCapabilityOptions {
  plugins: CapabilityOption[]
  knowledgeBases: CapabilityOption[]
  skills: CapabilityOption[]
  ontologies: CapabilityOption[]
  memoryScopes: CapabilityOption[]
}

/**
 * 本轮请求增量：未声明 / 与基线一致的键**不出现**（FR-014 零回归）。
 * `knowledgeQaEnabled` 是既有键，始终携带。
 */
export interface ComposerCapabilityPayload {
  selectedPluginIds?: string[]
  ontology?: { scope: ComposerOntologyScope; ids: string[] }
  memoryScope?: string
  knowledgeBaseIds?: string[]
  knowledgeDocumentIds?: string[]
  knowledgeQaEnabled: boolean
  selectedSkillId?: string
}

/** 技能目录（`/skills/selectable`）需要 userId/tenantId，其余四类按令牌取。 */
export interface ComposerCapabilityContext {
  userId?: string
  tenantId?: string
}

const PANEL_NAMES: ComposerCapabilityPanelName[] = ['plugins', 'knowledge', 'skill', 'ontology', 'memory']
const MEMORY_SCOPES: Array<'personal' | 'project' | 'department'> = ['personal', 'project', 'department']
const LIMITS = { knowledgePageSize: 50, skillLimit: 50 }
const ORGANIZATION_DOC_PREFIX = 'organization:'

const text = (zh: string, en: string) => (getLocale() === 'zh' ? zh : en)

function emptySelection(): ComposerCapabilitySelection {
  return {
    pluginIds: [],
    knowledgeQaEnabled: false,
    knowledgeBaseIds: [],
    skillId: '',
    ontologyScope: 'all',
    ontologyIds: [],
    memoryScope: '',
    modelId: '',
    employeeId: '',
  }
}

function copySelection(source: ComposerCapabilitySelection, target: ComposerCapabilitySelection): void {
  target.pluginIds = [...source.pluginIds]
  target.knowledgeQaEnabled = source.knowledgeQaEnabled
  target.knowledgeBaseIds = [...source.knowledgeBaseIds]
  target.skillId = source.skillId
  target.ontologyScope = source.ontologyScope
  target.ontologyIds = [...source.ontologyIds]
  target.memoryScope = source.memoryScope
  target.modelId = source.modelId
  target.employeeId = source.employeeId
}

function sameList(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false
  return a.every((item, index) => item === b[index])
}

export function useComposerCapabilities(initialContext: ComposerCapabilityContext = {}) {
  const openPanel = ref<ComposerCapabilityOpenPanel>('')
  const selection = reactive<ComposerCapabilitySelection>(emptySelection())
  const options = reactive<ComposerCapabilityOptions>({
    plugins: [],
    knowledgeBases: [],
    skills: [],
    ontologies: [],
    memoryScopes: [],
  })
  const loading = ref(false)
  const degraded = reactive<Record<ComposerCapabilityPanelName, boolean>>({
    plugins: false,
    knowledge: false,
    skill: false,
    ontology: false,
    memory: false,
  })
  // 基线快照：`toPayload()` 用它判定「这个键用户动过没有」（FR-014）。
  const baseline = reactive<ComposerCapabilitySelection>(emptySelection())
  const runtimeMode = ref('')
  const loadedSessionId = ref('')
  const hydrated = ref(false)
  let inflight: { key: string; promise: Promise<void> } | null = null
  let hydrateEpoch = 0
  const isCurrentHydrate = (epoch: number) => () => epoch === hydrateEpoch

  /** 平台未开启按需装载时的说明（US1-4）：选择不报错，但退化为全量常驻。 */
  const notice = computed(() => {
    if (openPanel.value !== 'plugins') return ''
    if (!runtimeMode.value || runtimeMode.value === 'on_demand') return ''
    return text(
      '当前为全量常驻模式，本轮选择只影响可见性说明，不会改变装载方式。',
      'Eager loading is on; this turn’s selection only affects visibility notes.',
    )
  })

  function togglePanel(name: ComposerCapabilityPanelName): void {
    openPanel.value = openPanel.value === name ? '' : name
  }

  function closePanel(): void {
    openPanel.value = ''
  }

  /** 面板内改选：只写内存（FR-007）。 */
  function applyPatch(patch: Partial<ComposerCapabilitySelection>): void {
    if (patch.pluginIds) selection.pluginIds = [...patch.pluginIds]
    if (typeof patch.knowledgeQaEnabled === 'boolean') selection.knowledgeQaEnabled = patch.knowledgeQaEnabled
    if (patch.knowledgeBaseIds) selection.knowledgeBaseIds = [...patch.knowledgeBaseIds]
    if (typeof patch.skillId === 'string') selection.skillId = patch.skillId
    if (patch.ontologyScope) selection.ontologyScope = patch.ontologyScope
    if (patch.ontologyIds) selection.ontologyIds = [...patch.ontologyIds]
    if (typeof patch.memoryScope === 'string') selection.memoryScope = patch.memoryScope as ComposerMemoryScope
  }

  function prefillFromPreferences(raw?: Partial<CapabilityPreferences> | null): void {
    const preferences = normalizeCapabilityPreferences(raw)
    const next: ComposerCapabilitySelection = {
      pluginIds: [...preferences.plugins.enabled],
      knowledgeQaEnabled: preferences.knowledge.qaEnabled === true,
      knowledgeBaseIds: [...preferences.knowledge.baseIds],
      skillId: preferences.skills.enabled[0] || '',
      ontologyScope: preferences.ontology.scope === 'selected' ? 'selected' : 'all',
      ontologyIds: [...preferences.ontology.ids],
      // 偏好里记忆范围是多选集合，会话层是单选：按固定顺序取第一个命中的档位。
      memoryScope: MEMORY_SCOPES.find((scope) => preferences.memory.scopes.includes(scope)) || '',
      // 066 FR-027 客户端部分：默认模型 / 默认数字员工也要能预填，否则新会话页是空态。
      modelId: preferences.model.modelInstanceId || '',
      employeeId: preferences.employee.employeeId || '',
    }
    copySelection(next, selection)
    copySelection(next, baseline)
  }

  async function loadPlugins(catalog: CapabilityCatalog | null, isCurrent: () => boolean): Promise<void> {
    if (!catalog) {
      degraded.plugins = true
      options.plugins = []
      return
    }
    const ids = Array.isArray(catalog.plugins) ? catalog.plugins.map((item) => String(item)) : []
    // 名字是加分项：拿不到就退回 id，不影响可用性。
    const names = await listDshPlugins()
      .then((items) => new Map((items || []).map((item) => [item.id, item.name || item.id])))
      .catch(() => new Map<string, string>())
    if (!isCurrent()) return
    options.plugins = ids.map<CapabilityOption>((id) => ({ label: names.get(id) || id, value: id }))
    degraded.plugins = false
  }

  async function loadKnowledgeBases(isCurrent: () => boolean): Promise<void> {
    const [personalResult, organizationResult] = await Promise.allSettled([
      fetchPersonalKnowledge('mine', 'all', '', 1, LIMITS.knowledgePageSize),
      fetchOrganizationKnowledge('', 1, LIMITS.knowledgePageSize),
    ])
    if (!isCurrent()) return
    const next: CapabilityOption[] = []
    if (personalResult.status === 'fulfilled') {
      next.push(...(personalResult.value.items || []).map<CapabilityOption>((item) => ({
        label: item.name || item.id,
        value: item.id,
        hint: text('我的', 'Mine'),
      })))
    }
    if (organizationResult.status === 'fulfilled') {
      next.push(...(organizationResult.value.items || []).map<CapabilityOption>((item) => ({
        label: item.name || item.id,
        value: `${ORGANIZATION_DOC_PREFIX}${item.id}`,
        hint: text('组织', 'Organization'),
      })))
    }
    options.knowledgeBases = next
    degraded.knowledge = personalResult.status === 'rejected' && organizationResult.status === 'rejected'
  }

  async function loadSkills(ctx: ComposerCapabilityContext, isCurrent: () => boolean): Promise<void> {
    if (!ctx.userId) {
      // 没有身份就拿不到候选，但这不算目录故障（不降级）。
      options.skills = []
      return
    }
    try {
      const page = await fetchSelectableSkills({
        userId: ctx.userId,
        tenantId: ctx.tenantId || 'default',
        scope: 'all',
        limit: LIMITS.skillLimit,
      })
      if (!isCurrent()) return
      options.skills = (page.items || []).map<CapabilityOption>((item) => ({
        label: item.name || item.id,
        value: item.id,
        hint: item.sourceScope === 'organization' ? text('组织', 'Organization') : text('我的', 'Mine'),
      }))
      degraded.skill = false
    } catch {
      if (!isCurrent()) return
      options.skills = []
      degraded.skill = true
    }
  }

  async function loadOntologies(isCurrent: () => boolean): Promise<void> {
    try {
      const scope = await fetchMyOntologyGrants()
      if (!isCurrent()) return
      const visible = (scope.ontologies || []).filter((item) => item.visible)
      options.ontologies = visible.map<CapabilityOption>((item) => ({
        label: item.ontologyId,
        value: item.ontologyId,
      }))
      degraded.ontology = false
    } catch {
      if (!isCurrent()) return
      options.ontologies = []
      degraded.ontology = true
    }
  }

  async function loadMemoryScopes(catalog: CapabilityCatalog | null, isCurrent: () => boolean): Promise<void> {
    if (!catalog) {
      // 不知道哪些档位可用时不能让用户选（服务端只看令牌，猜错就是越权）。
      degraded.memory = true
      options.memoryScopes = []
      return
    }
    if (!isCurrent()) return
    const allowed = new Set((catalog.memoryScopes || []).map((item) => String(item)))
    options.memoryScopes = MEMORY_SCOPES.map<CapabilityOption>((scope) => {
      // personal 恒可用（FR-015）；project / department 只认 catalog 里出现的档位。
      const enabled = scope === 'personal' || allowed.has(scope)
      return {
        label:
          scope === 'personal'
            ? text('我的记忆', 'Personal')
            : scope === 'project'
              ? text('项目记忆', 'Project')
              : text('部门记忆', 'Department'),
        value: scope,
        disabled: !enabled,
        hint: enabled ? undefined : scope === 'project' ? text('无可用项目', 'No project') : text('无可用部门', 'No department'),
      }
    })
    degraded.memory = false
  }

  // eslint-disable-next-line complexity -- existing complexity debt, scheduled for refactor
  async function runHydrate(sessionId: string, ctx: ComposerCapabilityContext): Promise<void> {
    const epoch = ++hydrateEpoch
    const isCurrent = isCurrentHydrate(epoch)
    loading.value = true
    try {
      const [baselineSnapshot, preferencesSnapshot] = await Promise.all([
        sessionId ? fetchSessionCapabilityBaseline(sessionId).catch(() => null) : Promise.resolve(null),
        fetchCapabilityPreferences().catch(() => null),
      ])
      if (!isCurrent()) return
      const catalog = baselineSnapshot?.catalog ?? preferencesSnapshot?.catalog ?? null
      runtimeMode.value = String(
        preferencesSnapshot?.runtimeMode || catalog?.runtimeMode || '',
      )
      const resolvedContext: ComposerCapabilityContext = {
        userId: ctx.userId ?? initialContext.userId,
        tenantId: ctx.tenantId ?? initialContext.tenantId,
      }
      await Promise.all([
        loadPlugins(catalog, isCurrent),
        loadKnowledgeBases(isCurrent),
        loadSkills(resolvedContext, isCurrent),
        loadOntologies(isCurrent),
        loadMemoryScopes(catalog, isCurrent),
      ])
      if (!isCurrent()) return
      // 预填：会话基线优先；新建会话（尚无 sessionId）按「我的默认」。
      // 基线读失败 → 静默不预填，但不置 degraded（plan Key Decision 6）。
      const prefill = baselineSnapshot?.preferences
        ?? (sessionId ? null : preferencesSnapshot?.preferences ?? null)
      if (prefill) prefillFromPreferences(prefill)
      loadedSessionId.value = sessionId
      hydrated.value = true
    } finally {
      if (isCurrent()) loading.value = false
    }
  }

  /**
   * 拉候选目录 + 按会话基线预填。同一 sessionId 只跑一次；force 时强制重拉。
   * `ctx` 用于技能目录（userId/tenantId），也可在工厂参数里给默认值。
   */
  async function hydrate(
    sessionId: string,
    ctx: ComposerCapabilityContext = {},
    force = false,
  ): Promise<void> {
    const key = String(sessionId || '').trim()
    if (!force && hydrated.value && key === loadedSessionId.value) return
    if (!force && inflight) {
      // 同一会话的并发调用复用同一次加载；切会话直接让旧在途 hydrate 失效。
      if (inflight.key === key) return inflight.promise
    }
    const promise = runHydrate(key, ctx).finally(() => {
      if (inflight?.promise === promise) inflight = null
    })
    inflight = { key, promise }
    return promise
  }

  /** 登录态 / 租户切换：全部清空，避免把上一个身份的选择带进新一轮。 */
  function reset(): void {
    openPanel.value = ''
    copySelection(emptySelection(), selection)
    copySelection(emptySelection(), baseline)
    options.plugins = []
    options.knowledgeBases = []
    options.skills = []
    options.ontologies = []
    options.memoryScopes = []
    PANEL_NAMES.forEach((name) => {
      degraded[name] = false
    })
    runtimeMode.value = ''
    loadedSessionId.value = ''
    hydrated.value = false
    hydrateEpoch += 1
    inflight = null
    loading.value = false
  }

  /** 本轮发送后回落会话基线：上一轮的临时改选不延续到下一轮（FR-002）。 */
  function restoreBaseline(): void {
    copySelection(baseline, selection)
  }

  /**
   * 本轮请求增量。只带「用户改过且与基线不同」的键：
   * * 插件空集合 / 本体 all / 记忆 '' / 空库 / 空技能 → 不带该键（FR-002 / FR-005 / FR-015）；
   * * 与基线一致 → 不带该键，服务端回落基线，效果等价（FR-014 零回归）。
   */
  function toPayload(): ComposerCapabilityPayload {
    const payload: ComposerCapabilityPayload = { knowledgeQaEnabled: selection.knowledgeQaEnabled }
    if (selection.pluginIds.length > 0 && !sameList(selection.pluginIds, baseline.pluginIds)) {
      payload.selectedPluginIds = [...selection.pluginIds]
    }
    const selectedBaseIds = selection.knowledgeBaseIds.filter((id) => !id.startsWith(ORGANIZATION_DOC_PREFIX))
    const selectedDocumentIds = selection.knowledgeBaseIds
      .filter((id) => id.startsWith(ORGANIZATION_DOC_PREFIX))
      .map((id) => id.slice(ORGANIZATION_DOC_PREFIX.length))
      .filter(Boolean)
    if (selectedDocumentIds.length > 0 || !sameList(selectedBaseIds, baseline.knowledgeBaseIds)) {
      payload.knowledgeBaseIds = [...selectedBaseIds]
    }
    if (selectedDocumentIds.length > 0) {
      payload.knowledgeDocumentIds = selectedDocumentIds
    }
    if (selection.skillId && selection.skillId !== baseline.skillId) {
      payload.selectedSkillId = selection.skillId
    }
    // 本体「全部」= 不携带过滤（Q3）；「指定」但清空同样视为全部（FR-005）。
    if (
      selection.ontologyScope === 'selected'
      && selection.ontologyIds.length > 0
      && !(baseline.ontologyScope === 'selected' && sameList(selection.ontologyIds, baseline.ontologyIds))
    ) {
      payload.ontology = { scope: 'selected', ids: [...selection.ontologyIds] }
    }
    if (selection.memoryScope && selection.memoryScope !== baseline.memoryScope) {
      payload.memoryScope = selection.memoryScope
    }
    return payload
  }

  return {
    openPanel,
    togglePanel,
    closePanel,
    selection,
    options,
    loading,
    degraded,
    notice,
    hydrated,
    applyPatch,
    hydrate,
    reset,
    toPayload,
    restoreBaseline,
  }
}
