/**
 * 036/045 信任评级：变更原因枚举 → 展示文案的单一映射表。
 *
 * 枚举是后端契约（admin-api `services/trust_rating/ratings.py`）：
 * - `CHANGE_REASONS` 五个可提交值：manual_promote / manual_demote /
 *   auto_downgrade / reset_streak / deprecate_requested；
 * - `initial` 是建行时写入的初值，不在可提交集合里，但会出现在历史列。
 *
 * 兜底策略：审计/历史类字段，未知值原样回显（不吞信息）。
 */
import { t } from '@/composables/i18n';

/** 变更原因 → 文案 key。 */
const REASON_KEYS: Record<string, string> = {
  initial: '初始评级',
  manual_promote: '人工升级',
  manual_demote: '人工降级',
  auto_downgrade: '自动降级',
  reset_streak: '重置连续未达标',
  deprecate_requested: '申请弃用',
};

/** 变更原因枚举 → 展示文案（未知值原样回显）。 */
export function trustReasonLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = REASON_KEYS[raw];
  return key ? t(key) : raw;
}

/** 「变更原因」下拉只提供可提交的两项，与后端人工接口一致。 */
export function trustChangeReasonOptions() {
  return [
    { label: t('人工升级'), value: 'manual_promote' },
    { label: t('人工降级'), value: 'manual_demote' },
  ];
}
