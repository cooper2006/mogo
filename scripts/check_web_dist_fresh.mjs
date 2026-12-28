#!/usr/bin/env node
/**
 * MOGO 前端产物新鲜度校验（Dist Fresh）
 *
 * 背景：本地/远端部署走 `MOGO_PREBUILT_DIST=true`，镜像构建阶段直接 `COPY`
 * 工作区里的 `apps/<app>/dist`，不再跑 `vite build`。于是出现一个隐性断层：
 * 源码改了、忘了构建、镜像照旧打出来还显示“Built”成功——容器里跑的是旧产物，
 * 而 `md5(容器 index.html) == md5(宿主 dist/)` 这条验证只能证明“镜像 = 宿主 dist”，
 * 证明不了“dist = 源码”。2026-12-10 的「我的记忆页延迟加载没生效」正是这条：
 * 模板改动已进 dist（JS 新），同一次改动里后加的 `grid-auto-rows: max-content`
 * 没进 dist（CSS 旧），页面滚不动、哨兵永不触发，排查了整整一轮。
 *
 * 本脚本比对“影响 dist 的输入文件”的最新 mtime 与 `dist/index.html` 的 mtime：
 *   - 源码比产物新 → [error]（产物过期，必须重新构建）
 *   - dist 不存在   → [error]（除非 --allow-missing，用于未构建 dist 的环境）
 *   - 源码不新于产物 → [ok]
 *
 * 已知局限（刻意保守）：`git pull/checkout` 会把源码 mtime 刷到当前时间，
 * 内容没变也会被判为过期。部署前本就要重建产物，所以保守提示是安全的一侧；
 * 只想看报告不失败时用 `--report`。
 *
 * 用法：
 *   node scripts/check_web_dist_fresh.mjs                # 有 error 时退出 1（默认严格）
 *   node scripts/check_web_dist_fresh.mjs --report       # 只报告，始终退出 0
 *   node scripts/check_web_dist_fresh.mjs --json         # 机器可读输出
 *   node scripts/check_web_dist_fresh.mjs --allow-missing # dist 缺失按 skip 处理
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

const APPS = ['apps/admin-web', 'apps/user-web']

/** 会影响 dist 内容的输入，相对 app 根目录。 */
const SOURCE_INPUTS = [
  'src',
  'public',
  'index.html',
  'vite.config.ts',
  'vite.config.mts',
  'vite.config.js',
  'package.json',
  'tsconfig.json',
]

/** 跨端共享输入，相对 repoRoot（双端 vite alias 指向 packages/shared-ui/src）。 */
const ROOT_SOURCE_INPUTS = [
  'packages/shared-ui/src',
  'packages/shared-ui/package.json',
  'pnpm-workspace.yaml',
]

const SKIP_DIRS = new Set(['node_modules', '.git', 'dist', 'coverage'])

function walk(target, sink) {
  let stat
  try {
    stat = fs.statSync(target)
  } catch {
    return
  }
  if (stat.isDirectory()) {
    for (const entry of fs.readdirSync(target)) {
      if (SKIP_DIRS.has(entry)) continue
      walk(path.join(target, entry), sink)
    }
    return
  }
  sink.push({ path: target, mtimeMs: stat.mtimeMs })
}

const argv = process.argv.slice(2)
const json = argv.includes('--json')
const reportOnly = argv.includes('--report')
const allowMissing = argv.includes('--allow-missing')

const findings = []

for (const app of APPS) {
  const appRoot = path.join(repoRoot, app)
  const distIndex = path.join(appRoot, 'dist', 'index.html')
  const inputs = []
  for (const rel of SOURCE_INPUTS) walk(path.join(appRoot, rel), inputs)
  for (const rel of ROOT_SOURCE_INPUTS) walk(path.join(repoRoot, rel), inputs)

  if (!inputs.length) {
    findings.push({
      app,
      level: 'error',
      message: `${app} 找不到任何源码输入（app 目录是否改名？）`,
        detail: `期望存在：${[...SOURCE_INPUTS, ...ROOT_SOURCE_INPUTS].join(' / ')}`,
    })
    continue
  }

  if (!fs.existsSync(distIndex)) {
    findings.push({
      app,
      level: allowMissing ? 'skip' : 'error',
      message: `${app}/dist/index.html 不存在`,
      detail: `先构建：cd ${app} && ./node_modules/.bin/vite build`,
    })
    continue
  }

  const distMtime = fs.statSync(distIndex).mtimeMs
  const newest = inputs.reduce((a, b) => (b.mtimeMs > a.mtimeMs ? b : a), inputs[0])

  if (newest.mtimeMs > distMtime) {
    const lagSec = Math.round((newest.mtimeMs - distMtime) / 1000)
    findings.push({
      app,
      level: 'error',
      message: `${app} 的 dist 落后于源码（产物过期，镜像会打进旧前端）`,
      detail: `最新源码 ${path.relative(repoRoot, newest.path)} 比 dist/index.html 新 ${lagSec}s；先执行 cd ${app} && ./node_modules/.bin/vite build`,
    })
    continue
  }

  findings.push({
    app,
    level: 'ok',
    message: `${app} 的 dist 不早于源码`,
    detail: `源码最新 ${path.relative(repoRoot, newest.path)} @ ${new Date(newest.mtimeMs).toISOString()}；dist/index.html @ ${new Date(distMtime).toISOString()}`,
  })
}

const errors = findings.filter((f) => f.level === 'error')
const skips = findings.filter((f) => f.level === 'skip')

if (json) {
  console.log(JSON.stringify({ apps: APPS.length, errors: errors.length, skips: skips.length, findings }, null, 2))
} else {
  console.log('MOGO 前端产物新鲜度校验（Dist Fresh）')
  console.log('='.repeat(60))
  for (const f of findings) {
    const tag = f.level === 'error' ? '[error]' : f.level === 'skip' ? '[skip] ' : '[ok]   '
    console.log(`${tag} ${f.message}`)
    if (f.detail) console.log(`        ${f.detail}`)
  }
  console.log(`\n汇总：error ${errors.length}，skip ${skips.length}，ok ${findings.length - errors.length - skips.length}`)
  console.log('说明：error 指 dist 比源码旧/缺失，此时用 MOGO_PREBUILT_DIST=true 构建镜像会打进旧前端。')
}

process.exit(reportOnly ? 0 : errors.length ? 1 : 0)
