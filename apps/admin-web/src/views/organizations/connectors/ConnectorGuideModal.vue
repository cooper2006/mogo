<template>
  <n-modal
    :show="show"
    preset="card"
    :title="tr(activeGuide.titleKey)"
    style="width: min(740px, calc(100vw - 32px))"
    @update:show="emit('update:show', $event)"
  >
    <div class="guide-body">
      <n-alert type="info" :bordered="false" class="guide-intro">
        {{ tr(activeGuide.introKey) }}
      </n-alert>

      <div class="guide-steps">
        <section v-for="(step, idx) in activeGuide.steps" :key="step.titleKey" class="guide-step">
          <div class="step-badge">{{ idx + 1 }}</div>
          <div class="step-content">
            <h4>{{ tr(step.titleKey) }}</h4>
            <ul v-if="step.itemKeys?.length">
              <li v-for="itemKey in step.itemKeys" :key="itemKey">{{ tr(itemKey) }}</li>
            </ul>
            <template v-if="step.scopes?.length">
              <div v-for="group in step.scopes" :key="group.labelKey" class="scope-group">
                <div class="scope-label">{{ tr(group.labelKey) }}</div>
                <div class="scope-tags">
                  <code v-for="code in group.codes" :key="code">{{ code }}</code>
                </div>
              </div>
            </template>
          </div>
        </section>
      </div>
    </div>

    <template #footer>
      <n-space :justify="activeGuide.consoleUrl ? 'space-between' : 'end'" align="center">
        <n-button
          v-if="activeGuide.consoleUrl && activeGuide.consoleLabelKey"
          tag="a"
          :href="activeGuide.consoleUrl"
          target="_blank"
          rel="noopener noreferrer"
          secondary
        >
          {{ tr(activeGuide.consoleLabelKey) }}
        </n-button>
        <n-button type="primary" @click="emit('update:show', false)">
          {{ t('connectors.guide.close') }}
        </n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { NAlert, NButton, NModal, NSpace } from 'naive-ui';
import { t } from '@/composables/i18n';
import type { MessageKey } from '@/locales/messages';
import { BUILTIN_CONNECTOR_GUIDES, type ProviderGuideSpec } from './connectorGuides';

const props = defineProps<{
  show: boolean;
  provider?: string;
  customGuides?: Record<string, ProviderGuideSpec>;
}>();

const emit = defineEmits<{
  (event: 'update:show', value: boolean): void;
}>();

const activeGuide = computed<ProviderGuideSpec>(() => {
  const key = props.provider || 'feishu';
  return (
    props.customGuides?.[key] ||
    BUILTIN_CONNECTOR_GUIDES[key] ||
    BUILTIN_CONNECTOR_GUIDES.feishu
  );
});

function tr(key: string) {
  return t(key as MessageKey);
}
</script>

<style scoped>
.guide-body {
  max-height:68vh;
  overflow-y:auto;
  padding-right:4px;
}
.guide-intro {
  margin-bottom:14px;
}
.guide-steps {
  display:flex;
  flex-direction:column;
  gap:12px;
}
.guide-step {
  display:flex;
  gap:12px;
  padding:12px 14px;
  border:1px solid var(--mg-brand-soft-border);
  border-radius:10px;
  background:var(--mg-brand-soft);
}
.step-badge {
  width:24px;
  height:24px;
  border-radius:50%;
  background:var(--mg-brand);
  color:var(--mg-text-on-brand);
  font-size:12px;
  font-weight:700;
  display:grid;
  place-items:center;
  flex-shrink:0;
  margin-top:1px;
}
.step-content {
  min-width:0;
  flex:1;
}
.step-content h4 {
  margin:0 0 6px;
  font-size:14px;
  font-weight:700;
  color:var(--mg-text-1);
}
.step-content ul {
  margin:0;
  padding-left:18px;
  color:var(--mg-text-2);
  font-size:13px;
  line-height:1.6;
}
.scope-group {
  margin-top:6px;
}
.scope-label {
  font-size:12.5px;
  color:var(--mg-text-2);
  margin-bottom:4px;
}
.scope-tags {
  display:flex;
  flex-wrap:wrap;
  gap:6px;
}
.scope-tags code {
  padding:2px 7px;
  border-radius:6px;
  background:var(--mg-bg-surface);
  border:1px solid var(--mg-brand-soft-border);
  font-size:12px;
  color:var(--mg-text-2);
}
</style>
