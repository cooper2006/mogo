<script setup lang="ts">
import { t } from '@/composables/i18n';
import { computed, h, onMounted, reactive, ref, watch } from 'vue';
import {
  NButton,
  NCard,
  NDataTable,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NPopconfirm,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  type DataTableColumns,
} from 'naive-ui';
import { actionButton } from '../../utils/tableActions';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import { useClientPagination } from '@/composables/useClientPagination';
import PageIntro from '@/components/PageIntro.vue';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import {
  createEgressRule,
  deleteEgressRule,
  fetchEgressAllowlist,
  updateEgressRule,
  type EgressRule,
  type EgressScope,
} from '@/api/egress';

const loading = ref(false);
const saving = ref(false);
const rows = ref<EgressRule[]>([]);
const errorMsg = ref('');
const { page, pageSize, pagedRows } = useClientPagination(rows, { pageSize: 20 });

const scopeLabel = computed<Record<EgressScope, string>>(() => ({
  platform: t('平台'),
  tenant: t('租户'),
  tool: t('工具'),
}));

const scopeOptions = computed<{ label: string; value: EgressScope }[]>(() => [
  { label: t('platform（平台默认）'), value: 'platform' },
  { label: t('tenant（租户级）'), value: 'tenant' },
  { label: t('tool（工具例外）'), value: 'tool' },
]);

async function load() {
  loading.value = true;
  errorMsg.value = '';
  try {
    const data = await fetchEgressAllowlist();
    rows.value = data.items;
  } catch (e) {
    errorMsg.value = String(e);
  } finally {
    loading.value = false;
  }
}

// ---------------------------------------------------------------------------
// 新建 / 编辑弹窗（表单字段严格对齐后端 create/update payload）
// ---------------------------------------------------------------------------

const showModal = ref(false);
const editingId = ref('');
const form = reactive({
  scope: 'tenant' as EgressScope,
  match_domain: '',
  path_prefix: '',
  tool_id: '',
  enabled: true,
  note: '',
});
const formError = ref('');

function resetForm() {
  editingId.value = '';
  form.scope = 'tenant';
  form.match_domain = '';
  form.path_prefix = '';
  form.tool_id = '';
  form.enabled = true;
  form.note = '';
  formError.value = '';
}

function openCreate() {
  resetForm();
  showModal.value = true;
}

function openEdit(rule: EgressRule) {
  editingId.value = rule.entry_id;
  form.scope = rule.scope;
  form.match_domain = rule.match_domain;
  form.path_prefix = rule.path_prefix;
  form.tool_id = rule.tool_id;
  form.enabled = rule.enabled;
  form.note = rule.note;
  formError.value = '';
  showModal.value = true;
}

function validate(): string {
  if (!form.match_domain.trim()) return t('域名后缀不能为空（例如 api.example.com）');
  if (form.scope === 'tool' && !form.tool_id.trim()) return t('工具级条目需要填写工具 ID');
  return '';
}

async function submit() {
  const problem = validate();
  if (problem) {
    formError.value = problem;
    return;
  }
  saving.value = true;
  formError.value = '';
  const base = {
    match_domain: form.match_domain.trim(),
    path_prefix: form.path_prefix.trim(),
    enabled: form.enabled,
    note: form.note,
  };
  try {
    if (editingId.value) {
      await updateEgressRule(editingId.value, base);
    } else {
      await createEgressRule({
        ...base,
        scope: form.scope,
        tool_id: form.scope === 'tool' ? form.tool_id.trim() : '',
      });
    }
    showModal.value = false;
    await load();
  } catch (e) {
    formError.value = String(e);
  } finally {
    saving.value = false;
  }
}

async function toggleEnabled(rule: EgressRule) {
  try {
    await updateEgressRule(rule.entry_id, { enabled: !rule.enabled });
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  }
}

async function remove(rule: EgressRule) {
  try {
    await deleteEgressRule(rule.entry_id);
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  }
}

const scopeTagType = (scope: EgressScope) =>
  scope === 'platform' ? 'warning' : scope === 'tool' ? 'info' : 'default';

