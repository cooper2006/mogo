/**
 * 离线包环境准备记录的「下载来源」枚举 → 展示文案。
 *
 * 后端契约（`services/sandbox-manager/app/dependency_sources.py` 的
 * `DependencySource.name`，外加 `offline_collections.record_plugin` 的固定值）：
 * - `global`  公网默认源（pypi.org / registry.npmjs.org）
 * - `cn`      国内镜像（阿里云 / npmmirror）
 * - `custom`  部署时通过 PIP_INDEX_URL / NPM_REGISTRY / APT_MIRROR 覆盖的自定义源
 * - `plugin`  插件安装包（非依赖收集）
 *
 * 兜底：半开放字段，未知值原样回显（不吞掉信息）。
 */
import { t } from '@/composables/i18n';

const SOURCE_KEYS: Record<string, string> = {
  global: '全局源',
  cn: '国内镜像',
  custom: '自定义源',
  plugin: '插件包',
};

/** 下载来源 → 文案。 */
export function offlineSourceLabel(value?: string | null): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '—';
  const key = SOURCE_KEYS[raw];
  return key ? t(key) : raw;
}
