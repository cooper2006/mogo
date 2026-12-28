import assert from 'node:assert/strict'
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { KernelRuntime } from '../src/kernel-runtime.mjs'
import { ASKAI_DSH_KERNEL_VERSION } from '../src/host-protocol.mjs'
import { OfficialDshHostComposition } from '../src/official-host/composition.mjs'
import {
  ASKAI_DSH_HOST_OVERLAY_VERSION,
  ASKAI_ENTERPRISE_PRESET_ID,
  buildAskaiHostOverlay,
} from '../src/official-host/overlay.mjs'
import {
  DSH_CODE_PRESET_ID,
  normalizePersistedPreset,
  resolveNativePreset,
} from '../src/official-host/api-compat.mjs'
import { extractOfficialPresetIsolation } from '../src/official-host/preset-isolation.mjs'
import {
  collectInsertedEntryIds,
  planOverlayRows,
} from '../src/official-host/overlay-planner.mjs'
import { readPluginInventory } from '../src/official-host/inventory-compat.mjs'
import { resolveDshInstallation } from '../src/official-host/installation.mjs'

// preset 平面有两种 train 形态，判定依据是**实际装的是哪个 preset 包**
// （registry train 装单数 `dsh-agent-preset` + `dsh-agent-preset-registry`；
// 旧 train（0.1.2–0.1.6）装复数 `dsh-agent-presets`），而不是内核版本号。
// 此前这里写成 `ASKAI_DSH_KERNEL_VERSION === '0.1.7-rc.2'`，内核一升到
// 0.2.1 系列就会跌回旧 train 分支、要求根本不存在的 `dsh-agent-presets`。
// `resolveDshInstallation()` 从文件系统解析出该事实，与本测试同源可信。
const installation = await resolveDshInstallation()

const REQUIRED_HOST_MODULES = new Set([
  // 0.2.3-alpha.3 起 `@deepseek-ai/dsh-session` 不再是插件，会话由
  // `@deepseek-ai/dsh-session-store` 承载（数据面另由 `dsh-session-data-persisted` 提供）。
  '@deepseek-ai/dsh-session-store',
  '@deepseek-ai/dsh-session-persistence-jsonl',
  '@deepseek-ai/dsh-sandbox-local',
  '@deepseek-ai/dsh-sandbox-policy',
  '@deepseek-ai/dsh-user-approval',
  '@deepseek-ai/dsh-tools',
  // registry train：`agentPresets` service 由 `dsh-agent-preset-registry` 提供，
  // preset 条目由 `dsh-agent-preset` 挂载；旧 train（0.1.2–0.1.6）用 `dsh-agent-presets`。
  installation.isPresetRegistryTrain
    ? '@deepseek-ai/dsh-agent-preset-registry'
    : '@deepseek-ai/dsh-agent-presets',
  '@deepseek-ai/dsh-ptc-runtime-node',
  '@deepseek-ai/dsh-workspace',
  '@deepseek-ai/dsh-host-plugin-inventory',
])

const PLATFORM_SHELL_TOOL = process.platform === 'win32' ? 'pwsh' : 'bash'
const PLATFORM_SHELL_MODULE = process.platform === 'win32'
  ? '@deepseek-ai/dsh-tool-pwsh'
  : '@deepseek-ai/dsh-tool-bash'

const REQUIRED_CODE_CAPABILITIES = new Set([
  'read',
  'write',
  'edit',
  'glob',
  'grep',
  PLATFORM_SHELL_TOOL,
  'job_list',
  'job_output',
  'job_kill',
  'skill',
  'todo_write',
  'subagent',
])

test('official Web patch remains the source of truth for preset isolation', () => {
  const extracted = extractOfficialPresetIsolation([
    { insert: [{ id: 'unrelated-host-row' }] },
    { id: 'tool-bash', disabled: true },
    { id: 'tool-fs', disabled: true },
    { id: 'tool-skill', disabled: true },
    { id: 'compaction-basic', disabled: true },
    { id: 'tool-subagent', disabled: true },
    { id: 'agent-instructions', disabled: true },
    { id: 'tool-web', disabled: true },
    { insert: [{ id: 'agent-presets' }] },
    { id: 'unrelated-client-row', disabled: true },
  ])
  assert.deepEqual(extracted.disabledIds, [
    'tool-bash',
    'tool-fs',
    'tool-skill',
    'compaction-basic',
    'tool-subagent',
    'agent-instructions',
    'tool-web',
  ])
})

