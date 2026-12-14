<script setup lang="ts">
import { NButton, NInput, NSelect } from 'naive-ui'
import TokenInput from './TokenInput.vue'
import { t } from '../composables/i18n'

defineProps<{
  skillName: string
  skillSummary: string
  skillType: string | null
  skillTypeOptions: Array<{ label: string; value: string }>
  skillScenario: string
  skillChannels: string[]
  skillForms: string[]
  skillAudience: string[]
  skillStyle: string[]
  skillRequired: string[]
  skillForbidden: string[]
  canSmartFillSkill: boolean
  skillEnriching: boolean
  skillCreating: boolean
  publishChannelSuggestions: string[]
  contentFormSuggestions: string[]
  targetAudienceSuggestions: string[]
  preferredStyleSuggestions: string[]
}>()
const emit = defineEmits<{
  (e: 'update:skillName', value: string): void
  (e: 'update:skillSummary', value: string): void
  (e: 'update:skillType', value: string | null): void
  (e: 'update:skillScenario', value: string): void
  (e: 'update:skillChannels', value: string[]): void
  (e: 'update:skillForms', value: string[]): void
  (e: 'update:skillAudience', value: string[]): void
  (e: 'update:skillStyle', value: string[]): void
  (e: 'update:skillRequired', value: string[]): void
  (e: 'update:skillForbidden', value: string[]): void
  (e: 'close'): void
  (e: 'enrich'): void
  (e: 'create'): void
}>()
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center mg-overlay">
    <div class="w-[820px] max-h-[88vh] overflow-y-auto rounded-3xl mg-surface-bg shadow-xl border mg-border-line p-6 custom-scrollbar">
      <div class="flex items-center justify-between mb-3">
        <div>
          <div class="text-lg font-semibold mg-text-1">{{ t('app.skill_form.title') }}</div>
          <div class="text-xs mg-text-3 mt-1">{{ t('app.skill_form.subtitle') }}</div>
        </div>
        <n-button text size="small" class="mg-quiet-btn" @click="emit('close')">{{ t('ui.close') }}</n-button>
      </div>
      <div class="space-y-5">
        <section class="rounded-2xl border mg-border-line mg-surface-subtle p-4">
          <div class="flex items-center justify-between mb-4">
            <div>
              <div class="text-sm font-semibold mg-text-1">{{ t('app.skill_form.basics') }}</div>
              <div class="text-xs mg-text-3 mt-1">{{ t('app.skill_form.basics_hint') }}</div>
            </div>
            <n-button
              size="small"
              secondary
              :class="canSmartFillSkill ? 'border mg-warning-soft mg-warning-text mg-dialog-shadow' : 'border mg-border-line mg-text-3 mg-surface-bg'"
              :disabled="skillEnriching || !canSmartFillSkill"
              @click="emit('enrich')"
            >
              {{ skillEnriching ? t('app.skill_form.smart_fill_loading') : t('app.skill_form.smart_fill') }}
            </n-button>
          </div>
          <div class="grid grid-cols-2 gap-4">
            <div class="col-span-2">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.skill_name') }}</label>
              <n-input
                :value="skillName"
                @update:value="emit('update:skillName', $event)"
                :placeholder="t('app.skill_form.skill_name_placeholder')"
              />
            </div>
            <div class="col-span-2">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.short_summary') }}</label>
              <n-input
                :value="skillSummary"
                @update:value="emit('update:skillSummary', $event)"
                :placeholder="t('app.skill_form.short_summary_placeholder')"
              />
            </div>
            <div>
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.skill_type') }}</label>
              <n-select :value="skillType" :options="skillTypeOptions" @update:value="emit('update:skillType', $event)" />
            </div>
            <div>
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.applicable_scenarios') }}</label>
              <n-input
                :value="skillScenario"
                @update:value="emit('update:skillScenario', $event)"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 5 }"
                :placeholder="t('app.skill_form.scenario_placeholder')"
              />
            </div>
          </div>
        </section>

        <section class="rounded-2xl border mg-border-line mg-surface-bg p-4">
          <div class="text-sm font-semibold mg-text-1 mb-1">{{ t('app.skill_form.positioning') }}</div>
          <div class="text-xs mg-text-3 mb-4">{{ t('app.skill_form.positioning_hint') }}</div>
          <div class="grid grid-cols-2 gap-4">
            <div class="flex min-h-[220px] flex-col">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.publish_channels') }}</label>
              <TokenInput :model-value="skillChannels" :suggestions="publishChannelSuggestions" :placeholder="t('skill_config.add_channels')" @update:model-value="emit('update:skillChannels', $event)" />
            </div>
            <div class="flex min-h-[220px] flex-col">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.content_forms') }}</label>
              <TokenInput :model-value="skillForms" :suggestions="contentFormSuggestions" :placeholder="t('skill_config.add_content_forms')" @update:model-value="emit('update:skillForms', $event)" />
            </div>
            <div class="flex min-h-[220px] flex-col">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.target_audience') }}</label>
              <TokenInput :model-value="skillAudience" :suggestions="targetAudienceSuggestions" :placeholder="t('skill_config.add_audiences')" @update:model-value="emit('update:skillAudience', $event)" />
            </div>
            <div class="flex min-h-[220px] flex-col">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.preferred_style') }}</label>
              <TokenInput :model-value="skillStyle" :suggestions="preferredStyleSuggestions" :placeholder="t('skill_config.add_styles')" @update:model-value="emit('update:skillStyle', $event)" />
            </div>
          </div>
        </section>

        <section class="rounded-2xl border mg-border-line mg-surface-bg p-4">
          <div class="text-sm font-semibold mg-text-1 mb-1">{{ t('app.skill_form.constraints') }}</div>
          <div class="text-xs mg-text-3 mb-4">{{ t('app.skill_form.constraints_hint') }}</div>
          <div class="grid grid-cols-2 gap-4">
            <div class="min-w-0">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.must_include') }}</label>
              <TokenInput :model-value="skillRequired" :placeholder="t('skill_config.add_required')" @update:model-value="emit('update:skillRequired', $event)" />
            </div>
            <div class="min-w-0">
              <label class="block text-xs font-semibold mg-text-2 mb-1">{{ t('app.skill_form.must_avoid') }}</label>
              <TokenInput :model-value="skillForbidden" :placeholder="t('skill_config.add_forbidden')" @update:model-value="emit('update:skillForbidden', $event)" />
            </div>
          </div>
        </section>

        <div class="flex justify-end gap-2 pt-1">
          <n-button size="small" @click="emit('close')">
            {{ t('ui.cancel') }}
          </n-button>
          <n-button
            size="small"
            type="primary"
            :disabled="skillCreating || !skillName.trim()"
            @click="emit('create')"
          >
            {{ skillCreating ? t('app.skill_form.generating') : t('ui.generate') }}
          </n-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mg-overlay { background: var(--mg-bg-overlay); }
.mg-surface-bg { background: var(--mg-bg-surface); }
.mg-surface-subtle { background: var(--mg-bg-subtle); }
.mg-border-line { border-color: var(--mg-border); }
.mg-warning-text { color: var(--mg-warning-text); }
.mg-quiet-btn { color: var(--mg-text-3) !important; }
.mg-quiet-btn:hover { color: var(--mg-text-2) !important; }
.mg-dialog-shadow { box-shadow: var(--mg-shadow-dialog); }
</style>
