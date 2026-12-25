import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { load as loadYaml } from 'js-yaml'

import { buildDesktopNativeHostRows } from '../desktop-native/cua-platform-overlay.mjs'
import { buildDesktopNativePresetRow } from '../desktop-native/desktop-native-preset.mjs'
import { executionHostRows } from '../desktop-native/execution-host.mjs'
import { NATIVE_COMPACTION_CONFIG } from './compaction-config.mjs'
import { planOverlayRows } from './overlay-planner.mjs'

export const ASKAI_DSH_HOST_OVERLAY_VERSION = 'askai-dsh-host-v2'
export const ASKAI_ENTERPRISE_PRESET_ID = 'askai-enterprise'

// 0.4 起官方 web-app 以声明式 preset 行（`@deepseek-ai/dsh-agent-preset` insert）
// 提供 standard/chat/ptc/minimal/cordis，并自带 registry 行（default: standard）。
// 旧 train（0.1.2–0.1.6）的 preset 由 roster 行（`dsh-agent-presets`）通过 roots 加载，
// 不需要这里。
function hostRows({
  askaiPresetRoot,
  shippedPresetRoot,
  storageDomainRoot,
  hostFeatures,
  declarativePresets,
  isPresetRegistryTrain,
  webAppPatches,
  hostRoot,
  browserSurface,
  desktopNative,
  desktopCode,
  sshTarget,
}) {
  const nativeRows = buildDesktopNativeHostRows(desktopNative, { browserSurface })
  const rosterRows = (!isPresetRegistryTrain && !declarativePresets) ? [{
    id: 'agent-presets',
    name: '@deepseek-ai/dsh-agent-presets',
    config: {
      default: ASKAI_ENTERPRISE_PRESET_ID,
      includeShippedRoot: false,
      roots: [
        { path: resolve(askaiPresetRoot), trust: 'system' },
        { path: resolve(shippedPresetRoot), trust: 'system' },
      ],
      includeUserRoot: false,
    },
  }] : []
  // 0.1.7 train（非声明式）：registry 行提供 `agentPresets` service，config.default 由 ASKAI
  // 指定为 `askai-enterprise`（ASKAI 自有 preset）。web-app patch 的 registry 行
  // （default: standard）不重复注入。
  // 声明式 train（0.4+）：registry 行由官方 web-app patch 提供（disabled: false），
  // 这里不再 insert 同名行，改在 buildAskaiHostOverlay 顶层用 config 补丁改写 default。
  const registryRow = (isPresetRegistryTrain && !declarativePresets)
    ? [{
        id: 'agent-preset-registry',
        name: '@deepseek-ai/dsh-agent-preset-registry',
        config: { default: ASKAI_ENTERPRISE_PRESET_ID },
      }]
    : []
  // web-app patch 的 preset 条目行（standard/ptc/minimal/code/cordis）+ ASKAI 本地
  // yml 解析出的 `agent-preset` 行。registry 从这些行 register definitions。
  // 声明式 train 下官方 preset 条目已随 presetIsolation.patches 下发，这里只补
  // ASKAI 自有 preset（askai-enterprise + askai-desktop-native）。
  const presetEntryRows = (isPresetRegistryTrain && !declarativePresets)
    ? extractPresetEntryRows(webAppPatches ?? [], askaiPresetRoot, hostRoot)
    : []
  const declarativePresetRows = declarativePresets ? [{
    id: 'preset-askai-enterprise',
    name: '@deepseek-ai/dsh-agent-preset',
    config: {
      id: ASKAI_ENTERPRISE_PRESET_ID,
      name: 'MOGO 企业助手',
      description: '使用 MOGO 企业工具的普通会话',
      order: 0,
      plugins: [
        {
          id: 'compaction', name: 'cordis:group', group: true,
          isolate: { compaction: true },
          config: [
            {
              id: 'compaction-basic', name: '@deepseek-ai/dsh-compaction-basic',
              config: { ...NATIVE_COMPACTION_CONFIG },
            },
            { id: 'command-compact', name: '@deepseek-ai/dsh-command-compact' },
          ],
        },
        { id: 'askai-enterprise-persona', name: resolve(askaiPresetRoot, '..', '..', 'src', 'official-host', 'enterprise-preset-plugin.mjs') },
        { id: 'tool-web', name: '@deepseek-ai/dsh-tool-web', config: { fetch: false, searchMaxResults: 8, searchTimeoutMs: 60000 } },
        { id: 'tool-skill', name: '@deepseek-ai/dsh-tool-skill' },
        { id: 'tool-ask-user', name: '@deepseek-ai/dsh-tool-ask-user' },
        { id: 'tool-present', name: '@deepseek-ai/dsh-tool-present', config: { maxFiles: 8 } },
      ],
    },
  }, buildDesktopNativePresetRow({
    askaiPresetRoot,
    windowsCua: nativeRows.some(row => row.id === 'cua-win32'),
  })] : []
  return [
    ...rosterRows,
    ...registryRow,
    ...presetEntryRows,
    ...declarativePresetRows,
    ...(hostFeatures.subagentModelSelection
      ? [{
          id: 'subagent-model-selection-settings',
          name: '@deepseek-ai/dsh-tool-subagent/model-selection-settings',
        }]
      : []),
    { id: 'storage', name: '@deepseek-ai/dsh-storage' },
    {
      id: 'storage-json',
      name: '@deepseek-ai/dsh-storage-json',
      config: { root: storageDomainRoot },
    },
    {
      id: 'storage-domain',
      name: '@deepseek-ai/dsh-storage-domain',
      config: { backend: 'json' },
    },
    { id: 'workspace', name: '@deepseek-ai/dsh-workspace' },
    ...executionHostRows(sshTarget),
    ...((desktopNative?.enabled || desktopCode) ? [
      {
        id: 'office-kit', name: '@deepseek-ai/dsh-office-kit',
        config: { outputDirectory: resolve(storageDomainRoot, 'office-kit', 'outputs') },
      },
      { id: 'skill-office', name: '@deepseek-ai/dsh-skill-office', config: { pythonEnvironment: 'user' } },
    ] : []),
    ...nativeRows,
    // 插件运行时由 composition 追加官方 dsh-web-app 层，webserver /
    // client-modules / connection / web-runtime 都由该 bundle 提供；这里只收紧
    // web-runtime 的副作用：不打开浏览器、不打印带 token 的 URL、不向 agent
    // 注入本机 GUI 上下文。
    ...(browserSurface
      ? [{
          id: 'web-runtime',
          config: { openBrowser: false, printUrl: false, surfaceContext: false },
        }]
      : []),
    { id: 'plugin-inventory', name: '@deepseek-ai/dsh-host-plugin-inventory' },
    // dsh 0.2.3-alpha.2 起 `@deepseek-ai/dsh-tool-cordis/host` 入口被移除，Host 检查
    // 提供方改由 `@deepseek-ai/dsh-cordis-host-runner` 注册。官方 web-app 层只在
    // 插件运行时装配时才带该行；无插件运行时（纯对话/测试）必须由 overlay 自己
    // 挂载，否则各 preset 里的 `dsh-tool-cordis` 行恒 pending（waiting for
    // cordisInspect），启动直接判失败。
    ...(browserSurface
      ? []
      : [{ id: 'cordis-host-runner', name: '@deepseek-ai/dsh-cordis-host-runner' }]),
  ]
}

