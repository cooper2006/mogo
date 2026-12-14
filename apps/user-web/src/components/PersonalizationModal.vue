<script setup lang="ts">
import { ref, watch } from 'vue'
import { NSelect } from 'naive-ui'
import { AppsOutline, SettingsOutline } from '@vicons/ionicons5'
import ShortcutPreferencesPanel from './settings/ShortcutPreferencesPanel.vue'
import { t, type Locale } from '../composables/i18n'
import { appLanguageOptions } from '../locales/legacyIdentityValues'
import type { ThemeMode } from '../composables/useAppPreferences'
import type { DensityMode } from '../composables/uiDensity'

const props = defineProps<{
  open: boolean
  locale: Locale
  languageSaving: boolean
  timezoneValue: string
  timezoneOptions: { label: string; value: string }[]
  timezoneSaving: boolean
  themeMode: ThemeMode
  themeOptions: { value: ThemeMode; langKey: string; icon: string }[]
  userId: string | null
  tenantId: string
  density: DensityMode
  densityOptions: { value: DensityMode; langKey: string; icon: 'comfortable' | 'compact' }[]
  setDensity: (mode: DensityMode) => void
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'select-language', language: Locale): void
  (e: 'select-timezone', timezone: string): void
  (e: 'select-theme', mode: ThemeMode): void
}>()
const languageOptions = appLanguageOptions

const section = ref<'general' | 'shortcuts'>('general')
watch(() => props.open, (open) => {
  if (open) section.value = 'general'
}, { immediate: true })

</script>

<template>
  <div
    class="fixed inset-0 z-[90] flex items-center justify-center mg-overlay px-4 backdrop-blur-[2px]"
    @click.self="emit('close')"
  >
    <div class="max-h-[calc(100vh-48px)] w-full max-w-3xl overflow-y-auto rounded-2xl border mg-border-line mg-surface-bg p-5 mg-dialog-shadow">
      <div class="mb-5 flex items-start justify-between gap-4">
        <div>
          <div class="text-lg font-semibold mg-text-1">{{ t('app.account.personalization') }}</div>
          <div class="mt-1 text-sm mg-text-3">{{ t('ui.personalization_desc') }}</div>
        </div>
        <button
          type="button"
          class="flex h-9 w-9 items-center justify-center rounded-lg mg-text-3 transition-colors mg-hover-subtle mg-hover-text-1"
          :aria-label="t('ui.close')"
          @click="emit('close')"
        >
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <path d="M18 6 6 18M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <div class="personalization-layout">
        <nav class="personalization-nav" :aria-label="t('shortcuts.personalization_menu')">
          <button type="button" class="personalization-nav-item" :class="{ active: section === 'general' }" :aria-current="section === 'general' ? 'page' : undefined" @click="section = 'general'">
            <SettingsOutline class="personalization-nav-icon" aria-hidden="true" />
            <span>{{ t('shortcuts.general_settings') }}</span>
          </button>
          <button type="button" class="personalization-nav-item" :class="{ active: section === 'shortcuts' }" :aria-current="section === 'shortcuts' ? 'page' : undefined" @click="section = 'shortcuts'">
            <AppsOutline class="personalization-nav-icon" aria-hidden="true" />
            <span>{{ t('shortcuts.title') }}</span>
          </button>
        </nav>

        <main class="personalization-content">
      <div v-show="section === 'general'">
      <div class="mb-5">
        <div class="mb-2 text-sm font-medium mg-text-2">{{ t('settings.language') }}</div>
        <div class="grid grid-cols-2 gap-3">
          <button
            v-for="option in languageOptions"
            :key="option.value"
            type="button"
            class="min-h-[44px] rounded-xl border px-4 text-sm font-medium transition-colors disabled:cursor-wait disabled:opacity-60"
            :class="locale === option.value
              ? 'mg-border-brand mg-brand-soft mg-brand-text ring-2 mg-ring-brand'
              : 'mg-border-line mg-surface-bg mg-text-2 mg-hover-border-strong mg-hover-subtle'"
            :aria-pressed="locale === option.value"
            :disabled="languageSaving"
            @click="emit('select-language', option.value)"
          >
            {{ option.label }}
          </button>
        </div>
      </div>

      <div class="mb-5">
        <div class="mb-2 text-sm font-medium mg-text-2">{{ t('settings.timezone') }}</div>
        <n-select
          :value="timezoneValue"
          :options="timezoneOptions"
          filterable
          :disabled="timezoneSaving"
          @update:value="emit('select-timezone', $event)"
        />
      </div>

      <div class="mb-2 text-sm font-medium mg-text-2">{{ t('ui.appearance') }}</div>
      <div class="grid grid-cols-3 gap-3">
        <button
          v-for="option in themeOptions"
          :key="option.value"
          type="button"
          class="flex min-h-[116px] flex-col items-center justify-center gap-3 rounded-xl border px-2 text-sm font-medium transition-colors"
          :class="themeMode === option.value
            ? 'mg-border-brand mg-brand-soft mg-brand-text ring-2 mg-ring-brand'
            : 'mg-border-line mg-surface-bg mg-text-2 mg-hover-border-strong mg-hover-subtle'"
          :aria-pressed="themeMode === option.value"
          @click="emit('select-theme', option.value)"
        >
          <span class="flex h-10 w-10 items-center justify-center rounded-full bg-current/10">
            <svg v-if="option.icon === 'sun'" class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <circle cx="12" cy="12" r="4"/>
              <path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.66 6.34l1.41-1.41"/>
            </svg>
            <svg v-else-if="option.icon === 'moon'" class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/>
            </svg>
            <svg v-else class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <rect x="3" y="4" width="18" height="13" rx="2"/>
              <path d="M8 21h8M12 17v4"/>
            </svg>
          </span>
          <span>{{ t(option.langKey) }}</span>
        </button>
      </div>

      <div class="mb-2 mt-6 text-sm font-medium mg-text-2">{{ t('ui.density') }}</div>
      <p class="mb-3 text-xs leading-5 mg-text-3">{{ t('ui.density_desc') }}</p>
      <div class="grid grid-cols-2 gap-3">
        <button
          v-for="option in densityOptions"
          :key="option.value"
          type="button"
          class="flex min-h-[76px] flex-col items-center justify-center gap-2 rounded-xl border px-3 text-sm font-medium transition-colors"
          :class="density === option.value
            ? 'mg-border-brand mg-brand-soft mg-brand-text ring-2 mg-ring-brand'
            : 'mg-border-line mg-surface-bg mg-text-2 mg-hover-border-strong mg-hover-subtle'"
          :aria-pressed="density === option.value"
          @click="setDensity(option.value)"
        >
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <template v-if="option.icon === 'compact'">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </template>
            <template v-else>
              <path d="M4 5h16M4 12h16M4 19h16" />
            </template>
          </svg>
          <span>{{ t(option.langKey) }}</span>
        </button>
      </div>
      </div>
      <div v-if="section === 'shortcuts'" class="mt-5">
        <ShortcutPreferencesPanel :user-id="userId" :tenant-id="tenantId" />
      </div>
        </main>
      </div>
    </div>
  </div>
