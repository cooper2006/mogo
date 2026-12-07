<template>
  <n-modal
    :show="visible"
    :mask-closable="true"
    :bordered="false"
    preset="card"
    class="mg-cmdk"
    :style="{ width: '560px', maxWidth: 'calc(100vw - 32px)' }"
    :content-style="{ padding: '0' }"
    @update:show="handleShowChange"
  >
    <div class="mg-cmdk-input">
      <svg class="mg-cmdk-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
        <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
      </svg>
      <input
        ref="inputEl"
        v-model="query"
        :placeholder="t('搜索页面或操作…')"
        autocomplete="off"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="run(activeIndex)"
      />
      <kbd>ESC</kbd>
    </div>
    <div class="mg-cmdk-list">
      <template v-for="group in filteredGroups" :key="group.label">
        <div class="mg-cmdk-group">{{ group.label }}</div>
        <button
          v-for="(item, index) in group.items"
          :key="item.key"
          type="button"
          class="mg-cmdk-item"
          :class="{ active: flatIndex(group, index) === activeIndex }"
          @mouseenter="activeIndex = flatIndex(group, index)"
          @click="run(flatIndex(group, index))"
        >
          <span class="mg-cmdk-item-label">{{ item.label }}</span>
          <span v-if="item.hint" class="mg-cmdk-hint">{{ item.hint }}</span>
        </button>
      </template>
      <div v-if="!filteredGroups.length" class="mg-cmdk-empty">{{ t('没有匹配的页面') }}</div>
    </div>
    <div class="mg-cmdk-foot">
      <span><kbd>↑</kbd><kbd>↓</kbd> {{ t('选择') }}</span>
      <span><kbd>↵</kbd> {{ t('打开') }}</span>
      <span><kbd>esc</kbd> {{ t('关闭') }}</span>
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { t } from '@/composables/i18n';
import { menuCatalog } from '@/composables/menuCatalog';
import { useTheme } from '@/composables/theme';
import { useUiDensity } from '@/composables/uiDensity';
import { useAuthStore } from '@/stores/auth';

interface CommandItem {
  key: string;
  label: string;
  hint?: string;
  action: () => void;
}
interface CommandGroup {
  label: string;
  items: CommandItem[];
}

const props = defineProps<{ visible: boolean }>();
const emit = defineEmits<{ (e: 'update:visible', value: boolean): void }>();

const router = useRouter();
const authStore = useAuthStore();
const { setTheme, theme } = useTheme();
const { toggleDensity } = useUiDensity();

const query = ref('');
const activeIndex = ref(0);
const inputEl = ref<HTMLInputElement | null>(null);

function handleShowChange(value: boolean) {
  emit('update:visible', value);
}

// 命令面板只列「当前用户可访问」的静态目录项：与侧栏同源，不做硬编码路由。
// 平台管理员只保留 platformOnly 项，与 useMenuOptions 的过滤口径一致。
const pageItems = computed<CommandItem[]>(() => {
  const platformAdmin = authStore.isPlatformAdmin;
  return menuCatalog.nodes
    .filter((node) => !node.isGroup && node.key && (platformAdmin ? node.platformOnly : !node.platformOnly))
    .filter((node) => !node.key.includes('/:') && !node.key.startsWith('/setup') && !node.key.startsWith('/invite'))
    .map((node) => ({
      key: node.key,
      label: t(node.title),
      hint: node.key,
      action: () => router.push(node.key),
    }));
});

const actionItems = computed<CommandItem[]>(() => [
  {
    key: 'action:theme',
    label: t('切换浅色 / 深色主题'),
    hint: '⌘ ⇧ L',
    action: () => setTheme(theme.value === 'dark' ? 'light' : 'dark'),
  },
  {
    key: 'action:density',
    label: t('切换信息密度'),
    hint: '⌘ ⇧ D',
    action: () => toggleDensity(),
  },
]);

