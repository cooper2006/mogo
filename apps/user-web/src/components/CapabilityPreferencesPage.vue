<template>
  <div class="capability-preferences mg-page">
    <header class="cp-head">
      <div>
        <h2 class="cp-title">{{ L.title }}</h2>
        <p class="cp-sub">{{ L.subtitle }}</p>
      </div>
      <div class="cp-head-actions">
        <n-tag v-if="runtimeMode" size="small" :type="runtimeMode === 'on_demand' ? 'success' : 'default'">
          {{ runtimeLabel }}
        </n-tag>
        <n-button size="small" :loading="loading" @click="reload">{{ L.reload }}</n-button>
        <n-button size="small" type="primary" :loading="saving" :disabled="!dirty" @click="save">
          {{ L.save }}
        </n-button>
      </div>
    </header>

    <!-- 三层写入语义：本次 / 本会话 / 我的默认（FR-026，文案必须区分，入口不混用） -->
    <section class="cp-card cp-layers">
      <div class="cp-layer">
        <span class="cp-layer-tag">{{ L.layer1Tag }}</span>
        <p>{{ L.layer1Text }}</p>
      </div>
      <div class="cp-layer">
        <span class="cp-layer-tag">{{ L.layer2Tag }}</span>
        <p>{{ L.layer2Text }}</p>
      </div>
      <div class="cp-layer cp-layer--current">
        <span class="cp-layer-tag">{{ L.layer3Tag }}</span>
        <p>{{ L.layer3Text }}</p>
      </div>
    </section>

    <!-- 本会话层动作：只有从会话内打开时才出现（不与偏好写入共用按钮） -->
    <section v-if="sessionId" class="cp-card">
      <div class="cp-card-head">
        <h3>{{ L.sessionTitle }}</h3>
        <n-tag size="small" :type="sessionExists ? 'info' : 'default'">
          {{ sessionExists ? L.sessionExists : L.sessionMissing }}
        </n-tag>
      </div>
      <p class="cp-hint">{{ sessionHint }}</p>
      <div class="cp-inline-actions">
        <n-button size="small" :loading="sessionBusy" @click="applyPreferencesToSession">
          {{ L.sessionApplyDefaults }}
        </n-button>
        <n-button size="small" :disabled="!canRollback" :loading="sessionBusy" @click="rollbackSession">
          {{ L.sessionRollback }}
        </n-button>
        <n-button size="small" type="primary" :disabled="!sessionExists" :loading="sessionBusy" @click="promoteSession">
          {{ L.sessionPromote }}
        </n-button>
      </div>
    </section>

    <n-spin :show="loading" class="cp-spin">
      <!-- 1. 默认模型 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.modelTitle }}</h3>
          <n-tag v-if="invalid.models?.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.modelHint }}</p>
        <n-select
          v-model:value="draft.model.modelInstanceId"
          size="small"
          clearable
          :options="modelOptions"
          :placeholder="L.followTenant"
        />
        <p v-if="staleModel" class="cp-stale">{{ L.staleText }}</p>
      </section>

      <!-- 2. 默认数字员工 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.employeeTitle }}</h3>
          <n-tag v-if="invalid.employees?.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.employeeHint }}</p>
        <n-select
          v-model:value="draft.employee.employeeId"
          size="small"
          clearable
          :options="employeeOptions"
          :placeholder="L.followTenant"
        />
        <p v-if="staleEmployee" class="cp-stale">{{ L.staleText }}</p>
      </section>

      <!-- 3. 知识库与问答模式 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.knowledgeTitle }}</h3>
          <n-tag v-if="invalidKnowledge.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.knowledgeHint }}</p>
        <n-checkbox-group v-model:value="draft.knowledge.baseIds">
          <div class="cp-options">
            <label v-for="item in knowledgeOptions" :key="item.value" class="cp-option">
              <n-checkbox :value="item.value" />
              <span>{{ item.label }}</span>
              <n-tag v-if="item.stale" size="tiny" type="warning">{{ L.staleTag }}</n-tag>
            </label>
          </div>
        </n-checkbox-group>
        <div class="cp-field-row">
          <span class="cp-field-label">{{ L.qaTitle }}</span>
          <n-select
            v-model:value="qaSelectValue"
            size="small"
            class="cp-select"
            :options="qaOptions"
          />
        </div>
      </section>

      <!-- 4. 技能 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.skillTitle }}</h3>
          <n-tag v-if="invalid.skills?.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.skillHint }}</p>
        <n-checkbox-group v-model:value="draft.skills.enabled">
          <div class="cp-options">
            <label v-for="item in skillOptions" :key="item.value" class="cp-option">
              <n-checkbox :value="item.value" />
              <span>{{ item.label }}</span>
              <n-tag v-if="item.stale" size="tiny" type="warning">{{ L.staleTag }}</n-tag>
            </label>
          </div>
        </n-checkbox-group>
        <p v-if="!skillOptions.length" class="cp-empty">{{ L.nothing }}</p>
      </section>

      <!-- 5. 插件加载模式（接入 065 按需模式） -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.pluginTitle }}</h3>
          <n-tag v-if="invalid.plugins.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.pluginHint }}</p>
        <n-alert v-if="runtimeMode !== 'on_demand'" type="info" :bordered="false" class="cp-alert">
          {{ L.pluginModeOff }}
        </n-alert>
        <div v-for="item in pluginOptions" :key="item.value" class="cp-plugin-row">
          <span class="cp-plugin-name">{{ item.label }}</span>
          <n-tag v-if="item.stale" size="tiny" type="warning">{{ L.staleTag }}</n-tag>
          <n-select
            v-model:value="draft.plugins.modes[item.value]"
            size="small"
            class="cp-select"
            clearable
            :disabled="runtimeMode !== 'on_demand'"
            :options="modeOptions"
            :placeholder="L.pluginNotSelected"
          />
        </div>
        <p v-if="!pluginOptions.length" class="cp-empty">{{ L.nothing }}</p>
      </section>

      <!-- 6. 记忆范围 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.memoryTitle }}</h3>
          <n-tag v-if="invalid.memoryScopes.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.memoryHint }}</p>
        <n-checkbox-group v-model:value="draft.memory.scopes">
          <div class="cp-options">
            <label v-for="item in memoryOptions" :key="item.value" class="cp-option">
              <n-checkbox :value="item.value" :disabled="item.disabled" />
              <span>{{ item.label }}</span>
              <n-tag v-if="item.stale" size="tiny" type="warning">{{ L.staleTag }}</n-tag>
              <span v-else-if="item.disabled" class="cp-note">{{ L.memoryNeedsIdentity }}</span>
            </label>
          </div>
        </n-checkbox-group>
        <div class="cp-field-row">
          <span class="cp-field-label">{{ L.autoSedimentTitle }}</span>
          <n-switch v-model:value="draft.memory.autoSediment" size="small" />
        </div>
      </section>

      <!-- 7. 工具减法 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.toolTitle }}</h3>
        </div>
        <p class="cp-hint">{{ L.toolHint }}</p>
        <n-checkbox-group v-model:value="draft.tools.disabled">
          <div class="cp-options">
            <label v-for="item in toolOptions" :key="item.value" class="cp-option">
              <n-checkbox :value="item.value" />
              <span>{{ item.label }}</span>
            </label>
          </div>
        </n-checkbox-group>
        <p v-if="!toolOptions.length" class="cp-empty">{{ L.nothing }}</p>
      </section>

      <!-- 8. 本体可见范围 -->
      <section class="cp-card">
        <div class="cp-card-head">
          <h3>{{ L.ontologyTitle }}</h3>
          <n-tag v-if="invalid.ontologies.length" size="small" type="warning">{{ L.invalidTag }}</n-tag>
        </div>
        <p class="cp-hint">{{ L.ontologyHint }}</p>
        <n-radio-group v-model:value="draft.ontology.scope" size="small" class="cp-radio">
          <n-radio value="all">{{ L.ontologyAll }}</n-radio>
          <n-radio value="selected">{{ L.ontologySelected }}</n-radio>
        </n-radio-group>
        <n-checkbox-group v-if="draft.ontology.scope === 'selected'" v-model:value="draft.ontology.ids">
          <div class="cp-options">
            <label v-for="item in ontologyOptions" :key="item.value" class="cp-option">
              <n-checkbox :value="item.value" />
              <span>{{ item.label }}</span>
              <n-tag v-if="item.stale" size="tiny" type="warning">{{ L.staleTag }}</n-tag>
            </label>
          </div>
        </n-checkbox-group>
        <p v-if="draft.ontology.scope === 'selected' && !ontologyOptions.length" class="cp-empty">
          {{ L.ontologyNothing }}
        </p>
      </section>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
