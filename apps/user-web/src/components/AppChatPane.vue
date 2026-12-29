<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import ChatViewTabs from './chat/ChatViewTabs.vue'
import DshTrajectoryView from './DshTrajectoryView.vue'
import ChatWindowLoadError from './ChatWindowLoadError.vue'
import type { ChatRuntimePane } from '../composables/useChatRuntimeStore'
import type { CodePaneState } from '../composables/code/useDshCodeRuntime'
import type { AgentPolicySnapshot } from '../api/auth'
import type { DshTaskChangeSet, DshWorkspace } from '../platform/types'
import type { DesktopToolLauncherKind, DesktopToolTab } from './desktop/desktopToolTabs'
import { t } from '../composables/i18n'

defineOptions({ inheritAttrs: false })

const ChatWindow = defineAsyncComponent({
  loader: () => import('./ChatWindow.vue'),
  errorComponent: ChatWindowLoadError,
  onError(_error, retry, fail, attempts) {
    if (attempts < 2) window.setTimeout(retry, 750)
    else fail()
  },
})

const props = defineProps<{
  pane: ChatRuntimePane
  codeState: CodePaneState
  active: boolean
  userId?: string
  tenantId?: string
  authToken?: string
  projectWorkspaces: readonly DshWorkspace[]
  projectWorkspacesLoading: boolean
  desktopBrowserRequest: number
  desktopToolTabs: DesktopToolTab[]
  desktopActiveTool: string | null
  desktopAvailableTools: DesktopToolLauncherKind[]
  desktopCodeReviewPath: string
  desktopCodeReviewChanges: DshTaskChangeSet | null
  desktopCodeFilePath: string
  agentPolicy?: AgentPolicySnapshot
  /** P3 三期-a：当前会话可分享时在标签栏右端显示分享入口。 */
  canShare?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:view', view: 'chat' | 'trajectory'): void
  (e: 'share'): void
}>()
</script>

<template>
  <div class="flex h-full w-full flex-col">
    <ChatViewTabs
      v-if="props.pane.sessionId && props.pane.messages.length"
      :view="props.pane.activeView"
      @update:view="(view) => emit('update:view', view)"
    >
      <template #actions>
        <button
          v-if="props.active && props.canShare"
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-lg text-gray-500 transition-colors hover:bg-gray-100 hover:text-blue-600"
          :aria-label="t('session.share.action')"
          :title="t('session.share.action')"
          @click="emit('share')"
        >
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><path d="m8 6 4-4 4 4M12 2v13"/></svg>
        </button>
      </template>
    </ChatViewTabs>
    <div class="relative min-h-0 flex-1">
      <div
        v-show="props.pane.activeView !== 'trajectory'"
        class="h-full w-full"
      >
        <ChatWindow
          v-bind="$attrs"
          :initial-messages="props.pane.messages"
          :session-id="props.pane.sessionId || undefined"
          :model-instance-id="props.pane.modelInstanceId || undefined"
          :active="props.active"
          :user-id="props.userId"
          :tenant-id="props.tenantId"
          :auth-token="props.authToken"
          :running="props.pane.running"
          :busy-notice="pane.busyNotice"
          :stopping="pane.stopping || codeState.stopping"
          :active-intervention="props.pane.activeIntervention"
          :code-workspace="props.codeState.workspace"
          :code-workspaces="props.projectWorkspaces"
          :code-workspaces-loading="props.projectWorkspacesLoading"
          :code-session="props.codeState.session"
          :code-events="props.codeState.events"
          :code-approvals="props.codeState.approvals"
          :code-approval-busy="props.codeState.approvalBusy"
          :code-error="props.codeState.error"
          :code-workspace-busy="props.codeState.busy"
          :code-worktree="props.codeState.worktree"
          :code-source-ref="props.codeState.sourceRef"
          :code-history-read-only="props.pane.executionLocation !== 'server' && !props.codeState.session"
          :code-history-location="props.pane.executionLocation === 'server' ? undefined : props.pane.executionLocation"
          :code-history-project="props.pane.codeProject"
          :desktop-browser-request="props.desktopBrowserRequest"
          :browser-session-id="props.pane.sessionId || props.pane.key"
          :desktop-tool-tabs="props.desktopToolTabs"
          :desktop-active-tool="props.desktopActiveTool"
          :desktop-available-tools="props.active ? props.desktopAvailableTools : []"
          :desktop-code-review-path="props.active ? props.desktopCodeReviewPath : ''"
          :desktop-code-review-changes="props.active ? props.desktopCodeReviewChanges : null"
          :desktop-code-file-path="props.active ? props.desktopCodeFilePath : ''"
          :agent-policy="props.agentPolicy"
        />
      </div>
      <!-- Native DSH trajectory replaces the conversation in the main content area. -->
      <DshTrajectoryView
        v-if="props.pane.activeView === 'trajectory'"
        :conversation-id="props.pane.sessionId ?? ''"
        :messages="props.pane.messages"
        class="mg-native-trajectory absolute inset-0 z-10"
      />
    </div>
  </div>
</template>
