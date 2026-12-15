<!-- 041-connector-market US1/US2: 连接器市场（从模板创建向导 + 已安装列表）。

模板来自仓库内 `services/admin-api/app/connector_templates/*.yaml`（FR-001/FR-002），
创建走**既有** external_tools 存储与注入路径（FR-004 同构硬约束），
凭证托管标记按模板如实展示（FR-007，034 落地前诚实降级）。
调用 admin-api `GET/POST /api/connectors/*`。
-->
<template>
  <section class="connector-market">
    <n-alert v-if="notice" type="warning" closable class="notice" @close="notice = ''">
      {{ notice }}
    </n-alert>
    <n-alert v-if="catalog.loadIssues.length" type="error" class="notice">
      {{ t('部分模板加载失败') }}：{{ catalog.loadIssues.join('；') }}
    </n-alert>

    <n-tabs v-model:value="tab" type="line">
      <template #suffix>
        <div class="header-actions">
          <n-input
            v-model:value="keyword"
            :placeholder="t('搜索连接器')"
            clearable
            style="width: 220px"
            @keyup.enter="load"
          />
          <n-button secondary :loading="loading || installsLoading" @click="refreshCurrent">{{ t('刷新') }}</n-button>
        </div>
      </template>
      <n-tab-pane name="catalog" :tab="t('模板目录')">
        <n-spin :show="loading">
          <div class="filters">
            <n-tag
              :type="category === '' ? 'success' : 'default'"
              checkable
              :checked="category === ''"
              @click="selectCategory('')"
            >
              {{ t('全部') }}
            </n-tag>
            <n-tag
              v-for="item in catalog.categories"
              :key="item"
              :type="category === item ? 'success' : 'default'"
              checkable
              :checked="category === item"
              @click="selectCategory(item)"
            >
              {{ categoryLabel(item) }}
            </n-tag>
          </div>

          <EmptyState v-if="!filtered.length && !loading" :title="t('暂无匹配的模板')" :description="t('connectorMarket.emptyHint')" />
          <div v-else class="cards">
            <div v-for="template in revealedTemplates" :key="template.id" class="mg-grid-card card">
              <div class="card-head">
                <strong>{{ localize(template.name) }}</strong>
                <n-tag size="small" :bordered="false">{{ categoryLabel(template.category) }}</n-tag>
              </div>
              <p class="desc">{{ localize(template.description) }}</p>
              <div class="meta">
                <n-tag size="small" type="info" :bordered="false">v{{ template.version }}</n-tag>
                <span v-if="template.installed" class="mg-status mg-status--success">
                  {{ t('已安装') }}
                </span>
                <span v-if="template.installCount" class="count">
                  {{ t('租户内安装 {n} 次', { n: template.installCount }) }}
                </span>
              </div>
              <n-alert
                v-if="!template.credentialManaged && template.authType !== 'none'"
                type="warning"
                :show-icon="false"
                class="inline-hint"
              >
                {{ t('该连接器的凭证需在 URL 中传递，凭证托管暂不支持；请在创建后于工具详情页手工配置') }}
              </n-alert>
              <div class="card-actions">
                <n-button size="small" type="primary" @click="openInstall(template)">
                  {{ t('从模板创建') }}
                </n-button>
              </div>
            </div>
            <div ref="sentinelRef" class="mg-lazy-sentinel">
              <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
            </div>
          </div>
        </n-spin>
      </n-tab-pane>

      <n-tab-pane name="installs" :tab="t('已安装连接器')">
        <n-card :bordered="false">
          <template #header>
            <div class="installs-toolbar">
              <span>{{ t('已安装连接器') }}</span>
              <span class="mg-caption">{{ t('共 {n} 个', { n: installs.length }) }}</span>
            </div>
          </template>
          <n-empty v-if="!installs.length && !installsLoading" :description="t('暂无已安装连接器')" />
          <n-data-table
            v-else
            :columns="installColumns"
            :data="pagedInstalls"
            :loading="installsLoading"
            :row-key="(row: ConnectorInstallDto) => row.toolId"
            :pagination="false"
            :scroll-x="940"
          />
          <TablePagination :page="installPage" :page-size="installPageSize" :total="installs.length" :show-size-picker="false" :show-total="false" />
        </n-card>
      </n-tab-pane>
    </n-tabs>

    <n-modal
      v-model:show="installVisible"
      preset="card"
      :title="installTitle"
      style="width: 620px"
      :mask-closable="false"
    >
      <n-form label-placement="top">
        <n-form-item :label="t('连接器名称')">
          <n-input v-model:value="installForm.name" :placeholder="installTitle" />
        </n-form-item>
        <n-form-item
          v-for="param in installTemplate?.params || []"
          :key="param.key"
          :label="localize(param.label) + (param.required ? ' *' : '')"
        >
          <n-input
            v-model:value="installForm.values[param.key]"
            :type="param.secret ? 'password' : 'text'"
            :placeholder="param.example || localize(param.description)"
            show-password-on="click"
          />
          <template #feedback>
            <span class="param-feedback">
              {{ localize(param.description) }}
              <em v-if="param.in === 'path'">{{ t('（创建后调用时再填）') }}</em>
            </span>
          </template>
        </n-form-item>
        <n-form-item :label="t('创建后立即启用')">
          <n-switch v-model:value="installForm.activate" />
        </n-form-item>
        <n-alert v-if="installTemplate && !installTemplate.credentialManaged" type="info" :show-icon="false">
          {{ t('凭证将保留在你填写的 URL 中，托管加密暂不生效（034 凭证加密生效后自动覆盖）') }}
        </n-alert>
      </n-form>
      <template #footer>
        <div class="modal-footer">
          <n-button secondary @click="installVisible = false">{{ t('取消') }}</n-button>
          <n-button type="primary" :loading="installing" @click="onInstall">{{ t('创建连接器') }}</n-button>
        </div>
      </template>
    </n-modal>
  </section>
