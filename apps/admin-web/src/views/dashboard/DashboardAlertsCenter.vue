<template>
  <div class="right-governance-stack">
    <component
      :is="ProductDashboardTodoPanel"
      v-if="ProductDashboardTodoPanel"
      @navigate="$emit('navigate', $event)"
    />

    <n-card class="panel-card alerts-card" :bordered="false">
      <template #header>
        <div class="panel-header">
          <div class="panel-title-group">
            <span class="panel-title">{{ t('dash.alerts.title') }}</span>
            <span v-if="alerts.length" class="alert-total-pill" :class="topSeverityClass">
              {{ alerts.length }}
            </span>
          </div>
          <div v-if="counts.critical > 0 || counts.warning > 0" class="sev-summary">
            <span v-if="counts.critical > 0" class="sev-dot-tag critical">
              {{ counts.critical }} {{ t('dash.alerts.sevCritical') }}
            </span>
            <span v-if="counts.warning > 0" class="sev-dot-tag warning">
              {{ counts.warning }} {{ t('dash.alerts.sevWarning') }}
            </span>
          </div>
        </div>
      </template>

      <div v-if="alerts.length" class="alerts-list">
        <button
          v-for="item in displayedAlerts"
          :key="item.id"
          type="button"
          class="alert-row"
          :class="`row-${item.severity}`"
          @click="$emit('navigate', item.route)"
        >
          <span class="sev-badge" :class="`badge-${item.severity}`">
            {{ severityLabel(item.severity) }}
          </span>
          <span class="alert-body">
            <strong>{{ alertTitle(item.code, item.count) }}</strong>
            <small>{{ alertDesc(item.code) }}</small>
          </span>
          <span class="alert-arrow" aria-hidden="true">›</span>
        </button>

        <button
          v-if="hiddenCount > 0 || expanded"
          type="button"
          class="toggle-more-btn"
          @click="expanded = !expanded"
        >
          {{ expanded ? t('dash.alerts.showLess') : t('dash.alerts.showMore', { count: hiddenCount }) }}
        </button>
      </div>

      <div v-else class="healthy-banner">
        <span class="healthy-check" aria-hidden="true">✓</span>
        <div class="healthy-text">
          <strong>{{ t('dash.alerts.healthyTitle') }}</strong>
          <p>{{ t('dash.alerts.healthyDesc') }}</p>
        </div>
      </div>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { t } from '@/composables/i18n';
import adminProductUiExtension from '@mogo-admin-product-extension';
import type { AlertSeverity, DashboardGradedAlert } from './dashboardTypes';

const props = defineProps<{
  alerts: DashboardGradedAlert[];
  counts: { total: number; critical: number; warning: number; notice: number };
}>();

defineEmits<{ navigate: [route: string] }>();

const ProductDashboardTodoPanel = adminProductUiExtension.dashboardTodoPanel;
const expanded = ref(false);
const collapseLimit = computed(() => (ProductDashboardTodoPanel ? 4 : 5));
const displayedAlerts = computed(() =>
  expanded.value ? props.alerts : props.alerts.slice(0, collapseLimit.value),
);
const hiddenCount = computed(() => Math.max(0, props.alerts.length - displayedAlerts.value.length));

const topSeverityClass = computed(() => {
  if (props.counts.critical > 0) return 'is-critical';
  if (props.counts.warning > 0) return 'is-warning';
  return 'is-notice';
});

function severityLabel(sev: AlertSeverity): string {
  if (sev === 'critical') return t('dash.alerts.sevCritical');
  if (sev === 'warning') return t('dash.alerts.sevWarning');
  return t('dash.alerts.sevNotice');
}

function alertTitle(code: string, count: number): string {
  const map: Record<string, () => string> = {
    modelFailed: () => t('dash.alert.modelFailed.title', { count }),
    toolFailed: () => t('dash.alert.toolFailed.title', { count }),
    sandboxOffline: () => t('dash.alert.sandboxOffline.title'),
    noModels: () => t('dash.alert.noModels.title'),
    docFailed: () => t('dash.alert.docFailed.title', { count }),
    wikiGraphFailed: () => t('dash.alert.wikiGraphFailed.title', { count }),
    failedCalls: () => t('dash.alert.failedCalls.title', { count }),
    skillBuildFailed: () => t('dash.alert.skillBuildFailed.title', { count }),
    toolUntested: () => t('dash.alert.toolUntested.title', { count }),
    noSkillsEnabled: () => t('dash.alert.noSkillsEnabled.title', { count }),
    unpricedCalls: () => t('dash.alert.unpricedCalls.title', { count }),
  };
  return map[code] ? map[code]() : code;
}

