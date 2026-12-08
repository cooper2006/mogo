import assert from 'node:assert/strict'
import {
  INTERNAL_KNOWLEDGE_HINT_DESCRIPTION,
  INTERNAL_KNOWLEDGE_HINT_TITLE,
  resolveCategoryNotice,
} from '../src/components/chat/promptGuideNotice'
import type { PromptGuideCategory } from '../src/components/chat/promptGuideConfig'

function category(overrides: Partial<PromptGuideCategory> = {}): PromptGuideCategory {
  return {
    key: 'internal',
    label: '内部知识',
    icon: '',
    tone: 'guide-tone-internal',
    requiresConfig: true,
    configTarget: 'knowledge',
    configTitle: '请先配置内部知识库',
    configDescription: '创建知识库或上传内部资料后即可使用',
    items: [],
    ...overrides,
  }
}

// 1. 知识库确实为空：保持原来的「请先配置」引导，且带「去配置」动作。
const empty = resolveCategoryNotice(category(), { internalKnowledgeReady: false })
assert.equal(empty?.title, '请先配置内部知识库')
assert.equal(empty?.description, '创建知识库或上传内部资料后即可使用')
assert.equal(empty?.target, 'knowledge')
assert.equal(empty?.hintOnly, undefined)

// 2. 已有内容：换成中性引导，不再要求「去配置」。
const ready = resolveCategoryNotice(category(), { internalKnowledgeReady: true })
assert.equal(ready?.title, INTERNAL_KNOWLEDGE_HINT_TITLE)
assert.equal(ready?.description, INTERNAL_KNOWLEDGE_HINT_DESCRIPTION)
assert.equal(ready?.target, 'knowledge')
assert.equal(ready?.hintOnly, true)

// 3. 未探测到就绪状态（缺省 false）时按未就绪处理，避免谎报可用。
assert.equal(resolveCategoryNotice(category())?.hintOnly, undefined)

// 4. 不需要配置的分类一律不弹提示。
assert.equal(resolveCategoryNotice(category({ requiresConfig: false }), { internalKnowledgeReady: true }), null)

// 5. 中性引导只对 internal 生效：其他需配置分类即使已就绪也仍给配置引导。
const tools = resolveCategoryNotice(
  category({ key: 'tools', configTarget: 'tools', configTitle: '连接系统需要先配置' }),
  { internalKnowledgeReady: true },
)
assert.equal(tools?.title, '连接系统需要先配置')
assert.equal(tools?.target, 'tools')
assert.equal(tools?.hintOnly, undefined)

// 6. 缺省文案兜底：分类未提供 configTitle/configDescription 时不产出空串。
const bare = resolveCategoryNotice(category({ configTitle: undefined, configDescription: undefined, configTarget: undefined }))
assert.equal(bare?.title, '需要先配置')
assert.equal(bare?.target, 'tools')
assert.ok((bare?.description || '').length > 0)

console.log('prompt guide notice tests passed')
