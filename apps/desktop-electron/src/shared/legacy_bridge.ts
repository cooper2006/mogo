/**
 * Legacy desktop bridge contracts.
 *
 * The mogo user-web build still talks to the desktop shell through the
 * `agent` and `browser` namespaces of `window.__ASKAI_ELECTRON__`.
 * The desktop shell itself now exposes `dshRuntime` and `embeddedBrowser`.
 * This module keeps the old shape so the current mogo UI works unchanged.
 */
export type LegacyBrowserPurpose = 'automation' | 'internal' | 'preview'
export type LegacyBrowserOwner = 'agent' | 'human'

export interface LegacyBrowserBounds {
  x: number
  y: number
  width: number
  height: number
}

export interface LegacyBrowserTabState {
  id: string
  url: string
  title: string
  loading: boolean
}

export interface LegacyEmbeddedBrowserState {
  session_id: string
  active: boolean
  visible: boolean
  purpose: LegacyBrowserPurpose
  owner: LegacyBrowserOwner
  url: string
  title: string
  loading: boolean
  canGoBack: boolean
  canGoForward: boolean
  controllable: boolean
  active_tab_id: string
  tabs: LegacyBrowserTabState[]
}

export interface LegacyAgentStatus {
  running: boolean
  ws_url: string
  user_id: string
  local_control_url: string
  local_control_token: string
}

export const LEGACY_BRIDGE_CHANNELS = {
  agentStatus: 'desktop:legacy-agent-status',
  agentStart: 'desktop:legacy-agent-start',
  agentStop: 'desktop:legacy-agent-stop',
  agentRestart: 'desktop:legacy-agent-restart',
  browserState: 'desktop:legacy-browser-state-request',
  browserCapturePreview: 'desktop:legacy-browser-capture-preview',
  browserSelectSession: 'desktop:legacy-browser-select-session',
  browserActivateSession: 'desktop:legacy-browser-activate-session',
  browserAttachSurface: 'desktop:legacy-browser-attach-surface',
  browserShowSurface: 'desktop:legacy-browser-show-surface',
  browserHideSurface: 'desktop:legacy-browser-hide-surface',
  browserSetSurfaceBounds: 'desktop:legacy-browser-set-surface-bounds',
  browserShow: 'desktop:legacy-browser-show',
  browserHide: 'desktop:legacy-browser-hide',
  browserSetBounds: 'desktop:legacy-browser-set-bounds',
  browserOpen: 'desktop:legacy-browser-open',
  browserHistory: 'desktop:legacy-browser-history',
  browserReload: 'desktop:legacy-browser-reload',
  browserNewTab: 'desktop:legacy-browser-new-tab',
  browserSelectTab: 'desktop:legacy-browser-select-tab',
  browserCloseTab: 'desktop:legacy-browser-close-tab',
  browserSetOwner: 'desktop:legacy-browser-set-owner',
  browserStateEvent: 'desktop:legacy-browser-state',
  browserLayoutRequestEvent: 'desktop:legacy-browser-layout-request',
} as const
