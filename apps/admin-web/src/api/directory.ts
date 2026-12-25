import { apiClient } from './client';

export interface DepartmentNode {
  id: string;
  name: string;
  code: string;
  status: 'active' | 'disabled';
  source?: string;
  sourceDeptId?: string;
  connectorId?: string;
  parentId: string | null;
  userCount: number;
  leaderUserIds?: string[];
  leaderNames?: string[];
  children: DepartmentNode[];
}

export interface UserIdentityBrief {
  id: string;
  provider: string;
  connectorId: string;
  connectorName: string;
  providerUserId: string;
  externalName: string;
  bindStatus: string;
}

export interface DirectoryUserItem {
  id: string;
  name: string;
  mobile: string;
  email: string;
  employeeNo?: string;
  status: 'active' | 'disabled';
  source: string;
  sourceUserId: string;
  loginName: string;
  primaryDepartmentId: string;
  primaryDepartmentName: string;
  customFields: Record<string, unknown>;
  identities?: UserIdentityBrief[];
  updatedAt: string;
  positionRoles: Array<{ id: string; name: string; isPrimary: boolean }>;
  pendingPositionRole: boolean;
}

export interface UserFieldDef {
  id: string;
  fieldKey: string;
  label: string;
  fieldType: 'text' | 'textarea' | 'select' | 'multiselect';
  required: boolean;
  options: string[];
  rows: number;
  masked: boolean;
  enabled: boolean;
  sort: number;
  updatedAt: string;
}

export interface UserIdentity {
  id: string;
  provider: string;
  connectorId?: string;
  connectorName?: string;
  providerUserId: string;
  externalName?: string;
  unionId: string;
  corpId: string;
  tenantKey: string;
  isPrimary: boolean;
  bindStatus: 'bound' | 'pending' | 'conflict' | 'inactive';
  lastSyncAt: string;
}

export interface UserInviteLinkResult {
  inviteUrl: string;
  token: string;
  purpose: 'register' | 'set_password';
  expiresAt: string;
}

export interface InviteLinkDetail {
  purpose: 'register' | 'set_password';
  expiresAt: string;
  orgName?: string;
  defaultDepartmentId?: string | null;
  primaryRoleId?: string;
  roleIds?: string[];
  user: {
    name: string;
    mobile: string;
    email: string;
    loginName: string;
  };
}

export async function fetchDepartmentTree() {
  const { data } = await apiClient.get<DepartmentNode[]>('/api/v1/directory/departments/tree');
  return data;
}

export async function createDepartment(payload: { name: string; parentId?: string | null; status: 'active' | 'disabled'; leaderUserIds?: string[] }) {
  const { data } = await apiClient.post('/api/v1/directory/departments', payload);
  return data;
}

export async function updateDepartment(id: string, payload: { name: string; status: 'active' | 'disabled'; leaderUserIds?: string[] }) {
  const { data } = await apiClient.put(`/api/v1/directory/departments/${id}`, payload);
  return data;
}

export async function fetchLeaderCandidates(keyword = '') {
  const { data } = await apiClient.get<Array<{ value: string; label: string }>>('/api/directory/leader-candidates', {
    params: { keyword },
  });
  return data;
}

export async function moveDepartment(id: string, payload: { parentId?: string | null }) {
  const { data } = await apiClient.post(`/api/v1/directory/departments/${id}/move`, payload);
  return data;
}

export async function deleteDepartment(id: string) {
  const { data } = await apiClient.delete(`/api/v1/directory/departments/${id}`);
  return data;
}

export async function fetchUsers(params: {
  departmentId?: string;
  keyword?: string;
  statusFilter?: string;
  sourceFilter?: string;
}) {
  const { data } = await apiClient.get<DirectoryUserItem[]>('/api/v1/directory/users', { params });
  return data;
}

export async function createUser(payload: {
  name: string;
  mobile: string;
  email: string;
  employeeNo?: string;
  status: 'active' | 'disabled';
  source: string;
  sourceUserId: string;
  primaryDepartmentId: string;
  departmentIds: string[];
  loginName: string;
  initialPassword: string;
  primaryRoleId: string;
  roleIds: string[];
}) {
  const { data } = await apiClient.post('/api/v1/directory/users', payload);
  return data;
}

