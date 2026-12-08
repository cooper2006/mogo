import type { PromptGuideCategory, PromptGuideConfigTarget } from './promptGuideConfig'

export type PromptGuideNotice = {
  title: string
  description: string
  target: PromptGuideConfigTarget
  /** 中性引导：能力其实已就绪，只提示怎么用，因此不渲染「去配置」动作。 */
  hintOnly?: boolean
}

/** 内部知识库已有内容时，把「请先配置」换成中性引导。 */
export const INTERNAL_KNOWLEDGE_HINT_TITLE = '试试这样问'
export const INTERNAL_KNOWLEDGE_HINT_DESCRIPTION = '知识库已就绪，选一条下方快捷问题，或直接描述你要查的内容。'

/**
 * 解析分类被选中时要展示的提示条。
 * - 分类不需要配置 → 无提示；
 * - 需要配置但内部知识库已就绪 → 中性引导（hintOnly）；
 * - 其余 → 原有的「请先配置」引导。
 */
export function resolveCategoryNotice(
  category: PromptGuideCategory,
  options: { internalKnowledgeReady?: boolean } = {},
): PromptGuideNotice | null {
  if (!category.requiresConfig) return null
  if (category.key === 'internal' && options.internalKnowledgeReady) {
    return {
      title: INTERNAL_KNOWLEDGE_HINT_TITLE,
      description: INTERNAL_KNOWLEDGE_HINT_DESCRIPTION,
      target: category.configTarget || 'knowledge',
      hintOnly: true,
    }
  }
  return {
    title: category.configTitle || '需要先配置',
    description: category.configDescription || '配置完成后才能稳定使用这类能力。',
    target: category.configTarget || 'tools',
  }
}
