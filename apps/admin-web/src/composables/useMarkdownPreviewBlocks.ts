import { computed, nextTick, onMounted, watch, type ComputedRef, type Ref } from 'vue'

/**
 * 原生文件预览的一个渲染块：纯文本行，或解析后的 markdown 片段。
 * `html` 由本模块生成并直接 v-html 注入，故所有取自文档的内容都已过 escapeHtml。
 */
export interface PreviewBlock {
  key: string
  type: 'text' | 'markdown'
  html: string
  text: string
  highlighted: boolean
}

interface MarkdownPreviewOptions {
  /** 预览类型：`html` 走消毒后整段注入，`markdown` 走分块解析，其它按纯文本逐行渲染。 */
  kind: () => string
  content: () => string
  /** 需要高亮并滚动定位的检索命中文本。 */
  highlightTexts: () => string[] | undefined
  /** 预览根节点，html 模式下用于定位首个命中节点并滚动到位。 */
  rootRef: Ref<HTMLElement | null>
}

export interface MarkdownPreviewState {
  blocks: ComputedRef<PreviewBlock[]>
  sanitizedHtml: ComputedRef<string>
}

/** 逐块扫描器的游标：携带行数组与当前位置，各块类型处理器共用并原地推进。 */
interface MarkdownScan {
  lines: string[]
  index: number
  output: PreviewBlock[]
}

