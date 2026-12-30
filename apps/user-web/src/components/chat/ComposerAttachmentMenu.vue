<script setup lang="ts">
import { computed, ref } from 'vue'
import { t, useLocale } from '../../composables/i18n'
import type { ComposerCapabilityPanelName } from '../../composables/useComposerCapabilities'

defineProps<{
  open: boolean
  running: boolean
  blocked?: boolean
  videoLabel?: string
  allowKnowledge?: boolean
  knowledgeQaEnabled: boolean
  knowledgeLabel: string
}>()
const emit = defineEmits<{
  (e: 'toggle'): void
  (e: 'file'): void
  (e: 'folder'): void
  (e: 'video'): void
  (e: 'knowledge'): void
  /** 067：打开某一类「本轮能力」面板（由 ChatComposer 交给 ComposerCapabilityPanel 渲染）。 */
  (e: 'capability', name: ComposerCapabilityPanelName): void
}>()
const supportsFolder = typeof document !== 'undefined' && 'webkitdirectory' in document.createElement('input')
const root = ref<HTMLElement | null>(null)
defineExpose({ root })

const { locale } = useLocale()
const text = (zh: string, en: string) => (locale.value === 'zh' ? zh : en)

/** 067 FR-001：插件 → 知识 → 技能 → 本体 → 记忆 固定顺序（与 Q4 的 chip 顺序一致）。 */
const capabilityItems = computed<Array<{ name: ComposerCapabilityPanelName; label: string; icon: string }>>(() => [
  { name: 'plugins', label: text('插件', 'Plugins'), icon: 'puzzle' },
  { name: 'knowledge', label: text('知识', 'Knowledge'), icon: 'book' },
  { name: 'skill', label: text('技能', 'Skill'), icon: 'zap' },
  { name: 'ontology', label: text('本体', 'Ontologies'), icon: 'nodes' },
  { name: 'memory', label: text('记忆', 'Memory'), icon: 'database' },
])

</script>

<template>
        <div ref="root" class="relative">
          <button
            class="flex h-7 w-7 items-center justify-center rounded-md text-gray-500 transition-colors hover:bg-gray-100 hover:text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-100"
            :disabled="running || blocked"
            :aria-label="t('composer.addAttachment')"
            @click.stop="emit('toggle')"
          >
            <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
          </button>
          <div
            v-if="open"
            class="absolute bottom-9 left-0 min-w-[13rem] max-w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg"
          >
            <!-- 分组一：上传（保持既有三项行为与 emit 名不变） -->
            <div class="px-3 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              {{ text('上传', 'Upload') }}
            </div>
            <button
              class="flex w-full items-center gap-3 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
              @click="emit('file')"
            >
              <svg xmlns="http://www.w3.org/2000/svg" class="shrink-0" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                <polyline points="14 2 14 8 20 8"></polyline>
                <line x1="16" y1="13" x2="8" y2="13"></line>
                <line x1="16" y1="17" x2="8" y2="17"></line>
                <line x1="10" y1="9" x2="8" y2="9"></line>
              </svg>
              <span class="flex flex-col items-start text-left">
                <span>{{ t('composer.uploadFile') }}</span>
                <span class="text-xs text-slate-500">{{ t('composer.fileHint') }}</span>
              </span>
            </button>
            <button
              class="flex w-full items-center gap-3 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
              v-if="supportsFolder"
              @click="emit('folder')"
            >
              <svg class="shrink-0" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">
                <path d="M3 5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v11H3z" />
              </svg>
              <span class="flex flex-col items-start text-left">
                <span>{{ t('composer.uploadFolder') }}</span>
                <span class="text-xs text-slate-500">{{ t('composer.folderHint') }}</span>
              </span>
            </button>
            <button v-if="videoLabel" class="flex w-full items-center gap-3 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50" @click="emit('video')">
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="2" y="5" width="14" height="14" rx="3"/><path d="M16 10l6-4v12l-6-4z"/></svg>
              {{ videoLabel }}
            </button>
            <!-- 066 既有入口：保留在原位置（是否隐藏由 ChatComposer 决定，不在此删除） -->
            <button
              v-if="allowKnowledge !== false"
              class="flex w-full items-center gap-3 whitespace-nowrap px-3 py-2 text-sm hover:bg-slate-50"
              :class="knowledgeQaEnabled ? 'bg-blue-50 text-blue-700' : 'text-slate-700'"
              :aria-pressed="knowledgeQaEnabled"
              @click="emit('knowledge')"
            >
              <svg xmlns="http://www.w3.org/2000/svg" class="shrink-0" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"></path>
                <path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4"></path>
                <path d="M12 17h.01"></path>
              </svg>
              {{ knowledgeLabel }}
            </button>

            <div class="my-1 border-t border-gray-100"></div>

            <!-- 分组二：本轮能力（FR-001；改选只作用于本轮） -->
            <div class="flex items-center justify-between gap-2 px-3 pb-1 pt-1.5">
              <span class="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                {{ text('本轮能力', 'This turn') }}
              </span>
              <span class="shrink-0 text-[10px] text-slate-400">{{ text('下一轮回到默认', 'Resets next turn') }}</span>
            </div>
            <button
              v-for="item in capabilityItems"
              :key="item.name"
              class="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
              @click="emit('capability', item.name)"
            >
              <svg
                v-if="item.icon === 'puzzle'"
                xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
              >
                <path d="M10 3.5a2.5 2.5 0 0 1 5 0V5h3a1 1 0 0 1 1 1v3h1.5a2.5 2.5 0 0 1 0 5H19v3a1 1 0 0 1-1 1h-3v1.5a2.5 2.5 0 0 1-5 0V18H7a1 1 0 0 1-1-1v-3H4.5a2.5 2.5 0 0 1 0-5H5V6a1 1 0 0 1 1-1h3z"></path>
              </svg>
              <svg
                v-else-if="item.icon === 'book'"
                xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
              >
                <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>
                <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>
              </svg>
              <svg
                v-else-if="item.icon === 'zap'"
                xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
              >
                <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
              </svg>
              <svg
                v-else-if="item.icon === 'nodes'"
                xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
              >
                <circle cx="12" cy="12" r="3"></circle>
                <circle cx="5" cy="5" r="2"></circle>
                <circle cx="19" cy="5" r="2"></circle>
                <circle cx="5" cy="19" r="2"></circle>
                <circle cx="19" cy="19" r="2"></circle>
                <path d="M6.6 6.6 9.9 9.9M17.4 6.6 14.1 9.9M6.6 17.4 9.9 14.1M17.4 17.4 14.1 14.1"></path>
              </svg>
              <svg
                v-else
                xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
              >
                <ellipse cx="12" cy="5" rx="8" ry="3"></ellipse>
                <path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"></path>
                <path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"></path>
              </svg>
              <span class="min-w-0 flex-1 truncate text-left">{{ item.label }}</span>
            </button>
          </div>
        </div>
</template>
