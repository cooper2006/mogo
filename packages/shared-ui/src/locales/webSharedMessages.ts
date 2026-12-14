// LabelMap 结构在此内联，避免共享包反向依赖具体 app 的 locales 入口。
// 与 apps/admin-web/src/locales/messages.ts 的 `Record<Locale, string>` 保持一致。
type LabelMap = Record<'zh-CN' | 'en-US', string>

/**
 * 双端共享组件的 i18n 键（user-web 命名空间口径：plugins.* / skills.detail.* /
 * toolActivation.* / ui.cancel / ui.type）。
 *
 * 这些键服务「两端逐字节同源的组件」（PluginInstallDialog / PluginAvailability /
 * SkillPackageDetails / skillSourceLabel / toolActivation），取值与 user-web 字典
 * 一致；键形按 admin 端 LabelMap（'zh-CN'/'en-US'）书写。
 * 修改任一侧文案后需同步另一侧对应命名空间，并跑 check_web_shared_parity。
 */
export const webSharedMessages: Record<string, LabelMap> = {
  'plugins.add': { 'zh-CN': '添加插件', 'en-US': 'Add Plugin' },
  'plugins.install': { 'zh-CN': '安装并检查', 'en-US': 'Install and Check' },
  'plugins.spec': { 'zh-CN': 'npm 包及版本，或安装地址', 'en-US': 'npm package and version, or install URL' },
  'plugins.remote': { 'zh-CN': '在线安装', 'en-US': 'Online install' },
  'plugins.local': { 'zh-CN': '本地上传', 'en-US': 'Local upload' },
  'plugins.archive': { 'zh-CN': '插件安装包', 'en-US': 'Plugin archive' },
  'plugins.archiveHelp': { 'zh-CN': '上传 .tgz 或 .tar.gz 包，最大 100 MiB。安装后会检查 DSH 加载和 MOGO 会话能力。', 'en-US': 'Upload a .tgz or .tar.gz bundle up to 100 MiB. DSH loading and MOGO session exposure will be checked.' },
  'plugins.diagnosis': { 'zh-CN': '可用性诊断', 'en-US': 'Availability diagnosis' },
  'plugins.verify': { 'zh-CN': '重新检查', 'en-US': 'Check again' },
  'plugins.failureNextStep': { 'zh-CN': '可先点击“重新检查”。若仍失败，请根据上方原始错误检查插件版本、依赖和服务器访问安装源的网络；在检查通过前不要启用。', 'en-US': 'Try “Check again”. If it still fails, use the raw error above to check the plugin version, dependencies, and server access to the package source. Do not enable it until the check passes.' },
  'plugins.detectedToolsList': { 'zh-CN': '发现的工具：{names}', 'en-US': 'Detected tools: {names}' },
  'plugins.specHelp': { 'zh-CN': '推荐固定版本的 npm 包，如 dsh-translate@0.2.20，从配置的 npm 源获取。也支持公开的 HTTPS Git 或 tarball 地址，服务器需能访问该地址。安装后检查 DSH 加载和会话工具；实际调用需在新对话中验证。', 'en-US': 'Use a fixed npm version such as dsh-translate@0.2.20, fetched from the configured npm registry. Public HTTPS Git or tarball URLs are also supported if the server can reach them. Installation checks DSH loading and session tools; verify actual invocation in a new conversation.' },
  'plugins.retryPreparation': { 'zh-CN': '重试准备', 'en-US': 'Retry preparation' },
  'plugins.environmentPreparing': { 'zh-CN': '正在安装并检查插件运行环境，完成前不可启用。', 'en-US': 'Installing and checking the plugin environment. It cannot be enabled yet.' },
  'plugins.uiBadge': { 'zh-CN': '插件 UI 不显示', 'en-US': 'Plugin UI unavailable' },
  'plugins.uiLimit': { 'zh-CN': '安装检查会识别插件的工具、Skill、命令和浏览器模块。浏览器模块仅表示已发现，页面入口仍需单独验证。', 'en-US': 'Installation checks tools, Skills, commands, and browser modules. A detected browser module does not mean its page has been verified.' },
  'plugins.availability.session_exposed': { 'zh-CN': '会话可发现·调用未验证', 'en-US': 'Visible in session · invocation untested' },
  'plugins.availability.verified': { 'zh-CN': '已实际调用', 'en-US': 'Invoked successfully' },
  'plugins.availability.not_exposed': { 'zh-CN': '会话不可用', 'en-US': 'Unavailable in session' },
  'plugins.availability.unverified': { 'zh-CN': '待验证', 'en-US': 'Unverified' },
  'plugins.availability.failed': { 'zh-CN': '检查失败', 'en-US': 'Check failed' },
  'plugins.availability.runtime_failed': { 'zh-CN': '运行时加载失败', 'en-US': 'Runtime loading failed' },
  'plugins.reason.invocation_not_verified': { 'zh-CN': '工具已进入 MOGO 会话；尚未实际调用，不能保证业务效果。', 'en-US': 'Tools are visible in a MOGO session. Actual invocation and outcomes remain untested.' },
  'plugins.reason.invocation_verified': { 'zh-CN': '已在 MOGO 对话中成功调用至少一个插件工具。', 'en-US': 'At least one plugin tool completed successfully in a MOGO conversation.' },
  'plugins.reason.tools_missing_from_session': { 'zh-CN': 'DSH 已发现工具，但 MOGO 会话未开放全部工具。', 'en-US': 'DSH found tools, but the MOGO session does not expose all of them.' },
  'plugins.reason.no_global_tool_detected': { 'zh-CN': '包已加载，但未发现全局工具。Hooks、界面插件等需要单独适配或人工验证。', 'en-US': 'Bundle loaded, but no global tool was detected. Hooks and UI extensions need separate adaptation or manual verification.' },
  'plugins.reason.legacy_not_assessed': { 'zh-CN': '历史安装记录尚未检查。', 'en-US': 'This existing installation has not been assessed.' },
  'plugins.reason.not_assessed': { 'zh-CN': '尚未完成可用性评估。', 'en-US': 'Availability has not been assessed.' },
  'plugins.check.package': { 'zh-CN': '插件包安装', 'en-US': 'Bundle installed' },
  'plugins.check.runtime': { 'zh-CN': 'DSH 运行时加载', 'en-US': 'DSH runtime loaded' },
  'plugins.check.session': { 'zh-CN': 'MOGO 会话发现工具', 'en-US': 'MOGO session discovered tools' },
  'plugins.check.invocation': { 'zh-CN': '实际调用验证', 'en-US': 'Actual invocation tested' },
  'skills.detail.name': { 'zh-CN': '名称', 'en-US': 'Name' },
  'skills.detail.description': { 'zh-CN': '描述', 'en-US': 'Description' },
  'skills.detail.source': { 'zh-CN': '来源', 'en-US': 'Source' },
  'skills.detail.source_shared_by': { 'zh-CN': '由 {name} 分享', 'en-US': 'Shared by {name}' },
  'skills.detail.source_shared': { 'zh-CN': '企业成员分享', 'en-US': 'Shared by an organization member' },
  'skills.detail.source_market_named': { 'zh-CN': 'Skills 市场 · {name}', 'en-US': 'Skills marketplace · {name}' },
  'skills.detail.source_market': { 'zh-CN': 'Skills 市场', 'en-US': 'Skills marketplace' },
  'skills.detail.source_zip_named': { 'zh-CN': '本地 ZIP · {name}', 'en-US': 'Local ZIP · {name}' },
  'skills.detail.source_zip': { 'zh-CN': '本地 ZIP 安装', 'en-US': 'Installed from a local ZIP' },
  'skills.detail.source_imported': { 'zh-CN': '外部导入', 'en-US': 'External import' },
  'skills.detail.scenario': { 'zh-CN': '适用场景', 'en-US': 'When to use' },
  'skills.detail.slug': { 'zh-CN': '标识', 'en-US': 'Slug' },
  'skills.detail.version': { 'zh-CN': '版本', 'en-US': 'Version' },
  'skills.detail.files': { 'zh-CN': '文件数量', 'en-US': 'Files' },
  'skills.detail.digest': { 'zh-CN': '安装包摘要', 'en-US': 'Package digest' },
  'skills.detail.children': { 'zh-CN': '内部 Skill（{count}）', 'en-US': 'Internal Skills ({count})' },
  'skills.detail.unnamed': { 'zh-CN': '未命名 Skill', 'en-US': 'Unnamed Skill' },
  'skills.no_desc': { 'zh-CN': '未填写技能描述', 'en-US': 'No description' },
  'skills.type.ordinary': { 'zh-CN': '普通 Skill', 'en-US': 'Standard Skill' },
  'skills.type.expert_package': { 'zh-CN': '专家包', 'en-US': 'Expert Package' },
  'skills.type.workflow': { 'zh-CN': '工作流', 'en-US': 'Workflow' },
  'skills.type.style': { 'zh-CN': '写作规范', 'en-US': 'Style Guide' },
  'toolActivation.selectRequired': { 'zh-CN': '请先选择允许 Agent 使用的 MCP 工具，最多 {limit} 个。', 'en-US': 'Select MCP tools for the Agent first, up to {limit} tools.' },
  'toolActivation.overLimit': { 'zh-CN': 'MCP 已选择 {count} 个工具，超过上限 {limit} 个，请减少后再启用。', 'en-US': '{count} MCP tools are selected, exceeding the limit of {limit}. Remove some before enabling.' },
  'toolActivation.selectionLimit': { 'zh-CN': '最多只能选择 {limit} 个 MCP 工具。', 'en-US': 'You can select at most {limit} MCP tools.' },
  'toolActivation.unnamed': { 'zh-CN': '未命名工具', 'en-US': 'Unnamed tool' },
  'toolActivation.enableConfirm': { 'zh-CN': '确认启用「{name}」吗？启用后会参与 Agent / Skill 的工具选择。', 'en-US': 'Enable “{name}”? Agents and Skills will be able to select it.' },
  'toolActivation.disableConfirm': { 'zh-CN': '确认禁用「{name}」吗？禁用后 Agent / Skill 将无法继续调用。', 'en-US': 'Disable “{name}”? Agents and Skills will no longer be able to call it.' },
  'ui.cancel': { 'zh-CN': '取消', 'en-US': 'Cancel' },
  'ui.type': { 'zh-CN': '类型', 'en-US': 'Type' },
}
