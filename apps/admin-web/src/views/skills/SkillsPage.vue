<template>
  <div class="mg-page mg-page--wide skills-page" @dragover.prevent @drop.prevent="handlePageDrop">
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

    <ResourceListPanel>
      <div class="list-filter-row">
          <n-space align="center" :size="10" class="filter-left">
            <n-input v-model:value="filters.keyword" clearable :placeholder="t('搜索技能名称、描述')" class="keyword-input" />
            <n-select v-model:value="filters.type" clearable :options="typeOptions" :placeholder="t('类型')" style="width: 160px" />
            <n-select v-if="options.length" v-model:value="tagFilters" multiple :max-tag-count="1" clearable filterable :options="options" :placeholder="t('skillTags.filter')" />
          </n-space>
        <n-space :size="10" class="filter-right">
            <n-button v-if="tagCatalog.editable && options.length && !batch" secondary @click="batch = true">{{ t('skillTags.batch') }}</n-button>
            <n-button v-if="tagCatalog.editable" secondary @click="managing = true">{{ t('skillTags.manage') }}</n-button>
            <n-button secondary @click="loadRows">
              <template #icon>
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                  <path d="M3 3v5h5" />
                  <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                  <path d="M16 16h5v5" />
                </svg>
              </template>
              {{ t('刷新') }}
            </n-button>
            <n-button v-if="can('skills','create')" secondary @click="installVisible = true">{{ t('从 ZIP 安装') }}</n-button>
            <n-button v-if="can('skills','create')" type="primary" strong @click="openCreateModal">
              <template #icon>
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M5 12h14" />
                  <path d="M12 5v14" />
                </svg>
              </template>
              {{ t('创建 Skill') }}
            </n-button>
        </n-space>
      </div>

      <SkillTagBatch v-if="batch && tagCatalog.editable" :rows="filteredRows" />
      <div ref="listBody" class="list-body">
        <n-spin class="admin-state-spin" :show="loading">
          <div v-if="filteredRows.length" class="skill-grid">
            <article
              v-for="row in pageRows"
              :key="row.id"
              class="mg-grid-card skill-card"
              :class="{ 'skill-card-disabled': !row.enabled }"
              tabindex="0"
              @keydown.enter.self="batch ? toggle(row.id) : openSkill(row)"
              @click="batch ? toggle(row.id) : openSkill(row)"
            >
              <n-checkbox v-if="batch" :aria-label="row.name" :checked="selected.has(row.id)" @click.stop @update:checked="toggle(row.id)" />
              <div class="card-head">
                <div class="card-tags">
                  <n-tag size="small" :bordered="false" :type="row.type === 'workflow' ? 'warning' : row.type === 'expert_package' ? 'success' : 'info'">
                    {{ typeText(row.type) }}
                  </n-tag>
                  <span class="mg-status" :class="row.enabled ? 'mg-status--success' : 'mg-status--neutral'">
                    {{ row.enabled ? t('已启用') : t('已禁用') }}
                  </span>
                  <span
                    v-if="row.lifecycle?.authoringMode === 'platform'"
                    class="mg-status"
                    :class="row.lifecycle.publicationStatus === 'draft' || row.lifecycle.hasUnpublishedChanges ? 'mg-status--warning' : 'mg-status--success'"
                  >
                    {{ row.lifecycle.publicationStatus === 'draft' ? t('草稿') : row.lifecycle.hasUnpublishedChanges ? t('有未发布修改') : `v${row.lifecycle.publishedVersion}` }}
                  </span>
                  <span
                    v-else-if="row.lifecycle?.authoringMode === 'package' && row.lifecycle.publicationStatus !== 'published'"
                    class="mg-status mg-status--info"
                  >
                    {{ row.lifecycle.publicationStatus === 'package' ? t('已安装') : t(row.lifecycle.publicationStatus || '') }}
                  </span>
                  <n-tag
                    v-if="skillTrustLevels[row.id]"
                    size="small"
                    :bordered="false"
                    :type="trustTagType(skillTrustLevels[row.id])"
                    class="skill-trust-tag"
                    :title="t('资产评级')"
                    @click.stop="goTrustRating(row.id)"
                  >
                    {{ skillTrustLevels[row.id] }}
                  </n-tag>
                  <span
                    class="mg-status skill-trust-tag"
                    :class="skillListedMap[row.id] ? 'mg-status--success' : 'mg-status--neutral'"
                    :title="t('资产上架')"
                  >
                    {{ skillListedMap[row.id] ? t('已上架') : t('未上架') }}
                  </span>
                </div>
                <span class="card-time">{{ formatAdminDateTime(row.updatedAt || row.createdAt, t('刚创建')) }}</span>
              </div>

              <div class="card-title">{{ row.name }}</div>
              <SkillTagControl v-if="!batch && (tagCatalog.editable || index.has(row.id))" :skill="row.id" />
              <div class="card-desc">{{ row.description || t('未填写技能描述') }}</div>

              <div v-if="!batch" class="card-footrow">
                <div class="card-actions">
                  <div v-if="can('skills','edit',row.id)" class="card-switch" @click.stop>
                    <span class="card-switch-label">{{ row.enabled ? t('启用中') : t('已禁用') }}</span>
                    <n-switch
                      size="small"
                      :value="row.enabled"
                      :loading="switchingIds.has(row.id)"
                      @update:value="handleEnabledUpdate(row, $event)"
                    />
                  </div>
                  <n-button class="icon-only-btn" size="small" quaternary circle :title="t('查看成员评价')" @click.stop="openFeedback(row)">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z" />
                    </svg>
                  </n-button>
                  <n-button v-if="can('skills','edit',row.id) && (row.type === 'writing_style' || row.type === 'workflow')" class="icon-only-btn" size="small" quaternary circle :title="t('编辑基础信息')" @click.stop="openEditModal(row)">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M12 20h9" />
                      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
                    </svg>
                  </n-button>
                  <n-button v-if="can('skills','delete',row.id)" class="icon-only-btn delete-btn" size="small" quaternary circle :title="t('删除 Skill')" @click.stop="askDelete(row)">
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
            </article>
          </div>

          <n-empty v-else-if="!loading && rows.length" :description="t('skillTags.none')" />
          <EmptyState v-else-if="!loading" variant="shell" :title="t('暂未创建 Skill')" :description="t('先创建基础字段，然后点击卡片进入配置页。')">
            <template #visual>
              <div class="empty-visual">
                <span>SKILL</span>
                <span>JSON</span>
                <span>CFG</span>
              </div>
            </template>
            <template #actions>
              <n-button v-if="can('skills','create')" @click="installVisible = true">{{ t('从 ZIP 安装') }}</n-button>
              <n-button v-if="can('skills','create')" type="primary" @click="openCreateModal">{{ t('创建 Skill') }}</n-button>
            </template>
          </EmptyState>
        </n-spin>
      </div>
      <n-pagination v-if="filteredRows.length > pageSize" v-model:page="page" :page-size="pageSize" :item-count="filteredRows.length" style="margin: 12px auto 0" />
    </ResourceListPanel>
  </div>

  <n-modal v-model:show="createVisible" preset="card" :title="t('创建 Skill')" style="width: min(640px, calc(100vw - 32px))">
    <n-form ref="createFormRef" :model="createForm" :rules="createRules" label-placement="left" label-width="92">
      <n-form-item :label="t('技能名称')" path="name">
        <n-input v-model:value="createForm.name" maxlength="120" :placeholder="t('请输入技能名称')" />
      </n-form-item>
      <n-form-item :label="t('技能描述')" path="description">
        <n-input v-model:value="createForm.description" type="textarea" :rows="3" :placeholder="t('请输入技能描述')" />
      </n-form-item>
      <n-form-item :label="t('使用场景')" path="scenario">
        <n-input v-model:value="createForm.scenario" type="textarea" :rows="3" :placeholder="t('例如：市场周报写作、销售复盘总结')" />
      </n-form-item>
      <n-form-item :label="t('类型')" path="type">
        <n-radio-group v-model:value="createForm.type">
          <n-space>
            <n-radio value="writing_style">{{ t('写作规范') }}</n-radio>
            <n-radio value="workflow">{{ t('工作流') }}</n-radio>
          </n-space>
        </n-radio-group>
      </n-form-item>
      <n-form-item v-if="tagCatalog.editable" :label="t('skillTags.tag')"><SkillTagControl /></n-form-item>
    </n-form>

    <template #footer>
      <n-space justify="end">
        <n-button @click="createVisible = false">{{ t('取消') }}</n-button>
        <n-button type="primary" :loading="creating" :disabled="busy" @click="submitCreate">{{ t('创建') }}</n-button>
      </n-space>
    </template>
  </n-modal>

  <SkillTagManager v-if="managing" :skills="rows" :types="typeOptions" />
  <SkillZipInstaller ref="zipInstallerRef" v-model:show="installVisible" @installed="loadRows" />

  <n-modal
    v-model:show="detailsVisible"
    preset="card"
    :title="selectedPackage?.name || t('技能')"
    style="width: 620px; max-width: calc(100vw - 32px); max-height: calc(100vh - 48px)"
    content-style="max-height: calc(100vh - 120px); overflow-y: auto"
  >
    <SkillPackageDetails v-if="selectedPackage" :skill="selectedPackage" />
    <SkillVersionHistory v-if="selectedPackage" ref="versionHistoryRef" :skill-id="selectedPackage.id" />
  </n-modal>

  <n-modal v-model:show="feedbackVisible" preset="card" :title="`${feedbackSkill?.name || t('技能')} · ${t('评价')}`" style="width: min(640px, calc(100vw - 32px))">
    <OrganizationSkillFeedback v-if="feedbackVisible && feedbackSkill" :key="feedbackSkill.id" :skill-id="feedbackSkill.id" />
  </n-modal>

  <n-modal v-model:show="editVisible" preset="card" :title="t('编辑 Skill 基础信息')" style="width: min(640px, calc(100vw - 32px))">
    <n-form ref="editFormRef" :model="editForm" :rules="editRules" label-placement="left" label-width="92">
      <n-form-item :label="t('技能名称')" path="name">
        <n-input v-model:value="editForm.name" maxlength="120" :placeholder="t('请输入技能名称')" />
      </n-form-item>
      <n-form-item :label="t('技能描述')" path="description">
        <n-input v-model:value="editForm.description" type="textarea" :rows="3" :placeholder="t('请输入技能描述')" />
      </n-form-item>
      <n-form-item :label="t('使用场景')" path="scenario">
        <n-input v-model:value="editForm.scenario" type="textarea" :rows="3" :placeholder="t('请输入使用场景')" />
      </n-form-item>
      <n-form-item :label="t('类型')">
        <div class="edit-type-value">{{ typeText(editForm.type) }}（{{ t('创建后不可修改') }}）</div>
      </n-form-item>
      <n-form-item v-if="tagCatalog.editable" :label="t('skillTags.tag')"><SkillTagControl /></n-form-item>
    </n-form>

    <template #footer>
      <n-space justify="end">
        <n-button @click="editVisible = false">{{ t('取消') }}</n-button>
        <n-button type="primary" :loading="updating" :disabled="busy" @click="submitEdit">{{ t('保存') }}</n-button>
      </n-space>
    </template>
  </n-modal>

  <n-modal
    v-model:show="deleteConfirmVisible"
    preset="dialog"
    type="warning"
    :title="t('删除 Skill')"
    :positive-text="t('删除')"
    :negative-text="t('取消')"
    :positive-button-props="{ type: 'error', loading: deleting }"
    @positive-click="confirmDelete"
  >
    {{ t('确定删除「{name}」吗？删除后不可恢复。', { name: pendingDeleteRow?.name || t('未命名 Skill') }) }}
  </n-modal>

  <n-modal
    v-model:show="enabledConfirmVisible"
    preset="dialog"
    type="warning"
    :title="pendingEnabledValue ? t('启用 Skill') : t('禁用 Skill')"
    :positive-text="pendingEnabledValue ? t('确认启用') : t('确认禁用')"
    :negative-text="t('取消')"
    :positive-button-props="{ type: pendingEnabledValue ? 'primary' : 'warning', loading: enabledConfirming }"
    @positive-click="confirmEnabledChange"
  >
    {{
      pendingEnabledValue
        ? t('确认启用 Skill「{name}」吗？启用后用户可在可用范围内使用。', { name: pendingEnabledRow?.name || t('未命名 Skill') })
        : t('确认禁用 Skill「{name}」吗？禁用后用户将无法继续使用。', { name: pendingEnabledRow?.name || t('未命名 Skill') })
    }}
  </n-modal>
