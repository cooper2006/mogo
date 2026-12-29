<!--
  apps/user-web/src/components/chat/ComposerCapabilityPanel.vue
  067 — 会话内能力选择器：⊕ 菜单的五类二级面板（插件 / 知识 / 技能 / 本体 / 记忆范围）。

  * 纯展示 + 上报：不请求、不写库；所有状态由 `useComposerCapabilities` 持有（FR-007）。
  * 父组件通过 `@change`（patch）把改选合并进 `selection`。
  * `degraded[panel]` 为 true 时整面板禁用并提示"暂不可用"（FR-010）；
    候选为空时提示"暂无可选内容"，均不影响消息发送。
  * Naive UI 无全局注册：本文件用到的 n-* 组件必须在 <script setup> 里显式 import。
-->
<script setup lang="ts">
import { computed } from 'vue'
import { NCheckbox, NCheckboxGroup, NRadio, NRadioGroup, NSwitch } from 'naive-ui'
import { useLocale } from '../../composables/i18n'
import type {
  CapabilityOption,
  ComposerCapabilityOptions,
  ComposerCapabilityPanelName,
  ComposerCapabilitySelection,
  ComposerMemoryScope,
  ComposerOntologyScope,
} from '../../composables/useComposerCapabilities'

const props = defineProps<{
  panel: ComposerCapabilityPanelName
  options: ComposerCapabilityOptions
  selection: ComposerCapabilitySelection
  loading: boolean
  degraded: Record<ComposerCapabilityPanelName, boolean>
  /** 可选补充说明（如"当前全量常驻"），不传则不渲染。 */
  notice?: string
}>()

const emit = defineEmits<{
  (e: 'change', patch: Partial<ComposerCapabilitySelection>): void
}>()

const { locale } = useLocale()
const text = (zh: string, en: string) => (locale.value === 'zh' ? zh : en)

const unavailable = computed(() => props.degraded[props.panel] === true)

const title = computed(() => {
  switch (props.panel) {
    case 'plugins':
      return text('插件', 'Plugins')
    case 'knowledge':
      return text('知识', 'Knowledge')
    case 'skill':
      return text('技能', 'Skill')
    case 'ontology':
      return text('本体', 'Ontologies')
    default:
      return text('记忆', 'Memory')
  }
})

/** 当前面板对应的主候选列表（知识面板另有开关，单独渲染）。 */
const listOptions = computed<CapabilityOption[]>(() => {
  switch (props.panel) {
    case 'plugins':
      return props.options.plugins
    case 'knowledge':
      return props.options.knowledgeBases
    case 'skill':
      return props.options.skills
    case 'ontology':
      return props.options.ontologies
    default:
      return props.options.memoryScopes
  }
})

/** 技能 / 记忆面板始终给一个"不指定"入口，用于本轮清空（FR-015 / US3-3）。 */
const skillsWithUnset = computed<CapabilityOption[]>(() => [
  { label: text('未指定', 'Not set'), value: '' },
  ...props.options.skills,
])

const memoryWithUnset = computed<CapabilityOption[]>(() => [
  { label: text('跟随默认', 'Follow default'), value: '' },
  ...props.options.memoryScopes,
])

/** 让"暂无可选内容"只在列表真的为空时才出现（技能/记忆的"不指定"不算候选）。 */
const listEmpty = computed(() => listOptions.value.length === 0)

function onPluginChange(value: Array<string | number>) {
  emit('change', { pluginIds: Array.isArray(value) ? value.map((item) => String(item)) : [] })
}

function onKnowledgeModeChange(value: boolean) {
  emit('change', { knowledgeQaEnabled: value === true })
}

function onKnowledgeBaseChange(value: Array<string | number>) {
  emit('change', { knowledgeBaseIds: Array.isArray(value) ? value.map((item) => String(item)) : [] })
}

function onSkillChange(value: string | number | boolean) {
  emit('change', { skillId: String(value ?? '') })
}

