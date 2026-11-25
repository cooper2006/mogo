import { ref } from 'vue'

const FALLBACK_TIMEZONE = 'Asia/Shanghai'

export function getBrowserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || FALLBACK_TIMEZONE
  } catch {
    return FALLBACK_TIMEZONE
  }
}

const currentTimezone = ref(getBrowserTimezone())

export function getAppTimezone(): string {
  return currentTimezone.value || getBrowserTimezone()
}

export function setAppTimezone(timezone?: string | null): string {
  currentTimezone.value = timezone || getBrowserTimezone()
  return currentTimezone.value
}

function normalizeDateInput(value: string): string {
  const trimmed = value.trim()
  if (!trimmed) return trimmed
  if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed)) {
    return trimmed
  }
  return `${trimmed.replace(' ', 'T')}Z`
}

export function parseAppDate(value?: string | null): Date | null {
  if (!value) return null
  const date = new Date(normalizeDateInput(value))
  return Number.isNaN(date.getTime()) ? null : date
}

/** 取指定时区下的各个时间分量。
 *
 * 不直接用 `Intl.DateTimeFormat(...).format()` 输出：zh-CN 的日期分隔符是
 * `/`（得到 `2026/11/19`），而产品要求统一为 `2026-11-19 21:10`。用
 * formatToParts 拿到分量后自行拼接，既不受 locale 排版影响，也避开
 * `hour12:false` 在部分实现里把午夜渲染成 "24" 的问题（显式用 h23）。
 */
function zonedParts(date: Date): Record<string, string> {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: getAppTimezone(),
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date)
  const map: Record<string, string> = {}
  for (const part of parts) {
    if (part.type !== 'literal') map[part.type] = part.value
  }
  return map
}

export function formatAppDateTime(value?: string | null, fallback = '-'): string {
  const date = parseAppDate(value)
  if (!date) return fallback
  const p = zonedParts(date)
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`
}

export function formatAppShortDateTime(value?: string | null, fallback = '-'): string {
  const date = parseAppDate(value)
  if (!date) return fallback
  const p = zonedParts(date)
  return `${p.month}-${p.day} ${p.hour}:${p.minute}`
}

export function formatAppTime(value?: string | null, fallback = ''): string {
  const date = parseAppDate(value)
  if (!date) return fallback
  const p = zonedParts(date)
  return `${p.hour}:${p.minute}:${p.second}`
}
