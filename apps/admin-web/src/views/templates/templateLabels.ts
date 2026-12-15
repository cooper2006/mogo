/**
 * 模板管理页（/templates）的枚举展示映射表。
 *
 * 两处枚举此前直接写在页面里：
 *   - `asset_type`：`employee_template` / `sop_template`，由 032 模板服务写入
 *     （`services/admin-api/app/services/templates/model.py` 的 `AssetTemplate`）。
 *   - `state`：`draft` / `published` / `offline`，模板自身的发布态，与上架态
 *     `listed`（portal_listings.published）分列展示。
 *
 * 约定：
 *   - 文案走 `t()`，因此调用方必须把 `columns` / `options` 放进 `computed`，
 *     否则切语言时不会刷新（普通常量数组只在 setup 时求值一次）。
 *   - 封闭枚举：未知取值回显原值，不硬造「未知类型」，避免掩盖后端新增枚举。
 */
import { t } from '@/composables/i18n';
import type { MgStatusTone } from '@/composables/mgStatus';
import type { TemplateAssetType } from '@/api/templates';

/** 模板类型 → 译文 key。 */
const ASSET_TYPE_KEYS: Record<TemplateAssetType, string> = {
  employee_template: '员工模板',
  sop_template: 'SOP 模板',
};

/** 模板发布态 → 译文 key + 语义色档。 */
const STATE_SPECS: Record<string, { key: string; tone: MgStatusTone }> = {
  draft: { key: '草稿', tone: 'neutral' },
  published: { key: '已发布', tone: 'success' },
  offline: { key: '已撤回', tone: 'warning' },
};

/** 模板类型标识 → 展示文案；未知类型原样回显。 */
export function templateTypeLabel(assetType: string): string {
  const key = ASSET_TYPE_KEYS[assetType as TemplateAssetType];
  return key ? t(key) : assetType;
}

/** 模板发布态标识 → 展示文案 + 色档；未知状态原样回显。 */
export function templateStateLabel(state: string): { label: string; tone: MgStatusTone } {
  const spec = STATE_SPECS[state];
  return spec ? { label: t(spec.key), tone: spec.tone } : { label: state, tone: 'neutral' };
}

/** 类型筛选下拉选项（含「全部」）。 */
export function templateTypeOptions(): Array<{ label: string; value: TemplateAssetType | 'all' }> {
  return [
    { label: t('全部'), value: 'all' },
    ...(Object.keys(ASSET_TYPE_KEYS) as TemplateAssetType[]).map((value) => ({
      label: t(ASSET_TYPE_KEYS[value]),
      value,
    })),
  ];
}
