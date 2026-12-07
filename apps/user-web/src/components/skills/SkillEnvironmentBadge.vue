<template>
  <span v-if="status" class="environment-badge" @click.stop>
    <span class="mg-status" :class="`mg-status--${statusTone}`">
      <span v-if="status === 'preparing'" class="environment-spinner" aria-hidden="true" />
      {{ t(`skillDeps.status.${status}`) }}
    </span>
    <n-button v-if="status === 'failed' || status === 'unavailable'" size="tiny" text type="primary" :loading="busy" @click.stop="emit('retry')">
      {{ t('skillDeps.retry') }}
    </n-button>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { NButton } from 'naive-ui'
import { t } from '../../composables/i18n'

const props = defineProps<{ status?: string | null; busy?: boolean }>()
const emit = defineEmits<{ retry: [] }>()

/** 环境状态 → 语义档：就绪=success，失败=danger，其余（准备中/不可用）=warning。 */
const statusTone = computed(() => {
  if (props.status === 'ready') return 'success'
  if (props.status === 'failed') return 'danger'
  return 'warning'
})
</script>

<style scoped>
.environment-badge { display: flex; align-items: center; gap: 6px; min-height: 22px; margin: 0 0 8px; }
.environment-spinner { display: inline-block; width: 11px; height: 11px; margin-right: 4px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; vertical-align: -1px; animation: environment-spin .8s linear infinite; }
@keyframes environment-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .environment-spinner { animation: none; } }
</style>
