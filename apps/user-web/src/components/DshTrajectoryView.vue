<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { launchDshNativeTrajectory } from '../api/dshPlugins'
import { localizePluginUiUrl } from '../platform'
import { t, useLocale } from '../composables/i18n'
import type { RuntimeMessage } from '../composables/useChatRuntimeStore'

// Native DSH trajectory view embedded in an isolated-origin iframe. The host keeps
// the pane tabs, while the official DSH client renders the read-only trajectory.
// The legacy Vue trajectory stays available as an explicit fallback.

const props = defineProps<{
  conversationId: string
  messages: RuntimeMessage[]
}>()

const emit = defineEmits<{ (e: 'fallback', visible: boolean): void }>()

const SessionTrajectoryView = defineAsyncComponent(() => import('../features/execution-v3/components/SessionTrajectoryView.vue'))

const READY_TIMEOUT_MS = 25_000
const { locale } = useLocale()
const state = ref<'loading' | 'booting' | 'ready' | 'error'>('loading')
const frameUrl = ref('')
const launchOrigin = ref('')
const failureCode = ref('')
const showLegacy = ref(false)
const frame = ref<HTMLIFrameElement | null>(null)
const theme = ref<'light' | 'dark'>(currentTheme())

let revision = 0
let timer: ReturnType<typeof setTimeout> | null = null
let mounted = true
let themeObserver: MutationObserver | null = null

const busy = computed(() => !showLegacy.value && (state.value === 'loading' || state.value === 'booting'))

function currentTheme(): 'light' | 'dark' {
  const scheme = typeof document !== 'undefined' ? document.documentElement.style.colorScheme : ''
  if (scheme === 'dark' || scheme === 'light') return scheme
  if (typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches) return 'dark'
  return 'light'
}

function clearTimer() {
  if (timer !== null) { clearTimeout(timer); timer = null }
}

function retry() {
  showLegacy.value = false
  emit('fallback', false)
  void load()
}

function openLegacy() {
  clearTimer()
  revision += 1
  showLegacy.value = true
  emit('fallback', true)
}

async function load() {
  const current = ++revision
  clearTimer()
  state.value = 'loading'
  failureCode.value = ''
  frameUrl.value = ''
  launchOrigin.value = ''
  if (!props.conversationId) {
    state.value = 'error'
    failureCode.value = 'missing_conversation'
    return
  }
  try {
    const { url } = await launchDshNativeTrajectory(props.conversationId)
    if (current !== revision || !mounted) return
    if (!url || new URL(url).origin === window.location.origin) throw new Error('native_trajectory_origin_invalid')
    const target = new URL(url)
    target.searchParams.set('locale', locale.value)
    target.searchParams.set('theme', theme.value)
    launchOrigin.value = target.origin
    const localized = await localizePluginUiUrl(target.toString())
    if (current !== revision || !mounted) return
    frameUrl.value = localized
    state.value = 'booting'
    timer = setTimeout(() => {
      timer = null
      if (current === revision && state.value === 'booting') {
        state.value = 'error'
        failureCode.value = 'native_trajectory_timeout'
      }
    }, READY_TIMEOUT_MS)
  } catch (error) {
    if (current !== revision || !mounted) return
    state.value = 'error'
    failureCode.value = error instanceof Error && error.message ? error.message : 'native_trajectory_unavailable'
  }
}

function onMessage(event: MessageEvent) {
  if (event.source !== frame.value?.contentWindow) return
  if (!frameUrl.value) return
  const allowed = new Set<string>()
  try {
    allowed.add(new URL(frameUrl.value).origin)
    if (launchOrigin.value) allowed.add(launchOrigin.value)
  } catch { return }
  if (!allowed.has(event.origin)) return
  const data = event.data
  if (!data || typeof data !== 'object' || data.type !== 'movo:native-trajectory') return
  if (data.phase === 'ready') {
    clearTimer()
    state.value = 'ready'
    return
  }
  if (data.phase === 'error') {
    clearTimer()
    state.value = 'error'
    failureCode.value = typeof data.code === 'string' && data.code ? data.code : 'native_trajectory_failed'
  }
}

watch(() => props.conversationId, () => { if (!showLegacy.value) void load() })
watch([locale, theme], () => { if (!showLegacy.value) void load() })

onMounted(() => {
  mounted = true
  window.addEventListener('message', onMessage)
  themeObserver = new MutationObserver(() => {
    const next = currentTheme()
    if (next !== theme.value) theme.value = next
  })
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['style', 'class'] })
  void load()
})

onBeforeUnmount(() => {
  mounted = false
  revision += 1
  clearTimer()
  window.removeEventListener('message', onMessage)
  themeObserver?.disconnect()
  themeObserver = null
})
</script>

