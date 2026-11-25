import { apiClient } from './client';

export type ToolType = 'http' | 'mcp';
export type ToolStatus = 'active' | 'disabled';
export type TestStatus = 'untested' | 'passed' | 'failed';

export interface ExternalToolItem {
  id: string;
  tenantId: string;
  name: string;
  type: ToolType;
  description: string;
  usageHint: string;
  tags: string[];
  status: ToolStatus;
  config: Record<string, any>;
  lastTestStatus: TestStatus;
  lastTestAt: string;
  lastTestMessage: string;
  discoveredTools: Array<{ name: string; description: string; inputSchema?: Record<string, any>; outputSchema?: Record<string, any> }>;
  createdAt: string;
  updatedAt: string;
}

export interface ToolPayload {
  name: string;
  type: ToolType;
  description: string;
  usageHint: string;
  tags: string[];
  status: ToolStatus;
  config: Record<string, any>;
}

export async function fetchTools(): Promise<ExternalToolItem[]> {
  const { data } = await apiClient.get<ExternalToolItem[]>('/api/v1/tools');
  return data;
}

export async function fetchTool(id: string): Promise<ExternalToolItem> {
  const { data } = await apiClient.get<ExternalToolItem>(`/api/v1/tools/${id}`);
  return data;
}

export async function createTool(payload: ToolPayload): Promise<ExternalToolItem> {
  const { data } = await apiClient.post<ExternalToolItem>('/api/v1/tools', payload);
  return data;
}

export async function updateTool(id: string, payload: ToolPayload): Promise<ExternalToolItem> {
  const { data } = await apiClient.put<ExternalToolItem>(`/api/v1/tools/${id}`, payload);
  return data;
}

export async function patchTool(id: string, payload: Partial<ToolPayload>): Promise<ExternalToolItem> {
  const { data } = await apiClient.patch<ExternalToolItem>(`/api/v1/tools/${id}`, payload);
  return data;
}

export async function deleteTool(id: string): Promise<{ id: string }> {
  const { data } = await apiClient.delete<{ id: string }>(`/api/v1/tools/${id}`);
  return data;
}

function toolTestTimeoutMs(payload?: ToolPayload): number {
  const timeoutSeconds = Number(payload?.config?.timeoutSeconds || 15);
  const safeTimeoutSeconds = Number.isFinite(timeoutSeconds) && timeoutSeconds > 0 ? timeoutSeconds : 15;
  return Math.max(10000, Math.ceil((safeTimeoutSeconds + 10) * 1000));
}

export async function testTool(
  id: string,
  input: Record<string, any>,
  timeoutSeconds?: number,
  approval?: { token: string; actionId: string },
): Promise<Record<string, any>> {
  const timeout = Number(timeoutSeconds || 15);
  // 001 FR-2 resume：携带已批准的一次性票据重入，admin-api _enforce_gate 会消费它。
  const payload: Record<string, any> = { input };
  if (approval?.token) {
    payload.approvalToken = approval.token;
    payload.approvalActionId = approval.actionId;
  }
  const { data } = await apiClient.post<Record<string, any>>(
    `/api/v1/tools/${id}/test`,
    payload,
    { timeout: Math.max(10000, Math.ceil(((Number.isFinite(timeout) && timeout > 0 ? timeout : 15) + 10) * 1000)) },
  );
  return data;
}

export async function testDraftTool(payload: ToolPayload, input: Record<string, any>): Promise<Record<string, any>> {
  const { data } = await apiClient.post<Record<string, any>>('/api/v1/tools/test-draft', { tool: payload, input }, { timeout: toolTestTimeoutMs(payload) });
  return data;
}

export async function discoverMcpTools(id: string): Promise<{ success: boolean; message: string; tools: ExternalToolItem['discoveredTools'] }> {
  const { data } = await apiClient.post<{ success: boolean; message: string; tools: ExternalToolItem['discoveredTools'] }>(`/api/v1/tools/${id}/discover`);
  return data;
}

export async function generateToolDescription(payload: {
  name: string;
  type: ToolType;
  existingDescription?: string;
}): Promise<{ description: string }> {
  const { data } = await apiClient.post<{ description: string }>('/api/v1/tools/generate-description', payload);
  return data;
}