// 066 — 我的默认（能力偏好设置页）。对应 specs/066-session-capability-preferences：
//   FR-004（返回能力目录 + 失效标记）、FR-026（三层文案）、FR-027（八段）、FR-028（失效不报错）。
// 页面只写“我的默认”这一层；本会话层动作单独成块，入口不与偏好写入混用。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// Naive UI 在本仓库不做全局注册：模板用到的组件必须在此显式导入，
// 否则 <n-button>/<n-tag> 等会被当作未知元素渲染成裸文本（表现为“样式没加载”）。
import {
  NAlert,
  NButton,
  NCheckbox,
  NCheckboxGroup,
  NRadio,
  NRadioGroup,
  NSelect,
  NSpin,
  NSwitch,
  NTag,
  useMessage,
} from 'naive-ui'
import { getLocale } from '../composables/i18n'
import {
  applyPreferencesToSessionBaseline,
  fetchCapabilityPreferences,
  fetchSessionCapabilityBaseline,
  normalizeCapabilityPreferences,
  promoteSessionBaselineToPreferences,
  rollbackSessionCapabilityBaseline,
  saveCapabilityPreferences,
  type CapabilityInvalidMarkers,
  type CapabilityPreferences,
} from '../api/capabilityPreferences'
import { listDshPlugins } from '../api/dshPlugins'
import { fetchChatModels } from '../api/models'
import { fetchPortalEmployees } from '../api/employees'
import { fetchMyOntologyGrants } from '../api/ontologyGrants'
import { fetchPersonalKnowledge } from '../api/personalKnowledge'
import { fetchSelectableSkills } from '../api/skills'
import { fetchTools } from '../api/tools'

