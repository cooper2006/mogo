<template>
  <n-card class="list-card" :bordered="false" size="large">
    <div class="filter-row">
      <div class="filter-toolbar">
        <n-space align="center" :size="10" class="filter-left">
          <n-input v-model:value="keyword" clearable :placeholder="t('dshPlugins.search')" class="keyword-input" />
          <n-select v-model:value="status" :options="statusOptions" class="status-select" />
        </n-space>
        <n-space :size="10" class="filter-right">
          <n-button secondary @click="emit('reload')">
            <template #icon><svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16M16 16h5v5" /></svg></template>
            {{ t('dshPlugins.refresh') }}
          </n-button>
          <n-button type="primary" strong @click="emit('add')">
            <template #icon><svg viewBox="0 0 24 24"><path d="M5 12h14M12 5v14" /></svg></template>
            {{ t('dshPlugins.add') }}
          </n-button>
        </n-space>
      </div>
    </div>
    <div ref="listBodyRef" class="list-body">
      <n-spin :show="loading">
        <div v-if="filtered.length" class="plugin-grid">
          <article v-for="plugin in visiblePlugins" :key="plugin.id" class="plugin-card" :class="{ 'plugin-card-disabled': !plugin.enabled }">
            <div class="card-head">
              <div class="card-tags">
                <n-tag size="small" :bordered="false" type="info">{{ t('dshPlugins.engine') }}</n-tag>
                <span class="mg-status" :class="plugin.enabled ? 'mg-status--success' : 'mg-status--neutral'">{{ t(plugin.enabled ? 'dshPlugins.enabled' : 'dshPlugins.disabled') }}</span>
                <n-tag size="small" :bordered="false" type="success">v{{ plugin.version }}</n-tag>
              </div>
              <span v-if="plugin.updatedAt" class="card-time">{{ formatAdminDateTime(plugin.updatedAt) }}</span>
            </div>
            <div class="card-title">{{ plugin.name }}</div>
            <div class="card-desc">{{ plugin.description || plugin.spec }}</div>
            <PluginAvailability :availability="plugin.availability" :busy="busyId === plugin.id" @verify="emit('verify', plugin)" />
            <div class="card-footrow">
              <n-tag size="small" :bordered="false" type="info">{{ t('dshPlugins.enterprise') }}</n-tag>
              <div class="card-actions">
                <n-button v-if="canManageAccess" size="small" quaternary :title="t('dshPlugins.access')" @click="emit('access', plugin)">{{ t('dshPlugins.access') }}</n-button>
                <div class="card-switch"><span>{{ t(plugin.enabled ? 'dshPlugins.running' : 'dshPlugins.disabled') }}</span><n-switch size="small" :value="plugin.enabled" :loading="busyId === plugin.id" :disabled="!plugin.enabled && !['session_exposed', 'verified'].includes(plugin.availability?.status || '')" @update:value="value => emit('toggle', plugin, value)" /></div>
                <n-popconfirm @positive-click="emit('remove', plugin)">
                  <template #trigger><n-button class="delete-btn" size="small" quaternary circle :title="t('dshPlugins.remove')" :aria-label="t('dshPlugins.remove')"><svg viewBox="0 0 24 24"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6" /></svg></n-button></template>
                  {{ t('dshPlugins.confirmRemove') }}
                </n-popconfirm>
              </div>
            </div>
          </article>
        </div>
        <div v-else class="empty-shell"><DshPluginsIcon class="empty-icon" /><div class="empty-title">{{ t(plugins.length ? 'dshPlugins.noMatches' : 'dshPlugins.empty') }}</div><div class="empty-desc">{{ t(plugins.length ? 'dshPlugins.adjustFilters' : 'dshPlugins.emptyHint') }}</div><n-button v-if="!plugins.length" type="primary" @click="emit('add')">{{ t('dshPlugins.add') }}</n-button></div>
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
import type { DshPlugin } from '@/api/dsh-plugins'
import { t } from '@/composables/i18n'
import { formatAdminDateTime } from '@/composables/adminTimezone'
import { useLazyReveal } from '@/composables/useLazyReveal'
import { DshPluginsIcon } from '@/icons/DshPluginsIcon'
import PluginAvailability from '@/components/plugins/PluginAvailability.vue'

