/**
 * ③ Sandbox 执行记录：后端 `status` 枚举 → 展示文案 / 语义色档的单一映射表。
 *
 * 表格「状态」列与工具条状态下拉共用本表，避免同一枚举在两处各写一遍字面量。
 * 枚举值是后端契约，改动本表只影响展示，不影响请求体：
 * - 写入方 chat-api `execution_isolation/call_audit.py::record_call` 只写
 *   `succeeded` / `failed` / `rejected`（拒绝路径见 `record_rejected_code`）；
 * - `task_audit.py` 归档时同步 `rejected = (status == "rejected")`；
 * - admin-api `routes/sandbox_executions.py::_to_item` 原样透传。
 *
 * 兜底策略按「审计页不吞信息」处理：
 * - 空值 → `—` + neutral（无状态可展示）；
 * - 未知值 → 原样回显 + neutral，便于排查后端新增状态，不做「未知状态」吞掉；
 * - 历史别名 `success` / `error`（旧版下拉曾用过）按 `succeeded` / `failed` 归一，
 *   仅展示层归一，不回写请求。
 */
import { t } from '@/composables/i18n';
import type { MgStatusTone } from '@/composables/mgStatus';

export interface SandboxStatusLabel {
  /** 展示文案（已按当前 locale 解析）。 */
  label: string;
  /** 语义色档，供 renderMgStatus / NTag 使用。 */
  tone: MgStatusTone;
}

/** 状态枚举 → 文案 key + 色档。key 直接复用 messages.ts 内已有译文。 */
const STATUS_LABELS: Record<string, { key: string; tone: MgStatusTone }> = {
  succeeded: { key: '成功', tone: 'success' },
  failed: { key: '失败', tone: 'danger' },
  rejected: { key: '已拒绝', tone: 'warning' },
};

/** 旧版下拉用过的别名 → 现行枚举（仅展示层归一）。 */
const STATUS_ALIASES: Record<string, string> = {
  success: 'succeeded',
  error: 'failed',
};

/** 状态下拉选项的取值顺序（即界面展示顺序）。 */
export const SANDBOX_STATUS_VALUES = Object.keys(STATUS_LABELS);

/**
 * 状态枚举 → 展示文案 + 色档。
 *
 * @param status 后端 `status` 原值。
 * @param rejected 后端 `rejected` 标记；`status` 缺失但标记为真时按「已拒绝」展示。
 */
export function sandboxStatusLabel(status?: string | null, rejected?: boolean): SandboxStatusLabel {
  const raw = String(status ?? '').trim();
  const value = STATUS_ALIASES[raw] ?? raw;
  if (!value) {
    return rejected ? { label: t('已拒绝'), tone: 'warning' } : { label: '—', tone: 'neutral' };
  }
  const hit = STATUS_LABELS[value];
  return hit ? { label: t(hit.key), tone: hit.tone } : { label: raw, tone: 'neutral' };
}

/** 状态下拉选项：首项「全部状态」，其余按映射表顺序生成。 */
export function sandboxStatusOptions(): Array<{ label: string; value: string }> {
  return [
    { label: t('全部状态'), value: '' },
    ...SANDBOX_STATUS_VALUES.map((value) => ({ label: sandboxStatusLabel(value).label, value })),
  ];
}
