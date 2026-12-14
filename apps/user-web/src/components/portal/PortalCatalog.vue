<template>
  <div class="mg-page portal-page">
    <header class="mg-page-head">
      <div class="mg-page-head__text">
        <h1 class="mg-page-title">{{ t('portal.title') }}</h1>
        <p class="mg-page-desc" :title="t('portal.subtitle')">{{ t('portal.subtitle') }}</p>
      </div>
    </header>

    <n-card class="list-card shell-card" :bordered="false" size="large">
      <div class="view-tabs">
        <button type="button" :class="{ active: tab === 'catalog' }" @click="tab = 'catalog'">{{ t('portal.tab.catalog') }}</button>
        <button type="button" :class="{ active: tab === 'mine' }" @click="tab = 'mine'">{{ t('portal.tab.mine') }}</button>
      </div>

      <template v-if="tab === 'catalog'">
        <div class="list-filter-row">
          <div class="filter-toolbar">
            <n-space align="center" :size="10" class="filter-left">
              <n-input v-model:value="keyword" :placeholder="t('portal.search_placeholder')" clearable class="keyword-input" @keyup.enter="load" @clear="load" />
              <n-select v-model:value="category" :options="categoryOptions" :placeholder="t('portal.filter.category')" clearable style="width: 180px" @update:value="load" />
              <n-select v-model:value="assetType" :options="assetTypeOptions" :placeholder="t('portal.filter.type')" clearable style="width: 160px" />
            </n-space>
            <n-space :size="10" class="filter-right">
              <n-button quaternary :loading="loading" @click="load">{{ t('ui.refresh') }}</n-button>
              <n-button type="primary" @click="load">{{ t('portal.search') }}</n-button>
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

        <n-alert v-if="error" type="error" :bordered="false">{{ error }}</n-alert>

        <div ref="listBodyRef" class="list-body">
          <n-spin :show="loading">
            <div v-if="filteredItems.length" class="catalog-grid">
              <div
                v-for="item in filteredItems"
                :key="`${item.asset_type}:${item.asset_key}`"
                class="mg-grid-card catalog-card"
                role="button"
                tabindex="0"
                @click="openDetail(item)"
                @keydown.enter="openDetail(item)"
              >
                <div class="card-head">
                  <div class="card-tags">
                    <n-tag size="tiny" :bordered="false">{{ catalogTypeLabel(item.asset_type) }}</n-tag>
                    <n-tag size="tiny" :bordered="false">{{ item.category === 'uncategorized' ? t('portal.category.uncategorized') : item.category }}</n-tag>
                    <n-tag v-if="item.rating" size="tiny" type="info" :bordered="false">
                      {{ t('portal.rating', { level: item.rating.level }) }}
                    </n-tag>
                  </div>
                  <span v-if="item.is_low_quality" class="mg-status mg-status--warning">
                    {{ t('portal.low_quality') }}
                  </span>
                </div>
                <div class="card-title">{{ item.name }}</div>
                <p class="card-desc">{{ item.description || t('portal.no_description') }}</p>
                <div v-if="item.owner || item.effect?.effect_score != null" class="card-footrow">
                  <span class="card-footnote">
                    <template v-if="item.owner">{{ t('portal.owner', { name: item.owner }) }}</template>
                    <template v-if="item.effect?.effect_score != null">
                      <template v-if="item.owner"> · </template>{{ t('portal.effect_score', { score: Number(item.effect.effect_score).toFixed(2) }) }}
                      <template v-if="item.effect.samples"> · {{ t('portal.effect_samples', { count: item.effect.samples }) }}</template>
                    </template>
                  </span>
                </div>
              </div>
            </div>
            <EmptyState v-else-if="!loading && !error && !hasMore" :title="t('portal.emptyTitle')">
              <p>{{ t('portal.emptyReason') }}</p>
              <p>{{ t('portal.emptyAction') }}</p>
            </EmptyState>
          </n-spin>
          <!-- 卡片网格用延迟加载（滚动到底自动续拉），不做分页器 -->
          <div ref="sentinelRef" class="mg-lazy-sentinel">
            <span v-if="loadingMore" class="mg-caption">{{ t('ui.loading') }}</span>
            <button v-else-if="hasMore" type="button" class="mg-lazy-more" @click="loadMore">
              {{ t('ui.load_more') }}
            </button>
            <span v-else-if="items.length" class="mg-caption">{{ t('portal.loaded_all', { total }) }}</span>
          </div>
        </div>
      </template>

      <div v-else class="list-body mine-body">
        <MyRequests @open="openDetailByKey" @changed="markDirty" />
      </div>
    </n-card>

    <n-modal
      v-model:show="detailVisible"
      preset="card"
      :bordered="false"
      style="width: 720px; max-width: 92vw"
      :title="t('portal.detail_title')"
    >
      <PortalDetail
        v-if="activeAsset"
        :asset-type="activeAsset.asset_type"
        :asset-key="activeAsset.asset_key"
        @close="detailVisible = false"
        @changed="markDirty"
      />
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NAlert, NButton, NCard, NInput, NModal, NSelect, NSpace, NSpin, NTag } from 'naive-ui'
import { useI18n } from '@/composables/i18n'
import { fetchPortalCatalog, fetchPortalCategories, type PortalAssetType, type PortalCatalogItem, type PortalCategory } from '../../api/portal'
import PortalDetail from './PortalDetail.vue'
import MyRequests from './MyRequests.vue'
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue'

