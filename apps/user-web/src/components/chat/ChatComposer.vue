<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ChatModelOption } from '../../api/models'
import { fetchSelectableSkills, type SelectableSkillItem, type SelectableSkillPage } from '../../api/skills'
import { fetchPortalEmployees, type PortalEmployeeItem } from '../../api/employees'
import { t, useLocale } from '../../composables/i18n'
import type { ChatDocumentKind, PendingDocument } from './types'
import { NModal } from 'naive-ui'
import SkillFeedbackPanel from '../skills/SkillFeedbackPanel.vue'
import ComposerActionButton from './ComposerActionButton.vue'
import {
  useComposerCapabilities,
  type ComposerCapabilityPanelName,
  type ComposerCapabilitySelection,
} from '../../composables/useComposerCapabilities'
import ComposerAttachmentMenu from './ComposerAttachmentMenu.vue'
import ComposerCapabilityPanel from './ComposerCapabilityPanel.vue'

interface PendingImage {
  file: File
  previewUrl: string
}

const props = defineProps<{
  running: boolean
  stopping?: boolean
  isNewSessionView: boolean
  chatModels: ChatModelOption[]
  selectedModelId: string
  modelSelectorLabel: string
  modelLoadError?: string
  docIcon: (type: string) => string
  userId?: string
  tenantId?: string
  allowKnowledge?: boolean
  allowSkills?: boolean
  /** 067：会话 id，用于拉取会话能力基线；新建会话为空串 → 按偏好预填。 */
  sessionId?: string
}>()

const emit = defineEmits<{
  (e: 'send', payload: { text: string; images: File[]; documents: PendingDocument[]; knowledgeQaEnabled: boolean; selectedSkillId?: string; modelId?: string; employeeId?: string; selectedPluginIds?: string[]; ontology?: { scope: 'all' | 'selected'; ids: string[] }; memoryScope?: string; knowledgeBaseIds?: string[] }): void
  (e: 'stop'): void
  (e: 'select-model', modelId: string): void
  (e: 'image-preview', payload: { src: string; alt: string }): void
}>()

const { locale } = useLocale()

const userInput = ref('')
const composerInputRef = ref<HTMLTextAreaElement | null>(null)
const pendingImages = ref<PendingImage[]>([])
const pendingDocuments = ref<PendingDocument[]>([])
const imageInputRef = ref<HTMLInputElement | null>(null)
const documentInputRef = ref<HTMLInputElement | null>(null)
const attachmentMenuOpen = ref(false)
const attachmentMenuRef = ref<HTMLElement | null>(null)
// 067：⊕ 菜单「本轮能力」——候选只读、状态仅本轮，默认值取会话基线（066）。
const capability = useComposerCapabilities({ userId: props.userId, tenantId: props.tenantId })
const capabilityOpenPanel = capability.openPanel
const capabilityOptions = capability.options
const capabilitySelection = capability.selection
const capabilityLoading = capability.loading
const capabilityDegraded = capability.degraded
const capabilityNotice = capability.notice
/** 知识问答开关与面板同源：避免本地默认值覆盖服务端基线回落（FR-014）。 */
const knowledgeQaEnabled = computed({
  get: () => capabilitySelection.knowledgeQaEnabled,
  set: (value: boolean) => {
    capabilitySelection.knowledgeQaEnabled = value === true
  },
})
const modelDropdownOpen = ref(false)
const modelSelectorRef = ref<HTMLElement | null>(null)
// 模型下拉面板：Teleport 到 body 最外层渲染，避免被 ChatWindow 的 overflow-hidden 裁剪；
// 位置用 fixed 基于触发按钮 rect 计算，列表过长时启用滚动条。
const modelDropdownPanelRef = ref<HTMLElement | null>(null)
const modelDropdownPanelStyle = ref<Record<string, string>>({})
const skillPickerOpen = ref(false)
const skillPickerLoading = ref(false)
const skillPickerLoadingMore = ref(false)
const skillPickerScope = ref<'all' | 'user' | 'organization'>('all')
const skillPickerKeyword = ref('')
const skillPickerCursor = ref('')
const skillPickerHasMore = ref(false)
const skillPickerItems = ref<SelectableSkillItem[]>([])
const activeSkillIndex = ref(-1)
const selectedSkill = ref<SelectableSkillItem | null>(null)
const organizationFeedbackVisible = ref(false)
const skillPickerRef = ref<HTMLElement | null>(null)
const skillTriggerRange = ref<{ start: number; end: number } | null>(null)
const isComposingText = ref(false)
let skillPickerRequestSeq = 0
let skillPickerSearchTimer: ReturnType<typeof setTimeout> | null = null

// 051 FR-003：员工选择器（仅新会话可见；数据源 GET /api/employees 可用项）。
const employeeOptions = ref<PortalEmployeeItem[]>([])
const employeeLoading = ref(false)
const selectedEmployeeId = ref<string | null>(null)
const employeePickerOpen = ref(false)
const employeePickerRef = ref<HTMLElement | null>(null)
let employeeLoadSeq = 0

async function loadEmployeeOptions() {
  if (!props.userId || !props.isNewSessionView) return
  const seq = ++employeeLoadSeq
  employeeLoading.value = true
  try {
    const page = await fetchPortalEmployees()
    if (seq !== employeeLoadSeq) return
    employeeOptions.value = page.items.filter((item) => item.available === true)
  } catch {
    if (seq === employeeLoadSeq) employeeOptions.value = []
  } finally {
    if (seq === employeeLoadSeq) employeeLoading.value = false
  }
}

