// 055 菜单管理页的译文（只读表格列标题、变更预览字段名、操作提示）。
//
// 「路径」「名称」「类型」「图标」「字段」「保存失败」「恢复失败」等
// 已由 messages.ts / legacyMessages.ts 提供，此处只补此前缺失的 key。
export const menuManageMessages = {
  '跳转目标': { 'zh-CN': '跳转目标', 'en-US': 'Redirect target' },
  '显示': { 'zh-CN': '显示', 'en-US': 'Shown' },
  '隐藏': { 'zh-CN': '隐藏', 'en-US': 'Hidden' },
  '中文名': { 'zh-CN': '中文名', 'en-US': 'Chinese name' },
  '英文名': { 'zh-CN': '英文名', 'en-US': 'English name' },
  '顺序': { 'zh-CN': '顺序', 'en-US': 'Order' },
  '（默认）': { 'zh-CN': '（默认）', 'en-US': '(default)' },
  '旧路径重定向': { 'zh-CN': '旧路径重定向', 'en-US': 'Legacy redirect' },
  '隐藏页面': { 'zh-CN': '隐藏页面', 'en-US': 'Hidden page' },
  '菜单配置已保存，侧边栏已更新': {
    'zh-CN': '菜单配置已保存，侧边栏已更新',
    'en-US': 'Menu configuration saved; the sidebar has been updated',
  },
  '已恢复默认菜单': { 'zh-CN': '已恢复默认菜单', 'en-US': 'Default menu restored' },
  '确定恢复默认菜单？所有自定义显示、顺序与名称都会被清除。': {
    'zh-CN': '确定恢复默认菜单？所有自定义显示、顺序与名称都会被清除。',
    'en-US': 'Restore the default menu? All custom visibility, order and names will be cleared.',
  },
  '有未保存的菜单变更，确定离开吗？': {
    'zh-CN': '有未保存的菜单变更，确定离开吗？',
    'en-US': 'You have unsaved menu changes. Leave anyway?',
  },
} as const;
