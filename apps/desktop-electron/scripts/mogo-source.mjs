import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/** Resolve only this MOGO checkout or an explicitly supplied source checkout. */
export function resolveMogoSource() {
  const root = resolve(process.env.MOGO_SOURCE_DIR || fileURLToPath(new URL('../../..', import.meta.url)))
  for (const path of ['apps/user-web/package.json', 'services/chat-api/dsh/runtime-host/package.json']) {
    if (!existsSync(resolve(root, path))) throw new Error(`Invalid MOGO source: missing ${path}`)
  }
  return root
}
