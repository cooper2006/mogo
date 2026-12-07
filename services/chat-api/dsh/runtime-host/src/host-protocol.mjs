import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const installedDshVersion = require('@deepseek-ai/dsh/package.json').version
const lockedDshVersion = require('../package.json').dependencies['@deepseek-ai/dsh']

export const ASKAI_DSH_HOST_PROTOCOL_VERSION = 'askai.dsh-host.v1'
// 内核握手版本是发布契约（compatibility-matrix.yaml 的 active_release.dsh_release_train），
// 因此写成字面量供 check_dsh_upgrade_contract.py 静态校验；运行时仍用安装/锁定版本
// 交叉核对（见 runtimeHealth.ok），列车漂移会在 /health 上直接暴露。
export const ASKAI_DSH_KERNEL_VERSION = '0.2.3-alpha.4'
export const ASKAI_DSH_READY_EVENT = 'askai-dsh-runtime-ready'

export const HOST_STATES = Object.freeze({
  ready: 'ready',
  draining: 'draining',
})

export function runtimeHealth(inventory, instanceId = '', state = HOST_STATES.ready) {
  return {
    ok: installedDshVersion === lockedDshVersion && lockedDshVersion === ASKAI_DSH_KERNEL_VERSION,
    kernel: 'dsh',
    version: ASKAI_DSH_KERNEL_VERSION,
    lockedVersion: lockedDshVersion,
    protocolVersion: ASKAI_DSH_HOST_PROTOCOL_VERSION,
    instanceId: instanceId || process.env.DSH_INSTANCE_ID || '',
    state,
    runtimes: inventory,
  }
}
