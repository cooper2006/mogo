import type { AxiosError, AxiosInstance } from 'axios'

export const AUTH_EXPIRED_EVENT = 'askai:auth-expired'

function bearerTokenFromHeaders(headers: any): string {
  if (!headers) return ''
  const value = typeof headers.get === 'function'
    ? headers.get('Authorization') || headers.get('authorization')
    : headers.Authorization || headers.authorization
  return String(value || '').trim()
}

/**
 * 从 401 响应体里提取可读的失败原因，便于排查「到底是哪种会话失效」。
 * 兼容两种结构：
 * - FastAPI 的 ``detail`` 为字符串（如 ``"invalid_token"``）；
 * - 会话超时分支的 ``detail`` 为对象（``{code:"SESSION_TIMEOUT", reason:"idle_timeout", ...}``）。
 */
function describeAuthFailure(body: any): string {
  const detail = body?.detail
  if (!detail) {
    return body?.message ? String(body.message) : '(no detail in response body)'
  }
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const reason = detail.reason || detail.code || ''
    const message = detail.message ? ` — ${detail.message}` : ''
    return `${reason}${message}`.trim() || JSON.stringify(detail)
  }
  return String(detail)
}

export function notifyAuthExpired(reason?: string): void {
  if (typeof window === 'undefined') return
  if (reason) {
    console.warn(`[auth] session expired: ${reason}`)
  }
  window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
}

/**
 * 解析 401 响应体后再派发过期事件。
 *
 * 调用方若依赖"过期事件已派发"这一前置条件（例如在途流依赖 ``handleAuthExpired``
 * 先中止本地请求），必须 await 本函数。否则 ``response.clone().json()`` 的解析会与
 * 紧随其后的失败处理形成竞态，令中止晚于错误处理，从而多走一次断线恢复。
 */
export async function notifyAuthExpiredFromResponseAsync(response: Response, authenticated: boolean): Promise<void> {
  if (!authenticated || response.status !== 401) return
  try {
    notifyAuthExpired(describeAuthFailure(await response.clone().json()))
  } catch {
    notifyAuthExpired('401 Unauthorized')
  }
}

export function notifyAuthExpiredFromResponse(response: Response, authenticated: boolean): void {
  void notifyAuthExpiredFromResponseAsync(response, authenticated)
}

export function installAuthExpiryInterceptor(client: AxiosInstance): void {
  client.interceptors.response.use(
    (response) => response,
    (error: AxiosError) => {
      const hasBearerToken = /^Bearer\s+\S+/i.test(bearerTokenFromHeaders(error?.config?.headers))
      if (hasBearerToken && error?.response?.status === 401) {
        notifyAuthExpired(describeAuthFailure(error?.response?.data))
      }
      return Promise.reject(error)
    },
  )
}
