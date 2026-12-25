<template>
  <section class="sandbox-panel">
    <header>
      <div><h2>{{ t('sandbox.title') }}</h2><p>{{ t('sandbox.description') }}</p></div>
      <n-button :loading="loading" @click="refresh">{{ t('sandbox.refresh') }}</n-button>
    </header>
    <n-alert v-if="error" type="error">{{ t('sandbox.loadingFailed') }}</n-alert>
    <n-alert v-else-if="status && !status.enabled" type="warning">{{ t('sandbox.disabled') }}</n-alert>
    <n-alert v-else-if="status && !status.healthy" type="error">{{ t('sandbox.unhealthy') }}</n-alert>
    <template v-else-if="status">
      <n-alert type="success">{{ t('sandbox.healthy') }}</n-alert>
      <div class="stats">
        <div><strong>{{ status.running }}</strong><span>{{ t('sandbox.running') }}</span></div>
        <div><strong>{{ status.pending }}</strong><span>{{ t('sandbox.pending') }}</span></div>
        <div><strong>{{ status.capacity }}</strong><span>{{ t('sandbox.capacity') }}</span></div>
        <div><strong>{{ status.plugin_runtimes }}</strong><span>{{ t('sandbox.plugins') }}</span></div>
        <div><strong>{{ status.resident_containers ?? 0 }}/{{ status.task_capacity ?? 10 }}</strong><span>{{ t('sandbox.resident') }}</span></div>
        <div><strong>{{ status.skill_preparing ?? 0 }} / {{ status.skill_failed ?? 0 }}</strong><span>{{ t('sandbox.skillBuilds') }}</span></div>
      </div>
      <div class="queue-setting">
        <span>{{ t('sandbox.maxPending') }}</span>
        <n-input-number v-model:value="maxPending" :min="0" :max="100" :precision="0" />
        <n-button type="primary" :loading="saving" :disabled="maxPending === null || maxPending === status.max_pending" @click="save">{{ t('sandbox.save') }}</n-button>
      </div>
      <p>{{ t('sandbox.idle') }}: {{ t('sandbox.seconds', { count: status.plugin_idle_seconds ?? 900 }) }}</p>
      <p>{{ t('sandbox.configure') }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NAlert, NButton, NInputNumber, useMessage } from 'naive-ui'
import { fetchSandboxStatus, saveSandboxQueueLimit, type SandboxStatus } from '@/api/sandbox-settings'
import { t } from '@/composables/i18n'

const status = ref<SandboxStatus | null>(null)
const loading = ref(false)
const saving = ref(false)
const maxPending = ref<number | null>(null)
const error = ref(false)
const message = useMessage()
async function refresh() {
  loading.value = true
  error.value = false
  try {
    status.value = await fetchSandboxStatus()
    maxPending.value = status.value.max_pending ?? null
  }
  catch { error.value = true }
  finally { loading.value = false }
}
async function save() {
  if (maxPending.value === null) return
  saving.value = true
  try {
    await saveSandboxQueueLimit(maxPending.value)
    await refresh()
    message.success(t('sandbox.saved'))
  } catch { message.error(t('sandbox.saveFailed')) }
  finally { saving.value = false }
}
onMounted(refresh)
</script>

<style scoped>
.sandbox-panel { display: grid; gap: 18px; }
header { display: flex; align-items: flex-start; justify-content: space-between; }
h2 { margin: 0; font-size: 20px; }
p { margin: 5px 0; color: var(--mg-text-3); }
.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.stats > div { display: grid; gap: 8px; padding: var(--mg-space-5); border: 1px solid var(--mg-border); border-radius: var(--mg-radius-md); }
.queue-setting { display: flex; align-items: center; gap: 12px; }
strong { font-size: 24px; }
span { color: var(--mg-text-3); }
@media (max-width: 800px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