const props = withDefaults(
  defineProps<{ userId?: string; tenantId?: string; sessionId?: string }>(),
  { userId: '', tenantId: 'default', sessionId: '' },
)

const message = useMessage()
const isZh = computed(() => getLocale() === 'zh')
const text = (zh: string, en: string) => (isZh.value ? zh : en)

const L = computed(() => ({
  title: text('偏好设置', 'Preferences'),
  subtitle: text(
    '设置你的默认能力：新建会话时自动继承，已建会话不会被回溯修改。',
    'Your default capabilities apply to new sessions only; existing sessions are never rewritten.',
  ),
  reload: text('刷新', 'Reload'),
  save: text('保存为我的默认', 'Save as my default'),
  layer1Tag: text('本次', 'This turn'),
  layer1Text: text(
    '只在当前这一轮生效，下一轮恢复会话配置，也不写入任何默认值。',
    'Applies to the current turn only; the next turn falls back to the session settings.',
  ),
  layer2Tag: text('本会话', 'This session'),
  layer2Text: text(
    '钉住本次会话的后续轮次，不改变“我的默认”。',
    'Pins the rest of this session without touching your defaults.',
  ),
  layer3Tag: text('我的默认（本页）', 'My defaults (this page)'),
  layer3Text: text(
    '保存后只对之后新建的会话生效。',
    'Saving here affects sessions created afterwards only.',
  ),
  sessionTitle: text('本会话', 'This session'),
  sessionExists: text('已有会话基线', 'Session baseline exists'),
  sessionMissing: text('尚未物化', 'Not materialized yet'),
  sessionApplyDefaults: text('用我的默认覆盖本会话', 'Apply my defaults here'),
  sessionRollback: text('撤回上一次本会话修改', 'Undo last change'),
  sessionPromote: text('把本会话设为我的默认', 'Make this session my default'),
  modelTitle: text('默认模型', 'Default model'),
  modelHint: text('不选则跟随租户默认模型。', 'Leave empty to follow the tenant default.'),
  employeeTitle: text('默认数字员工', 'Default employee'),
  employeeHint: text(
    '新建会话时若未指定，则使用该员工；请求里显式指定的员工优先。',
    'Used when a new session does not name an employee; an explicit choice in the request wins.',
  ),
  knowledgeTitle: text('知识库与问答模式', 'Knowledge bases and Q&A'),
  knowledgeHint: text(
    '仅在轮级与员工都未指定知识库时兜底，不会覆盖你在对话里的显式收窄。',
    'Only used when neither the turn nor the employee names knowledge bases.',
  ),
  qaTitle: text('问答模式', 'Q&A mode'),
  skillTitle: text('常用技能', 'Preferred skills'),
  skillHint: text('新建会话时默认启用这些技能。', 'Enabled by default in new sessions.'),
  pluginTitle: text('插件加载方式', 'Plugin loading'),
  pluginHint: text(
    '常驻：每次对话都加载；按需：仅在用到时加载（需平台开启按需模式）。',
    'Eager: loaded every turn; On demand: loaded only when needed (requires on-demand mode).',
  ),
  pluginModeOff: text(
    '平台未开启按需加载，这里的插件加载方式当前不生效。',
    'On-demand loading is off for this platform, so these plugin modes do not take effect now.',
  ),
  pluginNotSelected: text('不常驻', 'Not resident'),
  memoryTitle: text('记忆范围', 'Memory scope'),
  memoryHint: text(
    '决定会话可读写的记忆范围；选不到的项表示当前身份不支持。',
    'Which memory scopes sessions may use; unavailable scopes depend on your identity.',
  ),
  memoryNeedsIdentity: text('需要项目/部门身份', 'Needs project/department identity'),
  autoSedimentTitle: text('自动沉淀记忆', 'Auto-save memories'),
  toolTitle: text('工具', 'Tools'),
  toolHint: text(
    '勾选表示在该会话中禁用（只做减法，不能新增工具）。',
    'Checked tools are disabled in your sessions (subtraction only).',
  ),
  ontologyTitle: text('本体可见范围', 'Ontology scope'),
  ontologyHint: text(
    '“全部可见”使用当前授权；选子集时按“你选的范围 ∩ 当前可见”生效，授权撤销后自动失效。',
    'All visible uses current grants; a subset is intersected with current grants and stops applying if revoked.',
  ),
  ontologyAll: text('全部可见', 'All visible'),
  ontologySelected: text('仅选定子集', 'Selected subset only'),
  ontologyNothing: text('当前没有可见本体。', 'No visible ontology right now.'),
  followTenant: text('跟随默认', 'Follow default'),
  invalidTag: text('含已失效项', 'Contains unavailable items'),
  staleTag: text('已失效', 'Unavailable'),
  staleText: text(
    '该项已不可用，当前不生效；记录会保留，能力恢复后自动重新生效。',
    'Unavailable right now and not applied; the record is kept and applies again once restored.',
  ),
  nothing: text('暂无可选项。', 'Nothing to choose from.'),
}))

