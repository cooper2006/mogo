const TIMEZONE_STORAGE_KEY = 'askai-admin-timezone';
const FALLBACK_TIMEZONE = 'Asia/Shanghai';

export function getBrowserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || FALLBACK_TIMEZONE;
  } catch {
    return FALLBACK_TIMEZONE;
  }
}

export function getAdminTimezone(): string {
  if (typeof window === 'undefined') {
    return FALLBACK_TIMEZONE;
  }
  return localStorage.getItem(TIMEZONE_STORAGE_KEY) || getBrowserTimezone();
}

export function setAdminTimezone(timezone: string): void {
  if (typeof window === 'undefined') {
    return;
  }
  localStorage.setItem(TIMEZONE_STORAGE_KEY, timezone || getBrowserTimezone());
}

/**
 * 归一化时间输入为可被 `new Date()` 解析的字符串。
 *
 * 除 ISO / 本地时间字符串外，还兼容 epoch 秒 / 毫秒数字（含数字字符串）：
 * 017 两端记忆契约尚未统一——user 侧 `created_at` 为 Unix 秒浮点，admin 侧
 * 为 ISO 字符串。治理页若拿到数字时间而解析失败，整列会显示兜底值（`-`），
 * 故在此做防御性兼容。阈值 1e11 与 user-web `toMemoryDate()` 对齐。
 */
function normalizeDateInput(value: string | number): string {
  if (typeof value === 'number') {
    if (!Number.isFinite(value) || value <= 0) return '';
    return new Date(value > 1e11 ? value : value * 1000).toISOString();
  }
  const trimmed = value.trim();
  if (!trimmed) return trimmed;
  // 纯数字字符串同样按 epoch 秒/毫秒处理（避免 "1796174566.58" 被误当本地时间）。
  if (/^\d+(?:\.\d+)?$/.test(trimmed)) {
    return normalizeDateInput(Number(trimmed));
  }
  if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed)) {
    return trimmed;
  }
  return `${trimmed.replace(' ', 'T')}Z`;
}

export function parseAdminDate(value?: string | number | null): Date | null {
  if (value === null || value === undefined || value === '') return null;
  const normalized = normalizeDateInput(value);
  if (!normalized) return null;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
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
    timeZone: getAdminTimezone(),
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date);
  const map: Record<string, string> = {};
  for (const part of parts) {
    if (part.type !== 'literal') map[part.type] = part.value;
  }
  return map;
}

export function formatAdminDateTime(value?: string | number | null, fallback = '-'): string {
  const date = parseAdminDate(value);
  if (!date) return fallback;
  const p = zonedParts(date);
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

export function formatAdminShortDateTime(value?: string | number | null, fallback = '-'): string {
  const date = parseAdminDate(value);
  if (!date) return fallback;
  const p = zonedParts(date);
  return `${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

export function formatAdminTime(value?: string | number | null, fallback = ''): string {
  const date = parseAdminDate(value);
  if (!date) return fallback;
  const p = zonedParts(date);
  return `${p.hour}:${p.minute}:${p.second}`;
}

export { TIMEZONE_STORAGE_KEY };