</template>

<script setup lang="ts">
import { can } from '@/access/session'
import { computed, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { useMessage, type FormInst, type FormRules } from 'naive-ui';
import SkillTagControl from './SkillTagControl.vue'
import SkillTagBatch from './SkillTagBatch.vue'
import SkillTagManager from './SkillTagManager.vue'
import { useSkillTags } from './useSkillTags'
import { t } from '@/composables/i18n';
import { formatAdminDateTime, parseAdminDate } from '@/composables/adminTimezone';
import { useLazyReveal } from '@/composables/useLazyReveal';
import { createSkill, deleteSkill, fetchSkills, setSkillEnabled, updateSkill, type SkillItem, type SkillPayload, type SkillType } from '@/api/skills';
import { type TrustLevel } from '@/api/trustRatings';
import { useAssetCatalog } from '@/composables/useAssetCatalog';
import SkillZipInstaller from './SkillZipInstaller.vue';
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue';
import ResourceListPanel from '@/components/ResourceListPanel.vue';
import SkillPackageDetails from '@/components/skills/SkillPackageDetails.vue';
import SkillVersionHistory from './SkillVersionHistory.vue';
import OrganizationSkillFeedback from './OrganizationSkillFeedback.vue';

const router = useRouter();
const message = useMessage();

// 036 trust-rating + 045 门户上架：技能评级与上架状态取自资产中心共享数据源
// （§4 同一 join），不单独再发评级 / 上架请求；无数据或接口失败时不显示徽标，也不报错。
const catalog = useAssetCatalog();

/** 技能 id → 信任评级。 */
const skillTrustLevels = computed(() => {
  const map: Record<string, TrustLevel> = {};
  catalog.ratings.value.forEach((r) => {
    if (r.asset_type === 'skill') map[r.asset_key] = r.level;
  });
  return map;
});

/** 技能 id → 门户上架状态（与资产中心 / AssetsPage 同源）。 */
const skillListedMap = computed(() => {
  const map: Record<string, boolean> = {};
  catalog.assets.value.forEach((a) => {
    if (a.assetType === 'skill') map[a.assetKey] = a.listed;
  });
  return map;
});

function trustTagType(level: string): 'default' | 'info' | 'warning' | 'success' {
  if (level === 'L4') return 'success';
  if (level === 'L3') return 'warning';
  if (level === 'L2') return 'info';
  return 'default';
}

function goTrustRating(skillId: string) {
  // 045 FR-9：评级徽标跳评级页并定位到该技能行（评级页自动打开变更弹层）。
  router.push({ path: '/assets/ratings', query: { asset: `skill:${skillId}` } });
}

const loading = ref(false);
const creating = ref(false);
const updating = ref(false);
const deleting = ref(false);
const rows = ref<SkillItem[]>([]);
const { catalog: tagCatalog, managing, index, filters: tagFilters, options, loadTags, busy, batch, selected, toggle, begin, finish } = useSkillTags();
const switchingIds = ref<Set<string>>(new Set());
const installVisible = ref(false);
const detailsVisible = ref(false);
const selectedPackage = ref<SkillItem | null>(null);
const feedbackVisible = ref(false);
const feedbackSkill = ref<SkillItem | null>(null);
const zipInstallerRef = ref<{ select: (file?: File) => void } | null>(null);
const versionHistoryRef = ref<{ loadReleases: () => Promise<void> } | null>(null);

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
const enabledConfirmVisible = ref(false);
const enabledConfirming = ref(false);
const pendingEnabledRow = ref<SkillItem | null>(null);
const pendingEnabledValue = ref(false);

const filters = ref({
  keyword: '',
  type: null as SkillType | null,
});

const typeOptions = computed(() => [
  { label: t('写作规范'), value: 'writing_style' },
  { label: t('工作流'), value: 'workflow' },
  { label: t('普通技能'), value: 'ordinary' },
  { label: t('skills.type.expert_package'), value: 'expert_package' },
]);

const createRules: FormRules = {
  name: [
    { required: true, message: t('请输入技能名称'), trigger: ['input', 'blur'] },
    { min: 1, max: 120, message: t('技能名称长度需在 1-120 字符'), trigger: ['input', 'blur'] },
  ],
  type: [{ required: true, message: t('请选择技能类型'), trigger: 'change' }],
};
const editRules: FormRules = {
  name: [
    { required: true, message: t('请输入技能名称'), trigger: ['input', 'blur'] },
    { min: 1, max: 120, message: t('技能名称长度需在 1-120 字符'), trigger: ['input', 'blur'] },
  ],
};

const filteredRows = computed(() => {
  const keyword = filters.value.keyword.trim().toLowerCase();
  return rows.value.filter((row) => {
    const keywordHit = !keyword
      || row.name.toLowerCase().includes(keyword)
      || row.description.toLowerCase().includes(keyword)
      || row.scenario.toLowerCase().includes(keyword);
    const typeHit = !filters.value.type || row.type === filters.value.type;
    return keywordHit && typeHit && (!tagFilters.value.length || index.value.get(row.id)?.some(tag => tagFilters.value.includes(tag.id)));
  });
});
const listBodyRef = ref<HTMLElement | null>(null);
const { visible: visibleRows, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filteredRows, { root: listBodyRef });
watch([() => filters.value.keyword, () => filters.value.type], reset);

const pageSize = 48
const page = ref(1)
const listBody = ref<HTMLElement>()
const pageRows = computed(() => filteredRows.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([filters, tagFilters], () => { page.value = 1 }, { deep: true })
watch(page, () => listBody.value?.scrollTo(0, 0))
watch(filteredRows, items => { page.value = Math.min(page.value, Math.max(1, Math.ceil(items.length / pageSize))) })

const metricCards = computed(() => {
  const total = rows.value.length;
  const writingStyleCount = rows.value.filter((item) => item.type === 'writing_style').length;
  const workflowCount = rows.value.filter((item) => item.type === 'workflow').length;
  const configuredCount = rows.value.filter((item) => Object.keys(item.config || {}).length > 0).length;
  return [
    { key: 'total', icon: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /></svg>', label: t('Skill 总数'), value: total, note: t('当前组织下的全部技能') },
    { key: 'writing', icon: '<svg viewBox="0 0 24 24"><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" /></svg>', label: t('写作规范'), value: writingStyleCount, note: t('类型为写作规范的技能') },
    { key: 'workflow', icon: '<svg viewBox="0 0 24 24"><circle cx="6" cy="19" r="3" /><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15" /><circle cx="18" cy="5" r="3" /></svg>', label: t('工作流'), value: workflowCount, note: t('类型为工作流的技能') },
    { key: 'config', icon: '<svg viewBox="0 0 24 24"><path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5a2 2 0 0 0 2 2h1" /><path d="M16 21h1a2 2 0 0 0 2-2v-5a2 2 0 0 1 2-2 2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1" /></svg>', label: t('已配置 JSON'), value: configuredCount, note: t('config 非空的技能数量') },
  ];
});

function typeText(type: SkillType): string {
  if (type === 'workflow') return t('工作流');
  if (type === 'expert_package') return t('skills.type.expert_package');
  return type === 'ordinary' ? t('普通技能') : t('写作规范');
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
  begin();
  resetCreateForm();
  createVisible.value = true;
}

function openEditModal(row: SkillItem) {
  begin(row.id);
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
  router.push(`/skills/${skillId}/config`);
}

function openSkill(row: SkillItem) {
  if (row.type !== 'ordinary' && row.type !== 'expert_package') return goToConfig(row.id);
  selectedPackage.value = row;
  detailsVisible.value = true;
}

function openFeedback(row: SkillItem) {
  feedbackSkill.value = row;
  feedbackVisible.value = true;
}

function handlePageDrop(event: DragEvent) {
  const file = event.dataTransfer?.files?.[0];
  if (!file?.name.toLowerCase().endsWith('.zip')) return;
  installVisible.value = true;
  zipInstallerRef.value?.select(file);
}

function askDelete(row: SkillItem) {
  pendingDeleteRow.value = row;
  deleteConfirmVisible.value = true;
}

async function loadRows() {
  loading.value = true;
  try {
    const [data] = await Promise.all([fetchSkills(), loadTags()]);
    rows.value = data.sort((a, b) => {
      const timeA = parseAdminDate(a.createdAt || (a as any).created_at)?.getTime() || 0;
      const timeB = parseAdminDate(b.createdAt || (b as any).created_at)?.getTime() || 0;
      if (timeA !== timeB) {
        return timeB - timeA;
      }
      return a.id.localeCompare(b.id);
    });
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('加载 Skill 失败'));
  } finally {
    loading.value = false;
  }
}

async function submitCreate() {
  await createFormRef.value?.validate();
  creating.value = true;
  try {
    const created = await createSkill({ ...createForm.value, enabled: false });
    await finish(created.id);
    message.success(t('Skill 创建成功，默认已禁用'));
    createVisible.value = false;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('Skill 创建失败'));
  } finally {
    creating.value = false;
  }
}

async function submitEdit() {
  await editFormRef.value?.validate();
  if (!editForm.value.id) return;
  updating.value = true;
  try {
    await updateSkill(editForm.value.id, {
      name: editForm.value.name,
      description: editForm.value.description,
      scenario: editForm.value.scenario,
      type: editForm.value.type,
      config: editForm.value.config || {},
      enabled: editForm.value.enabled,
    });
    await finish(editForm.value.id);
    message.success(t('Skill 基础信息已更新'));
    editVisible.value = false;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('Skill 更新失败'));
  } finally {
    updating.value = false;
  }
}

