<script setup lang="ts">
import { t } from '@/composables/i18n';
import { renderMgStatus } from '@/composables/mgStatus';
// 053-plaza-template-distribution —— 模板管理页（US1 / US2 / US3）。
// 发布（032 门禁）、克隆入口；上架/下架统一走「资产上架」菜单（portal_listings 单源）。
import { computed, h, onMounted, ref, watch } from 'vue';
import {
  NCard, NButton, NSelect, NEmpty, NSpace, NDataTable, NModal, NInput, NForm, NFormItem, NPopconfirm, NTooltip, useMessage,
} from 'naive-ui';
import { actionButton } from '../../utils/tableActions';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import { useClientPagination } from '@/composables/useClientPagination';
import PageIntro from '@/components/PageIntro.vue';
import {
  fetchTemplates, createTemplate, publishTemplate,
  fetchTemplate, updateTemplate, deleteTemplate,
  cloneTemplate, templateErrorReason,
  type TemplateSummary, type TemplateAssetType,
} from '@/api/templates';

const message = useMessage();
const loading = ref(true);
const error = ref('');
const templates = ref<TemplateSummary[]>([]);
const assetType = ref<TemplateAssetType | 'all'>('all');
const { page, pageSize, pagedRows: pagedTemplates } = useClientPagination(templates, { pageSize: 20 });

const typeOptions = [
  { label: t('全部'), value: 'all' },
  { label: '员工模板', value: 'employee_template' },
  { label: 'SOP 模板', value: 'sop_template' },
];

const typeLabels: Record<string, string> = {
  employee_template: '员工模板',
  sop_template: 'SOP 模板',
};

// 模板自身的发布态（与上架态 listed 分列展示）。
const typeStateLabels: Record<string, string> = {
  draft: '草稿',
  published: '已发布',
  offline: '已撤回',
};

// 删除守卫（与后端 DELETE 端点一致）：已发布须先撤回，门户在架须先下架。
function deleteBlockedReason(row: TemplateSummary): string | null {
  if (row.state === 'published') return t('已发布模板不可删除，请先撤回');
  if (row.listed === true) return t('门户在架模板不可删除，请先在「资产上架」下架');
  return null;
}

const columns = [
  { title: '名称', key: 'name', minWidth: 200 },
  { title: '类型', key: 'asset_type', width: 90, render: (row: TemplateSummary) => typeLabels[row.asset_type] || row.asset_type },
  { title: '版本', key: 'version', width: 60 },
  {
    // 发布态 = 模板自身 state（032 门禁结果）。
    title: '发布状态', key: 'state', width: 110,
    render: (row: TemplateSummary) => renderMgStatus(
      typeStateLabels[row.state] || row.state,
      row.state === 'published' ? 'success' : row.state === 'offline' ? 'warning' : 'neutral',
    ),
  },
  {
    // 上架态 = portal_listings.published（单一数据源，与资产上架页一致）。
    title: '上架状态', key: 'listed', width: 110,
    render: (row: TemplateSummary) => renderMgStatus(
      row.listed === true ? t('已上架') : t('未上架'),
      row.listed === true ? 'success' : 'neutral',
    ),
  },
  { title: '描述', key: 'description', minWidth: 240, ellipsis: { tooltip: true } },
  {
    title: '操作', key: 'actions', width: 280,
    render: (row: TemplateSummary) => h(NSpace, { wrap: true }, {
      default: () => [
        // 编辑（管理侧 US1）：草稿可改，非草稿原件只读（FR-003）。
        h(NTooltip, null, {
          trigger: () => actionButton({
            label: t('编辑'), icon: 'edit',
            disabled: row.readonly,
            onClick: () => openEdit(row),
          }),
          default: () => row.readonly
            ? '非草稿模板原件只读，不可编辑'
            : '编辑名称 / 描述 / 内容 JSON',
        }),
        // 发布（032 门禁）留在本页，恒显入口：已发布时置灰并说明；
        // 上架/下架统一走「资产上架」菜单。
        h(NTooltip, null, {
          trigger: () => actionButton({
            label: t('发布'), icon: 'publish', tone: 'primary',
            disabled: row.state === 'published',
            onClick: () => onPublish(row),
          }),
          default: () => (row.state === 'published'
            ? t('已发布，无需重复发布；如需上架到门户请前往「资产上架」菜单')
            : t('发布前需通过 032 评测门禁')),
        }),
        row.state === 'published'
          ? actionButton({ label: t('克隆'), icon: 'clone', onClick: () => openClone(row) })
          : null,
        // 删除：仅草稿 / 已撤回可删；已发布须先撤回、门户在架须先下架（后端同样 fail-closed）。
        deleteBlockedReason(row)
          ? actionButton({
            label: t('删除'), icon: 'delete', tone: 'error',
            disabled: true, title: deleteBlockedReason(row) || undefined,
          })
          : h(NPopconfirm, { onPositiveClick: () => onDelete(row) }, {
            trigger: () => actionButton({ label: t('删除'), icon: 'delete', tone: 'error' }),
            default: () => t('删除后不可恢复，已克隆副本不受影响，确认删除？'),
          }),
      ],
    }),
  },
];

