<template>
  <!--
    页面头部（紧凑版）

    标题已由 BasicLayout 顶部头部统一渲染（currentRouteTitle / header-title-teleport），
    页面内再写一遍 h1 属于重复信息，且会让内容整体下移。这里只保留一行上下文说明与
    页面级操作，避免页头二次占位。
  -->
  <div v-if="showHead" class="mg-page-head">
    <div v-if="description" class="mg-page-head__text">
      <p class="mg-page-desc" :title="description">{{ description }}</p>
    </div>
    <div v-if="hasActions" class="mg-page-actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, useSlots } from 'vue';

/**
 * 页面头部（设计规范唯一入口）
 *
 * 规范要点（见 docs/design-system.md）：
 * - 页面标题由布局顶部头部统一承担，页面内禁止再写 h1/h2 标题块；
 *   本组件因此不再渲染 title / tags，只输出单行说明 + 操作区。
 * - title / tags 入参保留向下兼容（既有页面调用无需改动），但不再参与渲染。
 */
const props = withDefaults(
  defineProps<{
    /** @deprecated 标题由布局顶部头部统一渲染，此处保留兼容，不再输出。 */
    title?: string;
    description?: string;
    /** @deprecated 页头标签与标题重复表达页面定位，已废弃，不再输出。 */
    tags?: string[];
  }>(),
  {
    title: '',
    description: '',
    tags: () => [],
  },
);

const slots = useSlots();
const hasActions = computed(() => Boolean(slots.actions));
const showHead = computed(() => Boolean(props.description || hasActions.value));
</script>

<style scoped>
.mg-page-head {
  align-items: center;
  flex-wrap: nowrap;
  gap: var(--mg-space-3);
  min-width: 0;
}

.mg-page-head__text {
  flex: 1 1 auto;
  min-width: 0;
}

.mg-page-desc {
  margin: 0;
  max-width: none;
  font-size: var(--mg-font-size-xs);
  line-height: var(--mg-line-normal);
  color: var(--mg-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mg-page-actions {
  flex: 0 0 auto;
}

@media (max-width: 980px) {
  .mg-page-head {
    flex-wrap: wrap;
  }
}
</style>
