// DSH 内核包对 isolate plugin runtime 的可见性引导。
//
// 背景：pnpm 的虚拟仓库 node_modules/.pnpm/ 保存着全部 @deepseek-ai/dsh-* 内核
// 包，但只有主 host 直接依赖的那些被提升（hoist）到 node_modules/@deepseek-ai/。
// 插件由 DSH manager 安装到 isolate profile 目录（host-profile-home/<id>/profiles/
// askai-host/），其运行时 import 的 @deepseek-ai/dsh-* 内核模块既不在 profile 的
// node_modules 里，也不在提升后的顶层目录里——Node 逐级向上查找只会走到
// /app/node_modules 就停住，于是插件行停在 fiberPhase: pending，
// 报错 "Cannot find package '@deepseek-ai/dsh-home-paths'"。
//
// 做法：把虚拟仓库里未被提升的内核包以符号链接挂到 host-profile-home/node_modules/
// @deepseek-ai/。该目录是所有 isolate profile 的公共祖先，profile 内的 Node 解析
// 向上遍历必然经过它，而 /app/node_modules 仍在更外层，被提升的包与主 host 共用
// 同一份实例，不会出现重复加载。
import { readdir, readFile, mkdir, symlink, lstat, readlink, unlink, chown } from 'node:fs/promises'
import { join, resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const MODULE_DIR = dirname(fileURLToPath(import.meta.url))
const DEFAULT_APP_ROOT = resolve(MODULE_DIR, '..')

const readJson = async path => JSON.parse(await readFile(path, 'utf8'))

async function listDir(path) {
  try {
    return await readdir(path)
  } catch {
    return []
  }
}

// 虚拟仓库目录名形如 `@deepseek-ai+dsh-base@0.2.3-alpha.4_<peer 上下文>`，
// peer 上下文可能是显式依赖链，也可能是 pnpm 计算出的哈希。
const PNPM_ENTRY = /^@deepseek-ai\+([a-z0-9][a-z0-9-]*)@([^_]+)(?:_(.*))?$/

export async function collectKernelCandidates(pnpmDir, hoistedDir) {
  const hoisted = new Set(await listDir(hoistedDir))
  const candidates = new Map()
  for (const entry of await listDir(pnpmDir)) {
    const matched = PNPM_ENTRY.exec(entry)
    if (matched === null) continue
    const [, name, version, peers] = matched
    if (hoisted.has(name)) continue
    const source = join(pnpmDir, entry, 'node_modules', '@deepseek-ai', name)
    const list = candidates.get(name) ?? []
    list.push({ name, version, peers: peers ?? '', source })
    candidates.set(name, list)
  }
  return candidates
}

// 同一内核包可能有多个 peer 上下文实例。优先取与 host 声明一致的版本；
// 同版本时取 peer 上下文最短者——它离主 host 的依赖图最近，共享状态的可能性
// 最高（例如 host 自身也通过 .pnpm 引用它时拿到的是同一份实例）。
export function selectCandidate(list, preferredVersion) {
  const scored = list.map(candidate => ({
    candidate,
    versionRank: candidate.version === preferredVersion ? 0 : 1,
    peerRank: candidate.peers.length,
  }))
  scored.sort((a, b) =>
    a.versionRank - b.versionRank ||
    a.peerRank - b.peerRank ||
    a.candidate.source.localeCompare(b.candidate.source))
  return scored[0].candidate
}

export async function bootstrapKernelModules({ appRoot = DEFAULT_APP_ROOT, profileHome } = {}) {
  const pnpmDir = join(appRoot, 'node_modules', '.pnpm')
  const hoistedDir = join(appRoot, 'node_modules', '@deepseek-ai')
  const profileHomeRoot = profileHome?.trim() || process.env.MOGO_DSH_PROFILE_HOME?.trim() || join(appRoot, 'host-profile-home')
  const targetDir = join(profileHomeRoot, 'node_modules', '@deepseek-ai')

  let preferredVersion
  try {
    const manifest = await readJson(join(appRoot, 'package.json'))
    preferredVersion = manifest.dependencies?.['@deepseek-ai/dsh']
  } catch {
    preferredVersion = undefined
  }

  const candidates = await collectKernelCandidates(pnpmDir, hoistedDir)
  if (candidates.size === 0) {
    return { created: 0, kept: 0, replaced: 0, failed: [], skipped: [] }
  }

  await mkdir(targetDir, { recursive: true })

  const summary = { created: 0, kept: 0, replaced: 0, failed: [], skipped: [] }
  for (const [name, list] of candidates) {
    // 只有 dsh-* 属于 DSH 版本列车，必须与 host 声明的版本一致；其余
    // @deepseek-ai 包（cordis 插件、cosmokit、schemastery 等）各有自己的
    // 版本线，不能拿内核版本去卡它们。
    const trainScoped = name.startsWith('dsh-')
    const matching = !trainScoped || preferredVersion === undefined
      ? list
      : list.filter(candidate => candidate.version === preferredVersion)
    if (matching.length === 0) {
      // 内核命名空间里混入别的版本列车会让插件以错误的内核语义运行，
      // 宁可让它显式失败，也不静默挂一个异版本模块上去。
      summary.skipped.push(`${name}: 版本 ${list[0].version} 与 host 声明的 ${preferredVersion} 不一致`)
      continue
    }
    const chosen = selectCandidate(matching, preferredVersion)
    try {
      const manifest = await readJson(join(chosen.source, 'package.json'))
      if (manifest.name !== `@deepseek-ai/${name}` || manifest.version !== chosen.version) {
        summary.skipped.push(`${name}: package.json 与虚拟仓库目录不一致`)
        continue
      }
    } catch (error) {
      summary.skipped.push(`${name}: ${error.message}`)
      continue
    }

    const linkPath = join(targetDir, name)
    let current = null
    try {
      current = await readlink(linkPath)
    } catch {
      current = null
    }
    if (current === chosen.source) {
      summary.kept += 1
      continue
    }
    if (current !== null) {
      // 版本列车切换后旧链接指向已被替换的实例，重建之。
      try {
        await unlink(linkPath)
      } catch (error) {
        summary.failed.push(`${name}: 清理旧链接失败 ${error.message}`)
        continue
      }
      summary.replaced += 1
    } else {
      try {
        const stat = await lstat(linkPath)
        if (stat.isDirectory()) {
          summary.failed.push(`${name}: 目标已存在且不是符号链接`)
          continue
        }
      } catch {
        // 不存在，正常路径。
      }
    }
    try {
      await symlink(chosen.source, linkPath)
      summary.created += 1
    } catch (error) {
      summary.failed.push(`${name}: ${error.message}`)
    }
  }

  // 以 root 启动（`docker run -u 0`）时创建的目录归 root，后续 node 用户无法写入。
  if (typeof process.getuid === 'function' && process.getuid() === 0) {
    try {
      await chown(targetDir, 'node', 'node')
    } catch {
      // 镜像里没有 node 组时忽略；只读不影响读取。
    }
  }

  return summary
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  const summary = await bootstrapKernelModules()
  console.log(
    `[askai-dsh-runtime] kernel modules exposed to isolate profiles: ` +
    `created=${summary.created} kept=${summary.kept} replaced=${summary.replaced} ` +
    `skipped=${summary.skipped.length} failed=${summary.failed.length}`)
  for (const reason of summary.skipped.slice(0, 10)) console.warn(`[askai-dsh-runtime] skipped ${reason}`)
  for (const reason of summary.failed.slice(0, 10)) console.warn(`[askai-dsh-runtime] failed ${reason}`)
}