function toggleEmployeePicker() {
  if (props.running) return
  employeePickerOpen.value = !employeePickerOpen.value
  if (employeePickerOpen.value && !employeeOptions.value.length) void loadEmployeeOptions()
}

function selectEmployee(id: string | null) {
  selectedEmployeeId.value = id
  employeePickerOpen.value = false
}

function clearSelectedEmployee() {
  selectedEmployeeId.value = null
}

const selectedEmployeeName = computed(() => {
  const item = employeeOptions.value.find((entry) => entry.id === selectedEmployeeId.value)
  return item ? item.name : t('chat.employee.none')
})

const skillScopeOptions = computed<Array<{ key: 'all' | 'user' | 'organization'; label: string }>>(() => [
  { key: 'all', label: locale.value === 'zh' ? '全部' : 'All' },
  { key: 'user', label: locale.value === 'zh' ? '我的' : 'Mine' },
  { key: 'organization', label: locale.value === 'zh' ? '企业' : 'Org' },
])

function autoResizeComposerInput() {
  const el = composerInputRef.value
  if (!el) return
  el.style.height = ''
  el.style.height = `${el.scrollHeight}px`
}

function resetComposerInputHeight() {
  const el = composerInputRef.value
  if (!el) return
  el.style.height = ''
}

function revokePendingImage(url: string) {
  try {
    URL.revokeObjectURL(url)
  } catch {
    // ignore
  }
}

function closeAttachmentMenu() {
  attachmentMenuOpen.value = false
}

/** 067：⊕ 菜单「本轮能力」入口——首次展开时拉候选并按会话基线预填。 */
function openCapabilityPanel(name: ComposerCapabilityPanelName) {
  closeSkillPicker()
  capability.togglePanel(name)
  if (capabilityOpenPanel.value === name) {
    void capability.hydrate(props.sessionId || '', { userId: props.userId, tenantId: props.tenantId })
  }
}

function onCapabilityChange(patch: Partial<ComposerCapabilitySelection>) {
  capability.applyPatch(patch)
  if ('skillId' in patch) syncSkillFromCapability()
}

/** 面板选技能 → 同步输入区技能 chip（单一状态源，避免双入口分叉）。 */
function syncSkillFromCapability() {
  const id = capabilitySelection.skillId
  if (!id) {
    selectedSkill.value = null
    return
  }
  const option = capabilityOptions.skills.find((item) => item.value === id)
  selectedSkill.value = {
    id,
    tenantId: props.tenantId || 'default',
    name: option?.label || id,
    description: '',
    scenario: '',
    type: 'ordinary',
    sourceScope: 'user',
    enabled: true,
  }
}

/** 本轮已发出：改选不延续，状态回到会话基线（FR-002）。 */
function restoreCapabilityBaseline() {
  selectedSkill.value = null
  capability.restoreBaseline()
}

function closeSkillPicker() {
  skillPickerOpen.value = false
  activeSkillIndex.value = -1
  skillTriggerRange.value = null
}

function toggleAttachmentMenu() {
  attachmentMenuOpen.value = !attachmentMenuOpen.value
}

function openImagePicker() {
  imageInputRef.value?.click()
}

function openDocumentPicker() {
  documentInputRef.value?.click()
}

function selectImageAttachment() {
  closeAttachmentMenu()
  openImagePicker()
}

function selectDocumentAttachment() {
  closeAttachmentMenu()
  openDocumentPicker()
}

function toggleKnowledgeQa() {
  if (props.allowKnowledge === false) return
  knowledgeQaEnabled.value = !knowledgeQaEnabled.value
  closeAttachmentMenu()
}

function disableKnowledgeQa() {
  knowledgeQaEnabled.value = false
}

function enableKnowledgeQa() {
  if (props.allowKnowledge === false) return
  knowledgeQaEnabled.value = true
  closeAttachmentMenu()
}

function removePendingImage(index: number) {
  const item = pendingImages.value[index]
  if (!item) return
  revokePendingImage(item.previewUrl)
  pendingImages.value.splice(index, 1)
}

function removePendingDocument(index: number) {
  pendingDocuments.value.splice(index, 1)
}

function detectDocumentType(file: File): ChatDocumentKind | null {
  const name = String(file.name || '').toLowerCase()
  if (name.endsWith('.pdf')) return 'pdf'
  if (name.endsWith('.docx') || name.endsWith('.doc')) return 'docx'
  if (name.endsWith('.pptx') || name.endsWith('.ppt')) return 'pptx'
  if (name.endsWith('.md')) return 'md'
  if (name.endsWith('.txt')) return 'txt'
  if (name.endsWith('.html') || name.endsWith('.htm')) return 'html'
  if (name.endsWith('.xlsx') || name.endsWith('.xlsm') || name.endsWith('.xls')) return 'xlsx'
  if (name.endsWith('.csv') || name.endsWith('.tsv')) return 'xlsx'
  return null
}

function addImageFiles(files: File[]) {
  for (const file of files) {
    if (!(file.type || '').startsWith('image/')) continue
    const previewUrl = URL.createObjectURL(file)
    pendingImages.value.push({ file, previewUrl })
  }
}

function onImageSelected(event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.files || input.files.length === 0) return
  addImageFiles(Array.from(input.files))
  input.value = ''
}

function onComposerPaste(event: ClipboardEvent) {
  if (props.running) return
  const items = Array.from(event.clipboardData?.items || [])
  const imageFiles = items
    .filter((item) => item.kind === 'file' && item.type.startsWith('image/'))
    .map((item) => item.getAsFile())
    .filter((file): file is File => Boolean(file))
  if (imageFiles.length === 0) return
  event.preventDefault()
  closeSkillPicker()
  closeAttachmentMenu()
  addImageFiles(imageFiles)
  nextTick(() => {
    composerInputRef.value?.focus()
  })
}

