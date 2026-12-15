/**
 * 连接器市场：工具连通性测试结果（`last_test_status`）→ 展示文案。
 *
 * 后端契约（chat-api `services/external_tools.py::_record_test`）：
 * `passed` / `failed`，以及建行与未测试时的 `untested`（可能为空串）。
 * 兜底：审计类字段，未知值原样回显。
 */
import { t } from '@/composables/i18n';

const TEST_STATUS_KEYS: Record<string, string> = {
  passed: '通过',
  failed: '失败',
  untested: '未测试',
};

/** 最近测试结果 → 文案；空值显示占位符。 */
export function connectorTestStatusLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = TEST_STATUS_KEYS[raw];
  return key ? t(key) : raw;
}
