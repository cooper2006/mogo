<template>
  <div class="mg-page skills-page" @dragover.prevent @drop.prevent="handlePageDrop">
    <div class="metrics-row">
      <n-card v-for="item in metricCards" :key="item.key" class="metric-card" :bordered="false" size="small">
        <div class="metric-main">
          <span class="metric-icon" :class="`metric-icon-${item.key}`" v-html="item.icon"></span>
          <div class="metric-body">
            <div class="metric-label">{{ item.label }}</div>
            <div class="metric-value">{{ item.value }}</div>
          </div>
        </div>
        <div class="metric-note">{{ item.note }}</div>
      </n-card>
    </div>

    <n-card class="list-card shell-card" :bordered="false" size="large">
      <div class="view-tabs">
        <button type="button" :class="{ active: activeView === 'mine' }" @click="activeView = 'mine'; orgPage = 1">{{ t('skills.share.my_skills_tab') }}</button>
        <button type="button" :class="{ active: activeView === 'shared' }" @click="activeView = 'shared'; orgPage = 1"><span>{{ t('skills.share.inbox_tab') }}<template v-if="pendingShareCount > 0"> <span class="pending-badge">{{ pendingShareCount > 99 ? '99+' : pendingShareCount }}</span></template></span></button>
        <button type="button" :class="{ active: activeView === 'org' }" @click="activeView = 'org'; orgPage = 1; loadOrgRows()">{{ t('skills.org_tab') }}</button>
      </div>
      <div v-if="activeView === 'mine'" class="list-filter-row">
        <div class="filter-toolbar">
          <n-space align="center" :size="10" class="filter-left">
            <n-input v-model:value="filters.keyword" clearable :placeholder="t('skills.search_placeholder')" class="keyword-input" />
            <n-select v-model:value="filters.type" clearable :options="typeOptions" :placeholder="t('ui.type')" style="width: 160px" />
          </n-space>
          <n-space :size="10" class="filter-right">
            <n-button secondary @click="loadRows()">
              <template #icon>
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                  <path d="M3 3v5h5" />
                  <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                  <path d="M16 16h5v5" />
                </svg>
              </template>
              {{ t('ui.refresh') }}
            </n-button>
            <n-button secondary @click="installVisible = true">{{ t('skills.install_zip') }}</n-button>
            <n-button type="primary" strong @click="openCreateModal">
              <template #icon>
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M5 12h14" />
                  <path d="M12 5v14" />
                </svg>
              </template>
              {{ t('skills.btn_create') }}
            </n-button>
          </n-space>
        </div>
      </div>

      <div ref="listBodyRef" class="list-body">
        <n-spin v-if="activeView === 'mine'" :show="loading">
          <div v-if="filteredRows.length" class="skill-grid">
            <button
              v-for="row in visibleRows"
              :key="row.id"
              class="mg-grid-card skill-card"
              :class="{ 'skill-card-disabled': !row.enabled }"
              type="button"
              @click="openSkill(row)"
            >
              <div class="card-head">
                <div class="card-tags">
                  <n-tag size="small" :bordered="false" :type="row.type === 'workflow' ? 'warning' : row.type === 'expert_package' ? 'success' : 'info'">
                    {{ typeText(row.type) }}
                  </n-tag>
                  <span class="mg-status" :class="row.enabled ? 'mg-status--success' : 'mg-status--neutral'">
                    {{ row.enabled ? t('skills.enabled') : t('skills.disabled') }}
                  </span>
                  <span v-if="row.lifecycle?.authoringMode === 'platform'" class="mg-status" :class="row.lifecycle.publicationStatus === 'draft' || row.lifecycle.hasUnpublishedChanges ? 'mg-status--warning' : 'mg-status--success'">
                    {{ row.lifecycle.publicationStatus === 'draft' ? t('skills.publish.draft') : row.lifecycle.hasUnpublishedChanges ? t('skills.publish.changed') : `v${row.lifecycle.publishedVersion}` }}
                  </span>
                  <n-tag v-else-if="row.package?.version" size="small" :bordered="false" type="default">v{{ row.package.version }}</n-tag>
                  <n-tag v-if="row.lifecycle?.authoringMode === 'package' && row.locallyModified" size="small" :bordered="false" type="warning">
                    {{ t('skills.package.local_changed') }}
                  </n-tag>
                </div>
                <span class="card-time">{{ formatAppDateTime(row.updatedAt || row.createdAt, t('skills.just_created')) }}</span>
              </div>

              <div class="card-title">{{ row.name }}</div>
              <div class="card-desc">{{ row.description || t('skills.no_desc') }}</div>

              <div class="card-footrow">
                <div class="card-actions">
                  <div class="card-switch" @click.stop>
                    <span class="card-switch-label">{{ row.enabled ? t('skills.enabled') : t('skills.disabled') }}</span>
                    <n-switch
                      size="small"
                      :value="row.enabled"
                      :loading="Boolean(switchingById[row.id])"
                      @update:value="handleEnabledUpdate(row, $event)"
                    />
                  </div>
                  <n-button v-if="row.type === 'writing_style' || row.type === 'workflow'" class="icon-only-btn" size="small" quaternary circle :title="t('skills.edit_info')" @click.stop="openEditModal(row)">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M12 20h9" />
                      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
                    </svg>
                  </n-button>
                  <n-button class="icon-only-btn" size="small" quaternary circle :disabled="row.lifecycle?.authoringMode === 'platform' && !row.lifecycle.publishedVersion" :title="t('skills.share.action')" @click.stop="openShare(row)">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" />
                      <path d="m8.6 10.5 6.8-4M8.6 13.5l6.8 4" />
                    </svg>
                  </n-button>
                  <n-button v-if="row.feedback?.channels?.length" class="feedback-btn" :class="{ 'feedback-btn-unread': row.feedback.unreadCount > 0 }" size="small" quaternary :title="t('skills.feedback.title')" @click.stop="openFeedback(row)">
                    <svg viewBox="0 0 24 24"><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z" /></svg>
                    <span v-if="row.feedback.commentCount" class="feedback-count">{{ row.feedback.commentCount > 99 ? '99+' : row.feedback.commentCount }}</span>
                    <span v-if="row.feedback.unreadCount" class="feedback-unread-dot"></span>
                  </n-button>
                  <n-button class="icon-only-btn delete-btn" size="small" quaternary circle :title="t('skills.delete_skill')" @click.stop="askDelete(row)">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M3 6h18" />
                      <path d="M8 6V4h8v2" />
                      <path d="M6 6l1 14h10l1-14" />
                      <path d="M10 11v6" />
                      <path d="M14 11v6" />
                    </svg>
                  </n-button>
                </div>
              </div>
            </button>
            <div ref="sentinelRef" class="mg-lazy-sentinel">
              <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
            </div>
          </div>

          <div v-else class="empty-shell">
            <div class="empty-visual">
              <span>SKILL</span>
              <span>JSON</span>
              <span>CFG</span>
            </div>
            <div class="empty-title">{{ t('skills.no_skills') }}</div>
            <div class="empty-desc">{{ t('skills.empty_hint') }}</div>
            <n-space justify="center">
              <n-button @click="installVisible = true">{{ t('skills.install_zip') }}</n-button>
              <n-button type="primary" @click="openCreateModal">{{ t('skills.btn_create') }}</n-button>
            </n-space>
          </div>
        </n-spin>
        <SharedWithMePanel
          v-else-if="activeView === 'shared'"
          :active="activeView === 'shared'"
          :scope-key="`${tenantId}:${userId || ''}`"
          @count-change="handlePendingShareCount"
          @installed="handleReceivedInstalled"
        />
        <div v-else-if="activeView === 'org'" class="list-body org-list-body">
          <div class="list-filter-row">
            <div class="filter-toolbar">
              <n-space align="center" :size="10" class="filter-left">
                <n-input v-model:value="orgFilters.keyword" clearable placeholder="搜索名称、描述…" class="keyword-input" />
              </n-space>
              <n-space :size="10" class="filter-right">
                <n-button secondary @click="loadOrgRows()">
                  <template #icon>
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                      <path d="M3 3v5h5" />
                      <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                      <path d="M16 16h5v5" />
                    </svg>
                  </template>
                  {{ t('ui.refresh') }}
                </n-button>
              </n-space>
            </div>
          </div>
          <n-spin :show="orgLoading">
            <div v-if="orgRows.length" class="skill-grid">
              <button v-for="row in orgRows" :key="row.id" class="mg-grid-card skill-card" type="button">
                <div class="card-head">
                  <div class="card-tags">
                    <n-tag size="small" :bordered="false" type="info">{{ row.category || t('common.org_scope_label') }}</n-tag>
                    <n-tag size="small" :bordered="false" type="success">{{ t('common.org_scope_label') }}</n-tag>
                  </div>
                </div>
                <div class="card-title">{{ row.name }}</div>
                <div class="card-desc">{{ row.description || t('skills.no_desc') }}</div>
              </button>
            </div>
            <div v-else-if="!orgLoading" class="empty-shell">
              <div class="empty-visual"><span>{{ t('skills.org_tab') }}</span></div>
              <div class="empty-title">{{ t('skills.org_empty') }}</div>
            </div>
          </n-spin>
        </div>
      </div>
    </n-card>
  </div>

  <n-modal v-model:show="createVisible" preset="card" :title="t('skills.btn_create')" style="width: min(640px, calc(100vw - 32px))">
    <n-form ref="createFormRef" :model="createForm" :rules="createRules" label-placement="left" label-width="92">
      <n-form-item :label="t('app.skill_form.skill_name')" path="name">
        <n-input v-model:value="createForm.name" maxlength="120" :placeholder="t('app.skill_form.skill_name_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('app.skill_form.short_summary')" path="description">
        <n-input v-model:value="createForm.description" type="textarea" :rows="3" :placeholder="t('app.skill_form.short_summary_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('app.skill_form.applicable_scenarios')" path="scenario">
        <n-input v-model:value="createForm.scenario" type="textarea" :rows="3" :placeholder="t('app.skill_form.scenario_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('ui.type')" path="type">
        <n-radio-group v-model:value="createForm.type">
          <n-space>
            <n-radio value="writing_style">{{ t('skills.type.style') }}</n-radio>
            <n-radio value="workflow">{{ t('skills.type.workflow') }}</n-radio>
          </n-space>
        </n-radio-group>
      </n-form-item>
    </n-form>

    <template #footer>
      <n-space justify="end">
        <n-button @click="createVisible = false">{{ t('ui.cancel') }}</n-button>
        <n-button type="primary" :loading="creating" @click="submitCreate">{{ t('ui.create') }}</n-button>
      </n-space>
    </template>
  </n-modal>

  <SkillZipInstaller v-model:show="installVisible" @installed="handleInstalled" />

  <SkillShareDialog v-model:show="shareVisible" :skill="sharingSkill" @shared="loadRows" />
  <n-modal v-model:show="feedbackVisible" preset="card" :title="feedbackSkill?.name || t('skills.feedback.title')" style="width:min(680px, calc(100vw - 32px))">
    <SkillFeedbackDialog v-if="feedbackSkill" :skill="feedbackSkill" @read="handleFeedbackRead" @changed="handleFeedbackRead" />
  </n-modal>
  <SkillShareInstallDialog
    :show="Boolean(incomingShareToken)"
    :token="incomingShareToken"
    :logged-in="Boolean(userId)"
    @close="clearIncomingShare"
    @login="emit('login')"
    @installed="handleInstalled"
  />

  <n-modal
    v-model:show="detailsVisible"
    preset="card"
    class="skill-details-modal"
    :title="selectedPackage?.name || 'Skill'"
    style="width: 620px"
    @after-leave="selectedPackage = null"
  >
    <SkillPackageDetails v-if="selectedPackage" :skill="selectedPackage" />
  </n-modal>

  <n-modal v-model:show="editVisible" preset="card" :title="t('skills.edit_title')" style="width: min(640px, calc(100vw - 32px))">
    <n-form ref="editFormRef" :model="editForm" :rules="editRules" label-placement="left" label-width="92">
      <n-form-item :label="t('app.skill_form.skill_name')" path="name">
        <n-input v-model:value="editForm.name" maxlength="120" :placeholder="t('app.skill_form.skill_name_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('app.skill_form.short_summary')" path="description">
        <n-input v-model:value="editForm.description" type="textarea" :rows="3" :placeholder="t('app.skill_form.short_summary_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('app.skill_form.applicable_scenarios')" path="scenario">
        <n-input v-model:value="editForm.scenario" type="textarea" :rows="3" :placeholder="t('app.skill_form.scenario_placeholder')" />
      </n-form-item>
      <n-form-item :label="t('ui.type')">
        <div class="edit-type-value">{{ typeText(editForm.type) }}{{ t('skills.immutable_after_create') }}</div>
      </n-form-item>
    </n-form>

    <template #footer>
      <n-space justify="end">
        <n-button @click="editVisible = false">{{ t('ui.cancel') }}</n-button>
        <n-button type="primary" :loading="updating" @click="submitEdit">{{ t('ui.save') }}</n-button>
      </n-space>
    </template>
  </n-modal>

  <n-modal
    v-model:show="deleteConfirmVisible"
    preset="dialog"
    type="warning"
    :title="t('skills.delete_skill')"
    :positive-text="t('ui.delete')"
    :negative-text="t('ui.cancel')"
    :positive-button-props="{ type: 'error', loading: deleting }"
    @positive-click="confirmDelete"
  >
    {{ t('skills.delete_confirm_desc', { name: pendingDeleteRow?.name || 'Skill' }) }}
  </n-modal>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import {
  NButton,
  NCard,
  NForm,
  NFormItem,
  NIcon,
  NInput,
  NModal,
  NRadio,
  NRadioGroup,
  NSelect,
  NSpace,
  NSpin,
  NSwitch,
  NTag,
  useMessage,
  type FormInst,
  type FormRules,
} from 'naive-ui';
import { createSkill, deleteSkill, fetchOrgSkills, fetchSkills, setSkillEnabled, updateSkill, type OrgSkillItem, type SkillItem, type SkillPayload, type SkillType } from '../api/skills';
import { t } from '../composables/i18n';
import { formatAppDateTime, parseAppDate } from '../composables/appTimezone';
import { useLazyReveal } from '../composables/useLazyReveal';
import SkillZipInstaller from './skills/SkillZipInstaller.vue';
import SkillPackageDetails from './skills/SkillPackageDetails.vue';
import SkillShareDialog from './skills/SkillShareDialog.vue';
import SkillShareInstallDialog from './skills/SkillShareInstallDialog.vue';
import SharedWithMePanel from './skills/SharedWithMePanel.vue';
import SkillViewTabs from './skills/SkillViewTabs.vue';
import SkillFeedbackDialog from './skills/SkillFeedbackDialog.vue';
import { skillActionErrorMessage } from './skills/skillActionErrors';
import { openSkillZipInstaller } from '../composables/skillZipInstallBridge';

