// 009 钩子规则页面的译文（表格「作用域」「类型」列与新建/编辑下拉共用）。
// 值本身（tool / session / tenant、deny_tool / require_field / observe）是后端契约，
// 展示层统一走 views/hooks/hookRuleLabels.ts 的映射表，不直接渲染枚举原文。
export const hookRuleMessages = {
  '工具级': { 'zh-CN': '工具级', 'en-US': 'Tool level' },
  '会话级': { 'zh-CN': '会话级', 'en-US': 'Session level' },
  '租户级': { 'zh-CN': '租户级', 'en-US': 'Tenant level' },
  '拒绝工具': { 'zh-CN': '拒绝工具', 'en-US': 'Deny tool' },
  '要求字段': { 'zh-CN': '要求字段', 'en-US': 'Require field' },
  '观察': { 'zh-CN': '观察', 'en-US': 'Observe' },
  '未知作用域': { 'zh-CN': '未知作用域', 'en-US': 'Unknown scope' },
  '未知类型': { 'zh-CN': '未知类型', 'en-US': 'Unknown type' },
} as const;
