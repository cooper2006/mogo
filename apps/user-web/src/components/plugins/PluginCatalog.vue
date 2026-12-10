<template>
  <n-card class="list-card" :bordered="false" size="large">
    <div class="list-heading-row"><span class="list-heading">{{ t('plugins.listTitle') }}</span></div>
    <div class="list-filter-row">
      <div class="filter-toolbar">
        <n-space align="center" :size="10" class="filter-left">
          <n-input v-model:value="keyword" clearable :placeholder="t('plugins.search')" class="keyword-input" />
          <n-select v-model:value="scope" :options="scopeOptions" class="scope-select" />
        </n-space>
        <n-space :size="10" class="filter-right">
          <n-button secondary @click="emit('reload')">
            <template #icon><svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16M16 16h5v5" /></svg></template>
            {{ t('ui.refresh') }}
          </n-button>
          <n-button type="primary" strong @click="emit('add')">
            <template #icon><svg viewBox="0 0 24 24"><path d="M5 12h14M12 5v14" /></svg></template>
            {{ t('plugins.add') }}
          </n-button>
        </n-space>
      </div>
      <div v-if="activeFilters.length" class="mg-chips">
        <span class="mg-caption">{{ t('plugins.filtering') }}</span>
        <span v-for="filter in activeFilters" :key="filter.key" class="mg-chip">
          {{ filter.label }}
          <button
            type="button"
            class="mg-chip__close"
            :aria-label="filter.clearLabel"
            :title="filter.clearLabel"
            @click="filter.clear()"
          >
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </span>
      </div>
    </div>
    <div ref="listBodyRef" class="list-body">
      <n-spin :show="loading">
        <div v-if="filtered.length" class="plugin-grid">
          <article v-for="plugin in visiblePlugins" :key="plugin.id" class="plugin-card" :class="{ 'plugin-card-disabled': !plugin.enabled }">
            <div class="card-head">
              <div class="card-tags">
                <n-tag size="small" :bordered="false" type="info">{{ t('plugins.dsh') }}</n-tag>
                <span class="mg-status" :class="plugin.enabled ? 'mg-status--success' : 'mg-status--neutral'">
                  {{ t(plugin.enabled ? 'plugins.enabled' : 'plugins.disabled') }}
                </span>
                <n-tag size="small" :bordered="false" type="success">v{{ plugin.version }}</n-tag>
              </div>
              <span v-if="plugin.updatedAt" class="card-time">{{ formatAppDateTime(plugin.updatedAt) }}</span>
            </div>
            <div class="card-title">{{ plugin.name }}</div>
            <div class="card-desc">{{ plugin.description || plugin.spec }}</div>
            <PluginAvailability :availability="plugin.availability" :busy="busyId === plugin.id" :can-verify="plugin.scope === 'personal'" @verify="emit('verify', plugin)" />
            <div class="card-footrow">
              <n-tag size="small" :bordered="false" :type="plugin.scope === 'organization' ? 'info' : 'success'">{{ t(plugin.scope === 'organization' ? 'plugins.enterprise' : 'plugins.mine') }}</n-tag>
              <div v-if="plugin.scope === 'personal'" class="card-actions">
                <div class="card-switch"><span>{{ t(plugin.enabled ? 'plugins.enabled' : 'plugins.disabled') }}</span><n-switch size="small" :value="plugin.enabled" :loading="busyId === plugin.id" :disabled="!plugin.enabled && !['session_exposed', 'verified'].includes(plugin.availability?.status || '')" @update:value="enabled => emit('toggle', plugin, enabled)" /></div>
                <n-popconfirm @positive-click="emit('remove', plugin)">
                  <template #trigger><n-button class="delete-btn" size="small" quaternary circle :title="t('plugins.remove')" :aria-label="t('plugins.remove')"><svg viewBox="0 0 24 24"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6" /></svg></n-button></template>
                  {{ t('plugins.confirmRemove') }}
                </n-popconfirm>
              </div>
            </div>
          </article>
        </div>
        <div v-else class="empty-shell">
          <div class="empty-visual">DSH</div>
          <h3 class="empty-title">{{ t(plugins.length ? 'plugins.noMatches' : 'plugins.empty') }}</h3>
          <p class="empty-desc">{{ t(plugins.length ? 'plugins.adjustFilters' : 'plugins.emptyHint') }}</p>
          <n-button v-if="!plugins.length" type="primary" @click="emit('add')">{{ t('plugins.add') }}</n-button>
          <n-button v-else quaternary @click="resetFilters">{{ t('plugins.clearFilters') }}</n-button>
        </div>
      </n-spin>
      <div ref="sentinelRef" class="mg-lazy-sentinel">
        <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
      </div>
    </div>
  </n-card>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NButton, NCard, NInput, NPopconfirm, NSelect, NSpace, NSpin, NSwitch, NTag } from 'naive-ui'
import type { DshPlugin } from '../../api/dshPlugins'
import { t } from '../../composables/i18n'
import { formatAppDateTime } from '../../composables/appTimezone'
import { useLazyReveal } from '../../composables/useLazyReveal'
import PluginAvailability from './PluginAvailability.vue'

