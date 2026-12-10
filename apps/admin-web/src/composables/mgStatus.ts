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
  published: 'success',
  passed: 'success',
  ok: 'success',
  healthy: 'success',
  session_exposed: 'success',
  pending: 'warning',
  waiting: 'warning',
  review: 'warning',
  draft: 'warning',
  preparing: 'warning',
  unverified: 'warning',
  runtime_failed: 'warning',
  expired: 'warning',
  warning: 'warning',
  disabled: 'neutral',
  inactive: 'neutral',
  archived: 'neutral',
  offline: 'neutral',
  revoked: 'neutral',
  none: 'neutral',
  not_installed: 'neutral',
  default: 'neutral',
  failed: 'danger',
  error: 'danger',
  rejected: 'danger',
  not_exposed: 'danger',
  unsupported: 'danger',
  abnormal: 'danger',
  danger: 'danger',
  processing: 'info',
  info: 'info',
} as const satisfies Record<string, MgStatusTone>

export function toneOfStatus(status: string): MgStatusTone {
  return (MG_STATUS_TONES as Record<string, MgStatusTone>)[status] ?? 'neutral'
}

/**
 * n-tag 的 type → 语义档映射。
 *
 * 页面里遗留的 `<n-tag :type="...">` 表达状态时，type 直接给出语义档；
 * 'default'（naive-ui 的默认灰）对应 neutral。迁移到 .mg-status 时用这个表
 * 把既有 type 表达式原样搬过去，避免逐页重写三元链。
 */
export const MG_TAG_TYPE_TONES = {
  success: 'success',
  error: 'danger',
  danger: 'danger',
  warning: 'warning',
  info: 'info',
  default: 'neutral',
} as const satisfies Record<string, MgStatusTone>

export function toneOfTagType(type: string): MgStatusTone {
  return (MG_TAG_TYPE_TONES as Record<string, MgStatusTone>)[type] ?? 'neutral'
}
