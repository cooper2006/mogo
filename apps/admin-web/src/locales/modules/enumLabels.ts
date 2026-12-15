// 跨页面枚举文案：信任评级原因、能力资产细分、配额告警、本体授权模式。
// 这些 key 此前散落在各页面字面量里或完全没有译文，统一收在这里，
// 对应的映射表见 views/trust-ratings/trustRatingLabels.ts 等。
export const enumLabelMessages = {
  // --- 信任评级变更原因（admin-api trust_rating/ratings.py CHANGE_REASONS + initial） ---
  '初始评级': { 'zh-CN': '初始评级', 'en-US': 'Initial rating' },
  '自动降级': { 'zh-CN': '自动降级', 'en-US': 'Auto downgrade' },
  '重置连续未达标': { 'zh-CN': '重置连续未达标', 'en-US': 'Reset streak' },
  '申请弃用': { 'zh-CN': '申请弃用', 'en-US': 'Deprecation requested' },

  // --- 能力资产细分（capability_assets.kind）：MCP 服务/工具/连接器 已有译文，此处只补 REST ---
  'REST 接口': { 'zh-CN': 'REST 接口', 'en-US': 'REST API' },
  // --- 技能创作模式（skills.lifecycle.authoringMode） ---
  '平台创建': { 'zh-CN': '平台创建', 'en-US': 'Platform-authored' },
  '包安装': { 'zh-CN': '包安装', 'en-US': 'Package installed' },

  // --- 配额告警类型（QUOTA_ALERT_KINDS） ---
  '超限': { 'zh-CN': '超限', 'en-US': 'Exceeded' },
  '接近上限': { 'zh-CN': '接近上限', 'en-US': 'Approaching limit' },
  '配额层不可读': { 'zh-CN': '配额层不可读', 'en-US': 'Quota layer unreadable' },

  // --- 本体授权模式（ontology grants.accessMode） ---
  '可读': { 'zh-CN': '可读', 'en-US': 'Read' },
  '可写': { 'zh-CN': '可写', 'en-US': 'Write' },
  '不可见': { 'zh-CN': '不可见', 'en-US': 'Hidden' },

  // --- 离线依赖源（sandbox-manager dependency_sources） ---
  '全局源': { 'zh-CN': '全局源', 'en-US': 'Global source' },
  '国内镜像': { 'zh-CN': '国内镜像', 'en-US': 'China mirror' },
  '自定义源': { 'zh-CN': '自定义源', 'en-US': 'Custom source' },
  '插件包': { 'zh-CN': '插件包', 'en-US': 'Plugin package' },
} as const;
