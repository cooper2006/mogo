<script setup lang="ts">
import { computed } from 'vue'
import type { SessionSummary } from '../../api/sessions'
import { formatAppShortDateTime } from '../../composables/appTimezone'

const props = defineProps<{ session: SessionSummary; now: number }>()
const value = computed(() => props.session.last_message_at || props.session.updated_at || props.session.created_at)
const label = computed(() => formatAppShortDateTime(value.value || undefined, ''))
</script>

<template>
  <time v-if="label" class="session-activity-label" :datetime="value || undefined" :title="label">{{ label }}</time>
</template>

<style scoped>
.session-activity-label{flex:none;max-width:84px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--mg-text-3);font-size:10px;font-weight:400}
</style>