async function confirmDelete() {
  if (!pendingDeleteRow.value) return false;
  deleting.value = true;
  try {
    await deleteSkill(pendingDeleteRow.value.id);
    message.success(t('Skill 已删除'));
    deleteConfirmVisible.value = false;
    pendingDeleteRow.value = null;
    await loadRows();
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('删除失败'));
    return false;
  } finally {
    deleting.value = false;
  }
  return true;
}

async function toggleEnabled(row: SkillItem, enabled: boolean): Promise<boolean> {
  if (row.enabled === enabled || switchingIds.value.has(row.id)) return false;
  const next = new Set(switchingIds.value);
  next.add(row.id);
  switchingIds.value = next;
  try {
    const updated = await setSkillEnabled(row.id, enabled);
    rows.value = rows.value.map((item) => (item.id === row.id ? updated : item));
    message.success(enabled ? t('Skill 已启用') : t('Skill 已禁用'));
    return true;
  } catch (error: any) {
    message.error(error?.response?.data?.detail || t('状态更新失败'));
    return false;
  } finally {
    const current = new Set(switchingIds.value);
    current.delete(row.id);
    switchingIds.value = current;
  }
}

function handleEnabledUpdate(row: SkillItem, value: boolean) {
  if (row.enabled === value || switchingIds.value.has(row.id)) return;
  pendingEnabledRow.value = row;
  pendingEnabledValue.value = value;
  enabledConfirmVisible.value = true;
}

