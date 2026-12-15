/**
 * 能力资产细分（`capability_assets.kind`）与技能创作模式（`authoringMode`）
 * → 展示文案的单一映射表。
 *
 * 后端契约：
 * - admin-api `services/capability_assets/registry.py`：kind ∈ rest / mcp / tool / connector；
 * - admin-api `services/skill_lifecycle.py`：authoringMode ∈ platform / package。
 *
 * 兜底：半开放字段，未知值原样回显（后端可能新增细分）。
 */
import { t } from '@/composables/i18n';
import { assetTypeLabel } from '@/api/assetTypes';

const CAPABILITY_KIND_KEYS: Record<string, string> = {
  rest: 'REST 接口',
  mcp: 'MCP 服务',
  tool: '工具',
  connector: '连接器',
};

const AUTHORING_MODE_KEYS: Record<string, string> = {
  platform: '平台创建',
  package: '包安装',
};

/** 能力资产细分 → 文案；未知值原样回显。 */
export function capabilityKindLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = CAPABILITY_KIND_KEYS[raw];
  return key ? t(key) : raw;
}

/** 技能创作模式 → 文案；未知值原样回显。 */
export function authoringModeLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = AUTHORING_MODE_KEYS[raw];
  return key ? t(key) : raw;
}

/**
 * 资产中心卡片副标题的细分文案：`kind` 的语义随资产类型变化。
 * - `capability_asset` → 能力细分（rest / mcp / tool / connector）；
 * - `skill` → 创作模式（platform / package）；
 * - 其余类型 `kind` 直接存的是资产类型（employee / dag_definition / *_template），
 *   走 `assetTypeLabel` 统一口径。
 */
export function assetCardKindLabel(assetType: string, kind?: string | null): string {
  if (assetType === 'capability_asset') return capabilityKindLabel(kind);
  if (assetType === 'skill') return authoringModeLabel(kind);
  return assetTypeLabel(String(kind ?? ''));
}
