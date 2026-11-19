<!--
  063 T002 —— 旧「资产审批」页壳。

  资产申领审批功能已并入统一审批中心（/approvals-center「申领审批」视图），
  原 /assets/approvals 路由在 router/routes.ts 中改为重定向（书签兼容）。
  本文件保留为兼容挂载壳（不删除文件，见 AGENTS.md），承载 PageIntro 与
  PortalApprovalPanel，行为与整合前一致；正式入口以审批中心为准。
-->
<script setup lang="ts">
import { t } from '@/composables/i18n';
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NAlert, NButton } from 'naive-ui';
import PageIntro from '@/components/PageIntro.vue';
import PortalApprovalPanel from '@/views/approvals/PortalApprovalPanel.vue';

const route = useRoute();
const router = useRouter();

/** 045 互链：asset_type/asset_key query → 聚焦该资产申领记录。 */
const focusAsset = computed(() => {
  const qType = route.query.asset_type as string | undefined;
  const qKey = route.query.asset_key as string | undefined;
  return qType && qKey ? { type: qType, key: qKey } : null;
});

function goAssetCenterPage() {
  router.push('/assets');
}

/** 清除聚焦：回到审批中心申领审批视图（本页已收敛为旧入口的壳）。 */
function clearFocus() {
  router.push({ path: '/approvals-center', query: { tab: 'portal' } });
}
</script>

<template>
  <div class="mg-page">
    <PageIntro
      :title="t('资产审批')"
      :description="t('审批员工的门户申领：批准即写入用户级 asset:use 授权并即时生效；拒绝 / 回收均留审计。不能审批自己提交的申领单。')"
    >
      <template #actions>
        <NButton size="small" quaternary @click="goAssetCenterPage">{{ t('资产中心') }}</NButton>
      </template>
    </PageIntro>

    <NAlert type="info" :bordered="false" style="margin-bottom: 12px">
      {{ t('资产审批已并入「审批中心」；本页仅为旧入口兼容，请统一在审批中心处理申领审批。') }}
    </NAlert>

    <PortalApprovalPanel :focus-asset="focusAsset" @clear-focus="clearFocus" />
  </div>
</template>