async function load() {
  loading.value = true;
  error.value = '';
  try {
    const res = await fetchTemplates(assetType.value === 'all' ? {} : { asset_type: assetType.value });
    templates.value = res.items;
  } catch (e) {
    error.value = templateErrorReason(e);
  } finally {
    loading.value = false;
  }
}

// 创建模板
const showCreate = ref(false);
const createForm = ref({ name: '', asset_type: 'sop_template' as TemplateAssetType, description: '' });

async function onCreate() {
  if (!createForm.value.name.trim()) {
    message.warning('请填写模板名称');
    return;
  }
  try {
    await createTemplate({
      name: createForm.value.name,
      asset_type: createForm.value.asset_type,
      content: { orchestration: { id: 'new_sop', version: '1', mode: 'graph' }, nodes: [] },
      description: createForm.value.description,
    });
    message.success('模板已创建（草稿）');
    showCreate.value = false;
    await load();
  } catch (e) {
    message.error(templateErrorReason(e));
  }
}

// 编辑（原件只读 FR-003：仅草稿可改）；内容 JSON 惰性取自详情接口。
const showEdit = ref(false);
const editTarget = ref<TemplateSummary | null>(null);
const editForm = ref({ name: '', description: '', contentJson: '' });
const editContentLoading = ref(false);
const editSaving = ref(false);
const editTitle = '编辑模板';
const editHint = computed(() => editTarget.value
  ? `正在编辑「${editTarget.value.name}」，非草稿原件只读，保存后生效。`
  : '');

function openEdit(row: TemplateSummary) {
  editTarget.value = row;
  editForm.value = { name: row.name, description: row.description, contentJson: '' };
  showEdit.value = true;
  editContentLoading.value = true;
  fetchTemplate(row.template_id)
    .then((detail) => {
      editForm.value.contentJson = JSON.stringify(detail.content ?? {}, null, 2);
    })
    .catch(() => {
      // 内容保持留空，保存时沿用原内容。
    })
    .finally(() => {
      editContentLoading.value = false;
    });
}

async function onEdit() {
  const target = editTarget.value;
  if (!target) return;
  const name = editForm.value.name.trim();
  if (!name) {
    message.warning('请填写模板名称');
    return;
  }
  let content: Record<string, unknown> | undefined;
  const raw = editForm.value.contentJson.trim();
  if (raw) {
    try {
      const parsed: unknown = JSON.parse(raw);
      if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('content must be a JSON object');
      }
      content = parsed as Record<string, unknown>;
    } catch {
      message.warning('内容 JSON 格式不正确，须为 JSON 对象');
      return;
    }
  }
  editSaving.value = true;
  try {
    await updateTemplate(target.template_id, {
      name,
      description: editForm.value.description,
      ...(content ? { content } : {}),
    });
    message.success('模板已更新');
    showEdit.value = false;
    await load();
  } catch (e) {
    message.error(templateErrorReason(e));
  } finally {
    editSaving.value = false;
  }
}

// 发布（032 门禁）：只把模板 state draft→published，不写 portal_listings。
// 上架 / 下架统一走「资产上架」菜单。
async function onPublish(row: TemplateSummary) {
  try {
    await publishTemplate(row.template_id);
    message.success('发布成功（门禁已通过），可在「资产上架」菜单上架到门户');
    await load();
  } catch (e) {
    // 409 门禁拦截的后端 detail 含可执行指引（如「请先创建黄金测试集再上架」）。
    message.error(templateErrorReason(e));
  }
}

// 删除（仅草稿 / 已撤回；已发布须先撤回、门户在架须先下架，后端同口径 409）。
async function onDelete(row: TemplateSummary) {
  try {
    await deleteTemplate(row.template_id);
    message.success('模板已删除');
    await load();
  } catch (e) {
    message.error(templateErrorReason(e));
  }
}

// 克隆
const showClone = ref(false);
const cloneTarget = ref<TemplateSummary | null>(null);
const cloneForm = ref({ cloner_id: '', name: '' });

function openClone(row: TemplateSummary) {
  cloneTarget.value = row;
  cloneForm.value = { cloner_id: '', name: '' };
  showClone.value = true;
}

