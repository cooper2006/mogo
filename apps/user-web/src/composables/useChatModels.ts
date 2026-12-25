import { computed, ref } from 'vue'
import { fetchChatModels, type ChatModelOption } from '../api/models'
import { t, type Locale } from './i18n'
import { chatChromeMessages } from '../locales/chatChromeMessages'

export function useChatModels(options: {
  getTenantId: () => string
  getLocale: () => Locale
  getPreferredModelId?: () => string
}) {
  const chatModels = ref<ChatModelOption[]>([])
  const selectedModelId = ref('')
  const modelLoadError = ref('')
  const modelsLoading = ref(false)
  let loadSeq = 0

  const selectedModel = computed(() => chatModels.value.find((item) => item.id === selectedModelId.value) || null)
  const modelSelectorLabel = computed(() => {
    if (modelsLoading.value) return t('chat.models_loading')
    if (modelLoadError.value) return t('chat.models_load_failed')
    if (selectedModel.value) return selectedModel.value.displayName || selectedModel.value.modelName
    const fallback = chatChromeMessages.noModel[options.getLocale()]
    if (chatModels.value.length) return chatModels.value[0]?.displayName || chatModels.value[0]?.modelName || fallback
    return fallback
  })

  // eslint-disable-next-line complexity -- existing complexity debt, scheduled for refactor
  async function loadChatModels() {
    // 首屏 onMounted 时登录态/租户可能还没就绪，此时发 tenant_id=default 会
    // 带不上有效 token 而 401。直接跳过，等 watch(() => props.tenantId) 重试。
    const tenantId = options.getTenantId()
    if (!tenantId || tenantId === 'default') return
    const seq = ++loadSeq
    try {
      modelsLoading.value = true
      modelLoadError.value = ''
      const items = await fetchChatModels(tenantId)
      if (seq !== loadSeq || tenantId !== options.getTenantId()) return
      chatModels.value = items
      const preferredModelId = options.getPreferredModelId?.() || ''
      if (preferredModelId && items.some((item) => item.id === preferredModelId)) {
        selectedModelId.value = preferredModelId
      } else if (!selectedModelId.value) {
        selectedModelId.value = items[0]?.id || ''
      } else if (!items.some((item) => item.id === selectedModelId.value)) {
        selectedModelId.value = items[0]?.id || ''
      }
    } catch (error: any) {
      if (seq !== loadSeq || tenantId !== options.getTenantId()) return
      chatModels.value = []
      selectedModelId.value = ''
      modelLoadError.value = String(error?.message || t('chat.models_load_failed'))
    } finally {
      if (seq === loadSeq) modelsLoading.value = false
    }
  }

  function selectChatModel(modelId: string) {
    selectedModelId.value = modelId
  }

  return {
    chatModels,
    selectedModelId,
    modelLoadError,
    modelsLoading,
    selectedModel,
    modelSelectorLabel,
    loadChatModels,
    selectChatModel,
  }
}
