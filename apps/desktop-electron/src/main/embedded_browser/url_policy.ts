import { isIP } from 'node:net'

const ALLOWED_WEB_PROTOCOLS = new Set(['http:', 'https:', 'about:'])

export function isAllowedEmbeddedUrl(raw: string): boolean {
  try {
    const parsed = new URL(raw)
    return ALLOWED_WEB_PROTOCOLS.has(parsed.protocol)
  } catch {
    return false
  }
}

export function normalizeEmbeddedNavigationUrl(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return 'about:blank'
  if (/^(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:\/|$)/i.test(trimmed)) {
    return `http://${trimmed}`
  }
  if (/^[a-zA-Z\d.-]+:\d+(?:\/|$)/.test(trimmed)) {
    return `https://${trimmed}`
  }
  if (/^[a-zA-Z][a-zA-Z\d+\-.]*:/.test(trimmed)) {
    return trimmed
  }
  return `https://${trimmed}`
}

export function isExternalHttpUrl(raw: string): boolean {
  return /^https?:\/\//i.test(raw.trim())
}

function ipv6Bytes(host: string): number[] | null {
  const halves = host.split('::')
  if (halves.length > 2) return null
  const toGroups = (part: string): number[] | null => {
    if (!part) return []
    const groups = part.split(':').map(group => (/^[0-9a-f]{1,4}$/i.test(group) ? parseInt(group, 16) : Number.NaN))
    return groups.some(Number.isNaN) ? null : groups
  }
  const head = toGroups(halves[0] ?? '')
  const tail = halves.length === 2 ? toGroups(halves[1] ?? '') : []
  if (!head || !tail || head.length + tail.length > 8) return null
  if (halves.length === 1 && head.length !== 8) return null
  const groups = [...head, ...Array<number>(8 - head.length - tail.length).fill(0), ...tail]
  const bytes: number[] = []
  for (const group of groups) bytes.push(group >> 8, group & 0xff)
  return bytes
}

function isPublicIpv4(host: string): boolean {
  const first = Number(host.split('.')[0])
  // Loopback 127/8 and the unspecified 0/8 ranges stay in the background.
  return first !== 127 && first !== 0
}

// Local validation servers are still available through the manual browser tab.
export function canRevealPage(raw: string): boolean {
  if (!isExternalHttpUrl(raw)) return false
  try {
    let host = new URL(raw).hostname.toLowerCase()
    if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1)
    host = host.replace(/\.$/, '')
    if (host === 'localhost' || host.endsWith('.localhost')) return false
    const version = isIP(host)
    if (version === 4) return isPublicIpv4(host)
    if (version !== 6) return true
    const bytes = ipv6Bytes(host)
    if (!bytes) return false
    const ipv4Mapped = bytes.slice(0, 10).every(b => b === 0) && bytes[10] === 0xff && bytes[11] === 0xff
    if (ipv4Mapped) return isPublicIpv4(`${bytes[12]}.${bytes[13]}.${bytes[14]}.${bytes[15]}`)
    const leadingZeros = bytes.slice(0, 15).every(b => b === 0)
    // ::1 (loopback) and :: (unspecified) stay in the background.
    return !(leadingZeros && (bytes[15] === 0 || bytes[15] === 1))
  } catch {
    return false
  }
}
