import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { PLUGIN_CLIENT_SERVICES } from './plugin-client-services.mjs'

const SHELL_ID = 'movo-plugin-client-shell'
const SHELL_PATH = '/movo-client-shell.js'
const NATIVE_SHELL_ID = 'movo-native-trajectory-shell'
const NATIVE_SHELL_PATH = '/movo-native-trajectory.js'
const BOOT_SCRIPT = /(<script>globalThis\["__DSH_BOOT__"\] = )(.*?)(<\/script>)/s

// 面板页的 root 槽由 MOGO shell 独占。官方 ui-layout 在同一个 slot registry 里
// 也声明 root 的 main/sidebar 子槽，两者共存会直接抛
// "slot main is already declared"；而内核把 ui-layout / ui-sidebar 视为必需行，
// 只摘掉 ui-layout 会让它们停在 pending 并让面板整页报错。这些模块只服务官方
// AppFrame，主面板用不到，故从 boot 图里整体剔除（缺失依赖由 loader 跳过）。
// conversation 面由 shell 自己的 conversation.view 渲染，也不需要它们。
const MAIN_PAGE_EXCLUDED = new Set([
  '@deepseek-ai/dsh-client-ui-layout',
  '@deepseek-ai/dsh-client-ui-sidebar',
  '@deepseek-ai/dsh-client-ui-sidebar-right',
  '@deepseek-ai/dsh-client-ui-workspace',
  '@deepseek-ai/dsh-client-ui-context-menu',
  '@deepseek-ai/dsh-client-ui-shortcuts',
  '@deepseek-ai/dsh-client-ui-conversation',
])

const shellParts = await Promise.all([
  './plugin-client-shell/locales.js',
  './plugin-client-shell/conversation.js',
  './plugin-client-shell/page-status.js',
  './plugin-client-shell/client.js',
].map(path => readFile(new URL(path, import.meta.url))))
export const clientShellSource = Buffer.concat(shellParts.flatMap(part => [part, Buffer.from('\n')]))
const shellRevision = createHash('sha256').update(clientShellSource).digest('hex').slice(0, 12)
const shellUrl = `${SHELL_PATH}?rev=${shellRevision}`

const nativeShellSource = await readFile(new URL('./plugin-client-shell/native-trajectory.js', import.meta.url))
export { nativeShellSource }
const nativeShellRevision = createHash('sha256').update(nativeShellSource).digest('hex').slice(0, 12)
const nativeShellUrl = `${NATIVE_SHELL_PATH}?rev=${nativeShellRevision}`

// 原生内嵌面保留 DSH 官方完整 boot 图（layout / workspace / conversation / trajectory
// 全部按官方清单加载），只在末尾追加 MOGO 的会话定位与 chrome 隐藏适配器。
export function injectNativeClientShell(html) {
  if (!BOOT_SCRIPT.test(html)) throw new Error('DSH client boot manifest is unavailable')
  return html.replace(BOOT_SCRIPT, (_match, start, raw, end) => {
    const boot = JSON.parse(raw)
    if (!Array.isArray(boot.entries) || !Array.isArray(boot.batches)) {
      throw new Error('DSH client boot manifest is invalid')
    }
    if (!boot.entries.some(entry => entry.id === NATIVE_SHELL_ID)) {
      boot.entries.push({
        id: NATIVE_SHELL_ID,
        url: nativeShellUrl,
        rev: nativeShellRevision,
        inject: [
          '@deepseek-ai/dsh-client-ui-renderer',
          '@deepseek-ai/dsh-client-ui-session',
          '@deepseek-ai/dsh-client-ui-layout',
          '@deepseek-ai/dsh-client-ui-conversation',
          '@deepseek-ai/dsh-client-ui-workspace',
          '@deepseek-ai/dsh-client-ui-trajectory',
        ],
        immediately: true,
      })
      boot.batches.push({
        phase: 'application',
        url: nativeShellUrl,
        rev: nativeShellRevision,
        entries: [NATIVE_SHELL_ID],
      })
    }
    return `${start}${JSON.stringify(boot).replaceAll('<', '\\u003c')}${end}`
  })
}

export function injectPluginClientShell(html, plugin, { conversation = false } = {}) {
  if (!BOOT_SCRIPT.test(html)) throw new Error('DSH client boot manifest is unavailable')
  const withoutPreload = html.replace(/<link rel="preload" as="script" href="plugins\/\?\?[^>]+>/, '')
  return withoutPreload.replace(BOOT_SCRIPT, (_match, start, raw, end) => {
    const boot = JSON.parse(raw)
    if (!Array.isArray(boot.entries) || !Array.isArray(boot.batches)) {
      throw new Error('DSH client boot manifest is invalid')
    }
    const selected = new Set([
      '@deepseek-ai/dsh-typert-registry',
      '@deepseek-ai/dsh-client-modules',
      ...PLUGIN_CLIENT_SERVICES.filter(name => !conversation || name !== '@deepseek-ai/dsh-client-ui-conversation'),
      ...(plugin.client_modules ?? []).map(module => module.id),
    ])
    let changed = true
    while (changed) {
      changed = false
      for (const entry of boot.entries) {
        if (!selected.has(entry.id)) continue
        for (const dependency of entry.inject ?? []) {
          if (boot.entries.some(candidate => candidate.id === dependency) && !selected.has(dependency)) {
            selected.add(dependency)
            changed = true
          }
        }
      }
    }
    for (const id of MAIN_PAGE_EXCLUDED) selected.delete(id)
    boot.entries = boot.entries.filter(entry => selected.has(entry.id))
    boot.batches = boot.batches.filter(batch => batch.phase === 'bootstrap')
    boot.batches.push(...boot.entries
      .filter(entry => entry.id !== '@deepseek-ai/dsh-client-modules')
      .map(entry => ({ phase: 'application', url: entry.url, rev: entry.rev, entries: [entry.id] })))
    if (!boot.entries.some(entry => entry.id === SHELL_ID)) {
      boot.entries.push({
        id: SHELL_ID,
        url: shellUrl,
        rev: shellRevision,
        inject: ['@deepseek-ai/dsh-client-ui-renderer', '@deepseek-ai/dsh-client-ui-session'],
        immediately: true,
      })
      boot.batches.push({ phase: 'application', url: shellUrl, rev: shellRevision, entries: [SHELL_ID] })
    }
    const pluginModule = (plugin.client_modules ?? []).find(module =>
      typeof module.id === 'string' && module.id)?.id ?? ''
    return `${start}${JSON.stringify(boot).replaceAll('<', '\\u003c')}${end}<script>globalThis.__MOGO_PLUGIN_MODULE__ = ${JSON.stringify(pluginModule).replaceAll('<', '\\u003c')}</script>`
  })
}

export function isClientShellRequest(path, method) {
  return method === 'GET' && path === SHELL_PATH
}

export function isNativeShellRequest(path, method) {
  return method === 'GET' && path === NATIVE_SHELL_PATH
}
