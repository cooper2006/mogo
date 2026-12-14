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
import { iconPaths, type TableAction, type TableActionIcon } from '@mogo/shared-ui/utils/tableActionIcons'

export type { TableAction, TableActionIcon, TableActionTone } from '@mogo/shared-ui/utils/tableActionIcons'

function iconVNode(icon: TableActionIcon): VNode {
  // 兜底：图标名未登记时退化为空路径，绝不让一个笔误把整行 render 打断
  // （曾经 iconPaths['check'] 为 undefined，.map 抛错后按钮整批消失）。
  const paths = iconPaths[icon] ?? []
  if (import.meta.env.DEV && !iconPaths[icon]) {
    // 类型收紧是第一道防线；这条告警兜住「icon 被声明成 string 绕过联合类型」的情况。
    console.warn(
      `[tableActions] 未登记的图标名 "${icon}"，已退化为无图标。可用图标：${Object.keys(iconPaths).join(', ')}`,
    )
  }
  return h('svg', {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '2',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    class: 'mg-action-icon',
    'aria-hidden': 'true',
  }, paths.map((d) => h('path', { d })))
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
