'use strict'

/**
 * Normalize the configured desktop update base URL. The generic updater reads
 * both the manifest and the installer from this origin, so a plaintext URL
 * would let a network attacker replace both. Only HTTPS is accepted.
 */
function normalizeUpdateBaseUrl(value) {
  const trimmed = (value || '').trim()
  if (!trimmed) return ''
  let url
  try {
    url = new URL(trimmed)
  } catch {
    throw new Error('MOGO_UPDATE_BASE_URL is not a valid URL')
  }
  if (url.protocol !== 'https:') {
    throw new Error(`MOGO_UPDATE_BASE_URL must use https: (received ${url.protocol})`)
  }
  if (url.username || url.password) {
    throw new Error('MOGO_UPDATE_BASE_URL must not contain credentials')
  }
  if (url.search || url.hash) {
    throw new Error('MOGO_UPDATE_BASE_URL must not contain a query or fragment')
  }
  return url.href.replace(/\/+$/, '')
}

module.exports = { normalizeUpdateBaseUrl }