async function confirmEnabledChange() {
  if (!pendingEnabledRow.value) return false;
  enabledConfirming.value = true;
  try {
    const ok = await toggleEnabled(pendingEnabledRow.value, pendingEnabledValue.value);
    if (!ok) return false;
    enabledConfirmVisible.value = false;
    pendingEnabledRow.value = null;
  } catch {
    return false;
  } finally {
    enabledConfirming.value = false;
  }
  return true;
}

onMounted(() => {
  loadRows();
  catalog.load();
});
</script>

<style scoped>
.skills-page {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.metrics-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--mg-density-grid-gap);
}

.list-card {
  width: 100%;
  margin: 0 0 0;
  flex: 1;
  min-height: 0;
}

.list-card :deep(.n-card-content) {
  height: 100%;
  display: flex;
  flex-direction: column;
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

.filter-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 350px;
  min-width: 0;
  max-width: 530px;
}

.keyword-input {
  flex: 1.6;
  min-width: 0;
  max-width: 230px;
  font-size: 13px;
}

.filter-left .n-select {
  flex: 1;
  min-width: 0;
  max-width: 142px;
}

.filter-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.list-filter-row { container-type: inline-size; }

@container (max-width: 1040px) {
  .filter-right .n-button { padding-inline: 9px; font-size: 13px; }
}

.list-filter-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 0 32px 16px;
  margin: 0 -32px 16px;
  border-bottom: 1px solid var(--mg-border);
}

.list-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-gutter: stable;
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
  box-shadow: var(--mg-shadow-raised-hover);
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
  font-weight: 700;
  font-size: 12px;
}



.edit-type-value {
  width: 100%;
  min-height: 34px;
  border: 1px solid var(--mg-border);
  border-radius: 8px;
  background: var(--mg-bg-surface);
  color: var(--mg-text-2);
  display: flex;
  align-items: center;
  padding: 0 12px;
  font-size: 13px;
}

.skill-trust-tag {
  cursor: pointer;
  font-weight: 650;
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

  .list-filter-row {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-left {
    flex: none;
    flex-wrap: wrap;
    max-width: none;
  }

  .keyword-input {
    flex: 0 0 100%;
    max-width: none;
  }
}
</style>
