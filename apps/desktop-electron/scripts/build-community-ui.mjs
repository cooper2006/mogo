import { spawnSync } from 'node:child_process'
import { resolve } from 'node:path'

import { resolveMogoSource } from './mogo-source.mjs'

const userWeb = resolve(resolveMogoSource(), 'apps/user-web')
const result = spawnSync('npm', ['run', 'build'], {
  cwd: userWeb,
  env: process.env,
  stdio: 'inherit',
  shell: process.platform === 'win32',
})
process.exit(result.status ?? 1)
