<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { loginWithPassword, selectTenantAndLogin, type TenantCandidate, type UserProfile } from '../../api/auth'
import { recoveredLogin } from '../../composables/passwordRecovery'
import { takeEnrolledLogin } from '../../api/accountPassword'
import { capabilities } from '../../platform'
import { t } from '../../composables/i18n'
import SsoConnectorButtons from './SsoConnectorButtons.vue'

const props = defineProps<{
  suggestedUsername?: string
  challengeToken?: string
  tenantCandidates?: TenantCandidate[]
}>()

const emit = defineEmits<{
  (event: 'busy', value: boolean): void
  (event: 'login-success', payload: { token: string; username: string; profile?: UserProfile; sso?: boolean }): void
}>()

const username = ref(takeEnrolledLogin())
const password = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)
const activeChallengeToken = ref('')
const activeTenantCandidates = ref<TenantCandidate[]>([])
const selectedTenantId = ref('')
const pendingSelection = computed(() => Boolean(activeChallengeToken.value) && activeTenantCandidates.value.length > 0)
const allowPasswordLogin = ref(true)
const ssoBusy = ref(false)
const hasRecovery = ref(false)
watch(() => isSubmitting.value || ssoBusy.value, busy => emit('busy', busy), { flush: 'sync' })
watch(recoveredLogin, value => {
  if (!value) return
  username.value = value
  password.value = activeChallengeToken.value = selectedTenantId.value = errorMessage.value = ''
  activeTenantCandidates.value = []
  recoveredLogin.value = ''
}, { immediate: true })

watch(
  () => props.suggestedUsername,
  (value) => {
    if (!username.value) username.value = value || ''
  },
  { immediate: true },
)

// 029：门户 SSO 多租户——外部传入选租户挑战时，直接进入"只选组织"状态
// （免二次输密码）。挑战被清空（弹窗关闭 / 登录成功后）时同步复位，避免污染下次普通登录。
watch(
  () => [props.challengeToken, props.tenantCandidates] as const,
  () => {
    const token = props.challengeToken
    const candidates = props.tenantCandidates
    if (token && (candidates?.length ?? 0) > 0) {
      activeChallengeToken.value = token
      activeTenantCandidates.value = candidates || []
      selectedTenantId.value = activeTenantCandidates.value[0]?.tenantId || ''
      errorMessage.value = ''
    } else {
      activeChallengeToken.value = ''
      activeTenantCandidates.value = []
      selectedTenantId.value = ''
    }
  },
  { immediate: true },
)

function resetError() {
  errorMessage.value = ''
}

async function submit() {
  if (!allowPasswordLogin.value || ssoBusy.value || isSubmitting.value) return
  resetError()
  const normalizedUsername = username.value.trim()
  if (!normalizedUsername) {
    errorMessage.value = t('login.username_empty')
    return
  }
  if (!password.value) {
    errorMessage.value = t('login.password_empty')
    return
  }

  isSubmitting.value = true
  const result = pendingSelection.value
    ? await selectTenantAndLogin(activeChallengeToken.value, selectedTenantId.value)
    : await loginWithPassword(normalizedUsername, password.value)
  isSubmitting.value = false

  if (result.requiresTenantSelection) {
    activeChallengeToken.value = result.challengeToken || ''
    activeTenantCandidates.value = result.tenantCandidates || []
    selectedTenantId.value = activeTenantCandidates.value[0]?.tenantId || ''
    errorMessage.value = result.message || t('api.auth.select_org')
    return
  }
  if (!result.ok || !result.token) {
    errorMessage.value = result.message || t('api.auth.login_failed')
    return
  }
  emit('login-success', { token: result.token, username: normalizedUsername, profile: result.profile })
}
</script>

<template>
  <form class="space-y-4" @submit.prevent="submit">
    <template v-if="allowPasswordLogin">
    <div class="space-y-2">
      <label for="mogo-login-username" class="text-sm font-medium text-slate-700">{{ t('login.username_label') }}</label>
      <input
        id="mogo-login-username"
        v-model="username"
        type="text"
        autocomplete="username"
        class="min-h-[44px] w-full rounded-2xl border border-slate-200 px-4 text-slate-900 outline-none transition-colors focus:border-slate-400 focus-visible:ring-2 focus-visible:ring-slate-200"
        :placeholder="t('login.username_placeholder')"
        :disabled="pendingSelection"
        @input="resetError"
      />
    </div>

    <div class="space-y-2">
      <label for="mogo-login-password" class="text-sm font-medium text-slate-700">{{ t('login.password_label') }}</label>
      <input
        id="mogo-login-password"
        v-model="password"
        type="password"
        autocomplete="current-password"
        class="min-h-[44px] w-full rounded-2xl border border-slate-200 px-4 text-slate-900 outline-none transition-colors focus:border-slate-400 focus-visible:ring-2 focus-visible:ring-slate-200"
        :placeholder="t('login.password_placeholder')"
        :disabled="pendingSelection"
        @input="resetError"
      />
    </div>

    <div v-if="pendingSelection" class="space-y-2">
      <label for="mogo-login-tenant" class="text-sm font-medium text-slate-700">{{ t('login.select_org_label') }}</label>
      <select
        id="mogo-login-tenant"
        v-model="selectedTenantId"
        class="min-h-[44px] w-full rounded-2xl border border-slate-200 px-4 text-slate-900 outline-none focus:border-slate-400 focus-visible:ring-2 focus-visible:ring-slate-200"
        @change="resetError"
      >
        <option v-for="tenant in activeTenantCandidates" :key="tenant.tenantId" :value="tenant.tenantId">
          {{ tenant.orgName || tenant.tenantId }}
        </option>
      </select>
    </div>

    <p v-if="errorMessage" role="alert" class="rounded-2xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
      {{ errorMessage }}
    </p>

    <button
      type="submit"
      class="min-h-[44px] w-full rounded-2xl bg-[var(--mg-brand)] px-4 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[var(--mg-brand-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--mg-brand)]/40 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-70"
      :disabled="isSubmitting || ssoBusy || (pendingSelection && !selectedTenantId)"
    >
      {{ isSubmitting ? t('phase.verifying') : pendingSelection ? t('login.btn_enter_org') : t('login.password_submit') }}
    </button>
    </template>

    <p v-else-if="allowPasswordLogin === false" class="rounded-2xl bg-slate-50 px-3 py-2.5 text-xs leading-5 text-slate-600">
      {{ t('login.sso.password_disabled') }}
    </p>

    <p v-if="!allowPasswordLogin && errorMessage" role="alert" class="rounded-2xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
      {{ errorMessage }}
    </p>

    <SsoConnectorButtons
      :disabled="isSubmitting"
      @busy="ssoBusy = $event"
      @recovery-available="hasRecovery = $event"
      @password-policy="allowPasswordLogin = $event"
      @sso-error="errorMessage = $event"
      @sso-login-success="emit('login-success', { ...$event, sso: true })"
    />

    <p v-if="allowPasswordLogin && (pendingSelection || !hasRecovery)" class="rounded-2xl bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-500">
      {{ pendingSelection ? t('login.multiple_org_notice') : t('login.password_help') }}
    </p>
  </form>
</template>
