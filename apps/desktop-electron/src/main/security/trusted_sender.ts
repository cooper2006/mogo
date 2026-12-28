import type { BrowserWindow, IpcMainEvent, IpcMainInvokeEvent } from 'electron'

type TrustedIpcEvent = IpcMainEvent | IpcMainInvokeEvent

/**
 * Privileged desktop IPC is only accepted from the main window's main frame
 * while that frame displays the trusted UI origin. Anything else (embedded
 * browser panes, iframes, navigated-away pages) must not reach handlers that
 * can write settings, start runtimes or open dialogs.
 */
export function isTrustedSender(event: TrustedIpcEvent, window: BrowserWindow, uiUrl: string): boolean {
  if (event.sender !== window.webContents) return false
  const frame = event.senderFrame
  if (!frame || frame !== window.webContents.mainFrame) return false
  try {
    return new URL(frame.url).origin === new URL(uiUrl).origin
  } catch {
    return false
  }
}

export function assertTrustedSender(event: TrustedIpcEvent, window: BrowserWindow, uiUrl: string): void {
  if (!isTrustedSender(event, window, uiUrl)) throw new Error('Untrusted desktop IPC caller')
}

export type TrustedHandle = (
  channel: string,
  listener: (event: IpcMainInvokeEvent, ...args: any[]) => unknown,
) => void

/** Wrap an ipcMain.handle registrar so every channel enforces assertTrustedSender. */
export function trustedHandle(
  ipcMain: { handle: (channel: string, listener: (event: IpcMainInvokeEvent, ...args: any[]) => unknown) => void },
  window: BrowserWindow,
  uiUrl: string,
): TrustedHandle {
  return (channel, listener) => {
    ipcMain.handle(channel, (event, ...args) => {
      assertTrustedSender(event, window, uiUrl)
      return listener(event, ...args)
    })
  }
}
