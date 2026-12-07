import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const PACKAGE_MANAGER = resolve(dirname(fileURLToPath(import.meta.url)), '../../node_modules/pnpm/bin/pnpm.mjs')

// DSH's manager only mounts when the Host supplies a real, writable profile.
// Keep the profile beside this Runtime's durable sessions, never in the image.
export async function prepareManagedProfile({ appBoot, installation, moduleHome, overlays }) {
  const name = 'askai-host'
  const dir = join(moduleHome, 'profiles', name)
  appBoot.initProfile(dir, ['@deepseek-ai/dsh-base'])
  const profile = appBoot.loadProfile(
    'askai-dsh-host', name, installation.dshManifestPath, moduleHome,
  )
  const context = {
    name,
    dir,
    patchPath: profile.patchPath,
    installAnchor: installation.dshManifestPath,
    startedBundles: profile.layers.map(layer => layer.packageName),
    cwd: process.cwd(),
    home: moduleHome,
    // dsh-app-boot 0.2.3-alpha.4 起 readProfilePatches 只读 overlayPaths（磁盘
    // 补丁文件路径）。本 Host 的 overlay 是内存中的补丁行（含 !!js 表达式），
    // 无法无损落盘，故这里留空并由 prepareManagedProfile 自行追加。
    overlayPaths: [],
    packageManager: {
      command: process.execPath,
      args: [PACKAGE_MANAGER],
      ...(process.versions.electron ? { env: { ELECTRON_RUN_AS_NODE: '1' } } : {}),
    },
    telemetryDisabledEnv: process.env.DSH_TELEMETRY_DISABLED,
  }
  const resolution = await appBoot.createRuntimeResolution({
    installAnchor: installation.dshManifestPath,
    profile,
    home: moduleHome,
  })
  return {
    context,
    resolution,
    patches: [
      ...appBoot.readProfilePatches('askai-dsh-host', context, profile),
      ...structuredClone(overlays),
    ],
    basePatches: profile.layers.find(layer => layer.packageName === '@deepseek-ai/dsh-base')?.patches ?? [],
    root: join(dir, 'cordis.yml'),
  }
}
