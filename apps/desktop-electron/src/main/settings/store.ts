import { app, safeStorage } from 'electron'
import { randomBytes } from 'node:crypto'
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import type { Settings } from '../../shared/contracts'
import { agentWebSocketUrl } from '../../shared/server_address'

const defaults: Settings = {
  service_url: '',
  server_configured: false,
  backend_url: '',
  agent_ws_url: '',
  user_id: '',
  auth_token: '',
  auto_start_agent: true,
  language: 'zh',
  timezone: '',
}

type StoredSettings = Partial<Omit<Settings, 'auth_token'>> & {
  auth_token?: string
  auth_token_enc?: string
}

export class SettingsStore {
  private cached: Settings | null = null
  private writeQueue: Promise<void> = Promise.resolve()

  get(): Settings {
    if (!this.cached) throw new Error('Settings store has not been loaded')
    return { ...this.cached }
  }

  async load(): Promise<Settings> {
    let parsed: StoredSettings = {}
    try {
      parsed = JSON.parse(await readFile(this.path(), 'utf8')) as StoredSettings
    } catch (error) {
      const code = (error as NodeJS.ErrnoException).code
      if (code !== 'ENOENT') {
        console.warn('Failed to read desktop settings; falling back to defaults', error)
      }
      this.cached = { ...defaults }
      return this.get()
    }
    // Existing desktop installations only stored backend_url. Treat an
    // explicitly persisted legacy address as configured without rewriting it.
    const { auth_token: legacyToken, auth_token_enc: encryptedToken, ...rest } = parsed
    let authToken = ''
    if (encryptedToken && safeStorage.isEncryptionAvailable()) {
      try {
        authToken = safeStorage.decryptString(Buffer.from(encryptedToken, 'base64'))
      } catch (error) {
        console.warn('Failed to decrypt desktop auth token', error)
      }
    } else if (legacyToken) {
      authToken = legacyToken
    }
    this.cached = {
      ...defaults,
      ...rest,
      auth_token: authToken,
      server_configured: parsed.server_configured ?? Boolean(parsed.backend_url?.trim()),
    }
    if (legacyToken !== undefined || (encryptedToken && !safeStorage.isEncryptionAvailable())) {
      await this.persist(this.cached)
    }
    return this.get()
  }

  async update(next: Settings): Promise<Settings> {
    const snapshot = { ...defaults, ...next }
    this.cached = snapshot
    await this.persist(snapshot)
    return this.get()
  }

  resolveAgentWs(): string {
    const settings = this.get()
    if (settings.backend_url.trim()) return agentWebSocketUrl(settings.backend_url)
    return settings.agent_ws_url.trim()
  }

  private async persist(settings: Settings): Promise<void> {
    const run = async () => {
      const target = this.path()
      const directory = dirname(target)
      await mkdir(directory, { recursive: true })
      const { auth_token, ...rest } = settings
      const stored: StoredSettings = { ...rest }
      if (auth_token && safeStorage.isEncryptionAvailable()) {
        stored.auth_token_enc = safeStorage.encryptString(auth_token).toString('base64')
      } else if (auth_token) {
        // Encryption backend unavailable on this host; preserve auth session.
        stored.auth_token = auth_token
      }
      const temporary = join(directory, `.settings-${randomBytes(6).toString('hex')}.tmp`)
      await writeFile(temporary, JSON.stringify(stored, null, 2), { mode: 0o600 })
      await rename(temporary, target)
    }
    const next = this.writeQueue.then(run, run)
    this.writeQueue = next.catch(() => undefined)
    await next
  }

  private path(): string {
    return join(app.getPath('userData'), 'settings.json')
  }
}
