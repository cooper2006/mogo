<template>
  <div class="mg-page mg-page--wide">
    <PageIntro
      :title="t('legacy.organizations_users')"
      :description="t('legacy.control_organizations_departments_users_roles_and_permissions')"
      :tags="[t('legacy.organization_management'), t('legacy.permissions'), 'RBAC']"
    />

    <div class="page-grid">
      <div class="span-8">
        <n-card :bordered="false" size="large">
          <template #header>{{ t('legacy.organizations') }}</template>
          <n-data-table :columns="columns" :data="pagedRows" :pagination="false" />
          <TablePagination v-model:page="page" :page-size="pageSize" :total="rows.length" :show-size-picker="false" />
        </n-card>
      </div>
      <div class="span-4">
        <n-card :bordered="false" size="large">
          <template #header>{{ t('legacy.managed_resources') }}</template>
          <n-space vertical :size="10">
            <n-tag v-for="item in items" :key="item" round>{{ item }}</n-tag>
          </n-space>
        </n-card>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { t } from '@/composables/i18n';
import TablePagination from '@mogo/shared-ui/components/TablePagination.vue';
import PageIntro from '@/components/PageIntro.vue';

const page = ref(1);
const pageSize = 5;

const columns = computed(() => [
  { title: t('legacy.organization_a3540e8'), key: 'name' },
  { title: t('legacy.code'), key: 'code' },
  { title: t('legacy.admin'), key: 'owner' },
  { title: t('legacy.policy'), key: 'policy' },
  { title: t('legacy.status'), key: 'status' },
]);

const rows = computed(() => [
  { name: t('organizations.demo.hq'), code: 'hq', owner: t('organizations.demo.ownerLiu'), policy: t('legacy.shared_models_own_capabilities'), status: t('legacy.active') },
  { name: t('organizations.demo.sales'), code: 'sales', owner: t('organizations.demo.ownerChen'), policy: t('legacy.organization_isolation'), status: t('legacy.active') },
  { name: t('organizations.demo.delivery'), code: 'delivery', owner: t('organizations.demo.ownerLi'), policy: t('legacy.privileged_browser_automation'), status: t('legacy.pilot') },
]);
const pagedRows = computed(() => rows.value.slice((page.value - 1) * pageSize, page.value * pageSize));

const items = computed(() => [t('legacy.organization_a3540e8'), t('legacy.dept'), t('legacy.user_9ba763e'), t('legacy.role'), t('legacy.user_groups'), t('legacy.sign_in_methods')]);
</script>
