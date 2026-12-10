<script setup lang="ts">
import { t } from '@/composables/i18n';
import { renderMgStatus } from '@/composables/mgStatus';
import { computed, h, onMounted, reactive, ref } from 'vue';
import { NButton, NCard, NDataTable, NInput, NPagination, NSelect, NSpace, type DataTableColumns } from 'naive-ui';
import PageIntro from '@/components/PageIntro.vue';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import { fetchEgressLogs, type EgressLogEntry } from '@/api/egress';

const loading = ref(false);
const rows = ref<EgressLogEntry[]>([]);
const errorMsg = ref('');

const filters = reactive({
  event: '',
  domain: '',
  page: 1,
  pageSize: 20,
});
const total = ref(0);

const eventOptions = [
  { label: '全部判定', value: '' },
  { label: 'allowed（放行）', value: 'egress.allowed' },
  { label: 'denied（拒绝）', value: 'egress.denied' },
];

async function load() {
  loading.value = true;
  errorMsg.value = '';
  try {
    const data = await fetchEgressLogs({
      page: filters.page,
      page_size: filters.pageSize,
      event: filters.event || undefined,
      domain: filters.domain.trim() || undefined,
    });
    rows.value = data.items;
    total.value = data.total;
  } catch (e) {
    errorMsg.value = String(e);
  } finally {
    loading.value = false;
  }
}

function search() {
  filters.page = 1;
  void load();
}

function urlOf(row: EgressLogEntry) {
  return row.details?.url_safe || row.details?.domain || '—';
}

const pagination = computed(() => ({
  page: filters.page,
  pageSize: filters.pageSize,
  showSizePicker: true,
  pageSizes: [20, 50, 100],
  prefix: ({ itemCount }: { itemCount?: number }) => `共 ${itemCount ?? 0} 条`,
}));

// 保留 computed 以便未来需要时传给 NDataTable；当前由独立 NPagination 渲染。
void pagination;

function onPageChange(page: number) {
  filters.page = page;
  void load();
}

function onPageSizeChange(pageSize: number) {
  filters.pageSize = pageSize;
  filters.page = 1;
  void load();
}

const columns = computed<DataTableColumns<EgressLogEntry>>(() => [
  {
    title: '时间',
    key: 'occurred_at',
    width: 175,
    render: (row) => formatAdminDateTime(row.occurred_at, '-'),
  },
  {
    title: '租户',
    key: 'tenant_id',
    width: 100,
    render: (row) => row.tenant_id,
  },
  {
    title: '工具/能力',
    key: 'capability',
    width: 140,
    render: (row) => row.details?.capability || '—',
  },
  {
    title: '目标 URL',
    key: 'url',
    minWidth: 200,
    render: (row) => urlOf(row),
  },
  {
    title: '判定结果',
    key: 'event',
    width: 130,
    render: (row) =>
      renderMgStatus(row.event === 'egress.allowed' ? 'allowed' : 'denied', row.event === 'egress.allowed' ? 'success' : 'danger'),
  },
  {
    title: '原因',
    key: 'reason',
    minWidth: 200,
    render: (row) => row.details?.reason || '—',
  },
]);

onMounted(load);
</script>

<template>
  <div class="page-container mg-page--wide">
    <PageIntro
      :title="t('出站审计日志')"
      description="运行时出站判定（egress.allowed / egress.denied）的审计轨迹：未命中白名单的出站调用被拒并落此记录。"
      :tags="['038 出站沙箱', '审计']"
    />
    <NCard class="list-card shell-card" :bordered="false" size="large">
      <div class="toolbar-row">
        <NSpace align="center">
          <NSelect v-model:value="filters.event" :options="eventOptions" style="width: 160px" @update:value="search" />
          <NInput
            v-model:value="filters.domain"
            :placeholder="t('按域名过滤')"
            style="width: 220px"
            clearable
            @keyup.enter="search"
            @clear="search"
          />
        </NSpace>
        <NButton size="small" type="primary" @click="search">{{ t('查询') }}</NButton>
      </div>

      <p v-if="errorMsg" style="color: #d03050">{{ errorMsg }}</p>

      <div class="table-scroll">
        <NDataTable
          :columns="columns"
          :data="rows"
          :loading="loading"
          :row-key="(row: EgressLogEntry) => row.action_id || row.occurred_at"
          :pagination="false"
          size="small"
        />
      </div>
      <div class="pager-row">
        <span class="pager-total">{{ t('共 {count} 条', { count: total }) }}</span>
        <NPagination
          :page="filters.page"
          :page-size="filters.pageSize"
          :item-count="total"
          :show-size-picker="true"
          :page-sizes="[20, 50, 100]"
          @update:page="onPageChange"
          @update:page-size="onPageSizeChange"
        />
      </div>
      <p v-if="!loading && !errorMsg && rows.length === 0" style="color: #888">{{ t('暂无审计记录。') }}</p>
    </NCard>
  </div>
</template>
<style scoped>
.page-container {
  height: 100%;
  min-height: 0;
}
.list-card {
  width: 100%;
  margin: 0;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.list-card :deep(.n-card__content) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.toolbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.toolbar-row > :last-child {
  margin-left: auto;
}

/* 表格区自己滚动，分页行固定在卡片底部；否则 20 行表格会把分页器挤出被裁剪的卡片 */
.table-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.pager-row {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--mg-divider, #eaeaea);
}

.pager-total {
  color: var(--mg-text-3, #999);
  font-size: var(--mg-font-size-sm, 12px);
  white-space: nowrap;
}
</style>
