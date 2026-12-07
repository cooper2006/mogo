import { h, type VNodeChild } from 'vue'

/**
 * 状态标签渲染助手（界面设计方案 §5.3）
 *
 * 统一输出「圆点 + 文字 + 边框」的双通道标签，避免各页 NTag 只用颜色区分状态。
 * 样式来自 base.css §12.3 的 .mg-status--* 语义类，深浅主题自动跟随令牌。
 *
 * 与 admin-web/src/composables/mgStatus.ts 同源（两端独立构建，故各自一份）。
 *
 * 用法（表格列 render）：
 *   render: (row) => renderMgStatus(t('启用'), row.status === 'active' ? 'success' : 'neutral')
 */
export type MgStatusTone = 'success' | 'warning' | 'danger' | 'info' | 'neutral'

export function renderMgStatus(label: string, tone: MgStatusTone = 'neutral'): VNodeChild {
  return h('span', { class: `mg-status mg-status--${tone}` }, label)
}

/**
 * 常见业务状态 → 语义档映射，供各页复用，避免每页重写 `=== 'active' ? ...` 链。
 */
export const MG_STATUS_TONES = {
  active: 'success',
  enabled: 'success',
  success: 'success',
  completed: 'success',
  approved: 'success',
  running: 'success',
  online: 'success',
  verified: 'success',
  session_exposed: 'success',
  pending: 'warning',
  waiting: 'warning',
  review: 'warning',
  unverified: 'warning',
  runtime_failed: 'warning',
  disabled: 'neutral',
  inactive: 'neutral',
  archived: 'neutral',
  offline: 'neutral',
  none: 'neutral',
  failed: 'danger',
  error: 'danger',
  rejected: 'danger',
  not_exposed: 'danger',
  unsupported: 'danger',
  processing: 'info',
} as const satisfies Record<string, MgStatusTone>

export function toneOfStatus(status: string): MgStatusTone {
  return (MG_STATUS_TONES as Record<string, MgStatusTone>)[status] ?? 'neutral'
}
