<script setup lang="ts">
import { computed } from 'vue'
import type { ExecutionItemV3 } from '../domain/model'
import { t } from '../../../composables/i18n'
import ActivityIcon from './ActivityIcon.vue'
import { activityOutcome, activityStateMessageKey } from '../domain/activityPresentation'
import { toolActionLabelKey, toolCallSummary } from '../domain/repeatedToolCalls'

const props = withDefaults(defineProps<{ item: ExecutionItemV3; active?: boolean }>(), {
  active: true,
})
const emit = defineEmits<{
  (event: 'resolve-permission', requestId: string, decision: 'allow' | 'deny' | 'always_allow'): void
}>()

const category = computed(() => {
  if (['browser_handoff', 'approval', 'error'].includes(props.item.kind)) return props.item.kind
  return String(props.item.payload?.category || props.item.kind || 'tool')
})
const outcome = computed(() => activityOutcome(props.item.payload))
const activelyRunning = computed(() => props.item.status === 'running' && props.active)
const stateText = computed(() => {
  const key = activityStateMessageKey(props.item.status, outcome.value, props.item.payload)
  return key ? t(key) : ''
})
// 技能类活动的文案：按选择方式与来源范围组合出四个 i18n key
function skillActivityText(payload: Record<string, unknown>): string {
  const automatic = payload.selection_mode === 'automatic'
  const organization = payload.source_scope === 'organization'
  const key = automatic
    ? (organization ? 'execution.v3.skill_auto_selected_organization' : 'execution.v3.skill_auto_selected_personal')
    : (organization ? 'execution.v3.skill_selected_organization' : 'execution.v3.skill_selected_personal')
  return t(key, { name: String(payload.skill_name || '') })
}

// 授权类活动的文案：内置审批源展示名称，其余展示拒绝原因
function approvalActivityText(payload: Record<string, unknown>): string {
  if (!['dsh', 'dsh-local', 'askai-approval'].includes(String(payload.source || ''))) {
    return String(payload.reason || t('ui.permission_required'))
  }
  const name = String(payload.display_name || '').trim()
  return name ? t('approval.timeline_pending', { name }) : t('ui.permission_required')
}

// 其余活动类型的简短文案
function simpleActivityText(kind: ExecutionItemV3['kind'], payload: Record<string, unknown>): string {
  if (kind === 'subagent') return String(payload.goal || payload.summary || '')
  if (kind === 'browser_handoff') return String(payload.reason || t('execution.v3.browser_handoff'))
  if (kind === 'error') return String(payload.message || t('ui.failed'))
  return ''
}

const text = computed(() => {
  const payload = props.item.payload || {}
  if (props.item.kind === 'activity') return category.value === 'skill' ? skillActivityText(payload) : String(payload.label || '')
  if (props.item.kind === 'tool') return t(toolActionLabelKey(props.item))
  if (props.item.kind === 'approval') return approvalActivityText(payload)
  return simpleActivityText(props.item.kind, payload)
})
const detail = computed(() => props.item.kind === 'tool' ? toolCallSummary(props.item) : '')
</script>

<template>
  <div v-if="text" class="activity-row" :class="[`category-${category}`, `status-${item.status}`, `outcome-${outcome || 'none'}`, { 'actively-running': activelyRunning, 'tool-activity-row': item.kind === 'tool' }]">
    <ActivityIcon :category="category" :kind="item.kind" />
    <span class="activity-copy">{{ text }}</span>
    <span v-if="detail" class="activity-detail">{{ detail }}</span>
    <span v-if="stateText" class="activity-state">{{ stateText }}</span>
    <span v-if="item.kind === 'approval' && item.status === 'running' && !['dsh', 'dsh-local', 'askai-approval'].includes(String(item.payload?.source || ''))" class="activity-actions">
      <button type="button" @click="emit('resolve-permission', String(item.payload.request_id || item.id), 'deny')">{{ t('ui.deny') }}</button>
      <button type="button" class="primary" @click="emit('resolve-permission', String(item.payload.request_id || item.id), 'allow')">{{ t('ui.allow') }}</button>
    </span>
  </div>
</template>

<style scoped>
.activity-row {
  --activity-color:var(--mg-text-2);
  display:flex;
  align-items:center;
  gap:10px;
  min-height:32px;
  color: var(--activity-color);
  font-size:13px;
  line-height:20px;
}
.activity-copy { min-width:0; overflow-wrap:anywhere; }
.tool-activity-row .activity-copy {
  flex:0 0 auto;
  max-width:clamp(140px,22vw,260px);
  overflow:hidden;
  text-overflow:ellipsis;
  white-space:nowrap;
}
.activity-detail { min-width:0; flex:1 1 auto; overflow:hidden; color: var(--mg-text-3); font-size:12px; text-overflow:ellipsis; white-space:nowrap; }
.status-running { --activity-color:var(--mg-text-3); }
.status-running.actively-running { --activity-color:var(--mg-brand); }
.status-running.actively-running .activity-copy {
  color: transparent;
  background:linear-gradient(100deg,var(--mg-brand) 16%,var(--mg-brand-soft-border) 38%,var(--mg-brand) 60%);
  background-size: 240% 100%;
  background-clip: text;
  -webkit-background-clip:text;
  animation:activity-sheen 1.7s linear infinite;
}
.status-completed { --activity-color:var(--mg-text-3); }
.status-failed,.category-warning,.category-error,.outcome-inconclusive { --activity-color:var(--mg-warning-text); }
.outcome-needs_repair { --activity-color:var(--mg-danger-text); }
.status-abandoned { --activity-color:var(--mg-text-3); }
.activity-state { margin-left:auto; flex:none; color: var(--activity-color); font-size:11px; }
.activity-actions { display:inline-flex; gap:6px; margin-left:auto; }
.activity-actions button { min-height:28px; border: 1px solid var(--mg-brand-soft-border); border-radius: 7px; background: var(--mg-bg-surface); padding:3px 10px; color: var(--mg-text-2); cursor:pointer; font-size:12px; }
.activity-actions .primary { border-color: var(--mg-brand); background: var(--mg-brand); color: var(--mg-text-on-brand); }
.activity-actions button:focus-visible { outline:2px solid var(--mg-brand); outline-offset:2px; }
@keyframes activity-sheen { from { background-position: 100% 0; } to { background-position: -140% 0; } }
@media (max-width:640px) {
  .tool-activity-row {
    display:grid;
    grid-template-columns:18px minmax(0,1fr) auto;
    column-gap:8px;
    row-gap:1px;
  }
  .tool-activity-row .activity-copy {
    grid-column:2;
    max-width:none;
  }
  .tool-activity-row .activity-detail {
    grid-column:2 / -1;
    min-width:0;
  }
  .tool-activity-row .activity-state,
  .tool-activity-row .activity-actions {
    grid-column:3;
    grid-row:1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .status-running.actively-running .activity-copy { color: var(--mg-brand); background: none; animation:none; }
}
</style>
