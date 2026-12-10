import { computed, onBeforeUnmount, onMounted, ref, watch, type Ref } from 'vue'

interface LazyRevealOptions {
  /** 每次滚动到底追加多少条，默认 24 */
  step?: number
  /** 内部滚动容器；不传则以 viewport 为 root */
  root?: Ref<HTMLElement | null>
}

/**
 * 列表/卡片网格的「延迟加载」（不做分页器）：
 * 数据仍是一次性拿到的完整列表，但 DOM 只渲染前 count 条，滚动到哨兵时再放行下一批。
 * 与 PortalCatalog / MyKnowledgePage 的服务端续拉是同一交互口径，适用于本地已全量加载的卡片页。
 */
export function useLazyReveal<T>(source: Ref<T[]>, options: LazyRevealOptions = {}) {
  const step = options.step ?? 24
  const count = ref(step)
  const sentinelRef = ref<HTMLElement | null>(null)
  const visible = computed(() => source.value.slice(0, count.value))
  const hasMore = computed(() => count.value < source.value.length)

  function revealMore() {
    if (!hasMore.value) return
    count.value = Math.min(count.value + step, source.value.length)
  }

  /** 筛选条件变化时回到第一批，避免新筛选直接落在旧页码位置 */
  function reset() {
    count.value = step
  }

  // 数据源变短（删除 / 筛选）时收紧，避免留下空位；变长不重置，继续往下续
  watch(source, rows => {
    if (count.value > rows.length) count.value = Math.max(step, rows.length)
  })

  let observer: IntersectionObserver | null = null
  function setupObserver() {
    observer?.disconnect()
    observer = null
    const target = sentinelRef.value
    if (!target || typeof IntersectionObserver === 'undefined') return
    observer = new IntersectionObserver(
      entries => {
        if (entries.some(entry => entry.isIntersecting)) revealMore()
      },
      { root: options.root?.value, rootMargin: '240px 0px' },
    )
    observer.observe(target)
  }

  watch(sentinelRef, setupObserver)
  onMounted(setupObserver)
  onBeforeUnmount(() => {
    observer?.disconnect()
    observer = null
  })

  return { visible, hasMore, sentinelRef, revealMore, reset, count }
}
