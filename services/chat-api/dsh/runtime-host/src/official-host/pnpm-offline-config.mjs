import { existsSync, readdirSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'

function hasEntries(directory) {
  try {
    return readdirSync(directory).length > 0
  } catch {
    // 目录不存在或不可读一律按"离线库为空"处理：宁可走在线安装，也不要一装就失败。
    return false
  }
}

export function packageManagerEnvironment(parent = process.env) {
  const environment = { ...parent }
  const root = resolve(parent.MOGO_OFFLINE_PACKAGE_ROOT || '/offline-packages')
  if (!existsSync(root) || !statSync(root).isDirectory()) return environment
  const storeDir = join(root, 'pnpm')
  environment.pnpm_config_store_dir = storeDir
  environment.pnpm_config_cache_dir = join(root, 'pnpm-cache')
  environment.pnpm_config_prefer_offline = 'true'
  // `offline-only` 只表达部署方希望断网运行；真正的严格离线还要求离线库里已有包。
  // 库为空时强制 offline 会让每个安装都以 ENOTCACHED 失败，所以两者同时满足才开。
  environment.pnpm_config_offline = existsSync(join(root, 'offline-only')) && hasEntries(storeDir)
    ? 'true'
    : 'false'
  return environment
}