function onOntologyScopeChange(value: string | number | boolean) {
  emit('change', { ontologyScope: (value === 'selected' ? 'selected' : 'all') as ComposerOntologyScope })
}

function onOntologyChange(value: Array<string | number>) {
  emit('change', { ontologyIds: Array.isArray(value) ? value.map((item) => String(item)) : [] })
}

function onMemoryChange(value: string | number | boolean) {
  emit('change', { memoryScope: String(value ?? '') as ComposerMemoryScope })
}
</script>

<template>
  <div class="w-full">
    <div class="flex items-center justify-between gap-2 px-3 pb-1 pt-2">
      <span class="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{{ title }}</span>
      <span class="shrink-0 rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
        {{ text('仅本轮', 'This turn') }}
      </span>
    </div>

    <p v-if="loading" class="px-3 py-1.5 text-xs text-slate-400">{{ text('正在加载候选…', 'Loading…') }}</p>
    <p v-if="unavailable" class="mx-2 mb-1 rounded-md bg-amber-50 px-2 py-1.5 text-xs text-amber-700">
      {{ text('暂不可用（候选目录读取失败），本轮不影响发送。', 'Unavailable (catalog failed); sending is not blocked.') }}
    </p>
    <p v-else-if="notice" class="mx-2 mb-1 rounded-md bg-slate-50 px-2 py-1.5 text-xs text-slate-500">
      {{ notice }}
    </p>

    <!-- 插件：多选 -->
    <div v-if="panel === 'plugins'" class="max-h-[min(60vh,20rem)] overflow-y-auto px-1 pb-1">
      <NCheckboxGroup
        :value="selection.pluginIds"
        :disabled="unavailable"
        @update:value="onPluginChange"
      >
        <div class="flex flex-col">
          <label
            v-for="item in options.plugins"
            :key="item.value"
            class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50"
          >
            <NCheckbox :value="item.value" :disabled="unavailable || item.disabled" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm text-slate-700" :title="item.label">{{ item.label }}</span>
              <span v-if="item.hint" class="block text-[11px] text-slate-400">{{ item.hint }}</span>
            </span>
          </label>
        </div>
      </NCheckboxGroup>
    </div>

    <!-- 知识：模式（开关）+ 库范围（多选）同屏，同一条链路的两个维度（FR-003 / Q2） -->
    <div v-else-if="panel === 'knowledge'" class="max-h-[min(60vh,22rem)] overflow-y-auto px-1 pb-1">
      <div class="flex items-center justify-between gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50">
        <span class="min-w-0">
          <span class="block text-sm text-slate-700">{{ text('知识模式', 'Knowledge mode') }}</span>
          <span class="block text-[11px] text-slate-400">{{ text('开启后仅基于内部知识回答', 'Answer only from internal knowledge') }}</span>
        </span>
        <NSwitch
          :value="selection.knowledgeQaEnabled"
          :disabled="unavailable"
          size="small"
          @update:value="onKnowledgeModeChange"
        />
      </div>
      <div class="mt-1 px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
        {{ text('知识库范围', 'Knowledge bases') }}
      </div>
      <NCheckboxGroup
        :value="selection.knowledgeBaseIds"
        :disabled="unavailable"
        @update:value="onKnowledgeBaseChange"
      >
        <div class="flex flex-col">
          <label
            v-for="item in options.knowledgeBases"
            :key="item.value"
            class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50"
          >
            <NCheckbox :value="item.value" :disabled="unavailable || item.disabled" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm text-slate-700" :title="item.label">{{ item.label }}</span>
              <span v-if="item.hint" class="block text-[11px] text-slate-400">{{ item.hint }}</span>
            </span>
          </label>
        </div>
      </NCheckboxGroup>
      <p class="px-2 pb-1 text-[11px] text-slate-400">
        {{ text('不勾选知识库 = 沿用默认范围；组织文档仅本轮生效；模式关闭 = 本轮不检索知识。', 'No base selected = default scope; organization documents apply to this turn only; mode off = no knowledge retrieval this turn.') }}
      </p>
    </div>

    <!-- 技能：单选（与输入区既有下拉共享同一状态，本组件只渲染） -->
    <div v-else-if="panel === 'skill'" class="max-h-[min(60vh,20rem)] overflow-y-auto px-1 pb-1">
      <NRadioGroup :value="selection.skillId" :disabled="unavailable" @update:value="onSkillChange">
        <div class="flex flex-col">
          <label
            v-for="item in skillsWithUnset"
            :key="item.value || '__unset__'"
            class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50"
          >
            <NRadio :value="item.value" :disabled="unavailable || item.disabled" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm text-slate-700" :title="item.label">{{ item.label }}</span>
              <span v-if="item.hint" class="block text-[11px] text-slate-400">{{ item.hint }}</span>
            </span>
          </label>
        </div>
      </NRadioGroup>
    </div>

    <!-- 本体：「全部 / 指定」两态 + 指定时多选（清空视为全部，FR-005 / Q3） -->
    <div v-else-if="panel === 'ontology'" class="max-h-[min(60vh,20rem)] overflow-y-auto px-1 pb-1">
      <NRadioGroup :value="selection.ontologyScope" :disabled="unavailable" @update:value="onOntologyScopeChange">
        <div class="flex flex-col">
          <label class="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50">
            <NRadio value="all" :disabled="unavailable" />
            <span class="text-sm text-slate-700">{{ text('全部（不限定）', 'All (no restriction)') }}</span>
          </label>
          <label class="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50">
            <NRadio value="selected" :disabled="unavailable" />
            <span class="text-sm text-slate-700">{{ text('指定本体', 'Selected ontologies') }}</span>
          </label>
        </div>
      </NRadioGroup>
      <template v-if="selection.ontologyScope === 'selected'">
        <div class="mt-1 px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          {{ text('范围', 'Scope') }}
        </div>
        <NCheckboxGroup
          :value="selection.ontologyIds"
          :disabled="unavailable"
          @update:value="onOntologyChange"
        >
          <div class="flex flex-col">
            <label
              v-for="item in options.ontologies"
              :key="item.value"
              class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50"
            >
              <NCheckbox :value="item.value" :disabled="unavailable || item.disabled" />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-sm text-slate-700" :title="item.label">{{ item.label }}</span>
                <span v-if="item.hint" class="block text-[11px] text-slate-400">{{ item.hint }}</span>
              </span>
            </label>
          </div>
        </NCheckboxGroup>
        <p class="px-2 pb-1 text-[11px] text-slate-400">
          {{ text('全部取消勾选等同于「全部」。', 'Clearing every selection means "All".') }}
        </p>
      </template>
    </div>

    <!-- 记忆：三档单选，不可用档位灰显 + 原因（FR-015） -->
    <div v-else-if="panel === 'memory'" class="max-h-[min(60vh,20rem)] overflow-y-auto px-1 pb-1">
      <NRadioGroup :value="selection.memoryScope" :disabled="unavailable" @update:value="onMemoryChange">
        <div class="flex flex-col">
          <label
            v-for="item in memoryWithUnset"
            :key="item.value || '__unset__'"
            class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-slate-50"
          >
            <NRadio :value="item.value" :disabled="unavailable || item.disabled" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm text-slate-700" :title="item.label">{{ item.label }}</span>
              <span v-if="item.hint" class="block text-[11px] text-slate-400">{{ item.hint }}</span>
            </span>
          </label>
        </div>
      </NRadioGroup>
      <p class="px-2 pb-1 text-[11px] text-slate-400">
        {{ text('只在你能看到的记忆范围内收窄，不会扩大范围。', 'Only narrows within memories you can already see.') }}
      </p>
    </div>

    <p
      v-if="!unavailable && listEmpty"
      class="px-3 pb-2 pt-1 text-xs text-slate-400"
    >
      {{ text('暂无可选内容', 'Nothing to pick yet') }}
    </p>
  </div>
</template>
