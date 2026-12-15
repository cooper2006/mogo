<script setup lang="ts">
import { t } from '@/composables/i18n';
import { useLazyReveal } from '@/composables/useLazyReveal';
import { formatAdminDateTime } from '@/composables/adminTimezone';
import { computed, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { NButton, NTag, NSelect, NEmpty, NAffix, NPopconfirm, useMessage } from 'naive-ui';
import PageIntro from '../components/PageIntro.vue';
import { fetchCapabilities, fetchEmployeeAssets, fetchDagAssets, patchCapability, deleteCapability, type CapabilityAsset, type EmployeeAsset, type DagAsset } from '../api/capabilities';
import { fetchTemplates, type TemplateSummary } from '../api/templates';
import { fetchSkills, type SkillItem } from '../api/skills';
import { fetchTrustRatings, type TrustRating } from '../api/trustRatings';
import { fetchPortalListings, fetchPortalApprovals, type PortalListing, type PortalApprovalItem } from '../api/portal';
import { ASSET_TYPES, assetTypeLabel, type AssetType } from '../api/assetTypes';
import { assetCardKindLabel } from './assets/assetKindLabels';
import RegisterCapabilityDialog from '../views/capabilities/RegisterCapabilityDialog.vue';

// 045 资产中心（FR-1/2/3/4/5）—— admin-web 统一资产视图。
// 后端补 `GET /api/v1/capabilities/list`（批次1，018），其余复用既有 admin
// 接口（templates / dags / skills / trust-ratings / portal-admin），前端 join
// 成统一资产列表。045 统一口径（2026-11-18）：资产中心 / 评级 / 上架 / 用户端
// 门户四面共用同一六类存储类型坐标系；mcp/tool/connector 是能力资产的展示
// 细分（kind 字段），不作为顶层分类。

interface AssetRow {
  key: string;                       // `${asset_type}:${asset_key}`，与上架/评级/申领同源
  assetType: AssetType;
  assetKey: string;
  name: string;
  kind: string;                      // 能力资产细分（mcp/tool/connector）；其余=资产类型
  level: string | null;              // 可信评级 L1–L4
  listed: boolean;                   // 是否上架门户（FR-3）
  grantCount: number;                // 已授权 grant 次数（FR-5）
  recentGrant: PortalApprovalItem | null; // 最近一次申领明细（FR-5）
  state?: string;                    // 能力资产状态（active/deprecated/offline），删除前置判定
}

const router = useRouter();
const loading = ref(true);
const error = ref('');
const rows = ref<AssetRow[]>([]);
const assetCategory = ref<AssetType | 'all'>('all');
const showRegister = ref(false);
const message = useMessage();

/** 类型下拉 = 六类存储类型（四面统一口径，标签取 assetTypes 单一口径）。 */
const categoryOptions = computed(() => ASSET_TYPES.map((value) => ({ label: assetTypeLabel(value), value })));

/* 045 统一生命周期（2026-11-18）：上架态单一数据源 = portal_listings.published，
 * 技能与能力资产同列同源（修 D3）。发布态（publication_status）与上架正交，
 * 不再用发布态冒充上架态；下架记录 published=false 也不算已上架（修 listingMap.has 误判）。
 */

async function loadAll() {
  loading.value = true;
  error.value = '';
  try {
    // 七块并发：能力资产 + 数字员工 + 编排 + 模板 + 技能 + 评级 + 上架 + 申领。
    const [caps, emps, dags, tpls, skills, ratings, listings, requests] = await Promise.all([
      fetchCapabilities().catch(() => [] as CapabilityAsset[]),
      fetchEmployeeAssets().catch(() => [] as EmployeeAsset[]),
      fetchDagAssets().catch(() => [] as DagAsset[]),
      fetchTemplates().catch(() => ({ items: [] as TemplateSummary[], total: 0 })),
      fetchSkills().catch(() => [] as SkillItem[]),
      fetchTrustRatings().catch(() => [] as TrustRating[]),
      fetchPortalListings().catch(() => [] as PortalListing[]),
      fetchPortalApprovals().catch(() => [] as PortalApprovalItem[]),
    ]);

    // 评级 map：key = `${asset_type}:${asset_key}`（与 trust_ratings.asset_type/asset_key 同源）。
    const ratingMap = new Map<string, TrustRating>();
    ratings.forEach((r) => ratingMap.set(`${r.asset_type}:${r.asset_key}`, r));

    // 上架 map：同 key。
    const listingMap = new Map<string, PortalListing>();
    listings.forEach((l) => listingMap.set(`${l.asset_type}:${l.asset_key}`, l));

    // 申领 map：按 status=granted 聚合，按 updated_at 倒序取最近 1 条（§3.3）。
    const grantMap = new Map<string, PortalApprovalItem[]>();
    requests
      .filter((r) => r.status === 'granted')
      .forEach((r) => {
        const k = `${r.asset_type}:${r.asset_key}`;
        const arr = grantMap.get(k) ?? [];
        arr.push(r);
        grantMap.set(k, arr);
      });
    grantMap.forEach((arr) =>
      arr.sort((a, b) =>
        (b.granted_at || b.decided_at || '').localeCompare(a.granted_at || a.decided_at || ''),
      ),
    );

    const next: AssetRow[] = [];
    skills.forEach((s) => {
      const key = `skill:${s.id}`;
      next.push({
        key,
        assetType: 'skill',
        assetKey: s.id,
        name: s.name,
        kind: s.lifecycle?.authoringMode ?? 'package',
        level: ratingMap.get(key)?.level ?? null,
        // 045 修 D3：上架态读 portal_listings.published，与能力资产同源。
        listed: listingMap.get(key)?.published === true,
        grantCount: grantMap.get(key)?.length ?? 0,
        recentGrant: grantMap.get(key)?.[0] ?? null,
      });
    });
    caps.forEach((c) => {
      const key = `capability_asset:${c.asset_id}`;
      next.push({
        key,
        assetType: 'capability_asset',
        assetKey: c.asset_id,
        name: c.name,
        // mcp/tool/connector 展示细分保留在 kind，分类坐标用存储类型。
        kind: c.kind,
        level: ratingMap.get(key)?.level ?? null,
        // 045：published=false（已下架）不再误判为已上架。
        listed: listingMap.get(key)?.published === true,
        grantCount: grantMap.get(key)?.length ?? 0,
        recentGrant: grantMap.get(key)?.[0] ?? null,
        state: c.state,
      });
    });
    // 051 决策 #2：数字员工并入资产中心同一坐标系（asset_type=employee）。
    emps.forEach((e) => {
      const key = `employee:${e.asset_key}`;
      next.push({
        key,
        assetType: 'employee',
        assetKey: e.asset_key,
        name: e.name,
        kind: 'employee',
        level: ratingMap.get(key)?.level ?? null,
        listed: listingMap.get(key)?.published === true,
        grantCount: grantMap.get(key)?.length ?? 0,
        recentGrant: grantMap.get(key)?.[0] ?? null,
      });
    });
    // 045 统一口径：编排（SOP 模板克隆副本）并入统一坐标。
    dags.forEach((d) => {
      const key = `dag_definition:${d.asset_key}`;
      next.push({
        key,
        assetType: 'dag_definition',
        assetKey: d.asset_key,
        name: d.name,
        kind: 'dag_definition',
        level: ratingMap.get(key)?.level ?? null,
        listed: listingMap.get(key)?.published === true,
        grantCount: grantMap.get(key)?.length ?? 0,
        recentGrant: grantMap.get(key)?.[0] ?? null,
      });
    });
    // 045 P3：广场模板（员工模板 / SOP 模板）并入统一坐标。
    tpls.items.forEach((tpl) => {
      const key = `${tpl.asset_type}:${tpl.template_id}`;
      next.push({
        key,
        assetType: tpl.asset_type,
        assetKey: tpl.template_id,
        name: tpl.name,
        kind: tpl.asset_type,
        level: ratingMap.get(key)?.level ?? null,
        listed: listingMap.get(key)?.published === true,
        grantCount: grantMap.get(key)?.length ?? 0,
        recentGrant: grantMap.get(key)?.[0] ?? null,
      });
    });
    rows.value = next;
  } catch {
    error.value = '资产中心数据加载失败';
  } finally {
    loading.value = false;
  }
}

const filteredRows = computed(() =>
  assetCategory.value === 'all' ? rows.value : rows.value.filter((r) => r.assetType === assetCategory.value),
);
/** 资产卡片走滚动延迟加载；root 不传，使用页面 viewport 滚动。 */
const { visible: visibleRows, hasMore, sentinelRef, revealMore, reset } = useLazyReveal(filteredRows);
watch(assetCategory, reset);

const categorySummary = computed(() => {
  const base = Object.fromEntries(ASSET_TYPES.map((tp) => [tp, 0])) as Record<AssetType, number>;
  rows.value.forEach((r) => {
    base[r.assetType] += 1;
  });
  return base;
});

function goTrustRating(row: AssetRow) {
  router.push({ path: '/assets/ratings', query: { asset_type: row.assetType, asset_key: row.assetKey } });
}
function goPortalListing(row: AssetRow) {
  router.push({ path: '/assets/listings', query: { asset_type: row.assetType, asset_key: row.assetKey } });
}
function goPortalApproval(row: AssetRow) {
  // 063：申领审批已并入审批中心，资产 → 申领互链直达审批中心「申领审批」视图并聚焦该资产。
  router.push({
    path: '/approvals-center',
    query: { tab: 'portal', asset_type: row.assetType, asset_key: row.assetKey },
  });
}

/** 删除能力资产：仅「已下线 + 门户未在架」可删，与后端 fail-closed 守卫同口径。 */
async function removeCapability(row: AssetRow) {
  try {
    await deleteCapability(row.assetKey);
    message.success(t('资产已删除'));
    await loadAll();
  } catch (error: any) {
    const detail = error?.response?.data?.detail;
    message.error(t('删除失败') + '：' + String(detail || error?.message || error));
  }
}

function deleteBlockedReason(row: AssetRow): string | null {
  if (row.assetType !== 'capability_asset') return t('仅能力资产支持在此删除');
  if (row.state !== 'offline') return t('请先下线该能力资产再删除');
  if (row.listed) return t('门户在架资产不可删除，请先在「资产上架」下架');
  return null;
}

/** 能力资产生命周期状态 → 展示文案（active / deprecated / offline）。 */
function capabilityStateLabel(state?: string): string {
  if (state === 'offline') return t('已下线');
  if (state === 'deprecated') return t('已弃用');
  return t('启用中');
}

/** 状态 → mg-status 修饰类：offline 中性、deprecated 警告、其余成功。 */
function capabilityStateClass(state?: string): string {
  if (state === 'offline') return 'mg-status--neutral';
  if (state === 'deprecated') return 'mg-status--warning';
  return 'mg-status--success';
}

/** 下线能力资产：后端要求租户管理员及以上；成功后删除按钮随 state 变为可用。 */
async function takeOffline(row: AssetRow) {
  try {
    await patchCapability(row.assetKey, { state: 'offline' });
    message.success(t('资产已下线'));
    await loadAll();
  } catch (error: any) {
    const detail = error?.response?.data?.detail;
    message.error(t('下线失败') + '：' + String(detail || error?.message || error));
  }
}

onMounted(loadAll);
</script>

<template>
  <div class="mg-page">
    <PageIntro :title="t('资产中心')" :description="t('统一查看技能与能力资产的上架、评级与申领状态。')" />

    <NAffix :offset-distance="80">
      <div class="filter-bar">
        <div class="filter-field">
          <div class="mg-caption">{{ t('资产类型') }}</div>
          <NSelect
            v-model:value="assetCategory"
            :options="[{ label: t('全部'), value: 'all' }, ...categoryOptions]"
            style="width: 160px"
          />
        </div>
        <div class="summary-line mg-text-2">
          <template v-for="(tp, idx) in ASSET_TYPES" :key="tp">
            <span v-if="idx > 0"> · </span>{{ assetTypeLabel(tp) }}<strong>{{ categorySummary[tp] }}</strong>
          </template>
        </div>
        <div class="filter-actions">
          <NButton size="small" :loading="loading" @click="loadAll">{{ t('刷新') }}</NButton>
          <NButton type="primary" size="small" @click="showRegister = true">{{ t('新建能力资产') }}</NButton>
        </div>
      </div>
    </NAffix>

    <div v-if="loading" class="state-block mg-text-3">{{ t('加载中…') }}</div>

    <div v-else-if="error" class="state-block state-block--error">
      <div>{{ error }}</div>
      <div class="state-retry">
        <NButton size="tiny" @click="loadAll">{{ t('重试') }}</NButton>
      </div>
    </div>

    <NEmpty
      v-else-if="filteredRows.length === 0"
      :description="t('暂无资产，请调整筛选或先在各管理页上架资产。')"
      class="state-block"
    />

    <div v-else class="asset-grid">
      <div v-for="row in visibleRows" :key="row.key" class="mg-grid-card asset-card">
        <div class="card-head">
          <NTag size="small" :bordered="false">{{ assetTypeLabel(row.assetType) }}</NTag>
          <div class="card-tags">
            <span class="mg-status" :class="row.listed ? 'mg-status--success' : 'mg-status--neutral'">{{ row.listed ? t('已上架') : t('未上架') }}</span>
            <span
              v-if="row.assetType === 'capability_asset'"
              class="mg-status"
              :class="capabilityStateClass(row.state)"
            >{{ capabilityStateLabel(row.state) }}</span>
            <NTag v-if="row.level" size="small" :bordered="false">{{ t('评级 {level}', { level: row.level }) }}</NTag>
          </div>
        </div>
        <div class="card-title">{{ row.name }}</div>
        <div class="card-desc">
          <span>{{ assetCardKindLabel(row.assetType, row.kind) }}</span>
          <span aria-hidden="true">·</span>
          <span>{{ t('已授权 {count} 次', { count: row.grantCount }) }}</span>
        </div>
        <div class="card-footrow">
          <div v-if="row.recentGrant" class="card-footnote">
            {{ t('最近申领：') }}{{ row.recentGrant.asset_name }} · {{ formatAdminDateTime(row.recentGrant.granted_at || row.recentGrant.decided_at, '—') }}
          </div>
          <span class="card-actions">
            <NButton size="tiny" quaternary @click="goTrustRating(row)">{{ t('评级') }}</NButton>
            <NButton size="tiny" quaternary @click="goPortalListing(row)">{{ t('上架') }}</NButton>
            <NButton size="tiny" quaternary @click="goPortalApproval(row)">{{ t('申领') }}</NButton>
            <NPopconfirm
              v-if="row.assetType === 'capability_asset'"
              :positive-text="t('下线')"
              :negative-text="t('取消')"
              :disabled="row.state === 'offline'"
              @positive-click="takeOffline(row)"
            >
              <template #trigger>
                <NButton
                  size="tiny"
                  quaternary
                  :disabled="row.state === 'offline'"
                  :title="row.state === 'offline' ? t('已下线') : ''"
                >
                  {{ t('下线') }}
                </NButton>
              </template>
              {{ t('下线后该资产在用户端门户不可见，且可以删除，确认下线？') }}
            </NPopconfirm>
            <NPopconfirm
              v-if="row.assetType === 'capability_asset'"
              :positive-text="t('删除')"
              :negative-text="t('取消')"
              :disabled="!!deleteBlockedReason(row)"
              @positive-click="removeCapability(row)"
            >
              <template #trigger>
                <NButton
                  size="tiny"
                  quaternary
                  type="error"
                  :disabled="!!deleteBlockedReason(row)"
                  :title="deleteBlockedReason(row) || ''"
                >
                  {{ t('删除') }}
                </NButton>
              </template>
              {{ t('删除后不可恢复，该能力资产的评级与申领记录不再可查，确认删除？') }}
            </NPopconfirm>
          </span>
        </div>
      </div>
      <div ref="sentinelRef" class="mg-lazy-sentinel">
        <button v-if="hasMore" type="button" class="mg-lazy-more" @click="revealMore">{{ t('ui.load_more') }}</button>
      </div>
    </div>
  </div>
  <RegisterCapabilityDialog v-model:show="showRegister" @registered="loadAll" />
</template>

<style scoped>
/* 颜色与间距全部来自设计令牌（styles/tokens.css），深色主题自动跟随。 */
.filter-bar {
  display: flex;
  align-items: center;
  gap: var(--mg-space-4);
  flex-wrap: wrap;
  padding: var(--mg-space-3) var(--mg-space-4);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-lg);
  background: var(--mg-bg-surface);
  box-shadow: var(--mg-shadow-sm);
}

