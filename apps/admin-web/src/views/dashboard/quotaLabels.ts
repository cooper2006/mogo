/**
 * 首页「配额异常」卡片：告警类型（`QUOTA_ALERT_KINDS`）→ 展示文案。
 *
 * 后端契约（admin-api `api/dashboard_metrics.py`）：
 * `exceeded` / `approaching` / `layer_unreadable`。
 * 兜底：审计类字段，未知值原样回显。
 */
import { t } from '@/composables/i18n';

const QUOTA_KIND_KEYS: Record<string, string> = {
  exceeded: '超限',
  approaching: '接近上限',
  layer_unreadable: '配额层不可读',
};

/** 配额告警类型 → 文案。 */
export function quotaAlertKindLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = QUOTA_KIND_KEYS[raw];
  return key ? t(key) : raw;
}
