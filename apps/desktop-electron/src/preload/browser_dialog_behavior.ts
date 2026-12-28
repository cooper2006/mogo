export function installBrowserDialogBehavior(): void {
  const win = window as any
  if (win.__MOGO_DIALOG_INSTALLED__) return
  Object.defineProperty(win, '__MOGO_DIALOG_INSTALLED__', { value: true, configurable: false })

  const request = win.__MOGO_DIALOG_REQUEST__ as
    | ((type: string, message: string, value: string) => { accepted: boolean; text: string })
    | undefined
  const notifyPrint = win.__MOGO_PRINT_REQUEST__ as (() => unknown) | undefined

  // Sandboxed frames block modal dialogs (HTML "allow-modals" permission). Do not
  // override prompt() or beforeunload there, so sandboxed iframes keep Chromium semantics.
  const modalDialogsAllowed = !win.__MOGO_FRAME_SANDBOXED__

  if (typeof request === 'function' && modalDialogsAllowed) {
    window.prompt = (message = '', value = '') => {
      const result = request('prompt', String(message), String(value))
      return result?.accepted ? result.text : null
    }
  }

  // Prevent OS print modals from freezing renderer JS execution during automation
  // while preserving standard beforeprint / afterprint DOM lifecycle listeners.
  window.print = () => {
    const emitPrintEvent = (name: string) => {
      try {
        if (typeof window.dispatchEvent === 'function' && typeof Event === 'function') {
          window.dispatchEvent(new Event(name))
        }
      } catch {
        // Ignore custom listener errors so print never blocks control flow.
      }
    }
    emitPrintEvent('beforeprint')
    try { notifyPrint?.() } catch {}
    emitPrintEvent('afterprint')
  }

  if (typeof request !== 'function' || !modalDialogsAllowed) return

  // Resolve cancellation intent before it reaches Electron's irreversible,
  // synchronous will-prevent-unload default. The original navigation stays
  // pending: no URL replay, lost POST body, or blanket navigation bypass.
  const decisions = new WeakMap<BeforeUnloadEvent, () => boolean>()
  window.addEventListener('beforeunload', (event) => {
    if (!event.isTrusted) return
    let accepted: boolean | undefined
    const decide = () => {
      if (accepted === undefined) {
        accepted = navigator.userActivation.hasBeenActive
          ? Boolean(request('beforeunload', '', '')?.accepted)
          : true
      }
      return accepted
    }
    decisions.set(event, decide)
    const prevent = event.preventDefault.bind(event)
    Object.defineProperty(event, 'preventDefault', {
      configurable: true,
      value: () => {
        if (!decide()) prevent()
      },
    })
    let value = ''
    Object.defineProperty(event, 'returnValue', {
      configurable: true,
      get: () => value,
      set: (next) => {
        value = String(next)
        if (value !== '' && !decide()) prevent()
      },
    })
  }, { capture: true })

  const descriptor = Object.getOwnPropertyDescriptor(Window.prototype, 'onbeforeunload')
    || Object.getOwnPropertyDescriptor(window, 'onbeforeunload')
  if (descriptor?.set && descriptor.get) {
    let original: any = null
    Object.defineProperty(window, 'onbeforeunload', {
      configurable: true,
      get: () => original,
      set: (handler) => {
        original = handler
        descriptor.set!.call(
          window,
          typeof handler === 'function'
            ? function (event: BeforeUnloadEvent) {
                const result = handler.call(window, event)
                if (result !== undefined && result !== null && decisions.get(event)?.()) return undefined
                return result
              }
            : handler,
        )
      },
    })
  }
}