</template>

<script setup lang="ts">
import { computed, h, onMounted, reactive, ref, watch } from 'vue';
import {
  NAlert, NButton, NCard, NDataTable, NEmpty, NForm, NFormItem, NInput, NModal,
  NPopconfirm, NSpace, NSpin, NSwitch, NTabPane, NTabs, NTag, useMessage,
  type DataTableColumns,
} from 'naive-ui';
import { useRouter } from 'vue-router';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue';
import { useLazyReveal } from '@/composables/useLazyReveal';
import { t, useLocale } from '@/composables/i18n';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import { actionButton } from '@/utils/tableActions';
import { connectorTestStatusLabel } from './connectorLabels';
import { deleteTool } from '@/api/tools';
import {
  fetchConnectorCatalog, fetchConnectorInstalls, installConnectorTemplate,
  type ConnectorInstallDto, type ConnectorTemplateDto,
} from '@/api/connectorMarket';

const router = useRouter();
const message = useMessage();
const { locale } = useLocale();

const loading = ref(false);
const installsLoading = ref(false);
const installing = ref(false);
const tab = ref<'catalog' | 'installs'>('catalog');
const keyword = ref('');
const category = ref('');
const notice = ref('');
const catalog = ref<{ templates: ConnectorTemplateDto[]; categories: string[]; loadIssues: string[] }>({
  templates: [],
  categories: [],
  loadIssues: [],
});
const installs = ref<ConnectorInstallDto[]>([]);
const installPage = ref(1);
const installPageSize = 20;
const pagedInstalls = computed(() => installs.value.slice((installPage.value - 1) * installPageSize, installPage.value * installPageSize));

