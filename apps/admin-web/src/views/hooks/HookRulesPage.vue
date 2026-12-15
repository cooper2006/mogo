<script setup lang="ts">
import { t } from '@/composables/i18n';
import { renderMgStatus } from '@/composables/mgStatus';
import { computed, h, onMounted, ref, watch } from 'vue';
import { NButton, NCard, NDataTable, NInput, NModal, NSelect, NSpace, NSwitch, NTag, type DataTableColumns } from 'naive-ui';
import { actionSpace } from '../../utils/tableActions';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import { useClientPagination } from '@/composables/useClientPagination';
import PageIntro from '@/components/PageIntro.vue';
import {
  createHookRule,
  deleteHookRule,
  fetchHookRules,
  updateHookRule,
  type HookRule,
  type HookRuleType,
} from '@/api/dsh_hooks';
import { PLATFORM_TENANT_ID, useAuthStore } from '@/stores/auth';

const loading = ref(false);
const rows = ref<HookRule[]>([]);
const errorMsg = ref('');
const { page, pageSize, pagedRows } = useClientPagination(rows, { pageSize: 20 });

const authStore = useAuthStore();

/**
 * 租户列显示租户名称而非内部 tenant_id。
 *
 * 钩子列表由后端按当前管理员 tenant_id 过滤（admin-api routes/hooks.py:37），
 * 故行内 tenant_id 与登录态一致时直接用 profile.orgName；平台保留租户回退文案；
 * 其余情况（多租户或数据异常）回退原值，避免误标成当前租户名。
 */
function tenantLabel(tenantId?: string | null): string {
  const id = String(tenantId || '').trim();
  if (!id) return '-';
  if (id === PLATFORM_TENANT_ID) return t('平台');
  const profile = authStore.profile;
  if (profile?.tenantId && profile.tenantId === id && profile.orgName) return profile.orgName;
  return id;
}

// 新建规则表单
const form = ref({
  scope: 'tenant' as 'tool' | 'session' | 'tenant',
  rule_type: 'deny_tool' as HookRuleType,
  tool: '',
  fields: '',
  enabled: true,
});

const ruleTypeOptions = computed(() => [
  { label: t('deny_tool（拒绝工具）'), value: 'deny_tool' },
  { label: t('require_field（要求字段）'), value: 'require_field' },
  { label: t('observe（观察）'), value: 'observe' },
]);

const scopeOptions = computed(() => [
  { label: t('tool（工具级）'), value: 'tool' },
  { label: t('session（会话级）'), value: 'session' },
  { label: t('tenant（租户级）'), value: 'tenant' },
]);

async function load() {
  loading.value = true;
  errorMsg.value = '';
  try {
    rows.value = await fetchHookRules();
  } catch (e) {
    errorMsg.value = String(e);
  } finally {
    loading.value = false;
  }
}

function buildConfig(): Record<string, unknown> {
  const cfg: Record<string, unknown> = {};
  const tool = form.value.tool.trim();
  if (tool) cfg.tool = tool;
  if (form.value.rule_type === 'require_field') {
    const fields = form.value.fields
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (fields.length) cfg.fields = fields;
  }
  return cfg;
}

async function submitCreate() {
  const payload = {
    scope: form.value.scope,
    rule_type: form.value.rule_type,
    rule_config: buildConfig(),
    enabled: form.value.enabled,
  };
  try {
    await createHookRule(payload);
    form.value.tool = '';
    form.value.fields = '';
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  }
}

async function toggleEnabled(rule: HookRule) {
  try {
    await updateHookRule(rule.rule_id, { enabled: !rule.enabled });
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  }
}

async function remove(rule: HookRule) {
  if (!window.confirm(t('确认删除该钩子规则？删除后立即生效且不可恢复。'))) return;
  try {
    await deleteHookRule(rule.rule_id);
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  }
}

// 编辑弹窗：PATCH /hooks/rules/{id} 支持 scope / rule_type / rule_config / enabled，
// 此前页面只用它切 enabled，改规则只能删了重建。
const showEdit = ref(false);
const savingEdit = ref(false);
const editingRuleId = ref('');
const editForm = ref({
  scope: 'tenant' as 'tool' | 'session' | 'tenant',
  rule_type: 'deny_tool' as HookRuleType,
  tool: '',
  fields: '',
  enabled: true,
});

function openEdit(rule: HookRule) {
  editingRuleId.value = rule.rule_id;
  const cfg = (rule.rule_config ?? {}) as { tool?: unknown; fields?: unknown };
  editForm.value = {
    scope: (rule.scope as 'tool' | 'session' | 'tenant') || 'tenant',
    rule_type: rule.rule_type,
    tool: typeof cfg.tool === 'string' ? cfg.tool : '',
    fields: Array.isArray(cfg.fields) ? cfg.fields.join(', ') : '',
    enabled: rule.enabled,
  };
  showEdit.value = true;
}

async function submitEdit() {
  const id = editingRuleId.value;
  if (!id) return;
  const cfg: Record<string, unknown> = {};
  const tool = editForm.value.tool.trim();
  if (tool) cfg.tool = tool;
  if (editForm.value.rule_type === 'require_field') {
    const fields = editForm.value.fields
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (fields.length) cfg.fields = fields;
  }
  savingEdit.value = true;
  try {
    await updateHookRule(id, {
      scope: editForm.value.scope,
      rule_type: editForm.value.rule_type,
      rule_config: cfg,
      enabled: editForm.value.enabled,
    });
    showEdit.value = false;
    await load();
  } catch (e) {
    errorMsg.value = String(e);
  } finally {
    savingEdit.value = false;
  }
}

