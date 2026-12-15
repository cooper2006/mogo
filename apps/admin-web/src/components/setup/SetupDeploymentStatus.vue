<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import type { SetupServiceStatus } from '@/api/setup';
import { t } from '@/composables/i18n';
import { localizedServerText } from '@/utils/serverText';

const props = defineProps<{
  ready: boolean;
  loading: boolean;
  services: SetupServiceStatus[];
}>();

defineEmits<{ refresh: [] }>();

const expanded = ref(!props.ready);
const readyCount = computed(() => props.services.filter((service) => service.ok).length);
const serviceLabels: Record<string, string> = {
  mongo: 'MongoDB',
  redis: 'Redis',
  storage: 'setup.service.storage',
  'chat-api': 'Chat API',
  'document-processing': 'setup.service.documentProcessing',
  weaviate: 'Weaviate',
};

watch(() => props.ready, (ready) => {
  expanded.value = !ready;
});

function serviceLabel(service: SetupServiceStatus) {
  const key = serviceLabels[service.key];
  return key ? t(key) : localizedServerText(service.label, service.key);
}
</script>

<template>
  <section class="deployment-status" aria-live="polite">
    <div class="status-summary">
      <span class="summary-icon" :class="{ ready }" aria-hidden="true">
        <svg v-if="ready" viewBox="0 0 24 24"><path d="m5 12 4 4L19 6" /></svg>
        <svg v-else viewBox="0 0 24 24"><path d="M12 8v5m0 3h.01M10.3 3.8 2.4 17.5A2 2 0 0 0 4.1 20h15.8a2 2 0 0 0 1.7-2.5L13.7 3.8a2 2 0 0 0-3.4 0Z" /></svg>
      </span>
      <div class="summary-copy">
        <strong>{{ t('legacy.deployment_status') }}</strong>
        <span>{{ t('legacy.services_ready', { ready: readyCount, total: services.length }) }}</span>
      </div>
      <span class="mg-status" :class="ready ? 'mg-status--success' : 'mg-status--warning'">
        {{ ready ? t('legacy.all_ready') : t('legacy.checking') }}
      </span>
      <button
        type="button"
        class="details-button"
        :aria-expanded="expanded"
        @click="expanded = !expanded"
      >
        {{ expanded ? t('legacy.hide_details') : t('legacy.view_details') }}
        <svg viewBox="0 0 24 24" :class="{ expanded }" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
      </button>
    </div>

    <n-collapse-transition :show="expanded">
      <div class="status-details">
        <div class="service-list">
          <div v-for="service in services" :key="service.key" class="service-row">
            <span class="status-dot" :class="{ ready: service.ok }" aria-hidden="true"></span>
            <span>{{ serviceLabel(service) }}</span>
            <span class="service-state">{{ service.ok ? t('legacy.healthy_f78d037') : t('legacy.not_ready') }}</span>
          </div>
        </div>
        <n-button class="refresh-button" secondary :loading="loading" @click="$emit('refresh')">
          <template #icon>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6v5h-5M4 18v-5h5M6.1 9a7 7 0 0 1 11.5-2.6L20 9M4 15l2.4 2.6A7 7 0 0 0 17.9 15" /></svg>
          </template>
          {{ t('legacy.check_again') }}
        </n-button>
      </div>
    </n-collapse-transition>
  </section>
</template>

<style scoped>
.deployment-status {
  margin-bottom: 22px;
  overflow: hidden;
  border: 1px solid var(--mg-border);
  border-radius: 14px;
  background: var(--mg-bg-surface);
}

.status-summary {
  display: flex;
  min-height: 68px;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
}

.summary-icon {
  display: grid;
  width: 36px;
  height: 36px;
  flex: 0 0 36px;
  place-items: center;
  border-radius: 10px;
  background: var(--mg-warning-bg);
  color: var(--mg-warning-text);
}

.summary-icon.ready { background: var(--mg-accent-teal-bg); color: var(--mg-success-text); }
.summary-icon svg, .refresh-button svg { width: 19px; fill: none; stroke: currentColor; stroke-linecap: round; stroke-linejoin: round; stroke-width: 2; }
.summary-copy { display: grid; min-width: 0; flex: 1; gap: 2px; }
.summary-copy strong { color: var(--mg-text-1); font-size: 14px; }
.summary-copy span { color: var(--mg-text-2); font-size: 12px; }

.details-button {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  gap: 5px;
  border: 0;
  background: transparent;
  color: var(--mg-brand);
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 600;
}

.details-button:focus-visible { border-radius: 8px; outline: 3px solid rgba(53, 104, 232, .25); outline-offset: 2px; }
.details-button svg { width: 16px; fill: none; stroke: currentColor; stroke-width: 2; transition: transform .2s ease; }
.details-button svg.expanded { transform: rotate(180deg); }
.status-details { display: grid; grid-template-columns: 1fr auto; gap: 16px; padding: 4px 14px 14px 62px; border-top: 1px solid var(--mg-border); }
.service-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 22px; padding-top: 12px; }
.service-row { display: flex; min-width: 0; align-items: center; gap: 8px; color: var(--mg-text-1); font-size: 13px; }
.status-dot { width: 8px; height: 8px; flex: 0 0 8px; border-radius: 50%; background: var(--mg-warning-text); }
.status-dot.ready { background: var(--mg-success-text); }
.service-state { margin-left: auto; color: var(--mg-text-3); font-size: 12px; }
.refresh-button { align-self: end; min-height: 44px; }

@media (max-width: 600px) {
  .status-summary { flex-wrap: wrap; }
  .summary-copy { flex-basis: calc(100% - 52px); }
  .details-button { margin-left: auto; }
  .status-details { grid-template-columns: 1fr; padding-left: 14px; }
  .service-list { grid-template-columns: 1fr; }
  .refresh-button { width: 100%; }
}

@media (prefers-reduced-motion: reduce) {
  .details-button svg { transition: none; }
}
</style>