const columns = computed<DataTableColumns<EgressRule>>(() => [
  {
    title: t('作用域'),
    key: 'scope',
    width: 110,
    render: (row) => h(NTag, { size: 'small', type: scopeTagType(row.scope) }, () => scopeLabel.value[row.scope] ?? row.scope),
  },
  {
    title: t('域名后缀'),
    key: 'match_domain',
    minWidth: 180,
    render: (row) => row.match_domain,
  },
  {
    title: t('路径前缀'),
    key: 'path_prefix',
    width: 130,
    render: (row) => (row.path_prefix ? `/${row.path_prefix}` : t('全部路径')),
  },
  {
    title: t('工具 ID'),
    key: 'tool_id',
    width: 110,
    render: (row) => (row.scope === 'tool' ? row.tool_id : '—'),
  },
  {
    title: t('启用'),
    key: 'enabled',
    width: 80,
    render: (row) =>
      h(NSwitch, {
        value: row.enabled,
        onUpdateValue: () => toggleEnabled(row),
        size: 'small',
      }),
  },
  {
    title: t('说明'),
    key: 'note',
    minWidth: 160,
    render: (row) => row.note || '—',
  },
  {
    title: t('更新时间'),
    key: 'updated_at',
    width: 170,
    render: (row) => formatAdminDateTime(row.updated_at, '-'),
  },
  {
    title: t('操作'),
    key: 'actions',
    width: 160,
    render: (row) =>
      h(NSpace, { size: 6, class: 'mg-table-actions' }, () => [
        actionButton({ label: t('编辑'), icon: 'edit', onClick: () => openEdit(row) }),
        h(
          NPopconfirm,
          { onPositiveClick: () => remove(row) },
          {
            trigger: () => actionButton({ label: t('删除'), icon: 'delete', tone: 'error' }),
            default: () => t('确认删除条目 {domain}？', { domain: row.match_domain }),
          },
        ),
      ]),
  },
]);

onMounted(load);
</script>

<template>
  <div class="page-container mg-page--wide">
    <PageIntro
      :title="t('出站访问控制')"
      :description="t('出站白名单（platform / tenant / tool 三层并集）：未命中任一层的出站调用一律拒绝（fail-closed），命中/拒绝均落审计。域名后缀匹配覆盖全部子域，可附加路径前缀。')"
      :tags="[t('038 出站沙箱'), t('默认拒绝'), t('SSRF 防护')]"
    />
    <p v-if="errorMsg" style="color: #d03050">{{ errorMsg }}</p>

    <NCard class="list-card shell-card" :bordered="false" size="large">
      <NSpace justify="space-between" align="center" style="margin-bottom: 12px">
        <span>{{ t('允许列表（{count} 条）', { count: rows.length }) }}</span>
        <NSpace>
          <NButton size="small" @click="load">{{ t('刷新') }}</NButton>
          <NButton size="small" type="primary" @click="openCreate">{{ t('新建条目') }}</NButton>
        </NSpace>
      </NSpace>
      <NDataTable :columns="columns" :data="pagedRows" :loading="loading" :row-key="(row: EgressRule) => row.entry_id" size="small" :pagination="false" />
      <TablePagination :page="page" :page-size="pageSize" :total="rows.length" :show-size-picker="false" />
      <p v-if="!loading && !errorMsg && rows.length === 0" style="color: #888">{{ t('暂无白名单条目。空白单时所有出站调用将被拒绝，请先写入必需域名。') }}</p>
    </NCard>

    <NModal
      v-model:show="showModal"
      preset="card"
      :title="editingId ? t('编辑出站条目') : t('新建出站条目')"
      style="width: 560px"
    >
      <NForm label-placement="left" label-width="96px" size="small">
        <NFormItem :label="t('作用域')">
          <NSelect v-model:value="form.scope" :options="scopeOptions" :disabled="Boolean(editingId)" />
        </NFormItem>
        <NFormItem :label="t('域名后缀')">
          <NInput v-model:value="form.match_domain" :placeholder="t('如 api.example.com（覆盖其全部子域）')" />
        </NFormItem>
        <NFormItem v-if="form.scope === 'tool'" :label="t('工具 ID')">
          <NInput v-model:value="form.tool_id" :placeholder="t('绑定工具 ID（仅该工具生效）')" />
        </NFormItem>
        <NFormItem :label="t('路径前缀')">
          <NInput v-model:value="form.path_prefix" :placeholder="t('可选，如 v1（不填则匹配该域全部路径）')" />
        </NFormItem>
        <NFormItem :label="t('启用')">
          <NSwitch v-model:value="form.enabled" />
        </NFormItem>
        <NFormItem :label="t('说明')">
          <NInput v-model:value="form.note" type="textarea" :rows="2" :placeholder="t('备注（可选）')" />
        </NFormItem>
      </NForm>
      <p v-if="formError" style="color: #d03050">{{ formError }}</p>
      <template #footer>
        <NSpace justify="end">
          <NButton size="small" @click="showModal = false">{{ t('取消') }}</NButton>
          <NButton size="small" type="primary" :loading="saving" @click="submit">{{ t('保存') }}</NButton>
        </NSpace>
      </template>
    </NModal>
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
}

.list-card :deep(.n-card-content) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

</style>