// `@deepseek-ai/dsh-agent-preset` 挂载行。registry（`agent-preset-registry`
// 行）依赖这些条目填充 definitions。
function extractPresetEntryRows(webAppPatches, askaiPresetRoot, hostRoot) {
  const rows = []
  // web-app patch 的 preset 条目行（`agent-preset` insert 行，config.plugins 完整）
  for (const patch of webAppPatches) {
    if (!Array.isArray(patch?.insert)) continue
    for (const entry of patch.insert) {
      if (entry?.name !== '@deepseek-ai/dsh-agent-preset') continue
      rows.push({
        id: entry.id,
        name: '@deepseek-ai/dsh-agent-preset',
        config: entry.config,
      })
    }
  }
  // ASKAI 本地 config/agent-presets/*.yml（askai-enterprise）
  // 0.1.7-rc.2 起 registry 不再扫描 preset roots，而是由 `agent-preset` 挂载行
  // 显式 register。ASKAI 本地 preset 的 plugin 行（agent.cordis.yml）里是相对
  // preset 目录的路径（如 `enterprise-preset-plugin.mjs`），须按 preset 目录解析
  // 为绝对路径，否则 registry train 下锚点错位导致 plugin 行 never started。
  if (existsSync(askaiPresetRoot)) {
    for (const dir of readdirSync(askaiPresetRoot)) {
      const presetDir = join(askaiPresetRoot, dir)
      let stat
      try { stat = statSync(presetDir) } catch { continue }
      if (!stat.isDirectory()) continue
      const metaPath = join(presetDir, 'preset.yml')
      const agentYml = join(presetDir, 'agent.cordis.yml')
      const meta = existsSync(metaPath) ? loadYaml(readFileSync(metaPath, 'utf8')) : undefined
      const plugins = existsSync(agentYml) ? loadYaml(readFileSync(agentYml, 'utf8')) : []
      rows.push({
        id: `agent-preset-askai-${dir}`,
        name: '@deepseek-ai/dsh-agent-preset',
        config: {
          id: dir,
          name: meta?.name ?? dir,
          description: meta?.description ?? '',
          order: meta?.order ?? 99,
          plugins: anchorLocalPluginPaths(Array.isArray(plugins) ? plugins : [], presetDir, hostRoot),
        },
      })
    }
  }
  return rows
}

