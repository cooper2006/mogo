/**
 * 045 统一生命周期（§4.2）—— 资产类型单一口径。
 *
 * 资产中心 / 资产评级 / 资产上架三个面共用同一存储类型坐标系；与后端
 * admin-api `app/services/asset_types.py`、chat-api `services/portal/listings.py`
 * 的六类保持同步。展示类别（mcp / tool / connector）是 capability_asset 的
 * 细分，不是资产类型。
 */
import { t } from '@/composables/i18n';

export type AssetType =
  | 'skill'
  | 'capability_asset'
  | 'employee'
  | 'dag_definition'
  | 'employee_template'
  | 'sop_template';

/** 045 前的旧评级类型：仅用于既有 trust_ratings 行的展示，不进目录/上架坐标。 */
export type LegacyTrustAssetType = 'agent' | 'workflow';

export const ASSET_TYPES: readonly AssetType[] = [
  'skill', 'capability_asset', 'employee', 'dag_definition', 'employee_template', 'sop_template',
];

const LABEL_KEYS: Record<AssetType | LegacyTrustAssetType, string> = {
  skill: '技能',
  capability_asset: '能力资产',
  employee: '数字员工',
  dag_definition: '编排',
  employee_template: '员工模板',
  sop_template: 'SOP 模板',
  agent: 'Agent',
  workflow: '工作流',
};

/** 类型徽标文案（zh 回落键本身；en 走 messages 翻译）。未知类型回落能力资产。 */
export function assetTypeLabel(type: string): string {
  return t(LABEL_KEYS[type as AssetType | LegacyTrustAssetType] ?? '能力资产');
}