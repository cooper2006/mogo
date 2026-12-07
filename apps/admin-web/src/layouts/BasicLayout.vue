<template>
  <n-layout class="app-shell has-background" has-sider position="absolute">
    <n-layout-sider
      bordered
      :collapsed="collapsed"
      collapse-mode="width"
      :collapsed-width="64"
      :width="240"
      class="shell-sider"
      content-style="padding: 16px 8px 14px;"
      style="backdrop-filter: blur(16px);"
    >
      <div class="brand-block" :class="{ compact: collapsed }">
        <img class="brand-logo" :src="mogoLogo" :alt="t('墨攻')" />
        <span v-if="!collapsed" class="brand-name">{{ t('墨攻') }}</span>
      </div>
      <n-menu
        :collapsed="collapsed"
        :collapsed-width="48"
        :collapsed-icon-size="18"
        :indent="16"
        :options="menuOptions"
        :expanded-keys="expandedKeys"
        :value="selectedKey"
        @update:value="handleUpdate"
        @update:expanded-keys="handleExpandedKeysUpdate"
      />
      <div class="sider-footer">
        <n-button tertiary circle @click="toggleSidebar">
          {{ collapsed ? '»' : '«' }}
        </n-button>
      </div>
    </n-layout-sider>

    <n-layout>
      <n-layout-header bordered class="shell-header">
        <div class="header-left">
          <n-button
            v-if="showBackButton"
            quaternary
            class="header-back-pill"
            :title="backButtonTitle"
            :aria-label="backButtonTitle"
            @click="handleBack"
          >
            <span class="header-back-icon" aria-hidden="true">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M19 12H5" />
                <path d="m12 19-7-7 7-7" />
              </svg>
            </span>
            <span>{{ backButtonText }}</span>
          </n-button>
          <div class="header-title-row">
            <div class="header-title">{{ currentRouteTitle }}</div>
            <span v-if="dynamicRouteTag" class="header-type-tag">{{ dynamicRouteTag }}</span>
            <div id="header-title-teleport-target" class="header-title-teleport"></div>
          </div>
        </div>
        <n-space align="center" :size="12">
          <div id="header-actions-teleport-target" class="header-actions-teleport"></div>
          <button class="header-search" type="button" :title="t('全局搜索')" @click="commandPaletteVisible = true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
            </svg>
            <span>{{ t('搜索页面或操作…') }}</span>
            <kbd>⌘ K</kbd>
          </button>
          <n-button
            quaternary
            circle
            class="header-round-button"
            :title="t('信息密度') + ': ' + (isCompact ? t('紧凑') : t('舒适'))"
            @click="toggleDensity"
          >
            <span class="header-icon" aria-hidden="true">
              <svg v-if="isCompact" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <path d="M4 6h16M4 12h16M4 18h16" />
              </svg>
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <path d="M4 5h16M4 12h16M4 19h16" />
              </svg>
            </span>
          </n-button>
          <n-dropdown trigger="click" show-arrow :options="themeOptions" @select="handleThemeSelect">
            <n-button quaternary circle class="header-round-button" :title="`${t('主题')}: ${currentThemeLabel}`">
              <span class="header-icon" aria-hidden="true">
                <svg
                  v-if="activeTheme === 'dark'"
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
                </svg>
                <svg
                  v-else
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2" />
                  <path d="M12 20v2" />
                  <path d="m4.93 4.93 1.41 1.41" />
                  <path d="m17.66 17.66 1.41 1.41" />
                  <path d="M2 12h2" />
                  <path d="M20 12h2" />
                  <path d="m6.34 17.66-1.41 1.41" />
                  <path d="m19.07 4.93-1.41 1.41" />
                </svg>
              </span>
            </n-button>
          </n-dropdown>
          <n-dropdown trigger="click" show-arrow :options="languageOptions" @select="handleLanguageSelect">
            <n-button quaternary circle class="header-round-button" :title="`${t('语言')}: ${currentLanguageLabel}`">
              <span class="header-icon" aria-hidden="true">
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  width="24"
                  height="24"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="m5 8 6 6" />
                  <path d="m4 14 6-6 2-3" />
                  <path d="M2 5h12" />
                  <path d="M7 2h1" />
                  <path d="m22 22-5-10-5 10" />
                  <path d="M14 18h6" />
                </svg>
              </span>
            </n-button>
          </n-dropdown>
          <!-- <n-dropdown trigger="hover" :options="noticeOptions" @select="handleNoticeSelect">
            <n-badge :value="3" :max="99" class="notice-badge">
              <n-button quaternary circle class="header-round-button" :title="t('系统通知')">
                <span class="header-icon" aria-hidden="true">
                  <svg
                    data-v-798ba459=""
                    xmlns="http://www.w3.org/2000/svg"
                    width="24"
                    height="24"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M10.268 21a2 2 0 0 0 3.464 0" />
                    <path
                      d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"
                    />
                  </svg>
                </span>
              </n-button>
            </n-badge>
          </n-dropdown> -->
          <n-dropdown trigger="hover" :options="profileOptions" @select="handleSelect">
            <div class="profile-trigger">
              <span class="header-avatar" :class="{ 'has-image': showProfileAvatar }">
                <img v-if="showProfileAvatar" :key="profileAvatarUrl" :src="profileAvatarUrl" alt="" @error="handleProfileAvatarError" />
                <span v-else>{{ profileInitial }}</span>
              </span>
              <span class="profile-text">
                {{ profileDisplayName }}
              </span>
            </div>
          </n-dropdown>
        </n-space>
      </n-layout-header>

      <n-layout-content>
        <router-view />
      </n-layout-content>
    </n-layout>

    <CommandPalette v-model:visible="commandPaletteVisible" />
  </n-layout>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useMessage } from 'naive-ui';
