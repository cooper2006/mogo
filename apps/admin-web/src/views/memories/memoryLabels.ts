/**
 * 017 记忆治理：后端枚举 → 展示文案 / 语义色档的单一映射表。
 *
 * 表格「解析来源」「来源」两列与详情抽屉共用本表，避免同一枚举在多处
 * 各写一遍字面量。枚举值本身是后端契约：
 * - `resolved_from`（封闭四值）：admin-api `routes/memories.py::_resolved_from`
 *   与 chat-api `endpoints/memory.py::_resolved_from` 同款规则现算，不落库；
 * - `source_type`（半开放）：`app/memory/sediment.py` 只写 `session`，
 *   其余为空表示人工创建。
 *
 * 兜底策略：`resolved_from` 是封闭枚举，未知值回退 `未知来源`；
 * `source_type` 是自由文本字段，未知值原样回显（不吞掉信息）。
 */
import { t } from '@/composables/i18n';
import type { MgStatusTone } from '@/composables/mgStatus';

export interface MemoryEnumLabel {
  /** 展示文案（已按当前 locale 解析）。 */
  label: string;
  /** 语义色档，供 renderMgStatus / NTag 使用。 */
  tone: MgStatusTone;
}


/** 记忆范围枚举 → 展示文案（封闭三值；未知值原样回显）。 */
const SCOPE_LABELS: Record<string, string> = {
  personal: '个人',
  project: '项目',
  department: '部门',
};

/** 记忆范围（声明 `scope` / 解析后 `actual_scope`）→ 展示文案。 */
export function memoryScopeLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = SCOPE_LABELS[raw];
  return key ? t(key) : raw;
}

/** 记忆范围 → NTag 语义色档（部门橙 / 项目蓝 / 个人灰）。 */
export function memoryScopeTagType(value?: string | null): 'default' | 'info' | 'warning' {
  const raw = String(value ?? '').trim();
  return raw === 'department' ? 'warning' : raw === 'project' ? 'info' : 'default';
}
/** 解析来源枚举 → 文案 + 色档（契约 §响应回显，无 legacy_alias）。 */
const RESOLVED_FROM_LABELS: Record<string, { key: string; tone: MgStatusTone }> = {
  explicit: { key: '显式指定', tone: 'info' },
  default: { key: '默认', tone: 'neutral' },
  default_fallback: { key: '默认回落', tone: 'warning' },
  sediment: { key: '会话沉淀', tone: 'success' },
};

/** 来源枚举 → 文案 + 色档（空串 = 人工创建）。 */
const SOURCE_TYPE_LABELS: Record<string, { key: string; tone: MgStatusTone }> = {
  session: { key: '会话沉淀', tone: 'success' },
};

/** 人工创建的来源文案（`source_type` 为空时使用）。 */
const MANUAL_SOURCE = { key: '手动', tone: 'neutral' } as const;

/** 解析来源枚举 → 展示文案 + 色档（未知值兜底）。 */
export function memoryResolvedFromLabel(value?: string | null): MemoryEnumLabel {
  const hit = RESOLVED_FROM_LABELS[String(value ?? '').trim()];
  return hit ? { label: t(hit.key), tone: hit.tone } : { label: t('未知来源'), tone: 'neutral' };
}

/**
 * 来源枚举 → 展示文案 + 色档。
 *
 * 空 `source_type` 按人工创建显示「手动」；命中已知枚举走表；
 * 其余（客户端自报的自定义值）原样回显，属业务数据不翻译。
 */
export function memorySourceTypeLabel(value?: string | null): MemoryEnumLabel {
  const raw = String(value ?? '').trim();
  if (!raw) return { label: t(MANUAL_SOURCE.key), tone: MANUAL_SOURCE.tone };
  const hit = SOURCE_TYPE_LABELS[raw];
  return hit ? { label: t(hit.key), tone: hit.tone } : { label: raw, tone: 'neutral' };
}
