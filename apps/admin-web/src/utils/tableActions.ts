/**
 * 表格操作列统一工具（2026-11-19）。
 *
 * 视觉标准（以知识文档管理页红框为准）：
 * - Naive UI `NButton` size=small + tertiary（浅灰药丸）
 * - 语义色：普通=default / 危险=error / 主操作=primary / 警告=warning
 * - 线性 SVG 图标 + 文字，图标随按钮色（stroke=currentColor）
 *
 * 用于 n-data-table 的 `render(row)` 列，返回 VNode。调用方只需给动作描述，
 * 不再各自拼 props / 手写 SVG——消除各表格操作列样式漂移。
 */
import { h, type VNode } from 'vue'
import { NButton, NSpace } from 'naive-ui'
import { iconPaths, type TableAction, type TableActionIcon } from './tableActionIcons'

export type { TableAction, TableActionIcon, TableActionTone } from './tableActionIcons'

function iconVNode(icon: TableActionIcon): VNode {
  return h('svg', {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '2',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    class: 'mg-action-icon',
    'aria-hidden': 'true',
  }, iconPaths[icon].map((d) => h('path', { d })))
}

/** 单个统一风格的操作按钮（VNode），供 render 列或 h() 内使用。 */
export function actionButton(action: TableAction): VNode {
  const tone = action.tone || 'default'
  return h(NButton, {
    size: 'small',
    tertiary: true,
    type: tone === 'default' ? undefined : tone,
    disabled: action.disabled,
    loading: action.loading,
    title: action.title || action.label,
    onClick: action.onClick,
  }, {
    default: () => h('span', { class: 'mg-action-content' }, [
      action.icon ? iconVNode(action.icon) : null,
      h('span', action.label),
    ]),
  })
}

/** 一组操作按钮（NSpace size=6），用于 n-data-table 操作列 render。 */
export function actionSpace(actions: TableAction[]): VNode {
  return h(NSpace, { size: 6, class: 'mg-table-actions' }, {
    default: () => actions.map(actionButton),
  })
}