.filter-field {
  display: flex;
  flex-direction: column;
  gap: var(--mg-space-1);
}

.summary-line {
  font-size: var(--mg-font-size-sm);
}

.filter-actions {
  display: flex;
  align-items: center;
  gap: var(--mg-space-2);
  margin-left: auto;
}

.summary-line strong {
  color: var(--mg-text-1);
  font-weight: var(--mg-weight-semibold);
  font-variant-numeric: tabular-nums;
}

.state-block {
  padding: var(--mg-space-8) var(--mg-space-4);
  text-align: center;
}

.state-block--error {
  border: 1px solid var(--mg-danger-border);
  border-radius: var(--mg-radius-lg);
  background: var(--mg-danger-bg);
  color: var(--mg-danger-text);
}

.state-retry {
  margin-top: var(--mg-space-2);
}

.asset-grid {
  display: grid;
  padding-top: 2px;
  gap: var(--mg-density-grid-gap);
  grid-template-columns: repeat(auto-fill, minmax(var(--mg-density-card-min-width), 1fr));
}

/* 网格卡表面统一走 base.css 的 .mg-grid-card（10px 圆角 + shadow-sm），
 * 此处只补卡内语义词表（card-head/card-tags/card-title/card-desc/card-footrow）
 * 与网格卡基准留白（min-height/padding/gap 三变量）及 hover 抬升，与 /tools 基准同源。 */
