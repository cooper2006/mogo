import type { LabelMap } from '../messages';

// i18n 存量缺口补齐（2026-12-11）：此前以中文原文作 t() key 但字典无条目，
// 英文界面回显中文。统一收录于此，键 = 中文原文，值 = zh-CN/en-US 双译文。
export const uiMissingMessages = {
  // === 命令面板与全局搜索（CommandPalette / BasicLayout）===
  '搜索页面或操作…': { 'zh-CN': '搜索页面或操作…', 'en-US': 'Search pages or actions…' },
  '没有匹配的页面': { 'zh-CN': '没有匹配的页面', 'en-US': 'No matching pages' },
  '选择': { 'zh-CN': '选择', 'en-US': 'Select' },
  '打开': { 'zh-CN': '打开', 'en-US': 'Open' },
  '切换浅色 / 深色主题': { 'zh-CN': '切换浅色 / 深色主题', 'en-US': 'Toggle light / dark theme' },
  '切换信息密度': { 'zh-CN': '切换信息密度', 'en-US': 'Toggle information density' },
  '跳转': { 'zh-CN': '跳转', 'en-US': 'Go to' },
  '全局搜索': { 'zh-CN': '全局搜索', 'en-US': 'Global search' },
  '信息密度': { 'zh-CN': '信息密度', 'en-US': 'Information density' },
  '紧凑': { 'zh-CN': '紧凑', 'en-US': 'Compact' },
  '舒适': { 'zh-CN': '舒适', 'en-US': 'Comfortable' },
  // === PPT 演示设置（PresentationSettingsPanel）===
  '配置内容规划与整页视觉生成所使用的模型。': {
    'zh-CN': '配置内容规划与整页视觉生成所使用的模型。',
    'en-US': 'Configure the models used for content planning and full-page visual generation.',
  },
  'PPT 生成只需内容与图片生成两类模型，保存时会逐项校验。': {
    'zh-CN': 'PPT 生成只需内容与图片生成两类模型，保存时会逐项校验。',
    'en-US': 'PPT generation needs only the content and image-generation model types; each item is validated on save.',
  },
  '尚未完成企业 PPT 模型配置。请配置两类模型后再生成 PPT。': {
    'zh-CN': '尚未完成企业 PPT 模型配置。请配置两类模型后再生成 PPT。',
    'en-US': 'Enterprise PPT model configuration is incomplete. Configure both model types before generating PPT.',
  },
  '请选择图片生成模型': { 'zh-CN': '请选择图片生成模型', 'en-US': 'Please select an image generation model' },
  // === 审批中心（ApprovalCenterPage / PortalApprovalPanel / PortalApprovalPage）===
  '审批中心': { 'zh-CN': '审批中心', 'en-US': 'Approval Center' },
  '集中处理两类审批来源：申领审批为门户真实申领单，可批准 / 拒绝 / 回收，决策即时生效；统一待办为工具 / SOP 审批票据，可直接批准或拒绝（走管理端 JWT 决策入口，与内部票据原文路径互补）。两类来源分栏呈现，互不混排。': {
    'zh-CN': '集中处理两类审批来源：申领审批为门户真实申领单，可批准 / 拒绝 / 回收，决策即时生效；统一待办为工具 / SOP 审批票据，可直接批准或拒绝（走管理端 JWT 决策入口，与内部票据原文路径互补）。两类来源分栏呈现，互不混排。',
    'en-US':
      'Handles two approval sources: request approvals are real portal request orders that can be approved / rejected / revoked with immediate effect; unified TODOs are tool / SOP approval tickets that can be approved or rejected directly (via the admin JWT decision entry, complementary to the internal ticket original path). The two sources are shown in separate panes and never mixed.',
  },
  '申领审批 · 可决策': { 'zh-CN': '申领审批 · 可决策', 'en-US': 'Request approvals · Decidable' },
  '统一待办 · 可决策': { 'zh-CN': '统一待办 · 可决策', 'en-US': 'Unified TODOs · Decidable' },
  '你正从工具测试页跳转审批：批准 / 拒绝完成后会自动返回，并恢复测试上下文，可直接「携带审批重试」。': {
    'zh-CN': '你正从工具测试页跳转审批：批准 / 拒绝完成后会自动返回，并恢复测试上下文，可直接「携带审批重试」。',
    'en-US':
      'You jumped to approvals from the tool test page: after approving / rejecting you will return automatically and the test context is restored, so you can directly "retry with approval".',
  },
  '返回继续测试': { 'zh-CN': '返回继续测试', 'en-US': 'Return and continue testing' },
  '申领审批': { 'zh-CN': '申领审批', 'en-US': 'Request approvals' },
  '统一待办（工具 / SOP）': { 'zh-CN': '统一待办（工具 / SOP）', 'en-US': 'Unified TODOs (tool / SOP)' },
  '未开启（默认关闭），影子双写未生效，统一待办为空属灰度期预期。': {
    'zh-CN': '未开启（默认关闭），影子双写未生效，统一待办为空属灰度期预期。',
    'en-US':
      'Disabled (off by default); shadow double-write is not in effect, so an empty unified TODO list is expected during the gray-release period.',
  },
  '开关': { 'zh-CN': '开关', 'en-US': 'Switch' },
  '已开启，待办由 R-7 旁路双写在审批签发时刻产生；若列表为空，说明开启后暂无新签发的审批（影子票据不回填存量）。': {
    'zh-CN': '已开启，待办由 R-7 旁路双写在审批签发时刻产生；若列表为空，说明开启后暂无新签发的审批（影子票据不回填存量）。',
    'en-US':
      'Enabled. TODOs are produced by the R-7 sidecar double-write at approval issuance time; an empty list means no new approvals have been issued since enabling (shadow tickets do not backfill existing ones).',
  },
  '统一待办列表': { 'zh-CN': '统一待办列表', 'en-US': 'Unified TODO list' },
  '确定要{action}票据 {ticket} 吗？': {
    'zh-CN': '确定要{action}票据 {ticket} 吗？',
    'en-US': 'Confirm {action} for ticket {ticket}?',
  },
  '已{action}票据 {ticket}，当前状态：{state}': {
    'zh-CN': '已{action}票据 {ticket}，当前状态：{state}',
    'en-US': 'Ticket {ticket} has been {action}. Current status: {state}',
  },
  '决策失败': { 'zh-CN': '决策失败', 'en-US': 'Decision failed' },
  '已定位到申领单': { 'zh-CN': '已定位到申领单', 'en-US': 'Located the request order' },
  '已聚焦资产': { 'zh-CN': '已聚焦资产', 'en-US': 'Asset focused' },
  '清除聚焦': { 'zh-CN': '清除聚焦', 'en-US': 'Clear focus' },
  '资产审批已并入「审批中心」；本页仅为旧入口兼容，请统一在审批中心处理申领审批。': {
    'zh-CN': '资产审批已并入「审批中心」；本页仅为旧入口兼容，请统一在审批中心处理申领审批。',
    'en-US':
      'Asset approvals have been merged into the "Approval Center"; this page is kept only for legacy entry compatibility. Handle request approvals uniformly in the Approval Center.',
  },
  // === 工具编辑页审批流（ToolEditPage）===
  '已挂起等待审批': { 'zh-CN': '已挂起等待审批', 'en-US': 'Suspended, awaiting approval' },
  '票据': { 'zh-CN': '票据', 'en-US': 'Ticket' },
  '该动作为高风险操作，需审批放行。批准后回到本页点「携带审批重试」即可继续。': {
    'zh-CN': '该动作为高风险操作，需审批放行。批准后回到本页点「携带审批重试」即可继续。',
    'en-US':
      'This action is high-risk and requires approval. After approval, return to this page and click "Retry with approval" to continue.',
  },
  '前往审批中心': { 'zh-CN': '前往审批中心', 'en-US': 'Go to Approval Center' },
  '携带审批重试': { 'zh-CN': '携带审批重试', 'en-US': 'Retry with approval' },
  '审批票据不可用，请重新测试。': {
    'zh-CN': '审批票据不可用，请重新测试。',
    'en-US': 'Approval ticket unavailable; please re-test.',
  },
  '审批上下文已恢复：确认审批已通过后，点击「携带审批重试」即可继续。': {
    'zh-CN': '审批上下文已恢复：确认审批已通过后，点击「携带审批重试」即可继续。',
    'en-US':
      'Approval context restored: once the approval is confirmed, click "Retry with approval" to continue.',
  },
  // === 仪表盘（DashboardPage）===
  '关键指标': { 'zh-CN': '关键指标', 'en-US': 'Key metrics' },
  '近 24 小时 · 每 5 分钟自动刷新': {
    'zh-CN': '近 24 小时 · 每 5 分钟自动刷新',
    'en-US': 'Last 24 hours · auto-refresh every 5 minutes',
  },
  // === 筛选/关键词通用（OrganizationUsersPage / KnowledgeDocumentsPage / SystemAuditPage）===
  '关键词': { 'zh-CN': '关键词', 'en-US': 'Keyword' },
  '当前筛选': { 'zh-CN': '当前筛选', 'en-US': 'Current filters' },
  '移除筛选': { 'zh-CN': '移除筛选', 'en-US': 'Remove filter' },
  '清除全部': { 'zh-CN': '清除全部', 'en-US': 'Clear all' },
  '取消选择': { 'zh-CN': '取消选择', 'en-US': 'Deselect' },
  // === 流量额度（TrafficAllocationsPage）===
  '用量': { 'zh-CN': '用量', 'en-US': 'Usage' },
  '加载项目额度失败': { 'zh-CN': '加载项目额度失败', 'en-US': 'Failed to load project quota' },
  '已清除该项目额度': { 'zh-CN': '已清除该项目额度', 'en-US': 'Project quota cleared' },
  // === 系统审计（SystemAuditPage）===
  '近 24 小时概览': { 'zh-CN': '近 24 小时概览', 'en-US': 'Last-24-hour overview' },
  '管理动作、Agent 活动与权限拒绝': {
    'zh-CN': '管理动作、Agent 活动与权限拒绝',
    'en-US': 'Admin actions, agent activity, and permission denials',
  },
  // === 模板管理（TemplateManagePage）===
  '已发布，无需重复发布；如需上架到门户请前往「资产上架」菜单': {
    'zh-CN': '已发布，无需重复发布；如需上架到门户请前往「资产上架」菜单',
    'en-US': 'Already published; re-publishing is unnecessary. To list on the portal, go to the "Asset Listing" menu.',
  },
  '发布前需通过 032 评测门禁': {
    'zh-CN': '发布前需通过 032 评测门禁',
    'en-US': 'Must pass the 032 evaluation gate before publishing',
  },
  '已发布模板不可删除，请先撤回': {
    'zh-CN': '已发布模板不可删除，请先撤回',
    'en-US': 'Published templates cannot be deleted; withdraw it first',
  },
  '门户在架模板不可删除，请先在「资产上架」下架': {
    'zh-CN': '门户在架模板不可删除，请先在「资产上架」下架',
    'en-US': 'Templates listed on the portal cannot be deleted; delist it under "Asset Listing" first',
  },
  '删除后不可恢复，已克隆副本不受影响，确认删除？': {
    'zh-CN': '删除后不可恢复，已克隆副本不受影响，确认删除？',
    'en-US': 'Deletion cannot be undone. Existing clones are unaffected. Delete this template?',
  },
  // === 连接器市场（ConnectorMarketPage）===
  '共 {n} 个': { 'zh-CN': '共 {n} 个', 'en-US': '{n} in total' },
  '连接器已删除': { 'zh-CN': '连接器已删除', 'en-US': 'Connector deleted' },
  '删除后不可恢复，已绑定该连接器的员工将失去调用能力，确认删除？': {
    'zh-CN': '删除后不可恢复，已绑定该连接器的员工将失去调用能力，确认删除？',
    'en-US': 'Deletion cannot be undone. Employees bound to this connector will lose access. Delete it?',
  },
  // === 钩子规则（HookRulesPage）===
  '编辑规则': { 'zh-CN': '编辑规则', 'en-US': 'Edit rule' },
  '规则类型': { 'zh-CN': '规则类型', 'en-US': 'Rule type' },
  '留空表示匹配全部工具': {
    'zh-CN': '留空表示匹配全部工具',
    'en-US': 'Leave empty to match all tools',
  },
  '如 query, filters': { 'zh-CN': '如 query, filters', 'en-US': 'e.g. query, filters' },
  '保存修改': { 'zh-CN': '保存修改', 'en-US': 'Save changes' },
  // === 知识文档（KnowledgeDocumentsPage）===
  '编辑知识文档': { 'zh-CN': '编辑知识文档', 'en-US': 'Edit knowledge document' },
  '文档名称': { 'zh-CN': '文档名称', 'en-US': 'Document name' },
  '描述': { 'zh-CN': '描述', 'en-US': 'Description' },
  '所属目录': { 'zh-CN': '所属目录', 'en-US': 'Directory' },
  '标签（逗号分隔）': { 'zh-CN': '标签（逗号分隔）', 'en-US': 'Tags (comma separated)' },
  '如 制度, 流程': { 'zh-CN': '如 制度, 流程', 'en-US': 'e.g. policy, process' },
  '文档名称不能为空': { 'zh-CN': '文档名称不能为空', 'en-US': 'Document name is required' },
  '文档已更新': { 'zh-CN': '文档已更新', 'en-US': 'Document updated' },
  '更新失败': { 'zh-CN': '更新失败', 'en-US': 'Update failed' },
  // === 资产中心（AssetsPage）===
  '资产已删除': { 'zh-CN': '资产已删除', 'en-US': 'Asset deleted' },
  '仅能力资产支持在此删除': {
    'zh-CN': '仅能力资产支持在此删除',
    'en-US': 'Only capability assets can be deleted here',
  },
  '请先下线该能力资产再删除': {
    'zh-CN': '请先下线该能力资产再删除',
    'en-US': 'Take this capability asset offline before deleting it',
  },
  '门户在架资产不可删除，请先在「资产上架」下架': {
    'zh-CN': '门户在架资产不可删除，请先在「资产上架」下架',
    'en-US': 'Assets listed on the portal cannot be deleted; delist it under "Asset Listing" first',
  },
  '删除后不可恢复，该能力资产的评级与申领记录不再可查，确认删除？': {
    'zh-CN': '删除后不可恢复，该能力资产的评级与申领记录不再可查，确认删除？',
    'en-US': 'Deletion cannot be undone. Rating and claim records of this capability asset will no longer be traceable. Delete it?',
  },
  '下线': { 'zh-CN': '下线', 'en-US': 'Take offline' },
  '已下线': { 'zh-CN': '已下线', 'en-US': 'Offline' },
  '已弃用': { 'zh-CN': '已弃用', 'en-US': 'Deprecated' },
  '资产已下线': { 'zh-CN': '资产已下线', 'en-US': 'Asset taken offline' },
  '下线失败': { 'zh-CN': '下线失败', 'en-US': 'Failed to take offline' },
  '下线后该资产在用户端门户不可见，且可以删除，确认下线？': {
    'zh-CN': '下线后该资产在用户端门户不可见，且可以删除，确认下线？',
    'en-US': 'Once offline, the asset is hidden from the user portal and becomes deletable. Take it offline?',
  },
} satisfies Record<string, LabelMap>;
