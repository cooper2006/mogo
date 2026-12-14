<script setup lang="ts">
import { t } from '../composables/i18n'
/**
 * /plaza 模板广场页（053-plaza-template-distribution，user-web 门户侧）。
 * 目录（租户内已上架模板）→ 详情（版本序列）→ 克隆入口提示。
 * 数据经 chat-api ``/askai-api/api/v1/plaza/templates``（end_user 会话，只读）。
 */
import { computed, onMounted, ref } from 'vue'
import {
  fetchPlazaTemplates,
  type PlazaTemplateItem,
  type PlazaTemplateType,
} from '@/api/plazaTemplates'
import { useLazyReveal } from '@/composables/useLazyReveal'

const loading = ref(true)
const error = ref('')
const items = ref<PlazaTemplateItem[]>([])
const assetType = ref<PlazaTemplateType | 'all'>('all')

const typeLabels: Record<string, string> = {
  employee_template: '员工模板',
  sop_template: 'SOP 模板',
}

const filtered = computed(() => items.value)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetchPlazaTemplates(
      assetType.value === 'all' ? {} : { asset_type: assetType.value },
    )
    items.value = res.items
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

// 卡片延迟加载：目录可能达数百条（后端 to_list(length=500) 无分页），DOM 只渲染前 N 张，滚到哨兵再放行。
// 与 MyToolsPage / MySkillsPage / MyMemoriesPage 同一口径（useLazyReveal 为两端同源文件）。
const {
  visible: revealedItems,
  hasMore,
  sentinelRef,
  revealMore,
  reset: resetReveal,
} = useLazyReveal(filtered)
function setType(t: PlazaTemplateType | 'all') {
  assetType.value = t
  resetReveal()
  load()
}

function cloneHint() {
  window.alert('克隆功能需管理员会话，请在 admin-web 模板管理页操作')
}

onMounted(load)
</script>

<template>
  <div class="plaza-page">
    <header class="plaza-header">
      <h1>{{ t('模板广场') }}</h1>
      <p>{{ t('从广场复制模板到你名下，得到可编辑副本；原件只读，不受影响。') }}</p>
    </header>

    <div class="plaza-filters">
      <button :class="{ active: assetType === 'all' }" @click="setType('all')">{{ t('全部') }}</button>
      <button :class="{ active: assetType === 'employee_template' }" @click="setType('employee_template')">{{ t('员工模板') }}</button>
      <button :class="{ active: assetType === 'sop_template' }" @click="setType('sop_template')">{{ t('SOP 模板') }}</button>
    </div>

    <p v-if="loading" class="plaza-hint">{{ t('加载中…') }}</p>
    <p v-else-if="error" class="plaza-error">{{ error }}</p>
    <p v-else-if="filtered.length === 0" class="plaza-hint">{{ t('暂无模板') }}</p>

    <ul v-else class="plaza-grid">
      <li v-for="item in revealedItems" :key="item.template_id" class="plaza-card">
        <div class="plaza-card-head">
          <span class="plaza-type">{{ typeLabels[item.asset_type] || item.asset_type }}</span>
          <span class="plaza-version">v{{ item.version }}</span>
        </div>
        <h3>{{ item.name }}</h3>
        <p class="plaza-desc">{{ item.description || t('plaza.no_description') }}</p>
        <div class="plaza-meta">
          <span>{{ t('plaza.owner_prefix') }}{{ item.owner_id || '—' }}</span>
          <span>{{ t('plaza.category_prefix') }}{{ item.category || t('plaza.uncategorized') }}</span>
        </div>
        <button class="plaza-clone" @click="cloneHint">{{ t('复制到我的') }}</button>
      </li>
      <li ref="sentinelRef" class="mg-lazy-sentinel">
        <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.plaza-page {
  max-width: 1080px;
  margin: 0 auto;
  padding: var(--mg-space-8) var(--mg-space-6);
}
.plaza-header h1 {
  font-size: var(--mg-font-size-2xl);
  margin: 0 0 var(--mg-space-2);
}
.plaza-header p {
  color: var(--mg-text-3);
  margin: 0 0 var(--mg-space-6);
}
.plaza-filters {
  display: flex;
  gap: var(--mg-space-2);
  margin-bottom: var(--mg-space-6);
}
.plaza-filters button {
  padding: var(--mg-space-1) var(--mg-space-3);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-sm);
  background: var(--mg-bg-surface);
  cursor: pointer;
}
.plaza-filters button.active {
  background: var(--mg-brand);
  color: var(--mg-text-on-brand);
  border-color: var(--mg-brand);
}
.plaza-hint {
  color: var(--mg-text-3);
}
.plaza-error {
  color: var(--mg-danger-text);
}
.plaza-grid {
  list-style: none;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--mg-space-4);
  grid-auto-rows: max-content;
}
.plaza-card {
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-md);
  padding: var(--mg-space-4);
  display: flex;
  flex-direction: column;
  gap: var(--mg-space-2);
}
.plaza-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.plaza-type {
  font-size: var(--mg-font-size-xs);
  padding: 2px var(--mg-space-2);
  border-radius: var(--mg-radius-xs);
  background: var(--mg-brand-soft);
  color: var(--mg-brand-text);
}
.plaza-version {
  font-size: var(--mg-font-size-xs);
  color: var(--mg-text-3);
}
.plaza-card h3 {
  margin: 0;
  font-size: var(--mg-font-size-base);
}
.plaza-desc {
  color: var(--mg-text-2);
  font-size: var(--mg-font-size-sm);
  min-height: 36px;
}
.plaza-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--mg-font-size-xs);
  color: var(--mg-text-3);
}
.plaza-clone {
  margin-top: auto;
  padding: var(--mg-space-2);
  border: none;
  border-radius: var(--mg-radius-sm);
  background: var(--mg-brand);
  color: var(--mg-text-on-brand);
  cursor: pointer;
}
</style>
