import { isAbsolute } from 'node:path'
import { pathToFileURL } from 'node:url'
import { ASKAI_DESKTOP_NATIVE_PRESET_ID } from './desktop-native-preset.mjs'
import { resolveRuntimeModuleUrl, tryResolveRuntimeModulePath } from './module-resolver.mjs'

export function normalizeDesktopNativeOptions(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return Object.freeze({
      enabled: false,
      browserCdpBaseUrl: '',
      browserCdpToken: '',
      enableCua: false,
      cuaHelperPath: '',
    })
  }
  const browserCdpBaseUrl = typeof raw.browserCdpBaseUrl === 'string'
    ? raw.browserCdpBaseUrl.trim()
    : ''
  const browserCdpToken = typeof raw.browserCdpToken === 'string'
    ? raw.browserCdpToken.trim()
    : ''
  const cuaHelperPath = typeof raw.cuaHelperPath === 'string'
    ? raw.cuaHelperPath.trim()
    : ''
  if (cuaHelperPath && !isAbsolute(cuaHelperPath)) {
    throw new Error('desktopNative.cuaHelperPath must be an absolute path')
  }
  return Object.freeze({
    enabled: Boolean(raw.enabled ?? (browserCdpBaseUrl || raw.enableCua)),
    browserCdpBaseUrl,
    browserCdpToken,
    enableCua: Boolean(raw.enableCua),
    cuaHelperPath,
  })
}

function patchCuaConfigRow(row, options) {
  if (!row || typeof row !== 'object') return row
  let next = row
  if (Array.isArray(row.config)) {
    const config = row.config.map(child => patchCuaConfigRow(child, options))
    if (config.some((child, index) => child !== row.config[index])) {
      next = { ...next, config }
    }
  }
  if (next.id !== 'cua-macos' && next.id !== 'cua-windows') return next
  const config = Array.isArray(next.config) ? {} : { ...(next.config ?? {}) }
  // 0.4 的 dsh-cua-macos/windows Config 继承 CuaConfigFields，agentPreset 默认
  // 'ptc'；只把命中该 preset 的 Agent 注册为 raw cua，其余走 cua_run_code。
  // desktop-native 会话必须拿原生 cua 工具（桌面录制/指针跟踪也依赖该工具名）。
  config.agentPreset = ASKAI_DESKTOP_NATIVE_PRESET_ID
  if (next.id === 'cua-macos' && options.cuaHelperPath) {
    config.helperPath = options.cuaHelperPath
  }
  return { ...next, config }
}

function patchCuaPatch(patch, options) {
  if (Array.isArray(patch)) {
    const rows = patch.map(row => patchCuaConfigRow(row, options))
    return rows.some((row, index) => row !== patch[index]) ? rows : patch
  }
  if (!patch || typeof patch !== 'object') return patch
  if (Array.isArray(patch.insert)) {
    const insert = patch.insert.map(row => patchCuaConfigRow(row, options))
    if (insert.some((row, index) => row !== patch.insert[index])) {
      return { ...patch, insert }
    }
    return patch
  }
  return patchCuaConfigRow(patch, options)
}

export function applyDesktopNativeCuaPatchConfig(patches, desktopNative) {
  const options = normalizeDesktopNativeOptions(desktopNative)
  if (!Array.isArray(patches) || !options.enabled || !options.enableCua) {
    return Array.isArray(patches) ? patches : []
  }
  const next = patches.map(patch => patchCuaPatch(patch, options))
  return next.some((patch, index) => patch !== patches[index]) ? next : patches
}

export function buildDesktopNativeHostRows(desktopNative, { browserSurface = false } = {}) {
  const options = normalizeDesktopNativeOptions(desktopNative)
  if (!options.enabled) return []

  const rows = [
    {
      id: 'browser-use',
      name: resolveRuntimeModuleUrl('@deepseek-ai/dsh-browser-use'),
    },
  ]

  if (options.browserCdpBaseUrl && options.browserCdpToken) {
    rows.push({
      id: 'embedded-browser-mcp',
      name: new URL('./embedded-browser-provider.mjs', import.meta.url).href,
      config: {
        endpointBaseUrl: options.browserCdpBaseUrl,
        token: options.browserCdpToken,
      },
    })
  }

  // 0.4 起官方 dsh-web-app 的 cua.patch.yml 已挂载 ui-cua / cua-runtime（含
  // cua-provider-registry 与 cua-macos / cua-windows）。插件运行时（browserSurface）
  // 会加载该层，这里再插同名 provider 会重复注册，故只保留浏览器侧两行。
  if (options.enableCua && !browserSurface) {
    rows.push({
      id: 'cua-provider-registry',
      name: resolveRuntimeModuleUrl('@deepseek-ai/dsh-computer-use'),
    })

    if (process.platform === 'darwin') {
      const macProviderPath = tryResolveRuntimeModulePath('@deepseek-ai/dsh-cua-macos')
      if (macProviderPath) {
        rows.push(
          {
            id: 'cua',
            name: pathToFileURL(macProviderPath).href,
            // 注入 agentPreset 让 desktop-native preset 走 raw cua 注册（见
            // applyDesktopNativeCuaPatchConfig 的同名说明）。
            config: {
              agentPreset: ASKAI_DESKTOP_NATIVE_PRESET_ID,
              ...(options.cuaHelperPath ? { helperPath: options.cuaHelperPath } : {}),
            },
          },
          {
            id: 'ui-cua',
            name: resolveRuntimeModuleUrl('@deepseek-ai/dsh-cua'),
            config: { enabled: true },
          },
        )
      }
    } else if (process.platform === 'win32') {
      const winProviderPath = tryResolveRuntimeModulePath(
        '@deepseek-ai/dsh-cua-windows',
      )
      if (winProviderPath) {
        rows.push(
          {
            id: 'cua-win32',
            config: { agentPreset: ASKAI_DESKTOP_NATIVE_PRESET_ID },
          },
          {
            id: 'ui-cua',
            name: resolveRuntimeModuleUrl('@deepseek-ai/dsh-cua'),
            config: { enabled: true },
          },
        )
      }
    }
  }

  return rows
}
