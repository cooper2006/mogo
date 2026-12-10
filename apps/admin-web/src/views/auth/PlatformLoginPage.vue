<template>
  <div class="login-page">
    <div class="login-panel">
      <div class="login-copy">
        <img class="login-logo" :src="brandLogo" alt="墨攻" />
        <h1>{{ t('平台控制台') }}</h1>
        <p>{{ t('仅平台超级管理员可访问，用于管理各企业租户的生命周期。') }}</p>
      </div>

      <n-card class="login-card" :bordered="false">
        <n-form label-placement="top" @submit.prevent="handleLogin">
          <n-form-item :label="t('管理员账号')">
            <n-input v-model:value="form.username" :placeholder="t('请输入账号')" @keydown.enter.prevent="handleLogin" />
          </n-form-item>
          <n-form-item :label="t('密码')">
            <n-input
              v-model:value="form.password"
              type="password"
              show-password-on="click"
              :placeholder="t('输入密码')"
              @keydown.enter.prevent="handleLogin"
            />
          </n-form-item>
          <n-space vertical :size="14">
            <n-button block type="primary" size="large" :loading="loading" attr-type="submit">
              {{ t('平台管理员登录') }}
            </n-button>
            <n-button block quaternary size="small" @click="router.push('/login')">
              {{ t('返回') }}
            </n-button>
          </n-space>
        </n-form>
      </n-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import { useMessage } from 'naive-ui';
import { login } from '@/api/auth';
import { PLATFORM_TENANT_ID, useAuthStore } from '@/stores/auth';
import { t } from '@/composables/i18n';

const brandLogo = `${import.meta.env.BASE_URL}favicon.svg`;

const router = useRouter();
const message = useMessage();
const authStore = useAuthStore();
const loading = ref(false);
const form = reactive({
  username: '',
  password: '',
});

async function handleLogin() {
  loading.value = true;
  try {
    const result = await login({ ...form, tenantId: PLATFORM_TENANT_ID });
    if ('requiresTenantSelection' in result && result.requiresTenantSelection) {
      message.error(t('平台管理员登录失败'));
      return;
    }
    authStore.login(result);
    message.success(t('登录成功'));
    router.push('/platform/tenants');
  } catch (error) {
    console.error(error);
    message.error(t('登录失败，请检查账号密码或 admin-api 是否已启动'));
  } finally {
    loading.value = false;
  }
}
</script>

<style scoped>
/* design-token-ignore: 品牌蓝面板是刻意保留的登录页视觉，不随主题变化 */
.login-page {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 32px;
}

.login-panel {
  display: grid;
  grid-template-columns: 1.1fr 420px;
  gap: 28px;
  width: min(1100px, 100%);
}

.login-copy {
  padding: 38px;
  border-radius: 28px;
  /* 品牌蓝面板：底色即品牌图标 #366aff（与图标方块同色，图标融进背景），仅远端极轻下沉两档保文字对比度 */
  background: linear-gradient(160deg, #366aff 0%, #366aff 42%, #2f57e2 82%, #2b4ed4 100%);
  color: #fff;
  box-shadow: var(--mg-shadow-hero);
}

.login-logo {
  display: block;
  width: 88px;
  height: 88px;
  /* 底色与品牌图标同色，不加投影，避免图标方块周围出现暗晕 */
}

.login-copy h1 {
  margin: 16px 0 14px;
  font-size: 42px;
  line-height: 1.08;
}

.login-copy p {
  margin: 0;
  font-size: 16px;
  line-height: 1.7;
  color: #fff;
}

.login-card {
  border-radius: 28px;
  box-shadow: var(--mg-shadow-hero);
}

@media (max-width: 980px) {
  .login-panel {
    grid-template-columns: 1fr;
  }

  .login-copy h1 {
    font-size: 34px;
  }
}
</style>