const props = defineProps<{
  userId: string | null
  tenantId: string
  pendingShareCount: number
  pendingFeedbackCount: number
}>();

const emit = defineEmits<{
  configure: [skill: SkillItem]
  login: []
  'share-count-change': [count: number]
}>();

const message = useMessage();

const loading = ref(false);
const creating = ref(false);
const updating = ref(false);
const deleting = ref(false);
const rows = ref<SkillItem[]>([]);
const switchingById = ref<Record<string, boolean>>({});
const installVisible = ref(false);
const detailsVisible = ref(false);
const selectedPackage = ref<SkillItem | null>(null);
const shareVisible = ref(false);
const sharingSkill = ref<SkillItem | null>(null);
const feedbackVisible = ref(false);
const feedbackSkill = ref<SkillItem | null>(null);
const incomingShareToken = ref(
  typeof window === 'undefined' ? '' : new URL(window.location.href).searchParams.get('share') || '',
);
const activeView = ref<'mine' | 'shared' | 'org'>('mine');

// P2 045: 组织资源浏览视图状态（只读，不含操作控件）。
const orgRows = ref<OrgSkillItem[]>([]);
const orgLoading = ref(false);
const orgFilters = ref({ keyword: '', category: '' });
const orgPage = ref(1);
const ORG_PAGE_SIZE = 20;

