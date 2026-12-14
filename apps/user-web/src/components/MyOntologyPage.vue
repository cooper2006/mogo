<template>
  <div class="mg-page ontology-page">
    <header class="mg-page-head">
      <div class="mg-page-head__text">
        <h1 class="mg-page-title">{{ t('ontology_grant.title') }}</h1>
        <p class="mg-page-desc" :title="t('ontology_grant.subtitle')">{{ t('ontology_grant.subtitle') }}</p>
      </div>
      <div class="mg-page-actions">
        <n-button quaternary :loading="loading" @click="load">
          <template #icon>
            <n-icon><RefreshOutline /></n-icon>
          </template>
          {{ t('ontology_grant.refresh') }}
        </n-button>
      </div>
    </header>

    <div class="mg-stat-grid">
      <div class="mg-stat">
        <span class="mg-stat__label">{{ t('ontology_grant.metricTotal') }}</span>
        <span class="mg-stat__value">{{ grants.length }}</span>
        <span class="mg-stat__foot">{{ t('ontology_grant.metricTotalNote') }}</span>
      </div>
      <div class="mg-stat">
        <span class="mg-stat__label">{{ t('ontology_grant.metricWritable') }}</span>
        <span class="mg-stat__value">{{ writableCount }}</span>
        <span class="mg-stat__foot">{{ t('ontology_grant.metricWritableNote') }}</span>
      </div>
      <div class="mg-stat">
        <span class="mg-stat__label">{{ t('ontology_grant.metricDisabled') }}</span>
        <span class="mg-stat__value">{{ disabledCount }}</span>
        <span class="mg-stat__foot">{{ t('ontology_grant.metricDisabledNote') }}</span>
      </div>
    </div>

    <n-alert v-if="degraded" type="warning" :bordered="false" closable>
      {{ t('ontology_grant.degraded') }}
    </n-alert>

    <n-alert v-else-if="!loading && !grants.length" type="info" :bordered="false">
      {{ t('ontology_grant.empty') }}
    </n-alert>

    <n-alert v-else-if="disabledCount > 0" type="warning" :bordered="false">
      {{ t('ontology_grant.disabled_hint', { count: disabledCount }) }}
    </n-alert>

    <n-card class="list-card shell-card" :bordered="false" size="large">
        <n-data-table
          v-if="grants.length"
          :columns="columns"
          :data="pagedGrants"
          :loading="loading"
          :row-key="rowKey"
          :pagination="false"
        />
        <EmptyState v-else-if="!loading && !degraded" :title="t('ontology_grant.emptyTitle')">
          <p>{{ t('ontology_grant.emptyReason') }}</p>
          <p>{{ t('ontology_grant.emptyAction') }}</p>
        </EmptyState>
        <TablePagination
          v-if="grants.length"
          v-model:page="page"
          v-model:page-size="pageSize"
          :total="grants.length"
        />
    </n-card>

    <p class="footnote muted">
      {{ t('ontology_grant.footnote') }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { formatAppDateTime } from '../composables/appTimezone'
import { NAlert, NButton, NCard, NDataTable, NIcon, useMessage, type DataTableColumns } from 'naive-ui'
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue'
import { useClientPagination } from '../composables/useClientPagination'
import RefreshOutline from '@vicons/ionicons5/es/RefreshOutline'
import { t } from '../composables/i18n'
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue'
import { renderMgStatus, type MgStatusTone } from '../composables/mgStatus'
import {
  fetchMyOntologyGrants,
  type MyOntologyGrant,
  type OntologyAccessMode,
} from '../api/ontologyGrants'

const props = defineProps<{ back?: () => void }>()
defineEmits<{ back: [] }>()

const message = useMessage()
const loading = ref(false)
const grants = ref<MyOntologyGrant[]>([])
const degraded = ref(false)
const disabledCount = ref(0)
const { page, pageSize, pagedRows: pagedGrants } = useClientPagination(grants, { pageSize: 20 })


/** 访问模式 → 语义档：写入=警示（权限最高）、只读=成功、无=中性。 */
const modeTone = (mode: OntologyAccessMode): MgStatusTone => {
  if (mode === 'write') return 'warning'
  if (mode === 'read') return 'success'
  return 'neutral'
}


const modeLabel = (mode: OntologyAccessMode) => {
  if (mode === 'write') return t('ontology_grant.mode_write')
  if (mode === 'read') return t('ontology_grant.mode_read')
  return t('ontology_grant.mode_none')
}

const writableCount = computed(() => grants.value.filter(row => row.accessMode === 'write').length)

const rowKey = (row: MyOntologyGrant) => `${row.ontologyId}:${row.subjectType}:${row.priority}`

const columns: DataTableColumns<MyOntologyGrant> = [
  {
    title: t('ontology_grant.column_ontology'),
    key: 'ontologyId',
    ellipsis: { tooltip: true },
  },
  {
    title: t('ontology_grant.column_mode'),
    key: 'accessMode',
    width: 140,
    render: row => renderMgStatus(modeLabel(row.accessMode), modeTone(row.accessMode)),
  },
  {
    title: t('ontology_grant.column_source'),
    key: 'subjectType',
    width: 160,
    render: row =>
      row.subjectType === 'tenant' ? t('ontology_grant.source_tenant') : t('ontology_grant.source_user'),
  },
  {
    title: t('ontology_grant.column_visible'),
    key: 'visible',
    width: 110,
    render: row => renderMgStatus(
      row.visible ? t('ontology_grant.yes') : t('ontology_grant.no'),
      row.visible ? 'success' : 'neutral',
    ),
  },
  {
    title: t('ontology_grant.column_priority'),
    key: 'priority',
    width: 100,
  },
  {
    title: t('ontology_grant.column_updated'),
    key: 'updatedAt',
    width: 170,
    render: row => formatAppDateTime(row.updatedAt, '--'),
  },
]

async function load() {
  loading.value = true
  try {
    const data = await fetchMyOntologyGrants()
    grants.value = data.ontologies
    degraded.value = data.degraded
    disabledCount.value = data.disabledCount
  } catch (error: any) {
    degraded.value = true
    grants.value = []
    message.error(error?.response?.data?.detail || error?.message || t('ontology_grant.load_failed'))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
/* 卡片表面（圆角 / 描边 / 阴影）由 base.css 的 .shell-card 统一提供 */
.list-card {
  width: 100%;
  margin: 0;
}

.list-card :deep(.n-card-content) {
  display: flex;
  flex-direction: column;
}

.ontology-page {
  display: grid;
  gap: var(--mg-space-4);
  align-content: start;
  height: 100%;
  overflow: auto;
}
.muted {
  color: var(--mg-text-2);
}
.footnote {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
}
@media (max-width: 860px) {
  .ontology-page .mg-page-head {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
