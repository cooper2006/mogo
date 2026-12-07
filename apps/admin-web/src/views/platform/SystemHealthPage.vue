<template>
  <div class="health-page">
    <n-card class="health-card" :bordered="false">
      <div class="page-head">
        <div>
          <p>{{ t('查看平台核心依赖服务的实时状态。') }}</p>
        </div>
        <n-button secondary :loading="loading" @click="loadHealth">{{ t('刷新') }}</n-button>
      </div>

      <n-spin :show="loading">
        <n-list v-if="services.length" class="service-list">
          <n-list-item v-for="service in services" :key="service.key">
            <n-space justify="space-between" align="center" style="width: 100%">
              <span class="service-copy">
                <strong>{{ service.label }}</strong>
                <small>{{ service.message }}</small>
              </span>
              <n-space :size="8" align="center">
                <n-tag v-if="service.core" size="small" round :bordered="false">{{ t('核心服务') }}</n-tag>
                <span class="mg-status" :class="service.ok ? 'mg-status--success' : 'mg-status--danger'">
                  {{ service.ok ? t('正常') : t('异常') }}
                </span>
              </n-space>
            </n-space>
          </n-list-item>
        </n-list>

        <div v-else class="empty-state">{{ t('暂无服务状态') }}</div>
      </n-spin>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useMessage } from 'naive-ui';
import axios from 'axios';
import { fetchSystemHealth, type SystemHealthService } from '@/api/platform';
import { t } from '@/composables/i18n';

const message = useMessage();
const loading = ref(false);
const services = ref<SystemHealthService[]>([]);

function parseError(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) return String(error.response?.data?.detail || error.message || fallback);
  return fallback;
}

async function loadHealth() {
  loading.value = true;
  try {
    services.value = await fetchSystemHealth();
  } catch (error) {
    message.error(parseError(error, t('加载失败')));
  } finally {
    loading.value = false;
  }
}

onMounted(loadHealth);
</script>

<style scoped>
.health-page {
  padding: var(--mg-page-padding-y) var(--mg-page-padding-x);
}

.health-card {
  border-radius: 18px;
  box-shadow: var(--mg-shadow-dialog);
}

/* 页面标题由布局顶部头部统一渲染：这里只保留一行说明 + 页面级操作 */
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.page-head p {
  margin: 0;
  color: var(--mg-text-2);
  font-size: 12px;
}

.service-copy strong,
.service-copy small {
  display: block;
}

.service-copy strong {
  color: var(--mg-text-1);
  font-size: 14px;
}

.service-copy small {
  margin-top: 4px;
  color: var(--mg-text-2);
  font-size: 12px;
  line-height: 1.5;
}

.empty-state {
  padding: 48px 0;
  color: var(--mg-text-2);
  text-align: center;
}
</style>
