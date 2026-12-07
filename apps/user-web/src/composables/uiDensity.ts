import { computed, ref, watch } from 'vue';

/**
 * 信息密度（界面设计方案 §4.4）
 *
 * 与 admin-web 的 uiDensity.ts 同源，但两端使用各自的存储键
 * （askai-admin-density / askai.user-density）：同一浏览器登录两端时
 * 管理员偏好紧凑表格、终端用户偏好宽松卡片，互不干扰。
 *
 * 密度作为用户偏好持久化，作用于 <html> 的 class，由 tokens.css 的
 * --mg-density-* 变量统一覆写留白与行高，业务页面无需知道密度存在。
 */
export type DensityMode = 'comfortable' | 'compact';

const STORAGE_KEY = 'askai.user-density';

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
