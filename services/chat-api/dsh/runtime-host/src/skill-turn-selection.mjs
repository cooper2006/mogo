export const HOST_TURN_CONTEXT_ALLOWED = Object.freeze(new Set([
  'knowledge_qa_enabled', 'knowledge_base_ids', 'images', 'documents', 'browser_resume', 'writing_style',
]))

export function resolveSkillTurnContext(modelProfile, value) {
  const input = value && typeof value === 'object' && !Array.isArray(value) ? { ...value } : {}
  const profile = modelProfile?.skillProfile
  let skillName
  const selectedSkillId = String(input.selected_skill_id || '')
  let selectedSkill
  if (selectedSkillId) {
    if (selectedSkillId.startsWith('dsh_plugin_skill:')) {
      const match = /^dsh_plugin_skill:([0-9a-f]{24}):([A-Za-z0-9_-]+)$/.exec(selectedSkillId)
      const decodedName = match ? Buffer.from(match[2], 'base64url').toString('utf8') : ''
      const plugin = match && modelProfile?.plugins?.find(item => item.installation_id === match[1])
      const skill = plugin?.skills?.find(item => item.name === decodedName && item.userInvocable === true)
      if (!plugin || !skill) throw new Error('selected plugin Skill is unavailable in this immutable Runtime Profile')
      skillName = skill.name
      selectedSkill = {
        sourceId: selectedSkillId,
        displayName: skill.name,
        sourceScope: 'plugin',
        pluginName: plugin.name,
        provider: skill.provider,
        source: skill.source,
      }
    } else {
      const skill = profile?.skills?.find(item => item.source_id === selectedSkillId)
      if (skill === undefined) throw new Error('selected Skill is unavailable in this immutable Runtime Profile')
      skillName = skill.name
      selectedSkill = {
        sourceId: skill.source_id,
        displayName: String(skill.display_name || skill.name),
        sourceScope: skill.source_scope,
      }
    }
  }
  const selectedStyleId = String(input.selected_writing_skill_id || '')
  if (selectedStyleId) {
    const style = profile?.writingStyles?.find(item => item.source_id === selectedStyleId)
    if (style === undefined) throw new Error('selected writing standard is unavailable in this immutable Runtime Profile')
    input.writing_style = { name: style.name, instructions: style.instructions }
  }
  // Host boundary allowlist: only fields the host runtime itself consumes may
  // cross this boundary. Capability / governance fields owned by the chat-api
  // side (user_request, approval_ticket_id, language) are stripped here so the
  // strict turnContext validation downstream never reports them as unknown
  // fields. selected_* skill refs were resolved above and are dropped too.
  const context = {}
  for (const key of Object.keys(input)) {
    if (HOST_TURN_CONTEXT_ALLOWED.has(key)) {
      context[key] = input[key]
    }
  }
  return { context, skillName, selectedSkill }
}

export function invokeSelectedSkill(skillName, text) {
  return skillName ? `/${skillName}\n${text}` : text
}
