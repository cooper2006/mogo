<script setup lang="ts">
import AppChatPane from './AppChatPane.vue'
import type { ChatRuntimePane } from '../composables/useChatRuntimeStore'
import type { CodePaneState } from '../composables/code/useDshCodeRuntime'
import type { AgentPolicySnapshot } from '../api/auth'
import type { DshTaskChangeSet, DshWorkspace } from '../platform/types'
import type { DesktopToolLauncherKind, DesktopToolTab } from './desktop/desktopToolTabs'
import type { AppChatPaneActions } from './chat/appChatPaneActions'
import type { PaneSendPayload } from '../composables/usePaneTurnActions'

/** 已打开会话面板的并列渲染层：只保留当前激活 pane 可见，其余保持挂载以保住各自状态。 */
defineProps<{
  panes: ChatRuntimePane[]
  activeKey?: string
  codeStateFor: (key: string) => CodePaneState
  userId?: string
  tenantId?: string
  authToken?: string
  projectWorkspaces: readonly DshWorkspace[]
  projectWorkspacesLoading: boolean
  desktopBrowserRequest: number
  desktopToolTabsFor: (key: string) => DesktopToolTab[]
  desktopActiveToolFor: (key: string) => string | null
  desktopAvailableTools: DesktopToolLauncherKind[]
  desktopCodeReviewPath: string
  desktopCodeReviewChanges: DshTaskChangeSet | null
  desktopCodeFilePath: string
  agentPolicy?: AgentPolicySnapshot
  canShare?: boolean
  actions: AppChatPaneActions
}>()
</script>

<template>
  <div
    v-for="pane in panes"
    v-show="pane.key === activeKey"
    :key="pane.key"
    class="h-full w-full"
  >
    <slot :pane="pane">
    <AppChatPane
      :pane="pane"
      :code-state="codeStateFor(pane.key)"
      :active="pane.key === activeKey"
      :user-id="userId"
      :tenant-id="tenantId"
      :auth-token="authToken"
      :project-workspaces="projectWorkspaces"
      :project-workspaces-loading="projectWorkspacesLoading"
      :desktop-browser-request="desktopBrowserRequest"
      :desktop-tool-tabs="desktopToolTabsFor(pane.key)"
      :desktop-active-tool="desktopActiveToolFor(pane.key)"
      :desktop-available-tools="desktopAvailableTools"
      :desktop-code-review-path="desktopCodeReviewPath"
      :desktop-code-review-changes="desktopCodeReviewChanges"
      :desktop-code-file-path="desktopCodeFilePath"
      :agent-policy="agentPolicy"
      :can-share="canShare"
      @update:view="(view) => actions.setPaneView(pane.key, view)"
      @share="actions.openShare()"
      @send="(payload: PaneSendPayload) => actions.send(pane.key, payload)"
      @stop="actions.stop(pane.key)"
      @open-skills="actions.openSkills()"
      @open-tools="actions.openTools()"
      @open-knowledge="actions.openKnowledge()"
      @schedule-message="actions.scheduleMessage($event)"
      @clear-intervention="actions.clearIntervention(pane.key)"
      @approval-decided="actions.approvalDecided()"
      @choose-code-workspace="actions.chooseCodeWorkspace(pane.key)"
      @select-code-workspace="actions.selectCodeWorkspace(pane.key, $event)"
      @clear-code-workspace="actions.clearCodeWorkspace(pane.key)"
      @code-worktree="actions.codeWorktree(pane.key, $event)"
      @code-source-ref="actions.codeSourceRef(pane.key, $event)"
      @code-branch-updated="actions.codeBranchUpdated(pane.key, $event)"
      @code-approval="(approvalId: string, decision: 'approved' | 'rejected', scope: 'once' | 'session') => actions.codeApproval(pane.key, approvalId, decision, scope)"
      @close-code-panel="actions.closeCodePanel()"
      @select-desktop-tool="actions.selectDesktopTool($event)"
      @close-desktop-tool="actions.closeDesktopTool($event)"
      @open-desktop-tool="actions.openDesktopTool($event)"
      @open-desktop-file-tab="actions.openDesktopFileTab($event)"
      @open-desktop-diff-tab="(path: string, changes?: DshTaskChangeSet) => actions.openDesktopDiffTab(path, changes)"
      @code-workspace-change="actions.codeWorkspaceChange()"
      @review-code-changes="(changes: DshTaskChangeSet, path?: string) => actions.reviewCodeChanges(changes, path)"
      @open-code-file="actions.openCodeFile($event)"
    />
    </slot>
  </div>
</template>