// 已安装连接器表格列：与模板管理页（NDataTable 默认样式）保持一致。
const installColumns = computed<DataTableColumns<ConnectorInstallDto>>(() => [
  {
    title: t('名称'),
    key: 'name',
    minWidth: 200,
    render: (row) => row.name || row.toolId,
  },
  {
    title: t('来源'),
    key: 'source',
    width: 160,
    render: (row) => h(
      NTag,
      { size: 'small', bordered: false, type: row.source === 'template' ? 'info' : 'default' },
      { default: () => (row.source === 'template' ? (row.templateId || t('模板')) : t('手工创建')) },
    ),
  },
  {
    title: t('状态'),
    key: 'status',
    width: 100,
    render: (row) => h(
      NTag,
      { size: 'small', bordered: false, type: row.status === 'active' ? 'success' : 'default' },
      { default: () => (row.status === 'active' ? t('启用') : t('停用')) },
    ),
  },
  { title: t('最近测试'), key: 'lastTestStatus', width: 140, render: (row) => connectorTestStatusLabel(row.lastTestStatus) },
  {
    title: t('安装时间'),
    key: 'installedAt',
    width: 180,
    render: (row) => formatAdminDateTime(row.installedAt, '—'),
  },
  {
    title: t('操作'),
    key: 'actions',
    width: 160,
    render: (row) => h(
      NSpace,
      { size: 6, class: 'mg-table-actions' },
      {
        default: () => [
          // 编辑复用工具编辑页：已安装连接器就是 external_tools 记录，避免另造表单。
          actionButton({
            label: t('编辑'), icon: 'edit',
            onClick: () => router.push(`/tools/${row.toolId}/edit`),
          }),
          // 删除走工具删除接口（后端同时清理 connector_installs，模板标记随之回落）。
          h(NPopconfirm, { onPositiveClick: () => removeInstall(row) }, {
            trigger: () => actionButton({ label: t('删除'), icon: 'delete', tone: 'error' }),
            default: () => t('删除后不可恢复，已绑定该连接器的员工将失去调用能力，确认删除？'),
          }),
        ],
      },
    ),
  },
]);

const installVisible = ref(false);
const installTemplate = ref<ConnectorTemplateDto | null>(null);
const installForm = reactive<{ name: string; values: Record<string, string>; activate: boolean }>({
  name: '',
  values: {},
  activate: false,
});

const CATEGORY_LABELS: Record<string, string> = {
  oa: '协同办公',
  erp: 'ERP 与财务',
  data: '数据与检索',
  devops: '研发运维',
  im: '即时通讯',
};

function categoryLabel(key: string): string {
  return CATEGORY_LABELS[key] ? t(CATEGORY_LABELS[key]) : key;
}

function localize(text?: { zh?: string; en?: string }): string {
  if (!text) return '';
  return (locale.value === 'en-US' ? text.en : text.zh) || text.zh || text.en || '';
}

const filtered = computed(() => {
  const query = keyword.value.trim().toLowerCase();
  return catalog.value.templates.filter((template) => {
    if (category.value && template.category !== category.value) return false;
    if (!query) return true;
    return (
      template.id.toLowerCase().includes(query) ||
      localize(template.name).toLowerCase().includes(query) ||
      localize(template.description).toLowerCase().includes(query)
    );
  });
});
// 模板目录可能上百条（仓库内 connector_templates/*.yaml 全量返回），DOM 只渲染前 N 张，滚到哨兵再放行。
// 与 ToolsPage / ModelsPage / AssetsPage 同一口径（useLazyReveal 为两端同源文件）。
const {
  visible: revealedTemplates,
  hasMore,
  sentinelRef,
  revealMore,
  reset: resetReveal,
} = useLazyReveal(filtered);
// 改搜索词或分类后回到第一批，避免落在上一轮的续渲位置
watch([keyword, category], () => resetReveal());

const installTitle = computed(() => (installTemplate.value ? localize(installTemplate.value.name) : ''));

function selectCategory(key: string) {
  category.value = key;
}

