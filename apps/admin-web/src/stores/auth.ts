import { defineStore } from 'pinia';
import axios from 'axios';
import { exchangeSsoToken, fetchCurrentProfile, logout as logoutApi } from '@/api/auth';

export interface AdminProfile {
  name: string;
  roleName: string;
  orgName: string;
  /** 后端用户文档字段 ``group_code``（system_admin 等分组）；``/auth/me`` 当前未回传，故为可选。 */
  groupCode?: string;
  username?: string;
  email?: string;
  phone?: string;
  avatarUrl?: string;
  avatarUpdatedAt?: string;
  lastLoginAt?: string;
  tenantId?: string;
  mainId?: string;
  isSystemOperator?: boolean;
}

interface AuthState {
  token: string;
  profile: AdminProfile | null;
  initialized: boolean;
}

const STORAGE_KEY = 'askai-admin-auth';

/** Reserved platform tenant_id; mirrors ``PLATFORM_TENANT_ID`` in admin-api. */
export const PLATFORM_TENANT_ID = '__platform__';
let sessionEpoch = 0;

function readState(): AuthState {
  if (typeof window === 'undefined') {
    return { token: '', profile: null, initialized: false };
  }
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return { token: '', profile: null, initialized: false };
  }
  try {
    const parsed = JSON.parse(raw) as Partial<AuthState>;
    return {
      token: parsed.token || '',
      profile: parsed.profile || null,
      initialized: false,
    };
  } catch {
    return { token: '', profile: null, initialized: false };
  }
}

function persistState(state: Pick<AuthState, 'token' | 'profile'>) {
  if (typeof window === 'undefined') {
    return;
  }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}

export const useAuthStore = defineStore('auth', {
  state: (): AuthState => readState(),
  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    isPlatformAdmin: (state) => state.profile?.tenantId === PLATFORM_TENANT_ID,
  },
  actions: {
    clearSession() {
      sessionEpoch += 1;
      this.token = '';
      this.profile = null;
      this.initialized = true;
      persistState({ token: '', profile: null });
    },
    login(payload: Pick<AuthState, 'token' | 'profile'>) {
      sessionEpoch += 1;
      this.token = payload.token;
      this.profile = payload.profile;
      this.initialized = true;
      persistState({ token: this.token, profile: this.profile });
    },
    setProfile(profile: AdminProfile) {
      this.profile = profile;
      persistState({ token: this.token, profile: this.profile });
    },
    async initializeSession() {
      let epoch = sessionEpoch;
      // 022 FR-14（T031）：SSO 令牌不再从 URL 查询串读取。
      // user-web 用 window.open(url, '_blank', 'state=...') 传入，落在
      // window.history.state 中 —— 不进地址栏、不进浏览器历史、不进访问日志。
      if (typeof window !== 'undefined') {
        const state = window.history.state as { ssoToken?: string } | null;
        const ssoToken = typeof state?.ssoToken === 'string' ? state.ssoToken.trim() : '';
        if (ssoToken) {
          // 立即清掉，保证令牌只被消费一次；即使下方换票失败也不残留。
          window.history.replaceState({}, '');
          try {
            const result = await exchangeSsoToken(ssoToken);
            if (epoch !== sessionEpoch) return;
            sessionEpoch += 1;
            epoch = sessionEpoch;
            this.token = result.accessToken;
            this.profile = null;
            this.initialized = false;
            persistState({ token: this.token, profile: null });
          } catch (error) {
            // 换票失败（过期 / 已使用 / 账号停用）→ 回到登录页，不猜测。
            this.clearSession();
            console.warn('[auth] SSO exchange failed:', (error as Error)?.message || error);
          }
        }
      }

      if (this.initialized) {
        return;
      }
      if (!this.token) {
        this.initialized = true;
        return;
      }
      try {
        const profile = await fetchCurrentProfile();
        if (epoch === sessionEpoch) this.applyProfile(profile);
      } catch (error) {
        if (epoch === sessionEpoch) this.handleProfileFailure(error);
      } finally {
        if (epoch === sessionEpoch) this.finishInitialization();
      }
    },
    /** 写入 profile；字段映射与远端 /auth/me 保持一致。 */
    applyProfile(profile: Awaited<ReturnType<typeof fetchCurrentProfile>>) {
      this.setProfile({
        name: profile.name,
        roleName: profile.roleName,
        orgName: profile.orgName,
        groupCode: profile.groupCode,
        username: profile.username,
        email: profile.email,
        phone: profile.phone,
        avatarUrl: profile.avatarUrl,
        avatarUpdatedAt: profile.avatarUpdatedAt,
        lastLoginAt: profile.lastLoginAt,
        tenantId: profile.tenantId,
        mainId: profile.mainId,
        isSystemOperator: profile.isSystemOperator,
      });
    },
    /** 仅真实鉴权失败（401/403）清会话；网络抖动 / 5xx 保留本地登录态。 */
    handleProfileFailure(error: unknown) {
      if (!axios.isAxiosError(error)) return;
      const status = error.response?.status;
      if (status === 401 || status === 403) this.clearSession();
    },
    finishInitialization() {
      this.initialized = true;
      persistState({ token: this.token, profile: this.profile });
    },
    async logout() {
      const epoch = sessionEpoch;
      if (this.token) {
        try {
          await logoutApi();
        } catch {
          // Ignore remote logout failures and still clear local state.
        }
        if (epoch !== sessionEpoch) return;
      }
      this.clearSession();
    },
  },
});
