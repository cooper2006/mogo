"""管理端 /health 的 profile 字段：让顶栏环境标签取到真实部署档位。

回归背景：前端曾按 ``import.meta.env.PROD`` 推断环境，本地 test 栈同样是
production 构建，于是「测试环境」被显示成「生产环境」。
"""

from __future__ import annotations

import pytest

from app.observability import health


def test_profile_prefers_mogo_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOGO_PROFILE", "test")
    monkeypatch.setattr(health.settings, "app_env", "production")

    assert health.resolve_runtime_profile() == "test"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("dev", "dev"),
        ("development", "dev"),
        ("test", "test"),
        ("staging", "test"),
        ("prod", "prod"),
        ("Production", "prod"),
    ],
)
def test_profile_normalizes_aliases(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: str
) -> None:
    monkeypatch.setenv("MOGO_PROFILE", raw)

    assert health.resolve_runtime_profile() == expected


def test_profile_falls_back_to_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOGO_PROFILE", raising=False)
    monkeypatch.setattr(health.settings, "app_env", "development")

    assert health.resolve_runtime_profile() == "dev"


def test_profile_defaults_to_prod_when_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOGO_PROFILE", "weird-tier")
    monkeypatch.setattr(health.settings, "app_env", "")

    # 生产是安全侧默认：未配置的实例宁可显示成生产环境，也不要伪装成开发环境。
    assert health.resolve_runtime_profile() == "prod"