async function onClone() {
  if (!cloneTarget.value) return;
  try {
    await cloneTemplate(cloneTarget.value.template_id, {
      cloner_id: cloneForm.value.cloner_id || 'admin',
      name: cloneForm.value.name || undefined,
    });
    message.success('克隆完成，副本已生成');
    showClone.value = false;
    await load();
  } catch (e) {
    message.error(templateErrorReason(e));
  }
}

onMounted(load);
</script>

<template>
  <div class="mg-page mg-page--wide">
    <PageIntro
      :title="t('模板管理')"
      :description="t('员工 / SOP 模板发布（032 门禁）与克隆副本；上架/下架统一在「资产上架」菜单操作。')"
    />
    <NCard class="list-card shell-card" :bordered="false" size="large">
      <template #header>
        <div class="tpl-toolbar">
          <NSpace align="center" class="tpl-toolbar__left">
            <span>{{ t('模板列表') }}</span>
            <NSelect
              v-model:value="assetType"
              :options="typeOptions"
              :placeholder="t('全部类型')"
              style="width: 160px"
              @update:value="load"
            />
          </NSpace>
          <NSpace align="center" class="tpl-toolbar__right">
            <NButton type="primary" @click="showCreate = true">{{ t('新建模板') }}</NButton>
            <NButton @click="load">{{ t('刷新') }}</NButton>
          </NSpace>
        </div>
      </template>
      <NEmpty v-if="!loading && templates.length === 0" :description="t('暂无模板')" />
      <template v-if="loading || templates.length > 0">
        <!-- scroll-x = 200+90+60+110+110+240+280 = 1090; narrow viewports scroll instead of clipping -->
        <div class="table-area">
          <NDataTable
            class="template-table"
            :scroll-x="1090"
            :columns="columns"
            :data="pagedTemplates"
            :loading="loading"
            :row-key="(row: TemplateSummary) => row.template_id"
            :pagination="false"
            flex-height
          />
        </div>
        <TablePagination v-if="templates.length > 0" :page="page" :page-size="pageSize" :total="templates.length" :show-size-picker="false" />
      </template>
      <p v-if="error" style="color: #d03050">{{ error }}</p>
    </NCard>

    <NModal v-model:show="showCreate" :title="t('新建模板')" preset="card" style="width: 520px">
      <NForm>
        <NFormItem :label="t('名称')">
          <NInput v-model:value="createForm.name" :placeholder="t('如：合同审查 SOP')" />
        </NFormItem>
        <NFormItem :label="t('类型')">
          <NSelect v-model:value="createForm.asset_type" :options="typeOptions" />
        </NFormItem>
        <NFormItem :label="t('描述')">
          <NInput v-model:value="createForm.description" type="textarea" />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showCreate = false">{{ t('取消') }}</NButton>
          <NButton type="primary" @click="onCreate">{{ t('创建') }}</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="showEdit" :title="editTitle" preset="card" style="width: 640px">
      <p v-if="editTarget">{{ editHint }}</p>
      <NForm style="margin-top: 12px">
        <NFormItem :label="t('名称')">
          <NInput v-model:value="editForm.name" :maxlength="200" />
        </NFormItem>
        <NFormItem :label="t('描述')">
          <NInput v-model:value="editForm.description" type="textarea" :rows="3" />
        </NFormItem>
        <NFormItem :label="t('内容 JSON')">
          <NInput
            v-model:value="editForm.contentJson"
            class="tpl-edit-json"
            type="textarea"
            :rows="10"
            :disabled="editContentLoading"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showEdit = false">{{ t('取消') }}</NButton>
          <NButton type="primary" :loading="editSaving" @click="onEdit">{{ t('保存') }}</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="showClone" :title="t('克隆模板')" preset="card" style="width: 520px">
        <p v-if="cloneTarget">{{ t('将克隆「{name}」到你名下（副本可改，原件只读）。', { name: cloneTarget.name }) }}</p>
      <NForm style="margin-top: 12px">
          <NFormItem :label="t('克隆者 ID')">
          <NInput v-model:value="cloneForm.cloner_id" :placeholder="t('克隆者标识')" />
        </NFormItem>
          <NFormItem :label="t('副本名称')">
          <NInput v-model:value="cloneForm.name" :placeholder="t('留空则沿用模板名（自动去重）')" />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showClone = false">{{ t('取消') }}</NButton>
          <NButton type="primary" @click="onClone">{{ t('克隆') }}</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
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

.template-table,
:deep(.template-table .n-data-table-wrapper),
:deep(.template-table .n-data-table-base-table),
:deep(.template-table .n-data-table-base-table-body) {
  height: 100%;
  min-height: 0;
}

.tpl-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  width: 100%;
}

.tpl-toolbar__left,
.tpl-toolbar__right {
  flex-wrap: wrap;
}

.tpl-toolbar__right {
  margin-left: auto;
}
.tpl-edit-json :deep(.n-base-textarea__textarea) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}
</style>