async function loadOrgRows(silent = false) {
  if (!props.tenantId) return;
  if (!silent) orgLoading.value = true;
  try {
    const result = await fetchOrgSkills(orgFilters.value.keyword, orgFilters.value.category, orgPage.value, ORG_PAGE_SIZE);
    orgRows.value = (result.items || []).sort((a, b) => a.name.localeCompare(b.name));
  } catch (e: any) {
    if (!silent) message.error(e?.response?.data?.detail || t('skills.org_loading_failed'));
    orgRows.value = [];
  } finally {
    if (!silent) orgLoading.value = false;
  }
}

function handlePendingShareCount(count: number) {
  emit('share-count-change', count);
}

const createVisible = ref(false);
const createFormRef = ref<FormInst | null>(null);
const createForm = ref<SkillPayload>({
  name: '',
  description: '',
  scenario: '',
  type: 'writing_style',
  config: {},
  enabled: false,
});
const editVisible = ref(false);
const editFormRef = ref<FormInst | null>(null);
const editForm = ref<{
  id: string;
  name: string;
  description: string;
  scenario: string;
  type: SkillType;
  config: Record<string, any>;
  enabled: boolean;
}>({
  id: '',
  name: '',
  description: '',
  scenario: '',
  type: 'writing_style',
  config: {},
  enabled: true,
});
const deleteConfirmVisible = ref(false);
const pendingDeleteRow = ref<SkillItem | null>(null);

