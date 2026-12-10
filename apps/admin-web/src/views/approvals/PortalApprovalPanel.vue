<!--
  063 T001 —— 申领审批（portal 来源）功能面板。

  从 037/045 的独立「资产审批」页（views/portal/PortalApprovalPage.vue）
  抽出的可复用组件：待审批聚合卡片 + 全部申领单表格 + 批准/拒绝/回收决策弹层
  + 状态筛选 + 045 资产互链聚焦。

  数据源与决策链路保持原样（061 口径：portal 不切换内核）：
    - 列表 GET /api/v1/portal/approvals（旧状态机真实可决策数据）
    - 决策 POST /api/v1/portal/approvals/{id}/decide
    - 回收 POST /api/v1/portal/requests/{id}/revoke
  本组件不读取 056 影子待办票据（shadowOnly 不可消费）。

  对外契约：
    props.active          父级来源 tab 是否选中（用于首屏/切回时加载）
    props.focusAsset      045 互链聚焦的资产 { type, key }
    props.focusRequestId  统一待办点「查看」时聚焦的申领单 request_id
    emit('changed')       任一决策成功并刷新后通知父级（待办计数刷新）
    emit('clearFocus')    用户清除聚焦（父级负责清 query）
    expose reload()       供父级主动刷新
-->
<script setup lang="ts">
import { t } from '@/composables/i18n';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import { computed, h, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import {
  NAlert,
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NTabPane,
  NTabs,
  NTag,
  useMessage,
  type DataTableColumns,
} from 'naive-ui';
import { actionSpace, type TableAction } from '../../utils/tableActions';
import TablePagination from '@/components/TablePagination.vue';
import {
  decidePortalApproval,
  fetchPortalApprovals,
  portalStatusLabel,
  revokePortalGrant,
  type PortalApprovalItem,
  type PortalRequestStatus,
} from '@/api/portal';
import { useAssetCatalog } from '@/composables/useAssetCatalog';
import { assetTypeLabel } from '@/api/assetTypes';
import { useLazyReveal } from '@/composables/useLazyReveal';

const props = withDefaults(
  defineProps<{
    /** 父级来源 tab 是否选中本面板。 */
    active?: boolean;
    /** 045 互链：聚焦某个资产的申领记录（asset_type + asset_key）。 */
    focusAsset?: { type: string; key: string } | null;
    /** 统一待办点「查看」时聚焦的申领单 request_id。 */
    focusRequestId?: string | null;
  }>(),
  { active: true, focusAsset: null, focusRequestId: null },
);

const emit = defineEmits<{
  (e: 'changed'): void;
  (e: 'clearFocus'): void;
}>();

const message = useMessage();
const router = useRouter();

// 045 资产中心共享数据源（§4 同一 join）：审批详情直接带出该资产的评级与 owner。
const catalog = useAssetCatalog();

const focusKey = computed(() => (props.focusAsset ? `${props.focusAsset.type}:${props.focusAsset.key}` : ''));
const hasFocus = computed(() => Boolean(focusKey.value) || Boolean(props.focusRequestId));

const tab = ref<'applied' | 'all'>(hasFocus.value ? 'all' : 'applied');
const loading = ref(false);
const errorMsg = ref('');
const rows = ref<PortalApprovalItem[]>([]);

// 决策弹层（批准 / 拒绝 / 回收共用 reason 输入）
const modalVisible = ref(false);
const modalMode = ref<'approve' | 'reject' | 'revoke'>('approve');
const target = ref<PortalApprovalItem | null>(null);
const reason = ref('');
const submitting = ref(false);

const statusOptions = [
  { label: t('全部'), value: 'all' },
  ...(['applied', 'granted', 'rejected', 'revoked', 'expired'] as PortalRequestStatus[]).map((value) => ({
    label: portalStatusLabel(value),
    value,
  })),
];
const filterStatus = ref<PortalRequestStatus | 'all'>('all');

const pendingCount = computed(() => rows.value.filter((row) => row.status === 'applied').length);

/** 聚焦口径：申领单 > 资产 > 全量（三者互斥，避免混排误导）。 */
const filteredRows = computed(() => {
  if (props.focusRequestId) {
    return rows.value.filter((row) => row.request_id === props.focusRequestId);
  }
  if (props.focusAsset) {
    return rows.value.filter(
      (row) => row.asset_type === props.focusAsset?.type && row.asset_key === props.focusAsset?.key,
    );
  }
  return rows.value;
});

const page = ref(1);
const pageSize = 20;
const pagedRows = computed(() => filteredRows.value.slice((page.value - 1) * pageSize, page.value * pageSize));
watch(filteredRows, (list) => {
  const maxPage = Math.max(1, Math.ceil(list.length / pageSize));
  if (page.value > maxPage) page.value = maxPage;
});

const focusHint = computed(() => {
  if (props.focusRequestId) return `${t('已定位到申领单')} ${props.focusRequestId}`;
  if (focusKey.value) return `${t('已聚焦资产')} ${focusKey.value}`;
  return '';
});

/** 045 FR-12：applied 态按 `asset_type:asset_key` 聚合为资产卡片。 */
interface AppliedGroup {
  type: string;
  key: string;
  name: string;
  items: PortalApprovalItem[];
}

const appliedGroups = computed<AppliedGroup[]>(() => {
  const map = new Map<string, AppliedGroup>();
  for (const row of filteredRows.value) {
    const groupKey = `${row.asset_type}:${row.asset_key}`;
    const group = map.get(groupKey) ?? {
      type: row.asset_type,
      key: row.asset_key,
      name: row.asset_name || row.asset_key,
      items: [],
    };
    group.items.push(row);
    map.set(groupKey, group);
  }
  return [...map.values()];
});
// 待审批按资产聚合，卡片可能很多（同资产多申领单），DOM 只渲染前 N 张，滚到哨兵再放行。
// 与 ToolsPage / ModelsPage / AssetsPage 同一口径（useLazyReveal 为两端同源文件）。
const {
  visible: revealedGroups,
  hasMore: hasMoreGroups,
  sentinelRef,
  revealMore,
  reset: resetReveal,
} = useLazyReveal(appliedGroups, { step: 2 });
// 切 tab / 改状态筛选后回到第一批，避免落在上一轮的续渲位置
watch([tab, filterStatus], () => resetReveal());

/** 卡片对应的资产中心视图（评级 / 上架）。 */
function groupAsset(group: AppliedGroup) {
  const key = `${group.type}:${group.key}`;
  const asset = catalog.byKey.value.get(key);
  if (asset) return asset;
  // 编排/模板等目录外类型：评级/上架态仍读单一数据源（045 六类同口径）。
  const rating = catalog.ratingByKey.value.get(key);
  const listing = catalog.listingByKey.value.get(key);
  if (!rating && !listing) return undefined;
  return { level: rating?.level ?? null, listed: listing?.published === true };
}

/** 卡片点击跳资产中心对应资产（模板跳模板管理页）。 */
function goAsset(group: AppliedGroup) {
  if (group.type === 'employee_template' || group.type === 'sop_template') {
    router.push({ path: '/assets/templates' });
    return;
  }
  router.push({ path: '/assets', query: { asset_type: group.type, asset_key: group.key } });
}

async function load() {
  loading.value = true;
  errorMsg.value = '';
  try {
    rows.value = await fetchPortalApprovals({ status: tab.value === 'applied' ? 'applied' : filterStatus.value });
  } catch (e: any) {
    errorMsg.value = e?.response?.data?.detail || String(e);
  } finally {
    loading.value = false;
  }
}

function openModal(row: PortalApprovalItem, mode: 'approve' | 'reject' | 'revoke') {
  target.value = row;
  modalMode.value = mode;
  reason.value = '';
  modalVisible.value = true;
}

const modalTitle = computed(() => {
  if (modalMode.value === 'approve') return t('批准申领并开通');
  if (modalMode.value === 'reject') return t('拒绝申领');
  return t('回收已开通授权');
});

/** 决策弹层目标资产：从共享数据源取评级 + owner。 */
const modalAsset = computed(() => {
  const current = target.value;
  if (!current) return null;
  return catalog.byKey.value.get(`${current.asset_type}:${current.asset_key}`) ?? null;
});

/** 从异常中取出响应状态码与错误详情。 */
function readErrorResponse(error: unknown): { status?: number; detail?: string } {
  const response = (error as { response?: unknown }).response;
  if (!response || typeof response !== 'object') return {};
  const body = response as { status?: number; data?: { detail?: string } };
  return { status: body.status, detail: body.data?.detail };
}

/** 审批失败提示：区分自审拦截、权限不足与其他错误。 */
function reportApprovalError(error: unknown) {
  const { status, detail } = readErrorResponse(error);
  if (status === 403 && detail === 'self_approval_forbidden') {
    message.error(t('不能审批自己提交的申领（防自审）'));
    return;
  }
  if (status === 403) {
    message.error(t('缺少权限：需要 portal:approve'));
    return;
  }
  message.error(detail || t('操作失败'));
}

/** 按决策结果提示：未变更、已开通、已拒绝。 */
function reportDecisionResult(result: { changed: boolean; status: string }) {
  if (!result.changed) {
    message.warning(t('该申领单已被处理，未重复执行'));
    return;
  }
  if (result.status === 'granted') {
    message.success(t('已批准并开通 asset:use 授权'));
    return;
  }
  if (result.status === 'rejected') message.success(t('已拒绝申领'));
}

/** 执行批准 / 拒绝 / 回收决策并按结果提示。 */
async function applyApprovalDecision(row: PortalApprovalItem) {
  if (modalMode.value === 'revoke') {
    await revokePortalGrant(row.request_id, reason.value.trim());
    message.success(t('已回收，授权即时失效'));
    return;
  }
  const result = await decidePortalApproval(row.request_id, {
    approved: modalMode.value === 'approve',
    reason: reason.value.trim(),
  });
  reportDecisionResult(result);
}

async function submit() {
  const row = target.value;
  if (!row) return;
  submitting.value = true;
  try {
    await applyApprovalDecision(row);
    modalVisible.value = false;
    await load();
    emit('changed');
  } catch (error) {
    reportApprovalError(error);
  } finally {
    submitting.value = false;
  }
}

const statusTagType = (status: string) => {
  if (status === 'granted') return 'success';
  if (status === 'applied' || status === 'approved') return 'info';
  if (status === 'rejected') return 'error';
  if (status === 'revoked') return 'warning';
  return 'default';
};

const columns: DataTableColumns<PortalApprovalItem> = [
  {
    title: t('资产'),
    key: 'asset_name',
    render: (row) => h('div', [h('strong', row.asset_name || row.asset_key), h('div', { class: 'mg-caption' }, row.asset_key)]),
  },
  { title: t('申请人'), key: 'requester_id', width: 140 },
  {
    title: t('状态'),
    key: 'status',
    width: 110,
    render: (row) => h(NTag, { size: 'small', bordered: false, type: statusTagType(row.status) }, { default: () => portalStatusLabel(row.status) }),
  },
  { title: t('申领理由'), key: 'reason', render: (row) => row.reason || '--' },
  {
    title: t('申请时间'),
    key: 'applied_at',
    width: 180,
    render: (row) => formatAdminDateTime(row.applied_at, '--'),
  },
  {
    title: t('到期时间'),
    key: 'expires_at',
    width: 180,
    render: (row) => formatAdminDateTime(row.expires_at, '--'),
  },
  {
    title: t('操作'),
    key: 'actions',
    width: 200,
    render: (row) => {
      const actions: TableAction[] = [];
      if (row.status === 'applied' && row.can_decide) {
        actions.push({ label: t('批准'), icon: 'approve', tone: 'primary', onClick: () => openModal(row, 'approve') });
        actions.push({ label: t('拒绝'), icon: 'delete', tone: 'error', onClick: () => openModal(row, 'reject') });
      } else if (row.status === 'granted') {
        actions.push({ label: t('回收'), icon: 'change', tone: 'warning', onClick: () => openModal(row, 'revoke') });
      } else if (row.status === 'applied') {
        return h('span', { class: 'mg-caption' }, t('不可审批（本人或权限不足）'));
      }
      return actionSpace(actions);
    },
  },
];

onMounted(() => {
  load();
  catalog.load();
});

// 聚焦来源变化：切到「全部申领单」并刷新（首次聚焦已在 setup 里选定 tab）。
watch(hasFocus, (focused) => {
  tab.value = focused ? 'all' : 'applied';
  load();
});

// 父级切回本视图时补一次刷新（tab 切换不触发重新挂载时使用）。
watch(
  () => props.active,
  (now, before) => {
    if (now && !before) load();
  },
);

defineExpose({ reload: load });
</script>

<template>
  <div class="portal-approval-panel">
    <NAlert v-if="errorMsg" type="error" :bordered="false">{{ errorMsg }}</NAlert>

    <NAlert v-if="hasFocus" type="info" :bordered="false" style="margin-bottom: 8px">
      <NSpace align="center" justify="space-between">
        <span>{{ focusHint }}</span>
        <NButton size="tiny" quaternary @click="emit('clearFocus')">{{ t('清除聚焦') }}</NButton>
      </NSpace>
    </NAlert>

    <NCard class="shell-card" :bordered="false" size="large">
      <template #header>
        <NSpace align="center" justify="space-between">
          <span>{{ t('审批队列') }}</span>
          <NSpace align="center" :size="8">
            <span class="mg-caption">{{ t('待审批') }} {{ pendingCount }}</span>
            <NSelect v-if="tab === 'all'" v-model:value="filterStatus" :options="statusOptions" size="small" style="width: 150px" @update:value="load" />
            <NButton size="small" quaternary :loading="loading" @click="load">{{ t('刷新') }}</NButton>
          </NSpace>
        </NSpace>
      </template>

      <NTabs v-model:value="tab" type="line" animated @update:value="load">
        <NTabPane name="applied" :tab="t('待审批')" />
        <NTabPane name="all" :tab="t('全部申领单')" />
      </NTabs>

      <div v-if="tab === 'applied'" class="applied-grid">
        <NCard
          v-for="group in revealedGroups"
          :key="`${group.type}:${group.key}`"
          size="small"
          :bordered="false"
          class="applied-card mg-grid-card"
          @click="goAsset(group)"
        >
          <div class="applied-head">
            <strong>{{ group.name }}</strong>
            <NTag size="small" :bordered="false">{{ assetTypeLabel(group.type) }}</NTag>
            <NTag v-if="groupAsset(group)" size="small" :bordered="false">
              {{ groupAsset(group)?.level || t('未评级') }}
            </NTag>
            <NTag v-if="groupAsset(group)" size="small" :bordered="false" :type="groupAsset(group)?.listed ? 'success' : 'default'">
              {{ groupAsset(group)?.listed ? t('已上架') : t('未上架') }}
            </NTag>
            <span class="mg-caption">{{ t('申请数') }} {{ group.items.length }}</span>
          </div>
          <div v-for="item in group.items" :key="item.request_id" class="applied-row" @click.stop>
            <span class="applied-requester">{{ item.requester_id }}</span>
            <NTag size="tiny" :bordered="false" :type="statusTagType(item.status)">{{ portalStatusLabel(item.status) }}</NTag>
            <NSpace v-if="item.status === 'applied' && item.can_decide" :size="4">
              <NButton size="tiny" type="primary" quaternary @click.stop="openModal(item, 'approve')">{{ t('批准') }}</NButton>
              <NButton size="tiny" type="error" quaternary @click.stop="openModal(item, 'reject')">{{ t('拒绝') }}</NButton>
            </NSpace>
            <span v-else-if="item.status === 'applied'" class="mg-caption">{{ t('不可审批') }}</span>
          </div>
        </NCard>
        <div v-if="hasMoreGroups" ref="sentinelRef" class="mg-lazy-sentinel">
          <button v-if="hasMoreGroups" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
        </div>
        <NEmpty v-if="!appliedGroups.length" :description="rows.length ? t('该资产无申领记录') : t('没有待审批的申领')" />
      </div>
      <template v-else-if="filteredRows.length">
        <NDataTable :columns="columns" :data="pagedRows" :loading="loading" :bordered="false" size="small" :pagination="false" />
        <TablePagination :page="page" :page-size="pageSize" :total="filteredRows.length" :show-size-picker="false" />
      </template>
      <NEmpty v-else :description="rows.length ? t('该资产无申领记录') : t('没有申领记录')" />
    </NCard>

    <NModal v-model:show="modalVisible" preset="card" :title="modalTitle" style="width: 480px">
      <NSpace vertical :size="12">
        <div v-if="target" class="mg-text-2 target-line">
          {{ target.asset_name || target.asset_key }} · {{ target.requester_id }}
        </div>
        <div v-if="modalAsset" class="mg-text-3 target-line">
          {{ t('评级') }}：{{ modalAsset.level || t('未评级') }} · {{ t('owner') }}：{{ modalAsset.owner || t('未指定') }} ·
          {{ t('上架状态') }}：{{ modalAsset.listed ? t('已上架') : t('未上架') }}
        </div>
        <NInput
          v-model:value="reason"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 4 }"
          maxlength="200"
          show-count
          :placeholder="modalMode === 'reject' || modalMode === 'revoke' ? t('填写原因（可选）') : t('审批备注（可选）')"
        />
        <NSpace justify="end">
          <NButton quaternary @click="modalVisible = false">{{ t('取消') }}</NButton>
          <NButton type="primary" :loading="submitting" @click="submit">{{ t('确认') }}</NButton>
        </NSpace>
      </NSpace>
    </NModal>
  </div>
</template>

<style scoped>
.target-line {
  font-size: var(--mg-font-size-sm);
}

.applied-grid {
  display: grid;
  padding-top: 2px;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 12px;
  grid-auto-rows: max-content;
  margin-top: 8px;
}

.applied-card {
  cursor: pointer;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.applied-card:hover {
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-lg);
  transform: translateY(-2px);
}

.applied-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.applied-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  border-top: 1px dashed var(--mg-border);
}

.applied-requester {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--mg-font-size-sm);
}
</style>
