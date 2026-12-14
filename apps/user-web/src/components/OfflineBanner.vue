<script setup lang="ts">
import { t } from '../composables/i18n'

defineProps<{
  isOffline: boolean
}>()
</script>

<template>
  <div
    v-if="isOffline"
    class="offline-banner fixed top-0 left-0 right-0 z-[9999] flex items-center justify-center gap-2 mg-warning-solid px-4 py-2 text-sm font-medium mg-on-brand"
    role="alert"
  >
    <svg class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" /></svg>{{ t('网络已断开，部分功能可能不可用') }}
  </div>
</template>

<style scoped>
.mg-on-brand { color: var(--mg-text-on-brand); }
.mg-warning-solid { background: var(--mg-warning-text); color: var(--mg-text-on-brand); }
</style>
