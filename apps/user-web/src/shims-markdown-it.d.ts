// markdown-it 在 mogo 的依赖清单里没有对应的 @types 包（上游用 @types/markdown-it），
// 这里补一份满足当前用法的本地类型声明，只覆盖项目实际调用到的 API。
declare module 'markdown-it' {
  export interface MarkdownItOptions {
    html?: boolean
    xhtmlOut?: boolean
    breaks?: boolean
    langPrefix?: string
    linkify?: boolean
    typographer?: boolean
    quotes?: string | string[]
    highlight?: (str: string, lang: string, attrs: string) => string
  }

  export interface MarkdownItEnv {
    [key: string]: unknown
  }

  export default class MarkdownIt {
    constructor(options?: MarkdownItOptions)
    /** 关闭内置规则（如 image/link/autolink），支持单条或列表。 */
    disable(rules: string | string[], ignoreInvalid?: boolean): this
    render(src: string, env?: MarkdownItEnv): string
    renderInline(src: string, env?: MarkdownItEnv): string
    parse(src: string, env?: MarkdownItEnv): unknown[]
  }
}
