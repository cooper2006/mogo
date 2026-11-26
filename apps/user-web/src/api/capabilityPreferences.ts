// apps/user-web/src/api/capabilityPreferences.ts
// 066 — 会话能力偏好（specs/066-session-capability-preferences）
//
// 后端契约（services/chat-api/app/api/endpoints/capability_preferences.py）：
//   GET  /api/v1/me/capability-preferences   → 偏好 + 能力目录 + 失效标记 + 运行模式
//   PUT  /api/v1/me/capability-preferences   → 整文档写入（带 version 乐观锁，冲突 409）
// 会话基线（capability_baseline.py）：本会话层的读/写/撤回/对齐偏好/提升为默认。

import { createApiClient } from './client'

const api = createApiClient({ baseURL: '/askai-api', timeout: 30000 })
const preferencesPath = '/api/v1/me/capability-preferences'
const baselinePath = (sessionId: string) =>
  `/api/v1/sessions/${encodeURIComponent(sessionId)}/capability-baseline`

const dataOf = <T>(res: { data?: any }): T => res.data?.data ?? res.data

/** 插件加载模式：常驻（eager）/ 按需（deferred，仅 on_demand 运行模式可用）。 */
export type PluginLoadMode = 'eager' | 'deferred'
/** 本体作用域：全部可见 / 仅选定子集。 */
export type OntologyScope = 'all' | 'selected'
/** 运行模式：on_demand 才支持 deferred 与插件常驻收敛。 */
export type CapabilityRuntimeMode = 'on_demand' | 'off' | 'forced' | string

export interface CapabilityPreferences {
  model: { modelInstanceId: string | null }
  knowledge: { baseIds: string[]; qaEnabled: boolean | null }
  employee: { employeeId: string | null }
  skills: { enabled: string[] }
  plugins: { enabled: string[]; modes: Record<string, PluginLoadMode> }
  memory: { scopes: string[]; autoSediment: boolean }
  tools: { disabled: string[] }
  ontology: { scope: OntologyScope; ids: string[] }
}

export interface CapabilityCatalog {
  plugins: string[]
  ontologies: string[]
  memoryScopes: string[]
  skills?: string[]
  models?: string[]
  employees?: string[]
  knowledgeBases?: string[]
  tools?: string[]
  runtimeMode?: CapabilityRuntimeMode
}

/** 每段的选择项失效标记（记录保留、只是不生效，FR-028）。 */
export interface CapabilityInvalidMarkers {
  plugins: string[]
  ontologies: string[]
  memoryScopes: string[]
  skills?: string[]
}

export interface CapabilityPreferencesSnapshot {
  version: number
  preferences: CapabilityPreferences
  catalog: CapabilityCatalog
  invalid: CapabilityInvalidMarkers
  runtimeMode: CapabilityRuntimeMode
  updatedAt?: string | null
}

export interface CapabilityBaselineSnapshot {
  sessionId: string
  /** false = 该会话还没有基线（读取时会按偏好预填，但不落盘）。 */
  exists: boolean
  preferences: CapabilityPreferences
  /** 基线物化时对应的偏好版本。 */
  sourceVersion: number
  preferenceVersion: number
  /** true = “我的默认”已前进，基线仍是旧快照，界面提示可对齐。 */
  preferenceUpdated: boolean
  updatedAt: string
  canRollback: boolean
  invalid: CapabilityInvalidMarkers
  catalog: CapabilityCatalog
}

/** 每段的选择项失效标记（记录保留、只是不生效，FR-028）。 */
export interface CapabilityInvalidMarkers {
  plugins: string[]
  ontologies: string[]
  memoryScopes: string[]
  skills?: string[]
  models?: string[]
  employees?: string[]
  knowledgeBases?: string[]
}

export async function fetchCapabilityPreferences(): Promise<CapabilityPreferencesSnapshot> {
  return dataOf<CapabilityPreferencesSnapshot>(await api.get(preferencesPath))
}

/** 整文档写入；`version` 为读取到的版本，冲突时抛 409（响应含 currentVersion）。 */
export async function saveCapabilityPreferences(
  version: number,
  preferences: CapabilityPreferences,
): Promise<CapabilityPreferencesSnapshot> {
  return dataOf<CapabilityPreferencesSnapshot>(
    await api.put(preferencesPath, { version, preferences }),
  )
}

export async function fetchSessionCapabilityBaseline(
  sessionId: string,
): Promise<CapabilityBaselineSnapshot> {
  return dataOf<CapabilityBaselineSnapshot>(await api.get(baselinePath(sessionId)))
}

/** “本会话”层写入：只影响该会话后续轮次，不动“我的默认”。 */
export async function saveSessionCapabilityBaseline(
  sessionId: string,
  preferences: CapabilityPreferences,
): Promise<CapabilityBaselineSnapshot> {
  return dataOf<CapabilityBaselineSnapshot>(
    await api.put(baselinePath(sessionId), { preferences }),
  )
}

export async function rollbackSessionCapabilityBaseline(
  sessionId: string,
): Promise<CapabilityBaselineSnapshot> {
  return dataOf<CapabilityBaselineSnapshot>(await api.post(`${baselinePath(sessionId)}/rollback`))
}

/** “用我的默认覆盖本会话”（显式动作，不隐式回溯，FR-007）。 */
export async function applyPreferencesToSessionBaseline(
  sessionId: string,
): Promise<CapabilityBaselineSnapshot> {
  return dataOf<CapabilityBaselineSnapshot>(
    await api.post(`${baselinePath(sessionId)}/from-preferences`),
  )
}

/** “把本会话设为我的默认”（走偏好写入的同一套校验与版本锁，FR-007）。 */
export async function promoteSessionBaselineToPreferences(
  sessionId: string,
): Promise<CapabilityBaselineSnapshot> {
  return dataOf<CapabilityBaselineSnapshot>(
    await api.post(`${baselinePath(sessionId)}/promote`),
  )
}

/** 空文档：读不到偏好时的安全默认（全 None / 全空，等价“无收窄”）。 */
export function emptyCapabilityPreferences(): CapabilityPreferences {
  return {
    model: { modelInstanceId: null },
    knowledge: { baseIds: [], qaEnabled: null },
    employee: { employeeId: null },
    skills: { enabled: [] },
    plugins: { enabled: [], modes: {} },
    memory: { scopes: [], autoSediment: false },
    tools: { disabled: [] },
    ontology: { scope: 'all', ids: [] },
  }
}

/** 后端 dump 用的是 camelCase；这里做一次防御式合并，缺段时补空默认。 */
export function normalizeCapabilityPreferences(
  raw: Partial<CapabilityPreferences> | null | undefined,
): CapabilityPreferences {
  const base = emptyCapabilityPreferences()
  if (!raw) return base
  return {
    ...base,
    ...raw,
    model: { ...base.model, ...(raw.model || {}) },
    knowledge: { ...base.knowledge, ...(raw.knowledge || {}) },
    employee: { ...base.employee, ...(raw.employee || {}) },
    skills: { ...base.skills, ...(raw.skills || {}) },
    plugins: { ...base.plugins, ...(raw.plugins || {}), modes: { ...(raw.plugins?.modes || {}) } },
    memory: { ...base.memory, ...(raw.memory || {}) },
    tools: { ...base.tools, ...(raw.tools || {}) },
    ontology: { ...base.ontology, ...(raw.ontology || {}) },
  }
}