async function load() {
  loading.value = true;
  try {
    catalog.value = await fetchConnectorCatalog({ keyword: keyword.value.trim() });
    notice.value = '';
  } catch (error: any) {
    notice.value = t('加载模板失败') + '：' + detailOf(error);
  } finally {
    loading.value = false;
  }
}

async function loadInstalls() {
  installsLoading.value = true;
  try {
    const result = await fetchConnectorInstalls();
    installs.value = result.items || [];
  } catch (error: any) {
    notice.value = t('加载已安装连接器失败') + '：' + detailOf(error);
  } finally {
    installsLoading.value = false;
  }
}

/** suffix 刷新按钮：按当前标签页刷新，避免「已安装」页点刷新无响应。 */
async function refreshCurrent() {
  if (tab.value === 'installs') {
    await loadInstalls();
    return;
  }
  await load();
}

/** 删除已安装连接器：与工具管理页共用 DELETE /api/v1/tools/{id}，后端联动清理安装记录。 */
async function removeInstall(row: ConnectorInstallDto) {
  try {
    await deleteTool(row.toolId);
    message.success(t('连接器已删除'));
    // 目录的「已安装」标记与安装计数依赖 installs，两处一起刷新。
    await Promise.all([loadInstalls(), load()]);
  } catch (error: any) {
    message.error(t('删除失败') + '：' + detailOf(error));
  }
}

function detailOf(error: any): string {
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail)) return detail.join('；');
  return String(detail || error?.message || error);
}

function openInstall(template: ConnectorTemplateDto) {
  installTemplate.value = template;
  installForm.name = localize(template.name);
  installForm.values = {};
  installForm.activate = false;
  template.params.forEach((param) => {
    installForm.values[param.key] = '';
  });
  installVisible.value = true;
}

async function onInstall() {
  if (!installTemplate.value) return;
  const values: Record<string, string> = {};
  Object.entries(installForm.values).forEach(([key, value]) => {
    if (String(value || '').trim()) values[key] = String(value).trim();
  });
  installing.value = true;
  try {
    await installConnectorTemplate(installTemplate.value.id, {
      name: installForm.name.trim() || undefined,
      values,
      activate: installForm.activate,
    });
    message.success(t('连接器已创建'));
    installVisible.value = false;
    await Promise.all([load(), loadInstalls()]);
    tab.value = 'installs';
  } catch (error: any) {
    notice.value = t('创建连接器失败') + '：' + detailOf(error);
  } finally {
    installing.value = false;
  }
}

onMounted(async () => {
  await load();
  await loadInstalls();
});
</script>

<style scoped>
.connector-market {
  padding: var(--mg-page-padding-y) var(--mg-page-padding-x);
}
/* 搜索/刷新作为 tabs 的 suffix 与标签同行，靠右由 n-tabs 的 flex:1 滚动区推到边缘 */
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.installs-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  width: 100%;
}
.notice {
  margin-bottom: 12px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.cards {
  display: grid;
  padding-top: 2px;
  grid-template-columns: repeat(auto-fill, minmax(var(--mg-density-card-min-width), 1fr));
  grid-auto-rows: max-content;
  gap: var(--mg-density-grid-gap);
}
.card {
  min-height: var(--mg-density-card-min-height);
  padding: var(--mg-density-card-padding);
  gap: var(--mg-density-card-gap);
  transition:
    border-color var(--mg-transition-fast),
    box-shadow var(--mg-transition-fast),
    transform var(--mg-transition-fast);
}
.card:hover {
  /* 与资产中心及其余网格卡一致：hover 蓝色描边 */
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-raised-hover);
  transform: translateY(-2px);
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.desc {
  margin: 8px 0;
  color: var(--mg-text-2);
  font-size: 13px;
  line-height: 1.5;
}
.meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.count {
  color: var(--mg-text-3);
  font-size: 12px;
}
.inline-hint {
  margin-top: 8px;
}
.card-actions {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}
.param-feedback {
  color: var(--mg-text-3);
  font-size: 12px;
}
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
