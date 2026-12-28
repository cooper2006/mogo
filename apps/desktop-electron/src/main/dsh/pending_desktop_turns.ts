// Cancellation must target preparation until the native send is issued.
// After dispatch, let DSH handle cancellation as usual.
export class PendingDesktopTurns {
  private readonly pending = new Map<string, { controller: AbortController; done: Promise<void>; released: boolean }>()

  async run<T>(id: string, prepare: (signal: AbortSignal, release: () => boolean) => Promise<T>): Promise<T> {
    if (this.pending.has(id)) throw new Error('Desktop turn preparation already in progress')
    const controller = new AbortController()
    let finish!: () => void
    const done = new Promise<void>(resolve => { finish = resolve })
    const entry = { controller, done, released: false }
    this.pending.set(id, entry)
    // 取消语义：pending 覆盖到 native /send 真正发出（release()）。prepare 可以
    // 在发出前主动 release（比如 epoch 变化放弃发送），之后 cancel 走常规路径。
    const release = (): boolean => {
      if (entry.released) return false
      entry.released = true
      if (this.pending.get(id) === entry) this.pending.delete(id)
      return true
    }
    try {
      return await prepare(controller.signal, release)
    } finally {
      release()
      finish()
    }
  }

  async cancel(id: string) {
    const entry = this.pending.get(id)
    if (!entry) return false
    entry.controller.abort()
    await entry.done
    return true
  }

  clear() {
    for (const { controller } of this.pending.values()) controller.abort()
    this.pending.clear()
  }
}
