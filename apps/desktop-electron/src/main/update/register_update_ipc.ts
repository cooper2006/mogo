import type { BrowserWindow } from 'electron'
import { ipcMain } from 'electron'
import type { DesktopUpdateService } from './update_service'
import { trustedHandle } from '../security/trusted_sender'

export function registerDesktopUpdateIpc(window: BrowserWindow, updates: DesktopUpdateService, uiUrl: string): () => void {
  const handle = trustedHandle(ipcMain, window, uiUrl)
  handle('desktop:update-state', () => updates.state())
  handle('desktop:update-check', () => updates.check())
  handle('desktop:update-download', () => updates.download())
  handle('desktop:update-install', () => updates.install())

  return updates.onState(state => {
    if (!window.isDestroyed()) window.webContents.send('desktop:update-state', state)
  })
}
