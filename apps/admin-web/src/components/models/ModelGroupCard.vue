<script setup lang="ts">
import {manageLink} from '@/access/links'
import {accessLink} from '@/access/session'
import {can} from '@/access/session'
import { computed } from 'vue';
import { t } from '@/composables/i18n';
import adminProductUiExtension from '@mogo-admin-product-extension';
import type { ModelGroupItem, ModelInstanceItem, ModelProviderItem } from '@/api/models';
import { capabilityLabel } from './capabilityLabels';
import { providerLabel } from './providerLabels';
import UsageAccessButton from '@/components/resources/UsageAccessButton.vue';

const props = defineProps<{ group: ModelGroupItem; models: ModelInstanceItem[]; providers: ModelProviderItem[] }>();
const emit = defineEmits<{ (event: 'edit'): void; (event: 'add'): void; (event: 'access'): void; (event: 'edit-model', model: ModelInstanceItem): void }>();
const modelGroupAccessExtension = adminProductUiExtension.modelGroupAccess;
const provider = computed(() => props.providers.find((item) => item.id === props.group.providerId));
</script>

<template>
  <section class="model-group-card mg-grid-card" :class="{ 'is-disabled': group.status === 'disabled' }">
    <div class="group-head">
      <span class="group-badge">{{ t('modelGroup.badge') }}</span>
      <span class="group-count">{{ group.status === 'disabled' ? `${t('modelGroup.disabled')} · ` : '' }}{{ t('modelGroup.count', { count: models.length }) }}</span>
    </div>
    <h3>{{ group.name }}</h3>
    <p class="group-provider">{{ providerLabel(provider) }} · {{ group.baseUrl }}</p>
    <div class="group-models">
      <button v-for="model in models" :key="model.id" type="button" class="group-model" :disabled="!can('instances','edit',model.id)" @click="emit('edit-model', model)">
        <span><strong>{{ model.displayName }}</strong><small>{{ model.modelName }}</small></span>
        <span class="model-capabilities">{{ model.capabilities.map(capabilityLabel).join(' · ') }}</span>
      </button>
      <p v-if="!models.length" class="group-empty">{{ t('modelGroup.empty') }}</p>
    </div>
    <div class="group-actions">
      <div class="access-icons">
        <UsageAccessButton v-if="modelGroupAccessExtension && can('models','grant',group.id)" :title="t('legacy.access')" @click="emit('access')" />
        <component v-if="group.id && accessLink('models',group.id)" :is="manageLink('models',group.id)"/>
      </div>
      <div class="group-buttons">
        <n-button v-if="can('models','edit',group.id)" size="small" secondary @click="emit('edit')">{{ t('modelGroup.settings') }}</n-button>
        <n-button v-if="can('models','create',group.id)" size="small" type="primary" secondary @click="emit('add')">{{ t('modelGroup.addModel') }}</n-button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.model-group-card { min-height: var(--mg-density-card-min-height); padding: var(--mg-density-card-padding); display: flex; flex-direction: column; gap: var(--mg-density-card-gap); }
.group-head, .group-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.group-badge { padding: 3px 8px; border-radius: 5px; color: var(--mg-brand-text); background: var(--mg-brand-soft); font-size: 11px; font-weight: 700; }
.group-count, .group-provider, .group-empty { color: var(--mg-text-3); font-size: 12px; }
h3 { margin: 0; color: var(--mg-text-1); font-size: 16px; }
.group-provider { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin: 0; }
.group-models { display: grid; gap: 5px; max-height: 165px; overflow: auto; }
.group-model { width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px; border: 1px solid var(--mg-border); border-radius: 7px; background: var(--mg-bg-surface); color: var(--mg-text-2); text-align: left; cursor: pointer; }
.group-model:hover { border-color: var(--mg-brand); }
.group-model strong, .group-model small { display: block; }
.group-model small { color: var(--mg-text-3); font-size: 11px; }
.model-capabilities { color: var(--mg-text-3); font-size: 11px; white-space: nowrap; }
.group-actions { margin-top: auto; }
.access-icons, .group-buttons { display: inline-flex; align-items: center; gap: 6px; }
</style>
