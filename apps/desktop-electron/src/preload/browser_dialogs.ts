import { contextBridge, ipcRenderer } from 'electron'
import { installBrowserDialogBehavior } from './browser_dialog_behavior'

let preloadInstalled = false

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
  contextBridge.executeInMainWorld({ func: installBrowserDialogBehavior })
}
