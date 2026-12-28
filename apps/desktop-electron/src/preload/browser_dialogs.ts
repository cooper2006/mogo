import { contextBridge, ipcRenderer, webFrameMain } from 'electron'
import { installBrowserDialogBehavior } from './browser_dialog_behavior'

// preloads run once per document; a module-level guard would skip subframes sharing this module instance.
let preloadInstalled = false

function frameIsSandboxed(): boolean {
  try {
    const frame = webFrameMain as unknown as { isSandboxed?: () => boolean; sandboxed?: () => boolean } | undefined
    if (typeof frame?.isSandboxed === 'function') return frame.isSandboxed()
    if (typeof frame?.sandboxed === 'function') return frame.sandboxed()
  } catch {
    // Fall through to the permissive default; the dialog IPC handler still validates senderFrame.
  }
  return false
}

if (!preloadInstalled) {
  preloadInstalled = true
  // The main world receives only narrow dialog/print sync bridges, never Electron APIs.
  try {
    contextBridge.exposeInMainWorld('__MOGO_DIALOG_REQUEST__', (type: string, message: string, value: string) =>
      ipcRenderer.sendSync('mogo:browser-dialog', { type, message, defaultValue: value }),
    )
    contextBridge.exposeInMainWorld('__MOGO_PRINT_REQUEST__', () =>
      ipcRenderer.sendSync('mogo:browser-print', {}),
    )
  } catch {
    // Ignore duplicate contextBridge exposure if another preload already bound this frame.
  }
  if (frameIsSandboxed()) {
    try {
      contextBridge.exposeInMainWorld('__MOGO_FRAME_SANDBOXED__', true)
    } catch {
      // Ignore duplicate contextBridge exposure if another preload already bound this frame.
    }
  }
  contextBridge.executeInMainWorld({ func: installBrowserDialogBehavior })
}