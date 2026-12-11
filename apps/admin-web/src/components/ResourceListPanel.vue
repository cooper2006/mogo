<template>
  <n-card class="list-card shell-card" :bordered="false" size="large">
    <slot name="toolbar" />
    <slot />
    <slot name="footer" />
  </n-card>
</template>

<script setup lang="ts">
import { NCard } from 'naive-ui'

/**
 * 列表页外壳：统一 `list-card shell-card` 卡片（圆角/阴影/内边距由 base.css 提供）。
 *
 * 取代各列表页重复的
 * `<n-card class="list-card shell-card" :bordered="false" size="large">…</n-card>`
 * 样板。页面把原有的筛选行（含页面级 `.list-filter-row` 样式）放进 `#toolbar`，
 * 表格/网格放进默认插槽，分页放进 `#footer`。
 *
 * 只统一外壳、不改动内部结构：筛选行、列表体的 scoped 样式仍留在页面作用域，
 * 避免跨组件样式失效造成的视觉回归。
 *
 * 纯布局组件，无业务逻辑；两端共享（parity 门禁登记）。
 */
</script>
