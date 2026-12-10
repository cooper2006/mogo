<script setup lang="ts">
import { ref } from 'vue'
import { useMarkdownPreviewBlocks } from '@/composables/useMarkdownPreviewBlocks'

const props = defineProps<{
  kind: string
  content: string
  highlightTexts?: string[]
}>()

const rootRef = ref<HTMLElement | null>(null)

const { blocks, sanitizedHtml } = useMarkdownPreviewBlocks({
  kind: () => props.kind,
  content: () => props.content,
  highlightTexts: () => props.highlightTexts,
  rootRef,
})
</script>

<template>
  <div ref="rootRef" class="native-preview" :class="`native-preview-${kind}`">
    <div v-if="kind === 'html'" class="native-preview-html" v-html="sanitizedHtml"></div>
    <template v-else>
      <div
        v-for="block in blocks"
        :key="block.key"
        class="native-preview-block"
        :class="{ 'native-preview-highlight': block.highlighted, 'native-preview-line': block.type === 'text' }"
        v-html="block.html"
      ></div>
    </template>
  </div>
</template>

<style scoped>
.native-preview {
  height: 100%;
  min-height: 100%;
  overflow: auto;
  padding: 24px;
  color: var(--mg-text-1);
  line-height: 1.75;
}

.native-preview-block,
.native-preview-html :deep(p),
.native-preview-html :deep(li),
.native-preview-html :deep(td),
.native-preview-html :deep(th),
.native-preview-html :deep(pre),
.native-preview-html :deep(blockquote),
.native-preview-html :deep(h1),
.native-preview-html :deep(h2),
.native-preview-html :deep(h3),
.native-preview-html :deep(h4),
.native-preview-html :deep(h5),
.native-preview-html :deep(h6) {
  border-radius: 8px;
  padding: 2px 4px;
}

.native-preview-line {
  min-height: 1.75em;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
}

.native-preview :deep(h1),
.native-preview :deep(h2),
.native-preview :deep(h3) {
  margin: 0.8em 0 0.35em;
  font-weight: 700;
  line-height: 1.3;
}

.native-preview :deep(p),
.native-preview :deep(ul),
.native-preview :deep(ol),
.native-preview :deep(pre),
.native-preview :deep(blockquote),
.native-table-wrap {
  margin: 0.65em 0;
}

.native-preview :deep(pre) {
  overflow: auto;
  border-radius: 8px;
  background: var(--mg-bg-app);
  color: var(--mg-text-1);
  padding: 12px;
}

.native-table-wrap {
  overflow-x: auto;
}

.native-preview :deep(table) {
  width: max-content;
  min-width: min(100%, 720px);
  border-collapse: collapse;
  background: var(--mg-bg-surface);
}

.native-preview :deep(th),
.native-preview :deep(td) {
  border: 1px solid var(--mg-border);
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
}

.native-preview :deep(th) {
  background: var(--mg-bg-subtle);
  font-weight: 700;
}

.native-preview-highlight,
.native-preview :deep(.native-preview-highlight),
.native-preview :deep(.native-preview-row-highlight > td) {
  background: rgba(251, 191, 36, 0.36);
  box-shadow: inset 0 0 0 1px rgba(245, 158, 11, 0.5);
}
</style>