const props = defineProps<{ plugins: DshPlugin[]; loading: boolean; busyId: string }>()
const emit = defineEmits<{ reload: []; add: []; toggle: [plugin: DshPlugin, enabled: boolean]; remove: [plugin: DshPlugin]; verify: [plugin: DshPlugin] }>()
const keyword = ref('')
const scope = ref('all')
const scopeOptions = computed(() => [
  { label: t('plugins.allScopes'), value: 'all' },
  { label: t('plugins.mine'), value: 'personal' },
  { label: t('plugins.enterprise'), value: 'organization' },
])
const filtered = computed(() => {
  const query = keyword.value.trim().toLocaleLowerCase()
  return props.plugins.filter(plugin =>
    (scope.value === 'all' || plugin.scope === scope.value) &&
    (!query || `${plugin.name} ${plugin.description} ${plugin.spec}`.toLocaleLowerCase().includes(query)),
  )
})
const listBodyRef = ref<HTMLElement | null>(null)
const { visible: visiblePlugins, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filtered, { root: listBodyRef })
watch([keyword, scope], reset)

/** 当前生效的筛选条件（chip 化展示，让用户随时知道「我在看什么」）。 */
const activeFilters = computed(() => {
  const filters: Array<{ key: string; label: string; clearLabel: string; clear: () => void }> = []
  if (scope.value !== 'all') {
    const label = scope.value === 'personal' ? t('plugins.mine') : t('plugins.enterprise')
    filters.push({ key: 'scope', label, clearLabel: t('plugins.clearFilterScope'), clear: () => { scope.value = 'all' } })
  }
  const query = keyword.value.trim()
  if (query) {
    filters.push({ key: 'keyword', label: query, clearLabel: t('plugins.clearFilterKeyword'), clear: () => { keyword.value = '' } })
  }
  return filters
})

function resetFilters() {
  scope.value = 'all'
  keyword.value = ''
}
</script>

<style scoped>
.list-card{width:100%;margin:0;flex:1;min-height:0;overflow:hidden;border:1px solid var(--mg-border);border-radius:var(--mg-radius-lg);background:var(--mg-bg-surface);box-shadow:var(--mg-shadow-card)}
.list-card :deep(.n-card__content){height:100%;display:flex;flex-direction:column}
.list-heading-row{display:flex;align-items:center;margin-bottom:14px;padding-bottom:10px;border-bottom:1px solid var(--mg-divider)}
.list-heading{padding:8px 14px;border-radius:8px;background:var(--mg-brand-soft);color:var(--mg-brand-text);font-size:14px;font-weight:650}
.list-filter-row{padding:0 44px 12px;margin:0 -44px 12px;border-bottom:1px solid var(--mg-divider)}
.filter-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px}.filter-left{flex-wrap:wrap}.filter-right{flex-wrap:wrap;margin-left:auto}
.keyword-input{width:360px}.scope-select{width:160px}
.filter-toolbar svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.list-body{flex:1;min-height:0;overflow:auto}
.plugin-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--mg-density-card-min-width),1fr));gap:var(--mg-density-grid-gap)}
.plugin-grid{padding-top:2px}
.plugin-card{min-height:var(--mg-density-card-min-height);padding:var(--mg-density-card-padding);border:1px solid var(--mg-border);border-radius:var(--mg-radius-md);background:var(--mg-bg-surface);box-shadow:var(--mg-shadow-sm);display:flex;flex-direction:column;gap:var(--mg-density-card-gap);transition:border-color .2s,box-shadow .2s,transform .2s}
.plugin-card:hover{border-color:rgba(54, 106, 255, 0.36);box-shadow:var(--mg-shadow-lg);transform:translateY(-2px)}
.plugin-card-disabled{background:linear-gradient(180deg,var(--mg-bg-surface-hover),var(--mg-bg-subtle))}
.card-head,.card-footrow{display:flex;align-items:center;justify-content:space-between;gap:10px}.card-tags{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}
.card-time{color:var(--mg-text-3);font-size:12px;white-space:nowrap}.card-title{color:var(--mg-text-1);font-size:16px;font-weight:800;overflow-wrap:anywhere}
.card-desc{color:var(--mg-text-2);font-size:13px;line-height:1.55;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.card-footrow{margin-top:auto}.card-actions{display:inline-flex;align-items:center;gap:6px}
.card-switch{display:inline-flex;align-items:center;gap:8px;padding:4px 10px;border-radius:999px;background:var(--mg-brand-soft);border:1px solid var(--mg-brand-soft-border);color:var(--mg-brand-text);font-size:12px}
.delete-btn svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}.delete-btn:hover{color:var(--mg-danger-text)}
.empty-shell{min-height:320px;border:1px dashed var(--mg-border-strong);border-radius:var(--mg-radius-lg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;background:linear-gradient(180deg,var(--mg-bg-surface-hover),var(--mg-bg-surface))}
.empty-visual{width:54px;height:36px;border:1px solid var(--mg-border-strong);border-radius:var(--mg-radius-md);display:grid;place-items:center;color:var(--mg-brand);font-size:11px;font-weight:700;box-shadow:var(--mg-shadow-xs)}
.empty-title{color:var(--mg-text-1);font-size:15px;font-weight:700}.empty-desc{color:var(--mg-text-3);font-size:13px}
@media(max-width:768px){.filter-toolbar{flex-direction:column;align-items:stretch}.keyword-input{width:100%}.plugin-grid{grid-template-columns:minmax(0,1fr)}.list-filter-row{padding:0 16px 12px;margin:0 -16px 12px}.card-time{display:none}}
</style>