test('ASKAI overlay configures official rows and inserts only missing rows', () => {
  const occupied = collectInsertedEntryIds([
    { insert: [{ id: 'storage' }, { id: 'storage-json' }] },
    { id: 'unrelated', disabled: true },
  ])
  const patches = planOverlayRows([
    { id: 'storage', name: 'official-storage' },
    { id: 'storage-json', name: 'official-json', config: { root: '/askai' } },
    { id: 'workspace', name: 'askai-workspace' },
  ], occupied)
  assert.deepEqual(patches, [
    { id: 'storage-json', config: { root: '/askai' } },
    { insert: [{ id: 'workspace', name: 'askai-workspace' }] },
  ])
})

test('ASKAI overlay mounts alpha-only host features only when the installed package exports them', async () => {
  const base = {
    storageRoot: '/tmp/askai-overlay',
    askaiPresetRoot: '/tmp/askai-presets',
  }
  const withoutFeature = buildAskaiHostOverlay(base)
  const withFeature = buildAskaiHostOverlay({
    ...base,
    hostFeatures: { subagentModelSelection: true },
  })
  const insertedNames = patches => patches
    .flatMap(patch => patch.insert ?? [])
    .map(row => row.name)
  const withoutNames = insertedNames(await withoutFeature)
  const withNames = insertedNames(await withFeature)
  assert.equal(withoutNames.includes(
    '@deepseek-ai/dsh-tool-subagent/model-selection-settings',
  ), false)
  assert.equal(withNames.includes(
    '@deepseek-ai/dsh-tool-subagent/model-selection-settings',
  ), true)
})

test('plugin inventory compatibility flattens native preset compositions', async () => {
  const inventory = await readPluginInventory({
    async list() {
      return {
        entries: [{ entryId: 'root', moduleName: 'root-module', enabled: true, fiberPhase: 'active' }],
        agentPresets: [{
          id: 'standard',
          rows: [{ entryId: 'tool-fs', moduleName: 'fs-module', enabled: true, fiberPhase: null }],
        }],
      }
    },
  })
  assert.deepEqual(inventory.entries.map(row => row.moduleName), ['root-module', 'fs-module'])
})

test('V3 migration keeps the MOGO code preset identity stable', () => {
  assert.equal(normalizePersistedPreset('ptc'), DSH_CODE_PRESET_ID)
  assert.equal(normalizePersistedPreset(ASKAI_ENTERPRISE_PRESET_ID), ASKAI_ENTERPRISE_PRESET_ID)
})

async function withTempRoot(run) {
  const root = await mkdtemp(join(tmpdir(), 'askai-dsh-official-host-'))
  try {
    return await run(root)
  } finally {
    await rm(root, { recursive: true, force: true })
  }
}

function kernel(root, isolationKey = 'tenant:profile') {
  return new KernelRuntime({
    runtimeId: `runtime-${isolationKey}`,
    isolationKey,
    profileVersion: 'profile-v1',
    storageRoot: root,
  })
}

function enterpriseCodeKernel(root) {
  const descriptor = {
    name: 'askai_mcp_lookup',
    version: 'tool-enterprise-lookup-v1',
    source_type: 'mcp',
    external_tool_id: 'enterprise-lookup',
    mcp_tool_name: 'lookup',
    description: 'Look up governed enterprise data',
    input_schema: { type: 'object', properties: { query: { type: 'string' } }, required: ['query'] },
    output_schema: {},
    output_validation: 'none',
    risk_level: 'read',
    approval_required: false,
    required_scopes: ['tools:read'],
    timeout_ms: 15000,
  }
  return new KernelRuntime({
    runtimeId: 'runtime-enterprise-code',
    isolationKey: 'tenant:enterprise-code',
    profileVersion: 'profile-enterprise-code',
    storageRoot: root,
    modelProfile: {
      profileVersion: 'profile-enterprise-code',
      modelInstanceId: 'managed-model-a',
      modelName: 'managed-model',
      displayName: 'Managed Model',
      gatewayUrl: 'http://127.0.0.1:9/model',
      accessToken: 'EPHEMERAL_MODEL_TOKEN_MUST_NOT_PERSIST',
      toolProfile: {
        gatewayUrl: 'http://127.0.0.1:9/tools',
        accessToken: 'EPHEMERAL_TOOL_TOKEN_MUST_NOT_PERSIST',
        tools: [descriptor],
        nativeReplacements: ['external_search'],
      },
    },
  })
}

