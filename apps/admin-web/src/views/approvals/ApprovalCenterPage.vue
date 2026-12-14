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
import { renderMgStatus, type MgStatusTone } from '@/composables/mgStatus';
import { computed, h, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NAlert, NButton, NCard, NDataTable, NEmpty, NSpin, NTabPane, NTabs, NTag, useDialog, useMessage } from 'naive-ui';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import { useClientPagination } from '@/composables/useClientPagination';
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue';
import PageIntro from '@/components/PageIntro.vue';
import { actionSpace, type TableAction } from '../../utils/tableActions';
import { formatAdminDateTime } from '@/composables/adminTimezone';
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

const { page, pageSize, pagedRows: pagedItems } = useClientPagination(items, { pageSize: 20 });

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

/** 从工具测试页跳来的返回地址。
 *
 * 必须做站内校验（防开放重定向）：只接受单个 `/` 开头的绝对路径，拒绝
 * `//evil.com` / `/\evil.com` 这类协议相对写法，也拒绝指回审批中心自身（死循环）。
 */
const returnTo = computed(() => {
  const v = route.query.return_to;
  if (typeof v !== 'string' || !v) return '';
  if (!v.startsWith('/') || v.startsWith('//') || v.startsWith('/\\')) return '';
  if (v.startsWith('/approvals-center')) return '';
  return v;
});

/** 回到来源工具页继续测试。 */
function goBackToSource() {
  if (returnTo.value) router.push(returnTo.value);
}

const sourceTypeLabel = computed<Record<ApprovalSourceType, string>>(() => ({
  tool: t('工具审批'),
  portal: t('申领审批'),
  sop: t('SOP 运行'),
}));
const sourceTypeType: Record<ApprovalSourceType, 'info' | 'warning' | 'success'> = {
  tool: 'info',
  portal: 'warning',
  sop: 'success',
};
const stateLabel = computed<Record<string, string>>(() => ({
  pending: t('待审批'),
  approved: t('已批准'),
  denied: t('已驳回'),
  cancelled: t('已取消'),
}));
const stateTone: Record<string, MgStatusTone> = {
  pending: 'warning',
  approved: 'success',
  denied: 'danger',
  cancelled: 'neutral',
};

const columns = computed(() => [
  {
    title: t('来源'),
    key: 'sourceType',
    width: 110,
    render: (row: ApprovalTodo) =>
      h(
        NTag,
        { size: 'small', bordered: false, type: sourceTypeType[row.sourceType] || 'default' },
        { default: () => sourceTypeLabel.value[row.sourceType] || row.sourceType },
      ),
  },
  // 来源 ID 是可长可短的技术标识（gate-xxxxxxxxxxxx），必须限宽 + 省略号，
  // 否则它会挤占后续列宽——操作列被压到一个按钮宽，批准/拒绝按钮被裁掉。
  { title: t('来源 ID'), key: 'sourceId', width: 200, ellipsis: { tooltip: true } },
  { title: t('审批人'), key: 'approverId', width: 120, ellipsis: { tooltip: true } },
  {
    // 后端返回的是 naive UTC ISO（无 Z 后缀），formatAdminDateTime 会补 Z
    // 再按管理员时区渲染，输出形如 2026/11/17 14:00。
    title: t('截止时间'),
    key: 'deadline',
    width: 170,
    render: (row: ApprovalTodo) => formatAdminDateTime(row.deadline),
  },
  {
    title: t('状态'),
    key: 'state',
    width: 100,
    render: (row: ApprovalTodo) =>
      renderMgStatus(stateLabel.value[row.state] || row.state, stateTone[row.state] || 'neutral'),
  },
  {
    title: t('操作'),
    key: 'actions',
    // 三个按钮（查看/批准/拒绝）实测约 230px，留 250 防止 ellipsis 裁切。
    width: 250,
    render: (row: ApprovalTodo) => {
      // 必须用 TableAction[] 而不是内联的 { icon: string }：
      // icon 一旦退化成 string 就绕过了 TableActionIcon 联合类型检查，
      // 写错图标名（如曾经的 'check'）编译期不报错、运行时 .map 崩掉整行。
      const actions: TableAction[] = [
        { label: t('查看'), icon: 'detail', tone: 'primary', onClick: () => openDetail(row) },
      ];
      // 061：待审批的 tool / sop 票据可直接批准或拒绝（走管理端 JWT 决策入口）。
      if (row.state === 'pending' && (row.sourceType === 'tool' || row.sourceType === 'sop')) {
        actions.push(
          { label: t('批准'), icon: 'check', tone: 'success', onClick: () => handleDecide(row, true) },
          { label: t('拒绝'), icon: 'close', tone: 'error', onClick: () => handleDecide(row, false) },
        );
      }
      return actionSpace(actions);
    },
  },
]);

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
    errorMsg.value = e?.message || t('加载失败');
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
  const label = approved ? t('批准') : t('拒绝');
  dialog.warning({
    title: t('{action}审批', { action: label }),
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
          state: stateLabel.value[result.data.state] || result.data.state,
        }));
        if (returnTo.value) {
          // 从工具测试页跳来的定向审批：完成后直接回原页，
          // 上下文已在 sessionStorage 暂存，回去即可「携带审批重试」。
          router.push(returnTo.value);
          return;
        }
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
  <div class="mg-page mg-page--wide">
    <PageIntro
      :title="t('审批中心')"
      :description="t('集中处理两类审批来源：申领审批为门户真实申领单，可批准 / 拒绝 / 回收，决策即时生效；统一待办为工具 / SOP 审批票据，可直接批准或拒绝（走管理端 JWT 决策入口，与内部票据原文路径互补）。两类来源分栏呈现，互不混排。')"
      :tags="[t('申领审批 · 可决策'), t('统一待办 · 可决策')]"
    >
      <template #actions>
        <NButton size="small" quaternary :loading="loading" @click="refreshActive">{{ t('刷新') }}</NButton>
      </template>
    </PageIntro>

    <!-- 061 定向审批：从工具测试页跳来时提示可返回续测 -->
    <NAlert v-if="returnTo" type="info" :show-icon="true" style="margin-bottom: 12px">
      {{ t('你正从工具测试页跳转审批：批准 / 拒绝完成后会自动返回，并恢复测试上下文，可直接「携带审批重试」。') }}
      <!-- naive-ui 2.45.3 的 AlertSlots 仅 default/icon/header，无 action；
           旧版靠宽松类型放行。按钮改放默认插槽内并右对齐，保留原交互。 -->
      <div class="alert-action-inline">
        <NButton size="small" tertiary @click="goBackToSource">{{ t('返回继续测试') }}</NButton>
      </div>
    </NAlert>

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
        <NCard class="shell-card" :title="t('统一待办列表')" :bordered="false" size="large">
          <NSpin :show="loading">
            <NDataTable
              :columns="columns"
              :data="pagedItems"
              :row-key="(row: ApprovalTodo) => row.ticketId"
              :row-class-name="rowClassName"
              :pagination="false"
              :bordered="false"
              :scroll-x="940"
            />
            <TablePagination v-model:page="page" :page-size="pageSize" :total="items.length" />
            <EmptyState v-if="!loading && items.length === 0" :title="t('暂无待办')" :description="t('approvalCenter.emptyHint')" />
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
  border-left: 3px solid var(--n-color-target-warning, var(--mg-warning-text));
}
.alert-action-inline {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
</style>
