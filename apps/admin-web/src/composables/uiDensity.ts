import { computed, ref, watch } from 'vue';

/**
 * 信息密度（界面设计方案 §4.4）
 *
 * 管理员日均使用 2–6 小时，表格行高是高频感知点。密度作为用户偏好持久化，
 * 作用于 <html> 的 class，由 base.css 的 .mg-density-compact 统一覆写行高，
 * 业务页面无需知道密度存在。
 *
 * 与主题一致：模块级单例，跨组件共享同一份响应式状态。
 */
export type DensityMode = 'comfortable' | 'compact';

const STORAGE_KEY = 'askai-admin-density';

const stored = localStorage.getItem(STORAGE_KEY);
const _density = ref<DensityMode>(stored === 'compact' ? 'compact' : 'comfortable');

function syncHtmlClass(mode: DensityMode) {
  if (typeof document === 'undefined') return;
  document.documentElement.classList.toggle('mg-density-compact', mode === 'compact');
}

syncHtmlClass(_density.value);

watch(_density, (mode) => {
  syncHtmlClass(mode);
  localStorage.setItem(STORAGE_KEY, mode);
});

export function useUiDensity() {
  return {
    density: computed(() => _density.value),
    isCompact: computed(() => _density.value === 'compact'),
    setDensity(mode: DensityMode) {
      _density.value = mode;
    },
    toggleDensity() {
      _density.value = _density.value === 'compact' ? 'comfortable' : 'compact';
    },
  };
}