function onDocumentSelected(event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.files || input.files.length === 0) return
  const files = Array.from(input.files)
  for (const file of files) {
    const kind = detectDocumentType(file)
    if (!kind) continue
    pendingDocuments.value.push({ file, kind })
  }
  input.value = ''
}

function toggleModelDropdown() {
  if (props.running) return
  modelDropdownOpen.value = !modelDropdownOpen.value
  if (modelDropdownOpen.value) {
    nextTick(() => positionModelDropdownPanel())
  }
}

function positionModelDropdownPanel() {
  const anchor = modelSelectorRef.value
  if (!anchor) return
  const rect = anchor.getBoundingClientRect()
  const gap = 10
  // 向上弹出（composer 位于窗口底部），右缘与触发按钮对齐。
  const bottom = Math.max(8, window.innerHeight - rect.top + gap)
  const right = Math.max(8, window.innerWidth - rect.right)
  modelDropdownPanelStyle.value = { bottom: `${bottom}px`, right: `${right}px` }
}

function onWindowReposition() {
  if (modelDropdownOpen.value) positionModelDropdownPanel()
}

/** 用户在本会话里手动点选过模型后，偏好预填不再覆盖（066 FR-027 可临时改）。 */
const modelPickedByUser = ref(false)

function selectChatModel(modelId: string) {
  modelPickedByUser.value = true
  emit('select-model', modelId)
  modelDropdownOpen.value = false
}

function onGlobalPointerDown(event: Event) {
  const target = event.target as Node | null
  if (!target) return
  const attachmentRoot = attachmentMenuRef.value
  if (attachmentMenuOpen.value && attachmentRoot && !attachmentRoot.contains(target)) {
    closeAttachmentMenu()
  }
  const modelRoot = modelSelectorRef.value
  const modelPanel = modelDropdownPanelRef.value
  if (
    modelDropdownOpen.value &&
    modelRoot &&
    !modelRoot.contains(target) &&
    !(modelPanel && modelPanel.contains(target))
  ) {
    modelDropdownOpen.value = false
  }
  const pickerRoot = skillPickerRef.value
  const inputRoot = composerInputRef.value
  if (
    skillPickerOpen.value &&
    pickerRoot &&
    !pickerRoot.contains(target) &&
    inputRoot &&
    !inputRoot.contains(target)
  ) {
    closeSkillPicker()
  }
  const employeeRoot = employeePickerRef.value
  if (employeePickerOpen.value && employeeRoot && !employeeRoot.contains(target)) {
    employeePickerOpen.value = false
  }
}

function skillTypeLabel(type: SelectableSkillItem['type']) {
  if (type === 'workflow') return locale.value === 'zh' ? '工作流' : 'Workflow'
  if (type === 'ordinary') return locale.value === 'zh' ? '普通 Skill' : 'Standard Skill'
  if (type === 'expert_package') return locale.value === 'zh' ? '专家包' : 'Expert Package'
  return locale.value === 'zh' ? '写作规范' : 'Writing'
}

function skillSourceLabel(source: SelectableSkillItem['sourceScope']) {
  if (source === 'organization') return locale.value === 'zh' ? '企业' : 'Org'
  return locale.value === 'zh' ? '我的' : 'Mine'
}

function normalizeSlashKeyword(value: string, cursor = value.length) {
  const text = String(value || '')
  const beforeCursor = text.slice(0, Math.max(0, cursor))
  const slashIndex = beforeCursor.lastIndexOf('/')
  if (slashIndex < 0) return null
  const beforeSlash = slashIndex > 0 ? beforeCursor[slashIndex - 1] : ''
  if (beforeSlash && !/\s/.test(beforeSlash)) return null
  const rawKeyword = beforeCursor.slice(slashIndex + 1)
  if (/\s/.test(rawKeyword)) return null
  skillTriggerRange.value = { start: slashIndex, end: cursor }
  return rawKeyword.trim()
}

/** 是否允许继续拉取技能列表；reset 时先清空游标与"还有更多"标记再放行。 */
function canLoadMoreSkills(reset: boolean): boolean {
  if (reset) {
    skillPickerCursor.value = ''
    skillPickerHasMore.value = false
    return true
  }
  return skillPickerHasMore.value && !skillPickerLoadingMore.value
}

function markSkillPickerLoading(reset: boolean): void {
  if (reset) skillPickerLoading.value = true
  else skillPickerLoadingMore.value = true
}

function clearSkillPickerLoading(): void {
  skillPickerLoading.value = false
  skillPickerLoadingMore.value = false
}

/** 合并一页技能结果并校正键盘高亮位置：reset 从头开始，翻页则追加到末尾。 */
function applySkillPage(page: SelectableSkillPage, reset: boolean): void {
  skillPickerItems.value = reset ? page.items : [...skillPickerItems.value, ...page.items]
  skillPickerCursor.value = page.nextCursor
  skillPickerHasMore.value = page.hasMore
  if (reset) {
    activeSkillIndex.value = page.items.length > 0 ? 0 : -1
  } else if (activeSkillIndex.value >= skillPickerItems.value.length) {
    activeSkillIndex.value = skillPickerItems.value.length > 0 ? skillPickerItems.value.length - 1 : -1
  }
}

/** 拉取失败时的状态回收：reset 清空已加载项，翻页则只收起"还有更多"标记。 */
function applySkillPageError(reset: boolean): void {
  if (reset) skillPickerItems.value = []
  skillPickerHasMore.value = false
  if (reset) activeSkillIndex.value = -1
}

