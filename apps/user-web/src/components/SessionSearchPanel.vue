<script setup lang="ts">
import { NInput } from 'naive-ui'
import { t } from '../composables/i18n'
import type { SessionSummary } from '../api/sessions'

defineProps<{
  open: boolean
  query: string
  loading: boolean
  didRun: boolean
  hasMore: boolean
  displayItems: SessionSummary[]
  results: SessionSummary[]
  currentSessionId: string | null
  editingSessionId: string | null
  editingSessionTitle: string
  renamingSessionId: string | null
  deletingSessionId: string | null
  trimmedQuery: string
  locale: string
  displaySessionTitle: (session: SessionSummary) => string
  compactSessionTitle: (session: SessionSummary, limit?: number) => string
  sessionNeedsHumanAssistance: (id: string) => boolean
  sessionScheduledIsRunning: (id: string) => boolean
  sessionIsRunning: (id: string) => boolean
  sessionIsUnread: (id: string) => boolean
}>()
const emit = defineEmits<{
  (e: 'update:query', value: string): void
  (e: 'update:editingSessionTitle', value: string): void
  (e: 'edit-title', session: SessionSummary): void
  (e: 'close'): void
  (e: 'new-chat'): void
  (e: 'select', id: string): void
  (e: 'commit-title', session: SessionSummary): void
  (e: 'cancel-title'): void
  (e: 'delete', id: string): void
  (e: 'load-more'): void
}>()
</script>

