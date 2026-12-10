<template>
  <div v-if="visible" class="mg-table-pagination">
    <span v-if="showTotal" class="mg-table-pagination__total">
      {{ totalText || t('共 {count} 条', { count: total }) }}
    </span>
    <NPagination
      class="mg-table-pagination__pager"
      :page="page"
      :page-size="pageSize"
      :item-count="total"
      :page-sizes="pageSizes"
      :show-size-picker="showSizePicker"
      :page-slot="pageSlot"
      :size="size"
      :simple="simple"
      @update:page="(value: number) => emit('update:page', value)"
      @update:page-size="(value: number) => emit('update:page-size', value)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { NPagination } from 'naive-ui';
import { t } from '@/composables/i18n';

const props = withDefaults(
  defineProps<{
    page: number;
    pageSize: number;
    total: number;
    pageSizes?: number[];
    showSizePicker?: boolean;
    showTotal?: boolean;
    size?: 'small' | 'medium' | 'large';
    simple?: boolean;
    pageSlot?: number;
    hideWhenSingle?: boolean;
    totalText?: string;
  }>(),
  {
    pageSizes: () => [20, 50, 100],
    showSizePicker: true,
    showTotal: true,
    size: 'small',
    simple: false,
    pageSlot: 5,
    hideWhenSingle: false,
    totalText: '',
  },
);

const emit = defineEmits<{
  'update:page': [page: number];
  'update:page-size': [pageSize: number];
}>();

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
const visible = computed(() => props.total > 0 && (!props.hideWhenSingle || pageCount.value > 1));
</script>

<style scoped>
.mg-table-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 12px;
}

.mg-table-pagination__total {
  color: var(--mg-text-3);
  font-size: 13px;
}

.mg-table-pagination__pager {
  margin-left: auto;
}
</style>