</template>

<style scoped>
.personalization-layout {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  min-height: 420px;
  overflow: hidden;
  border: 1px solid var(--mg-border);
  border-radius: 16px;
  background: var(--mg-bg-surface);
}

.personalization-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 10px;
  border-right: 1px solid var(--mg-border);
  background: var(--mg-bg-subtle);
}

.personalization-nav-item {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 42px;
  padding: 0 12px;
  border: 0;
  border-radius: 9px;
  color: var(--mg-text-3);
  background: transparent;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition: color .15s ease, background .15s ease;
}

.personalization-nav-item:hover {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
}

.personalization-nav-item.active {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
  font-weight: 600;
}

.personalization-nav-icon {
  display: inline-flex;
  width: 19px;
  height: 19px;
  align-items: center;
  justify-content: center;
  color: currentColor;
}

.personalization-content {
  min-width: 0;
  padding: 20px;
  overflow-y: auto;
  background: var(--mg-bg-surface);
}

@media (max-width: 640px) {
  .personalization-layout {
    grid-template-columns: 1fr;
    min-height: 0;
  }

  .personalization-nav {
    flex-direction: row;
    border-right: 0;
    border-bottom: 1px solid var(--mg-border);
  }

  .personalization-nav-item {
    flex: 1;
    justify-content: center;
  }

  .personalization-content {
    padding: 14px;
  }
}
.mg-overlay { background: var(--mg-bg-overlay); }
.mg-surface-bg { background: var(--mg-bg-surface); }
.mg-border-line { border-color: var(--mg-border); }
.mg-hover-border-strong:hover { border-color: var(--mg-border-strong); }
.mg-brand-text { color: var(--mg-brand-text); }
.mg-hover-text-1:hover { color: var(--mg-text-1); }
.mg-brand-soft { background: var(--mg-brand-soft); color: var(--mg-brand-text); }
.mg-hover-subtle:hover { background: var(--mg-bg-subtle); }
.mg-border-brand { border-color: var(--mg-brand); }
.mg-ring-brand { box-shadow: 0 0 0 2px var(--mg-brand-soft-border); }
.mg-dialog-shadow { box-shadow: var(--mg-shadow-dialog); }
</style>