const groups = computed<CommandGroup[]>(() => [
  { label: t('跳转'), items: pageItems.value },
  { label: t('操作'), items: actionItems.value },
]);

const filteredGroups = computed<CommandGroup[]>(() => {
  const q = query.value.trim().toLowerCase();
  if (!q) return groups.value;
  return groups.value
    .map((group) => ({
      ...group,
      items: group.items.filter(
        (item) => item.label.toLowerCase().includes(q) || item.key.toLowerCase().includes(q),
      ),
    }))
    .filter((group) => group.items.length > 0);
});

const flatItems = computed(() => filteredGroups.value.flatMap((group) => group.items));

function flatIndex(group: CommandGroup, index: number) {
  let offset = 0;
  for (const g of filteredGroups.value) {
    if (g === group) return offset + index;
    offset += g.items.length;
  }
  return index;
}

function move(delta: number) {
  const total = flatItems.value.length;
  if (!total) return;
  activeIndex.value = (activeIndex.value + delta + total) % total;
}

function run(index: number) {
  const item = flatItems.value[index];
  if (!item) return;
  item.action();
  emit('update:visible', false);
}

watch(
  () => props.visible,
  (visible) => {
    if (visible) {
      query.value = '';
      activeIndex.value = 0;
      nextTick(() => inputEl.value?.focus());
    }
  },
);

function onKeydown(event: KeyboardEvent) {
  const meta = event.metaKey || event.ctrlKey;
  if (meta && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    emit('update:visible', !props.visible);
  }
  if (meta && event.shiftKey && event.key.toLowerCase() === 'l') {
    event.preventDefault();
    setTheme(theme.value === 'dark' ? 'light' : 'dark');
  }
  if (meta && event.shiftKey && event.key.toLowerCase() === 'd') {
    event.preventDefault();
    toggleDensity();
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown));
onUnmounted(() => window.removeEventListener('keydown', onKeydown));
</script>

<style scoped>
.mg-cmdk-input {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 48px;
  padding: 0 4px;
  border-bottom: 1px solid var(--mg-divider);
}
.mg-cmdk-ic {
  width: 18px;
  height: 18px;
  color: var(--mg-text-3);
  flex: none;
}
.mg-cmdk-input input {
  flex: 1;
  min-width: 0;
  height: 36px;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--mg-text-1);
  font-size: 15px;
}
.mg-cmdk-input input::placeholder {
  color: var(--mg-text-3);
}
.mg-cmdk-list {
  max-height: 340px;
  overflow-y: auto;
  padding: 8px 0;
  scrollbar-width: thin;
  scrollbar-color: var(--mg-border-strong) transparent;
}
.mg-cmdk-group {
  padding: 8px 12px 4px;
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.06em;
  color: var(--mg-text-3);
}
.mg-cmdk-item {
  width: 100%;
  min-height: 38px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 12px;
  border: 0;
  border-radius: var(--mg-radius-sm);
  background: transparent;
  color: var(--mg-text-2);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.mg-cmdk-item:hover,
.mg-cmdk-item.active {
  background: var(--mg-brand-soft);
  color: var(--mg-brand-text);
}
.mg-cmdk-item-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mg-cmdk-hint {
  font-size: 11px;
  color: var(--mg-text-3);
  font-variant-numeric: tabular-nums;
}
.mg-cmdk-empty {
  padding: 28px 12px;
  text-align: center;
  font-size: 13px;
  color: var(--mg-text-3);
}
.mg-cmdk-foot {
  display: flex;
  align-items: center;
  gap: 14px;
  height: 34px;
  padding: 0 12px;
  border-top: 1px solid var(--mg-divider);
  font-size: 11px;
  color: var(--mg-text-3);
}
kbd {
  display: inline-block;
  padding: 0 4px;
  border: 1px solid var(--mg-border);
  border-radius: 3px;
  background: var(--mg-bg-app);
  font-family: inherit;
  font-size: 10px;
  line-height: 16px;
  margin-right: 2px;
}
</style>
