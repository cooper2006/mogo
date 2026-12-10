<template>
  <div class="availability">
    <span class="mg-status" :class="`mg-status--${tagTone}`">{{ t(`dshPlugins.availability.${displayStatus}`) }}</span>
    <span v-if="['session_exposed', 'verified'].includes(status)" class="mg-status mg-status--warning">{{ t('dshPlugins.uiBadge') }}</span>
    <n-popover trigger="click" placement="bottom-start" style="max-width:340px">
      <template #trigger><n-button size="tiny" text type="primary">{{ t('dshPlugins.diagnosis') }}</n-button></template>
      <div class="diagnosis">
        <strong>{{ t('dshPlugins.diagnosis') }}</strong>
        <p>{{ reason }}</p>
        <p v-if="status === 'failed'" class="next-step">{{ t('dshPlugins.failureNextStep') }}</p>
        <p v-if="['session_exposed', 'verified'].includes(status)" class="next-step">{{ t('dshPlugins.uiLimit') }}</p>
        <div v-for="check in checks" :key="check" class="check">
          <span>{{ availability?.checks?.[check] ? '✓' : '○' }}</span> {{ t(`dshPlugins.check.${check}`) }}
        </div>
        <p v-if="availability?.discovered_tools?.length">{{ t('dshPlugins.detectedToolsList', { names: availability.discovered_tools.join(', ') }) }}</p>
        <n-button size="small" :loading="busy" @click="emit('verify')">{{ t(status === 'failed' ? 'dshPlugins.retryPreparation' : 'dshPlugins.verify') }}</n-button>
      </div>
    </n-popover>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { NButton, NPopover } from 'naive-ui'
import type { PluginAvailability as Assessment } from '@/api/dsh-plugins'
import { t } from '@/composables/i18n'
import type { MgStatusTone } from '@/composables/mgStatus'

const props = defineProps<{ availability?: Assessment; busy?: boolean }>()
const emit = defineEmits<{ verify: [] }>()
const checks = ['package', 'runtime', 'session', 'invocation']
const status = computed(() => props.availability?.status || 'unverified')
const displayStatus = computed(() => status.value === 'unverified' && props.availability?.reason === 'no_global_tool_detected' ? 'unsupported' : status.value === 'failed' && props.availability?.checks?.package && !props.availability?.checks?.runtime ? 'runtime_failed' : status.value)
const tagTone = computed<MgStatusTone>(() => ['verified', 'session_exposed'].includes(status.value) ? 'success' : ['failed', 'not_exposed', 'unsupported'].includes(displayStatus.value) ? 'danger' : 'warning')
const reason = computed(() => {
  const value = props.availability?.reason || 'legacy_not_assessed'
  const known = ['invocation_verified', 'invocation_not_verified', 'tools_missing_from_session', 'no_global_tool_detected', 'legacy_not_assessed', 'not_assessed']
  return known.includes(value) ? t(`dshPlugins.reason.${value}`) : value
})
</script>

<style scoped>.availability{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.diagnosis{font-size:12px;line-height:1.6;color:var(--mg-text-2)}.diagnosis p{margin:6px 0;overflow-wrap:anywhere;white-space:pre-line}.diagnosis strong{font-size:13px;color:var(--mg-text-1)}.check{display:flex;gap:5px}.next-step{color:var(--mg-warning-text)}</style>
