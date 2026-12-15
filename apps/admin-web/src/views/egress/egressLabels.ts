/**
 * 038 出站审计日志：表格「租户」「工具/能力」「判定结果」「原因」四列的展示映射表。
 *
 * `details.capability` 是运行时技术标识，直接渲染对用户不可读：
 *   - `tool.askai_{http|mcp}_{名称}_{sha256 前 10 位}`
 *     由 chat-api `dsh_runtime/profile/tools.py::_name()` 生成，名称来自
 *     管理员在工具中心配置的工具名（http）或 MCP 子工具原生名（mcp），
 *     末尾 10 位是 `sha256(kind:tool_id:label)` 摘要，仅用于保证唯一。
 *   - `browser.{operation}` 由 chat-api `enterprise_capabilities/browser/service.py`
 *     写入，取值与 action_contracts 的 `capability_id` 一致。
 *   - `tool.{name}` 是能力层工具（`enterprise_capabilities/tools/service.py`）。
 *
 * 本表把上述标识转成「类型 · 名称」：类型走译文，名称是业务数据（管理员起的
 * 工具名 / MCP 子工具名），保持原样不翻译，只剥掉摘要后缀。
 *
 * 兜底策略：无法识别的标识原样回显，不吞信息（与记忆页 `source_type` 一致）；
 * 只有字段为空时才显示「未记录」或「—」。
 */
import { t } from '@/composables/i18n';
import type { MgStatusTone } from '@/composables/mgStatus';
import { PLATFORM_TENANT_ID, type AdminProfile } from '@/stores/auth';

export interface EgressLabel {
  /** 展示文案（已按当前 locale 解析）。 */
  label: string;
  /** 语义色档，供 renderMgStatus 使用。 */
  tone: MgStatusTone;
}

/** 浏览器动作枚举 → 文案（取值对齐 action_contracts 的 name_zh / name_en）。 */
const BROWSER_OPERATION_LABELS: Record<string, string> = {
  read: '读数据',
  navigate: '切换页面',
  submit: '创建/提交',
  modify: '修改',
  delete: '删除',
  file_transfer: '上传/下载',
  publish: '对外发送/发布',
};

/** 能力类型 → 文案 + 色档。 */
const CAPABILITY_KINDS: Record<string, { key: string; tone: MgStatusTone }> = {
  http: { key: 'HTTP 工具', tone: 'info' },
  mcp: { key: 'MCP 工具', tone: 'success' },
  browser: { key: '浏览器', tone: 'warning' },
  tool: { key: '工具', tone: 'neutral' },
};

/** `_name()` 生成的名称尾部摘要：10 位小写十六进制。 */
const DIGEST_SUFFIX = /^(.*)_([0-9a-f]{10})$/;

/** 剥掉 `_name()` 追加的摘要后缀，还原人类可读的工具名。 */
function stripDigest(raw: string): string {
  const matched = DIGEST_SUFFIX.exec(raw);
  return matched && matched[1] ? matched[1] : raw;
}

function join(kindKey: string, name: string): string {
  return name ? `${t(kindKey)} · ${name}` : t(kindKey);
}

/**
 * 工具/能力标识 → 展示文案 + 色档。
 *
 * 识别顺序：`browser.*` → `tool.askai_http_*` / `tool.askai_mcp_*` → `tool.*`，
 * 其余原样回显。
 */
export function egressCapabilityLabel(capability?: string | null): EgressLabel {
  const raw = String(capability ?? '').trim();
  if (!raw) return { label: t('未记录'), tone: 'neutral' };

  if (raw.startsWith('browser.')) {
    const operation = raw.slice('browser.'.length);
    const nameKey = BROWSER_OPERATION_LABELS[operation];
    const kind = CAPABILITY_KINDS.browser;
    return { label: join(kind.key, nameKey ? t(nameKey) : operation), tone: kind.tone };
  }

  if (raw.startsWith('tool.')) {
    const rest = raw.slice('tool.'.length);
    for (const kind of ['http', 'mcp'] as const) {
      const prefix = `askai_${kind}_`;
      if (!rest.startsWith(prefix)) continue;
      const spec = CAPABILITY_KINDS[kind];
      return { label: join(spec.key, stripDigest(rest.slice(prefix.length))), tone: spec.tone };
    }
    const spec = CAPABILITY_KINDS.tool;
    return { label: join(spec.key, stripDigest(rest)), tone: spec.tone };
  }

  return { label: raw, tone: 'neutral' };
}

/**
 * 租户列显示租户名称而非内部 tenant_id。
 *
 * 出站日志由后端按当前管理员 tenant_id 过滤（admin-api `routes/egress.py`
 * `list_egress_logs`），故行内 tenant_id 与登录态一致时直接用 `profile.orgName`；
 * 平台保留租户回退文案；其余情况回退原值，避免误标成当前租户名。
 */
export function egressTenantLabel(tenantId: string | null | undefined, profile: AdminProfile | null): string {
  const id = String(tenantId || '').trim();
  if (!id) return '-';
  if (id === PLATFORM_TENANT_ID) return t('平台');
  if (profile?.tenantId && profile.tenantId === id && profile.orgName) return profile.orgName;
  return id;
}

/**
 * 判定结果枚举 → 文案 + 色档。
 *
 * 取值来自 chat-api `enterprise_capabilities/tools/egress_guard.py`
 * `EGRESS_ALLOWED_EVENT` / `EGRESS_DENIED_EVENT` / `EGRESS_MISSING_TARGET_EVENT`。
 * 此前页面把 `event` 直接渲染成 `allowed` / `denied` 英文裸值，未做本地化。
 */
const DECISION_SPECS: Record<string, { key: string; tone: MgStatusTone }> = {
  'egress.allowed': { key: '放行', tone: 'success' },
  'egress.denied': { key: '拒绝', tone: 'danger' },
  'egress.target_url_missing': { key: '目标缺失', tone: 'warning' },
};

/**
 * 判定原因枚举 → 文案。
 *
 * 取值来自 `egress_guard.py` 的 `EgressDecision(reason=...)` 各分支；
 * `egress-check-error: {异常类名}` 与 `str(error)` 是动态值，按前缀识别。
 */
const REASON_KEYS: Record<string, string> = {
  'allowlist-match': '白名单命中',
  'no-allowlist-match': '白名单未命中',
  'ip-literal-not-allowed (SSRF guard)': 'IP 直连被拒（SSRF 防护）',
  'remote_sandbox-not-implemented (038)': '远端沙箱未实现',
  'empty-url': '空 URL',
  'no-outbound-url': '无出站地址',
  'egress-check-timeout': '出站检查超时',
  target_url_missing: '目标 URL 缺失',
};

/**
 * 判定结果标识 → 展示文案 + 色档。
 *
 * 审计页兜底取「不吞信息」：未知事件原样回显而非「未知判定」。
 */
export function egressDecisionLabel(event?: string | null): EgressLabel {
  const raw = String(event ?? '').trim();
  if (!raw) return { label: '—', tone: 'neutral' };
  const spec = DECISION_SPECS[raw];
  return spec ? { label: t(spec.key), tone: spec.tone } : { label: raw, tone: 'neutral' };
}

/**
 * 判定原因标识 → 展示文案。
 *
 * 动态值（`egress-check-error: XxxError`）按前缀归一；其余未知值原样回显。
 */
export function egressReasonLabel(reason?: string | null): string {
  const raw = String(reason ?? '').trim();
  if (!raw) return '—';
  if (raw.startsWith('egress-check-error:')) return t('出站检查异常');
  const key = REASON_KEYS[raw];
  return key ? t(key) : raw;
}
