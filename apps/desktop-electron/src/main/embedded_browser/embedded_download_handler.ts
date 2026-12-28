import { type BrowserWindow, type Session, type WebContents } from 'electron'
import { mkdirSync, rmSync } from 'node:fs'
import { reserveDownloadPath, sanitizeDownloadFilename } from './download_path'

const installedSessions = new WeakSet<Session>()
const MAX_ACTIVE_DOWNLOADS = 8
const MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024

export function installEmbeddedDownloadHandler(
  browserSession: Session,
  window: BrowserWindow,
  resolveAutoDownloadDir: (contents?: WebContents) => string | null,
): void {
  if (installedSessions.has(browserSession)) return
  installedSessions.add(browserSession)
  let activeDownloads = 0

  const notify = (filename: string, path: string | null, state: string) => {
    if (!window.isDestroyed()) {
      window.webContents.send('desktop:download-state', { filename, path, state })
    }
  }

  browserSession.on('will-download', (_event, item, contents) => {
    const safeName = sanitizeDownloadFilename(
      item.getFilename(),
      item.getContentDisposition?.() || '',
      item.getMimeType?.() || '',
    )
    if (activeDownloads >= MAX_ACTIVE_DOWNLOADS || item.getTotalBytes() > MAX_DOWNLOAD_BYTES) {
      item.cancel()
      notify(safeName, null, 'cancelled')
      return
    }
    const autoDir = resolveAutoDownloadDir(contents)
    let reservedAutoPath: string | null = null
    activeDownloads += 1
    const release = () => { activeDownloads = Math.max(0, activeDownloads - 1) }
    try {
      if (autoDir) {
        mkdirSync(autoDir, { recursive: true })
        reservedAutoPath = reserveDownloadPath(autoDir, safeName)
        item.setSavePath(reservedAutoPath)
      }
    } catch (error) {
      console.error('[desktop] failed to prepare embedded browser download', error)
      item.cancel()
      release()
      notify(safeName, null, 'cancelled')
      return
    }
    // When autoDir is null (manual browsing outside a bound native session),
    // omitting item.setSavePath lets Electron present its built-in non-blocking
    // save dialog without freezing the main process or active CDP sessions.
    item.on('updated', (_updateEvent, state) => {
      if (state === 'interrupted' || item.getTotalBytes() > MAX_DOWNLOAD_BYTES) item.cancel()
    })
    item.once('done', (_doneEvent, state) => {
      release()
      if (reservedAutoPath && state !== 'completed') {
        try { rmSync(reservedAutoPath, { force: true }) }
        catch (error) { console.error('[desktop] failed to remove cancelled download', error) }
      }
      notify(safeName, reservedAutoPath ?? item.getSavePath(), state)
    })
  })
}
