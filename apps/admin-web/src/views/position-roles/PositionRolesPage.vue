<script setup lang="ts">
import {manageLink} from '@/access/links'
import {can} from '@/access/session'
import { t } from '@/composables/i18n';
import { renderMgStatus } from '@/composables/mgStatus';
import { computed, h, onMounted, ref, watch } from 'vue';
import { NSpace, NTag, useDialog, useMessage, type DataTableColumns } from 'naive-ui';
import { actionSpace } from '../../utils/tableActions';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import { useClientPagination } from '@/composables/useClientPagination';
import PageIntro from '@/components/PageIntro.vue';
import RoleCapabilityEditor from './RoleCapabilityEditor.vue';
import {
  copyPositionRole, createPositionRole, deletePositionRole, listPositionRoles,
  setPositionRoleEnabled, updatePositionRole,
  type PositionRole, type PositionRoleDraft,
} from '@/api/positionRoles';

const message = useMessage();
const dialog = useDialog();
const loading = ref(false);
const saving = ref(false);
const roles = ref<PositionRole[]>([]);
const { page, pageSize, pagedRows: pagedRoles } = useClientPagination(roles, { pageSize: 20 });
const editorVisible = ref(false);
const editing = ref<PositionRole | null>(null);

// 工具/技能授权目前没有编辑 UI，后端 PositionRolePayload 默认 selected + 空列表：
// 新建时沿用该默认值，编辑时在 openEdit 里原样带回，避免 PATCH 掉已有授权。
const emptyDraft = (): PositionRoleDraft => ({
  name: '', description: '', status: 'active',
  capabilities: { content_generation: true, image_generation: false, video_generation: false, code_generation: false, browser_automation: false, internal_knowledge: true },
  toolAccessMode: 'selected', toolIds: [], skillAccessMode: 'selected', skillIds: [],
});
const draft = ref<PositionRoleDraft>(emptyDraft());

const enabledSummary = computed(() => Object.entries(draft.value.capabilities).filter(([, value]) => value).length);

async function load() {
  loading.value = true;
  try {
    roles.value = await listPositionRoles();
  } finally { loading.value = false; }
}

function openCreate() { editing.value = null; draft.value = emptyDraft(); editorVisible.value = true; }
function openEdit(role: PositionRole) {
  editing.value = role;
  draft.value = {
    name: role.name, description: role.description, status: role.status, capabilities: { ...role.capabilities },
    toolAccessMode: role.toolAccessMode, toolIds: [...role.toolIds],
    skillAccessMode: role.skillAccessMode, skillIds: [...role.skillIds],
  };
  editorVisible.value = true;
}
async function save() {
  if (!draft.value.name.trim()) return message.warning(t('legacy.enter_a_position_role_name'));
  saving.value = true;
  try {
    if (editing.value) await updatePositionRole(editing.value.id, draft.value); else await createPositionRole(draft.value);
    editorVisible.value = false; message.success(t('legacy.position_role_saved')); await load();
  } catch (error: any) { message.error(error?.response?.data?.detail || error?.message || t('legacy.failed_to_save')); }
  finally { saving.value = false; }
}
async function copyRole(role: PositionRole) {
  try { await copyPositionRole(role.id, t('legacy.copy_9cb84a1', { name: role.name })); message.success(t('legacy.position_role_copied')); await load(); }
  catch (error: any) { message.error(error?.response?.data?.detail || t('legacy.copy_failed')); }
}
function removeRole(role: PositionRole) {
  dialog.warning({ title: t('legacy.delete_position_role'), content: t('legacy.delete_the_position_role', { name: role.name }), positiveText: t('legacy.delete'), negativeText: t('legacy.cancel'), async onPositiveClick() { try { await deletePositionRole(role.id); message.success(t('legacy.deleted')); await load(); } catch (error: any) { message.error(error?.response?.data?.detail || t('legacy.failed_to_delete')); } } });
}
async function toggle(role: PositionRole, enabled: boolean) {
  if (!enabled && role.memberCount > 0) {
    dialog.warning({
      title: t('legacy.disable_position_role'),
      content: t('legacy.is_still_assigned_to_employees_disabling_it_removes_these', { name: role.name, count: role.memberCount }),
      positiveText: t('legacy.disable_anyway'), negativeText: t('legacy.cancel'),
      onPositiveClick: () => applyRoleStatus(role, enabled),
    });
    return;
  }
  await applyRoleStatus(role, enabled);
}

async function applyRoleStatus(role: PositionRole, enabled: boolean) {
  try { await setPositionRoleEnabled(role.id, enabled); await load(); }
  catch (error: any) { message.error(error?.response?.data?.detail || t('legacy.failed_to_update_status')); }
}

