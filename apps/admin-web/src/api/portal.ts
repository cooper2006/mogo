import { apiClient } from './client';
import type { AssetType } from './assetTypes';
import { t } from '../composables/i18n';

/**
 * 037 统一门户 —— 管理侧 API 客户端（上架 / 下架 / 审批队列 / 批准拒绝 / 回收）。
 *
 * 后端契约见 ``services/admin-api/app/api/routes/portal_admin.py``；
 * 终端用户侧（浏览 / 申领）在 user-web ``src/api/portal.ts``，走 chat-api。
 */

/**
 * 门户资产类型。
 *
 * 与 admin-api `app/services/asset_types.py::CATALOG_ASSET_TYPES` 对齐：
 * 045 §4.2 六类统一坐标（单一口径见 api/assetTypes.ts）。模板两类由 053
 * 发布流程双写上架（045 P3），编排为 SOP 模板副本等 dag_definitions 资产。
 */
export type PortalAssetType = AssetType;

export interface PortalListing {
  asset_type: PortalAssetType;
  asset_key: string;
  category: string;
  published_by: string;
  published_at: string | null;
  unpublished_at: string | null;
  published: boolean;
  name?: string;
  is_active_asset?: boolean;
}

export type PortalRequestStatus = 'applied' | 'approved' | 'rejected' | 'granted' | 'revoked' | 'expired';

export interface PortalApprovalItem {
  request_id: string;
  requester_id: string;
  asset_type: PortalAssetType;
  asset_key: string;
  asset_name?: string;
  reason: string;
  status: PortalRequestStatus;
  approver_id: string;
  applied_at: string | null;
  decided_at: string | null;
  decided_reason: string;
  granted_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  can_decide?: boolean;
}

export async function fetchPortalListings(params: { publishedOnly?: boolean } = {}): Promise<PortalListing[]> {
  const { data } = await apiClient.get<{ items: PortalListing[] }>('/api/v1/portal/listings', {
    params: { published_only: params.publishedOnly ?? true },
  });
  return data?.items ?? [];
}

export async function publishPortalListing(payload: {
  assetType: PortalAssetType;
  assetKey: string;
  category?: string;
}): Promise<{ published: boolean; listing: PortalListing }> {
  const { data } = await apiClient.post('/api/v1/portal/listings', {
    asset_type: payload.assetType,
    asset_key: payload.assetKey,
    category: payload.category ?? '',
  });
  return data;
}

export async function unpublishPortalListing(assetType: PortalAssetType, assetKey: string): Promise<{ unpublished: boolean }> {
  const { data } = await apiClient.delete(`/api/v1/portal/listings/${encodeURIComponent(assetType)}/${encodeURIComponent(assetKey)}`);
  return data;
}

export async function fetchPortalApprovals(params: { status?: PortalRequestStatus | 'all' } = {}): Promise<PortalApprovalItem[]> {
  const { data } = await apiClient.get<{ items: PortalApprovalItem[] }>('/api/v1/portal/approvals', {
    params: { status: params.status ?? 'applied' },
  });
  return data?.items ?? [];
}

export async function decidePortalApproval(
  requestId: string,
  payload: { approved: boolean; reason?: string },
): Promise<{ status: PortalRequestStatus; changed: boolean; request: PortalApprovalItem | null }> {
  const { data } = await apiClient.post(`/api/v1/portal/approvals/${encodeURIComponent(requestId)}/decide`, {
    approved: payload.approved,
    reason: payload.reason ?? '',
  });
  return data;
}

export async function revokePortalGrant(requestId: string, reason = ''): Promise<{ revoked: boolean; grant_removed: boolean }> {
  const { data } = await apiClient.post(
    `/api/v1/portal/requests/${encodeURIComponent(requestId)}/revoke`,
    { reason },
  );
  return data;
}

/** 申领单状态 → i18n key（key 即中文原文，经 t() 输出当前语言）。 */
const PORTAL_STATUS_KEYS: Record<PortalRequestStatus, string> = {
  applied: '待审批',
  approved: '已批准',
  rejected: '已拒绝',
  granted: '已开通',
  revoked: '已回收',
  expired: '已到期',
};

/** 兼容既有导出：值为中文 key，展示时请走 portalStatusLabel()。 */
export const PORTAL_STATUS_LABELS = PORTAL_STATUS_KEYS;

export function portalStatusLabel(status?: string): string {
  if (!status) return '';
  const key = PORTAL_STATUS_KEYS[status as PortalRequestStatus];
  return key ? t(key) : status;
}
