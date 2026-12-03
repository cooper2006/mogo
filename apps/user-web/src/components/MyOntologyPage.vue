<template>
  <div class="mg-page ontology-page">
    <header class="page-head">
      <div class="head-text">
        <h1 class="mg-page-title">{{ t('ontology_grant.title') }}</h1>
        <p class="mg-page-desc" :title="t('ontology_grant.subtitle')">{{ t('ontology_grant.subtitle') }}</p>
      </div>
      <n-button quaternary :loading="loading" @click="load">
        <template #icon>
          <n-icon><RefreshOutline /></n-icon>
        </template>
        {{ t('ontology_grant.refresh') }}
      </n-button>
    </header>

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
          :data="grants"
          :loading="loading"
          :row-key="rowKey"
        />
        <n-empty v-else-if="!loading && !degraded" :description="t('ontology_grant.empty')" />
    </n-card>

    <p class="footnote muted">
      {{ t('ontology_grant.footnote') }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import { formatAppDateTime } from '../composables/appTimezone'
import { NAlert, NButton, NCard, NDataTable, NEmpty, NIcon, NTag, useMessage, type DataTableColumns } from 'naive-ui'
import RefreshOutline from '@vicons/ionicons5/es/RefreshOutline'
import { t } from '../composables/i18n'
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


const modeLabel = (mode: OntologyAccessMode) => {
  if (mode === 'write') return t('ontology_grant.mode_write')
  if (mode === 'read') return t('ontology_grant.mode_read')
  return t('ontology_grant.mode_none')
}

const modeTagType = (mode: OntologyAccessMode) => {
  if (mode === 'write') return 'warning'
  if (mode === 'read') return 'success'
  return 'default'
}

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
    render: row =>
      h(NTag, { type: modeTagType(row.accessMode), size: 'small', bordered: false }, { default: () => modeLabel(row.accessMode) }),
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
    render: row => (row.visible ? t('ontology_grant.yes') : t('ontology_grant.no')),
  },
  {
    title: t('ontology_grant.column_priority'),
    key: 'priority',
    width: 100,
  },
  {
    title: t('ontology_grant.column_updated'),
    key: 'updatedAt',
    width: 190,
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
  overflow: hidden;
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
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.head-text h1 {
  margin: 0;
  font-weight: 600;
}
.head-text p {
  margin: 4px 0 0;
  font-size: 12px;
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
  .page-head {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
