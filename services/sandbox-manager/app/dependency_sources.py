"""Select package registries for isolated Skill dependency builds."""

from __future__ import annotations

import os
from dataclasses import dataclass
from app.sandbox_env import sandbox_env


@dataclass(frozen=True)
class DependencySource:
    name: str
    pip_index: str
    npm_registry: str
    apt_mirror: str

    def environment(self) -> list[str]:
        values = [f"MOGO_DEPENDENCY_SOURCE={self.name}"]
        if self.pip_index:
            values.append(f"PIP_INDEX_URL={self.pip_index}")
        if self.npm_registry:
            values.append(f"npm_config_registry={self.npm_registry}")
        if self.apt_mirror:
            values.append(f"MOGO_APT_MIRROR={self.apt_mirror}")
        return values


GLOBAL = DependencySource("global", "https://pypi.org/simple", "https://registry.npmjs.org", "")
CHINA = DependencySource("cn", "https://mirrors.aliyun.com/pypi/simple", "https://registry.npmmirror.com", "https://mirrors.aliyun.com")


def source_attempts() -> list[DependencySource]:
    preferred = sandbox_env("DEPENDENCY_MIRROR", "global").strip().lower()
    ordered = [CHINA, GLOBAL] if preferred == "cn" else [GLOBAL, CHINA]
    custom_pip = sandbox_env("PIP_INDEX_URL", "").strip()
    custom_npm = sandbox_env("NPM_REGISTRY", "").strip()
    custom_apt = sandbox_env("APT_MIRROR", "").strip()
    if any((custom_pip, custom_npm, custom_apt)):
        first = ordered[0]
        ordered[0] = DependencySource(
            "custom", custom_pip or first.pip_index,
            custom_npm or first.npm_registry, custom_apt or first.apt_mirror,
        )
    return ordered if ordered[0] != ordered[1] else ordered[:1]


def build_attempts() -> list[DependencySource]:
    """Try the alternate registry before repeating transient failures."""
    sources = source_attempts()
    try:
        extra = int(sandbox_env("SKILL_DEPENDENCY_RETRIES", "1"))
    except ValueError:
        extra = 1
    extra = max(0, min(extra, 2))
    return sources + [sources[index % len(sources)] for index in range(extra)]


def retryable_failure(detail: str) -> bool:
    text = detail.lower()
    return any(fragment in text for fragment in (
        "timeoutexpired", "timed out", "readtimeout", "connecttimeout",
        "connection refused", "connection reset", "temporary failure in name resolution",
        "name or service not known", "could not resolve", "network is unreachable",
        "eai_again", "econnreset", "econnrefused", "enotfound", "etimedout",
        "502 bad gateway", "503 service unavailable", "504 gateway timeout",
        # TLS 校验失败按链路/注册源问题处理：换镜像源重试（如 npmjs 证书链
        # 在本地网络不可验证时回退 npmmirror），而不是直接判死整个准备。
        "unable_to_verify_leaf_signature", "unable to verify the first certificate",
        "self_signed_cert", "self-signed certificate",
        "certificate_verify_failed", "certificate verify failed",
        "cert_has_expired", "certificate has expired",
        "err_tls_cert_altname_invalid",
    ))
