<template>
  <div class="mg-page approval-todos-page">
    <header class="mg-page-head">
      <div class="mg-page-head__text">
        <h1 class="mg-page-title">{{ t('orchestration.todos.title') }}</h1>
        <p class="mg-page-desc" :title="t('orchestration.todos.subtitle')">{{ t('orchestration.todos.subtitle') }}</p>
      </div>
    </header>

    <n-card class="shell-card" :bordered="false" size="large">
      <div class="todos-toolbar">
        <div class="mg-stat-grid todos-metrics">
          <div class="mg-stat">
            <span class="mg-stat__label">{{ t('orchestration.todos.metricPending') }}</span>
            <span class="mg-stat__value">{{ todos.length }}</span>
          </div>
          <div class="mg-stat">
            <span class="mg-stat__label">{{ t('orchestration.todos.metricUrgent') }}</span>
            <span class="mg-stat__value">{{ urgentCount }}</span>
            <span class="mg-stat__foot">{{ t('orchestration.todos.metricUrgentNote') }}</span>
          </div>
        </div>
        <n-button quaternary :loading="loading" @click="load">
          <template #icon>
            <n-icon><RefreshOutline /></n-icon>
          </template>
          {{ t('orchestration.todos.refresh') }}
        </n-button>
      </div>
      <n-spin :show="loading">
        <n-data-table
 v-if="todos.length"
 :columns="columns"
 :data="pagedTodos"
 :bordered="false"
 :pagination="false"
 />
        <TablePagination
          v-if="todos.length"
          v-model:page="page"
          v-model:page-size="pageSize"
          :total="todos.length"
        />
        <EmptyState v-else-if="!loading" :title="t('orchestration.todos.emptyTitle')">
          <p>{{ t('orchestration.todos.emptyReason') }}</p>
          <p>{{ t('orchestration.todos.emptyAction') }}</p>
        </EmptyState>
      </n-spin>
    </n-card>

    <!-- naive-ui 2.45 的事件名是 positive-click / negative-click（不是 positive/negative）；
         写错只会静默关闭弹层而不执行回调。onPositiveClick 同步返回 false 可保持弹层打开。 -->
    <n-modal
      v-model:show="modalOpen"
      preset="dialog"
      :title="
        modalDecision === 'approve'
          ? t('orchestration.todos.approve_title')
          : t('orchestration.todos.reject_title')
      "
      :positive-text="
        modalDecision === 'approve'
          ? t('orchestration.todos.approve')
          : t('orchestration.todos.reject')
      "
      :negative-text="t('orchestration.todos.cancel')"
      :loading="submitting"
      :positive-button-props="modalDecision === 'reject' ? { type: 'error' } : undefined"
      @positive-click="submit"
      @negative-click="modalOpen = false"
    >
      <p class="todo-context">
        {{
          t('orchestration.todos.modal_context', {
            orchestration: activeTodo?.orchestration_id ?? '--',
            node: activeTodo?.node_id ?? '--',
          })
        }}
      </p>
      <n-input
        v-model:value="reason"
        type="textarea"
        :rows="3"
        :placeholder="
          modalDecision === 'reject'
            ? t('orchestration.todos.reject_reason_required')
            : t('orchestration.todos.reason_optional')
        "
      />
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NIcon,
  NInput,
  NModal,
  NSpin,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import RefreshOutline from '@vicons/ionicons5/es/RefreshOutline'
import { t } from '../../composables/i18n'
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue'
import { formatAppDateTime } from '../../composables/appTimezone'
import { renderMgStatus, type MgStatusTone } from '../../composables/mgStatus'
import {
  decideApproval,
  listApprovalTodos,
  errorMessage,
  type ApprovalDecision,
  type OrchestrationTodo,
} from '../../api/orchestrationRuns'
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue'
import { useClientPagination } from '../../composables/useClientPagination'

defineEmits<{ back: [] }>()

const message = useMessage()
const loading = ref(false)
const todos = ref<OrchestrationTodo[]>([])
const { page, pageSize, pagedRows: pagedTodos } = useClientPagination(todos, { pageSize: 20 })
const modalOpen = ref(false)
const modalDecision = ref<ApprovalDecision>('approve')
const activeTodo = ref<OrchestrationTodo | null>(null)
const reason = ref('')
const submitting = ref(false)


const formatTime = (value?: string | null) => (value ? formatAppDateTime(value) : '--')

