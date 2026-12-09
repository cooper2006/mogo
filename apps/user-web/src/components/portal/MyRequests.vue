<template>
  <div class="portal-my-requests">
    <header class="list-head">
      <n-space align="center" :size="8">
        <n-select
          v-model:value="statusFilter"
          :options="statusOptions"
          size="small"
          style="width: 160px"
          :placeholder="t('portal.request.all_status')"
          clearable
          @update:value="applyFilter"
        />
        <span class="mg-caption">{{ t('portal.request.count', { count: total }) }}</span>
      </n-space>
      <n-button quaternary size="small" :loading="loading" @click="load">{{ t('ui.refresh') }}</n-button>
    </header>

    <div v-if="statusFilter" class="mg-chips">
      <span class="mg-caption">{{ t('plugins.filtering') }}</span>
      <span class="mg-chip">
        {{ t(`portal.status.${statusFilter}`) }}
        <button
          type="button"
          class="mg-chip__close"
          :aria-label="t('plugins.clearFilterScope')"
          :title="t('plugins.clearFilterScope')"
          @click="clearStatusFilter"
        >
          <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
            <path d="M18 6 6 18" />
            <path d="m6 6 12 12" />
          </svg>
        </button>
      </span>
    </div>

    <n-alert v-if="error" type="error" :bordered="false">{{ error }}</n-alert>

    <n-spin :show="loading">
      <n-data-table
        v-if="items.length"
        :columns="columns"
        :data="items"
        :bordered="false"
        size="small"
        :pagination="false"
      />
      <div v-else-if="!loading && !error" class="mg-empty-state">
        <h3>{{ t('portal.request.emptyTitle') }}</h3>
        <p>{{ t('portal.request.emptyReason') }}</p>
        <p>{{ t('portal.request.emptyAction') }}</p>
      </div>
    </n-spin>

    <div v-if="total > pageSize" class="pager-row">
      <n-pagination
        v-model:page="page"
        :page-size="pageSize"
        :item-count="total"
        @update:page="load"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { h, onMounted, ref } from 'vue'
import { NAlert, NButton, NDataTable, NPagination, NSelect, NSpace, NSpin, useDialog, useMessage, type DataTableColumns } from 'naive-ui'
import { useI18n } from '@/composables/i18n'
import { formatAppDateTime } from '@/composables/appTimezone'
import { renderMgStatus, type MgStatusTone } from '@/composables/mgStatus'
import {
  fetchMyPortalRequests,
  revokeMyPortalRequest,
  type PortalAssetType,
  type PortalMyRequest,
  type PortalRequestStatus,
} from '../../api/portal'

const emit = defineEmits<{ open: [assetType: PortalAssetType, assetKey: string]; changed: [] }>()

const { t } = useI18n()
const message = useMessage()
const dialog = useDialog()
const loading = ref(false)
const error = ref('')
const items = ref<PortalMyRequest[]>([])
const total = ref(0)
/** 服务端分页：/portal/requests/mine 支持 page/page_size，此前写死第 1 页 50 条，
 *  超过 50 条的申请在界面上看不到。 */
const page = ref(1)
const pageSize = 20
const statusFilter = ref<PortalRequestStatus | null>(null)

const statusOptions = (['applied', 'granted', 'rejected', 'revoked', 'expired'] as PortalRequestStatus[]).map(value => ({
  label: t(`portal.status.${value}`),
  value,
}))

const statusTone = (status: string): MgStatusTone => {
  if (status === 'granted') return 'success'
  if (status === 'applied' || status === 'approved') return 'info'
  if (status === 'rejected') return 'danger'
  if (status === 'revoked') return 'warning'
  if (status === 'expired') return 'neutral'
  return 'neutral'
}

const formatTime = (value?: string | null) => (value ? formatAppDateTime(value) : t('portal.d.missing'))

function clearStatusFilter() {
  statusFilter.value = null
  applyFilter()
}

/** 换筛选条件时回到第 1 页，否则会停在旧页码上查不到数据。 */
function applyFilter() {
  page.value = 1
  void load()
}

function revoke(row: PortalMyRequest) {
  dialog.warning({
    title: t('portal.revoke'),
    content: t('portal.request.confirm_revoke', { name: row.asset_name || row.asset_key }),
    positiveText: t('portal.request.revoke_confirm'),
    negativeText: t('ui.cancel'),
    onPositiveClick: async () => {
      try {
        await revokeMyPortalRequest(row.request_id, t('portal.request.revoke_reason'))
        message.success(t('portal.request.revoke_success'))
        await load()
        emit('changed')
      } catch (err: any) {
        message.error(err?.response?.data?.detail || t('portal.operation_failed'))
      }
    },
  })
}

const columns: DataTableColumns<PortalMyRequest> = [
  {
    title: t('portal.request.column.asset'),
    key: 'asset_name',
    render: row =>
      h(
        NButton,
        { text: true, type: 'primary', onClick: () => emit('open', row.asset_type, row.asset_key) },
        { default: () => row.asset_name || row.asset_key },
      ),
  },
  {
    title: t('portal.request.column.status'),
    key: 'status',
    width: 130,
    render: row => renderMgStatus(t(`portal.status.${row.status}`), statusTone(row.status)),
  },
  { title: t('portal.request.column.applied'), key: 'applied_at', width: 180, render: row => formatTime(row.applied_at) },
  { title: t('portal.request.column.granted'), key: 'granted_at', width: 180, render: row => formatTime(row.granted_at) },
  { title: t('portal.request.column.expires'), key: 'expires_at', width: 180, render: row => formatTime(row.expires_at) },
  { title: t('portal.request.column.reason'), key: 'reason', render: row => row.decided_reason || row.reason || t('portal.d.missing') },
  {
    title: t('portal.request.column.actions'),
    key: 'actions',
    width: 100,
    render: row =>
      row.status === 'granted'
        ? h(NButton, { size: 'tiny', quaternary: true, type: 'warning', onClick: () => revoke(row) }, { default: () => t('portal.request.revoke_confirm') })
        : null,
  },
]

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await fetchMyPortalRequests({
      status: statusFilter.value || '',
      page: page.value,
      pageSize,
    })
    items.value = result.items
    total.value = result.total
    // 撤销/筛选后当前页可能越界（例如只剩上一页），回退到最后一页而不是显示空表
    if (!result.items.length && page.value > 1 && result.total > 0) {
      page.value = Math.max(1, Math.ceil(result.total / pageSize))
      loading.value = false
      return load()
    }
  } catch (err: any) {
    error.value = err?.response?.data?.detail || t('portal.request.load_failed')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--mg-space-3);
  margin-bottom: var(--mg-space-3);
}
.pager-row {
  display: flex;
  justify-content: flex-end;
  margin-top: var(--mg-space-3);
}
</style>
