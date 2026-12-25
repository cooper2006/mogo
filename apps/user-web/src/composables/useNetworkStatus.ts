// apps/user-web/src/composables/useNetworkStatus.ts
// 全局网络状态监听（QF-322）
//
// 监听 navigator.onLine + online/offline 事件，
// 提供响应式的在线/离线状态，供离线横幅等 UI 使用。

import { computed, ref } from 'vue';

let _online: ReturnType<typeof ref<boolean>> | null = null;
let _initialized = false;

function ensureSingleton() {
  if (!_initialized) {
    _online = ref<boolean>(navigator.onLine);
    window.addEventListener('online', () => { _online!.value = true; });
    window.addEventListener('offline', () => { _online!.value = false; });
    _initialized = true;
  }
  return _online!;
}

export function useNetworkStatus() {
  const online = ensureSingleton();
  const offline = computed(() => !online.value);

  return { online, offline };
}
