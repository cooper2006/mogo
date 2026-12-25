import { basename } from 'node:path'
import { SessionId } from '@deepseek-ai/dsh-session'

function requiredId(value, label) {
  const text = String(value ?? '').trim()
  if (!text || text.length > 256) throw new TypeError(`${label} is required`)
  return text
}

// DSH 0.4：Workspace 记录不再自带目录与 status()，目录由默认环境
// （environments.mainDirectory）给出，可用性由 environments.unavailable 探测。
async function projection(registry, workspace) {
  const environment = registry.environments.require(workspace.defaultEnvironmentId)
  const unavailable = await registry.environments.unavailable(environment.resources)
  return {
    workspaceId: String(workspace.id),
    title: workspace.title,
    path: registry.environments.mainDirectory(workspace.defaultEnvironmentId),
    status: unavailable.length === 0 ? 'ok' : 'missing-dir',
    sessionIds: [...workspace.sessionIds].map(String),
    createdAt: workspace.createdAt,
    updatedAt: workspace.updatedAt,
  }
}

/** Thin ASKAI adapter over DSH's authoritative Workspace Registry. */
export class DshWorkspaceService {
  constructor(registry) {
    if (registry === undefined) throw new Error('DSH Workspace Registry is unavailable')
    this.registry = registry
  }

  async list() {
    return await Promise.all(this.registry.list().map(workspace => projection(this.registry, workspace)))
  }

  // DSH 0.4 的 Workspace 实体不再带 path getter；目录的唯一权威来源是
  // defaultEnvironmentId 指向的 environment 主目录。
  directory(workspace) {
    return this.registry.environments.mainDirectory(workspace.defaultEnvironmentId)
  }

  async create({ path, title }) {
    const requestedPath = String(path ?? '').trim()
    if (!requestedPath) throw new TypeError('workspace path is required')
    const workspace = await this.registry.create(requestedPath, String(title ?? '').trim() || basename(requestedPath))
    return await projection(this.registry, workspace)
  }

  async get(workspaceId, { requireAvailable = false } = {}) {
    const workspace = this.registry.get(requiredId(workspaceId, 'workspaceId'))
    if (workspace === undefined) throw new Error(`workspace not found: ${workspaceId}`)
    const result = await projection(this.registry, workspace)
    if (requireAvailable && result.status !== 'ok') throw new Error(`workspace directory is unavailable: ${workspaceId}`)
    return { workspace, result }
  }

  async rename(workspaceId, title) {
    const value = String(title ?? '').trim()
    if (!value || value.length > 200) throw new TypeError('workspace title is required')
    const { workspace } = await this.get(workspaceId)
    await workspace.setTitle(value)
    return (await this.get(workspaceId)).result
  }

  async delete(workspaceId) {
    return { deleted: await this.registry.delete(requiredId(workspaceId, 'workspaceId')) }
  }

  async attachSession(workspaceId, sessionId) {
    const { workspace } = await this.get(workspaceId, { requireAvailable: true })
    await workspace.attachSession(SessionId(requiredId(sessionId, 'sessionId')))
    return (await this.get(workspaceId)).result
  }

  async resolveSessionWorkspace(session) {
    const cwd = session?.header?.cwd
    if (typeof cwd !== 'string' || !cwd) return undefined
    try {
      return await this.registry.resolveByPath(cwd)
    } catch {
      // 目录已被移除时 realpath 抛错；按“未归属任何工作区”处理。
      return undefined
    }
  }
}
