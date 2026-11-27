<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, onUpdated, ref, watch } from 'vue'
import type { SelectableSkillItem } from '../../api/skills'
import { t } from '../../composables/i18n'

const props = withDefaults(defineProps<{
  knowledgeQaEnabled: boolean
  knowledgeLabel: string
  selectedSkill: SelectableSkillItem | null
  /** 受控展开态；不传则由组件内部自管（点 +N 展开、点「收起」还原）。 */
  expanded?: boolean
  /** chip 数量达到该值才启用「单行溢出折叠 +N」，默认 2。 */
  collapseThreshold?: number
}>(), {
  expanded: undefined,
  collapseThreshold: 2,
})

const emit = defineEmits<{
  (e: 'disable-knowledge'): void
  (e: 'clear-skill'): void
  (e: 'show-feedback'): void
  (e: 'update:expanded', value: boolean): void
}>()

function skillSourceLabel(source: SelectableSkillItem['sourceScope']) {
  return source === 'organization' ? t('composer.scope.organization') : t('composer.scope.mine')
}

const rowRef = ref<HTMLElement | null>(null)
/** 被折叠的 chip 下标（仅折叠态非空）。 */
const foldedIndexes = ref<number[]>([])
const innerExpanded = ref(false)
const expanded = computed(() => props.expanded ?? innerExpanded.value)
/** 行内 chip 总数（包含企业 skill 的「评价与讨论」入口）。 */
const chipCount = computed(() => {
  let count = 0
  if (props.knowledgeQaEnabled) count += 1
  if (props.selectedSkill) count += 1
  if (props.selectedSkill?.sourceScope === 'organization') count += 1
  return count
})
const collapsible = computed(() => chipCount.value >= props.collapseThreshold)
const foldedCount = computed(() => foldedIndexes.value.length)
/** 折叠按钮可见文案固定为 "+N"；N 未定时按最坏情况（全部折叠）占宽度。 */
const moreLabel = computed(() => `+${foldedCount.value || chipCount.value}`)
const moreTitle = computed(() => t('composer.chips.more', { count: foldedCount.value }))

function isFolded(index: number) {
  return foldedIndexes.value.includes(index)
}

function toggleExpanded() {
  const next = !expanded.value
  if (props.expanded === undefined) innerExpanded.value = next
  if (next) foldedIndexes.value = []
  emit('update:expanded', next)
  scheduleMeasure()
}

let resizeObserver: ResizeObserver | null = null
let measureFrame = 0
const observedTargets = new Set<Element>()

function scheduleMeasure() {
  if (typeof window === 'undefined' || measureFrame) return
  measureFrame = window.requestAnimationFrame(() => {
    measureFrame = 0
    measure()
  })
}

/**
 * 单行溢出折叠：一次强制回流测出每个 chip 的自然宽度与行可用宽度，
 * 从左往右贪心放入，放不下的折叠为 +N。折叠后的 chip 用 absolute 脱离
 * 文档流但保留可测量宽度，因此行宽不会因折叠变化，不会触发测量回环。
 */
function measure() {
  const row = rowRef.value
  if (!row) return
  if (expanded.value || !collapsible.value) {
    if (foldedIndexes.value.length) foldedIndexes.value = []
    return
  }
  const items = Array.from(row.querySelectorAll<HTMLElement>('[data-chip]'))
  const rowStyle = getComputedStyle(row)
  const horizontalPadding = (Number.parseFloat(rowStyle.paddingLeft) || 0)
    + (Number.parseFloat(rowStyle.paddingRight) || 0)
  const gap = Number.parseFloat(rowStyle.columnGap) || 0
  const available = row.clientWidth - horizontalPadding
  if (!items.length || available <= 0) return
  const more = row.querySelector<HTMLElement>('[data-chip-more]')
  // 测量态：行宽放开到内容宽度并解除 chip 的宽度上限，
  // 避免 flex 收缩与 max-w-full 让 offsetWidth 小于自然宽度。同一帧内还原。
  row.classList.add('is-measuring')
  const widths = items.map((item) => item.offsetWidth)
  const moreWidth = more ? more.offsetWidth : 0
  row.classList.remove('is-measuring')

  const totalWidth = widths.reduce((sum, width) => sum + width, 0) + gap * (widths.length - 1)
  let nextFolded: number[] = []
  if (totalWidth > available) {
    const budget = available - (moreWidth > 0 ? moreWidth + gap : 0)
    let used = 0
    let visible = 0
    for (let i = 0; i < widths.length; i += 1) {
      const extra = widths[i] + (i > 0 ? gap : 0)
      // 至少保留一个 chip，避免整行只剩 +N
      if (visible > 0 && used + extra > budget) break
      used += extra
      visible += 1
    }
    nextFolded = widths.map((_, i) => i).slice(Math.max(visible, 1))
  }
  const changed = nextFolded.length !== foldedIndexes.value.length
    || nextFolded.some((value, i) => value !== foldedIndexes.value[i])
  if (changed) foldedIndexes.value = nextFolded
}

