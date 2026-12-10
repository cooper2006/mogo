<template>
  <div class="mg-page mg-page--wide employees-page">
    <n-card class="list-card shell-card" :bordered="false" size="large">
      <div class="list-filter-row">
        <n-space align="center" :size="10" class="filter-left">
          <n-input v-model:value="filters.keyword" clearable :placeholder="t('搜索员工名称或描述')" class="keyword-input" />
          <n-select v-model:value="filters.status" clearable :options="statusOptions" :placeholder="t('状态')" style="width: 140px" />
        </n-space>
        <n-space :size="10" class="filter-right">
          <n-button secondary @click="loadRows">{{ t('刷新') }}</n-button>
          <n-button type="primary" strong @click="goCreate">{{ t('新建数字员工') }}</n-button>
        </n-space>
      </div>

      <div ref="listBodyRef" class="list-body">
        <n-spin :show="loading">
          <div v-if="filteredRows.length" class="employee-grid">
            <div v-for="row in visibleRows" :key="row.id" class="employee-card mg-grid-card" role="button" tabindex="0" @click="goEdit(row.id)" @keydown.enter="goEdit(row.id)">
              <div class="card-head">
                <span class="mg-status" :class="`mg-status--${statusTone(row.status)}`">
                  {{ statusLabel(row.status) }}
                </span>
                <n-space align="center" :size="8">
                  <span v-if="isListed(row)" class="mg-status mg-status--info">{{ t('已上架') }}</span>
                  <span class="status-switch-label">{{ row.status === 'active' ? t('启用') : t('停用') }}</span>
                  <n-switch
                    :value="row.status === 'active'"
                    size="small"
                    :disabled="row.status === 'archived'"
                    @click.stop
                    @update:value="(value: boolean) => toggleStatus(row, value)"
                  />
                </n-space>
              </div>

              <div class="card-title">{{ row.name || t('未命名员工') }}</div>
              <div class="card-desc">{{ row.description || t('未填写说明') }}</div>

              <div class="tag-row">
                <n-tag v-for="cap in enabledCapabilities(row)" :key="cap" size="small" :bordered="false" class="cap-tag">{{ cap }}</n-tag>
                <span v-if="!enabledCapabilities(row).length" class="no-tag">{{ t('未开启能力') }}</span>
              </div>

              <div class="card-footrow">
                <div class="card-footnote">{{ t('成员 {count} · {time}', { count: row.memberUserIds.length, time: formatAdminDateTime(row.updatedAt, t('暂无记录')) }) }}</div>
                <TableActionButtons :actions="cardActions(row)" />
              </div>
            </div>
            <div ref="sentinelRef" class="mg-lazy-sentinel">
              <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
            </div>
          </div>

          <div v-else class="empty-shell">
            <div class="empty-title">{{ t('暂未配置数字员工') }}</div>
            <div class="empty-desc">{{ t('创建第一个数字员工，为团队提供专属 Agent 能力。') }}</div>
            <n-space justify="center">
              <n-button type="primary" @click="goCreate">{{ t('新建数字员工') }}</n-button>
            </n-space>
          </div>
        </n-spin>
      </div>
    </n-card>

    <n-modal
      v-model:show="deleteConfirmVisible"
      preset="dialog"
      type="warning"
      :title="t('删除数字员工')"
      :positive-text="t('删除')"
      :negative-text="t('取消')"
      :positive-button-props="{ type: 'error', loading: deleting }"
      @positive-click="confirmRemove"
    >
      {{ t('确定删除「{name}」吗？删除后历史会话保留溯源，但员工将不可再被使用。', { name: pendingDeleteRow?.name || t('未命名员工') }) }}
    </n-modal>

    <n-modal
      v-model:show="statusConfirmVisible"
      preset="dialog"
      type="warning"
      :title="pendingStatusValue ? t('启用') : t('停用')"
      :positive-text="pendingStatusValue ? t('确认启用') : t('确认停用')"
      :negative-text="t('取消')"
      :positive-button-props="{ type: pendingStatusValue ? 'primary' : 'warning', loading: statusUpdating }"
      @positive-click="confirmToggleStatus"
    >
      {{ pendingStatusText }}
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { useMessage } from 'naive-ui';
import TableActionButtons from '@/components/TableActionButtons.vue';
import type { TableAction } from '@/utils/tableActions';
import { t } from '@/composables/i18n';
import { useLazyReveal } from '@/composables/useLazyReveal';
import type { MgStatusTone } from '@/composables/mgStatus';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import {
  deleteEmployee,
  listEmployees,
  setEmployeeStatus,
  type EmployeeCapabilityKey,
  type EmployeeItem,
  type EmployeeStatus,
} from '@/api/employees';
import {
  fetchPortalListings,
  publishPortalListing,
  unpublishPortalListing,
  type PortalListing,
} from '@/api/portal';