const filters = ref({
  keyword: '',
  type: null as SkillType | null,
});

const typeOptions = computed(() => [
  { label: t('skills.type.style'), value: 'writing_style' },
  { label: t('skills.type.workflow'), value: 'workflow' },
  { label: t('skills.type.ordinary'), value: 'ordinary' },
  { label: t('skills.type.expert_package'), value: 'expert_package' },
]);

const createRules = computed<FormRules>(() => ({
  name: [
    { required: true, message: t('app.skill_form.skill_name_placeholder'), trigger: ['input', 'blur'] },
    { min: 1, max: 120, message: t('skills.name_length'), trigger: ['input', 'blur'] },
  ],
  type: [{ required: true, message: t('skills.select_type'), trigger: 'change' }],
}));

const editRules = computed<FormRules>(() => ({
  name: [
    { required: true, message: t('app.skill_form.skill_name_placeholder'), trigger: ['input', 'blur'] },
    { min: 1, max: 120, message: t('skills.name_length'), trigger: ['input', 'blur'] },
  ],
}));

const filteredRows = computed(() => {
  const keyword = filters.value.keyword.trim().toLowerCase();
  return rows.value.filter((row) => {
    const keywordHit = !keyword
      || row.name.toLowerCase().includes(keyword)
      || row.description.toLowerCase().includes(keyword)
      || row.scenario.toLowerCase().includes(keyword);
    const typeHit = !filters.value.type || row.type === filters.value.type;
    return keywordHit && typeHit;
  });
});
const listBodyRef = ref<HTMLElement | null>(null);
const { visible: visibleRows, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filteredRows, { root: listBodyRef });
watch([() => filters.value.keyword, () => filters.value.type], reset);