/** 24 小时内到期视为紧急（与前端时钟无关，按展示时区解析）。 */
const URGENT_HOURS = 24
const urgentCount = computed(() => {
  const now = Date.now()
  return todos.value.filter((todo) => {
    if (!todo.deadline) return false
    const deadline = new Date(todo.deadline).getTime()
    if (Number.isNaN(deadline)) return false
    return deadline - now <= URGENT_HOURS * 3600 * 1000
  }).length
})

/** 截止时间 → 语义档：已逾期=危险、24h 内=警示、其余=中性。 */
const deadlineTone = (deadline?: string | null): MgStatusTone => {
  if (!deadline) return 'neutral'
  const parsed = new Date(deadline).getTime()
  if (Number.isNaN(parsed)) return 'neutral'
  const delta = parsed - Date.now()
  if (delta < 0) return 'danger'
  if (delta <= URGENT_HOURS * 3600 * 1000) return 'warning'
  return 'neutral'
}

const deadlineLabel = (deadline?: string | null) => {
  if (!deadline) return '--'
  const parsed = new Date(deadline).getTime()
  if (Number.isNaN(parsed)) return '--'
  return parsed - Date.now() < 0
    ? t('orchestration.todos.deadlineOverdue', { time: formatTime(deadline) })
    : formatTime(deadline)
}

const columns: DataTableColumns<OrchestrationTodo> = [
  {
    title: t('orchestration.todos.column_orchestration'),
    key: 'orchestration_id',
    render: (row) => h('strong', row.orchestration_id),
  },
  {
    title: t('orchestration.todos.column_node'),
    key: 'node_id',
    width: 140,
  },
  {
    title: t('orchestration.todos.column_initiator'),
    key: 'initiator_id',
    width: 140,
  },
  {
    title: t('orchestration.todos.column_prompt'),
    key: 'prompt',
    render: (row) => h('span', { class: 'muted' }, row.rendered || row.prompt || '--'),
  },
  {
    title: t('orchestration.todos.column_deadline'),
    key: 'deadline',
    width: 170,
    render: (row) => renderMgStatus(deadlineLabel(row.deadline), deadlineTone(row.deadline)),
  },
  {
    title: t('orchestration.todos.column_actions'),
    key: 'actions',
    width: 160,
    render: (row) => [
      h(
        NButton,
        {
          size: 'small',
          type: 'primary',
          disabled: submitting.value,
          onClick: () => openModal(row, 'approve'),
        },
        { default: () => t('orchestration.todos.approve') }
      ),
      h(
        NButton,
        {
          size: 'small',
          type: 'error',
          ghost: true,
          disabled: submitting.value,
          style: 'margin-left: 8px',
          onClick: () => openModal(row, 'reject'),
        },
        { default: () => t('orchestration.todos.reject') }
      ),
    ],
  },
]

async function load() {
  loading.value = true
  try {
    todos.value = await listApprovalTodos()
  } catch (error: any) {
    message.error(errorMessage(error, t('orchestration.todos.load_failed')))
  } finally {
    loading.value = false
  }
}

function openModal(todo: OrchestrationTodo, decision: ApprovalDecision) {
  activeTodo.value = todo
  modalDecision.value = decision
  reason.value = ''
  modalOpen.value = true
}

/**
 * positive-click 回调。naive-ui 的语义：`onPositiveClick` **同步**返回 false 时
 * 弹层保持打开，返回 Promise/true 则视为已处理并关闭。因此守卫必须是同步函数
 * （async 函数一律返回 Promise，守卫会被绕过），校验通过后才把异步提交接出来。
 */
function submit(): boolean {
  const todo = activeTodo.value
  if (!todo) return false
  // 驳回理由必填：与后端 human_approval.decide 的 403 fail-closed 口径一致，
  // 前端先拦一道，避免提交后才收到错误。
  if (modalDecision.value === 'reject' && !reason.value.trim()) {
    message.warning(t('orchestration.todos.reject_reason_required'))
    return false
  }
  void submitDecision(todo)
  return true
}

async function submitDecision(todo: OrchestrationTodo): Promise<void> {
  submitting.value = true
  try {
    const outcome = await decideApproval(todo.run_id, {
      decision: modalDecision.value,
      reason: reason.value.trim(),
      nodeId: todo.node_id,
    })
    message.success(t('orchestration.todos.decided', { status: outcome.status }))
    modalOpen.value = false
    await load()
  } catch (error: any) {
    // 后端 ApprovalError/RunStoreError 的 detail 已是中文可读串（403/409）。
    message.error(errorMessage(error, t('orchestration.todos.decide_failed')))
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.todos-toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--mg-divider);
}
.todos-metrics {
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  flex: 1;
  max-width: 520px;
}
.todo-context {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--mg-text-2);
}
.muted {
  color: var(--mg-text-2);
}
</style>