import { useRoute, useRouter } from 'vue-router';
import { appRoutes } from '@/router/routes';
import { useMenuOptions } from '@/composables/useMenuOptions';
import { useAuthStore } from '@/stores/auth';
import mogoLogo from '@/assets/images/mogo-logo.png';
import { resolveAdminAssetUrlWithVersion } from '@/composables/adminAsset';
import { isLocale, useLocale, t } from '@/composables/i18n';
import { displayAdminName, isMobileLike } from '@/composables/privacy';
import { useTheme, type ThemeMode } from '@/composables/theme';
import { useUiDensity } from '@/composables/uiDensity';
import CommandPalette from '@/components/CommandPalette.vue';

const router = useRouter();
const route = useRoute();
const message = useMessage();
const authStore = useAuthStore();
const collapsed = ref(false);
const dynamicRouteTitle = ref('');
const dynamicRouteTag = ref('');
const { menuOptions, selectedKey, expandedKeys, handleUpdate, handleExpandedKeysUpdate } = useMenuOptions();
const { locale: currentLanguage, setLocale } = useLocale();
const { theme: themeMode, activeTheme, setTheme } = useTheme();
const { isCompact, toggleDensity } = useUiDensity();
const commandPaletteVisible = ref(false);

const themeOptions = computed(() => [
  { label: t('浅色'), key: 'light' },
  { label: t('深色'), key: 'dark' },
  { label: t('跟随系统'), key: 'system' },
]);

const currentThemeLabel = computed(() => {
  if (themeMode.value === 'system') return t('跟随系统');
  return themeMode.value === 'dark' ? t('深色') : t('浅色');
});

function handleThemeSelect(key: string) {
  if (key !== 'light' && key !== 'dark' && key !== 'system') return;
  setTheme(key as ThemeMode);
}

const routeTitleMap = new Map<string, string>();
const rootRoute = appRoutes.find((item) => item.path === '/');
for (const child of rootRoute?.children ?? []) {
  if (typeof child.path !== 'string' || !child.path) {
    continue;
  }
  routeTitleMap.set(child.path, (child.meta?.title as string) || child.path);
}

const currentRouteTitle = computed(() => {
  if (dynamicRouteTitle.value) {
    return t(dynamicRouteTitle.value);
  }
  const metaTitle = route.meta?.title;
  if (typeof metaTitle === 'string' && metaTitle) {
    return t(metaTitle);
  }
  return routeTitleMap.get(route.path) ? t(routeTitleMap.get(route.path)!) : 'MOGO Admin';
});
const isToolEditPage = computed(() => route.path === '/tools/new' || route.name === 'ToolEdit');
const isSkillConfigPage = computed(() => route.name === 'SkillConfig');
const showBackButton = computed(() => isToolEditPage.value || isSkillConfigPage.value);
const backButtonText = computed(() => t('返回'));
const backButtonTitle = computed(() => (isSkillConfigPage.value ? t('返回 Skill 列表') : t('返回工具列表')));
const profileDisplayName = computed(() => displayAdminName(authStore.profile, t('管理员')));
const profileAvatarUrl = computed(() => resolveAdminAssetUrlWithVersion(authStore.profile?.avatarUrl, authStore.profile?.avatarUpdatedAt));
const profileAvatarFailedUrl = ref('');
const showProfileAvatar = computed(() => Boolean(profileAvatarUrl.value) && profileAvatarFailedUrl.value !== profileAvatarUrl.value);
const profileInitial = computed(() => (isMobileLike(profileDisplayName.value) || profileDisplayName.value.includes('****') ? '管' : profileDisplayName.value.slice(0, 1).toUpperCase()));
const currentLanguageLabel = computed(() =>
  currentLanguage.value === 'en-US' ? 'English' : '简体中文',
);