const loading = ref(false)
const saving = ref(false)
const sessionBusy = ref(false)
const version = ref(0)
const runtimeMode = ref('')
const invalid = reactive<CapabilityInvalidMarkers>({ plugins: [], ontologies: [], memoryScopes: [] })
const stored = ref<CapabilityPreferences>(normalizeCapabilityPreferences(null))
const draft = reactive<CapabilityPreferences>(normalizeCapabilityPreferences(null))

const modelOptions = ref<Array<{ label: string; value: string }>>([])
const employeeOptions = ref<Array<{ label: string; value: string }>>([])
const knowledgeOptions = ref<Array<{ label: string; value: string; stale: boolean }>>([])
const skillOptions = ref<Array<{ label: string; value: string; stale: boolean }>>([])
const pluginOptions = ref<Array<{ label: string; value: string; stale: boolean }>>([])
const toolOptions = ref<Array<{ label: string; value: string }>>([])
const ontologyOptions = ref<Array<{ label: string; value: string; stale: boolean }>>([])

const sessionExists = ref(false)
const canRollback = ref(false)
const sessionSourceVersion = ref(0)
const sessionPreferenceUpdated = ref(false)

const runtimeLabel = computed(() =>
  runtimeMode.value === 'on_demand'
    ? text('按需模式已开启', 'On-demand mode on')
    : text('按需模式未开启', 'On-demand mode off'),
)
const memoryOptions = computed(() => {
  const all = ['personal', 'project', 'department']
  return all.map((value) => ({
    value,
    label:
      value === 'personal'
        ? text('个人记忆', 'Personal memory')
        : value === 'project'
          ? text('项目记忆', 'Project memory')
          : text('部门记忆', 'Department memory'),
    // project/department 需要身份，后端会 422；这里直接置灰，避免提交必败的选项。
    disabled: value !== 'personal' && !(props.userId && props.tenantId && props.tenantId !== 'default'),
    stale: invalid.memoryScopes.includes(value),
  }))
})
const modeOptions = computed(() => [
  { label: text('常驻', 'Eager'), value: 'eager' },
  { label: text('按需', 'On demand'), value: 'deferred' },
])
const qaOptions = computed(() => [
  { label: text('跟随会话', 'Follow session'), value: 'inherit' },
  { label: text('开启', 'On'), value: 'on' },
  { label: text('关闭', 'Off'), value: 'off' },
])
// Naive UI 的 NSelect 值只接受 string/number：knowledge.qaEnabled 的
// boolean|null 三态用字符串代理读写（否则 TS2322 且运行时选中项匹配不上）。
const qaSelectValue = computed<string>({
  get: () => (draft.knowledge.qaEnabled === null ? 'inherit' : draft.knowledge.qaEnabled ? 'on' : 'off'),
  set: (value) => {
    draft.knowledge.qaEnabled = value === 'inherit' ? null : value === 'on'
  },
})
const staleModel = computed(
  () => Boolean(draft.model.modelInstanceId) && !modelOptions.value.some((o) => o.value === draft.model.modelInstanceId),
)
const staleEmployee = computed(
  () => Boolean(draft.employee.employeeId) && !employeeOptions.value.some((o) => o.value === draft.employee.employeeId),
)
const invalidKnowledge = computed(() =>
  draft.knowledge.baseIds.filter((id) => !knowledgeOptions.value.some((o) => o.value === id)),
)
const sessionHint = computed(() =>
  sessionPreferenceUpdated.value
    ? text(
        '你的默认已更新，本会话仍使用旧快照；需要时可“用我的默认覆盖本会话”。',
        'Your defaults changed; this session still uses its old snapshot.',
      )
    : text(
        `会话基线来源版本 v${sessionSourceVersion.value}。`,
        `Session baseline source version v${sessionSourceVersion.value}.`,
      ),
)
const dirty = computed(() => JSON.stringify(draft) !== JSON.stringify(stored.value))