const metricCards = computed(() => {
  const total = rows.value.length;
  const writingStyleCount = rows.value.filter((item) => item.type === 'writing_style').length;
  const workflowCount = rows.value.filter((item) => item.type === 'workflow').length;
  const configuredCount = rows.value.filter((item) => Object.keys(item.config || {}).length > 0).length;
  return [
    { key: 'total', icon: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /></svg>', label: t('skills.title'), value: total, note: t('skills.list_title') },
    { key: 'writing', icon: '<svg viewBox="0 0 24 24"><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" /></svg>', label: t('skills.type.style'), value: writingStyleCount, note: t('skills.type.style') },
    { key: 'workflow', icon: '<svg viewBox="0 0 24 24"><circle cx="6" cy="19" r="3" /><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15" /><circle cx="18" cy="5" r="3" /></svg>', label: t('skills.type.workflow'), value: workflowCount, note: t('skills.type.workflow') },
    { key: 'config', icon: '<svg viewBox="0 0 24 24"><path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5a2 2 0 0 0 2 2h1" /><path d="M16 21h1a2 2 0 0 0 2-2v-5a2 2 0 0 1 2-2 2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1" /></svg>', label: t('skills.resource.custom_tools'), value: configuredCount, note: t('skills.resource.custom_tools') },
  ];
});

function typeText(type: SkillType): string {
  if (type === 'workflow') return t('skills.type.workflow');
  if (type === 'expert_package') return t('skills.type.expert_package');
  return type === 'ordinary' ? t('skills.type.ordinary') : t('skills.type.style');
}

function resetCreateForm() {
  createForm.value = {
    name: '',
    description: '',
    scenario: '',
    type: 'writing_style',
    config: {},
    enabled: false,
  };
}

function openCreateModal() {
  resetCreateForm();
  createVisible.value = true;
}

function openEditModal(row: SkillItem) {
  editForm.value = {
    id: row.id,
    name: row.name,
    description: row.description,
    scenario: row.scenario,
    type: row.type,
    config: row.config || {},
    enabled: row.enabled !== false,
  };
  editVisible.value = true;
}

function goToConfig(skillId: string) {
  const row = rows.value.find((item) => item.id === skillId);
  if (row) emit('configure', row);
}

function openSkill(row: SkillItem) {
  if (row.type !== 'ordinary' && row.type !== 'expert_package') return goToConfig(row.id);
  selectedPackage.value = row;
  detailsVisible.value = true;
}

function openShare(row: SkillItem) {
  sharingSkill.value = row;
  shareVisible.value = true;
}
function openFeedback(row: SkillItem) { feedbackSkill.value = row; feedbackVisible.value = true; }
async function handleFeedbackRead() {
  emit('share-count-change', props.pendingShareCount)
  await loadRows()
  if (feedbackSkill.value) feedbackSkill.value = rows.value.find(row => row.id === feedbackSkill.value?.id) || feedbackSkill.value
}

function clearIncomingShare() {
  incomingShareToken.value = '';
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  url.searchParams.delete('share');
  window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
}

async function handleInstalled() {
  await loadRows();
}

async function handleReceivedInstalled() {
  await loadRows();
}

function handlePageDrop(event: DragEvent) {
  const file = event.dataTransfer?.files?.[0];
  if (file?.name.toLowerCase().endsWith('.zip')) openSkillZipInstaller(file);
}

function askDelete(row: SkillItem) {
  pendingDeleteRow.value = row;
  deleteConfirmVisible.value = true;
}

async function loadRows(options: { silent?: boolean } = {}) {
  if (!props.userId) {
    rows.value = [];
    return;
  }
  if (!options.silent) loading.value = true;
  try {
    const data = await fetchSkills(props.userId, props.tenantId);
    rows.value = data.sort((a, b) => {
      const timeA = parseAppDate(a.createdAt || (a as any).created_at)?.getTime() || 0;
      const timeB = parseAppDate(b.createdAt || (b as any).created_at)?.getTime() || 0;
      if (timeA !== timeB) {
        return timeB - timeA;
      }
      return a.id.localeCompare(b.id);
    });
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('skills.msg_loading_failed'));
  } finally {
    if (!options.silent) loading.value = false;
    switchingById.value = {};
  }
}

