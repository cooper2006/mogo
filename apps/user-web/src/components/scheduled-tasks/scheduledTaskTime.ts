const dateTimeParts = (value: Date, timeZone: string) => {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
  }).formatToParts(value)
  return Object.fromEntries(parts.filter(part => part.type !== 'literal').map(part => [part.type, part.value]))
}

const pad = (value: number) => String(value).padStart(2, '0')

/** 统一拼成 `YYYY-MM-DD HH:mm`（日期分隔符用 `-`，不随 locale 变化）。
 *
 * 产品要求所有界面时间格式一致（`2026-11-19 21:10`）。用 formatToParts
 * 自行拼接而不是依赖 locale 排版：zh-CN 会输出 `2026/11/19`，与规范不符。
 * `locale` 参数为兼容既有调用方保留，不再影响输出格式。
 */
function joinYmdHm(parts: Intl.DateTimeFormatPart[]): string {
  const map: Record<string, string> = {}
  for (const part of parts) {
    if (part.type !== 'literal') map[part.type] = part.value
  }
  const time = `${map.hour}:${map.minute}`
  return map.year ? `${map.year}-${map.month}-${map.day} ${time}` : time
}

/** Convert a persisted instant into the synthetic local timestamp expected by NDatePicker. */
export function instantToPickerValue(value: string, timeZone: string): number | null {
  if (!/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value.trim())) {
    const match = value.trim().match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/)
    if (!match) return null
    return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), Number(match[4]), Number(match[5]), Number(match[6] || 0)).getTime()
  }
  const instant = new Date(value)
  if (Number.isNaN(instant.getTime())) return null
  const parts = dateTimeParts(instant, timeZone)
  const hour = parts.hour === '24' ? 0 : Number(parts.hour)
  return new Date(Number(parts.year), Number(parts.month) - 1, Number(parts.day), hour, Number(parts.minute), Number(parts.second)).getTime()
}

export function formatScheduledWallTime(value: string, locale: string, includeDate = false): string {
  const match = value.trim().match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/)
  if (!match) return '-'
  const wallAsUtc = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]), Number(match[4]), Number(match[5]), Number(match[6] || 0)))
  return joinYmdHm(
    new Intl.DateTimeFormat('en-US', {
      ...(includeDate ? { year: 'numeric', month: '2-digit', day: '2-digit' } : {}),
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'UTC',
    }).formatToParts(wallAsUtc),
  )
}

/** Serialize picker wall-clock fields without an offset; the backend applies the named task timezone. */
export function pickerValueToWallDateTime(value: number): string {
  const date = new Date(value)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

export function defaultPickerValue(timeZone: string, now = new Date()): number {
  const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000)
  return instantToPickerValue(tomorrow.toISOString(), timeZone) ?? tomorrow.getTime()
}

export function formatScheduledInstant(value: string, timeZone: string, locale: string, includeDate = false): string {
  const instant = new Date(value)
  if (Number.isNaN(instant.getTime())) return '-'
  return joinYmdHm(
    new Intl.DateTimeFormat('en-US', {
      ...(includeDate ? { year: 'numeric', month: '2-digit', day: '2-digit' } : {}),
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone,
    }).formatToParts(instant),
  )
}
