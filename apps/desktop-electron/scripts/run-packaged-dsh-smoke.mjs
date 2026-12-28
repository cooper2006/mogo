import { access, readdir, readFile, stat } from 'node:fs/promises'
import { spawn } from 'node:child_process'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(fileURLToPath(new URL('..', import.meta.url)))

async function exists(path) {
  try { await access(path); return true } catch { return false }
}

async function macExecutable(release) {
  const directories = await readdir(release)
  const candidates = []
  for (const directory of directories.filter(name => name.startsWith('mac'))) {
    const base = resolve(release, directory)
    let entries
    try { entries = await readdir(base, { withFileTypes: true }) } catch { continue }
    for (const entry of entries) {
      if (!entry.isDirectory() || !entry.name.endsWith('.app')) continue
      const contents = resolve(base, entry.name, 'Contents')
      let executableName = entry.name.slice(0, -4)
      try {
        const plist = await readFile(resolve(contents, 'Info.plist'), 'utf8')
        const match = plist.match(/<key>CFBundleExecutable<\/key>\s*<string>([^<]+)<\/string>/)
        if (match?.[1]) executableName = match[1].trim()
      } catch {}
      const candidate = resolve(contents, 'MacOS', executableName)
      if (await exists(candidate)) candidates.push(candidate)
    }
  }
  // readdir 顺序在不同文件系统上不保证稳定；多个 mac* 构建目录并存时选最新产物。
  const dated = await Promise.all(candidates.map(async path => ({ path, mtime: (await stat(path)).mtimeMs })))
  dated.sort((a, b) => b.mtime - a.mtime)
  return dated[0]?.path ?? null
}

async function executable() {
  const release = resolve(root, 'release')
  if (process.platform === 'darwin') {
    const candidate = await macExecutable(release)
    if (candidate) return candidate
  }
  const candidates = process.platform === 'win32'
    ? [resolve(release, 'win-unpacked', '墨攻.exe'), resolve(release, 'win-unpacked', 'MOGO.exe')]
    : [
        resolve(release, 'linux-unpacked', '墨攻'),
        resolve(release, 'linux-unpacked', 'mogo'),
        resolve(release, 'linux-unpacked', 'MOGO'),
      ]
  for (const candidate of candidates) if (await exists(candidate)) return candidate
  throw new Error('packaged 墨攻 executable was not found; run electron-builder --dir first')
}

const binary = await executable()
const child = spawn(binary, ['--dsh-runtime-smoke'], { stdio: 'inherit' })
// Windows runtime startup has a 120-second allowance; give shutdown time too.
let timedOut = false
const timeout = setTimeout(() => {
  timedOut = true
  child.kill('SIGKILL')
}, 150_000)
const code = await new Promise((resolvePromise, reject) => {
  child.once('error', reject)
  child.once('exit', resolvePromise)
})
clearTimeout(timeout)
if (code !== 0) throw new Error(timedOut
  ? 'packaged DSH Runtime smoke exceeded 150 seconds'
  : `packaged DSH Runtime smoke exited with ${code}`)