function normalizeText(value: string): string {
  return String(value || '')
    .replace(/\s+/g, '')
    .replace(/[|，。、“”‘’：；（）()《》<>【】\[\]{}.,:;'"`~!！?？—_\-·]/g, '')
    .toLowerCase()
}

function escapeHtml(value: string): string {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function longestCommonSubstring(a: string, b: string): number {
  if (!a || !b) return 0
  const previous = new Array(b.length + 1).fill(0)
  const current = new Array(b.length + 1).fill(0)
  let best = 0
  for (let i = 1; i <= a.length; i += 1) {
    for (let j = 1; j <= b.length; j += 1) {
      if (a[i - 1] === b[j - 1]) {
        current[j] = previous[j - 1] + 1
        best = Math.max(best, current[j])
      } else {
        current[j] = 0
      }
    }
    for (let j = 0; j <= b.length; j += 1) {
      previous[j] = current[j]
      current[j] = 0
    }
  }
  return best
}

/**
 * 命中外层给定的高亮文本。除包含关系外还容忍一定比例的最长公共子串，
 * 因为检索片段与原文常有截断/标点差异。
 */
function isTargetMatch(text: string, targets: string[]): boolean {
  const normalized = normalizeText(text)
  if (!normalized || !targets.length) return false
  return targets.some((target) => {
    if (!target) return false
    if (normalized.includes(target) || target.includes(normalized)) return true
    const common = longestCommonSubstring(normalized, target)
    const base = Math.min(normalized.length, target.length)
    return base > 0 && common / base >= 0.58 && common >= Math.min(16, Math.max(6, Math.floor(base * 0.4)))
  })
}

function textBlocks(content: string, targets: string[]): PreviewBlock[] {
  return String(content || '').split(/\r?\n/).map((line, index) => ({
    key: `line-${index}`,
    type: 'text',
    html: escapeHtml(line || ' '),
    text: line,
    highlighted: isTargetMatch(line, targets),
  }))
}

function isMarkdownTableSeparator(line: string): boolean {
  const compact = line.replace(/[|\s:]/g, '')
  return compact.length > 0 && /^-+$/.test(compact)
}

function splitTableCells(line: string): string[] {
  return line.replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim())
}

function renderInlineMarkdown(value: string): string {
  return escapeHtml(value)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
}

/** 从 scan.index 开始收集 Markdown 表格，命中则推送块并返回 true。 */
function markdownTableBlock(scan: MarkdownScan, targets: string[]): boolean {
  const { lines } = scan
  const line = lines[scan.index] || ''
  // 表头行 + 紧跟的分隔行才构成表格；表格数据行需同时满足含 | 且非空。
  if (scan.index + 1 >= lines.length || !line.includes('|') || !isMarkdownTableSeparator(lines[scan.index + 1] || '')) {
    return false
  }
  const start = scan.index
  const header = splitTableCells(line)
  scan.index += 2
  const rows: string[][] = []
  while (scan.index < lines.length && String(lines[scan.index]).includes('|') && String(lines[scan.index]).trim()) {
    rows.push(splitTableCells(lines[scan.index] || ''))
    scan.index += 1
  }
  const rowHtml = rows.map((row) => {
    const text = row.join(' ')
    const cls = isTargetMatch(text, targets) ? ' class="native-preview-row-highlight"' : ''
    return `<tr${cls}>${row.map((cell) => `<td>${renderInlineMarkdown(cell)}</td>`).join('')}</tr>`
  }).join('')
  const text = [header.join(' '), ...rows.map((row) => row.join(' '))].join('\n')
  scan.output.push({
    key: `table-${start}`,
    type: 'markdown',
    html: `<div class="native-table-wrap"><table><thead><tr>${header.map((cell) => `<th>${renderInlineMarkdown(cell)}</th>`).join('')}</tr></thead><tbody>${rowHtml}</tbody></table></div>`,
    text,
    highlighted: isTargetMatch(text, targets),
  })
  return true
}

/** 从 scan.index 开始收集 ``` 围栏代码块，命中则推送块并返回 true。 */
function markdownCodeBlock(scan: MarkdownScan, targets: string[]): boolean {
  const { lines } = scan
  const start = scan.index
  const lang = (lines[start] || '').trim().slice(3).trim()
  const codeLines: string[] = []
  scan.index += 1
  while (scan.index < lines.length && !String(lines[scan.index]).trim().startsWith('```')) {
    codeLines.push(lines[scan.index] || '')
    scan.index += 1
  }
  if (scan.index < lines.length) scan.index += 1
  const text = codeLines.join('\n')
  scan.output.push({
    key: `code-${start}`,
    type: 'markdown',
    html: `<pre><code${lang ? ` data-lang="${escapeHtml(lang)}"` : ''}>${escapeHtml(text)}</code></pre>`,
    text,
    highlighted: isTargetMatch(text, targets),
  })
  return true
}

/** 从 scan.index 开始收集无序列表，命中则推送块并返回 true。 */
function markdownListBlock(scan: MarkdownScan, targets: string[]): boolean {
  const { lines } = scan
  if (!/^[-*+]\s+/.test((lines[scan.index] || '').trim())) return false
  const start = scan.index
  const items: string[] = []
  while (scan.index < lines.length && /^[-*+]\s+/.test(String(lines[scan.index]).trim())) {
    items.push(String(lines[scan.index]).trim().replace(/^[-*+]\s+/, ''))
    scan.index += 1
  }
  const text = items.join('\n')
  scan.output.push({
    key: `list-${start}`,
    type: 'markdown',
    html: `<ul>${items.map((item) => `<li>${renderInlineMarkdown(item)}</li>`).join('')}</ul>`,
    text,
    highlighted: isTargetMatch(text, targets),
  })
  return true
}

/** 从 scan.index 开始收集段落（遇空行、围栏或表格分隔即停），命中则推送块并返回 true。 */
function markdownParagraphBlock(scan: MarkdownScan, targets: string[]): boolean {
  const { lines } = scan
  if (!(lines[scan.index] || '').trim()) return false
  const start = scan.index
  const paragraph: string[] = []
  while (scan.index < lines.length && String(lines[scan.index]).trim() && !String(lines[scan.index]).trim().startsWith('```')) {
    // 段落内遇到「单元格行 + 分隔行」组合时让位给表格块。
    if (scan.index + 1 < lines.length && String(lines[scan.index]).includes('|') && isMarkdownTableSeparator(lines[scan.index + 1] || '')) break
    paragraph.push(String(lines[scan.index]).trim())
    scan.index += 1
  }
  const text = paragraph.join(' ')
  scan.output.push({
    key: `p-${start}`,
    type: 'markdown',
    html: `<p>${renderInlineMarkdown(text)}</p>`,
    text,
    highlighted: isTargetMatch(text, targets),
  })
  return true
}

function markdownBlocks(content: string, targets: string[]): PreviewBlock[] {
  const scan: MarkdownScan = { lines: String(content || '').split(/\r?\n/), index: 0, output: [] }
  while (scan.index < scan.lines.length) {
    const trimmed = (scan.lines[scan.index] || '').trim()
    if (!trimmed) {
      scan.index += 1
      continue
    }
    if (trimmed.startsWith('```')) {
      markdownCodeBlock(scan, targets)
      continue
    }
    if (markdownTableBlock(scan, targets)) continue
    const heading = /^(#{1,6})\s+(.+)$/.exec(trimmed)
    if (heading) {
      const level = Math.min(6, heading[1].length)
      const text = heading[2]
      scan.output.push({
        key: `heading-${scan.index}`,
        type: 'markdown',
        html: `<h${level}>${renderInlineMarkdown(text)}</h${level}>`,
        text,
        highlighted: isTargetMatch(text, targets),
      })
      scan.index += 1
      continue
    }
    if (markdownListBlock(scan, targets)) continue
    markdownParagraphBlock(scan, targets)
  }
  return scan.output
}

function sanitizeHtmlDocument(content: string): string {
  if (!content) return ''
  const parser = new DOMParser()
  const doc = parser.parseFromString(content, 'text/html')
  doc.querySelectorAll('script, iframe, object, embed, link, meta').forEach((node) => node.remove())
  doc.querySelectorAll('*').forEach((node) => {
    for (const attr of Array.from(node.attributes)) {
      const name = attr.name.toLowerCase()
      const value = attr.value.trim().toLowerCase()
      // 这里是在「剥离 javascript: URL」的消毒逻辑本身，不是使用它；
      // no-script-url 对消毒器里的模式串是误报（QA R11）。
      // eslint-disable-next-line no-script-url
      if (name.startsWith('on') || value.startsWith('javascript:')) {
        node.removeAttribute(attr.name)
      }
    }
  })
  return doc.body.innerHTML
}

/**
 * 原生文件预览的渲染状态与高亮定位，两端共用同一份实现。
 * 只承载 markdown/文本/html 的解析与高亮滚动；容器滚动与间距仍由各端组件自身的样式职责决定。
 */
export function useMarkdownPreviewBlocks(options: MarkdownPreviewOptions): MarkdownPreviewState {
  const normalizedTargets = computed(() => (options.highlightTexts() || [])
    .map((item) => normalizeText(item))
    .filter(Boolean))

  const blocks = computed<PreviewBlock[]>(() => {
    const kind = options.kind()
    if (kind === 'html') return []
    if (kind === 'markdown') return markdownBlocks(options.content(), normalizedTargets.value)
    return textBlocks(options.content(), normalizedTargets.value)
  })

  const sanitizedHtml = computed(() => (options.kind() === 'html' ? sanitizeHtmlDocument(options.content()) : ''))

  function applyHtmlHighlight() {
    const root = options.rootRef.value
    if (!root || options.kind() !== 'html' || !normalizedTargets.value.length) return
    root.querySelectorAll('.native-preview-highlight').forEach((node) => node.classList.remove('native-preview-highlight'))
    const candidates = Array.from(root.querySelectorAll('p, li, td, th, pre, blockquote, h1, h2, h3, h4, h5, h6, div'))
      .filter((node) => isTargetMatch(node.textContent || '', normalizedTargets.value))
    const target = candidates[0] as HTMLElement | undefined
    if (target) target.classList.add('native-preview-highlight')
  }

  async function scrollToHighlight() {
    await nextTick()
    applyHtmlHighlight()
    const root = options.rootRef.value
    const target = root?.querySelector('.native-preview-highlight, .native-preview-row-highlight') as HTMLElement | null
    target?.scrollIntoView({ block: 'center', inline: 'nearest' })
  }

  watch(() => [options.kind(), options.content(), options.highlightTexts()], () => {
    void scrollToHighlight()
  }, { deep: true })

  onMounted(() => {
    void scrollToHighlight()
  })

  return { blocks, sanitizedHtml }
}
