<script setup lang="ts">
import type { Locale } from '../composables/i18n'
import { t } from '../composables/i18n'
import type { DensityMode } from '../composables/uiDensity'
import type { BillingSummary, TenantCandidate } from '../api/auth'

defineProps<{
  isLoggedIn: boolean
  userMenuOpen: boolean
  displayName: () => string
  displayAvatar: () => string | null
  displayAvatarText: () => string
  handleAvatarError: (ev: Event) => void
  maskedPhone: () => string | null
  accountTierLabel: string
  locale: Locale
  availableTenants: TenantCandidate[]
  isEnterpriseTenant: (tenant: TenantCandidate) => boolean
  canAccessAdmin: (tenant: TenantCandidate) => boolean
  canCreateOrganization: boolean
  canUpgradePlan: boolean
  switchingTenant: boolean
  adminSsoStarting: boolean
  getTenantId: () => string | null
  handleSwitchTenant: (id: string) => void
  openAdminConsole: (id: string) => void
  openCreateOrganization: () => void
  openBilling: () => void
  openProfileEditor: () => void
  openTokenUsagePage: () => void
  openPersonalization: () => void
  openCapabilityPreferencesPage: () => void
  openSettingsPanel: () => void
  logout: () => void
  openLogin: () => void
  toggleUserMenu: () => void
  isCompact: boolean
  setDensity: (mode: DensityMode) => void
  quotaTotal: number
  quotaRemaining: number
  quotaUsedPercent: number
  quotaTotalLabel: string
  quotaUsedPercentLabel: string
  billingSummary: BillingSummary | null
  billingSummaryLoading: boolean
  billingSummaryLoaded: boolean
  formatExactTokenAmount: (n: number, locale: 'zh' | 'en') => string
  formatTokenCount: (n: number) => string
  userProfileOrgName: string | null
  isDesktop: boolean
}>()
const emit = defineEmits<{
  (e: 'close'): void
}>()
</script>