export async function updateUser(
  id: string,
  payload: {
    name: string;
    mobile: string;
    email: string;
    employeeNo?: string;
    status: 'active' | 'disabled';
    source: string;
    sourceUserId: string;
    primaryDepartmentId: string;
    departmentIds: string[];
    loginName: string;
    resetPassword: string;
    primaryRoleId: string;
    roleIds: string[];
  },
) {
  const { data } = await apiClient.put(`/api/v1/directory/users/${id}`, payload);
  return data;
}

export async function deleteUser(id: string) {
  const { data } = await apiClient.delete(`/api/v1/directory/users/${id}`);
  return data;
}

export async function disableUser(id: string) {
  const { data } = await apiClient.post(`/api/v1/directory/users/${id}/disable`);
  return data;
}

export async function enableUser(id: string) {
  const { data } = await apiClient.post(`/api/v1/directory/users/${id}/enable`);
  return data;
}

export async function createOrgInviteLink(payload: { defaultDepartmentId?: string | null; expiresHours?: number; primaryRoleId: string; roleIds?: string[]; accessPolicy?: unknown }) {
  const { data } = await apiClient.post<UserInviteLinkResult>('/api/v1/directory/invites', payload || {});
  return data;
}

export async function fetchInviteLinkDetail(token: string) {
  const { data } = await apiClient.get<InviteLinkDetail>(`/api/v1/directory/invite-links/${token}`);
  return data;
}

export async function acceptInviteLink(
  token: string,
  payload: { name?: string; mobile?: string; email?: string; loginName: string; password: string },
) {
  const { data } = await apiClient.post<{ success: boolean }>(`/api/v1/directory/invite-links/${token}/accept`, payload);
  return data;
}

export async function fetchUserFieldDefs() {
  const { data } = await apiClient.get<UserFieldDef[]>('/api/v1/directory/user-fields');
  return data;
}

export async function createUserFieldDef(payload: {
  fieldKey: string;
  label: string;
  fieldType: UserFieldDef['fieldType'];
  required: boolean;
  options: string[];
  rows: number;
  masked: boolean;
  enabled: boolean;
  sort: number;
}) {
  const { data } = await apiClient.post('/api/v1/directory/user-fields', payload);
  return data;
}

export async function updateUserFieldDef(id: string, payload: {
  fieldKey: string;
  label: string;
  fieldType: UserFieldDef['fieldType'];
  required: boolean;
  options: string[];
  rows: number;
  masked: boolean;
  enabled: boolean;
  sort: number;
}) {
  const { data } = await apiClient.put(`/api/v1/directory/user-fields/${id}`, payload);
  return data;
}

export async function deleteUserFieldDef(id: string) {
  const { data } = await apiClient.delete(`/api/v1/directory/user-fields/${id}`);
  return data;
}

export async function fetchUserCustomFields(userId: string) {
  const { data } = await apiClient.get<{ fields: Array<UserFieldDef & { value: unknown }> }>(`/api/v1/directory/users/${userId}/custom-fields`);
  return data;
}

export async function updateUserCustomFields(userId: string, values: Record<string, unknown>) {
  const { data } = await apiClient.put(`/api/v1/directory/users/${userId}/custom-fields`, { values });
  return data;
}

export async function fetchUserIdentities(userId: string) {
  const { data } = await apiClient.get<UserIdentity[]>(`/api/v1/directory/users/${userId}/identities`);
  return data;
}

export async function addUserIdentity(
  userId: string,
  payload: {
    provider: string;
    connectorId?: string;
    connectorName?: string;
    providerUserId: string;
    externalName?: string;
    unionId: string;
    corpId: string;
    tenantKey: string;
    isPrimary: boolean;
    bindStatus: UserIdentity['bindStatus'];
  },
) {
  const { data } = await apiClient.post(`/api/v1/directory/users/${userId}/identities`, payload);
  return data;
}

export async function deleteUserIdentity(identityId: string) {
  const { data } = await apiClient.delete(`/api/v1/directory/user-identities/${identityId}`);
  return data;
}

export async function fetchAuditLogs(page = 1, pageSize = 20) {
  const { data } = await apiClient.get<{
    page: number;
    pageSize: number;
    total: number;
    items: Array<{
      id: string;
      operator: string;
      action: string;
      targetType: string;
      targetId: string;
      payload: Record<string, unknown>;
      createdAt: string;
    }>;
  }>('/api/v1/directory/audit-logs', { params: { page, pageSize } });
  return data;
}

