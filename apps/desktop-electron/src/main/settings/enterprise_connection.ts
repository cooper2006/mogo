import type { EnterpriseConnectionResult } from '../../shared/contracts'
import { enterpriseEndpoints } from '../../shared/server_address'
import type { SettingsStore } from './store'
import { publicSettings } from './public_settings'

interface SetupStatus {
  completed?: boolean
  orgName?: string
  mainId?: string
  tenantId?: string
  ready?: boolean
}

export async function connectEnterpriseServer(
  address: string,
  settings: SettingsStore,
  fetcher: typeof fetch = fetch,
): Promise<EnterpriseConnectionResult> {
  const endpoints = enterpriseEndpoints(address)
  let response: Response
  try {
    response = await fetcher(endpoints.setup_status_url, {
      headers: { accept: 'application/json' },
      signal: AbortSignal.timeout(12_000),
    })
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error)
    throw new Error(`Unable to connect to this 墨攻 service: ${reason}`)
  }
  if (!response.ok) throw new Error(`墨攻 service validation failed (HTTP ${response.status})`)

  let status: SetupStatus
  try {
    status = await response.json() as SetupStatus
  } catch {
    throw new Error('This address did not return a valid 墨攻 service response')
  }
  if (!status.completed) {
    throw new Error('This 墨攻 deployment has not completed administrator setup')
  }

  const tenantId = String(status.tenantId || status.mainId || '')
  const current = settings.get()
  const saved = await settings.update({
    ...current,
    service_url: endpoints.service_url,
    service_main_id: tenantId,
    backend_url: endpoints.backend_url,
    agent_ws_url: endpoints.agent_ws_url,
    server_configured: true,
    user_id: '',
    auth_token: '',
  })
  return {
    settings: publicSettings(saved),
    org_name: String(status.orgName || ''),
    main_id: tenantId,
    tenant_id: tenantId,
    services_ready: status.ready !== false,
  }
}