// 0.1.7-rc.2 train：ASKAI 本地 preset 的 plugin 行 `name` 若为相对路径
// （如 `../../../src/official-host/enterprise-preset-plugin.mjs`），须按
// preset 目录（config/agent-presets/<preset>/）解析为绝对路径。`..` 段
// 相对 preset 目录逐级上升，等价于 0.1.6 roster roots 的锚点行为。
// npm 包名（`@scope/pkg`）与内置组名（`cordis:`）原样保留。
// hostRoot 保留在签名上供未来 preset 目录迁移；当前锚点一律是 presetDir。
function anchorLocalPluginPaths(plugins, presetDir, hostRoot) {
  return plugins.map((row) => {
    if (typeof row?.name === 'string' && !row.name.startsWith('@') && !row.name.startsWith('cordis:')) {
      const resolved = resolve(presetDir, row.name)
      if (resolved !== row.name) {
        return { ...row, name: resolved }
      }
    }
    return row
  })
}

// 0.1.7-rc.2 train：web-app 的 `cordis.patch.yml` 用**顶层 `{ id, disabled: true }` 行**
// 把 host 平面的 per-agent 行关掉，改由各 preset 在其 scope 内挂载（官方注释：
// "Only the per-agent rows move behind presets"）。这些行必须原样透传给 loader，
// 否则 host 平面与 preset 会各挂一份同名插件：以 `tool-skill` 为例，两份实例会让
// `ctx.tools.get('skill', agent) === skillTool` 的身份判定失败，skill catalog 静默
// 不再注入模型请求（官方 `tool-skill` README 称之为 "scoped same-name shadow"）。
// 仅取顶层行：`insert` 内的 disabled 属于 web 客户端 UI 行，不参与 host 平面装配。
function disabledHostRows(webAppPatches) {
  const rows = new Map()
  for (const patch of webAppPatches ?? []) {
    for (const row of Array.isArray(patch) ? patch : [patch]) {
      if (typeof row?.id !== 'string' || row.id.length === 0) continue
      if (row.disabled === undefined) continue
      // 后出现的 patch 覆盖先出现的同 id 行，与 loader 的 patch 语义一致。
      rows.set(row.id, { id: row.id, disabled: row.disabled })
    }
  }
  return [...rows.values()]
}

