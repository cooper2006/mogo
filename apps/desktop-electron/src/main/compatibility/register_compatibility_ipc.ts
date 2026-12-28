import { ipcMain, type BrowserWindow } from 'electron'
import type { DesktopCompatibilityService } from './desktop_compatibility_service'
import { trustedHandle } from '../security/trusted_sender'

export function registerCompatibilityIpc(window: BrowserWindow, compatibility: DesktopCompatibilityService, uiUrl: string): () => void {
  const handle = trustedHandle(ipcMain, window, uiUrl)
  handle('desktop:compatibility-state', () => compatibility.state())
  handle('desktop:compatibility-check', () => compatibility.refresh())
  return compatibility.onState(state => {
    if (!window.isDestroyed()) window.webContents.send('desktop:compatibility-state', state)
  })
}
