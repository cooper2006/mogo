import assert from 'node:assert/strict'
 import { readFileSync } from 'node:fs'
import test from 'node:test'
import { renderChartBlocks } from '../src/components/chat/chartRendering'
import { renderMermaidBlocks } from '../src/components/chat/mermaidRendering'

class FakeChart {
  constructor() {}
}

test('chart fallback table renders decoded payload as text, not markup', async () => {
  document.body.replaceChildren()
  const container = document.createElement('div')
  const canvas = document.createElement('canvas')
  canvas.className = 'chart-block'
  const malicious = '<img src=x onerror="window.__xss=1">'
  const payload = { type: 'bar', data: [{ name: malicious, value: '<script>window.__xss=2</script>' }] }
  canvas.dataset.chart = encodeURIComponent(JSON.stringify(payload))
  container.appendChild(canvas)
  document.body.appendChild(container)

  await renderChartBlocks('zh', async () => FakeChart)

  assert.equal(container.querySelector('img'), null)
  assert.equal(container.querySelector('script'), null)
  assert.equal((window as any).__xss, undefined)
  const table = container.querySelector('table')
  assert.ok(table)
  assert.match(table.textContent || '', /<img src=x onerror="window\.__xss=1">/)
  assert.match(table.textContent || '', /<script>window\.__xss=2<\/script>/)
})

test('mermaid fallback preview uses textContent for decoded data-raw', async () => {
  document.body.replaceChildren()
  ;(globalThis as any).t = (key: string) => key
  const raw = 'graph TD; A-->B<img src=x onerror="window.__xss=3">'
  const block = document.createElement('div')
  block.className = 'mermaid'
  block.dataset.raw = encodeURIComponent(raw)
  document.body.appendChild(block)

  ;(window as any).mermaid = {
    initialize: () => {},
    run: async () => {
      throw new Error('mermaid failed')
    },
  }

  await renderMermaidBlocks()

  assert.equal(block.querySelector('img'), null)
  assert.equal((window as any).__xss, undefined)
  assert.match(block.textContent || '', /<img src=x onerror="window\.__xss=3">/)
  assert.equal(block.classList.contains('mermaid'), false)
})

 test('ChatWindow inline fallbacks avoid dynamic innerHTML sinks', () => {
   const source = readFileSync(new URL('../../src/components/ChatWindow.vue', import.meta.url), 'utf8')

   const mermaidStart = source.indexOf('function renderMermaidBlocks()')
   const mermaidEnd = source.indexOf('/** 图表数据载体', mermaidStart)
   assert.ok(mermaidStart >= 0)
   assert.ok(mermaidEnd > mermaidStart)
   const mermaidFallback = source.slice(mermaidStart, mermaidEnd)
   assert.doesNotMatch(mermaidFallback, /innerHTML\s*=/)
   assert.match(mermaidFallback, /pre\.textContent\s*=\s*preview/)
   assert.match(mermaidFallback, /block\.replaceChildren\(error, pre\)/)

   const chartStart = source.indexOf('function renderChartAsTable(')
   const chartEnd = source.indexOf('/** 解析图表类型', chartStart)
   assert.ok(chartStart >= 0)
   assert.ok(chartEnd > chartStart)
   const chartFallback = source.slice(chartStart, chartEnd)
   assert.doesNotMatch(chartFallback, /innerHTML\s*=|rowsHtml/)
   assert.match(chartFallback, /textContent\s*=\s*String\(/)
   assert.match(chartFallback, /container\.replaceChildren\(table\)/)
 })
