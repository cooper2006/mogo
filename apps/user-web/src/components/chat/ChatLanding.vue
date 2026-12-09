<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../../composables/i18n'
import { promptGuideIcons } from './promptGuideConfig'

type ChatLandingSession = {
  id: string
  title: string
  time: string
}

/**
 * 占位符/自动生成标题的轻量美化。
 * 匹配 {date}、{date_time}、{time} 等模板变量残留，以及「早期提醒·2026-12-01」
 * 这类纯日期尾巴，让首页展示更干净。
 */
function polishSessionTitle(raw: string): string {
  const title = raw.trim()
  if (!title) return t('app.sidebar.new_chat')
  // 去除 {占位符} 残留
  let polished = title.replace(/\{[\w]+\}/g, '').replace(/\s{2,}/g, ' ').trim()
  // 纯日期尾巴（如「早期提醒·2026-12-01」→ 只保留「早期提醒」）
  polished = polished.replace(/[·\s]\d{4}[-/]\d{2}[-/]\d{2}(\s\d{2}:\d{2})?$/, '').trim()
  if (!polished) return t('app.sidebar.new_chat')
  // 超过 32 字截断
  return polished.length > 32 ? `${polished.slice(0, 32).trimEnd()}…` : polished
}

const props = defineProps<{
  displayName: string
  recentSessions: ChatLandingSession[]
  activeCategory?: string | null
}>()

const emit = defineEmits<{
  (e: 'select-category', categoryKey: string): void
  (e: 'open-session', sessionId: string): void
}>()

const greetingPeriod = computed<'morning' | 'afternoon' | 'evening'>(() => {
  const hour = new Date().getHours()
  if (hour < 11) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'evening'
})

const greeting = computed(() => t(
  `chat.landing.greeting.${greetingPeriod.value}`,
  { name: props.displayName || t('app.sidebar.login_register') },
))

const quickCards = computed(() => [
  {
    key: 'content',
    title: t('chat.landing.quick.write'),
    description: t('chat.landing.quick.write_desc'),
    icon: promptGuideIcons.create,
  },
  {
    key: 'external',
    title: t('chat.landing.quick.analyze'),
    description: t('chat.landing.quick.analyze_desc'),
    icon: promptGuideIcons.analytics,
  },
  {
    key: 'internal',
    title: t('chat.landing.quick.knowledge'),
    description: t('chat.landing.quick.knowledge_desc'),
    icon: promptGuideIcons.library,
  },
  {
    key: 'systems',
    title: t('chat.landing.quick.build'),
    description: t('chat.landing.quick.build_desc'),
    icon: promptGuideIcons.grid,
  },
])
</script>

<template>
  <div class="chat-landing" :class="{ 'chat-landing--guide-open': Boolean(props.activeCategory) }">
    <section class="chat-landing__hello">
      <h1 class="chat-landing__title">{{ greeting }}</h1>
      <p class="chat-landing__subtitle">{{ t('chat.landing.subtitle') }}</p>
    </section>

    <section class="chat-landing__quick" :aria-label="t('chat.landing.quick.title')">
      <div class="chat-landing__quick-grid">
        <button
          v-for="card in quickCards"
          :key="card.key"
          type="button"
          class="chat-landing__quick-card"
          :class="{ 'is-active': props.activeCategory === card.key }"
          :aria-pressed="props.activeCategory === card.key"
          @click="emit('select-category', card.key)"
        >
          <span class="chat-landing__quick-icon" v-html="card.icon"></span>
          <span class="chat-landing__quick-copy">
            <span class="chat-landing__quick-title">{{ card.title }}</span>
            <span class="chat-landing__quick-desc">{{ card.description }}</span>
          </span>
        </button>
      </div>
    </section>
      <div class="chat-landing__prompt-guide">
        <slot name="prompt-guide" />
      </div>

    <section class="chat-landing__recent">
      <h2 class="chat-landing__section-title">{{ t('chat.landing.recent') }}</h2>
      <div v-if="recentSessions.length" class="chat-landing__recent-list">
        <button
          v-for="session in recentSessions"
          :key="session.id"
          type="button"
          class="chat-landing__recent-item"
          @click="emit('open-session', session.id)"
        >
          <span class="chat-landing__recent-icon" v-html="promptGuideIcons.qa"></span>
          <span class="chat-landing__recent-title">{{ polishSessionTitle(session.title) }}</span>
          <span class="chat-landing__recent-time">{{ session.time }}</span>
          <svg
            class="chat-landing__recent-arrow"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="m9 18 6-6-6-6"></path>
          </svg>
        </button>
      </div>
      <p v-else class="chat-landing__empty">{{ t('chat.landing.no_recent') }}</p>
    </section>
  </div>