// Cordis replaces the whole config on each patch. Preserve the effective
// upstream settings, including whichever fetch provider the profile selects.
function webConfig(patches) {
  let config
  for (const patch of patches ?? []) {
    const web = patch.insert?.find(row => row.id === 'web') ?? (patch.id === 'web' ? patch : null)
    if (web?.config) config = web.config
  }
  return config
}

export function buildAskaiHostOverlay({
  storageRoot,
  durableStorageRoot,
  askaiPresetRoot,
  shippedPresetRoot = askaiPresetRoot,
  declarativePresets = false,
  webSearchProvider,
  profilePatches = [],
  occupiedIds = new Set(),
  hostFeatures = { subagentModelSelection: false },
  isPresetRegistryTrain = false,
  webAppPatches = [],
  hostRoot = undefined,
  browserSurface = false,
  pluginWeb = false,
  pluginModelName,
  desktopNative,
  desktopCode,
  sshTarget,
  ptcLaunch,
}) {
  const sessionRoot = resolve(storageRoot)
  const runtimeHome = resolve(storageRoot, 'dsh-home')
  const storageDomainRoot = resolve(durableStorageRoot ?? storageRoot, 'host-storage')
  const rows = hostRows({
    askaiPresetRoot,
    shippedPresetRoot,
    storageDomainRoot,
    hostFeatures,
    declarativePresets,
    isPresetRegistryTrain,
    webAppPatches,
    hostRoot,
    browserSurface,
    desktopNative,
    desktopCode,
    sshTarget,
  })
  // 禁用行必须保持**顶层 patch 行**形状（`{ id, disabled }`）才能覆盖官方 bundle 的
  // 同名行；`planOverlayRows` 会把已存在的 id 降级为只带 config，故不经它处理。
  // ASKAI 自有禁用行优先，同 id 时覆盖 web-app 的行（Map 后写覆盖先写）。
  const disabledRows = new Map([
    ['hmr', { id: 'hmr', disabled: true }],
    // ASKAI owns the durable conversation title in its enterprise database.
    // Keep DSH's title service/API, but do not pay for a second first-prompt LLM
    // title that has no authoritative consumer in this deployment.
    ['session-title-llm', { id: 'session-title-llm', disabled: true }],
  ])
  // web-app patch 的 host 平面禁用行（tool-skill / skill-filesystem / tool-bash 等），
  // 原样透传以免与 preset 内同名插件重复挂载。
  for (const row of disabledHostRows(webAppPatches)) disabledRows.set(row.id, row)
  return [
    ...disabledRows.values(),
    // 声明式 train：官方 registry 行已由 web-app patch 置 disabled:false（default:
    // standard），这里只改写 default 为 ASKAI 自有 preset。
    ...(declarativePresets
      ? [{ id: 'agent-preset-registry', config: { default: ASKAI_ENTERPRISE_PRESET_ID } }]
      : []),
    {
      id: 'ptc-runtime',
      config: {
        executionMode: 'persistent-in-memory',
        ...(ptcLaunch ? { launch: ptcLaunch } : {}),
      },
    },
    {
      id: 'session-persistence-jsonl',
      config: { root: sessionRoot, compression: 'none' },
    },
    { id: 'settings', config: { dshHome: runtimeHome, watch: false } },
    { id: 'credentials', config: { dshHome: runtimeHome, watch: false } },
    ...(pluginWeb && pluginModelName ? [{
      id: 'agent-default-model',
      config: { provider: 'askai-model-gateway', model: pluginModelName },
    }] : []),
    ...(pluginWeb && pluginModelName ? [
      { id: 'llm-deepseek', disabled: true },
      { id: 'llm-deepseek-account', disabled: true },
      { id: 'llm-pi-ai', disabled: true },
    ] : []),
    { id: 'attachment-local', config: { dshHome: runtimeHome } },
    ...(webSearchProvider
      ? [{ id: 'web', config: { ...webConfig(profilePatches), searchProvider: webSearchProvider } }]
      : []),
    ...planOverlayRows(rows, occupiedIds),
  ]
}