.asset-card {
  min-height: var(--mg-density-card-min-height);
  padding: var(--mg-density-card-padding);
  gap: var(--mg-density-card-gap);
  transition:
    border-color var(--mg-transition-fast),
    box-shadow var(--mg-transition-fast),
    transform var(--mg-transition-fast);
}

.asset-card:hover {
  /* 与 /tools、/skills、/employees 网格卡一致：hover 蓝色描边 + 抬升 */
  border-color: rgba(54, 106, 255, 0.36);
  box-shadow: var(--mg-shadow-raised-hover);
  transform: translateY(-2px);
}

.card-head,
.card-footrow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.card-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.card-title {
  min-width: 0;
  overflow-wrap: anywhere;
  color: var(--mg-text-1);
  font-size: 16px;
  font-weight: 800;
}

.card-desc {
  display: flex;
  align-items: center;
  gap: var(--mg-space-1);
  flex-wrap: wrap;
  color: var(--mg-text-2);
  font-size: 13px;
}

.card-footnote {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--mg-text-3);
  font-size: 12px;
}

.card-actions {
  display: flex;
  align-items: center;
  gap: var(--mg-space-2);
  flex-shrink: 0;
}

.card-footrow {
  margin-top: auto;
  min-height: 28px;
  padding-top: var(--mg-space-3);
  border-top: 1px solid var(--mg-divider);
}
</style>
