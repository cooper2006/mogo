import { readFile, rm } from 'node:fs/promises'
import { resolve } from 'node:path'

import { ASKAI_DSH_HOST_PROTOCOL_VERSION, ASKAI_DSH_KERNEL_VERSION, ASKAI_DSH_READY_EVENT } from './host-protocol.mjs'
import { RuntimeHttpServer } from './runtime-http-server.mjs'
import { migrateLegacyPluginHome } from './plugin-user-home.mjs'
import { bootstrapKernelModules } from './bootstrap-kernel-modules.mjs'

import { packageManagerEnvironment } from './official-host/pnpm-offline-config.mjs'

function parseArgs(argv) {
  const values = { host: '127.0.0.1', port: 8101, storageRoot: './storage', authTokenFile: '', instanceId: '' }
  for (let index = 0; index < argv.length; index += 2) {
    const name = argv[index]
    const value = argv[index + 1]
    if (value === undefined) throw new Error(`missing value for ${name}`)
    if (name === '--host') values.host = value
    else if (name === '--port') values.port = Number(value)
    else if (name === '--storage-root') values.storageRoot = value
    else if (name === '--auth-token-file') values.authTokenFile = value
    else if (name === '--instance-id') values.instanceId = value
    else throw new Error(`unknown argument: ${name}`)
  }
  return values
}

async function consumeTokenFile(path) {
  if (!path) return ''
  const token = (await readFile(path, 'utf8')).trim()
  await rm(path, { force: true })
  return token
}

async function main() {
  // pnpm 由 DSH 用本进程 env 直接起（managed-profile.mjs 的 packageManager.args 指向
  // pnpm.mjs 本体，pnpm-package-manager.mjs 那个 shim 全仓无人 import），所以离线
  // store/cache 必须注入到本进程 env。不注入时 pnpm 落 $HOME 下的 .pnpm-store，而容器
  // 里 HOME=/app/host-profile-home 是 64M tmpfs，装几个插件就 ENOSPC。
  Object.assign(process.env, packageManagerEnvironment())
  const options = parseArgs(process.argv.slice(2))
  if (process.env.MOGO_PLUGIN_LEGACY_HOME && process.env.HOME) {
    await migrateLegacyPluginHome(process.env.HOME, process.env.MOGO_PLUGIN_LEGACY_HOME)
  }
  // isolate profile 只在 profile 目录里解析 @deepseek-ai/dsh-* 模块，而 pnpm 不会
  // 把未提升的内核包放进顶层 node_modules。启动前把虚拟仓库里的内核包挂到
  // host-profile-home/node_modules（所有 profile 的公共祖先），否则 web 平面插件
  // 声明的行会因为模块找不到而停在 pending。
  try {
    await bootstrapKernelModules()
  } catch (error) {
    process.stderr.write(`[askai-dsh-runtime] kernel module bootstrap failed: ${error instanceof Error ? error.message : String(error)}\n`)
  }
  const runtime = new RuntimeHttpServer({
    host: options.host,
    port: options.port,
    storageRoot: resolve(options.storageRoot),
    authToken: (await consumeTokenFile(options.authTokenFile)) || process.env.DSH_RUNTIME_HOST_TOKEN || '',
    instanceId: options.instanceId || process.env.DSH_INSTANCE_ID || '',
    // Cross-replica hand-off: the pool's own membership, used to relay a
    // request the sticky LB misrouted during a membership change.
    peers: process.env.DSH_RUNTIME_PEERS || '',
    selfUrl: process.env.DSH_RUNTIME_SELF_URL || '',
  })
  const address = await runtime.start()
  process.stdout.write(`${JSON.stringify({
    type: ASKAI_DSH_READY_EVENT,
    host: address.host,
    port: address.port,
    kernel: 'dsh',
    kernelVersion: ASKAI_DSH_KERNEL_VERSION,
    protocolVersion: ASKAI_DSH_HOST_PROTOCOL_VERSION,
    instanceId: runtime.instanceId,
    pid: process.pid,
  })}\n`)
  let stopping = false
  const shutdown = async () => {
    if (stopping) return
    stopping = true
    await runtime.stop()
  }
  process.once('SIGTERM', () => { void shutdown().then(() => process.exit(0)) })
  process.once('SIGINT', () => { void shutdown().then(() => process.exit(0)) })
  // 隔离池 spawn 的子进程必须常驻：pool 依赖子进程在多次请求（seed-export、
  // trusted-session、createSession）间保持存活。node 退出由 active handle 决定，
  // pending promise / top-level await 单独不够；HTTP server 在连接关闭后可能不再
  // 保持事件循环。显式持有 ref 的 interval（active handle）确保进程常驻，直到
  // SIGTERM/SIGINT 调 runtime.stop() → process.exit(0)（interval 随之消失）。
  // 否则子进程 code=0 自然退出，IsolatedPluginRuntimePool 的 byRuntime 被 exit
  // 钩子删除，后续跨副本 seed handoff 报 "runtime not found"。
  setInterval(() => {}, 1 << 30)
  await new Promise(() => {})
}

// 必须是 top-level await（而非 floating 的 main().catch）：ESM 的 floating promise
// 不会保持 node 事件循环，main 内 `await new Promise` 也挂不住进程。top-level await
// main() 让 node 在 main pending 期间保持，子进程常驻直到 SIGTERM/SIGINT 调 stop。
try {
  await main()
} catch (error) {
  process.stderr.write(`[askai-dsh-runtime] ${error instanceof Error ? error.message : String(error)}\n`)
  process.exitCode = 1
}