<template>
  <div
    v-if="open"
    class="absolute inset-0 z-20 flex items-start justify-center mg-veil backdrop-blur-[2px] px-6 pt-20"
    @click.self="emit('close')"
  >
    <div class="w-full max-w-[720px] overflow-hidden rounded-[28px] border mg-border-line mg-surface-bg mg-floating-shadow">
      <div class="flex items-center gap-3 border-b mg-border-subtle px-6 py-5">
        <n-input
          :value="query"
          @update:value="emit('update:query', $event)"
          clearable
          :placeholder="t('app.search.placeholder')"
          size="large"
          class="flex-1"
        />
        <button
          class="shrink-0 rounded-full p-2 mg-text-3 transition-colors mg-hover-subtle mg-hover-text-1"
          @click="emit('close')"
        >
          <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>
        </button>
      </div>
      <div class="max-h-[60vh] overflow-y-auto px-3 py-3 custom-scrollbar">
        <button
          class="mb-3 flex w-full items-center gap-3 rounded-2xl mg-surface-subtle px-5 py-4 text-left mg-text-2 transition-colors mg-hover-subtle"
          @click="emit('new-chat')"
        >
          <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14"/><path d="M5 12h14"/></svg>
          <span class="text-base font-medium">{{ t('app.sidebar.new_chat') }}</span>
        </button>

        <div v-if="!trimmedQuery" class="px-4 py-2 text-xs font-semibold uppercase tracking-[0.12em] mg-text-3">
          {{ t('app.search.recent') }}
        </div>
        <div
          v-else-if="loading && !results.length"
          class="px-4 py-8 text-center text-sm italic mg-text-3"
        >
          {{ t('app.search.searching') }}
        </div>
        <div
          v-else-if="didRun && !results.length"
          class="px-4 py-8 text-center text-sm italic mg-text-3"
        >
          {{ t('app.search.no_results') }}
        </div>

        <div
          v-for="session in displayItems"
          :key="session.id"
          class="group flex w-full items-center gap-3 rounded-2xl px-4 py-3 text-left transition-colors"
          :class="session.id === currentSessionId
            ? 'mg-surface-subtle mg-text-1'
            : 'mg-text-2 mg-hover-subtle'"
          @click="editingSessionId !== session.id && emit('select', session.id)"
          @keydown.enter.prevent="editingSessionId !== session.id && emit('select', session.id)"
          @keydown.space.prevent="editingSessionId !== session.id && emit('select', session.id)"
          role="button"
          tabindex="0"
        >
          <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="shrink-0 mg-text-3"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
          <n-input
            v-if="editingSessionId === session.id"
            :value="editingSessionTitle"
            @update:value="emit('update:editingSessionTitle', $event)"
            size="small"
            class="min-w-0 flex-1"
            :data-session-title-input="session.id"
            :disabled="renamingSessionId === session.id"
            @click.stop
            @dblclick.stop
            @blur="emit('commit-title', session)"
            @keydown.enter.prevent="emit('commit-title', session)"
            @keydown.esc.prevent="emit('cancel-title')"
          />
          <span
            v-else
            class="min-w-0 flex-1 truncate text-base"
            :title="displaySessionTitle(session)"
            @dblclick.stop="emit('edit-title', session)"
          >
            {{ compactSessionTitle(session, 44) }}
          </span>
          <span
            v-if="sessionNeedsHumanAssistance(session.id)"
            class="shrink-0 rounded-full mg-warning-soft px-2 py-0.5 text-[10px] font-semibold mg-warning-text"
            :aria-label="t('app.sidebar.session_needs_assistance')"
            :title="t('app.sidebar.session_needs_assistance')"
          >
            {{ t('app.sidebar.session_needs_assistance_short') }}
          </span>
          <span
            v-else-if="sessionScheduledIsRunning(session.id)"
            class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full mg-brand-soft mg-brand-text"
            :aria-label="t('定时任务正在运行')"
            :title="t('定时任务正在运行')"
          >
            <svg viewBox="0 0 24 24" class="h-3.5 w-3.5 animate-pulse" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
          </span>
          <span
            v-else-if="sessionIsRunning(session.id)"
            class="h-2 w-2 shrink-0 rounded-full mg-brand-dot animate-pulse"
            :aria-label="t('app.sidebar.session_running')"
            :title="t('app.sidebar.session_running')"
          ></span>
          <span
            v-else-if="sessionIsUnread(session.id)"
            class="h-2 w-2 shrink-0 rounded-full mg-brand-dot"
            :aria-label="t('app.sidebar.session_unread')"
            :title="t('app.sidebar.session_unread')"
          ></span>
          <button
            type="button"
            class="shrink-0 overflow-hidden rounded-md p-0 mg-text-3 opacity-0 transition-all mg-hover-subtle mg-danger-text group-hover:w-6 group-hover:p-1 group-hover:opacity-100"
            :class="deletingSessionId === session.id ? 'w-6 !p-1 !opacity-100 mg-danger-text' : 'w-0'"
            :disabled="deletingSessionId === session.id"
            @click.stop="emit('delete', session.id)"
          >
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>
          </button>
        </div>

        <button
          v-if="trimmedQuery && didRun && hasMore"
          class="mt-3 w-full rounded-xl border mg-border-line px-3 py-2 text-sm mg-text-2 transition-colors mg-hover-subtle disabled:cursor-not-allowed disabled:opacity-60"
          :disabled="loading"
          @click="emit('load-more')"
        >
          {{ loading ? t('app.search.searching') : t('app.search.load_more_results') }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mg-veil { background: var(--mg-bg-glass-soft); }
.mg-surface-bg { background: var(--mg-bg-surface); }
.mg-surface-subtle { background: var(--mg-bg-subtle); }
.mg-border-line { border-color: var(--mg-border); }
.mg-border-subtle { border-color: var(--mg-border-subtle); }
.mg-brand-text { color: var(--mg-brand-text); }
.mg-warning-text { color: var(--mg-warning-text); }
.mg-danger-text { color: var(--mg-danger-text); }
.mg-hover-text-1:hover { color: var(--mg-text-1); }
.mg-brand-soft { background: var(--mg-brand-soft); color: var(--mg-brand-text); }
.mg-hover-subtle:hover { background: var(--mg-bg-subtle); }
.mg-floating-shadow { box-shadow: var(--mg-shadow-floating); }
.mg-brand-dot { background: var(--mg-brand); }
</style>
