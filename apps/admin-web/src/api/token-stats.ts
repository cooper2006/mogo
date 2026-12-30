import { apiClient } from '@/api/client';

export interface TokenStatsSummary {
  totalCalls: number;
  totalTokens: number;
  promptTokens: number;
  completionTokens: number;
  avgTokens: number;
  lastCalledAt: string | null;
  last24hCalls: number;
  last24hTokens: number;
  activeUsers: number;
  activeDepartments: number;
  costsByCurrency: Record<'CNY' | 'USD', number>;
  pricedCallsByCurrency: Record<'CNY' | 'USD', number>;
  avgCostsByCurrency: Record<'CNY' | 'USD', number>;
  last24hCostsByCurrency: Record<'CNY' | 'USD', number>;
  unpricedCalls: number;
}

export interface TokenStatsItem {
  tools?: string[];
  callKind?: string;
  caption?: string;
  requestId: string;
  userRequestId?: string;
  tenantId: string;
  mainName: string;
  userName: string;
  departmentName: string;
  modelName: string;
  stage: string;
  category: 'conversation' | 'other';
  status: string;
  requestTitle: string;
  promptPreview: string;
  totalTokens: number;
  promptTokens: number;
  completionTokens: number;
  createdAt: string | null;
  durationMs: number;
  calls?: number;
  sessionId?: string;
}

export interface TokenStatsOption {
  label: string;
  value: string;
}

export interface TokenStatsFilterOptions {
  enterprises: TokenStatsOption[];
  departments: TokenStatsOption[];
  users: TokenStatsOption[];
  models: TokenStatsOption[];
  stages: TokenStatsOption[];
  statuses: TokenStatsOption[];
}

export type AuditAccess = Record<'statistics' | 'cost' | 'content' | 'execution' | 'calls' | 'preview' | 'download', boolean>;

export interface TokenStatsPage {
  permissions: AuditAccess;
  summary: TokenStatsSummary;
  items: TokenStatsItem[];
  offset: number;
  limit: number;
  total: number;
  hasMore: boolean;
  filterOptions: TokenStatsFilterOptions;
}

export interface TokenStatsQuery {
  callId?: string;
  q?: string;
  departmentId?: string;
  userId?: string;
  modelName?: string;
  stage?: string;
  category?: 'all' | 'conversation' | 'other';
  status?: string;
  offset?: number;
  limit?: number;
  groupBy?: string;
  sessionId?: string;
  userRequestId?: string;
}

const defaultSummary: TokenStatsSummary = {
  totalCalls: 0,
  totalTokens: 0,
  promptTokens: 0,
  completionTokens: 0,
  avgTokens: 0,
  lastCalledAt: null,
  last24hCalls: 0,
  last24hTokens: 0,
  activeUsers: 0,
  activeDepartments: 0,
  costsByCurrency: { CNY: 0, USD: 0 },
  pricedCallsByCurrency: { CNY: 0, USD: 0 },
  avgCostsByCurrency: { CNY: 0, USD: 0 },
  last24hCostsByCurrency: { CNY: 0, USD: 0 },
  unpricedCalls: 0,
};

const defaultOptions: TokenStatsFilterOptions = {
  enterprises: [],
  departments: [],
  users: [],
  models: [],
  stages: [],
  statuses: [],
};

/** 审计权限默认全部关闭，服务端未返回时按最小权限处理。 */
const defaultPermissions: AuditAccess = {
  statistics: false,
  cost: false,
  content: false,
  execution: false,
  calls: false,
  preview: false,
  download: false,
};

/** /api/v1/analytics/token-usage 的查询参数：空字符串表示不过滤该维度。 */
interface TokenStatsParams {
  callId: string;
  q: string;
  departmentId: string;
  userId: string;
  modelName: string;
  category: string;
  stage: string;
  status: string;
  offset: number;
  limit: number;
  groupBy: string;
  sessionId: string;
  userRequestId: string;
}