async function submitCreate() {
  await createFormRef.value?.validate();
  if (!props.userId) {
    message.warning(t('skills.msg_login_first'));
    return;
  }
  creating.value = true;
  try {
    await createSkill(props.userId, props.tenantId, createForm.value);
    message.success(t('skills.msg_create_disabled_success'));
    createVisible.value = false;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('skills.msg_create_failed'));
  } finally {
    creating.value = false;
  }
}

async function submitEdit() {
  await editFormRef.value?.validate();
  if (!editForm.value.id || !props.userId) return;
  updating.value = true;
  try {
    await updateSkill(editForm.value.id, props.userId, props.tenantId, {
      name: editForm.value.name,
      description: editForm.value.description,
      scenario: editForm.value.scenario,
      type: editForm.value.type,
      config: editForm.value.config || {},
      enabled: editForm.value.enabled,
    });
    message.success(t('skills.msg_update_success'));
    editVisible.value = false;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('skills.msg_update_failed'));
  } finally {
    updating.value = false;
  }
}

async function confirmDelete() {
  if (!pendingDeleteRow.value || !props.userId) return false;
  deleting.value = true;
  try {
    await deleteSkill(pendingDeleteRow.value.id, props.userId, props.tenantId);
    message.success(t('skills.msg_delete_success'));
    deleteConfirmVisible.value = false;
    pendingDeleteRow.value = null;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('skills.msg_delete_failed'));
    return false;
  } finally {
    deleting.value = false;
  }
  return true;
}