const columns = computed<DataTableColumns<HookRule>>(() => [
  {
    title: t('作用域'),
    key: 'scope',
    width: 90,
    render: (row) => h(NTag, { size: 'small' }, () => row.scope),
  },
  {
    title: t('类型'),
    key: 'rule_type',
    width: 120,
    render: (row) => renderMgStatus(row.rule_type, row.rule_type === 'deny_tool' ? 'danger' : 'info'),
  },
  {
    title: t('配置'),
    key: 'rule_config',
    minWidth: 160,
    render: (row) => JSON.stringify(row.rule_config ?? {}),
  },
  {
    title: t('启用'),
    key: 'enabled',
    width: 70,
    render: (row) =>
      h(NSwitch, {
        value: row.enabled,
        onUpdateValue: () => toggleEnabled(row),
        size: 'small',
      }),
  },
  {
    title: t('租户'),
    key: 'tenant_id',
    width: 160,
    render: (row) => tenantLabel(row.tenant_id),
  },
  {
    title: t('操作'),
    key: 'actions',
    width: 170,
    render: (row) => actionSpace([
      { label: t('编辑'), icon: 'edit', onClick: () => openEdit(row) },
      { label: t('删除'), icon: 'delete', tone: 'error', onClick: () => remove(row) },
    ]),
  },
]);

onMounted(load);
</script>

<template>
  <div class="page-container mg-page--wide">
    <PageIntro
      :title="t('钩子规则')"
      :description="t('PreToolUse 声明式拦截规则（deny_tool / require_field / observe）；编辑后下一次工具调用即时生效。')"
      :tags="[t('009 钩子拦截'), t('fail-closed')]"
    />
    <NCard class="shell-card" :title="t('新建规则')" :bordered="false" size="large">
      <div class="rule-toolbar">
        <NSpace align="center" :size="10" :wrap="true" class="rule-toolbar__fields">
          <NSelect v-model:value="form.scope" :options="scopeOptions" style="width: 160px" />
          <NSelect v-model:value="form.rule_type" :options="ruleTypeOptions" style="width: 200px" />
          <NInput v-model:value="form.tool" :placeholder="t('工具名（可选）')" style="width: 180px" />
          <NInput
            v-if="form.rule_type === 'require_field'"
            v-model:value="form.fields"
            :placeholder="t('要求字段（逗号分隔，如 query）')"
            style="width: 240px"
          />
        </NSpace>
        <NSpace align="center" :size="10" class="rule-toolbar__actions">
          <NButton type="primary" @click="submitCreate">{{ t('添加规则') }}</NButton>
          <NButton @click="load">{{ t('刷新') }}</NButton>
        </NSpace>
      </div>
    </NCard>
    <NCard class="list-card shell-card" :title="t('规则列表')" :bordered="false" size="large">
      <p v-if="errorMsg" style="color: #d03050">{{ errorMsg }}</p>
      <div class="table-area">
        <NDataTable
          class="rule-table"
          :columns="columns"
          :data="pagedRows"
          :loading="loading"
          :pagination="false"
          size="small"
          flex-height
        />
      </div>
      <TablePagination :page="page" :page-size="pageSize" :total="rows.length" :show-size-picker="false" />
    </NCard>
  </div>
  <NModal
    v-model:show="showEdit"
    preset="card"
    :title="t('编辑规则')"
    style="width: 560px"
    :bordered="false"
  >
    <NSpace vertical :size="12">
      <div class="edit-field">
        <div class="mg-caption">{{ t('作用域') }}</div>
        <NSelect v-model:value="editForm.scope" :options="scopeOptions" />
      </div>
      <div class="edit-field">
        <div class="mg-caption">{{ t('规则类型') }}</div>
        <NSelect v-model:value="editForm.rule_type" :options="ruleTypeOptions" />
      </div>
      <div class="edit-field">
        <div class="mg-caption">{{ t('工具名（可选）') }}</div>
        <NInput v-model:value="editForm.tool" :placeholder="t('留空表示匹配全部工具')" />
      </div>
      <div v-if="editForm.rule_type === 'require_field'" class="edit-field">
        <div class="mg-caption">{{ t('要求字段（逗号分隔，如 query）') }}</div>
        <NInput v-model:value="editForm.fields" :placeholder="t('如 query, filters')" />
      </div>
      <div class="edit-field edit-field--row">
        <span class="mg-caption">{{ t('启用') }}</span>
        <NSwitch v-model:value="editForm.enabled" />
      </div>
    </NSpace>
    <template #footer>
      <NSpace justify="end" :size="10">
        <NButton @click="showEdit = false">{{ t('取消') }}</NButton>
        <NButton type="primary" :loading="savingEdit" @click="submitEdit">{{ t('保存修改') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.list-card {
  width: 100%;
  margin: 0;
  flex: 1;
  min-height: 0;
}

.list-card :deep(.n-card-content) {
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.table-area {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

:deep(.table-area .n-data-table) {
  height: 100%;
}

.rule-table,
:deep(.rule-table .n-data-table-wrapper),
:deep(.rule-table .n-data-table-base-table),
:deep(.rule-table .n-data-table-base-table-body) {
  height: 100%;
  min-height: 0;
}

.rule-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.rule-toolbar__fields {
  flex: 1 1 auto;
  min-width: 0;
}

.rule-toolbar__actions {
  margin-left: auto;
}
</style>

.edit-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.edit-field--row {
  flex-direction: row;
  align-items: center;
  gap: 12px;
}