const profileOptions = computed(() => [
  {
    label: t('个人中心'),
    key: 'profile',
  },
  {
    label: t('退出登录'),
    key: 'logout',
  },
]);

const languageOptions = [
  { label: '简体中文', key: 'zh-CN' },
  { label: 'English', key: 'en-US' },
];

const noticeOptions = computed(() => [
  { label: t('系统升级窗口将于今晚 23:00 开始'), key: 'notice-1' },
  { label: t('模型配置变更待审批: 2 条'), key: 'notice-2' },
  { label: t('今日活跃组织数较昨日提升 12%'), key: 'notice-3' },
]);

function toggleSidebar() {
  collapsed.value = !collapsed.value;
}

function backToTools() {
  router.push('/tools');
}

function backToSkills() {
  router.push('/skills');
}

function handleBack() {
  if (isSkillConfigPage.value) {
    backToSkills();
    return;
  }
  backToTools();
}

function handleLanguageSelect(key: string) {
  if (!isLocale(key)) return;
  setLocale(key);
  message.success(key === 'en-US' ? 'Language switched to English' : '语言已切换为简体中文');
}

function handleNoticeSelect() {
  message.info(t('通知详情页待接入'));
}

function handleProfileAvatarError() {
  profileAvatarFailedUrl.value = profileAvatarUrl.value;
}

function handleRouteTitleChange(event: Event) {
  const detail = (event as CustomEvent<{ routeName?: string; title?: string; tag?: string }>).detail;
  if (detail?.routeName && detail.routeName !== String(route.name || '')) {
    return;
  }
  dynamicRouteTitle.value = detail?.title || '';
  dynamicRouteTag.value = detail?.tag || '';
}

watch(
  () => route.fullPath,
  () => {
    dynamicRouteTitle.value = '';
    dynamicRouteTag.value = '';
  },
);

onMounted(() => {
  window.addEventListener('askai-admin-title-change', handleRouteTitleChange);
});

onUnmounted(() => {
  window.removeEventListener('askai-admin-title-change', handleRouteTitleChange);
});

async function handleSelect(key: string) {
  if (key === 'profile') {
    router.push('/profile');
    return;
  }
  if (key === 'logout') {
    await authStore.logout();
    router.push('/login');
  }
}


</script>

<style scoped>
.brand-block {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 8px 6px 18px;
}

.shell-sider {
  position: relative;
  background: color-mix(in srgb, var(--mg-bg-surface) 82%, transparent) !important;
  border-color: var(--mg-border) !important;
}

.brand-block.compact {
  justify-content: center;
  padding-left: 0;
  padding-right: 0;
}

.brand-logo {
  display: block;
  width: 38px;
  height: 38px;
  object-fit: contain;
  flex-shrink: 0;
}

.brand-block.compact .brand-logo {
  width: 36px;
  height: 36px;
}

.brand-name {
  color: var(--mg-text-1);
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 0.12em;
}

.sider-footer {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 14px;
  display: flex;
  justify-content: center;
  padding: 0;
}

:deep(.n-menu-item-content-header) {
  font-size: 14px;
}

/* 分组型一级菜单（如「资产中心」）：点文字跳转到自身页面，点箭头展开二级 */
:deep(.menu-group-label) {
  cursor: pointer;
}

:deep(.menu-symbol) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  font-size: 18px;
  font-weight: 700;
  line-height: 1;
}

:deep(.menu-symbol svg) {
  width: 18px;
  height: 18px;
}

:deep(.n-menu:not(.n-menu--collapsed) .n-menu-item-content) {
  padding-right: 12px !important;
}

:deep(.n-menu:not(.n-menu--collapsed) .n-menu-item--child .n-menu-item-content) {
  padding-left: 16px !important;
}

:deep(.n-menu.n-menu--collapsed .n-menu-item-content__icon) {
  flex: 0 0 auto !important;
  display: flex;
  justify-content: center;
  align-items: center;
}

:deep(.n-menu.n-menu--collapsed .menu-symbol) {
  width: 20px !important;
  justify-content: center;
}

:deep(.n-menu.n-menu--collapsed .n-submenu .n-menu-item-content__arrow) {
  display: none !important;
}

:deep(.n-menu.n-menu--collapsed .n-menu-item-content-header) {
  display: none !important;
}

.shell-header {
  position: relative;
  z-index: var(--mg-z-header);
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 15px var(--mg-page-padding-x);
  background: color-mix(in srgb, var(--mg-bg-surface) 76%, transparent);
  backdrop-filter: blur(16px);
  box-shadow: var(--mg-shadow-sm);
}

