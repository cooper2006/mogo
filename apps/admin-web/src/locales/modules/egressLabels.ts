// 038 出站审计日志页面的译文（表格「工具/能力」列）。
// 能力标识本身（tool.askai_http_* / tool.askai_mcp_* / browser.*）是 chat-api
// 运行时契约，展示层统一走 views/egress/egressLabels.ts 的映射表。
//
// 说明：映射表还用到「HTTP 工具」「MCP 工具」「工具」「浏览器」「未记录」
// 以及浏览器动作里的「修改」「删除」——这些已由 messages.ts / uncoveredMessages.ts
// 提供（在聚合中后展开），此处不重复定义，避免同一文案两处取值不一致。
export const egressLabelMessages = {
  '读数据': { 'zh-CN': '读数据', 'en-US': 'Read data' },
  '切换页面': { 'zh-CN': '切换页面', 'en-US': 'Navigate' },
  '创建/提交': { 'zh-CN': '创建/提交', 'en-US': 'Submit / Create' },
  '上传/下载': { 'zh-CN': '上传/下载', 'en-US': 'File transfer' },
  '对外发送/发布': { 'zh-CN': '对外发送/发布', 'en-US': 'Publish / Send' },
} as const;
