<script setup lang="ts">
import {can} from '@/access/session'
import { t } from '@/composables/i18n';
import { computed, h, onMounted, ref, watch } from 'vue';
import { NButton, NTag, type DataTableColumns } from 'naive-ui';
import { actionSpace } from '../../utils/tableActions';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import PageIntro from '@/components/PageIntro.vue';
import AuditDetailDrawer from './AuditDetailDrawer.vue';
import { fetchSystemAuditLogs, fetchSystemAuditOverview, type AuditCategory, type SystemAuditLog, type SystemAuditOverview } from '@/api/systemAudit';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import { renderMgStatus } from '@/composables/mgStatus';

const loading = ref(false);
const rows = ref<SystemAuditLog[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const category = ref<AuditCategory>('management');
const keyword = ref('');
const result = ref<'' | 'success' | 'failed'>('');
const module = ref('');
const selected = ref<SystemAuditLog | null>(null);
const detailVisible = ref(false);
const overview = ref<SystemAuditOverview>({ managementOperations: 0, failedOperations: 0, agentActivities: 0, permissionDenials: 0 });

const categoryOptions = computed(() => [
  { label: t('管理操作'), value: 'management' },
  { label: t('Agent 活动'), value: 'agent' },
  { label: t('历史记录'), value: 'legacy' },
]);
const resultOptions = computed(() => [{ label: t('成功'), value: 'success' }, { label: t('失败 / 拒绝'), value: 'failed' }]);
const moduleOptions = computed(() => [
  { label: t('模型中心'), value: 'models' },
  { label: t('Skill 管理'), value: 'skills' },
  { label: t('工具与 MCP'), value: 'tools' },
  { label: t('知识文档'), value: 'knowledge' },
  { label: t('组织与用户'), value: 'directory' },
  { label: t('用户岗位角色'), value: 'position-roles' },
  { label: t('流量分配'), value: 'traffic-allocations' },
  { label: t('系统设置'), value: 'settings' },
  { label: t('账号组与账号'), value: 'organizations' },
  // 017 T028（§7.2 / §9.4）：记忆管理 module，纳入 feature="017" 的 memory.* 与
  // feature="049" 的 project.member.granted/revoked 事件；value 需与后端
  // feature_audit_bridge 写入审计的 module 字段对齐。仅新增过滤项，不重写页面。
  { label: t('记忆管理'), value: 'memories' },
]);
const actionLabels = computed<Record<string, string>>(() => ({
  create_or_execute: t('新增 / 执行'), update: t('修改'), delete: t('删除'),
  'capability.used': t('使用能力'), 'capability.denied': t('权限拒绝'),
  create: t('创建'), copy: t('复制'), enable: t('启用'), disable: t('停用'), assign: t('分配岗位'), bulk_assign: t('批量分配岗位'),
  grant_override: t('创建临时授权'), revoke_override: t('撤销临时授权'),
}));
const categoryLabel = (value: AuditCategory) => ({ management: t('管理操作'), agent: t('Agent 活动'), legacy: t('历史记录') }[value]);
/** 审计 module 由后端写入中文标签，前端复用同一套 i18n key 映射；未知值原样显示。 */
const moduleLabel = (value: string) => (value ? t(value) : '-');

const metrics = computed(() => [
  { label: t('管理操作'), value: overview.value.managementOperations, hint: t('近 24 小时') },
  { label: t('失败操作'), value: overview.value.failedOperations, hint: t('近 24 小时'), danger: overview.value.failedOperations > 0 },
  { label: t('Agent 活动'), value: overview.value.agentActivities, hint: t('近 24 小时') },
  { label: t('权限拒绝'), value: overview.value.permissionDenials, hint: t('近 24 小时'), danger: overview.value.permissionDenials > 0 },
]);

function openDetail(row: SystemAuditLog) { selected.value = row; detailVisible.value = true; }

const columns = computed<DataTableColumns<SystemAuditLog>>(() => [
  { title: t('时间'), key: 'occurredAt', width: 170, render: row => formatAdminDateTime(row.occurredAt, '-') },
  { title: t('类型'), key: 'category', width: 140, render: row => h(NTag, { bordered: false, type: row.category === 'agent' ? 'info' : 'default' }, { default: () => categoryLabel(row.category) }) },
  { title: t('模块'), key: 'module', width: 150, ellipsis: { tooltip: true }, render: row => moduleLabel(row.module) },
  { title: t('操作'), key: 'action', width: 150, render: row => actionLabels.value[row.action] || row.action },
  { title: t('操作者 / 员工'), key: 'actor', width: 160, ellipsis: { tooltip: true } },
  { title: t('对象'), key: 'target', ellipsis: { tooltip: true } },
  { title: t('结果'), key: 'result', width: 90, render: row => renderMgStatus(row.result === 'success' ? t('成功') : t('失败'), row.result === 'success' ? 'success' : 'danger') },
  { title: t('操作'), key: 'detail', width: 100, render: row => actionSpace([{ label: t('详情'), icon: 'detail', tone: 'primary', onClick: () => openDetail(row) }]) },
]);

let loadRequest = 0;
const loadError = ref(false);
async function load() {
  const request = ++loadRequest;
  loading.value = true;
  loadError.value = false;
  try {
    const [summary, data] = await Promise.all([
      fetchSystemAuditOverview(),
      fetchSystemAuditLogs({ category: category.value, page: page.value, pageSize, keyword: keyword.value.trim(), result: result.value, module: category.value === 'management' ? module.value : '' }),
    ]);
    if (request !== loadRequest) return;
    overview.value = summary;
    rows.value = data.items;
    total.value = data.total;
  } catch {
    if (request === loadRequest) loadError.value = true;
  } finally {
    if (request === loadRequest) loading.value = false;
  }
}

function applyFilters() { page.value = 1; void load(); }
watch(page, load);
watch(category, () => { module.value = ''; applyFilters(); });
onMounted(load);

/** 筛选 chip：随时告诉用户「我在看什么」，并可就地移除（界面方案 §5.2 / §6）。 */
const activeChips = computed(() => {
  const chips: Array<{ key: string; label: string; clear: () => void }> = [];
  if (category.value !== 'management') {
    chips.push({
      key: 'category',
      label: `${t('类型')}：${categoryLabel(category.value)}`,
      clear: () => { category.value = 'management'; },
    });
  }
  if (result.value) {
    const label = resultOptions.value.find((item) => item.value === result.value)?.label || result.value;
    chips.push({
      key: 'result',
      label: `${t('结果')}：${label}`,
      clear: () => { result.value = ''; applyFilters(); },
    });
  }
  if (module.value) {
    const label = moduleOptions.value.find((item) => item.value === module.value)?.label || module.value;
    chips.push({
      key: 'module',
      label: `${t('模块')}：${label}`,
      clear: () => { module.value = ''; applyFilters(); },
    });
  }
  if (keyword.value.trim()) {
    chips.push({
      key: 'keyword',
      label: `${t('关键词')}：${keyword.value.trim()}`,
      clear: () => { keyword.value = ''; applyFilters(); },
    });
  }
  return chips;
});

function clearAllFilters() {
  keyword.value = '';
  result.value = '';
  module.value = '';
  if (category.value !== 'management') {
    category.value = 'management';
    // watch(category) 会重置模块并重新查询，无需重复调用。
    return;
  }
  applyFilters();
}

/** 行点击打开右侧抽屉，不离开列表上下文；操作按钮/输入不触发行点击。 */
function rowProps(row: SystemAuditLog) {
  return {
    style: 'cursor: pointer;',
    onClick: (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest('button, a, input, .n-checkbox')) return;
      openDetail(row);
    },
  };
}
</script>

