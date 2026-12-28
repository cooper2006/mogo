import type { Event, WebContents } from 'electron'

function isSameOrigin(target: string, uiUrl: string): boolean {
  try {
    return new URL(target).origin === new URL(uiUrl).origin
  } catch {
    return false
  }
}

/**
 * Keep the main window on the trusted UI origin. Without this guard a
 * compromised page can navigate the whole window to a remote document that
 * inherits the privileged preload bridge (__ASKAI_ELECTRON__).
 */
export function installMainWindowNavigationGuard(contents: WebContents, uiUrl: string): void {
  const guard = (event: Event, targetUrl: string) => {
    if (!isSameOrigin(targetUrl, uiUrl)) event.preventDefault()
  }
  contents.on('will-navigate', guard)
  contents.on('will-redirect', guard)
}
