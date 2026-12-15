// 053 模板管理页的译文（表格「类型」「发布状态」列与类型筛选下拉）。
//
// 「员工模板」「SOP 模板」已由 messages.ts 内联条目提供，「草稿」由
// legacyMessages.ts 提供，「上架状态」「描述」「操作」「已上架」「未上架」
// 也已存在——此处只补此前完全缺失的 key，避免同一文案两处取值不一致。
export const templateLabelMessages = {
  '发布状态': { 'zh-CN': '发布状态', 'en-US': 'Publish state' },
  '已发布': { 'zh-CN': '已发布', 'en-US': 'Published' },
  '已撤回': { 'zh-CN': '已撤回', 'en-US': 'Withdrawn' },
  '非草稿模板原件只读，不可编辑': {
    'zh-CN': '非草稿模板原件只读，不可编辑',
    'en-US': 'Only draft templates are editable; the original is read-only',
  },
  '编辑名称 / 描述 / 内容 JSON': {
    'zh-CN': '编辑名称 / 描述 / 内容 JSON',
    'en-US': 'Edit name / description / content JSON',
  },
  '请填写模板名称': { 'zh-CN': '请填写模板名称', 'en-US': 'Please enter a template name' },
  '模板已创建（草稿）': { 'zh-CN': '模板已创建（草稿）', 'en-US': 'Template created (draft)' },
  '编辑模板': { 'zh-CN': '编辑模板', 'en-US': 'Edit template' },
  '内容 JSON 格式不正确，须为 JSON 对象': {
    'zh-CN': '内容 JSON 格式不正确，须为 JSON 对象',
    'en-US': 'Invalid content JSON; it must be a JSON object',
  },
  '模板已更新': { 'zh-CN': '模板已更新', 'en-US': 'Template updated' },
  '发布成功（门禁已通过），可在「资产上架」菜单上架到门户': {
    'zh-CN': '发布成功（门禁已通过），可在「资产上架」菜单上架到门户',
    'en-US': 'Published (gate passed). You can now list it on the portal via the "Asset listing" menu',
  },
  '模板已删除': { 'zh-CN': '模板已删除', 'en-US': 'Template deleted' },
  '克隆完成，副本已生成': { 'zh-CN': '克隆完成，副本已生成', 'en-US': 'Clone complete; the copy has been created' },
} as const;