/* ---------------------------------------------------------------------------
 * 部门批量导入（backend: app/api/routes/directory_import.py，prefix /directory）
 * ------------------------------------------------------------------------- */

export interface DepartmentImportPreviewItem {
  row: number;
  path: string;
  action: 'create' | 'skip';
}

export interface DepartmentImportPreviewError {
  row: number;
  path: string;
  code: string;
}

/** 与 department_import_service.plan_import 的返回体一一对应（另加路由附加的 digest）。 */
export interface DepartmentImportPreview {
  items: DepartmentImportPreviewItem[];
  errors: DepartmentImportPreviewError[];
  createCount: number;
  skipCount: number;
  digest: string;
}

export interface DepartmentImportResult {
  created: number;
  skipped: number;
}

/** GET /directory/departments/import-template → xlsx 二进制（Content-Disposition: attachment）。 */
export async function downloadDepartmentImportTemplate() {
  const { data } = await apiClient.get<Blob>('/api/v1/directory/departments/import-template', {
    responseType: 'blob',
    timeout: 60000,
  });
  return data;
}

/** POST /directory/departments/import-preview（multipart，字段名 file）。 */
export async function previewDepartmentImport(file: File) {
  const form = new FormData();
  form.append('file', file);
  const { data } = await apiClient.post<DepartmentImportPreview>(
    '/api/v1/directory/departments/import-preview',
    form,
    { timeout: 120000 },
  );
  return data;
}

/** POST /directory/departments/import-commit（multipart，字段名 file + digest）。 */
export async function commitDepartmentImport(file: File, digest: string) {
  const form = new FormData();
  form.append('file', file);
  form.append('digest', digest);
  const { data } = await apiClient.post<DepartmentImportResult>(
    '/api/v1/directory/departments/import-commit',
    form,
    { timeout: 120000 },
  );
  return data;
}

/* ---------------------------------------------------------------------------
 * 邀请链接记录与成员（backend: invite_history.py / invite_members.py，prefix /directory）
 * ------------------------------------------------------------------------- */

export type InviteHistoryStatus = 'active' | 'expired' | 'revoked' | 'used';

export interface InviteHistoryItem {
  id: string;
  token: string;
  inviteUrl: string;
  status: InviteHistoryStatus;
  createdAt: string;
  expiresAt: string;
  acceptedCount: number;
  defaultDepartmentId: string | null;
  primaryRoleId: string | null;
  roleIds: string[];
}

export interface InviteHistoryPage {
  items: InviteHistoryItem[];
  total: number;
}

export interface InviteMemberItem {
  userId: string;
  name: string;
  loginName: string;
  email: string;
  status: string;
  joinedAt: string;
}

export interface InviteMemberPage {
  items: InviteMemberItem[];
  total: number;
  unattributedCount: number;
}

/** GET /directory/invites?page&pageSize&departmentId&statusFilter */
export async function fetchOrgInviteHistory(
  page = 1,
  pageSize = 20,
  departmentId?: string,
  statusFilter?: string,
) {
  const { data } = await apiClient.get<InviteHistoryPage>('/api/v1/directory/invites', {
    params: { page, pageSize, departmentId, statusFilter },
  });
  return data;
}

/** POST /directory/invites/{invite_id}/revoke */
export async function revokeOrgInvite(inviteId: string) {
  const { data } = await apiClient.post<{ success: boolean }>(
    `/api/v1/directory/invites/${inviteId}/revoke`,
  );
  return data;
}

/** GET /directory/invites/{invite_id}/members?page&pageSize */
export async function fetchInviteMembers(inviteId: string, page = 1, pageSize = 25) {
  const { data } = await apiClient.get<InviteMemberPage>(
    `/api/v1/directory/invites/${inviteId}/members`,
    { params: { page, pageSize } },
  );
  return data;
}

export async function fetchMemberPage(params: {
  page: number; pageSize: number; keyword: string; departmentId?: string; statusFilter?: string; sourceFilter?: string;
}) {
  const { data } = await apiClient.get<{ items: DirectoryUserItem[]; total: number }>('/api/directory/users', { params });
  return data;
}