</template>

<style scoped>
.chat-landing {
  box-sizing: border-box;
  width: 100%;
  max-width: 880px;
  margin: 0 auto;
  padding: var(--mg-space-8) var(--mg-space-4) 0;
  display: flex;
  flex-direction: column;
}

.chat-landing__hello {
  padding: 12px 0 0;
  text-align: center;
}

.chat-landing__title {
  margin: 0 0 var(--mg-space-2);
  color: var(--mg-text-1);
  font-size: var(--mg-font-size-2xl);
  font-weight: var(--mg-weight-semibold);
  line-height: var(--mg-line-tight);
  letter-spacing: -0.02em;
}

.chat-landing__subtitle {
  margin: 0;
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-base);
  line-height: var(--mg-line-normal);
}

.chat-landing__quick {
  margin: var(--mg-space-6) 0 var(--mg-space-6);
}
.chat-landing--guide-open .chat-landing__quick {
  margin-bottom: var(--mg-space-3);
}

.chat-landing__quick-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--mg-space-3);
}
.chat-landing__prompt-guide {
  width: 100%;
}

.chat-landing__quick-card {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: var(--mg-space-3);
  padding: var(--mg-space-4);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-lg);
  background: var(--mg-bg-surface);
  box-shadow: var(--mg-shadow-raised);
  color: var(--mg-text-1);
  text-align: left;
  cursor: pointer;
  transition: border-color var(--mg-transition-base), box-shadow var(--mg-transition-base), transform var(--mg-transition-base);
}

.chat-landing__quick-card:hover,
.chat-landing__quick-card:focus-visible {
  border-color: color-mix(in srgb, var(--mg-brand) 36%, transparent);
  box-shadow: var(--mg-shadow-raised-hover);
  transform: translateY(-2px);
  outline: none;
}
.chat-landing__quick-card.is-active {
  border-color: var(--mg-info-border);
  background: var(--mg-info-bg);
  box-shadow: var(--mg-shadow-brand-glow-lg);
}

.chat-landing__quick-icon {
  display: inline-flex;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  align-items: center;
  justify-content: center;
  border-radius: var(--mg-radius-md);
  background: var(--mg-brand-soft);
  color: var(--mg-brand-text);
}

.chat-landing__quick-icon :deep(svg),
.chat-landing__recent-icon :deep(svg) {
  display: block;
  width: 18px;
  height: 18px;
}

.chat-landing__quick-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.chat-landing__quick-title {
  color: var(--mg-text-1);
  font-size: var(--mg-font-size-sm);
  font-weight: var(--mg-weight-semibold);
}

.chat-landing__quick-desc {
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
  line-height: var(--mg-line-normal);
}

.chat-landing__section-title {
  margin: 0 0 var(--mg-space-2);
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
  font-weight: var(--mg-weight-semibold);
}

.chat-landing__recent-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-bottom: var(--mg-space-4);
}

.chat-landing__recent-item {
  display: flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  gap: var(--mg-space-3);
  padding: 10px var(--mg-space-3);
  border: 0;
  border-radius: var(--mg-radius-md);
  background: transparent;
  color: var(--mg-text-2);
  text-align: left;
  cursor: pointer;
  transition: background-color var(--mg-transition-base);
}

.chat-landing__recent-item:hover,
.chat-landing__recent-item:focus-visible {
  background: var(--mg-bg-surface-hover);
  outline: none;
}

.chat-landing__recent-icon {
  display: inline-flex;
  flex: 0 0 auto;
  color: var(--mg-text-3);
}

.chat-landing__recent-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--mg-text-1);
  font-size: var(--mg-font-size-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-landing__recent-time {
  flex: 0 0 auto;
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
}

.chat-landing__recent-arrow {
  flex: 0 0 auto;
  width: 14px;
  height: 14px;
  color: var(--mg-text-3);
}

.chat-landing__empty {
  margin: 0;
  padding: var(--mg-space-4) 0 var(--mg-space-8);
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-sm);
}

@media (max-width: 1100px) {
  .chat-landing__quick-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .chat-landing {
    padding-top: var(--mg-space-6);
  }

  .chat-landing__quick-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