const props = defineProps<{ plugins: DshPlugin[]; loading: boolean; busyId: string; canManageAccess: boolean }>()
const emit = defineEmits<{ reload: []; add: []; toggle: [plugin: DshPlugin, enabled: boolean]; remove: [plugin: DshPlugin]; verify: [plugin: DshPlugin]; access: [plugin: DshPlugin] }>()
const keyword = ref('')
const status = ref('all')
const statusOptions = computed(() => [
  { label: t('dshPlugins.allStatuses'), value: 'all' },
  { label: t('dshPlugins.enabled'), value: 'enabled' },
  { label: t('dshPlugins.disabled'), value: 'disabled' },
])
const filtered = computed(() => {
  const query = keyword.value.trim().toLocaleLowerCase()
  return props.plugins.filter(plugin =>
    (status.value === 'all' || plugin.enabled === (status.value === 'enabled')) &&
    (!query || `${plugin.name} ${plugin.description} ${plugin.spec}`.toLocaleLowerCase().includes(query)),
  )
})
const listBodyRef = ref<HTMLElement | null>(null)
const { visible: visiblePlugins, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filtered, { root: listBodyRef })
watch([keyword, status], reset)
</script>

<style scoped>
.list-card{width:calc(100% - 24px);margin:-16px 12px 0;flex:1;min-height:0;overflow:hidden;border:1px solid var(--mg-border);background:var(--mg-bg-surface);box-shadow:var(--mg-shadow-md)}
.list-card :deep(.n-card__content){height:100%;display:flex;flex-direction:column}.filter-row{padding:0 44px 12px;margin:0 -44px 12px;border-bottom:1px solid var(--mg-divider)}.filter-toolbar{display:flex;align-items:center;justify-content:space-between;gap:14px}.filter-left,.filter-right{flex-wrap:wrap}.keyword-input{width:360px}.status-select{width:160px}.filter-toolbar svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.list-body{flex:1;min-height:0;overflow:auto}.plugin-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:var(--mg-density-grid-gap)}.plugin-card{min-height:var(--mg-density-card-min-height);padding:var(--mg-density-card-padding);border:1px solid var(--mg-border);border-radius:var(--mg-radius-md);background:var(--mg-bg-surface);box-shadow:var(--mg-shadow-sm);display:flex;flex-direction:column;gap:var(--mg-density-card-gap);transition:border-color .2s,box-shadow .2s,transform .2s}.plugin-card:hover{border-color:rgba(54, 106, 255, 0.36);box-shadow:var(--mg-shadow-lg);transform:translateY(-2px)}.plugin-card-disabled{background:linear-gradient(180deg,var(--mg-bg-surface-hover),var(--mg-bg-subtle))}.card-head{display:flex;align-items:center;justify-content:space-between;gap:10px}.card-tags{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}.card-time{color:var(--mg-text-3);font-size:12px;white-space:nowrap}.card-title{color:var(--mg-text-1);font-size:16px;font-weight:800;overflow-wrap:anywhere}.card-desc{color:var(--mg-text-2);font-size:13px;line-height:1.55;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}.card-footrow{margin-top:auto;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}.card-actions{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}.card-switch{display:inline-flex;align-items:center;gap:8px;padding:4px 10px;border-radius:999px;background:var(--mg-brand-soft);border:1px solid var(--mg-brand-soft-border);color:var(--mg-brand-text);font-size:12px}.delete-btn svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}.delete-btn:hover{color:var(--mg-danger-text)}
.plugin-grid{padding-top:2px}
.empty-shell{min-height:320px;border:1px dashed var(--mg-border-strong);border-radius:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;background:linear-gradient(180deg,var(--mg-bg-surface-hover),var(--mg-bg-surface))}.empty-icon{width:36px;height:36px;color:var(--mg-brand)}.empty-title{color:var(--mg-text-1);font-size:24px;font-weight:800}.empty-desc{color:var(--mg-text-3);font-size:14px}
@media(max-width:768px){.filter-row{padding:0 16px 12px;margin:0 -16px 12px}.keyword-input{width:min(360px,100%)}.plugin-grid{grid-template-columns:1fr}.card-time{display:none}}
</style>