<template>
  <div class="mg-side-foot" data-user-menu>
    <div
      v-if="isLoggedIn"
      class="mg-side-account"
      @click.stop="toggleUserMenu"
    >
      <div class="mg-side-avatar">
        <img v-if="displayAvatar()" :src="displayAvatar() ?? undefined" alt="" class="h-full w-full object-cover" @error="handleAvatarError" />
        <span v-else>{{ displayAvatarText() }}</span>
      </div>
      <div class="flex-1 min-w-0">
        <div class="mg-side-foot-name truncate">{{ displayName() }}</div>
        <div v-if="accountTierLabel" class="mg-side-foot-meta truncate">
          {{ accountTierLabel }}
        </div>
      </div>
      <svg class="mg-side-chev h-3 w-3" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
    </div>
    <div v-else class="mg-side-account" @click="openLogin">
      <div class="mg-side-avatar mg-side-avatar--empty">?</div>
      <div class="mg-side-foot-name">{{ t('app.sidebar.login_register') }}</div>
    </div>

    <!-- User Menu Popup -->
    <div
      v-if="userMenuOpen && isLoggedIn"
      class="fixed bottom-20 left-4 z-[80] w-[360px] max-w-[calc(100vw-2rem)] rounded-2xl border mg-border-line mg-surface-bg mg-floating-shadow p-3 text-sm mg-text-2 animate-in fade-in slide-in-from-bottom-2 duration-200"
    >
      <div class="flex items-center gap-3 px-2 pb-3 pt-1">
        <div class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-xl mg-brand-solid font-bold mg-on-brand">
          <img v-if="displayAvatar()" :src="displayAvatar() ?? undefined" alt="" class="h-full w-full object-cover" @error="handleAvatarError" />
          <span v-else>{{ displayAvatarText() }}</span>
        </div>
        <div class="min-w-0 flex-1">
          <div class="truncate font-semibold mg-text-1">{{ displayName() }}</div>
          <div v-if="maskedPhone() || accountTierLabel" class="mt-0.5 text-xs mg-text-3">
            {{ maskedPhone() || accountTierLabel }}
            <span v-if="maskedPhone() && accountTierLabel" class="mx-1 mg-text-4">·</span>
            <span v-if="maskedPhone() && accountTierLabel">{{ accountTierLabel }}</span>
          </div>
        </div>
        <button
           type="button"
           class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg mg-text-3 transition-colors mg-hover-subtle mg-hover-text-1"
           :aria-label="t('ui.edit_profile')"
           :title="t('ui.edit_profile')"
           @click.stop="openProfileEditor"
         >
           <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
             <path d="M12 20h9"/>
             <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>
           </svg>
         </button>
       </div>

       <div class="mb-3 rounded-xl mg-surface-subtle px-3 py-3">
         <div class="flex items-start justify-between gap-3">
           <div>
             <div class="text-[11px] font-medium mg-text-3">{{ t('ui.quota_remaining') }}</div>
             <div v-if="billingSummary" class="mt-1 text-xl font-bold mg-text-1" :title="`${formatExactTokenAmount(quotaRemaining, locale)} Token`">
               {{ formatTokenCount(quotaRemaining) }}
             </div>
             <div v-else-if="billingSummaryLoading || !billingSummaryLoaded" class="mt-2 h-6 w-20 animate-pulse rounded mg-inset"></div>
             <div v-else class="mt-1 text-sm font-medium mg-text-3">{{ t('ui.quota_unavailable') }}</div>
           </div>
           <div v-if="billingSummary" class="text-right text-[11px] leading-5 mg-text-3">
             <div :title="`${formatExactTokenAmount(quotaTotal, locale)} Token`">{{ quotaTotalLabel }} {{ formatTokenCount(quotaTotal) }}</div>
             <div>{{ t('ui.quota_used') }} {{ quotaUsedPercentLabel }}%</div>
           </div>
         </div>
         <div class="mt-3 h-1.5 overflow-hidden rounded-full mg-inset" :aria-label="t('ui.quota_usage_progress')">
           <div
             class="h-full rounded-full mg-brand-solid transition-all duration-300"
             :style="{ width: `${quotaUsedPercent}%` }"
           ></div>
         </div>
         <button
           type="button"
           class="mt-2 flex min-h-[32px] w-full items-center justify-between text-xs font-medium mg-text-2 transition-colors mg-hover-text-1"
           @click="openTokenUsagePage"
         >
           <span>{{ t('ui.view_usage_history') }}</span>
           <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
             <path d="m9 18 6-6-6-6"/>
           </svg>
         </button>
       </div>

       <div class="px-1 py-1">
         <div class="mb-1 text-[10px] font-bold mg-text-3 uppercase tracking-widest">{{ locale === 'zh' ? '组织' : 'Organization' }}</div>
         <div v-if="availableTenants.length" class="space-y-1 max-h-40 overflow-auto pr-1">
           <div
             v-for="tenant in availableTenants"
             :key="tenant.tenantId"
             class="flex min-h-[48px] w-full items-center gap-1 rounded-xl px-2 transition-colors"
             :class="tenant.tenantId === getTenantId() ? 'mg-brand-soft mg-brand-text' : 'mg-hover-subtle mg-text-2'"
           >
             <button
               type="button"
               class="min-w-0 flex-1 px-1 py-2 text-left leading-5 disabled:cursor-wait disabled:opacity-60"
               :disabled="switchingTenant || adminSsoStarting"
               @click="handleSwitchTenant(tenant.tenantId)"
             >
               <span class="block whitespace-normal break-words font-medium">{{ tenant.orgName || tenant.tenantId }}</span>
               <span v-if="isEnterpriseTenant(tenant)" class="mt-0.5 block text-[11px] font-normal mg-text-3">
                 {{ t('ui.enterprise_space') }}
               </span>
             </button>
             <button
               v-if="canAccessAdmin(tenant)"
               type="button"
               class="flex min-h-9 shrink-0 items-center gap-1 rounded-lg px-2 text-xs font-medium mg-text-3 transition-colors mg-hover-surface mg-hover-brand-text disabled:cursor-wait disabled:opacity-50"
               :aria-label="t('ui.enter_tenant_admin', { org: tenant.orgName || tenant.tenantId })"
               :title="t('ui.enter_tenant_admin', { org: tenant.orgName || tenant.tenantId })"
               :disabled="switchingTenant || adminSsoStarting"
               @click.stop="openAdminConsole(tenant.tenantId)"
             >
               <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                 <rect x="3" y="4" width="18" height="14" rx="2"/>
                 <path d="M8 21h8M12 18v3M7 9h4M7 13h7"/>
               </svg>
               <span>{{ t('ui.admin_short') }}</span>
             </button>
           </div>
         </div>
         <div v-else class="rounded-xl mg-brand-soft px-3 py-2.5 font-medium mg-brand-text">
           {{ userProfileOrgName || t('ui.personal_space') }}
         </div>
         <button
           v-if="canCreateOrganization"
           type="button"
           class="mt-1 flex min-h-[40px] w-full items-center gap-2 rounded-xl px-3 text-left font-medium mg-brand-text transition-colors mg-hover-brand-soft"
           @click="openCreateOrganization"
         >
           <svg class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
             <path d="M12 5v14M5 12h14"/>
           </svg>
           {{ t('ui.create_enterprise') }}
         </button>
       </div>
       <button v-if="canUpgradePlan" @click="openBilling" class="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle">
         <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/></svg>
         {{ t('app.account.upgrade') }}
       </button>
       <button class="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle" @click="openProfileEditor">
         <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
           <path d="M20 21a8 8 0 0 0-16 0"/>
           <circle cx="12" cy="7" r="4"/>
         </svg>
         {{ t('ui.edit_profile') }}
       </button>
      <button
        type="button"
        class="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle"
        :aria-pressed="isCompact"
        @click="setDensity(isCompact ? 'comfortable' : 'compact')"
      >
        <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path v-if="isCompact" d="M4 7h16M4 12h16M4 17h16" />
          <path v-else d="M4 5h16M4 12h16M4 19h16" />
        </svg>
        <span class="flex-1">{{ t('ui.density') }}</span>
        <span class="text-xs font-medium mg-text-3">
          {{ t(isCompact ? 'ui.density.compact' : 'ui.density.comfortable') }}
        </span>
      </button>
      <button class="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle" @click="openPersonalization">
        <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/>
          <circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/>
          <circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/>
          <circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/>
          <path d="M12 22a10 10 0 1 1 10-10c0 2.2-1.8 4-4 4h-1.8a1.8 1.8 0 0 0-1.4 3l.2.3A1.7 1.7 0 0 1 13.6 22Z"/>
        </svg>
        {{ t('app.account.personalization') }}
      </button>
      <button class="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle" @click="openCapabilityPreferencesPage">
        <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <path d="M4 6h8"/><path d="M20 6h-4"/><path d="M4 12h4"/><path d="M14 12h6"/><path d="M4 18h8"/><path d="M20 18h-4"/>
          <circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="16" cy="18" r="2"/>
        </svg>
        {{ t('app.account.preferences') }}
      </button>
      <button
        v-if="isDesktop"
        class="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left transition-colors mg-hover-subtle"
        @click="openSettingsPanel"
      >
        <svg class="h-4 w-4 shrink-0 mg-text-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <circle cx="12" cy="12" r="3"/>
          <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 .6 1.7 1.7 0 0 0-.4 1.1V21h-4v-.09A1.7 1.7 0 0 0 8.6 19.4a1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-.6-1 1.7 1.7 0 0 0-1.1-.4H3v-4h.09A1.7 1.7 0 0 0 4.6 8.6a1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-.6 1.7 1.7 0 0 0 .4-1.1V3h4v.09A1.7 1.7 0 0 0 15.4 4.6a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.4 9c.18.37.39.7.6 1 .26.35.4.77.4 1.2v1.6c0 .43-.14.85-.4 1.2-.21.3-.42.63-.6 1Z"/>
        </svg>
        {{ t('app.account.settings') }}
      </button>
      <div class="h-px mg-surface-subtle my-2"></div>
      <button class="w-full rounded-xl px-3 py-2.5 text-left font-medium mg-danger-text transition-colors mg-danger-hover" @click="logout">
        {{ t('app.account.logout') }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.mg-surface-bg { background: var(--mg-bg-surface); }
.mg-surface-subtle { background: var(--mg-bg-subtle); }
.mg-inset { background: var(--mg-bg-inset); }
.mg-border-line { border-color: var(--mg-border); }
.mg-on-brand { color: var(--mg-text-on-brand); }
.mg-brand-text { color: var(--mg-brand-text); }
.mg-danger-text { color: var(--mg-danger-text); }
.mg-hover-text-1:hover { color: var(--mg-text-1); }
.mg-hover-brand-text:hover { color: var(--mg-brand-text); }
.mg-brand-solid { background: var(--mg-brand); color: var(--mg-text-on-brand); }
.mg-brand-soft { background: var(--mg-brand-soft); color: var(--mg-brand-text); }
.mg-hover-brand-soft:hover { background: var(--mg-brand-soft); }
.mg-hover-subtle:hover { background: var(--mg-bg-subtle); }
.mg-hover-surface:hover { background: var(--mg-bg-surface-hover); }
.mg-danger-hover:hover { background: var(--mg-danger-bg); color: var(--mg-danger-text); }
.mg-floating-shadow { box-shadow: var(--mg-shadow-floating); }
</style>
