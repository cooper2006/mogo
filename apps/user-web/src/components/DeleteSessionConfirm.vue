<script setup lang="ts">
import { t } from '../composables/i18n'

defineProps<{
  session: { id: string; title: string }
  deleting: boolean
}>()
const emit = defineEmits<{
  (e: 'cancel'): void
  (e: 'confirm'): void
}>()
</script>

<template>
  <div
    class="fixed inset-0 z-[70] flex items-center justify-center mg-overlay px-4 backdrop-blur-[2px]"
    @click.self="emit('cancel')"
  >
    <div class="w-full max-w-md rounded-[24px] border mg-border-line mg-surface-bg p-6 mg-dialog-shadow">
      <div class="text-lg font-semibold mg-text-1">{{ t('app.delete_chat.title') }}</div>
      <div class="mt-3 text-sm leading-6 mg-text-3">
        {{ t('app.delete_chat.body', { title: session.title || t('app.sidebar.new_chat') }) }}
      </div>
      <div class="mt-6 flex items-center justify-end gap-3">
        <button
          type="button"
          class="rounded-xl px-4 py-2.5 text-sm font-medium mg-text-3 transition-colors mg-hover-subtle mg-hover-text-1"
          @click="emit('cancel')"
        >
          {{ t('ui.cancel') }}
        </button>
        <button
          type="button"
          class="rounded-xl mg-danger-btn px-4 py-2.5 text-sm font-medium shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-60"
          :disabled="deleting"
          @click="emit('confirm')"
        >
          {{ deleting ? t('app.delete_chat.deleting') : t('ui.delete') }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mg-overlay { background: var(--mg-bg-overlay); }
.mg-surface-bg { background: var(--mg-bg-surface); }
.mg-border-line { border-color: var(--mg-border); }
.mg-hover-text-1:hover { color: var(--mg-text-1); }
.mg-hover-subtle:hover { background: var(--mg-bg-subtle); }
.mg-dialog-shadow { box-shadow: var(--mg-shadow-dialog); }
</style>