async function toggleEnabled(row: SkillItem, enabled: boolean) {
  if (row.enabled === enabled || switchingById.value[row.id] || !props.userId) return;
  if (enabled && row.lifecycle?.publicationStatus === 'draft' && !row.lifecycle.publishedVersion) {
    message.warning(t('skills.error.skill_publish_required'));
    return;
  }
  switchingById.value = { ...switchingById.value, [row.id]: true };
  try {
    const updated = await setSkillEnabled(row.id, props.userId, props.tenantId, enabled);
    rows.value = rows.value.map((item) => (item.id === row.id ? updated : item));
    message.success(enabled ? t('skills.msg_enabled_success') : t('skills.msg_disabled_success'));
  } catch (error: any) {
    message.error(skillActionErrorMessage(
      error,
      enabled ? 'skills.msg_enable_failed' : 'skills.msg_disable_failed',
    ));
  } finally {
    const pending = { ...switchingById.value };
    delete pending[row.id];
    switchingById.value = pending;
  }
}

function handleEnabledUpdate(row: SkillItem, value: boolean) {
  void toggleEnabled(row, value);
}

onMounted(loadRows);
watch(() => [props.userId, props.tenantId], () => {
  void loadRows();
});
watch(() => props.pendingFeedbackCount, (next, previous) => {
  if (next === previous) return;
  void loadRows({ silent: true });
});
// P2: 组织资源视图切换时加载数据
watch(activeView, (newVal) => {
  if (newVal === 'org' && orgRows.value.length === 0) {
    void loadOrgRows();
  }
});
</script>

<style scoped>
.skills-page {
  height: 100%;
  min-height: 0;
}

:global(.skill-details-modal),
:global(.skill-details-modal *) {
  -webkit-app-region: no-drag;
}

.metrics-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--mg-density-grid-gap);
}

.list-card {
  width: 100%;
  margin: 0;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.list-card :deep(.n-card__content) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.metric-card {
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-md);
  background: var(--mg-bg-surface);
  box-shadow: var(--mg-shadow-xs);
}

.metric-main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.metric-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.metric-icon {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 13px;
  font-weight: 700;
}

.metric-icon :deep(svg) {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.metric-icon-total {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
}

.metric-icon-writing {
  color: var(--mg-success-text);
  background: var(--mg-success-bg);
}

.metric-icon-workflow {
  color: var(--mg-warning-text);
  background: var(--mg-warning-bg);
}

.metric-icon-config {
  color: var(--mg-accent-violet-text);
  background: var(--mg-accent-violet-bg);
}

.metric-label {
  color: var(--mg-text-2);
  font-size: 12px;
  line-height: 1.3;
}

.metric-value {
  color: var(--mg-text-1);
  font-size: 24px;
  font-weight: 600;
  line-height: 1.1;
}

.metric-note {
  margin-top: 6px;
  color: var(--mg-text-2);
  font-size: 12px;
}

.filter-toolbar {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.filter-left {
  flex-wrap: wrap;
}

.keyword-input {
  width: 360px;
}

.filter-right {
  flex-wrap: wrap;
  margin-left: auto;
}

.list-filter-row {
  padding: 0 44px 12px;
  margin: 0 -44px 12px;
  border-bottom: 1px solid var(--mg-divider);
}

.list-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.skill-grid {
  display: grid;
  padding-top: 2px;
  grid-template-columns: repeat(auto-fill, minmax(var(--mg-density-card-min-width), 1fr));
  gap: var(--mg-density-grid-gap);
}

.skill-card {
  min-height: var(--mg-density-card-min-height);
  padding: var(--mg-density-card-padding);
  display: flex;
  flex-direction: column;
  gap: var(--mg-density-card-gap);
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s ease;
}

.skill-card:hover {
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-lg);
  transform: translateY(-2px);
}

.card-head,
.card-footrow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.card-tags {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.card-time {
  color: var(--mg-text-3);
  font-size: 12px;
}

.card-title {
  color: var(--mg-text-1);
  font-size: 16px;
  font-weight: 800;
}

.card-desc {
  color: var(--mg-text-2);
  font-size: 13px;
  line-height: 1.55;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
}

.card-footrow {
  margin-top: auto;
  display: flex;
  justify-content: flex-end;
}

.card-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}

.card-switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--mg-brand-soft);
  border: 1px solid var(--mg-border);
}