/** 服务端 token 用量响应：字段均可缺省，由本地补齐默认值。 */
interface TokenStatsResponsePayload {
  permissions?: Partial<AuditAccess>;
  summary?: Partial<TokenStatsSummary>;
  items?: TokenStatsItem[];
  offset?: number;
  limit?: number;
  total?: number;
  hasMore?: boolean;
  filterOptions?: Partial<TokenStatsFilterOptions>;
}

/** 组装 token 用量查询参数：缺省项回退为不过滤 / 默认分页与分组口径。 */
function buildTokenStatsParams(query: TokenStatsQuery): TokenStatsParams {
  return {
    callId: query.callId || '',
    q: query.q || '',
    departmentId: query.departmentId || '',
    userId: query.userId || '',
    modelName: query.modelName || '',
    category: query.category || 'all',
    stage: query.stage || '',
    status: query.status || '',
    offset: query.offset || 0,
    limit: query.limit || 20,
    groupBy: query.groupBy || 'user_request',
    sessionId: query.sessionId || '',
    userRequestId: query.userRequestId || '',
  };
}

/** 读取数值字段：空值回退为默认值。 */
function readNumber(value: unknown, fallback: number): number {
  return Number(value || fallback);
}

/** 归一化 token 用量响应：补齐默认汇总与筛选选项，并保证字段类型。 */
function normalizeTokenStatsResponse(data: TokenStatsResponsePayload, params: TokenStatsParams): TokenStatsPage {
  return {
    permissions: { ...defaultPermissions, ...(data?.permissions || {}) },
    summary: {
      ...defaultSummary,
      ...(data?.summary || {}),
    },
    items: Array.isArray(data?.items) ? data.items : [],
    offset: readNumber(data?.offset, readNumber(params.offset, 0)),
    limit: readNumber(data?.limit, readNumber(params.limit, 20)),
    total: readNumber(data?.total, 0),
    hasMore: Boolean(data?.hasMore),
    filterOptions: {
      ...defaultOptions,
      ...(data?.filterOptions || {}),
    },
  };
}

export async function fetchTokenStats(query: TokenStatsQuery = {}): Promise<TokenStatsPage> {
  const params = buildTokenStatsParams(query);
  const { data } = await apiClient.get('/api/v1/analytics/token-usage', { params, timeout: 30000 });
  return normalizeTokenStatsResponse(data, params);
}

export interface TokenStatsDetail {
  requestId: string;
  prompt: string;
  requestPayload: any;
  responsePayload: any;
}

export async function fetchTokenStatsDetail(requestId: string): Promise<TokenStatsDetail> {
  const { data } = await apiClient.get(`/api/v1/analytics/token-usage/${encodeURIComponent(requestId)}`);
  return data;
}

export interface ChatMessageItem {
  id: string;
  role: string;
  content: string;
  plan?: any;
  progress?: any[];
  documents?: any[];
  images?: any[];
  createdAt: string | null;
}

export interface SessionChatHistory {
  sessionId: string;
  title: string;
  messages: ChatMessageItem[];
}

export async function fetchSessionChatHistory(requestId: string, sessionId?: string, userRequestId?: string): Promise<SessionChatHistory> {
  const params = {
    sessionId: sessionId || '',
    userRequestId: userRequestId || '',
  };
  const { data } = await apiClient.get(`/api/v1/analytics/token-usage/${encodeURIComponent(requestId)}/chat-history`, { params });
  return data;
}

export interface RequestHistory {
  match: 'exact' | 'unlinked' | 'unavailable';
  messages: {
    id: string;
    role: string;
    content: string;
    attachments: { name: string; kind: string; size?: number }[];
    createdAt: string | null;
  }[];
}

export async function fetchRequestHistory(requestId: string): Promise<RequestHistory> {
  const { data } = await apiClient.get(`/api/v1/analytics/token-usage/${encodeURIComponent(requestId)}/chat-history`);
  return data;
}