function applySnapshot(preferences: CapabilityPreferences) {
  const normalized = normalizeCapabilityPreferences(preferences)
  stored.value = JSON.parse(JSON.stringify(normalized)) as CapabilityPreferences
  Object.assign(draft, JSON.parse(JSON.stringify(normalized)) as CapabilityPreferences)
}

function errorText(error: any): string {
  const detail = error?.response?.data?.detail
  const code = typeof detail === 'string' ? detail : detail?.code || ''
  const map: Record<string, [string, string]> = {
    tool_enable_forbidden: ['工具只能做减法，不能新增启用项。', 'Tools can only be disabled, never enabled.'],
    plugin_unavailable: ['该插件当前不可用。', 'That plugin is unavailable.'],
    plugin_mode_requires_on_demand: ['按需模式未开启，不能设置插件加载方式。', 'On-demand mode is off.'],
    ontology_not_visible: ['选定的本体不在你的可见范围内。', 'Selected ontology is not visible to you.'],
    memory_scope_forbidden: ['当前身份不支持该记忆范围。', 'Your identity does not support that memory scope.'],
    preference_version_conflict: ['偏好已被其他窗口修改，请刷新后重试。', 'Preferences changed elsewhere; reload and retry.'],
  }
  const hit = map[code]
  if (hit) return isZh.value ? hit[0] : hit[1]
  return error?.message || text('操作失败', 'Something went wrong')
}