const CAPABILITY_LABELS: Record<EmployeeCapabilityKey, string> = {
  content_generation: t('内容生成'),
  image_generation: t('图像生成'),
  code_generation: t('代码生成'),
  browser_automation: t('浏览器自动化'),
  internal_knowledge: t('内部知识'),
};

const router = useRouter();
const message = useMessage();
const rows = ref<EmployeeItem[]>([]);
const loading = ref(false);
const deleting = ref(false);
const statusUpdating = ref(false);
const deleteConfirmVisible = ref(false);
const pendingDeleteRow = ref<EmployeeItem | null>(null);
const statusConfirmVisible = ref(false);
const pendingStatusRow = ref<EmployeeItem | null>(null);
const pendingStatusValue = ref(false);
const pendingStatusText = ref('');

/** 门户上架态：员工以 `asset_type=employee` + `asset_key=employees._id` 登记。 */
const listings = ref<PortalListing[]>([]);
const publishingId = ref('');

const filters = ref({
  keyword: '',
  status: null as EmployeeStatus | null,
});

const statusOptions = computed(() => [
  { label: t('启用'), value: 'active' },
  { label: t('停用'), value: 'disabled' },
  { label: t('已归档'), value: 'archived' },
]);

const filteredRows = computed(() => {
  const keyword = filters.value.keyword.trim().toLowerCase();
  return rows.value.filter((row) => {
    const keywordHit = !keyword
      || row.name.toLowerCase().includes(keyword)
      || row.description.toLowerCase().includes(keyword);
    const statusHit = !filters.value.status || row.status === filters.value.status;
    return keywordHit && statusHit;
  });
});
const listBodyRef = ref<HTMLElement | null>(null);
const { visible: visibleRows, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filteredRows, { root: listBodyRef });
watch([() => filters.value.keyword, () => filters.value.status], reset);

function statusLabel(status: EmployeeStatus): string {
  if (status === 'active') return t('启用');
  if (status === 'disabled') return t('停用');
  return t('已归档');
}

/** 员工状态 → 语义档：启用=success，停用=warning，已归档=neutral。 */
function statusTone(status: EmployeeStatus): MgStatusTone {
  if (status === 'active') return 'success';
  if (status === 'disabled') return 'warning';
  return 'neutral';
}

function enabledCapabilities(row: EmployeeItem): string[] {
  return (Object.entries(row.capabilities || {}) as Array<[EmployeeCapabilityKey, boolean]>)
    .filter(([, enabled]) => enabled)
    .map(([key]) => CAPABILITY_LABELS[key] || key);
}

function goCreate() {
  router.push('/assets/employees/create');
}

function goEdit(id: string) {
  router.push(`/assets/employees/edit/${id}`);
}

/** 该员工是否已上架门户。 */
function isListed(row: EmployeeItem): boolean {
  return listings.value.some(
    (l) => l.asset_type === 'employee' && l.asset_key === row.id && l.published === true,
  );
}

/** 卡片操作按钮（统一样式：浅灰药丸 + 线性图标 + 语义色）。 */
function cardActions(row: EmployeeItem): TableAction[] {
  return [
    {
      label: isListed(row) ? t('下架') : t('上架'),
      icon: isListed(row) ? 'offline' : 'publish',
      tone: isListed(row) ? 'warning' : 'default',
      loading: publishingId.value === row.id,
      onClick: () => toggleListing(row),
    },
    { label: t('编辑'), icon: 'edit', onClick: () => goEdit(row.id) },
    { label: t('删除'), icon: 'delete', tone: 'error', disabled: row.status === 'archived', onClick: () => askRemove(row) },
  ];
}

/** 上架 / 下架员工（037 门户；员工开通走认领审批链，管理员可直接上架目录）。 */
async function toggleListing(row: EmployeeItem) {
  if (publishingId.value) return;
  publishingId.value = row.id;
  try {
    if (isListed(row)) {
      await unpublishPortalListing('employee', row.id);
      message.success(t('已下架'));
    } else {
      if (row.status !== 'active') {
        message.warning(t('该员工当前不可用，无法上架'));
        return;
      }
      await publishPortalListing({ assetType: 'employee', assetKey: row.id, category: '' });
      message.success(t('上架成功，门户目录即时生效'));
    }
    await loadListings();
  } catch (error: any) {
    const status = error?.response?.status;
    const detail = error?.response?.data?.detail;
    if (status === 404) message.error(t('资产不存在'));
    else if (status === 409) message.error(t('资产当前不可用（未发布 / 非 active），无法上架'));
    else if (status === 403) message.error(t('无权上架该资产（仅 owner 或门户管理员）'));
    else message.error(detail || t('上架失败'));
  } finally {
    publishingId.value = '';
  }
}

