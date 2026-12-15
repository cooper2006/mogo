/**
 * 009 钩子规则：后端枚举 → 展示文案 / 语义色档的单一映射表。
 *
 * 表格列与新建/编辑下拉共用本表，避免同一枚举在两处各写一遍字面量。
 * 枚举值本身是后端契约（admin-api `routes/hooks.py` + `services/hooks_store.py`），
 * 改动本表只影响展示，不影响请求体。
 *
 * 兜底策略：遇到未知枚举回退 `未知作用域` / `未知类型`，不把原始 snake_case
 * 直接甩给用户（英文界面下尤其突兀）。
 */
import { t } from '@/composables/i18n';
import type { MgStatusTone } from '@/composables/mgStatus';

export interface HookEnumLabel {
  /** 展示文案（已按当前 locale 解析）。 */
  label: string;
  /** 语义色档，供 renderMgStatus / NTag 使用。 */
  tone: MgStatusTone;
}

/** 作用域枚举 → 文案 + 色档。 */
const SCOPE_LABELS: Record<string, { key: string; tone: MgStatusTone }> = {
  tool: { key: '工具级', tone: 'info' },
  session: { key: '会话级', tone: 'warning' },
  tenant: { key: '租户级', tone: 'neutral' },
};

/** 规则类型枚举 → 文案 + 色档。 */
const RULE_TYPE_LABELS: Record<string, { key: string; tone: MgStatusTone }> = {
  deny_tool: { key: '拒绝工具', tone: 'danger' },
  require_field: { key: '要求字段', tone: 'warning' },
  observe: { key: '观察', tone: 'info' },
};

/** 作用域下拉选项（顺序即界面展示顺序）。 */
export const HOOK_SCOPE_VALUES = Object.keys(SCOPE_LABELS) as Array<keyof typeof SCOPE_LABELS>;

/** 规则类型下拉选项（顺序即界面展示顺序）。 */
export const HOOK_RULE_TYPE_VALUES = Object.keys(RULE_TYPE_LABELS) as Array<keyof typeof RULE_TYPE_LABELS>;

/** 作用域枚举 → 展示文案 + 色档（未知值兜底）。 */
export function hookScopeLabel(scope?: string | null): HookEnumLabel {
  const hit = SCOPE_LABELS[String(scope ?? '').trim()];
  return hit ? { label: t(hit.key), tone: hit.tone } : { label: t('未知作用域'), tone: 'neutral' };
}

/** 规则类型枚举 → 展示文案 + 色档（未知值兜底）。 */
export function hookRuleTypeLabel(ruleType?: string | null): HookEnumLabel {
  const hit = RULE_TYPE_LABELS[String(ruleType ?? '').trim()];
  return hit ? { label: t(hit.key), tone: hit.tone } : { label: t('未知类型'), tone: 'neutral' };
}

/** 作用域下拉选项。 */
export function hookScopeOptions(): Array<{ label: string; value: string }> {
  return HOOK_SCOPE_VALUES.map((value) => ({ label: hookScopeLabel(value).label, value }));
}

/** 规则类型下拉选项。 */
export function hookRuleTypeOptions(): Array<{ label: string; value: string }> {
  return HOOK_RULE_TYPE_VALUES.map((value) => ({ label: hookRuleTypeLabel(value).label, value }));
}