.card-switch-label {
  color: var(--mg-text-2);
  font-size: 12px;
  line-height: 1;
}

.icon-only-btn :deep(svg) {
  width: 15px;
  height: 15px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.feedback-btn {
  position: relative;
  min-width: 30px;
  padding: 0 7px;
  border-radius: 999px;
  color: var(--mg-text-2);
}

.feedback-btn :deep(svg) {
  width: 15px;
  height: 15px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.feedback-btn-unread {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
}

.feedback-count { margin-left: 4px; font-size: 11px; font-weight: 700; }
.feedback-unread-dot { position: absolute; top: 2px; right: 2px; width: 6px; height: 6px; border: 1px solid #fff; border-radius: 50%; background: var(--mg-danger-text); }

.delete-btn:hover {
  color: var(--mg-danger-text);
}

.skill-card-disabled {
  background: var(--mg-gradient-page);
  border-color: var(--mg-border-subtle);
}

.skill-card-disabled .card-title,
.skill-card-disabled .card-desc,
.skill-card-disabled .card-time {
  opacity: 0.72;
}

.empty-shell {
  min-height: 320px;
  border: 1px dashed var(--mg-border);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  text-align: center;
  background: var(--mg-gradient-empty);
}

.empty-visual {
  display: flex;
  gap: 8px;
}

.empty-visual span {
  width: 54px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--mg-border);
  background: var(--mg-bg-surface);
  color: var(--mg-brand);
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 700;
  box-shadow: var(--mg-shadow-raised);
}

.empty-visual span:nth-child(2) {
  transform: translateY(-4px);
  border-color: var(--mg-border);
  color: var(--mg-accent-violet-text);
}

.empty-title {
  color: var(--mg-text-1);
  font-size: 15px;
  font-weight: 700;
}

.empty-desc {
  color: var(--mg-text-3);
  font-size: 13px;
  margin-bottom: 4px;
}

.edit-type-value {
  color: var(--mg-text-3);
  font-size: 13px;
}

@media (max-width: 1200px) {
  .metrics-row,
  .skill-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .metrics-row,
  .skill-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .filter-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .keyword-input {
    width: 100%;
  }
}

/* P2: 组织资源视图样式 */
.view-tabs {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--mg-border);
}
.view-tabs button {
  position: relative;
  padding: 8px 14px;
  border: 0;
  border-radius: 8px;
  color: var(--mg-text-2);
  background: transparent;
  font-size: 14px;
  font-weight: 650;
  cursor: pointer;
}
.view-tabs button:hover {
  color: var(--mg-text-1);
  background: var(--mg-bg-subtle);
}
.view-tabs button.active {
  color: var(--mg-brand);
  background: var(--mg-brand-soft);
}
.org-list-body {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.pending-badge {
  min-width: 18px;
  height: 18px;
  margin-left: 5px;
  padding: 0 5px;
  display: inline-grid;
  place-items: center;
  border-radius: 9px;
  color: #fff;
  background: var(--mg-danger-text);
  font-size: 10px;
  line-height: 1;
}
</style>
