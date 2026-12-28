import { execFile } from 'node:child_process'
import { realpath } from 'node:fs/promises'
import { promisify } from 'node:util'

const runFile = promisify(execFile)
const queues = new Map<string, Promise<void>>()

export type GitRunner = (root: string, args: string[]) => Promise<string>

/** Serialize Git mutations across raw roots, subdirectories, and symlink aliases of one repository. */
export async function canonicalWorkspaceRoot(root: string, runner?: GitRunner): Promise<string> {
  try {
    const normalized = await realpath(root)
    const output = runner
      ? await runner(normalized, ['rev-parse', '--show-toplevel'])
      : (await runFile('git', ['--no-pager', 'rev-parse', '--show-toplevel'], { cwd: normalized, encoding: 'utf8', windowsHide: true })).stdout
    const top = output.trim()
    if (!top) return normalized
    try { return await realpath(top) } catch { return top }
  } catch {
    return root
  }
}

export async function withWorkspaceGitLock<T>(root: string, task: () => Promise<T>, runner?: GitRunner): Promise<T> {
  const key = await canonicalWorkspaceRoot(root, runner)
  const previous = queues.get(key) ?? Promise.resolve()
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const next = previous.then(() => gate)
  queues.set(key, next)
  await previous
  try { return await task() }
  finally {
    release()
    if (queues.get(key) === next) queues.delete(key)
  }
}