async function loadSelectableSkills(reset = false) {
  if (!props.userId) return
  if (!canLoadMoreSkills(reset)) return
  const requestId = ++skillPickerRequestSeq
  markSkillPickerLoading(reset)
  try {
    const page = await fetchSelectableSkills({
      userId: props.userId,
      tenantId: props.tenantId || 'default',
      scope: skillPickerScope.value,
      keyword: skillPickerKeyword.value,
      cursor: reset ? '' : skillPickerCursor.value,
      limit: 20,
    })
    if (requestId === skillPickerRequestSeq) applySkillPage(page, reset)
  } catch {
    if (requestId === skillPickerRequestSeq) applySkillPageError(reset)
  } finally {
    if (requestId === skillPickerRequestSeq) clearSkillPickerLoading()
  }
}

function scheduleSkillPickerSearch(keyword: string) {
  skillPickerKeyword.value = keyword
  if (skillPickerSearchTimer) clearTimeout(skillPickerSearchTimer)
  skillPickerSearchTimer = setTimeout(() => {
    loadSelectableSkills(true)
  }, 180)
}

function openSkillPicker(keyword = '') {
  if (props.allowSkills === false || !props.userId || props.running) return
  skillPickerOpen.value = true
  closeAttachmentMenu()
  scheduleSkillPickerSearch(keyword)
}

function handleComposerInput() {
  autoResizeComposerInput()
  const keyword = normalizeSlashKeyword(userInput.value, composerInputRef.value?.selectionStart ?? userInput.value.length)
  if (keyword === null) {
    closeSkillPicker()
    return
  }
  openSkillPicker(keyword)
}

function setSkillPickerScope(scope: 'all' | 'user' | 'organization') {
  if (skillPickerScope.value === scope) return
  skillPickerScope.value = scope
  loadSelectableSkills(true)
}

function selectSkill(skill: SelectableSkillItem) {
  selectedSkill.value = skill
  capability.applyPatch({ skillId: skill.id })
  const range = skillTriggerRange.value
  if (range) {
    userInput.value = `${userInput.value.slice(0, range.start)}${userInput.value.slice(range.end)}`
  } else if (userInput.value.trim().startsWith('/')) {
    userInput.value = ''
  }
  closeSkillPicker()
  nextTick(() => {
    autoResizeComposerInput()
    composerInputRef.value?.focus()
  })
}

function scrollActiveSkillIntoView() {
  nextTick(() => {
    const root = skillPickerRef.value
    if (!root || activeSkillIndex.value < 0) return
    const el = root.querySelector<HTMLElement>(`[data-skill-index="${activeSkillIndex.value}"]`)
    el?.scrollIntoView({ block: 'nearest' })
  })
}

function moveActiveSkill(delta: number) {
  const total = skillPickerItems.value.length
  if (total <= 0) {
    activeSkillIndex.value = -1
    return
  }
  const current = activeSkillIndex.value < 0 ? (delta > 0 ? -1 : 0) : activeSkillIndex.value
  activeSkillIndex.value = (current + delta + total) % total
  scrollActiveSkillIntoView()
}

function selectActiveSkill() {
  const skill = skillPickerItems.value[activeSkillIndex.value] || skillPickerItems.value[0]
  if (skill) selectSkill(skill)
}

function onComposerCompositionStart() {
  isComposingText.value = true
}

function onComposerCompositionEnd() {
  isComposingText.value = false
}

function isImeCompositionKey(event: KeyboardEvent) {
  return isComposingText.value || event.isComposing || event.key === 'Process' || event.keyCode === 229
}

function clearSelectedSkill() {
  selectedSkill.value = null
  // 067 FR-004：面板与输入区下拉共用同一份本轮状态。
  capability.applyPatch({ skillId: '' })
}

function onSkillPickerScroll(event: Event) {
  const el = event.currentTarget as HTMLElement | null
  if (!el || skillPickerLoading.value || skillPickerLoadingMore.value || !skillPickerHasMore.value) return
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 24) {
    loadSelectableSkills(false)
  }
}

function onComposerKeydown(event: KeyboardEvent) {
  if (isImeCompositionKey(event)) {
    return
  }
  if (skillPickerOpen.value) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      moveActiveSkill(1)
      return
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault()
      moveActiveSkill(-1)
      return
    }
    if (event.key === 'Escape') {
      event.preventDefault()
      closeSkillPicker()
      return
    }
  }
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    if (skillPickerOpen.value) {
      selectActiveSkill()
      return
    }
    sendMessage()
  }
}

async function sendMessage() {
  if (props.running) {
    if (props.stopping) return
    emit('stop')
    return
  }
  const hasText = !!userInput.value.trim()
  const hasImages = pendingImages.value.length > 0
  const hasDocuments = pendingDocuments.value.length > 0
  const hasSelectedSkill = !!selectedSkill.value
  if (!hasText && !hasImages && !hasDocuments && !hasSelectedSkill) return

  const text = userInput.value
  const imageFiles = pendingImages.value.map((item) => item.file)
  const documentFiles = pendingDocuments.value.map((item) => ({ file: item.file, kind: item.kind }))
  closeAttachmentMenu()
  userInput.value = ''
  await nextTick()
  resetComposerInputHeight()
  for (const item of pendingImages.value) {
    revokePendingImage(item.previewUrl)
  }
  pendingImages.value = []
  pendingDocuments.value = []
  // 067：面板改选只在内存里，随本轮请求发出；与基线相同的键不出现（FR-014）。
  const capabilityPayload = capability.toPayload()
  emit('send', {
    text,
    images: imageFiles,
    documents: documentFiles,
    knowledgeQaEnabled: knowledgeQaEnabled.value,
    selectedSkillId: capabilitySelection.skillId || undefined,
    modelId: props.selectedModelId || undefined,
    employeeId: selectedEmployeeId.value || undefined,
    selectedPluginIds: capabilityPayload.selectedPluginIds,
    ontology: capabilityPayload.ontology,
    memoryScope: capabilityPayload.memoryScope,
    knowledgeBaseIds: capabilityPayload.knowledgeBaseIds,
  })
  restoreCapabilityBaseline()
  selectedEmployeeId.value = null
}