const labels: Record<string, string> = { content_generation: t('legacy.content'), image_generation: t('legacy.image'), code_generation: t('legacy.code_33246dd'), browser_automation: t('legacy.browser'), internal_knowledge: t('legacy.knowledge') };
const columns = computed<DataTableColumns<PositionRole>>(() => [
  { title: t('legacy.position_role'), key: 'name', render: row => h('div', { class: 'role-name' }, [h('strong', row.name), row.protected ? renderMgStatus(t('legacy.system_protected'), 'info') : null, h('small', row.description || t('legacy.no_description_6dd28f4'))]) },
  { title: t('legacy.enabled_capabilities'), key: 'capabilities', render: row => h(NSpace, { size: 6 }, { default: () => Object.entries(row.capabilities).filter(([, enabled]) => enabled).map(([key]) => h(NTag, { size: 'small', bordered: false }, { default: () => labels[key] })) }) },
  { title: t('legacy.employees_9834f85'), key: 'memberCount', width: 80 },
  { title: t('legacy.status'), key: 'status', width: 100, render: row => renderMgStatus(row.status === 'active' ? t('legacy.active') : t('legacy.disabled'), row.status === 'active' ? 'success' : 'neutral') },
  { title: t('legacy.actions'), key: 'actions', width: 260, render: row => actionSpace([
    { label: t('legacy.edit'), icon: 'edit', disabled: row.protected, onClick: () => openEdit(row) },
    { label: t('legacy.copy'), icon: 'clone', onClick: () => copyRole(row) },
    { label: row.status === 'active' ? t('legacy.disabled') : t('legacy.active'), icon: row.status === 'active' ? 'offline' : 'restore', tone: row.status === 'active' ? 'warning' : 'success', disabled: row.protected, onClick: () => toggle(row, row.status !== 'active') },
    { label: t('legacy.delete'), icon: 'delete', tone: 'error', disabled: row.protected, onClick: () => removeRole(row) },
  ]) },
]);

onMounted(load);
</script>

<template>
  <div class="mg-page mg-page--wide position-role-page">
    <n-card class="position-role-card" :bordered="false" size="large">
      <div class="position-role-content">
        <div class="page-head"><PageIntro :title="t('legacy.position_roles')" :description="t('legacy.configure_visible_and_executable_agent_capabilities_by_employee_responsibili')" /><n-button type="primary" @click="openCreate">{{ t('legacy.create_position_role') }}</n-button></div>
        <div class="role-table-card"><n-data-table :columns="columns" :data="pagedRoles" :loading="loading" :bordered="false" :pagination="false" /></div>
        <TablePagination :page="page" :page-size="pageSize" :total="roles.length" :show-size-picker="false" />
      </div>
    </n-card>
    <n-drawer v-model:show="editorVisible" :width="720" placement="right">
      <n-drawer-content :title="editing ? t('legacy.edit_feaeda3', { name: editing.name }) : t('legacy.create_position_role')" closable>
        <n-form :model="draft" label-placement="top">
          <n-grid :cols="2" :x-gap="14"><n-grid-item><n-form-item :label="t('legacy.position_role_name')" required><n-input v-model:value="draft.name" /></n-form-item></n-grid-item><n-grid-item><n-form-item :label="t('legacy.status')"><n-select v-model:value="draft.status" :options="[{ label: t('legacy.active'), value: 'active' }, { label: t('legacy.disabled'), value: 'disabled' }]" /></n-form-item></n-grid-item></n-grid>
          <n-form-item :label="t('legacy.description')"><n-input v-model:value="draft.description" type="textarea" :rows="2" /></n-form-item>
          <RoleCapabilityEditor v-model="draft" />
        </n-form>
        <template #footer><div class="drawer-footer"><span>{{ t('legacy.base_capabilities_enabled', { count: enabledSummary }) }}</span><n-space><n-button @click="editorVisible = false">{{ t('legacy.cancel') }}</n-button><n-button type="primary" :loading="saving" @click="save">{{ t('legacy.save') }}</n-button></n-space></div></template>
      </n-drawer-content>
    </n-drawer>
  </div>
</template>

<style scoped>
.position-role-page { height: 100%; min-height: 0; display: flex; flex-direction: column; }
.position-role-card { min-width: 0; border-radius: 8px; }
.position-role-content { display: grid; gap: 16px; min-width: 0; }
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 20px; }
.role-table-card { overflow: hidden; border: 1px solid var(--mg-border); border-radius: 10px; }
.role-name { display: grid; grid-template-columns: max-content max-content; align-items: center; gap: 4px 8px; }
.role-name small { grid-column: 1 / -1; color: var(--mg-text-2); font-weight: 400; }
.drawer-footer { min-width: 670px; display: flex; align-items: center; justify-content: space-between; color: var(--mg-text-2); }
@media (max-width: 860px) { .page-head { align-items: flex-start; flex-direction: column; } }
</style>
