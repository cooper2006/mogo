/**
 * 运行时部署档位（dev / test / prod）。
 *
 * 为什么不用 `import.meta.env.PROD`：本地 test 栈也是以 production 模式构建的，
 * 构建模式猜不出部署档位（曾把测试环境显示成「生产环境」）。权威来源是 admin-api
 * `/health` 返回的 `profile`，它来自 compose 注入的 `MOGO_PROFILE`（与 .env 同源）。
 */

export type RuntimeProfile = 'dev' | 'test' | 'prod';

/** 环境标签的 i18n 键（与 messages.ts 中的环境词条一一对应）。 */
export type EnvironmentLabelKey = '开发环境' | '测试环境' | '生产环境' | '预览环境';

const PROFILE_ALIASES: Record<string, RuntimeProfile> = {
  dev: 'dev',
  development: 'dev',
  local: 'dev',
  test: 'test',
  testing: 'test',
  staging: 'test',
  stage: 'test',
  prod: 'prod',
  production: 'prod',
  release: 'prod',
};

/** 后端 profile 值归一化；无法识别返回 null（调用方按「未知」处理，不猜生产）。 */
export function normalizeRuntimeProfile(raw: unknown): RuntimeProfile | null {
  if (typeof raw !== 'string') return null;
  return PROFILE_ALIASES[raw.trim().toLowerCase()] ?? null;
}

/** profile → 环境标签 i18n 键；未知档位显示「预览环境」。 */
export function environmentLabelKey(profile: RuntimeProfile | null): EnvironmentLabelKey {
  if (profile === 'dev') return '开发环境';
  if (profile === 'test') return '测试环境';
  if (profile === 'prod') return '生产环境';
  return '预览环境';
}

/** /health 最小响应形状（只取环境标签需要的字段）。 */
interface HealthSnapshot {
  profile?: unknown;
}

/**
 * 读取部署档位。
 *
 * 用裸 fetch 而不是 apiClient：`/health` 是公开端点，不该走带 token 拦截器的实例
 * （401 会把用户踢回登录页）。任何失败都返回 null，让界面回退到「预览环境」。
 */
export async function fetchRuntimeProfile(signal?: AbortSignal): Promise<RuntimeProfile | null> {
  const base = (import.meta.env.VITE_ADMIN_API_BASE_URL || '/admin-api').replace(/\/+$/, '');
  try {
    const response = await fetch(`${base}/health`, {
      signal,
      headers: { Accept: 'application/json' },
      credentials: 'same-origin',
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as HealthSnapshot | null;
    return normalizeRuntimeProfile(payload?.profile);
  } catch {
    return null;
  }
}
