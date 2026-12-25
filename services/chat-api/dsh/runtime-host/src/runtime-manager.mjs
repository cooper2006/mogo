import { randomUUID } from 'node:crypto'
import { rm } from 'node:fs/promises'
import { KernelRuntime } from './kernel-runtime.mjs'
import { normalizeModelProfile } from './model-profile.mjs'
import { RuntimeIdleReaper } from './runtime-idle-reaper.mjs'
import { SharedOperation } from './shared-operation.mjs'
import { checkHostStartup } from './host-startup-check.mjs'

export class RuntimeManager {
  #runtimes = new Map()
  #creation = new SharedOperation()
  #isolationOwners = new Map()

  #leases = new Map()
  #reaper

  constructor({ storageRoot, idleMs = 900_000, readIdleMs }) {
    // Child lifetime belongs exclusively to its supervising pool.
    if (process.env.MOGO_DSH_PLUGIN_CHILD !== '1') {
      this.#reaper = new RuntimeIdleReaper({
        idleMs, readIdleMs,
        canRetire: ({ runtime }) => runtime.canRetire(),
        onIdle: ({ runtime }) => this.dispose(runtime.runtimeId),
      })
    }
    this.storageRoot = storageRoot
  }

  async probe() {
    await checkHostStartup(this.storageRoot)
  }

  async create(body, options = {}) {
    return this.#creation.run(body.isolationKey, () => this.#create(body, options))
  }

  async #create({ isolationKey, profileVersion, modelProfile, desktopNative }, options = {}) {
    if (this.#isolationOwners.has(isolationKey)) {
      throw new Error(`isolation key already has a runtime: ${isolationKey}`)
    }
    const runtimeId = randomUUID()
    const runtime = new KernelRuntime({
      runtimeId,
      isolationKey,
      profileVersion,
      storageRoot: this.storageRoot,
      modelProfile: normalizeModelProfile(modelProfile, profileVersion),
      desktopNative,
      invokeDeferredTool: options.invokeDeferredTool,
    })
    // Claim the isolation key *before* the async start so two concurrent
    // creates cannot both pass the check above: the second sees the owner
    // entry and fails fast with "already has a runtime" instead of forking
    // a second kernel for the same isolation key. Roll both registrations
    // back if the start itself fails.
    this.#runtimes.set(runtimeId, runtime)
    this.#isolationOwners.set(isolationKey, runtimeId)
    try {
      await runtime.start()
    } catch (error) {
      // A failed initialization must not leave services alive or poison retries.
      this.#runtimes.delete(runtimeId)
      this.#isolationOwners.delete(isolationKey)
      await runtime.dispose().catch(() => {})
      throw error
    }
    if (this.#reaper) {
      const lease = { runtime }
      this.#leases.set(runtimeId, lease)
      this.#reaper.add(lease)
    }
    return runtime
  }

  get(runtimeId) {
    const runtime = this.#runtimes.get(runtimeId)
    if (runtime === undefined) throw new Error(`runtime not found: ${runtimeId}`)
    const lease = this.#leases.get(runtimeId)
    if (lease !== undefined) this.#reaper.touch(lease)
    return runtime
  }

  // Non-throwing lookup for the cross-replica probes (§12.4): a replica that
  // does not hold the runtime must be able to answer "owned: false" /
  // "seed: null" instead of raising.
  findByRuntimeId(runtimeId) {
    return this.#runtimes.get(runtimeId)
  }

  findByIsolation(isolationKey) {
    const runtimeId = this.#isolationOwners.get(isolationKey)
    const runtime = runtimeId === undefined ? undefined : this.#runtimes.get(runtimeId)
    if (runtime !== undefined) {
      const lease = this.#leases.get(runtimeId)
      if (lease !== undefined) this.#reaper.touch(lease)
    }
    return runtime
  }

  describe(runtime) {
    return {
      runtimeId: runtime.runtimeId,
      isolationKey: runtime.isolationKey,
      profileVersion: runtime.profileVersion,
      modelInstanceId: runtime.modelProfile?.modelInstanceId ?? runtime.modelInstanceId,
    }
  }

  async handle(runtimeId, request, action) {
    const runtime = this.get(runtimeId)
    const lease = this.#leases.get(runtimeId)
    if (!lease) return action(runtime)
    return this.#reaper.forward(lease, request, () => action(runtime))
  }

  async sweep(now) {
    await this.#reaper?.sweep(now)
  }

  async exportCompletedSeed(runtimeId, sessionId, side) {
    return this.handle(runtimeId, { method: 'POST' }, runtime => runtime.exportCompletedSeed(sessionId, side))
  }

  async dispose(runtimeId, { purge = false } = {}) {
    const runtime = this.get(runtimeId)
    if (purge && !runtime.isolationKey.startsWith('plugin-install-validation:')) {
      throw new Error('only plugin validation runtimes may be purged')
    }
    this.#reaper?.delete(this.#leases.get(runtimeId))
    this.#leases.delete(runtimeId)
    this.#runtimes.delete(runtimeId)
    this.#isolationOwners.delete(runtime.isolationKey)
    await runtime.dispose()
    if (purge) await rm(runtime.storageRoot, { recursive: true, force: true })
  }

  async disposeAll() {
    this.#reaper?.stop()
    await this.#creation.drain()
    for (const runtimeId of [...this.#runtimes.keys()]) await this.dispose(runtimeId)
  }

  inventory() {
    return [...this.#runtimes.values()].map(runtime => this.describe(runtime))
  }

  // R1 drain support: aggregate in-flight turns across all runtimes.
  activeSessionCount() {
    let total = 0
    for (const runtime of this.#runtimes.values()) total += runtime.activeSessionCount()
    return total
  }

  async whenSessionsIdle(options) {
    // Poll until every runtime reports zero busy sessions, or the caller's
    // timeout elapses. All runtimes share the same poll interval.
    const deadline = Date.now() + (options?.timeoutMs ?? 60_000)
    while (this.activeSessionCount() > 0) {
      if (Date.now() >= deadline) return false
      await new Promise(resolve => setTimeout(resolve, options?.intervalMs ?? 200))
    }
    return true
  }
}
