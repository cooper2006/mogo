import type { Settings } from '../../shared/contracts'

// The renderer never needs the desktop auth token: only main-process clients
// (binding, catalog, and runtime-host bridges) attach it to backend requests.
// Keeping it out of settings IPC prevents a renderer compromise from stealing
// the credential while leaving the Settings shape unchanged.
export function publicSettings(settings: Settings): Settings {
  return { ...settings, auth_token: '' }
}

export function mergeTrustedSettings(current: Settings, next: Settings): Settings {
  return { ...next, auth_token: current.auth_token }
}