async function loadCatalogs() {
  const tasks: Array<Promise<void>> = [
    fetchChatModels(props.tenantId)
      .then((items) => {
        modelOptions.value = items.map((item) => ({ label: item.displayName || item.modelName, value: item.id }))
      })
      .catch(() => undefined),
    fetchPortalEmployees()
      .then((page) => {
        employeeOptions.value = (page.items || [])
          .filter((item) => item.available)
          .map((item) => ({ label: item.name, value: item.id }))
      })
      .catch(() => undefined),
    fetchPersonalKnowledge('mine', 'all', '', 1, 50)
      .then((page) => {
        knowledgeOptions.value = (page.items || []).map((item) => ({
          label: item.name,
          value: item.id,
          stale: false,
        }))
      })
      .catch(() => undefined),
    fetchMyOntologyGrants()
      .then((scope) => {
        ontologyOptions.value = (scope.ontologies || [])
          .filter((item) => item.visible)
          .map((item) => ({ label: item.ontologyId, value: item.ontologyId, stale: false }))
      })
      .catch(() => undefined),
    listDshPlugins()
      .then((items) => {
        pluginOptions.value = (items || []).map((item) => ({
          label: item.name || item.id,
          value: item.id,
          stale: false,
        }))
      })
      .catch(() => undefined),
    props.userId
      ? fetchTools(props.userId, props.tenantId)
          .then((items) => {
            toolOptions.value = (items || []).map((item) => ({ label: item.name, value: item.id }))
          })
          .catch(() => undefined)
      : Promise.resolve(),
    props.userId
      ? fetchSelectableSkills({ userId: props.userId, tenantId: props.tenantId, limit: 50 })
          .then((page) => {
            skillOptions.value = (page.items || []).map((item) => ({
              label: item.name,
              value: item.id,
              stale: false,
            }))
          })
          .catch(() => undefined)
      : Promise.resolve(),
  ]
  await Promise.all(tasks)
}

/** 失效项也要在列表里可见（打标记），否则用户会以为“选择被静默丢弃”（FR-028）。 */
function markStale(
  options: Array<{ label: string; value: string; stale: boolean }>,
  ids: string[],
  flagged: string[],
) {
  const known = new Set(options.map((item) => item.value))
  const stale = Array.from(new Set([...flagged, ...ids.filter((id) => !known.has(id))]))
  return [
    ...options,
    ...stale.filter((id) => !known.has(id)).map((id) => ({ label: id, value: id, stale: true })),
    ...options.filter((item) => flagged.includes(item.value)).map((item) => ({ ...item, stale: true })),
  ]
}

// eslint-disable-next-line complexity -- existing complexity debt, scheduled for refactor
async function reload() {
  loading.value = true
  try {
    const snapshot = await fetchCapabilityPreferences()
    version.value = snapshot.version
    runtimeMode.value = String(snapshot.runtimeMode || snapshot.catalog?.runtimeMode || '')
    invalid.plugins = snapshot.invalid?.plugins || []
    invalid.ontologies = snapshot.invalid?.ontologies || []
    invalid.memoryScopes = snapshot.invalid?.memoryScopes || []
    invalid.skills = snapshot.invalid?.skills || []
    await loadCatalogs()
    knowledgeOptions.value = markStale(
      knowledgeOptions.value,
      snapshot.preferences?.knowledge?.baseIds || [],
      [],
    )
    skillOptions.value = markStale(skillOptions.value, snapshot.preferences?.skills?.enabled || [], invalid.skills || [])
    pluginOptions.value = markStale(pluginOptions.value, snapshot.preferences?.plugins?.enabled || [], invalid.plugins)
    ontologyOptions.value = markStale(ontologyOptions.value, snapshot.preferences?.ontology?.ids || [], invalid.ontologies)
    applySnapshot(snapshot.preferences)
  } catch (error) {
    message.error(errorText(error))
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    // 插件模式表只保留仍选了模式的插件，避免把空串写进 modes。
    const modes: Record<string, string> = {}
    Object.entries(draft.plugins.modes || {}).forEach(([key, value]) => {
      if (value) modes[key] = value
    })
    const payload = normalizeCapabilityPreferences({
      ...draft,
      plugins: { enabled: Object.keys(modes), modes: modes as CapabilityPreferences['plugins']['modes'] },
    })
    const snapshot = await saveCapabilityPreferences(version.value, payload)
    version.value = snapshot.version
    runtimeMode.value = String(snapshot.runtimeMode || runtimeMode.value)
    applySnapshot(snapshot.preferences)
    message.success(text('已保存，将用于新建会话。', 'Saved. Applies to new sessions.'))
  } catch (error) {
    message.error(errorText(error))
    if ((error as any)?.response?.status === 409) void reload()
  } finally {
    saving.value = false
  }
}