async function loadListings() {
  try {
    listings.value = await fetchPortalListings({ publishedOnly: false });
  } catch {
    listings.value = [];
  }
}

async function loadRows() {
  loading.value = true;
  try {
    const page = await listEmployees();
    rows.value = page.items;
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('加载数字员工失败'));
  } finally {
    loading.value = false;
  }
}

async function toggleStatus(row: EmployeeItem, enabled: boolean) {
  if (row.status === 'archived') return;
  pendingStatusRow.value = row;
  pendingStatusValue.value = enabled;
  pendingStatusText.value = enabled
    ? t('确定启用「{name}」吗？启用后该员工将可被成员选择使用。', { name: row.name || t('未命名员工') })
    : t('确定停用「{name}」吗？停用后该员工不可再被选择，已有会话保留。', { name: row.name || t('未命名员工') });
  statusConfirmVisible.value = true;
}

async function confirmToggleStatus() {
  if (!pendingStatusRow.value) return false;
  statusUpdating.value = true;
  try {
    await setEmployeeStatus(pendingStatusRow.value.id, pendingStatusValue.value ? 'active' : 'disabled');
    message.success(pendingStatusValue.value ? t('员工已启用') : t('员工已停用'));
    statusConfirmVisible.value = false;
    pendingStatusRow.value = null;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('状态更新失败'));
    return false;
  } finally {
    statusUpdating.value = false;
  }
  return true;
}

function askRemove(row: EmployeeItem) {
  if (row.status === 'archived') return;
  pendingDeleteRow.value = row;
  deleteConfirmVisible.value = true;
}

async function confirmRemove() {
  if (!pendingDeleteRow.value) return false;
  deleting.value = true;
  try {
    await deleteEmployee(pendingDeleteRow.value.id);
    message.success(t('数字员工已删除'));
    deleteConfirmVisible.value = false;
    pendingDeleteRow.value = null;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('删除失败'));
    return false;
  } finally {
    deleting.value = false;
  }
  return true;
}

onMounted(async () => {
  await Promise.all([loadRows(), loadListings()]);
});
</script>

<style scoped>
.employees-page {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.list-card {
  width: 100%;
  margin: 0 0 0;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.list-card :deep(.n-card__content) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.filter-left {
  flex-wrap: wrap;
}

.keyword-input {
  width: 360px;
}

.filter-right {
  flex-wrap: wrap;
}

.list-filter-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 0 32px 16px;
  margin: 0 -32px 16px;
  border-bottom: 1px solid var(--mg-border);
}

.list-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-gutter: stable;
}

.employee-grid {
  display: grid;
  padding-top: 2px;
  grid-template-columns: repeat(auto-fill, minmax(var(--mg-density-card-min-width), 1fr));
  gap: var(--mg-density-grid-gap);
}

.employee-card {
  min-height: var(--mg-density-card-min-height);
  padding: var(--mg-density-card-padding);
  display: flex;
  flex-direction: column;
  gap: 10px;
  cursor: pointer;
  outline: none;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s ease;
}

.employee-card:hover,
.employee-card:focus-visible {
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-raised-hover);
  transform: translateY(-2px);
}

.card-head,
.card-footrow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.card-title {
  color: var(--mg-text-1);
  font-size: 16px;
  font-weight: 800;
}

.card-desc {
  color: var(--mg-text-2);
  font-size: 13px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
}

.card-footnote,
.no-tag {
  color: var(--mg-text-3);
  font-size: 12px;
}

.status-switch-label {
  color: var(--mg-text-2);
  font-size: 12px;
  white-space: nowrap;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 24px;
}

.cap-tag {
  background: var(--mg-bg-subtle);
}

.card-footrow {
  margin-top: auto;
  min-height: 28px;
}

.card-footnote {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-shell {
  min-height: 320px;
  border: 1px dashed var(--mg-border);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  text-align: center;
  background: var(--mg-gradient-empty);
}

.empty-title {
  color: var(--mg-text-1);
  font-size: 24px;
  line-height: 1.2;
  font-weight: 800;
}

.empty-desc {
  color: var(--mg-text-2);
  font-size: 14px;
}

@media (max-width: 1200px) {
  .employee-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .employee-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .list-filter-row {
    flex-direction: column;
    align-items: stretch;
  }

  .keyword-input {
    width: 100%;
  }
}
</style>