.shell-header::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent,
    color-mix(in srgb, var(--mg-brand) 42%, transparent),
    transparent
  );
  pointer-events: none;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-back-pill {
  height: 32px;
  padding: 0 12px !important;
  border-radius: var(--mg-radius-pill);
  border: 1px solid var(--mg-brand-soft-border);
  background: var(--mg-brand-soft);
  color: var(--mg-brand-text);
  font-weight: var(--mg-weight-semibold);
}

.header-back-pill:hover {
  border-color: var(--mg-brand);
  background: var(--mg-brand-soft-hover);
}

.header-back-icon {
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-right: 6px;
}

.header-back-icon svg {
  width: 16px;
  height: 16px;
}

.header-title {
  font-size: var(--mg-font-size-lg);
  font-weight: 800;
  color: var(--mg-text-1);
}

.header-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.header-type-tag {
  display: inline-flex;
  align-items: center;
  height: 24px;
  border-radius: var(--mg-radius-sm);
  background: var(--mg-warning-bg);
  color: var(--mg-warning-text);
  font-size: var(--mg-font-size-sm);
  font-weight: var(--mg-weight-bold);
  line-height: 1;
  padding: 0 10px;
  white-space: nowrap;
}

.header-subtitle {
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
  margin-top: 1px;
}

/* 全局搜索入口（界面设计方案 §3 L0 全局栏） */
.header-search {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  width: 220px;
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-sm);
  background: var(--mg-bg-app);
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-sm);
  text-align: left;
  transition: border-color 0.12s ease, background-color 0.12s ease;
}
.header-search:hover {
  border-color: var(--mg-border-strong);
  background: var(--mg-bg-surface-hover);
}
.header-search svg {
  width: 15px;
  height: 15px;
  flex: none;
}
.header-search span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.header-search kbd {
  flex: none;
  padding: 0 5px;
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-xs);
  background: var(--mg-bg-surface);
  font-family: inherit;
  font-size: 11px;
  line-height: 17px;
  color: var(--mg-text-3);
}
@media (max-width: 1280px) {
  .header-search {
    width: 160px;
  }
  .header-search kbd {
    display: none;
  }
}
@media (max-width: 980px) {
  .header-search {
    width: 34px;
    padding: 0;
    justify-content: center;
  }
  .header-search span,
  .header-search kbd {
    display: none;
  }
}

.header-round-button {
  font-size: 14px;
}

.header-icon {
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.header-icon svg {
  width: 16px;
  height: 16px;
}

:deep(.notice-badge .n-badge-sup) {
  min-width: 14px;
  height: 14px;
  line-height: 14px;
  font-size: 10px;
  padding: 0 4px;
  top: 3px !important;
  right: 3px !important;
  transform: translate(-84%, -15%) !important;
}

.profile-trigger {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 999px;
  cursor: pointer;
  transition: background-color 0.2s ease;
}

.profile-trigger:hover {
  background: var(--mg-brand-soft);
}

.header-avatar {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  overflow: hidden;
  border-radius: 50%;
  background: var(--mg-brand);
  color: var(--mg-text-on-brand);
  font-size: var(--mg-font-size-base);
  font-weight: var(--mg-weight-bold);
  line-height: 1;
}

.header-avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.profile-text {
  font-size: var(--mg-font-size-sm);
  color: var(--mg-text-1);
}

.shell-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px var(--mg-page-padding-x);
  color: var(--mg-text-3);
  font-size: var(--mg-font-size-xs);
  background: color-mix(in srgb, var(--mg-bg-surface) 64%, transparent);
}

/* 框架固定：顶栏 / 侧边栏保持不动，仅内容区纵向滚动 */
:deep(.n-layout.n-layout--static-positioned:not(.n-layout-content)) {
  overflow: hidden;
}

:deep(.n-layout.n-layout--static-positioned:not(.n-layout-content) > .n-layout-scroll-container) {
  display: flex;
  flex-direction: column;
  overflow: hidden !important;
}

:deep(.n-layout-content) {
  min-height: 0;
}

:deep(.n-layout-content > .n-layout-scroll-container) {
  overflow-x: hidden;
  overflow-y: auto;
}

/* 深色主题无需在此覆盖：颜色全部来自 tokens.css 的语义变量，由 html.dark 统一切换 */

.header-title-teleport {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: 12px;
  padding-left: 12px;
  border-left: 1px solid var(--mg-border);
}

/* 当传送容器不为空时，自动隐藏原本的全局路由标题，并去除左侧分界线 */
.header-title-row:has(.header-title-teleport > *) .header-title {
  display: none;
}

.header-title-row:has(.header-title-teleport > *) .header-title-teleport {
  margin-left: 0;
  padding-left: 0;
  border-left: none;
}

.header-actions-teleport {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
</style>
