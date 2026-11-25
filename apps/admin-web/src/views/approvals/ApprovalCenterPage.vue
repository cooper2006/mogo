<!--
  056 统一审批中心 —— 063 资产申领审批并入。

  来源组织（tab 隔离，数据源不混排）：
    - 申领审批（portal）：旧状态机真实可决策数据（fetchPortalApprovals /
      decidePortalApproval / revokePortalGrant），复用 PortalApprovalPanel；
    - 统一待办（tool / sop）：056 ApprovalKernel 票据，管理端 JWT 可决策
      （/api/v1/admin/approvals/todos/admin 列表 + /todos/{ticket_id}/decide 决策）。

  默认落「申领审批」（承载完整决策能力）。query 约定：
    - tab=portal|todos            来源视图
    - asset_type / asset_key      045 互链聚焦（资产中心「申领」按钮）
    - source_id                   统一待办 portal 行「查看」定位到申领单
    - ticket_id                   061 工具测试 409 深链聚焦（自动切 todos + 行高亮）
  060/061 口径：portal 不切换内核，决策仍走旧状态机，不消费影子票据；
  tool / sop 待办走 ApprovalKernel.decide(ticket_id=...)，与内部 /gatekeeper/decide 互补。
-->
<script setup lang="ts">
import { t } from '@/composables/i18n';
import { computed, h, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NAlert, NButton, NCard, NDataTable, NEmpty, NSpin, NTabPane, NTabs, NTag, useDialog, useMessage } from 'naive-ui';
import PageIntro from '@/components/PageIntro.vue';
import { actionSpace } from '../../utils/tableActions';
import {
  decideApprovalTodo,
  fetchApprovalTodos,
  type ApprovalSourceType,
  type ApprovalTodo,
} from '@/api/approvals';
import PortalApprovalPanel from './PortalApprovalPanel.vue';

const route = useRoute();
const router = useRouter();
const dialog = useDialog();
const message = useMessage();

type CenterTab = 'portal' | 'todos';
const activeTab = ref<CenterTab>(route.query.tab === 'todos' ? 'todos' : 'portal');
const loading = ref(false);
const errorMsg = ref('');
const items = ref<ApprovalTodo[]>([]);
const kernelEnabled = ref(false);
const shadowOnly = ref(false);
const deciding = ref(false);

/** 045 互链：资产 → 申领聚焦。 */
const focusAsset = computed(() => {
  const qType = route.query.asset_type as string | undefined;
  const qKey = route.query.asset_key as string | undefined;
  return qType && qKey ? { type: qType, key: qKey } : null;
});

/** 统一待办 portal 行「查看」→ 聚焦该申领单。 */
const focusRequestId = computed(() =>
  typeof route.query.source_id === 'string' && route.query.source_id ? route.query.source_id : null,
);

/** 061 工具测试 409 → 审批中心：聚焦待办列表中的具体票据。 */
const focusTicketId = computed(() =>
  typeof route.query.ticket_id === 'string' && route.query.ticket_id ? route.query.ticket_id : null,
);

const sourceTypeLabel: Record<ApprovalSourceType, string> = {
  tool: '工具审批',
  portal: '申领审批',
  sop: 'SOP 运行',
};
const sourceTypeType: Record<ApprovalSourceType, 'info' | 'warning' | 'success'> = {
  tool: 'info',
  portal: 'warning',
  sop: 'success',
};
const stateLabel: Record<string, string> = {
  pending: '待审批',
  approved: '已批准',
  denied: '已驳回',
  cancelled: '已取消',
};

const columns = [
  {
    title: '来源',
    key: 'sourceType',
    render: (row: ApprovalTodo) =>
      h(
        NTag,
        { size: 'small', bordered: false, type: sourceTypeType[row.sourceType] || 'default' },
        { default: () => sourceTypeLabel[row.sourceType] || row.sourceType },
      ),
  },
  { title: '来源 ID', key: 'sourceId' },
  { title: '审批人', key: 'approverId' },
  { title: '截止时间', key: 'deadline' },
  {
    title: '状态',
    key: 'state',
    render: (row: ApprovalTodo) =>
      h(NTag, { size: 'small', bordered: false }, { default: () => stateLabel[row.state] || row.state }),
  },
  {
    title: '操作',
    key: 'actions',
    render: (row: ApprovalTodo) => {
      const actions: Array<{ label: string; icon: string; tone: string; onClick: () => void }> = [
        { label: '查看', icon: 'detail', tone: 'primary', onClick: () => openDetail(row) },
      ];
      // 061：待审批的 tool / sop 票据可直接批准或拒绝（走管理端 JWT 决策入口）。
      if (row.state === 'pending' && (row.sourceType === 'tool' || row.sourceType === 'sop')) {
        actions.push(
          { label: '批准', icon: 'check', tone: 'success', onClick: () => handleDecide(row, true) },
          { label: '拒绝', icon: 'close', tone: 'error', onClick: () => handleDecide(row, false) },
        );
      }
      return actionSpace(actions);
    },
  },
];

/** 061：深链 ticket_id 命中行添加高亮类，便于用户定位。 */
const rowClassName = (row: ApprovalTodo) =>
  focusTicketId.value && row.ticketId === focusTicketId.value ? 'ticket-focused-row' : '';

async function load() {
  loading.value = true;
  errorMsg.value = '';
  try {
    const res = await fetchApprovalTodos({ status: 'all' });
    items.value = res.items || [];
    kernelEnabled.value = res.kernelEnabled;
    shadowOnly.value = res.shadowOnly;
  } catch (e: any) {
    errorMsg.value = e?.message || '加载失败';
  } finally {
    loading.value = false;
  }
}