function alertDesc(code: string): string {
  const map: Record<string, () => string> = {
    modelFailed: () => t('dash.alert.modelFailed.desc'),
    toolFailed: () => t('dash.alert.toolFailed.desc'),
    sandboxOffline: () => t('dash.alert.sandboxOffline.desc'),
    noModels: () => t('dash.alert.noModels.desc'),
    docFailed: () => t('dash.alert.docFailed.desc'),
    wikiGraphFailed: () => t('dash.alert.wikiGraphFailed.desc'),
    failedCalls: () => t('dash.alert.failedCalls.desc'),
    skillBuildFailed: () => t('dash.alert.skillBuildFailed.desc'),
    toolUntested: () => t('dash.alert.toolUntested.desc'),
    noSkillsEnabled: () => t('dash.alert.noSkillsEnabled.desc'),
    unpricedCalls: () => t('dash.alert.unpricedCalls.desc'),
  };
  return map[code] ? map[code]() : '';
}
</script>

<style scoped>
.right-governance-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  min-width: 0;
}
.panel-card {
  flex: 1;
  border-radius: 12px;
  border: 1px solid var(--mg-border);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}
.panel-card :deep(.n-card-header) {
  padding: 12px 16px 8px;
}
.panel-card :deep(.n-card__content) {
  padding: 0 16px 13px;
}
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.panel-title-group {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.panel-title {
  color: var(--mg-text-1);
  font-size: 14.5px;
  font-weight: 700;
}
.alert-total-pill {
  min-width: 20px;
  height: 19px;
  padding: 0 6px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.alert-total-pill.is-critical { background: var(--mg-danger-bg); color: var(--mg-danger-text); }
.alert-total-pill.is-warning { background: var(--mg-warning-bg); color: var(--mg-warning-text); }
.alert-total-pill.is-notice { background: var(--mg-brand-soft); color: var(--mg-brand-text); }
.sev-summary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sev-dot-tag {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 999px;
}
.sev-dot-tag.critical { background: var(--mg-danger-bg); color: var(--mg-danger-text); }
.sev-dot-tag.warning { background: var(--mg-warning-bg); color: var(--mg-warning-text); }
.alerts-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.alert-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 12px;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 7px 10px;
  border-radius: 9px;
  border: 1px solid var(--mg-border);
  background: var(--mg-bg-surface-hover);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease;
}
.toggle-more-btn {
  align-self: center;
  margin-top: 2px;
  padding: 3px 10px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--mg-brand-text);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.toggle-more-btn:hover {
  background: var(--mg-brand-soft);
}
.alert-row:hover {
  border-color: var(--mg-brand-soft-border);
  background: var(--mg-brand-soft);
}
.alert-row.row-critical {
  border-color: var(--mg-danger-border);
  background: var(--mg-danger-bg);
}
.sev-badge {
  padding: 2px 7px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.badge-critical { background: var(--mg-danger-bg); color: var(--mg-danger-text); }
.badge-warning { background: var(--mg-warning-bg); color: var(--mg-warning-text); }
.badge-notice { background: var(--mg-info-bg); color: var(--mg-info-text); }
.alert-body {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.alert-body strong {
  color: var(--mg-text-1);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.alert-body small {
  color: var(--mg-text-3);
  font-size: 11.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.alert-arrow {
  color: var(--mg-text-4);
  font-size: 15px;
}
.healthy-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px 14px;
  border-radius: 10px;
  border: 1px solid var(--mg-success-border);
  background: linear-gradient(135deg, var(--mg-success-bg) 0%, var(--mg-bg-surface-hover) 100%);
}
.healthy-check {
  width: 30px;
  height: 30px;
  border-radius: 999px;
  background: var(--mg-success-text);
  color: var(--mg-text-on-strong);
  font-size: 15px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
}
.healthy-text strong {
  display: block;
  color: var(--mg-success-text);
  font-size: 13px;
  font-weight: 700;
}
.healthy-text p {
  margin: 3px 0 0;
  color: var(--mg-text-2);
  font-size: 12px;
  line-height: 1.45;
}
</style>
