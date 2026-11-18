<script setup lang="ts">
import { t } from '@/composables/i18n';
import { computed, h, onMounted, ref, watch, type VNodeChild } from 'vue';
import { useRoute, useRouter } from 'vue-router';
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
import PageIntro from '@/components/PageIntro.vue';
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

const message = useMessage();
const route = useRoute();
const router = useRouter();

// 045 资产中心共享数据源（§4 同一 join）：审批详情直接带出该资产的评级与 owner。
const catalog = useAssetCatalog();

const tab = ref<'applied' | 'all'>('applied');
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

// 045 互链：资产中心带入 asset_type/asset_key 时切换到 all 标签并聚焦到该资产
const filteredRows = computed(() => {
  const qType = route.query.asset_type as string | undefined;
  const qKey = route.query.asset_key as string | undefined;
  if (qType && qKey) {
    return rows.value.filter((row) => row.asset_type === qType && row.asset_key === qKey);
  }
  return rows.value;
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

/** 045 FR-12：回跳资产中心总览。 */
function goAssetCenterPage() {
  router.push('/assets');
}

watch(
  () => route.query,
  (query) => {
    if (query.asset_type && query.asset_key) {
      if (tab.value !== 'all') {
        tab.value = 'all';
      } else {
        load();
      }
    }
  },
  { immediate: true },
);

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
    render: (row) => (row.applied_at ? new Date(row.applied_at).toLocaleString() : '--'),
  },
  {
    title: t('到期时间'),
    key: 'expires_at',
    width: 180,
    render: (row) => (row.expires_at ? new Date(row.expires_at).toLocaleString() : '--'),
  },
  {
    title: t('操作'),
    key: 'actions',
    width: 200,
    render: (row) => {
      const actions: VNodeChild[] = [];
      if (row.status === 'applied' && row.can_decide) {
        actions.push(h(NButton, { size: 'tiny', type: 'primary', quaternary: true, onClick: () => openModal(row, 'approve') }, { default: () => t('批准') }));
        actions.push(h(NButton, { size: 'tiny', type: 'error', quaternary: true, onClick: () => openModal(row, 'reject') }, { default: () => t('拒绝') }));
      } else if (row.status === 'granted') {
        actions.push(h(NButton, { size: 'tiny', type: 'warning', quaternary: true, onClick: () => openModal(row, 'revoke') }, { default: () => t('回收') }));
      } else if (row.status === 'applied') {
        actions.push(h('span', { class: 'mg-caption' }, t('不可审批（本人或权限不足）')));
      }
      return h(NSpace, { size: 4 }, { default: () => actions });
    },
  },
];

onMounted(() => {
  load();
  catalog.load();
});
</script>

<template>
  <div class="mg-page">
    <PageIntro
      :title="t('资产审批')"
      :description="t('审批员工的门户申领：批准即写入用户级 asset:use 授权并即时生效；拒绝 / 回收均留审计。不能审批自己提交的申领单。')"
    >
      <template #actions>
        <NButton size="small" quaternary @click="goAssetCenterPage">{{ t('资产中心') }}</NButton>
      </template>
    </PageIntro>

    <NAlert v-if="errorMsg" type="error" :bordered="false">{{ errorMsg }}</NAlert>

    <NCard :bordered="false" size="small">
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
          v-for="group in appliedGroups"
          :key="`${group.type}:${group.key}`"
          size="small"
          :bordered="false"
          class="applied-card"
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
        <NEmpty v-if="!appliedGroups.length" :description="rows.length ? t('该资产无申领记录') : t('没有待审批的申领')" />
      </div>
      <NDataTable v-else-if="filteredRows.length" :columns="columns" :data="filteredRows" :loading="loading" :bordered="false" size="small" :pagination="{ pageSize: 20 }" />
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
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 12px;
  margin-top: 8px;
}

.applied-card {
  cursor: pointer;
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
