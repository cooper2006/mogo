import DOMPurify from 'dompurify'

export function sanitizeShortcutSvg(value?: string): string {
  const svg = String(value || '').trim()
  if (!svg || !/^<svg\b/i.test(svg) || !/<\/svg>$/i.test(svg)) return ''
  return DOMPurify.sanitize(svg, { USE_PROFILES: { svg: true, svgFilters: true } })
}
