import { computed, ref, watch } from 'vue'
import type { ComputedRef, Ref } from 'vue'

export interface UseClientPaginationOptions {
  /** 每页条数，默认 20。 */
  pageSize?: number
}

export interface ClientPagination<T> {
  page: Ref<number>
  pageSize: Ref<number>
  pageCount: ComputedRef<number>
  pagedRows: ComputedRef<T[]>
  /** 回到第一页（筛选条件变化时调用）。 */
  reset: () => void
}

/**
 * 客户端分页：把行数组切成当前页，并在数据 / 页长变化时钳制页码。
 *
 * 取代各列表页重复的
 * ``computed(() => rows.value.slice((page.value - 1) * pageSize, page.value * pageSize))``
 * + ``watch(rows, … maxPage 钳制)`` 样板。
 *
 * 返回的 ``page`` / ``pageSize`` 是 ref，``<script setup>`` 模板中可直接解包绑定，
 * 与 TablePagination 的 ``v-model:page`` / ``:page-size`` 兼容。
 */
export function useClientPagination<T>(
  rows: Ref<T[]> | ComputedRef<T[]>,
  options: UseClientPaginationOptions = {},
): ClientPagination<T> {
  const page = ref(1)
  const pageSize = ref(options.pageSize ?? 20)
  const pageCount = computed(() =>
    Math.max(1, Math.ceil(rows.value.length / pageSize.value)),
  )
  const pagedRows = computed(() => {
    const start = (page.value - 1) * pageSize.value
    return rows.value.slice(start, start + pageSize.value)
  })

  watch([rows, pageSize], () => {
    if (page.value > pageCount.value) page.value = pageCount.value
    if (page.value < 1) page.value = 1
  })

  function reset() {
    page.value = 1
  }

  return { page, pageSize, pageCount, pagedRows, reset }
}