<template>
  <div class="mg-dsh-trajectory" :aria-busy="busy">
    <template v-if="showLegacy">
      <div class="mg-dsh-trajectory__bar">
        <span class="mg-dsh-trajectory__title">{{ t('chat.view.trajectory') }}</span>
        <button type="button" class="mg-dsh-trajectory__link" @click="retry">
          {{ t('chat.trajectory.use_native') }}
        </button>
      </div>
      <div class="mg-dsh-trajectory__legacy-body">
        <SessionTrajectoryView :messages="props.messages" />
      </div>
    </template>
    <template v-else>
      <div v-if="state === 'error'" class="mg-dsh-trajectory__status" role="alert">
        <p class="mg-dsh-trajectory__title">{{ t('chat.trajectory.unavailable') }}</p>
        <p class="mg-dsh-trajectory__detail">{{ failureCode }}</p>
        <div class="mg-dsh-trajectory__actions">
          <button type="button" class="mg-dsh-trajectory__btn" @click="load">{{ t('chat.trajectory.retry') }}</button>
          <button type="button" class="mg-dsh-trajectory__btn mg-dsh-trajectory__btn--ghost" @click="openLegacy">
            {{ t('chat.trajectory.use_legacy') }}
          </button>
        </div>
      </div>
      <div v-else-if="state === 'loading'" class="mg-dsh-trajectory__status" role="status">
        <span class="mg-dsh-trajectory__spinner" aria-hidden="true" />
        <span>{{ t('chat.trajectory.loading') }}</span>
      </div>
      <iframe
        v-if="frameUrl"
        v-show="state !== 'error'"
        ref="frame"
        class="mg-dsh-trajectory__frame"
        :src="frameUrl"
        :title="t('chat.view.trajectory')"
        sandbox="allow-scripts allow-same-origin allow-forms allow-downloads"
        referrerpolicy="no-referrer"
      />
      <div v-if="state === 'booting'" class="mg-dsh-trajectory__status mg-dsh-trajectory__status--overlay" role="status">
        <span class="mg-dsh-trajectory__spinner" aria-hidden="true" />
        <span>{{ t('chat.trajectory.loading') }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.mg-dsh-trajectory {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  width: 100%;
  background: var(--mg-bg-surface);
}
.mg-dsh-trajectory__frame {
  display: block;
  flex: 1 1 auto;
  width: 100%;
  height: 100%;
  min-height: 0;
  border: 0;
  background: var(--mg-bg-surface);
}
.mg-dsh-trajectory__status {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--mg-space-3);
  padding: var(--mg-space-6);
  color: var(--mg-text-2);
  font-size: var(--mg-font-size-sm);
  text-align: center;
}
.mg-dsh-trajectory__status--overlay {
  position: absolute;
  inset: 0;
  background: var(--mg-bg-surface);
}
.mg-dsh-trajectory__title {
  margin: 0;
  color: var(--mg-text-1);
  font-size: var(--mg-font-size-sm);
  font-weight: var(--mg-weight-semibold);
}
.mg-dsh-trajectory__detail {
  margin: 0;
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
  word-break: break-all;
}
.mg-dsh-trajectory__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--mg-space-2);
}
.mg-dsh-trajectory__btn {
  height: 32px;
  padding: 0 var(--mg-space-4);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-md);
  background: var(--mg-bg-surface);
  color: var(--mg-text-1);
  font-size: var(--mg-font-size-sm);
  cursor: pointer;
}
.mg-dsh-trajectory__btn:hover { background: var(--mg-bg-surface-hover); }
.mg-dsh-trajectory__btn--ghost { color: var(--mg-brand-text); border-color: var(--mg-brand-soft-border); }
.mg-dsh-trajectory__link {
  margin-left: auto;
  border: 0;
  background: transparent;
  color: var(--mg-brand-text);
  font-size: var(--mg-font-size-xs);
  cursor: pointer;
}
.mg-dsh-trajectory__link:hover { text-decoration: underline; }
.mg-dsh-trajectory__spinner {
  width: 18px;
  height: 18px;
  border: 2px solid var(--mg-border);
  border-top-color: var(--mg-brand);
  border-radius: 50%;
  animation: mg-dsh-trajectory-spin 0.8s linear infinite;
}
.mg-dsh-trajectory__bar {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--mg-space-2);
  padding: var(--mg-space-2) var(--mg-space-4);
  border-bottom: 1px solid var(--mg-border);
  background: var(--mg-bg-surface);
}
.mg-dsh-trajectory__legacy-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
}
@keyframes mg-dsh-trajectory-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .mg-dsh-trajectory__spinner { animation-duration: 2.4s; }
}
</style>
