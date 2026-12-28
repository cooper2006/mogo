import { ipcMain, type BrowserWindow, type IpcMainInvokeEvent } from 'electron'
import type { DshRuntimeLauncher } from '../dsh/runtime_launcher'
import type { EmbeddedBrowserHost } from '../embedded_browser/embedded_browser_host'
import type { SettingsStore } from '../settings/store'
import { assertTrustedSender } from '../security/trusted_sender'
import {
  LEGACY_BRIDGE_CHANNELS as CH,
  type LegacyAgentStatus,
  type LegacyBrowserBounds,
  type LegacyBrowserOwner,
  type LegacyBrowserPurpose,
  type LegacyEmbeddedBrowserState,
} from '../../shared/legacy_bridge'

/**
 * Compatibility bridge for the mogo user-web build, which still drives the
 * desktop shell through the legacy `agent` and `browser` namespaces.
 *
 * `agent` maps onto the local DSH runtime lifecycle; `browser` maps the old
 * surface-oriented embedded browser API onto the per-session
 * EmbeddedBrowserHost. Nothing here is used by the desktop-native renderer.
 */
export function registerLegacyBridge(
  window: BrowserWindow,
  uiUrl: string,
  settings: SettingsStore,
  embeddedBrowser: EmbeddedBrowserHost,
  dshRuntime: DshRuntimeLauncher,
): () => void {
  let activeSessionId = ''
  let purpose: LegacyBrowserPurpose = 'automation'
  let owner: LegacyBrowserOwner = 'agent'
  const surfaces = new Map<string, string>()

  const resolveSession = (sessionId?: string): string =>
    (sessionId || activeSessionId || '').trim()

  const resolveSurface = (surfaceId: string): string =>
    surfaces.get(surfaceId) || activeSessionId

  const legacyState = (): LegacyEmbeddedBrowserState => {
    const state = embeddedBrowser.getState(activeSessionId || undefined)
    return {
      session_id: state.sessionId,
      active: state.open,
      visible: state.visible,
      purpose,
      owner,
      url: state.url,
      title: state.title,
      loading: state.loading,
      canGoBack: state.canGoBack,
      canGoForward: state.canGoForward,
      controllable: state.open,
      active_tab_id: state.activeTabId ?? '',
      tabs: state.tabs.map((tab) => ({
        id: tab.id,
        url: tab.url,
        title: tab.title,
        loading: tab.loading,
      })),
    }
  }

  const broadcast = (): void => {
    if (window.isDestroyed()) return
    window.webContents.send(CH.browserStateEvent, legacyState())
  }

  const requestLayout = (): void => {
    if (window.isDestroyed()) return
    window.webContents.send(CH.browserLayoutRequestEvent)
  }

  const assertSender = (event: IpcMainInvokeEvent): void => {
    assertTrustedSender(event, window, uiUrl)
  }

  const agentStatus = (): LegacyAgentStatus => {
    const current = settings.get()
    return {
      running: dshRuntime.status().phase === 'ready',
      ws_url: current.agent_ws_url || '',
      user_id: current.user_id || '',
      local_control_url: '',
      local_control_token: '',
    }
  }

  const offBrowserState = embeddedBrowser.onStateChanged(() => broadcast())

  ipcMain.handle(CH.agentStatus, (event) => {
    assertSender(event)
    return agentStatus()
  })
  ipcMain.handle(CH.agentStart, async (event) => {
    assertSender(event)
    await dshRuntime.start()
    return agentStatus()
  })
  ipcMain.handle(CH.agentStop, async (event) => {
    assertSender(event)
    await dshRuntime.stop()
    return agentStatus()
  })
  ipcMain.handle(CH.agentRestart, async (event) => {
    assertSender(event)
    await dshRuntime.restart()
    return agentStatus()
  })

  ipcMain.handle(CH.browserState, (event) => {
    assertSender(event)
    return legacyState()
  })
  ipcMain.handle(CH.browserCapturePreview, (event) => {
    assertSender(event)
    return null
  })
  ipcMain.handle(CH.browserSelectSession, (event, sessionId?: string) => {
    assertSender(event)
    activeSessionId = resolveSession(sessionId)
    embeddedBrowser.focusSession(activeSessionId)
    broadcast()
  })
  ipcMain.handle(CH.browserActivateSession, async (event, sessionId?: string) => {
    assertSender(event)
    activeSessionId = resolveSession(sessionId)
    embeddedBrowser.focusSession(activeSessionId)
    if (!embeddedBrowser.getState(activeSessionId || undefined).open) {
      await embeddedBrowser.openPane(activeSessionId)
    }
    broadcast()
    requestLayout()
  })
  ipcMain.handle(
    CH.browserAttachSurface,
    (event, surfaceId: string, sessionId?: string) => {
      assertSender(event)
      const resolved = resolveSession(sessionId)
      surfaces.set(surfaceId, resolved)
      activeSessionId = resolved
      embeddedBrowser.focusSession(resolved)
      broadcast()
    },
  )
  ipcMain.handle(CH.browserShowSurface, async (event, surfaceId: string) => {
    assertSender(event)
    const resolved = resolveSurface(surfaceId)
    activeSessionId = resolved
    await embeddedBrowser.openPane(resolved)
    embeddedBrowser.focusSession(resolved)
    broadcast()
    requestLayout()
  })
  ipcMain.handle(CH.browserHideSurface, (event, surfaceId: string) => {
    assertSender(event)
    embeddedBrowser.closePane(resolveSurface(surfaceId))
    broadcast()
    requestLayout()
  })
  ipcMain.handle(
    CH.browserSetSurfaceBounds,
    (event, surfaceId: string, bounds: LegacyBrowserBounds) => {
      assertSender(event)
      embeddedBrowser.setBounds(resolveSurface(surfaceId), bounds)
      broadcast()
    },
  )
  ipcMain.handle(CH.browserShow, async (event) => {
    assertSender(event)
    await embeddedBrowser.openPane(activeSessionId)
    broadcast()
    requestLayout()
  })
  ipcMain.handle(CH.browserHide, (event) => {
    assertSender(event)
    embeddedBrowser.closePane(activeSessionId)
    broadcast()
    requestLayout()
  })
  ipcMain.handle(CH.browserSetBounds, (event, bounds: LegacyBrowserBounds) => {
    assertSender(event)
    embeddedBrowser.setBounds(activeSessionId, bounds)
    broadcast()
  })
  ipcMain.handle(
    CH.browserOpen,
    async (event, url: string, nextPurpose?: LegacyBrowserPurpose) => {
      assertSender(event)
      if (nextPurpose === 'automation' || nextPurpose === 'internal' || nextPurpose === 'preview') {
        purpose = nextPurpose
      }
      await embeddedBrowser.openPane(activeSessionId, url)
      broadcast()
      requestLayout()
    },
  )
  ipcMain.handle(CH.browserHistory, (event, direction: 'back' | 'forward') => {
    assertSender(event)
    if (direction === 'forward') embeddedBrowser.goForward(activeSessionId)
    else embeddedBrowser.goBack(activeSessionId)
    broadcast()
  })
  ipcMain.handle(CH.browserReload, (event) => {
    assertSender(event)
    embeddedBrowser.reload(activeSessionId)
    broadcast()
  })
  ipcMain.handle(CH.browserNewTab, async (event, url?: string) => {
    assertSender(event)
    await embeddedBrowser.newTab(activeSessionId, url)
    broadcast()
  })
  ipcMain.handle(CH.browserSelectTab, (event, tabId: string) => {
    assertSender(event)
    embeddedBrowser.selectTab(activeSessionId, tabId)
    broadcast()
  })
  ipcMain.handle(CH.browserCloseTab, (event, tabId: string) => {
    assertSender(event)
    embeddedBrowser.closeTab(activeSessionId, tabId)
    broadcast()
  })
  ipcMain.handle(CH.browserSetOwner, (event, nextOwner: LegacyBrowserOwner) => {
    assertSender(event)
    owner = nextOwner === 'human' ? 'human' : 'agent'
    broadcast()
  })

  return () => {
    offBrowserState()
    for (const channel of Object.values(CH)) {
      if (channel === CH.browserStateEvent || channel === CH.browserLayoutRequestEvent) continue
      ipcMain.removeHandler(channel)
    }
  }
}