const { t } = useI18n()
/** 卡片网格按「滚动到底续拉」加载，单批 24 张（首屏不空、也不一次拉全量）。 */
const PAGE_SIZE = 24

const tab = ref<'catalog' | 'mine'>('catalog')
const loading = ref(false)
const loadingMore = ref(false)
const error = ref('')
const items = ref<PortalCatalogItem[]>([])
const total = ref(0)
const page = ref(1)
const listBodyRef = ref<HTMLElement | null>(null)
const sentinelRef = ref<HTMLElement | null>(null)
const keyword = ref('')
const category = ref<string | null>(null)
const assetType = ref<PortalAssetType | null>(null)
const categories = ref<PortalCategory[]>([])
const detailVisible = ref(false)
const activeAsset = ref<PortalCatalogItem | null>(null)
const dirty = ref(false)

/** 已拉取条数 < 服务端总数 → 还有下一页。 */
const hasMore = computed(() => items.value.length < total.value)

const categoryOptions = computed(() =>
  categories.value.map(entry => ({
    label: `${entry.category === 'uncategorized' ? t('portal.category.uncategorized') : entry.category}（${entry.count}）`,
    value: entry.category,
  })),
)

const assetTypeOptions = [
  { label: t('portal.type.skill'), value: 'skill' },
  { label: t('portal.type.capability'), value: 'capability_asset' },
  { label: t('portal.type.employee'), value: 'employee' },
  { label: t('portal.type.dag'), value: 'dag_definition' },
  { label: t('portal.type.employee_template'), value: 'employee_template' },
  { label: t('portal.type.sop_template'), value: 'sop_template' },
]

/** 资产类型标签（045 六类统一坐标）；未知类型回落能力资产标签。 */
const TYPE_LABEL_KEYS: Record<PortalAssetType, string> = {
  skill: 'portal.type.skill',
  employee: 'portal.type.employee',
  capability_asset: 'portal.type.capability',
  dag_definition: 'portal.type.dag',
  employee_template: 'portal.type.employee_template',
  sop_template: 'portal.type.sop_template',
}
function catalogTypeLabel(type: PortalAssetType): string {
  return t(TYPE_LABEL_KEYS[type] || 'portal.type.capability')
}

/** 类型是本页面前端筛选（后端目录接口按资产类型混合返回）。 */
const filteredItems = computed(() =>
  assetType.value ? items.value.filter(item => item.asset_type === assetType.value) : items.value,
)

/** 当前生效的筛选条件（chip 化展示，让用户随时知道「我在看什么」）。 */
const activeFilters = computed(() => {
  const filters: Array<{ key: string; label: string; clearLabel: string; clear: () => void }> = []
  const query = keyword.value.trim()
  if (query) {
    filters.push({ key: 'keyword', label: query, clearLabel: t('plugins.clearFilterKeyword'), clear: () => { keyword.value = '' } })
  }
  if (category.value) {
    const label = category.value === 'uncategorized' ? t('portal.category.uncategorized') : category.value
    filters.push({ key: 'category', label, clearLabel: t('portal.filter.category'), clear: () => { category.value = null } })
  }
  if (assetType.value) {
    const option = assetTypeOptions.find(entry => entry.value === assetType.value)
    filters.push({ key: 'assetType', label: option?.label || assetType.value, clearLabel: t('portal.filter.type'), clear: () => { assetType.value = null } })
  }
  return filters
})

/** 请求代次：搜索/筛选会重置列表，旧请求回来时靠它丢弃结果，避免串页。 */
let loadSeq = 0

