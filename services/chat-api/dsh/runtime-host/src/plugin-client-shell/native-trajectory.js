window.__ModuleLoader__.load({
  id: 'movo-native-trajectory-shell',
  factory(require) {
    return {
      inject: ['sessions', 'uiWorkspace', 'theme', 'locale'],
      apply(ctx) {
        // The native surface is read-only, but the official theme/locale setters
        // persist through their settings hosts. Give each runtime a local-only
        // host before applying the URL preferences so no settings/mutate RPC is
        // attempted; adopt() sees no durable value and cannot revert the choice.
        const isolateSettingsHost = (runtime) => {
          try {
            const host = runtime && runtime.host
            if (!host || typeof host.getSnapshot !== 'function') return false
            const local = new Proxy(host, {
              get(target, property) {
                if (property === 'set' || property === 'mutate') return () => Promise.resolve(true)
                if (property === 'getSnapshot') {
                  return () => {
                    const snapshot = target.getSnapshot()
                    return snapshot && typeof snapshot === 'object' ? { ...snapshot, value: undefined } : snapshot
                  }
                }
                const value = Reflect.get(target, property, target)
                return typeof value === 'function' ? value.bind(target) : value
              },
            })
            runtime.host = local
            // LocaleRuntime's settings subscription captures the original
            // settings host in its closure (adopt(host)), so replacing host
            // alone is not enough: a late settings load would revert the URL
            // language. The native surface always follows the URL preference,
            // so disable durable-settings adoption for both runtimes.
            if (runtime.host === local && typeof runtime.adopt === 'function') {
              runtime.adopt = () => {}
            }
            return runtime.host === local
          } catch (_) {
            return false
          }
        }
        const params = new URLSearchParams(location.search)
        const sessionId = params.get('session') || ''
        const theme = params.get('theme')
        if (theme === 'light' || theme === 'dark') {
          document.documentElement.style.colorScheme = theme
          document.documentElement.dataset.theme = theme
          if (isolateSettingsHost(ctx.theme)) {
            try { ctx.theme?.setTheme?.(theme) } catch (_) {}
          }
        }
        const locale = params.get('locale')
        if (locale === 'zh' || locale === 'en') {
          document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en'
          if (isolateSettingsHost(ctx.locale)) {
            try { ctx.locale?.setLocale?.(locale) } catch (_) {}
          }
        }
        const post = (payload) => {
          try { parent.postMessage({ type: 'movo:native-trajectory', ...payload }, '*') } catch (_) {}
        }
        const fail = (code, message) => post({ phase: 'error', code, message: message || code })

        document.documentElement.dataset.movoNativeSurface = 'trajectory'
        const style = document.createElement('style')
        style.dataset.movoNativeStyle = ''
        style.textContent = [
          'html[data-movo-native-surface="trajectory"],',
          'html[data-movo-native-surface="trajectory"] body,',
          'html[data-movo-native-surface="trajectory"] #root {',
          '  height: 100%; margin: 0; overflow: hidden; background: transparent;',
          '}',
          'html[data-movo-native-surface="trajectory"] [data-composer-seat],',
          'html[data-movo-native-surface="trajectory"] [data-composer-dock],',
          'html[data-movo-native-surface="trajectory"] [data-queue-dock],',
          'html[data-movo-native-surface="trajectory"] [data-shell-bottom],',
          'html[data-movo-native-surface="trajectory"] [data-shell-overlay],',
          'html[data-movo-native-surface="trajectory"] [data-shell-leading],',
          'html[data-movo-native-surface="trajectory"] [data-sidebar-mask] {',
          '  display: none !important;',
          '}',
          'html[data-movo-native-surface="trajectory"] header[data-window-drag] {',
          // Keep the header's inline size observable so the official tab strip
          // does not collapse the trajectory tab into the overflow menu, while
          // still taking no space in the embedded surface.
          '  height: 0 !important; min-height: 0 !important; max-height: 0 !important;',
          '  padding: 0 !important; margin: 0 !important; border: 0 !important;',
          '  overflow: hidden !important; opacity: 0 !important; pointer-events: none !important;',
          '}',
          'html[data-movo-native-surface="trajectory"] [data-movo-native-frame] {',
          '  grid-template-columns: 0 minmax(0, 1fr) 0 !important;',
          '}',
          'html[data-movo-native-surface="trajectory"] [data-movo-native-frame] > :not([data-movo-native-main]) {',
          '  display: none !important;',
          '}',
          // The full DSH client mounts product onboarding as a body portal and
          // marks #root inert. This embedded surface is read-only, so it cannot
          // persist the acknowledgement; hide those onboarding dialogs and
          // release the inert state below so the trajectory stays interactive.
          'html[data-movo-native-surface="trajectory"] body > div[role="presentation"]:has([role="dialog"]) {',
          '  display: none !important;',
          '}',
        ].join('\n')
        document.head.appendChild(style)

        const findFrame = (content) => {
          const overlay = document.querySelector('[data-shell-overlay]')
          if (overlay?.parentElement && overlay.parentElement.contains(content)) return overlay.parentElement
          let node = content
          while (node) {
            const parent = node.parentElement
            if (parent && (parent.querySelector(':scope > [data-shell-overlay]') || parent.querySelector(':scope > [data-shell-bottom]'))) return parent
            node = parent
          }
          return null
        }
        const markFrame = () => {
          const content = document.querySelector('[data-conversation-content]')
          if (!content) return
          const frame = findFrame(content)
          if (!frame) return
          frame.setAttribute('data-movo-native-frame', '')
          let node = content
          while (node && node.parentElement !== frame) node = node.parentElement
          if (node && node !== frame) node.setAttribute('data-movo-native-main', '')
        }
        const clearOnboardingInert = () => {
          const root = document.getElementById('root')
          if (root && root.inert) root.inert = false
        }
        const observer = new MutationObserver(() => {
          clearOnboardingInert()
          markFrame()
        })
        observer.observe(document.documentElement, {
          childList: true,
          subtree: true,
          attributes: true,
          attributeFilter: ['inert'],
        })

        const waitFor = (predicate, timeoutMs) => new Promise((resolve) => {
          const started = Date.now()
          const tick = () => {
            let value
            try { value = predicate() } catch (_) { value = null }
            if (value) { resolve(value); return }
            if (Date.now() - started >= timeoutMs) { resolve(null); return }
            setTimeout(tick, 100)
          }
          tick()
        })

        const findTrajectoryTab = () => {
          const tabs = document.querySelectorAll('[data-conversation-tabs] button[role="tab"]')
          for (const tab of tabs) {
            const label = (tab.textContent || '').trim().toLowerCase()
            if (label.includes('\u8f68\u8ff9') || label.includes('trajectory')) return tab
          }
          return null
        }

        const start = async () => {
          if (!sessionId) { fail('missing_session', 'session id is required'); return }
          clearOnboardingInert()
          try { await ctx.sessions.refresh?.() } catch (_) {}
          try { ctx.uiWorkspace.openSession(sessionId) } catch (error) {
            fail('open_session_failed', error instanceof Error ? error.message : String(error))
            return
          }
          const tab = await waitFor(() => {
            const content = document.querySelector(`[data-conversation-content][data-conversation-session="${CSS.escape(sessionId)}"]`)
            if (!content) return null
            return findTrajectoryTab()
          }, 20000)
          if (!tab) {
            fail('trajectory_tab_unavailable', 'native trajectory view is not available for this session')
            return
          }
          markFrame()
          tab.click()
          const selected = await waitFor(() => {
            const active = document.querySelector('[data-conversation-tabs] button[role="tab"][aria-selected="true"]')
            if (!active) return null
            const label = (active.textContent || '').trim().toLowerCase()
            if (!label.includes('\u8f68\u8ff9') && !label.includes('trajectory')) return null
            return active
          }, 10000)
          if (!selected) {
            fail('trajectory_view_unstable', 'native trajectory view could not be activated')
            return
          }
          markFrame()
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
          post({ phase: 'ready', sessionId })
        }
        start()
      },
    }
  },
})
