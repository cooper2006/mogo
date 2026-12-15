/**
 * 本体授权模式（`ontology grants.accessMode`）→ 展示文案。
 *
 * 后端契约：read / write / none。
 * 下拉与表格共用同一份文案，避免「可读（read）」与「可读」两套写法并存。
 * 兜底：封闭枚举，未知值原样回显。
 */
import { t } from '@/composables/i18n';

const ACCESS_MODE_KEYS: Record<string, string> = {
  read: '可读',
  write: '可写',
  none: '不可见',
};

/** 授权模式 → 文案。 */
export function ontologyAccessModeLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = ACCESS_MODE_KEYS[raw];
  return key ? t(key) : raw;
}

/** 授权模式下拉。 */
export function ontologyAccessModeOptions() {
  return [
    { label: t('可读'), value: 'read' },
    { label: t('可写'), value: 'write' },
    { label: t('不可见'), value: 'none' },
  ];
}