async function persistedText(root) {
  const paths = await readdir(root, { recursive: true, withFileTypes: true })
  const files = paths.filter(item => item.isFile() && item.name.endsWith('.jsonl'))
  return (await Promise.all(files.map(item => readFile(`${item.parentPath}/${item.name}`, 'utf8')))).join('\n')
}

test('official Host boots the pinned Base, Workspace, inventory, and shipped presets', async () => {
  await withTempRoot(async root => {
    const host = new OfficialDshHostComposition({ storageRoot: root })
    try {
      const ctx = await host.start()
      const inventory = host.inventory()
      assert.equal(inventory.overlayVersion, ASKAI_DSH_HOST_OVERLAY_VERSION)
      assert.equal(inventory.dshVersion, ASKAI_DSH_KERNEL_VERSION)
      // preset isolation 的形态由 train 决定：registry train 下改由
      // agent-preset-registry + preset entries 承担，`presetIsolationRows`
      // 不再包含 `agent-instructions`（旧 train 下该行来自官方 web patch 的
      // preset-isolation 块）。
      if (installation.isPresetRegistryTrain) {
        assert.ok(Array.isArray(inventory.presetIsolationRows))
      } else {
        assert.ok(inventory.presetIsolationRows.includes('agent-instructions'))
      }
      const active = new Set(inventory.entries
        .filter(entry => entry.enabled && entry.fiberPhase === 'active')
        .map(entry => entry.moduleName))
      for (const moduleName of REQUIRED_HOST_MODULES) assert.ok(active.has(moduleName), moduleName)
      assert.equal(active.has('@deepseek-ai/dsh-session-title-first-prompt-llm'), false)

      const presets = ctx.get('agentPresets')
      assert.ok(presets)
      const roster = await presets.list()
      for (const id of [ASKAI_ENTERPRISE_PRESET_ID]) {
        const preset = roster.find(item => item.id === id)
        assert.ok(preset, id)
        assert.equal(preset.broken, undefined)
      }
      const shippedCode = await resolveNativePreset(presets, DSH_CODE_PRESET_ID)
      // 0.1.7-rc.2 起 web-app preset patch 不再捆绑 `code` preset，
      // `resolveNativePreset` 回退到 `standard`；registry train 的 resolve
      // 只返回 {id, broken?}（无 path 字段）。旧 train（roster roots）返回
      // 带 path 的 preset 对象。
      if (shippedCode.path !== undefined) {
        assert.ok(shippedCode.path.startsWith(host.installation.shippedPresetRoot))
      } else {
        assert.equal(shippedCode.id, 'standard')
      }

      const workspaceDir = join(root, 'workspace')
      await import('node:fs/promises').then(({ mkdir }) => mkdir(workspaceDir))
      const workspace = await ctx.workspaceRegistry.create(workspaceDir, 'Step 2 workspace')
      assert.equal(ctx.workspaceRegistry.list()[0].id, workspace.id)
    } finally {
      await host.dispose()
    }
  })
})

test('enterprise search retains the native fetch provider on a real host', async () => {
  await withTempRoot(async root => {
    const host = new OfficialDshHostComposition({ storageRoot: root, webSearchProvider: 'askai-enterprise' })
    try {
      const ctx = await host.start()
      assert.equal(ctx.web.config.searchProvider.get(), 'askai-enterprise')
      assert.equal(ctx.web.selectFetchProvider().id, 'http')
    } finally {
      await host.dispose()
    }
  })
})

