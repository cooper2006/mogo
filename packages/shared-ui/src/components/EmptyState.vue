<template>
  <div class="mg-empty-state" :class="{ 'mg-empty-state--shell': variant === 'shell' }">
    <slot name="visual" />
    <h3 class="mg-empty-title">{{ title }}</h3>
    <slot>
      <p v-if="description" class="mg-empty-desc">{{ description }}</p>
    </slot>
    <div v-if="$slots.actions" class="mg-empty-actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 统一空态：标题 + 说明 + 可选视觉/操作插槽。
 *
 * 基础外观由 base.css 的 `.mg-empty-state` 提供（两端同源片段）。
 * `variant="shell"` 复刻管理端列表页的虚线大空态（24px 标题 + 虚线框 + 渐变底），
 * 用于卡片网格的整块空态。
 *
 * 纯展示组件，文案由调用方传入（保持两端文件逐字节相同，parity 门禁登记）。
 */
withDefaults(
  defineProps<{
    title: string
    description?: string
    variant?: 'plain' | 'shell'
  }>(),
  {
    description: '',
    variant: 'plain',
  },
)
</script>

<style scoped>
.mg-empty-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.mg-empty-state--shell {
  min-height: 320px;
  justify-content: center;
  gap: 12px;
  border: 1px dashed var(--mg-border);
  border-radius: 12px;
  background: var(--mg-gradient-empty);
}

.mg-empty-state--shell h3 {
  color: var(--mg-text-1);
  font-size: 24px;
  line-height: 1.2;
  font-weight: 800;
}

.mg-empty-state--shell p {
  color: var(--mg-text-2);
  font-size: var(--mg-font-size-sm);
}
</style>