<template>
  <div class="mg-page mg-page--wide audit-page">
    <n-card class="audit-card" :bordered="false" size="large">
      <div class="audit-content">
        <div class="page-head"><PageIntro :title="t('系统审计')" :description="t('集中查看管理后台操作、Agent 能力使用和权限拒绝记录。')" :tags="[t('企业留痕'), t('统一审计')]" /><n-button type="primary" secondary :loading="loading" @click="load">{{ t('刷新') }}
        </n-button></div>
        <div>
          <div class="mg-section-head">
            <h2>{{ t('近 24 小时概览') }}</h2>
            <span>{{ t('管理动作、Agent 活动与权限拒绝') }}</span>
          </div>
          <div class="mg-stat-strip audit-stats">
            <div v-for="item in metrics" :key="item.label" class="mg-stat">
              <span class="mg-stat__label">{{ item.label }}</span>
              <strong class="mg-stat__value" :class="{ danger: item.danger }">{{ item.value }}</strong>
              <small class="mg-stat__foot">{{ item.hint }}</small>
            </div>
          </div>
        </div>
        <div class="audit-table-card">
          <div class="toolbar">
            <n-space :size="10" wrap class="toolbar-left">
              <n-select v-model:value="category" :options="categoryOptions" style="width: 140px" />
              <n-input v-model:value="keyword" clearable :placeholder="t('搜索操作者、对象或操作')" style="width: 260px" @keyup.enter="applyFilters" />
              <n-select v-model:value="result" clearable :options="resultOptions" :placeholder="t('全部结果')" style="width: 140px" @update:value="applyFilters" />
              <n-select v-if="category === 'management'" v-model:value="module" clearable :options="moduleOptions" :placeholder="t('全部模块')" style="width: 170px" @update:value="applyFilters" />
            </n-space>
            <n-space :size="10" class="toolbar-right">
              <n-button @click="applyFilters">{{ t('查询') }}</n-button>
            </n-space>
          </div>
          <div v-if="activeChips.length" class="mg-chips audit-chips">
            <span class="mg-chips__label">{{ t('当前筛选') }}</span>
            <span v-for="chip in activeChips" :key="chip.key" class="mg-chip">
              {{ chip.label }}
              <button type="button" :aria-label="t('移除筛选')" @click="chip.clear">×</button>
            </span>
            <button type="button" class="mg-chips__clear" @click="clearAllFilters">{{ t('清除全部') }}</button>
          </div>
          <n-space v-if="loadError" align="center" :size="8">
            <span>{{ t('加载失败') }}</span>
            <n-button size="small" @click="load">{{ t('重试') }}</n-button>
          </n-space>
          <n-data-table
            v-else
            :columns="columns"
            :data="rows"
            :loading="loading"
            :bordered="false"
            :pagination="false"
            :row-props="rowProps"
          />
          <TablePagination v-model:page="page" :page-size="pageSize" :total="total" :show-size-picker="false" />
        </div>
      </div>
    </n-card>
    <AuditDetailDrawer v-model:show="detailVisible" :record="selected" />
  </div>
</template>

<style scoped>
.audit-page { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.audit-card { min-width: 0; border-radius: 8px; }
.audit-content { display: grid; gap: 12px; min-width: 0; }
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.audit-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.audit-stats .mg-stat__value.danger { color: var(--mg-danger-text); }
.audit-table-card { overflow: hidden; border: 1px solid var(--mg-border); border-radius: var(--mg-radius-lg); }
.audit-chips { padding: 0 16px 12px; margin-bottom: 0; }
.audit-table-card :deep(.n-data-table-td) { font-variant-numeric: tabular-nums; }
.toolbar { padding: 14px 16px; }
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; border-bottom: 1px solid var(--mg-border); }
.toolbar-left, .toolbar-right { flex-wrap: wrap; }
.toolbar-right { margin-left: auto; }
@media (max-width: 1180px) { .audit-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 980px) { .audit-stats { grid-template-columns: minmax(0, 1fr); } .page-head, .toolbar { align-items: flex-start; flex-direction: column; } }
</style>