function syncObservedTargets() {
  if (!resizeObserver) return
  const row = rowRef.value
  const next = new Set<Element>()
  if (row) {
    next.add(row)
    row.querySelectorAll('[data-chip], [data-chip-more]').forEach((el) => next.add(el))
  }
  observedTargets.forEach((el) => {
    if (next.has(el)) return
    resizeObserver?.unobserve(el)
    observedTargets.delete(el)
  })
  next.forEach((el) => {
    if (observedTargets.has(el)) return
    resizeObserver?.observe(el)
    observedTargets.add(el)
  })
}

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => scheduleMeasure())
  }
  syncObservedTargets()
  scheduleMeasure()
})

onUpdated(() => {
  syncObservedTargets()
  scheduleMeasure()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  observedTargets.clear()
  if (measureFrame) {
    window.cancelAnimationFrame(measureFrame)
    measureFrame = 0
  }
})

watch(
  () => [props.expanded, props.collapseThreshold, props.knowledgeQaEnabled, props.knowledgeLabel, props.selectedSkill] as const,
  () => scheduleMeasure(),
  { flush: 'post' },
)
</script>

<template>
  <div
    v-if="chipCount > 0"
    ref="rowRef"
    class="relative mb-2 flex gap-2"
    :class="expanded ? 'flex-wrap' : 'flex-nowrap overflow-hidden'"
  >
    <button
      v-if="knowledgeQaEnabled"
      type="button"
      data-chip
      class="inline-flex min-h-9 max-w-full items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 text-sm font-medium text-blue-700 shadow-sm transition hover:border-blue-300 hover:bg-blue-100"
      :class="{
        'shrink-0': collapsible || expanded,
        'absolute invisible pointer-events-none': isFolded(0),
      }"
      @click="emit('disable-knowledge')"
    >
      <svg class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"></path>
        <path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4"></path>
        <path d="M12 17h.01"></path>
      </svg>
      <span class="min-w-0 truncate">{{ knowledgeLabel }}</span>
      <svg class="h-3.5 w-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
        <path d="M18 6 6 18"></path>
        <path d="m6 6 12 12"></path>
      </svg>
    </button>
    <button
      v-if="selectedSkill"
      type="button"
      data-chip
      class="inline-flex min-h-9 max-w-full items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-3 text-sm font-medium text-indigo-700 shadow-sm transition hover:border-indigo-300 hover:bg-indigo-100"
      :class="{
        'shrink-0': collapsible || expanded,
        'absolute invisible pointer-events-none': isFolded(1),
      }"
      :title="selectedSkill.name"
      @click="emit('clear-skill')"
    >
      <svg class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 3l7 4v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V7l7-4z"></path>
        <path d="M9 12l2 2 4-5"></path>
      </svg>
      <span class="shrink-0">{{ t('composer.selected') }}</span>
      <span class="min-w-0 truncate">{{ selectedSkill.name }}</span>
      <span class="shrink-0 rounded-full bg-white/70 px-1.5 py-0.5 text-[11px] text-indigo-600">{{ skillSourceLabel(selectedSkill.sourceScope) }}</span>
      <svg class="h-3.5 w-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
        <path d="M18 6 6 18"></path>
        <path d="m6 6 12 12"></path>
      </svg>
    </button>
    <button
      v-if="selectedSkill && selectedSkill.sourceScope === 'organization'"
      type="button"
      data-chip
      class="inline-flex min-h-9 shrink-0 items-center rounded-full border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600 hover:bg-slate-50"
      :class="{ 'absolute invisible pointer-events-none': isFolded(2) }"
      @click="emit('show-feedback')"
    >
      {{ t('skills.feedback.title') }}
    </button>
    <button
      v-if="collapsible && !expanded"
      type="button"
      data-chip-more
      class="inline-flex min-h-9 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
      :class="{ 'absolute invisible pointer-events-none': foldedCount === 0 }"
      :title="moreTitle"
      :aria-label="moreTitle"
      :aria-expanded="false"
      @click="toggleExpanded"
    >
      {{ moreLabel }}
    </button>
    <button
      v-else-if="collapsible && expanded"
      type="button"
      class="inline-flex min-h-9 shrink-0 items-center rounded-full border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
      :aria-expanded="true"
      @click="toggleExpanded"
    >
      {{ t('composer.chips.collapse') }}
    </button>
  </div>
</template>

<style scoped>
/* 测量态：行宽放开到内容宽度，并解除 chip 的宽度上限，避免 flex 收缩与
   max-w-full 让 offsetWidth 小于 chip 的自然宽度。测量后立即移除。 */
.is-measuring {
  width: max-content;
  overflow: visible;
}

.is-measuring [data-chip],
.is-measuring [data-chip] > *,
.is-measuring [data-chip-more] {
  max-width: none !important;
}
</style>