/** 来源 tab 切换：写回 query（深链 / 本页内切换一致）。 */
function onTabChange(value: string | number) {
  const next: CenterTab = value === 'todos' ? 'todos' : 'portal';
  if (route.query.tab === next) return;
  router.replace({ path: '/approvals-center', query: { ...route.query, tab: next } });
  // 申领视图用 v-if 卸载，切回统一待办时补一次拉取，避免展示整合前的旧快照。
  if (next === 'todos') load();
}

/** 申领审批决策成功后同步刷新统一待办（影子视图计数 / 列表）。 */
function handlePanelChanged() {
  load();
}

/** 页头统一刷新：按当前来源 tab 刷新对应视图。 */
const panelRef = ref<InstanceType<typeof PortalApprovalPanel> | null>(null);
function refreshActive() {
  if (activeTab.value === 'portal') panelRef.value?.reload();
  else load();
}

/** 清除聚焦：只保留来源 tab。 */
function handleClearFocus() {
  router.replace({ path: '/approvals-center', query: { tab: 'portal' } });
}

function openDetail(row: ApprovalTodo) {
  if (row.runId) {
    router.push({ path: '/orchestration/runs', query: { runId: row.runId } });
    return;
  }
  if (row.sourceType === 'portal') {
    // 063：portal 待办在本页内定位到申领单，不再跳转独立资产审批页。
    router.replace({ path: '/approvals-center', query: { tab: 'portal', source_id: row.sourceId } });
  }
}

/** 061：管理端 JWT 审批决策（批准 / 拒绝），带二次确认。 */
function handleDecide(row: ApprovalTodo, approved: boolean) {
  const label = approved ? '批准' : '拒绝';
  dialog.warning({
    title: `${label}审批`,
    content: `${t('确定要{action}票据 {ticket} 吗？', { action: label, ticket: row.ticketId })}`,
    positiveText: label,
    negativeText: t('取消'),
    loading: false,
    onPositiveClick: async () => {
      try {
        deciding.value = true;
        const result = await decideApprovalTodo(row.ticketId, { approved });
        message.success(t('已{action}票据 {ticket}，当前状态：{state}', {
          action: label,
          ticket: row.ticketId,
          state: stateLabel[result.data.state] || result.data.state,
        }));
        load(); // 决策成功后刷新列表
      } catch (e: any) {
        message.error(e?.response?.data?.detail || e?.message || t('决策失败'));
      } finally {
        deciding.value = false;
      }
    },
  });
}

// 深链 / 浏览器后退：query 是 tab 的真源。
watch(
  () => route.query.tab,
  (value) => {
    activeTab.value = value === 'todos' ? 'todos' : 'portal';
  },
);

/** 061：从工具测试 409 深链过来时，自动切到统一待办并聚焦票据。 */
watch(
  () => route.query.ticket_id,
  (value) => {
    if (value) {
      activeTab.value = 'todos';
      load();
    }
  },
  { immediate: true },
);

onMounted(load);
</script>

<template>
  <div class="mg-page">
    <PageIntro
      :title="t('审批中心')"
      :description="t('集中处理两类审批来源：申领审批为门户真实申领单，可批准 / 拒绝 / 回收，决策即时生效；统一待办为工具 / SOP 审批票据，可直接批准或拒绝（走管理端 JWT 决策入口，与内部票据原文路径互补）。两类来源分栏呈现，互不混排。')"
      :tags="[t('申领审批 · 可决策'), t('统一待办 · 可决策')]"
    >
      <template #actions>
        <NButton size="small" quaternary :loading="loading" @click="refreshActive">{{ t('刷新') }}</NButton>
      </template>
    </PageIntro>

    <NTabs v-model:value="activeTab" type="line" animated @update:value="onTabChange">
      <NTabPane name="portal" :tab="t('申领审批')">
        <PortalApprovalPanel
          ref="panelRef"
          v-if="activeTab === 'portal'"
          :active="true"
          :focus-asset="focusAsset"
          :focus-request-id="focusRequestId"
          @changed="handlePanelChanged"
          @clear-focus="handleClearFocus"
        />
      </NTabPane>
      <NTabPane name="todos" :tab="t('统一待办（工具 / SOP）')">
        <NAlert v-if="!kernelEnabled" type="warning" :show-icon="true" style="margin-bottom: 12px">{{ t('统一审批内核（056）当前为灰度只读视图：开关') }}<code>APPROVAL_KERNEL_ENABLED</code>{{ t('未开启（默认关闭），影子双写未生效，统一待办为空属灰度期预期。') }}</NAlert>
        <NAlert v-else type="info" :show-icon="true" style="margin-bottom: 12px">{{ t('开关') }}<code>APPROVAL_KERNEL_ENABLED</code>{{ t('已开启，待办由 R-7 旁路双写在审批签发时刻产生；若列表为空，说明开启后暂无新签发的审批（影子票据不回填存量）。') }}</NAlert>
        <NCard class="shell-card" :title="t('统一待办列表')" :bordered="false" size="small">
          <NSpin :show="loading">
            <NDataTable
              :columns="columns"
              :data="items"
              :row-key="(row: ApprovalTodo) => row.ticketId"
              :row-class-name="rowClassName"
              :pagination="{ pageSize: 20 }"
              :bordered="false"
            />
            <NEmpty
              v-if="!loading && items.length === 0"
              description="暂无待办"
              style="padding: 32px 0"
            />
          </NSpin>
          <p v-if="errorMsg" class="mg-error">{{ errorMsg }}</p>
        </NCard>
      </NTabPane>
    </NTabs>
  </div>
</template>

<style scoped>
.ticket-focused-row {
  background-color: var(--n-color-target-warning, rgba(247, 186, 0, 0.12)) !important;
  border-left: 3px solid var(--n-color-target-warning, #f0a020);
}
</style>
