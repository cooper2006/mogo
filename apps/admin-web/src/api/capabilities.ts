import { apiClient } from './client';

// 045 资产中心 —— 能力资产 admin 只读 API（FR-1）。
// 后端 `GET /api/v1/capabilities/list`（admin JWT）返回 `{code, message, data}`
// 信封，与 trust-ratings / portal-admin 同一约定，因此解包 `data.data.items`。

export type CapabilityKind = 'rest' | 'mcp' | 'tool' | 'connector';
export type CapabilityState = 'active' | 'deprecated' | 'offline';

/** 018 `capability_assets` 集合文档（045 FR-1 投影字段）。 */
export interface CapabilityAsset {
  asset_id: string;
  name: string;
  kind: CapabilityKind | string;
  state: CapabilityState | string;
  contract: {
    input: Record<string, unknown>;
    output: Record<string, unknown>;
    errors: Record<string, unknown>;
    sla: Record<string, unknown>;
  };
  version: number;
  owner_role: string;
  endpoint: string;
  method: string;
  a2a_exposed: boolean;
  last_seen_at: string | null;
  updated_at: string | null;
}

export interface CapabilityListResult {
  items: CapabilityAsset[];
  total: number;
}

/** 后端统一信封 `{code, message, data}`（与 trust-ratings 同一约定）。 */
interface ApiEnvelope<T> {
  code: number;
  message: string;
  data: T;
}

/** 资产中心类型下拉 4 项（FR-4）：skill / mcp / tool / connector。 */
export type AssetCategory = 'skill' | 'mcp' | 'tool' | 'connector';

/**
 * 051 决策 #2：数字员工纳入 045 资产中心，`asset_type=employee`。
 *
 * 后端 `GET /api/v1/capabilities/list/employee`（admin-api
 * `app/api/routes/capability_assets.py::list_employee_assets_admin`）按
 * `(asset_type, asset_key)` 统一坐标返回员工行：``asset_key`` 即
 * ``employees._id``，与 037 门户上架/认领的 ``asset_key`` 同源。
 */
export interface EmployeeAsset {
  asset_type: 'employee';
  asset_key: string;
  name: string;
  /** 员工状态（active / disabled / archived），对应门户上架的可发布判定。 */
  state: string;
  kind: string;
  owner_role: string;
  owner: string;
  created_by: string;
  updated_at: string | null;
  deleted_at: string | null;
}

/**
 * `GET /api/v1/capabilities/list/employee` → EmployeeAsset[]。
 * 供资产中心 / 门户上架页按统一坐标 join 员工资产。
 */
export async function fetchEmployeeAssets(): Promise<EmployeeAsset[]> {
  const { data } = await apiClient.get<ApiEnvelope<{ items: EmployeeAsset[] }>>('/api/v1/capabilities/list/employee');
  return data.data.items;
}

/** 编排资产（asset_type=dag_definition）：SOP 模板克隆副本等 dag_definitions 资产。 */
export interface DagAsset {
  asset_type: 'dag_definition';
  asset_key: string;
  name: string;
  state: string;
  kind: string;
  owner_role: string;
  owner: string;
  created_by: string;
  updated_at: string | null;
  deleted_at: string | null;
}

/**
 * `GET /api/v1/capabilities/list/dag_definition` → DagAsset[]。
 * 供资产中心 / 门户上架页按统一坐标 join 编排资产。
 */
export async function fetchDagAssets(): Promise<DagAsset[]> {
  const { data } = await apiClient.get<ApiEnvelope<{ items: DagAsset[] }>>('/api/v1/capabilities/list/dag_definition');
  return data.data.items;
}

/**
 * `GET /api/v1/capabilities/list` → CapabilityAsset[]。
 * 支持 `kind` / `state` 过滤（FR-1）。后端返回 `{code, message, data}` 信封，
 * 与 trust-ratings 同一约定，因此解包 `data.data.items`。
 */
export async function fetchCapabilities(
  params?: { kind?: CapabilityKind | string; state?: CapabilityState | string },
): Promise<CapabilityAsset[]> {
  const { data } = await apiClient.get<ApiEnvelope<CapabilityListResult>>('/api/v1/capabilities/list', {
    params: params as Record<string, string> | undefined,
  });
  return data.data.items;
}

// --- 018/045：admin JWT 鉴权的写接口（注册 / 编辑）---------------------------

export interface CapabilityRegisterPayload {
  name: string;
  endpoint: string;
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH' | 'HEAD' | 'OPTIONS';
  kind?: CapabilityKind;
  owner_role?: string;
  a2a_exposed?: boolean;
  state?: CapabilityState;
  contract?: {
    input?: Record<string, unknown>;
    output?: Record<string, unknown>;
    errors?: Record<string, unknown>;
    sla?: Record<string, unknown>;
  };
}

/**
 * `POST /api/v1/capabilities/register` — admin JWT 鉴权，用于手动注册能力资产。
 */
export async function registerCapability(payload: CapabilityRegisterPayload): Promise<CapabilityAsset> {
  const { data } = await apiClient.post<ApiEnvelope<CapabilityAsset>>(
    '/api/v1/capabilities/register',
    payload,
  );
  return data.data;
}

/**
 * `PATCH /api/v1/capabilities/:asset_id` — 更新已有资产（名称、契约、状态等）。
 */
export async function patchCapability(
  assetId: string,
  payload: Partial<{
    name: string;
    endpoint: string;
    method: string;
    kind: CapabilityKind;
    owner_role: string;
    a2a_exposed: boolean;
    state: CapabilityState;
    contract: CapabilityAsset['contract'];
  }>,
): Promise<CapabilityAsset> {
  const { data } = await apiClient.patch<ApiEnvelope<CapabilityAsset>>(
    `/api/v1/capabilities/${encodeURIComponent(assetId)}`,
    payload,
  );
  return data.data;
}

/**
 * `DELETE /api/v1/capabilities/:asset_id` — 删除能力资产（仅已下线且门户未在架）。
 *
 * 后端 fail-closed：非 offline 返回 409 `capability_active_cannot_delete`，
 * 门户仍在架返回 409 `capability_listed_cannot_delete`。
 */
export async function deleteCapability(assetId: string): Promise<void> {
  await apiClient.delete(`/api/v1/capabilities/${encodeURIComponent(assetId)}`);
}
