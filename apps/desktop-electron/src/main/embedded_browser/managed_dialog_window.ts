import { app, BrowserWindow } from 'electron'
import type { ManagedDialogRequest } from './managed_dialog'

const escapeHtml = (value: string) => value.replace(/[&<>"']/g, char =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]!)

export function showManagedDialog(
  request: ManagedDialogRequest,
  reply: (accepted: boolean, text: string) => void,
  origin?: string,
): () => void {
  const zh = app.getLocale().startsWith('zh')
  const copy = zh
    ? { prompt: '\u7f51\u9875\u8f93\u5165', leave: '\u786e\u5b9a\u79bb\u5f00\u6b64\u9875\u9762\uff1f', message: '\u66f4\u6539\u53ef\u80fd\u5c1a\u672a\u4fdd\u5b58\u3002', ok: '\u786e\u5b9a', cancel: '\u53d6\u6d88' }
    : { prompt: 'Website input', leave: 'Leave this page?', message: 'Changes may not be saved.', ok: 'OK', cancel: 'Cancel' }
  const window = new BrowserWindow({ width: 460, height: 260, title: request.type === 'prompt' ? copy.prompt : copy.leave,
    minimizable: false, maximizable: false, alwaysOnTop: true,
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false } })
  let finished = false
  const finish = (accepted: boolean, text = '') => {
    if (finished) return
    finished = true
    reply(accepted, text)
    if (!window.isDestroyed()) window.destroy()
  }
  window.on('closed', () => finish(false))
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (event, raw) => {
    event.preventDefault()
    const url = new URL(raw)
    if (url.origin === 'https://mogo.invalid' && url.pathname === '/dialog-reply') {
      finish(url.searchParams.get('accepted') === 'true', url.searchParams.get('text') || '')
    }
  })
  const title = request.type === 'prompt' ? copy.prompt : copy.leave
  const message = request.type === 'prompt' ? request.message : copy.message
  const originLine = origin && origin !== 'null'
    ? `<p class="origin">${escapeHtml(origin)}</p>`
    : ''
  const input = request.type === 'prompt'
    ? `<input name="text" aria-label="${escapeHtml(copy.prompt)}" value="${escapeHtml(request.defaultValue)}" autofocus>` : ''
  const html = `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action https://mogo.invalid"><title>${escapeHtml(title)}</title><style>body{font:15px system-ui;padding:20px;color:#172033}p{white-space:pre-wrap;max-height:72px;overflow:auto}.origin{font-size:12px;color:#58657a;margin:6px 0 12px;word-break:break-all}input{box-sizing:border-box;width:100%;padding:8px}footer{display:flex;justify-content:flex-end;gap:10px;margin-top:18px}button{padding:7px 18px}</style><p>${escapeHtml(message)}</p>${originLine}<form action="https://mogo.invalid/dialog-reply">${input}<footer><button name="accepted" value="false">${escapeHtml(copy.cancel)}</button><button name="accepted" value="true">${escapeHtml(copy.ok)}</button></footer></form>`
  void window.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`).catch(() => finish(false))
  return () => finish(false)
}
