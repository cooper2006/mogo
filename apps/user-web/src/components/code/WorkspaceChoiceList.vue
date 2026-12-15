<script setup lang="ts">
import type { DshWorkspace } from '../../platform/types'

withDefaults(defineProps<{
  workspaces?: readonly DshWorkspace[]
  currentWorkspaceId?: string
  loading?: boolean
  locale?: 'zh' | 'en'
}>(), { workspaces: () => [], locale: 'zh' })

const emit = defineEmits<{
  (event: 'select', workspace: DshWorkspace): void
  (event: 'add'): void
}>()
</script>

<template>
  <div class="workspace-choices">
    <div class="choice-heading">
      <strong>{{ locale === 'en' ? 'Choose a project' : '选择已有项目' }}</strong>
      <span>{{ locale === 'en' ? 'Projects only need to be added once.' : '项目只需添加一次，后续可直接选择。' }}</span>
    </div>
    <div v-if="loading" class="choice-state">{{ locale === 'en' ? 'Loading projects…' : '正在加载项目…' }}</div>
    <div v-else-if="!workspaces.length" class="choice-state">{{ locale === 'en' ? 'No projects added yet.' : '还没有添加过项目。' }}</div>
    <div v-else class="choice-list" role="listbox">
      <button
        v-for="item in workspaces"
        :key="item.workspace_id"
        type="button"
        class="choice-item"
        :class="{ selected: item.workspace_id === currentWorkspaceId }"
        :disabled="item.status !== 'ok'"
        role="option"
        :aria-selected="item.workspace_id === currentWorkspaceId"
        :title="item.path || item.title"
        @click="emit('select', item)"
      >
        <span class="folder-mark"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7.5h6l2 2h10v9.5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7.5Z"/></svg></span>
        <span class="choice-copy"><strong>{{ item.title }}</strong><small>{{ item.status === 'ok' ? (item.path || (locale === 'en' ? 'Ready to use' : '已添加，可直接使用')) : (locale === 'en' ? 'Folder unavailable on this device' : '此设备上的目录不可用') }}</small></span>
        <svg v-if="item.workspace_id === currentWorkspaceId" class="check" aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2"><path d="m4 10 4 4 8-8"/></svg>
      </button>
    </div>
    <button type="button" class="add-project" @click="emit('add')">
      <span aria-hidden="true">＋</span>{{ locale === 'en' ? 'Add a new project…' : '添加新项目…' }}
    </button>
  </div>
</template>

<style scoped>
.workspace-choices{display:flex;flex-direction:column;min-width:0}.choice-heading{display:flex;flex-direction:column;gap:2px;padding:14px 15px 10px}.choice-heading strong{color: var(--mg-text-1);font-size:14px}.choice-heading span,.choice-state{color: var(--mg-text-3);font-size:11px}.choice-state{padding:14px 15px 18px}.choice-list{max-height:240px;overflow-y:auto;padding:0 7px 7px}.choice-item{display:flex;width:100%;min-height:52px;align-items:center;gap:10px;border:0;border-radius:10px;background:transparent;padding:7px 8px;text-align:left;color: var(--mg-text-1);cursor:pointer}.choice-item:hover:not(:disabled),.choice-item.selected{background: var(--mg-info-bg)}.choice-item:disabled{cursor:not-allowed;opacity:.55}.folder-mark{display:grid;width:32px;height:32px;flex:none;place-items:center;border-radius:8px;background: var(--mg-bg-subtle);color: var(--mg-text-3)}.folder-mark svg{width:17px;height:17px}.choice-item.selected .folder-mark{background: var(--mg-info-bg);color: var(--mg-brand)}.choice-copy{display:flex;min-width:0;flex:1;flex-direction:column}.choice-copy strong,.choice-copy small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.choice-copy strong{font-size:12px}.choice-copy small{margin-top:2px;color: var(--mg-text-3);font-size:10px}.check{width:17px;height:17px;flex:none;color: var(--mg-brand)}.add-project{display:flex;min-height:44px;align-items:center;gap:7px;border:0;border-top: 1px solid var(--mg-border);background: var(--mg-bg-surface);padding:8px 15px;color: var(--mg-brand);font-size:12px;text-align:left;cursor:pointer}.add-project:hover{background: var(--mg-bg-subtle)}.choice-item:focus-visible,.add-project:focus-visible{outline:2px solid var(--mg-brand);outline-offset:-2px}:global(html.theme-dark .choice-heading strong){color: var(--mg-text-1)}:global(html.theme-dark .choice-item){color: var(--mg-text-2)}:global(html.theme-dark .choice-item:hover:not(:disabled)),:global(html.theme-dark .choice-item.selected){background: var(--mg-bg-app)}:global(html.theme-dark .folder-mark){background: var(--mg-bg-app)}:global(html.theme-dark .add-project){border-color: var(--mg-brand-soft-border);background: var(--mg-bg-app)}
</style>
