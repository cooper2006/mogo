function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical)
  if (value !== null && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]))
  }
  return value
}

function contract(tool) {
  return {
    name: String(tool.name),
    description: String(tool.description ?? ''),
    schema: canonical(tool.parameters ?? tool.schema ?? tool.inputSchema ?? null),
  }
}

export function modelToolContracts(tools) {
  return tools.map(contract).sort((left, right) => left.name.localeCompare(right.name))
}

export function capabilityToolContracts(tools) {
  return tools.map(contract).sort((left, right) => left.name.localeCompare(right.name))
}

// dsh 0.2.3-alpha.4 起 `ctx.tools.schemas()` 被移除（工具执行器改为根注册表，
// `ctx.tools.getAll()` 只列选中根注册表的条目——PTC 根下只有 run_code）。
// 等价语义是 `visible(scope)`：列出该作用域解析到的候选定义。这里投影成
// name/description/parameters，保持旧 `schemas()` 的消费形状。
export function visibleToolSchemas(tools, scope) {
  const visible = tools?.visible?.(scope)
  if (visible === undefined) return []
  return [...visible.values()]
    .filter(tool => typeof tool?.name === 'string')
    .map(tool => ({ name: tool.name, description: tool.description, parameters: tool.parameters }))
}
