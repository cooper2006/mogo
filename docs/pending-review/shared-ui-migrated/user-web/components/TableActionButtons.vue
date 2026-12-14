<template>
  <span class="mg-table-actions" @click.stop>
    <n-button
      v-for="action in actions"
      :key="action.label"
      size="small"
      tertiary
      :type="action.tone && action.tone !== 'default' ? action.tone : undefined"
      :disabled="action.disabled"
      :loading="action.loading"
      :title="action.title || action.label"
      @click="action.onClick"
    >
      <span class="mg-action-content">
        <svg
          v-if="action.icon"
          class="mg-action-icon"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path v-for="(d, index) in iconPaths[action.icon]" :key="index" :d="d" />
        </svg>
        <span>{{ action.label }}</span>
      </span>
    </n-button>
  </span>
</template>

<script setup lang="ts">
import { NButton } from 'naive-ui'
import { iconPaths, type TableAction } from '../utils/tableActionIcons'

defineProps<{ actions: TableAction[] }>()
</script>