test('ordinary and code sessions use isolated official preset capability surfaces', async () => {
  await withTempRoot(async root => {
    const runtime = kernel(root)
    try {
      await runtime.start()
      const ordinary = await runtime.createSession({ sessionId: 'ordinary' })
      assert.equal(ordinary.presetId, ASKAI_ENTERPRISE_PRESET_ID)
      assert.ok(ordinary.modelTools.includes('ask_user_question'))
      assert.ok(ordinary.capabilityTools.includes('ask_user_question'))

      const code = await runtime.createSession({
        sessionId: 'code',
        presetId: DSH_CODE_PRESET_ID,
        cwd: root,
      })
      assert.equal(code.presetId, DSH_CODE_PRESET_ID)
      const modelTools = new Set(code.modelTools)
      assert.ok(modelTools.has('ask_user_question'))
      for (const name of REQUIRED_CODE_CAPABILITIES) assert.ok(modelTools.has(name), name)
      assert.equal(modelTools.has('run_code'), false)
      const capabilities = new Set(code.capabilityTools)
      for (const name of REQUIRED_CODE_CAPABILITIES) assert.ok(capabilities.has(name), name)
      assert.equal(capabilities.has('code_task'), false)
      assert.equal(capabilities.has('coding.local_task'), false)

      const inventory = runtime.pluginInventory().official.entries
      const mountedModules = new Set(inventory.filter(entry => entry.enabled).map(entry => entry.moduleName))
      for (const moduleName of [
        '@deepseek-ai/dsh-tool-fs',
        '@deepseek-ai/dsh-tool-fs-search',
        PLATFORM_SHELL_MODULE,
        '@deepseek-ai/dsh-tool-jobs',
        '@deepseek-ai/dsh-skill-filesystem',
        '@deepseek-ai/dsh-tool-present',
        '@deepseek-ai/dsh-tool-registry-native',
      ]) assert.ok(mountedModules.has(moduleName), moduleName)

      // 工具呈现/执行层的模块名随上游列车变化：0.2.1-rc.5 及更早由
      // `@deepseek-ai/dsh-agent-tool-presentation` 单独挂载；0.2.2-rc.1 起
      // 拆成 native + ptc 两个 executor；0.2.3-alpha.2 起执行器改为「工具根注册表」，
      // executor 改名为 `dsh-tool-registry-native` / `dsh-tool-registry-ptc`；
      // 0.4 起 PTC registry 拆成独立的 `ptc` preset，`code`（回退到 `standard`）
      // 只挂 native registry，`run_code` 也不进入 code 的能力面（L304/L307 断言）。
      // 契约意图是「Code preset 必须有工具呈现/执行层」，按实际列车形态取一组校验，
      // 而不是放行「两层都缺失」。
      const presentationLayer = mountedModules.has('@deepseek-ai/dsh-agent-tool-presentation')
        ? ['@deepseek-ai/dsh-agent-tool-presentation']
        : mountedModules.has('@deepseek-ai/dsh-tool-registry-native')
          ? ['@deepseek-ai/dsh-tool-registry-native']
          : ['@deepseek-ai/dsh-tool-executor-native', '@deepseek-ai/dsh-tool-executor-ptc']
      for (const moduleName of presentationLayer) assert.ok(mountedModules.has(moduleName), moduleName)

      assert.ok((await runtime.describeLiveSession('ordinary')).capabilityTools.includes('ask_user_question'))
    } finally {
      await runtime.dispose()
    }
  })
})

test('a persisted code session resumes with its original preset and cwd composition', async () => {
  await withTempRoot(async root => {
    const first = kernel(root, 'tenant:persisted')
    await first.start()
    const created = await first.createSession({
      sessionId: 'persisted-code',
      presetId: DSH_CODE_PRESET_ID,
      cwd: root,
    })
    assert.equal(created.presetId, DSH_CODE_PRESET_ID)
    await first.dispose()

    const second = kernel(root, 'tenant:persisted')
    try {
      await second.start()
      const resumed = await second.resumeSession('persisted-code')
      assert.equal(resumed.presetId, DSH_CODE_PRESET_ID)
      assert.ok(resumed.modelTools.includes(PLATFORM_SHELL_TOOL))
      assert.equal(resumed.modelTools.includes('run_code'), false)
      assert.ok(resumed.capabilityTools.includes(PLATFORM_SHELL_TOOL))
      assert.equal(resumed.capabilityTools.includes('code_task'), false)
    } finally {
      await second.dispose()
    }
  })
})

