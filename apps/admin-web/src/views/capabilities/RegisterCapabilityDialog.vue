<script setup lang="ts">
import { ref, watch } from 'vue';
import {
  NModal, NForm, NFormItem, NInput, NSelect, NSpace, NButton, NAlert, NCheckbox, useMessage
} from 'naive-ui';
import { t } from '@/composables/i18n';
import { registerCapability, type CapabilityRegisterPayload } from '@/api/capabilities';

const props = defineProps<{ show: boolean }>();
const emit = defineEmits<{ 'update:show': [boolean]; registered: [] }>();

const loading = ref(false);
const message = useMessage();

const form = ref<CapabilityRegisterPayload>({
  name: '',
  endpoint: '',
  method: 'GET',
  kind: 'rest',
  owner_role: '',
  a2a_exposed: false,
  state: 'active',
  contract: { input: {}, output: {}, errors: {}, sla: {} },
});

const methodOptions = [
  { label: 'GET', value: 'GET' },
  { label: 'POST', value: 'POST' },
  { label: 'PUT', value: 'PUT' },
  { label: 'DELETE', value: 'DELETE' },
  { label: 'PATCH', value: 'PATCH' },
];

const kindOptions = [
  { label: 'REST', value: 'rest' },
  { label: 'MCP', value: 'mcp' },
  { label: 'Tool', value: 'tool' },
  { label: 'Connector', value: 'connector' },
];

watch(() => props.show, (v) => {
  if (v) {
    form.value = {
      name: '', endpoint: '', method: 'GET', kind: 'rest',
      owner_role: '', a2a_exposed: false, state: 'active',
      contract: { input: {}, output: {}, errors: {}, sla: {} },
    };
  }
});

async function submit() {
  if (!form.value.endpoint.trim()) {
    message.error(t('端点URL不能为空'));
    return;
  }
  if (!form.value.name.trim()) {
    message.error(t('资产名称不能为空'));
    return;
  }
  loading.value = true;
  try {
    await registerCapability(form.value);
    message.success(t('注册成功'));
    emit('registered');
    emit('update:show', false);
  } catch (e: any) {
    message.error(e?.response?.data?.detail || t('注册失败'));
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <NModal
    :show="show"
    preset="card"
    :title="t('注册能力资产')"
    style="width:560px"
    @update:show="(v: boolean) => emit('update:show', v)"
  >
    <NForm label-placement="top">
      <NFormItem :label="t('资产名称')">
        <NInput v-model:value="form.name" :placeholder="t('请输入资产名称')" />
      </NFormItem>
      <NFormItem :label="t('端点URL')">
        <NInput v-model:value="form.endpoint" :placeholder="t('例如 https://api.example.com/v1/resource')" />
      </NFormItem>
      <NSpace>
        <NFormItem :label="t('HTTP方法')">
          <NSelect v-model:value="form.method" :options="methodOptions" style="width:120px" />
        </NFormItem>
        <NFormItem :label="t('资产类型')">
          <NSelect v-model:value="form.kind" :options="kindOptions" style="width:120px" />
        </NFormItem>
      </NSpace>
      <NFormItem :label="t('责任人角色')">
        <NInput v-model:value="form.owner_role" :placeholder="t('例：财务主管、运营总监')" />
      </NFormItem>
      <NFormItem :label="t('契约定义（四段JSON，可留空）')">
        <div style="display:flex;flex-direction:column;gap:8px">
          <NInput v-model:value="(form.contract as any).input" type="textarea" :rows="2" placeholder='{"param_name": "description"}' />
          <NInput v-model:value="(form.contract as any).output" type="textarea" :rows="2" placeholder='{"field": "schema"}' />
          <NInput v-model:value="(form.contract as any).errors" type="textarea" :rows="2" placeholder='{"error_code": "reason"}' />
          <NInput v-model:value="(form.contract as any).sla" type="textarea" :rows="2" placeholder='{"latency_ms": "上限", "availability": "百分比"}' />
        </div>
        <div class="mg-hint">{{ t('契约四段：input / output / errors / sla（均为空对象即可）') }}</div>
      </NFormItem>
      <NFormItem>
        <NSpace align="center">
          <NCheckbox v-model:checked="form.a2a_exposed" />
          <span>{{ t('暴露给A2A网关（AgentCard）') }}</span>
        </NSpace>
      </NFormItem>
    </NForm>
    <NAlert type="info" style="margin-bottom:12px" :title="t('提示')" size="small">
      {{ t('手动注册适用于无法自动发现的非标准能力。已注册的同端点将覆盖更新。') }}
    </NAlert>
    <template #footer>
      <NSpace justify="space-between">
        <NButton @click="emit('update:show', false)">{{ t('取消') }}</NButton>
        <NButton type="primary" :loading="loading" @click="submit">
          <template #icon><span aria-hidden="true"><svg viewBox="0 0 24 24" width="14" height="14"><path d="M12 3v12m0 0l-4-4m4 4l4-4M5 18h14" stroke="currentColor" stroke-width="2" fill="none"/></svg></span></template>
          {{ t('注册') }}
        </NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.mg-hint {
  font-size: var(--mg-font-size-xs);
  color: var(--mg-text-3);
  margin-top: 4px;
}
</style>
