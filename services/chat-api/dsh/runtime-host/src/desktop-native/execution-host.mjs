import { posix } from 'node:path'

// A local operator supplies a single approved SSH alias. Never enumerate the
// developer's SSH config or accept SSH options, commands or keys over HTTP.
export function approvedTarget(isolationKey, raw = process.env.MOGO_DESKTOP_SSH_TARGET) {
  if (!raw || !isolationKey.startsWith('desktop:')) return undefined
  const { alias, cwd, fingerprint } = JSON.parse(raw)
  if (typeof alias !== 'string' || !/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$/.test(alias) ||
      typeof cwd !== 'string' || !posix.isAbsolute(cwd) || /[\x00-\x1f]/.test(cwd) ||
      typeof fingerprint !== 'string' || !/^SHA256:[a-zA-Z0-9+/]{43}$/.test(fingerprint)) {
    throw new Error('Invalid desktop SSH target')
  }
  return { host: 'ssh-' + alias, cwd, alias, fingerprint }
}

export function executionHostRows(target) {
  if (!target) return []
  return [
    { id: 'exec-host', name: '@deepseek-ai/dsh-exec-host' },
    { id: 'exec-host-ssh', name: '@deepseek-ai/dsh-exec-host-ssh', config: {
      handle: target.host, host: target.alias, hostKeys: [target.fingerprint],
    } },
    // DSH 0.4 起 dsh-tool-exec-host 并入 dsh-exec-host-policy（list_host /
    // change_host 由策略行注册），且不再有 allowHostSwitch 开关：宿主切换
    // 由 Session 的 allowed hosts 列表限制，见 bindExecutionHost。
    { id: 'exec-host-policy', name: '@deepseek-ai/dsh-exec-host-policy', config: { style: 'switch' } },
  ]
}

export function validateSelection(target, request, presetId) {
  if (!target || presetId !== 'code' || request?.alias !== target.alias || request?.cwd !== target.cwd ||
      request?.fingerprint !== target.fingerprint || request.confirmInstallation !== true) {
    throw new Error('Desktop SSH selection requires confirmation of the configured target')
  }
  return { host: target.host, cwd: target.cwd }
}

export function requireLocalHistory(events) {
  if (events?.some(event => event.type === 'workspace-root/change' && event.data?.host)) {
    throw new Error('Remote history requires fresh execution host authorization')
  }
}

export function resumeSelection(events, target, request, presetId) {
  const selected = events.findLast(event => event.type === 'workspace-root/change')?.data?.host
  if (!selected && request === undefined) return undefined
  const remote = validateSelection(target, request, presetId)
  if (selected?.id !== remote.host || selected.cwd !== remote.cwd) {
    throw new Error('Remote history does not match the approved target')
  }
  return remote
}

/** The selected execution host of a Session, or null while it runs locally. */
export function selectedExecutionHost(ctx, session) {
  const selected = ctx.execHostPolicy.currentHost(session)
  return selected.kind === 'exec-host' ? { host: selected.id, cwd: selected.cwd } : null
}

export async function bindExecutionHost(ctx, agent, remote) {
  const host = { kind: 'exec-host', id: remote.host, cwd: remote.cwd }
  // DSH 0.4：allowed hosts 决定可切换的机器集合，当前机器经 workingDirectory 记录。
  ctx.execHostPolicy.setAllowedHosts(agent.session, [host])
  await ctx.execHostPolicy.setCurrentHost(agent, host)
  const selected = ctx.execHostPolicy.currentHost(agent.session)
  if (selected.kind !== 'exec-host' || selected.id !== remote.host || selected.cwd !== remote.cwd) {
    throw new Error('Remote host or canonical directory differs from the approved target')
  }
}
