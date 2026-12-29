import { basename, dirname, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { mkdir, readFile, writeFile } from 'node:fs/promises'

import { loadAssociatedAppBoot, resolveDshInstallation } from './installation.mjs'
import { preparePtcNodeLaunchConfig } from '../desktop-native/node-launch-shim.mjs'
import {
  ASKAI_DSH_HOST_OVERLAY_VERSION,
  buildAskaiHostOverlay,
} from './overlay.mjs'
import { collectInsertedEntryIds } from './overlay-planner.mjs'
import { applyDesktopNativeCuaPatchConfig } from '../desktop-native/cua-platform-overlay.mjs'
import { extractOfficialPresetIsolation } from './preset-isolation.mjs'
import { pluginClientShellPatches } from './plugin-client-shell.mjs'
import { resolvePresetModules } from './preset-module-resolution.mjs'
import { readPluginInventory } from './inventory-compat.mjs'
import { prepareManagedProfile } from './managed-profile.mjs'
import { reconcileProfilePlugins } from './plugin-reconciler.mjs'
import { recoverWindowsStaleModuleLock } from './windows-stale-module-lock.mjs'
import { recoverWindowsEmptyModuleFallbacks } from './windows-empty-module-fallbacks.mjs'

const MODULE_DIR = dirname(fileURLToPath(import.meta.url))
const RUNTIME_HOST_ROOT = resolve(MODULE_DIR, '..', '..')
const ROOT_CONFIG = resolve(RUNTIME_HOST_ROOT, 'config', 'official-host-root.yml')
const ASKAI_PRESET_ROOT = resolve(RUNTIME_HOST_ROOT, 'config', 'agent-presets')

export class OfficialDshHostComposition {
  #ctx
  #inventory
  #activationDiagnostics = []

  constructor({ storageRoot, durableStorageRoot, webSearchProvider, plugins = [], pluginModelName, desktopNative, desktopCode, sshTarget }) {
    this.storageRoot = resolve(storageRoot)
    this.durableStorageRoot = durableStorageRoot
    this.webSearchProvider = webSearchProvider
    this.plugins = plugins
    this.pluginModelName = pluginModelName
    this.desktopNative = desktopNative
    this.desktopCode = desktopCode
    this.sshTarget = sshTarget
  }

  async start() {
    if (this.#ctx !== undefined) throw new Error('official DSH Host composition is already started')
    await this.#boot()
    try {
      const unavailable = new Map()
      if (await reconcileProfilePlugins(this.#ctx.get('pluginManager'), this.plugins, {
        onUnavailable: (plugin, error) => unavailable.set(plugin.name, { name: plugin.name, reason: error.code }),
      })) {
        await this.dispose()
        await this.#boot()
      }
      this.unavailablePlugins = [...unavailable.values()]
      this.availablePlugins = this.plugins.filter(plugin => !unavailable.has(plugin.name))
      const active = new Map((await this.#ctx.get('pluginManager').listBundles())
        .map(item => [item.name, item]))
      for (const plugin of this.availablePlugins) {
        const item = active.get(plugin.name)
        if (!item?.enabled || item.version !== plugin.version || item.error) {
          throw new Error(`DSH plugin ${plugin.name} did not activate in this Runtime Profile${this.#diagnosticSuffix()}`)
        }
        for (const row of item.rows ?? []) {
          const entry = this.#inventory.entries.find(candidate => candidate.entryId === row.entryId)
          if (!entry || (entry.enabled && entry.fiberPhase !== 'active')) {
            throw new Error(`DSH plugin ${plugin.name} row ${row.rowId} did not become active (${entry?.fiberPhase ?? 'missing'})${this.#diagnosticSuffix()}`)
          }
        }
      }
      return this.#ctx
    } catch (error) {
      await this.dispose()
      throw error
    }
  }

  async #boot() {
    const installation = await resolveDshInstallation()
    const appBoot = await loadAssociatedAppBoot(installation)
    // Host 配置 profile 必须落在“能向上回溯到 node_modules”的目录（本地修复）：
    // 容器里 storageRoot 是独立数据卷（/data/dsh-runtime），其向上回溯目录没有
    // node_modules，会导致 preset 行 never started（ERR_MODULE_NOT_FOUND）。故
    // 放到运行时安装根目录；会话/工作区持久化仍用 storageRoot。用 storageRoot 的
    // basename 作子目录，保证同进程多实例（测试）互不覆盖。
    // Packaged/read-only installs cannot write profile state under the runtime
    // host resources directory; allow the desktop host to redirect it to a
    // writable per-user directory while keeping the default for containers/tests.
    const profileHomeRoot = process.env.MOGO_DSH_PROFILE_HOME?.trim()
    const moduleHome = profileHomeRoot
      ? resolve(profileHomeRoot, basename(this.storageRoot))
      : resolve(RUNTIME_HOST_ROOT, 'host-profile-home', basename(this.storageRoot))
    await mkdir(moduleHome, { recursive: true })
    await recoverWindowsStaleModuleLock(moduleHome)
    await recoverWindowsEmptyModuleFallbacks(moduleHome)
    await healModuleFallback(appBoot, installation, moduleHome)
    const initialProfile = await prepareManagedProfile({
      appBoot, installation, moduleHome, overlays: [],
    })
    const basePatches = initialProfile.basePatches
    const webAppPatches = applyDesktopNativeCuaPatchConfig(
      installation.webAppPatchPath.flatMap(path => appBoot.loadOverlayPatches(
        'askai-dsh-official-preset-isolation', path,
      )),
      this.desktopNative,
    )
    const presetIsolation = extractOfficialPresetIsolation(webAppPatches)
    const ptcLaunch = await preparePtcNodeLaunchConfig(this.storageRoot)
    // 0.1.7-rc.2 train：preset 条目（standard/ptc/minimal/code/cordis）的
    // `agent-preset` insert 行在 web-app preset patch 里，registry 行在
    // web-app cordis.patch.yml 里。extractOfficialPresetIsolation 在 0.1.7
    // train 下返回空块（旧 agent-presets roster 行已移除），因此 overlay
    // 负责从 webAppPatches 提取 preset 条目行 + registry 行，注册进
    // agentPresets service。webAppPatches 全量透传给 overlay，overlay
    // 内部分类使用。
    // 插件运行时（插件安装校验 / 插件会话）必须装配官方 web 平面。
    // 插件面板的 HTML 由 frontend-static 提供、__DSH_BOOT__ 由 client-modules
    // 注入、浏览器 cookie 由 connection.authorizeIndex 签发；手写 webserver /
    // client-modules / connection 三行只能提供插件声明所需服务，`/` 仍是 404，
    // NativePluginWeb 的 browserCookie 握手必然失败。web-app 的补丁清单
    // （含 presets/ 子补丁）作为 overlay 层追加在官方 base 之后。
    // 原生轨迹内嵌面需要完整官方 Web 客户端（layout / workspace / conversation /
    // trajectory 及对应 host 服务），即使没有任何插件也必须装配浏览器平面。
    const browserSurface = true
    const askaiOverlay = await buildAskaiHostOverlay({
      storageRoot: this.storageRoot,
      durableStorageRoot: this.durableStorageRoot,
      askaiPresetRoot: ASKAI_PRESET_ROOT,
      shippedPresetRoot: installation.shippedPresetRoot,
      declarativePresets: presetIsolation.declarative,
      webSearchProvider: this.webSearchProvider,
      profilePatches: initialProfile.patches,
      pluginWeb: this.plugins.length > 0,
      pluginModelName: this.pluginModelName,
      desktopNative: this.desktopNative,
      desktopCode: this.desktopCode,
      sshTarget: this.sshTarget,
      ptcLaunch,
      occupiedIds: browserSurface
        ? new Set([
            ...collectInsertedEntryIds(basePatches),
            ...collectInsertedEntryIds(webAppPatches),
          ])
        : collectInsertedEntryIds(basePatches),
      hostFeatures: {
        subagentModelSelection: installation.canResolveDependency(
          '@deepseek-ai/dsh-tool-subagent/model-selection-settings',
        ),
      },
      isPresetRegistryTrain: installation.isPresetRegistryTrain,
      webAppPatches,
      hostRoot: RUNTIME_HOST_ROOT,
      browserSurface,
    })
    const clientPatches = this.plugins.length === 0 ? [] : pluginClientShellPatches(webAppPatches)
    const overlays = [
      ...(browserSurface ? webAppPatches : []),
      ...resolvePresetModules(
        [...presetIsolation.patches, ...clientPatches, ...askaiOverlay],
        installation,
        this.pluginModelName,
      ),
    ]
    const managedProfile = await prepareManagedProfile({
      appBoot, installation, moduleHome, overlays,
    })
    await writeFile(managedProfile.root, await readFile(ROOT_CONFIG, 'utf8'))
    this.#ctx = await appBoot.boot(
      'askai-dsh-host',
      managedProfile.root,
      managedProfile.patches,
      async ctx => {
        ctx.provide('profileContext', managedProfile.context)
        if (browserSurface) await provideHostCmdline(ctx, installation)
        await ctx.plugin(appBoot.PluginPackages, { resolution: managedProfile.resolution })
      },
      undefined,
    )
    this.#activationDiagnostics = await readActivationDiagnostics(appBoot, this.#ctx)
    this.installation = installation
    this.presetIsolation = presetIsolation
    const gateway = this.#ctx.get('pluginInventory')
    if (gateway === undefined) throw new Error('official DSH plugin inventory is unavailable')
    this.#inventory = await readPluginInventory(gateway)
  }

  get ctx() {
    if (this.#ctx === undefined) throw new Error('official DSH Host composition is not started')
    return this.#ctx
  }

  inventory() {
    if (this.#inventory === undefined) throw new Error('official DSH plugin inventory is unavailable')
    return {
      overlayVersion: ASKAI_DSH_HOST_OVERLAY_VERSION,
      dshVersion: this.installation.version,
      presetIsolationRows: this.presetIsolation.disabledIds,
      ...this.#inventory,
    }
  }

  #diagnosticSuffix() {
    return this.#activationDiagnostics.length === 0
      ? ''
      : `\n${this.#activationDiagnostics.join('\n')}`
  }

  async dispose() {
    const ctx = this.#ctx
    this.#ctx = undefined
    this.#inventory = undefined
    if (ctx !== undefined) await ctx.fiber.dispose()
  }
}

// dsh-web-app 的 startup 行在 inject: [cmdlineArgs] 后解析 `dsh --profile web`
// 参数族并发布 webStartup；嵌入宿主没有 launcher，由这里提供确定参数：
// 回环地址、OS 分配的端口、不自动打开浏览器。
async function provideHostCmdline(ctx, installation) {
  const entry = installation.resolveDependency('@deepseek-ai/dsh-cmdline')
  const { provideCmdline } = await import(pathToFileURL(entry).href)
  provideCmdline(ctx, {
    args: ['--host', '127.0.0.1', '--port', '0', '--no-open'],
    exit: code => { process.exitCode = code },
  })
}

async function healModuleFallback(appBoot, installation, moduleHome) {
  const heal = appBoot.healProfilesModuleFallback
  // 0.1.7-rc.2 起 dsh-app-boot 移除了 healProfilesModuleFallback 导出
  //（模块 fallback 由 boot 阶段的 bundle 装配内置处理）。无该 API 时跳过，不阻断启动。
  if (typeof heal !== 'function') {
    return
  }
  // DSH 0.1.2 moved module fallback healing to an asynchronous options
  // contract. Retain the positional call only for the approved rollback train.
  if (heal.constructor?.name === 'AsyncFunction') {
    await heal({ installAnchor: installation.dshManifestPath, home: moduleHome })
    return
  }
  await heal(installation.dshManifestPath, moduleHome)
}

// DSH 内核只在启动期把未激活行的诊断写进 stderr（形如
// "dsh-memory (dsh-prime-memory): pending (waiting for services: connection, webServer)"）。
// 这里再取一次，把缺失的服务名带回 MOGO 的错误信息——否则上层只看到
// "row ... did not become active (pending)"，无从判断插件缺什么。
async function readActivationDiagnostics(appBoot, ctx) {
  if (typeof appBoot.auditStartupEntries !== 'function') return []
  const lines = []
  try {
    await appBoot.auditStartupEntries(ctx, 'askai-dsh-host', line => lines.push(line))
  } catch {
    // 必需行未激活时该 API 抛 StartupError；内核启动阶段已经报过一次，
    // 这里不再重复中断 Host 启动。
  }
  return lines
}