test('official Code composition coexists with managed model and enterprise tools without persisting credentials', async () => {
  await withTempRoot(async root => {
    const runtime = enterpriseCodeKernel(root)
    try {
      await runtime.start()
      const code = await runtime.createSession({ sessionId: 'enterprise-code', presetId: DSH_CODE_PRESET_ID, cwd: root })
      assert.ok(code.modelTools.includes(PLATFORM_SHELL_TOOL))
      assert.equal(code.modelTools.includes('run_code'), false)
      const capabilities = new Set(code.capabilityTools)
      // enterprise tool profile 的 nativeReplacements 声明了 external_search，
      // ASKAI 随之注册 `askai-enterprise` 搜索供应商，因此 web_search 进入能力面；
      // 未配置外部搜索时该工具不出现（由同文件末尾的 external-search 用例覆盖）。
      for (const name of ['askai_mcp_lookup', 'read', 'write', PLATFORM_SHELL_TOOL]) {
        assert.ok(capabilities.has(name), name)
      }
      assert.ok(capabilities.has('web_search'))
      assert.equal(capabilities.has('code_task'), false)
    } finally {
      await runtime.dispose()
    }
    const persisted = await persistedText(root)
    assert.doesNotMatch(persisted, /EPHEMERAL_(MODEL|TOOL)_TOKEN_MUST_NOT_PERSIST/)
  })
})

test('configured external search keeps the native web_search tool in the capability surface', async () => {
  await withTempRoot(async root => {
    // ASKAI 注册的 `askai-enterprise` 搜索供应商没有 `ready()`（上游按「视为就绪」处理），
    // 因此配置了外部搜索的部署里 `web_search` 仍会进入能力面，行为与旧 train 一致。
    const runtime = new KernelRuntime({
      runtimeId: 'runtime-external-search',
      isolationKey: 'tenant:external-search',
      profileVersion: 'profile-external-search',
      storageRoot: root,
      modelProfile: {
        profileVersion: 'profile-external-search',
        modelInstanceId: 'managed-model-a',
        modelName: 'managed-model',
        displayName: 'Managed Model',
        gatewayUrl: 'http://127.0.0.1:9/model',
        accessToken: 'EPHEMERAL_MODEL_TOKEN_MUST_NOT_PERSIST',
        toolProfile: {
          gatewayUrl: 'http://127.0.0.1:9/tools',
          accessToken: 'EPHEMERAL_TOOL_TOKEN_MUST_NOT_PERSIST',
          tools: [],
          nativeReplacements: ['external_search'],
        },
      },
    })
    try {
      await runtime.start()
      const session = await runtime.createSession({
        sessionId: 'external-search', presetId: DSH_CODE_PRESET_ID, cwd: root,
      })
      assert.ok(session.capabilityTools.includes('web_search'))
    } finally {
      await runtime.dispose()
    }
  })
})

test('official Host writes mutable profile state to MOGO_DSH_PROFILE_HOME when set', async () => {
  const previous = process.env.MOGO_DSH_PROFILE_HOME
  await withTempRoot(async root => {
    const profileHome = await mkdtemp(join(tmpdir(), 'dsh-profile-home-'))
    process.env.MOGO_DSH_PROFILE_HOME = profileHome
    try {
      const host = new OfficialDshHostComposition({ storageRoot: root })
      try {
        await host.start()
        const expected = join(profileHome, root.split(/[\\/]/).pop(), 'profiles', 'askai-host', 'cordis.yml')
        assert.ok((await readFile(expected, 'utf8')).length > 0)
      } finally {
        await host.dispose()
      }
    } finally {
      if (previous === undefined) delete process.env.MOGO_DSH_PROFILE_HOME
      else process.env.MOGO_DSH_PROFILE_HOME = previous
      await rm(profileHome, { recursive: true, force: true })
    }
  })
})