async function loadSession() {
  if (!props.sessionId) return
  try {
    const snapshot = await fetchSessionCapabilityBaseline(props.sessionId)
    sessionExists.value = Boolean(snapshot.exists)
    canRollback.value = Boolean(snapshot.canRollback)
    sessionSourceVersion.value = Number(snapshot.sourceVersion || 0)
    sessionPreferenceUpdated.value = Boolean(snapshot.preferenceUpdated)
  } catch (error) {
    message.error(errorText(error))
  }
}

async function withSessionAction(action: () => Promise<unknown>) {
  sessionBusy.value = true
  try {
    await action()
    await loadSession()
  } catch (error) {
    message.error(errorText(error))
  } finally {
    sessionBusy.value = false
  }
}

function applyPreferencesToSession() {
  void withSessionAction(async () => {
    await applyPreferencesToSessionBaseline(props.sessionId)
    message.success(text('已用我的默认覆盖本会话。', 'Session now uses your defaults.'))
  })
}

function rollbackSession() {
  void withSessionAction(async () => {
    await rollbackSessionCapabilityBaseline(props.sessionId)
    message.success(text('已撤回上一次修改。', 'Last change undone.'))
  })
}

function promoteSession() {
  void withSessionAction(async () => {
    await promoteSessionBaselineToPreferences(props.sessionId)
    message.success(text('已把本会话设为我的默认。', 'This session is now your default.'))
    await reload()
  })
}

watch(
  () => props.sessionId,
  () => void loadSession(),
)

onMounted(async () => {
  await reload()
  await loadSession()
})
</script>

<style scoped>
.capability-preferences {
  height: 100%;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.cp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.cp-title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}
.cp-sub {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--mg-text-3);
}
.cp-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}
.cp-spin :deep(.n-spin-content) {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.cp-card {
  background: var(--mg-bg-surface);
  border: 1px solid var(--mg-border);
  border-radius: 10px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cp-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.cp-card-head h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}
.cp-layers {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}
.cp-layer {
  border-left: 3px solid var(--mg-border);
  padding-left: 10px;
  font-size: 12px;
  color: var(--mg-text-2);
}
.cp-layer--current {
  border-left-color: var(--mg-success-text);
}
.cp-layer-tag {
  font-weight: 600;
  font-size: 12px;
  color: var(--mg-text-1);
}
.cp-layer p {
  margin: 4px 0 0;
  line-height: 1.5;
}
.cp-hint {
  margin: 0;
  font-size: 12px;
  color: var(--mg-text-3);
}
.cp-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}
.cp-option {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.cp-stale,
.cp-note {
  font-size: 12px;
  color: var(--mg-danger-text);
}
.cp-empty {
  margin: 0;
  font-size: 12px;
  color: var(--mg-text-3);
}
.cp-field-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
}
.cp-field-label {
  min-width: 84px;
  color: var(--mg-text-2);
}
.cp-select {
  width: 180px;
}
.cp-plugin-row {
  display: flex;
  align-items: center;
  gap: 8px;
  justify-content: space-between;
}
.cp-plugin-name {
  font-size: 13px;
}
.cp-inline-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.cp-alert {
  font-size: 12px;
}
.cp-radio {
  display: flex;
  gap: 16px;
}
</style>