/** 重新拉第一页（搜索 / 筛选 / 刷新都走这里，重置已加载列表）。 */
async function load() {
  const seq = ++loadSeq
  loading.value = true
  error.value = ''
  page.value = 1
  try {
    const [result, cats] = await Promise.all([
      fetchPortalCatalog({ keyword: keyword.value.trim(), category: category.value || '', page: 1, pageSize: PAGE_SIZE }),
      fetchPortalCategories().catch(() => [] as PortalCategory[]),
    ])
    if (seq !== loadSeq) return
    items.value = result.items
    total.value = result.total
    categories.value = cats
    dirty.value = false
  } catch (err: any) {
    if (seq !== loadSeq) return
    error.value = err?.response?.data?.detail || t('portal.load_failed')
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

/** 续拉下一页并追加；滚动到底自动触发，也允许点「加载更多」手动触发。 */
async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  const seq = loadSeq
  const nextPage = page.value + 1
  loadingMore.value = true
  try {
    const result = await fetchPortalCatalog({
      keyword: keyword.value.trim(),
      category: category.value || '',
      page: nextPage,
      pageSize: PAGE_SIZE,
    })
    // 期间被搜索重置过 → 丢弃这批结果
    if (seq !== loadSeq) return
    page.value = nextPage
    const seen = new Set(items.value.map(item => `${item.asset_type}:${item.asset_key}`))
    items.value = items.value.concat(
      result.items.filter(item => !seen.has(`${item.asset_type}:${item.asset_key}`)),
    )
    total.value = result.total
  } catch (err: any) {
    if (seq !== loadSeq) return
    error.value = err?.response?.data?.detail || t('portal.load_failed')
  } finally {
    if (seq === loadSeq) loadingMore.value = false
  }
}

function openDetail(item: PortalCatalogItem) {
  activeAsset.value = item
  detailVisible.value = true
}

function openDetailByKey(assetTypeValue: PortalAssetType, assetKey: string) {
  activeAsset.value = { asset_type: assetTypeValue, asset_key: assetKey } as PortalCatalogItem
  detailVisible.value = true
}

function markDirty() {
  dirty.value = true
  // 审批 / 回收会改变“已开通”状态，关闭弹层后下次切换 tab 重新拉取。
}

/** 滚动到底自动续拉：以卡内滚动区为 root，提前 240px 预取。 */
let observer: IntersectionObserver | null = null

function setupObserver() {
  observer?.disconnect()
  observer = null
  const target = sentinelRef.value
  if (!target || typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver(
    entries => {
      if (entries.some(entry => entry.isIntersecting)) void loadMore()
    },
    { root: listBodyRef.value, rootMargin: '240px 0px' },
  )
  observer.observe(target)
}

// 切 tab 会把哨兵元素销毁重建，元素一变就重新挂观察
watch(sentinelRef, setupObserver)

onMounted(() => {
  void load()
  setupObserver()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})

defineExpose({ reload: load, isDirty: () => dirty.value })
</script>

<style scoped>
/* 页面骨架 / 文本层级 / 卡片表面均由 src/styles/base.css 的语义类提供；
   布局复刻 MyToolsPage 的「白卡壳 + 扁平 tab + 工具条」范式，颜色一律引用设计令牌。 */
.portal-page {
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

/* 白卡壳：撑满页面高度，卡内 list-body 内部滚动（对齐 MyToolsPage .list-card） */
.list-card {
  flex: 1;
  min-height: 0;
}

.list-card :deep(.n-card-content) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* 扁平 tab（对齐 MyToolsPage .view-tabs） */
.view-tabs {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--mg-border);
}

.view-tabs button {
  position: relative;
  padding: 8px 14px;
  border: 0;
  border-radius: 8px;
  color: var(--mg-text-2);
  background: transparent;
  font-size: 14px;
  font-weight: 650;
  cursor: pointer;
}

.view-tabs button:hover {
  color: var(--mg-text-1);
  background: var(--mg-bg-subtle);
}

.view-tabs button.active {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
}

/* 工具条：筛选靠左、动作靠右（对齐 MyToolsPage .filter-toolbar） */
.list-filter-row {
  padding-bottom: 12px;
  margin-bottom: 12px;
  border-bottom: 1px solid var(--mg-divider);
}

.filter-toolbar {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.filter-left {
  flex-wrap: wrap;
}

.filter-right {
  flex-wrap: wrap;
  margin-left: auto;
}

.keyword-input {
  width: 320px;
}

/* 卡内滚动区（对齐 MyToolsPage .list-body） */
.list-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.mine-body {
  display: flex;
  flex-direction: column;
}

/* 卡网格与其他卡片页（/plugins、/my-tools）同源：CSS grid + 密度变量，
   不再用 n-grid 固定断点列数与 !important 间距覆写。 */
.catalog-grid {
  display: grid;
  padding-top: 2px;
  grid-template-columns: repeat(auto-fill, minmax(var(--mg-density-card-min-width), 1fr));
  gap: var(--mg-density-grid-gap);
}

/* 卡面（10px 圆角 / 描边 / 阴影）由 base.css 的 .mg-grid-card 提供；
   卡内留白（min-height/padding/gap）与 MyToolsPage .tool-card 同源，hover 抬升同源。 */
.catalog-card {
  min-height: var(--mg-density-card-min-height);
  padding: var(--mg-density-card-padding);
  gap: var(--mg-density-card-gap);
  cursor: pointer;
  outline: none;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.catalog-card:hover,
.catalog-card:focus-visible {
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-lg);
  transform: translateY(-2px);
}

.card-head,
.card-footrow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.card-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.card-title {
  min-width: 0;
  overflow-wrap: anywhere;
  color: var(--mg-text-1);
  font-size: 16px;
  font-weight: 800;
}

.card-desc {
  margin: 0;
  color: var(--mg-text-2);
  font-size: 13px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
}

.card-footnote {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--mg-text-3);
  font-size: 12px;
}

.card-footrow {
  margin-top: auto;
  min-height: 28px;
}

/* 延迟加载哨兵复用 base.css 的 .mg-lazy-sentinel/.mg-lazy-more：滚动到底自动续拉，按钮可手动加载 */

@media (max-width: 768px) {
  .filter-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .keyword-input {
    width: 100%;
  }
}
</style>
