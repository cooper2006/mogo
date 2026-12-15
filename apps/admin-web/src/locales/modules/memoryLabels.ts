// 017 记忆治理页面的译文（表格「解析来源」「来源」列与详情抽屉共用）。
// 值本身（explicit / default / default_fallback / sediment、session）是后端契约，
// 展示层统一走 views/memories/memoryLabels.ts 的映射表，不直接渲染枚举原文。
//
// 说明：映射表还用到的「会话沉淀」「手动」「默认」三条已由 modules/legacyMessages.ts
// 提供（该模块在聚合中后展开），此处不重复定义，避免同一文案两处取值不一致。
export const memoryLabelMessages = {
  '显式指定': { 'zh-CN': '显式指定', 'en-US': 'Explicit' },
  '默认回落': { 'zh-CN': '默认回落', 'en-US': 'Default fallback' },
  '未知来源': { 'zh-CN': '未知来源', 'en-US': 'Unknown source' },
} as const;