function openPendingImagePreview(src: string, alt: string) {
  emit('image-preview', { src, alt })
}

async function setTextAndFocus(text: string) {
  userInput.value = text
  await nextTick()
  autoResizeComposerInput()
  composerInputRef.value?.focus()
}

async function selectShortcutSkill(skillId: string, label: string): Promise<boolean> {
  if (!props.userId || props.allowSkills === false || props.running) return false
  const page = await fetchSelectableSkills({
    userId: props.userId,
    tenantId: props.tenantId || 'default',
    keyword: label,
    limit: 50,
  })
  const skill = page.items.find(item => sameSkillId(item.id, skillId))
  if (!skill) return false
  selectSkill(skill)
  return true
}

function sameSkillId(left: string, right: string): boolean {
  const normalize = (value: string) => value.startsWith('org_skill:') ? value.slice('org_skill:'.length) : value
  return normalize(left) === normalize(right)
}

defineExpose({
  enableKnowledgeQa,
  setTextAndFocus,
  selectShortcutSkill,
})

onMounted(() => {
  document.addEventListener('pointerdown', onGlobalPointerDown)
  window.addEventListener('resize', onWindowReposition)
  window.addEventListener('scroll', onWindowReposition, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onGlobalPointerDown)
  window.removeEventListener('resize', onWindowReposition)
  window.removeEventListener('scroll', onWindowReposition, true)
  if (skillPickerSearchTimer) clearTimeout(skillPickerSearchTimer)
  for (const item of pendingImages.value) {
    revokePendingImage(item.previewUrl)
  }
  pendingDocuments.value = []
})

/**
 * 066 FR-027 客户端部分 / 067：进入会话时就按「我的默认」（已建会话按会话基线）预填，
 * 不再等用户打开 ⊕ 面板——否则数字员工、模型、内部知识按钮全是空态。
 */
async function hydrateCapabilities() {
  if (!props.userId) return
  await capability.hydrate(props.sessionId || '', {
    userId: props.userId,
    tenantId: props.tenantId,
  })
  syncSkillFromCapability()
  if (props.isNewSessionView && !employeeOptions.value.length) void loadEmployeeOptions()
}

watch(
  () => [props.userId, props.tenantId],
  (next, prev) => {
    // 换身份 / 换租户：上一身份的选择不得带进新身份（067 T-014）。
    if (prev && (next[0] !== prev[0] || next[1] !== prev[1])) {
      capability.reset()
      closeSkillPicker()
      selectedSkill.value = null
      skillPickerItems.value = []
      selectedEmployeeId.value = null
      employeeOptions.value = []
    }
    void hydrateCapabilities()
  },
  { immediate: true },
)

watch(() => props.sessionId, () => {
  void hydrateCapabilities()
})

// 数字员工预填：偏好里有默认值、当前还没选、且是新建会话时才写。
watch(() => capabilitySelection.employeeId, (value) => {
  if (!value || !props.isNewSessionView || selectedEmployeeId.value) return
  selectedEmployeeId.value = value
  if (!employeeOptions.value.length) void loadEmployeeOptions()
})

// 模型预填：新会话里用户还没动过模型时，用偏好默认覆盖 pane 继承来的模型（066 FR-027）。
watch(() => capabilitySelection.modelId, (value) => {
  if (!value || !props.isNewSessionView || props.running || modelPickedByUser.value) return
  if (props.selectedModelId === value) return
  emit('select-model', value)
})

watch(() => props.isNewSessionView, (isNew) => {
  if (isNew) {
    void loadEmployeeOptions()
    const preferredModelId = capabilitySelection.modelId
    if (preferredModelId && !modelPickedByUser.value && props.selectedModelId !== preferredModelId) {
      emit('select-model', preferredModelId)
    }
    if (capabilitySelection.employeeId && !selectedEmployeeId.value) {
      selectedEmployeeId.value = capabilitySelection.employeeId
    }
  } else {
    employeePickerOpen.value = false
    selectedEmployeeId.value = null
  }
})

watch(() => props.allowKnowledge, (allowed) => {
  if (allowed === false) knowledgeQaEnabled.value = false
})

watch(() => props.allowSkills, (allowed) => {
  if (allowed !== false) return
  closeSkillPicker()
  selectedSkill.value = null
  skillPickerItems.value = []
})
</script>

