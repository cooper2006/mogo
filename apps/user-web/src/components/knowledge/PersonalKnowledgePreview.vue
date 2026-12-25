<template>
  <section class="preview-pane">
    <n-spin :show="loading">
      <PdfDocumentViewer
        v-if="previewUrl && previewKind === 'pdf'"
        :url="previewUrl"
        :title="title"
        :http-headers="previewHeaders"
      />
      <pre v-else-if="previewText !== null" class="text-preview" :aria-label="title">{{ previewText }}</pre>
      <iframe v-else-if="objectUrl && previewKind === 'document'" :src="objectUrl" :title="title"></iframe>
      <div v-else-if="objectUrl" class="image-wrap"><img :src="objectUrl" :alt="title" /></div>
      <div v-else-if="!loading" class="preview-message">
        <n-empty :description="message" />
        <n-button v-if="documentId" size="small" secondary @click="load">{{ t('knowledge.reload') }}</n-button>
      </div>
    </n-spin>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NButton, NEmpty, NSpin } from 'naive-ui'
import { fetchKnowledgeSourceDocument, fetchKnowledgeSourcePreview, knowledgeSourceAuthHeaders, knowledgeSourcePreviewUrl } from '../../api/knowledgeSources'
import PdfDocumentViewer from './PdfDocumentViewer.vue'
import { t } from '../../composables/i18n'

const props = defineProps<{ documentId: string; title: string }>()
const loading = ref(false)
const previewUrl = ref('')
const objectUrl = ref('')
const previewText = ref<string | null>(null)
const mimeType = ref('')
const message = ref(t('knowledge.no_preview'))
const previewHeaders = computed(() => knowledgeSourceAuthHeaders())
const previewKind = computed(() => {
  if (mimeType.value.includes('pdf')) return 'pdf'
  return mimeType.value.startsWith('image/') ? 'image' : 'document'
})

let loadSeq = 0
let unmounted = false

function clearPreview() {
  if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
  previewUrl.value = ''
  objectUrl.value = ''
  previewText.value = null
}

async function load() {
  const seq = ++loadSeq
  clearPreview()
  if (!props.documentId) {
    loading.value = false
    message.value = t('knowledge.not_uploaded')
    return
  }
  loading.value = true
  try {
    const document = await fetchKnowledgeSourceDocument(props.documentId)
    if (seq !== loadSeq || unmounted) return
    if (['queued', 'running', 'pending'].includes(document.previewStatus)) {
      message.value = t('knowledge.preview_generating')
      return
    }
    const mime = document.previewMimeType || document.mimeType
    if (mime.includes('pdf')) {
      mimeType.value = mime
      previewUrl.value = knowledgeSourcePreviewUrl(props.documentId)
    } else {
      const blob = await fetchKnowledgeSourcePreview(props.documentId)
      if (seq !== loadSeq || unmounted) return
      mimeType.value = blob.type || mime
      const type = mimeType.value.split(';')[0].trim().toLowerCase()
      if (['text/plain', 'text/markdown', 'text/csv', 'text/tab-separated-values', 'application/json', 'application/xml', 'text/xml'].includes(type)) {
        const text = await blob.text()
        if (seq !== loadSeq || unmounted) return
        previewText.value = text
      } else {
        objectUrl.value = URL.createObjectURL(blob)
      }
    }
  } catch (error: any) {
    if (seq !== loadSeq || unmounted) return
    const status = error?.message?.match(/Request failed: (\d+)/)?.[1]
    message.value = status === '409' ? t('knowledge.preview_pending') : status === '403' ? t('knowledge.preview_forbidden') : t('knowledge.preview_retry_failed')
  } finally {
    if (seq === loadSeq && !unmounted) loading.value = false
  }
}

watch(() => props.documentId, load, { immediate: true })
onBeforeUnmount(() => {
  unmounted = true
  loadSeq += 1
  clearPreview()
})
</script>

<style scoped>
.preview-pane{height:100%;min-height:0;overflow:hidden;border: 1px solid var(--mg-border);border-radius: 10px;background:var(--mg-bg-subtle)}.preview-pane :deep(.n-spin-container),.preview-pane :deep(.n-spin-content){height:100%}.preview-pane iframe{width:100%;height:100%;border: 0;background:var(--mg-palette-slate-0)}.image-wrap{display:grid;height:100%;place-items:center;overflow:auto;padding:18px}.image-wrap img{max-width:100%;max-height:100%;object-fit:contain}.preview-message{display:flex;height:100%;align-items:center;justify-content:center;flex-direction:column;gap:14px}
.text-preview {
  height: 100%;
  margin: 0;
  overflow: auto;
  padding: 16px;
  background: #ffffff;
  color: #172238;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font: 13px/1.65 ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
:global(html.theme-dark:not(.platform-windows) .preview-pane .text-preview) {
  background: #111827;
  color: #e2e8f0;
  color-scheme: dark;
}
</style>
