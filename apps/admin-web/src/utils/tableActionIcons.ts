/** 表格操作列线性图标（24x24，stroke=currentColor），admin/user 两侧同源。 */
export type TableActionIcon =
  | 'preview' | 'delete' | 'edit' | 'move' | 'publish' | 'clone'
  | 'change' | 'recalculate' | 'manage' | 'offline' | 'restore'
  | 'detail' | 'approve' | 'archive' | 'share'
  | 'check' | 'close'

export type TableActionTone = 'default' | 'error' | 'primary' | 'warning' | 'success'

export interface TableAction {
  label: string
  icon?: TableActionIcon
  tone?: TableActionTone
  onClick?: () => void
  disabled?: boolean
  loading?: boolean
  title?: string
}

export const iconPaths: Record<TableActionIcon, string[]> = {
  preview: ['M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z', 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z'],
  delete: ['M3 6h18', 'M8 6V4h8v2', 'M6 6l1 16h10l1-16', 'M10 11v6', 'M14 11v6'],
  edit: ['M12 20h9', 'M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z'],
  move: ['M12 3v18', 'M3 12h18', 'M8 7l4-4 4 4', 'M8 17l4 4 4-4', 'M7 8l-4 4 4 4', 'M17 8l4 4-4 4'],
  publish: ['M12 16V4', 'M7 9l5-5 5 5', 'M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3'],
  clone: ['M8 8h11a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z', 'M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3'],
  change: ['M4 7h11', 'M12 4l3 3-3 3', 'M20 17H9', 'M12 14l-3 3 3 3'],
  recalculate: ['M20 12a8 8 0 1 1-2.34-5.66', 'M20 4v5h-5'],
  manage: ['M4 6h16', 'M4 12h16', 'M4 18h16', 'M9 4v4', 'M15 10v4', 'M7 16v4'],
  offline: ['M18.36 6.64a9 9 0 1 1-12.73 0', 'M12 2v10'],
  restore: ['M3 12a9 9 0 1 0 3-6.7', 'M3 4v5h5', 'M12 8v5l3 2'],
  detail: ['M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z', 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z'],
  approve: ['M20 6L9 17l-5-5'],
  // 审批决策按钮（061 审批中心）：check=通过，close=拒绝。
  // 这两个名字一度未登记在此表，iconPaths[icon] 取到 undefined 后 .map 抛
  // TypeError，导致 render 在「查看」之后中断，批准/拒绝按钮永远渲染不出来。
  check: ['M20 6L9 17l-5-5'],
  close: ['M18 6L6 18', 'M6 6l12 12'],
  archive: ['M3 5h18v4H3z', 'M5 9v11h14V9', 'M10 13h4'],
  share: ['M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M8.6 10.5l6.8-4', 'M8.6 13.5l6.8 4'],
}
