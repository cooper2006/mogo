// 038 出站审计日志页面的译文。
// 能力标识本身（tool.askai_http_* / tool.askai_mcp_* / browser.*）是 chat-api
// 运行时契约，展示层统一走 views/egress/egressLabels.ts 的映射表。
//
// 说明：映射表还用到「HTTP 工具」「MCP 工具」「工具」「浏览器」「未记录」
// 以及浏览器动作里的「修改」「删除」——这些已由 messages.ts / uncoveredMessages.ts
// 提供（在聚合中后展开），此处不重复定义，避免同一文案两处取值不一致。
// 「拒绝」已由 legacyMessages.ts 提供（Reject），此处同样不重复定义。
export const egressLabelMessages = {
  '读数据': { 'zh-CN': '读数据', 'en-US': 'Read data' },
  '切换页面': { 'zh-CN': '切换页面', 'en-US': 'Navigate' },
  '创建/提交': { 'zh-CN': '创建/提交', 'en-US': 'Submit / Create' },
  '上传/下载': { 'zh-CN': '上传/下载', 'en-US': 'File transfer' },
  '对外发送/发布': { 'zh-CN': '对外发送/发布', 'en-US': 'Publish / Send' },

  // 判定结果（event）
  '放行': { 'zh-CN': '放行', 'en-US': 'Allowed' },
  '目标缺失': { 'zh-CN': '目标缺失', 'en-US': 'Target missing' },

  // 判定原因（details.reason）
  '白名单命中': { 'zh-CN': '白名单命中', 'en-US': 'Allowlist matched' },
  '白名单未命中': { 'zh-CN': '白名单未命中', 'en-US': 'No allowlist match' },
  'IP 直连被拒（SSRF 防护）': { 'zh-CN': 'IP 直连被拒（SSRF 防护）', 'en-US': 'IP literal rejected (SSRF guard)' },
  '远端沙箱未实现': { 'zh-CN': '远端沙箱未实现', 'en-US': 'Remote sandbox not implemented' },
  '空 URL': { 'zh-CN': '空 URL', 'en-US': 'Empty URL' },
  '无出站地址': { 'zh-CN': '无出站地址', 'en-US': 'No outbound URL' },
  '出站检查超时': { 'zh-CN': '出站检查超时', 'en-US': 'Egress check timed out' },
  '目标 URL 缺失': { 'zh-CN': '目标 URL 缺失', 'en-US': 'Target URL missing' },
  '出站检查异常': { 'zh-CN': '出站检查异常', 'en-US': 'Egress check error' },
} as const;