<template>
  <input
    ref="imageInputRef"
    type="file"
    accept="image/*"
    multiple
    class="hidden"
    @change="onImageSelected"
  />
  <input
    ref="documentInputRef"
    type="file"
    accept=".pdf,.doc,.docx,.ppt,.pptx,.md,.txt,.xlsx,.xlsm,.csv,.tsv,.xls,.html,.htm"
    multiple
    class="hidden"
    @change="onDocumentSelected"
  />

  <div
    :class="isNewSessionView
      ? 'absolute inset-x-0 top-1/2 -translate-y-1/2 w-full px-4 z-10'
      : 'shrink-0 w-full bg-white pt-2 pb-6 px-4 border-t border-gray-100'"
  >
    <div class="max-w-4xl mx-auto">
      <div v-if="isNewSessionView" class="mb-6 text-center text-4xl font-semibold text-slate-800">
        {{ t('chat.welcome_title') }}
      </div>
      <div v-if="pendingImages.length" class="mb-2 flex flex-wrap gap-2">
        <div
          v-for="(item, idx) in pendingImages"
          :key="`${item.file.name}-${idx}`"
          class="relative"
        >
          <img
            :src="item.previewUrl"
            :alt="item.file.name"
            class="h-16 w-24 cursor-zoom-in rounded-lg border border-gray-200 object-cover"
            @click="openPendingImagePreview(item.previewUrl, item.file.name)"
          />
          <button
            class="absolute -right-1 -top-1 h-5 w-5 rounded-full bg-black/70 text-xs text-white"
            @click="removePendingImage(idx)"
          >
            x
          </button>
        </div>
      </div>
      <div v-if="pendingDocuments.length" class="mb-2 flex flex-wrap gap-2">
        <div
          v-for="(item, idx) in pendingDocuments"
          :key="`${item.file.name}-${idx}`"
          class="relative flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-3 py-2 shadow-sm"
        >
          <img :src="docIcon(item.kind)" :alt="item.kind" class="h-8 w-8 object-contain" />
          <div class="max-w-[180px]">
            <div class="truncate text-sm font-medium text-slate-700">{{ item.file.name }}</div>
            <div class="text-xs text-slate-400">{{ item.kind.toUpperCase() }}</div>
          </div>
          <button
            class="absolute -right-1 -top-1 h-5 w-5 rounded-full bg-black/70 text-xs text-white"
            @click="removePendingDocument(idx)"
          >
            x
          </button>
        </div>
      </div>
      <div v-if="knowledgeQaEnabled" class="mb-2 flex flex-wrap gap-2">
        <button
          type="button"
          class="inline-flex min-h-9 items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 text-sm font-medium text-blue-700 shadow-sm transition hover:border-blue-300 hover:bg-blue-100"
          @click="disableKnowledgeQa"
        >
          <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"></path>
            <path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4"></path>
            <path d="M12 17h.01"></path>
          </svg>
          <span>{{ t('chat.knowledge_qa_active') }}</span>
          <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
            <path d="M18 6 6 18"></path>
            <path d="m6 6 12 12"></path>
          </svg>
        </button>
      </div>
      <div v-if="selectedSkill" class="mb-2 flex flex-wrap gap-2">
        <button
          type="button"
          class="inline-flex min-h-9 max-w-full items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-3 text-sm font-medium text-indigo-700 shadow-sm transition hover:border-indigo-300 hover:bg-indigo-100"
          :title="selectedSkill.name"
          @click="clearSelectedSkill"
        >
          <svg class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M12 3l7 4v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V7l7-4z"></path>
            <path d="M9 12l2 2 4-5"></path>
          </svg>
          <span class="shrink-0">{{ locale === 'zh' ? '已选择' : 'Selected' }}</span>
          <span class="min-w-0 truncate">{{ selectedSkill.name }}</span>
          <span class="shrink-0 rounded-full bg-white/70 px-1.5 py-0.5 text-[11px] text-indigo-600">{{ skillSourceLabel(selectedSkill.sourceScope) }}</span>
          <svg class="h-3.5 w-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
            <path d="M18 6 6 18"></path>
            <path d="m6 6 12 12"></path>
          </svg>
        </button>
        <button v-if="selectedSkill.sourceScope === 'organization'" type="button" class="inline-flex min-h-9 items-center rounded-full border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600 hover:bg-slate-50" @click="organizationFeedbackVisible = true">
          {{ t('skills.feedback.title') }}
        </button>
      </div>
      <div v-if="isNewSessionView" class="composer-employee-row">
        <div ref="employeePickerRef" class="relative">
          <button
            type="button"
            class="inline-flex min-h-9 max-w-full items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 text-sm font-medium text-emerald-700 shadow-sm transition hover:border-emerald-300 hover:bg-emerald-100"
            :disabled="running"
            :title="t('chat.employee.picker_title')"
            @click="toggleEmployeePicker"
          >
            <svg class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M17 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2"></path>
              <circle cx="10" cy="7" r="4"></circle>
              <path d="M23 21v-2a4 4 0 0 0-3-3.87"></path>
              <path d="M16 3.13a4 4 0 0 1 0 7.75"></path>
            </svg>
            <span class="shrink-0">{{ t('chat.employee.label') }}</span>
            <span v-if="selectedEmployeeId" class="min-w-0 truncate">{{ selectedEmployeeName }}</span>
            <span v-else class="text-emerald-500">{{ t('chat.employee.none') }}</span>
            <svg v-if="selectedEmployeeId" class="h-3.5 w-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true" @click.stop="clearSelectedEmployee">
              <path d="M18 6 6 18"></path>
              <path d="m6 6 12 12"></path>
            </svg>
          </button>
          <div
            v-if="employeePickerOpen"
            class="absolute bottom-[calc(100%+10px)] left-0 z-30 w-[320px] max-w-[calc(100vw-40px)] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl shadow-slate-900/12"
          >
            <div class="border-b border-slate-100 px-3 py-2 text-sm font-semibold text-slate-800">{{ t('chat.employee.picker_title') }}</div>
            <div v-if="employeeLoading" class="px-4 py-8 text-center text-sm text-slate-400">{{ t('chat.employee.loading') }}</div>
            <template v-else>
              <button
                v-for="item in employeeOptions"
                :key="item.id"
                type="button"
                class="flex w-full items-center gap-2 px-3 py-2.5 text-left transition hover:bg-slate-50"
                :class="selectedEmployeeId === item.id ? 'bg-emerald-50/70' : ''"
                @click="selectEmployee(item.id)"
              >
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-medium text-slate-800">{{ item.name }}</span>
                  <span v-if="item.description" class="block truncate text-xs text-slate-500">{{ item.description }}</span>
                </span>
                <svg v-if="selectedEmployeeId === item.id" class="h-4 w-4 shrink-0 text-emerald-600" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                  <path d="M5 10.5l3 3L15 6.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </button>
              <div v-if="!employeeOptions.length" class="px-4 py-6 text-center text-sm text-slate-400">{{ t('chat.employee.empty') }}</div>
            </template>
          </div>
        </div>
      </div>
      <div class="composer-context-slot"><slot name="context" /></div>
      <div class="composer-card relative flex w-full flex-col border border-gray-200 bg-white px-3 pb-1.5 pt-2.5 rounded-2xl shadow-xl focus-within:ring-1 focus-within:ring-black/5 focus-within:border-gray-300 transition-all duration-300">
        <div
          v-if="skillPickerOpen"
          ref="skillPickerRef"
          class="absolute bottom-[calc(100%+10px)] left-3 z-30 w-[420px] max-w-[calc(100vw-40px)] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl shadow-slate-900/12"
        >
          <div class="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <div class="text-sm font-semibold text-slate-800">{{ locale === 'zh' ? '选择 Skill' : 'Select Skill' }}</div>
            <div class="flex rounded-full bg-slate-100 p-0.5">
              <button
                v-for="option in skillScopeOptions"
                :key="option.key"
                type="button"
                class="rounded-full px-2.5 py-1 text-xs font-medium transition"
                :class="skillPickerScope === option.key ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                @click="setSkillPickerScope(option.key)"
              >
                {{ option.label }}
              </button>
            </div>
          </div>
          <div
            class="max-h-[300px] overflow-y-auto py-1"
            role="listbox"
            :aria-label="locale === 'zh' ? 'Skill 列表' : 'Skill list'"
            @scroll="onSkillPickerScroll"
          >
            <div v-if="skillPickerLoading" class="px-4 py-8 text-center text-sm text-slate-400">
              {{ locale === 'zh' ? '加载中...' : 'Loading...' }}
            </div>
            <template v-else>
              <button
                v-for="(skill, index) in skillPickerItems"
                :key="skill.id"
                :id="`skill-picker-option-${index}`"
                :data-skill-index="index"
                type="button"
                role="option"
                :aria-selected="activeSkillIndex === index"
                class="flex w-full gap-3 px-3 py-2.5 text-left transition"
                :class="activeSkillIndex === index ? 'bg-blue-50/80' : 'hover:bg-slate-50'"
                @mouseenter="activeSkillIndex = index"
                @click="selectSkill(skill)"
              >
                <span class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                  :class="skill.type === 'workflow' ? 'bg-blue-100 text-blue-600' : 'bg-violet-100 text-violet-600'"
                >
                  <svg v-if="skill.type === 'workflow'" class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M6 3v6"></path>
                    <path d="M18 15v6"></path>
                    <path d="M6 9a3 3 0 1 0 0 6h12a3 3 0 1 0 0-6H6z"></path>
                  </svg>
                  <svg v-else class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M4 19.5V5a2 2 0 0 1 2-2h8l6 6v10.5a1.5 1.5 0 0 1-1.5 1.5H5.5A1.5 1.5 0 0 1 4 19.5z"></path>
                    <path d="M14 3v6h6"></path>
                    <path d="M8 13h8"></path>
                    <path d="M8 17h5"></path>
                  </svg>
                </span>
                <span class="min-w-0 flex-1">
                  <span class="flex min-w-0 items-center gap-2">
                    <span class="truncate text-sm font-semibold text-slate-900">{{ skill.name }}</span>
                    <span class="shrink-0 rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500">{{ skillSourceLabel(skill.sourceScope) }}</span>
                    <span class="shrink-0 rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500">{{ skillTypeLabel(skill.type) }}</span>
                  </span>
                  <span class="mt-0.5 block truncate text-xs text-slate-500">{{ skill.description || skill.scenario || (locale === 'zh' ? '暂无描述' : 'No description') }}</span>
                </span>
              </button>
              <div v-if="skillPickerItems.length === 0" class="px-4 py-8 text-center text-sm text-slate-400">
                {{ locale === 'zh' ? '没有找到可用 Skill' : 'No available skills' }}
              </div>
              <button
                v-if="skillPickerHasMore"
                type="button"
                class="mx-3 my-2 flex w-[calc(100%-24px)] items-center justify-center rounded-xl border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-wait disabled:opacity-60"
                :disabled="skillPickerLoadingMore"
                @click="loadSelectableSkills(false)"
              >
                {{ skillPickerLoadingMore ? (locale === 'zh' ? '加载中...' : 'Loading...') : (locale === 'zh' ? '加载更多' : 'Load more') }}
              </button>
            </template>
          </div>
        </div>
        <textarea
          ref="composerInputRef"
          v-model="userInput"
          @input="handleComposerInput"
          @keydown="onComposerKeydown"
          @paste="onComposerPaste"
          @compositionstart="onComposerCompositionStart"
          @compositionend="onComposerCompositionEnd"
          rows="1"
          :placeholder="t('chat.composer.placeholder')"
          :disabled="running"
          :aria-expanded="skillPickerOpen"
          aria-haspopup="listbox"
          :aria-activedescendant="skillPickerOpen && activeSkillIndex >= 0 ? `skill-picker-option-${activeSkillIndex}` : undefined"
          class="w-full max-h-[200px] resize-none border-0 bg-transparent px-1 py-1.5 focus:ring-0 outline-none text-slate-800 placeholder:text-slate-400 leading-6"
          style="min-height: 36px;"
        ></textarea>
        <div class="composer-footer flex min-h-8 items-center gap-1.5">
        <div ref="attachmentMenuRef" class="relative shrink-0" style="width: 1.75rem">
          <ComposerAttachmentMenu
            :open="attachmentMenuOpen"
            :running="running"
            :allow-knowledge="allowKnowledge"
            :knowledge-qa-enabled="knowledgeQaEnabled"
            :knowledge-label="t('chat.knowledge_qa')"
            @toggle="toggleAttachmentMenu"
            @image="selectImageAttachment"
            @document="selectDocumentAttachment"
            @knowledge="toggleKnowledgeQa"
            @capability="openCapabilityPanel"
          />
          <div
            v-if="attachmentMenuOpen && capabilityOpenPanel"
            class="absolute bottom-9 z-20 ml-2 w-80 overflow-y-auto rounded-xl border border-gray-200 bg-white shadow-lg"
            style="left: 100%; max-width: calc(100vw - 2rem); max-height: min(60vh, 420px)"
          >
            <ComposerCapabilityPanel
              :panel="capabilityOpenPanel"
              :options="capabilityOptions"
              :selection="capabilitySelection"
              :loading="capabilityLoading"
              :degraded="capabilityDegraded"
              :notice="capabilityNotice"
              @change="onCapabilityChange"
            />
          </div>
        </div>
        <slot name="model-actions" />
        <div class="flex-1"></div>
        <div ref="modelSelectorRef" class="relative min-w-0">
          <button
            type="button"
            class="group flex h-7 max-w-[240px] items-center gap-1 rounded-md px-1.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-100"
            :class="running ? 'cursor-not-allowed opacity-70' : 'cursor-pointer'"
            :title="modelLoadError || modelSelectorLabel"
            :disabled="running"
            @click="toggleModelDropdown"
          >
            <span class="truncate text-left">{{ modelSelectorLabel }}</span>
            <svg class="h-3 w-3 shrink-0 text-slate-400" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M6 12l4-4 4 4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <Teleport to="body">
            <div
              v-if="modelDropdownOpen"
              ref="modelDropdownPanelRef"
              class="mg-model-dropdown fixed z-[100] w-[320px] max-w-[calc(100vw-32px)] overflow-hidden rounded-2xl border shadow-xl"
              :style="modelDropdownPanelStyle"
            >
              <div class="max-h-[min(60vh,420px)] overflow-y-auto py-1.5">
                <button v-if="chatModels.length === 0" type="button" class="mg-model-option flex w-full items-center gap-3 px-3 py-2.5 text-left" @click="selectChatModel('')">
                  <span class="min-w-0 flex-1"><span class="mg-model-option-title block truncate text-sm font-medium">{{ modelSelectorLabel }}</span></span>
                </button>
                <button
                  v-for="model in chatModels"
                  :key="model.id"
                  type="button"
                  class="mg-model-option flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors"
                  :class="model.id === selectedModelId ? 'is-selected' : ''"
                  @click="selectChatModel(model.id)"
                >
                  <span class="min-w-0 flex-1">
                    <span class="flex min-w-0 items-center gap-2">
                      <span class="mg-model-option-title truncate text-sm font-medium">{{ model.displayName || model.modelName }}</span>
                    </span>
                    <span class="mg-model-option-sub block truncate text-xs">{{ model.providerName }} · {{ model.modelName }}</span>
                  </span>
                  <svg v-if="model.id === selectedModelId" class="mg-model-option-check h-4 w-4 shrink-0" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M5 10.5l3 3L15 6.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
                </button>
              </div>
            </div>
          </Teleport>
        </div>
        <ComposerActionButton
          :running="running"
          :stopping="stopping"
          :disabled="stopping || (!userInput.trim() && pendingImages.length === 0 && pendingDocuments.length === 0 && !selectedSkill && !running)"
          :locale="locale"
          @activate="sendMessage"
        />
        </div>
      </div>
      <slot name="prompt-guide" />
    </div>
  </div>
  <n-modal v-model:show="organizationFeedbackVisible" preset="card" :title="selectedSkill?.name || 'Skill'" style="width:620px">
    <SkillFeedbackPanel v-if="selectedSkill?.sourceScope === 'organization'" resource-type="organization_skill" :resource-id="selectedSkill.id" />
  </n-modal>
</template>

<style scoped>
.composer-context-slot:empty {
  display: none;
}

.composer-employee-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.composer-context-slot:not(:empty) + .composer-card {
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

/* 模型下拉 Teleport 到 body，不能依赖浅色 Tailwind 类或写死色值：
   统一走设计令牌，深色/浅色主题自动切换（tokens.css 定义两套 --mg-*）。 */
.mg-model-dropdown {
  background-color: var(--mg-bg-surface);
  border-color: var(--mg-border);
  box-shadow: 0 12px 36px rgba(4, 8, 16, 0.28);
}

.mg-model-option:hover {
  background-color: var(--mg-bg-surface-hover);
}

.mg-model-option.is-selected {
  background-color: var(--mg-brand-soft);
}

.mg-model-option-title {
  color: var(--mg-text-1);
}

.mg-model-option-sub {
  color: var(--mg-text-3);
}

.mg-model-option-check {
  color: var(--mg-brand);
}

</style>
