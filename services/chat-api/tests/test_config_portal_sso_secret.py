import pytest

from app.core.config import Settings


def test_dev_allows_portal_secret_fallback():
    settings = Settings(
        APP_ENV="development",
        END_USER_AUTH_SECRET="end-user-secret-for-test",
        ASKAI_ADMIN_JWT_SECRET="admin-secret-for-test",
        PORTAL_SSO_SECRET="",
    )
    assert settings.PORTAL_SSO_SECRET == "end-user-secret-for-test"


def test_production_requires_distinct_portal_secret():
    # 空 PORTAL_SSO_SECRET 在字段校验器里回退到 END_USER_AUTH_SECRET；
    # get_settings() 在 secret-file 回退后调用 enforce_* 做最终隔离校验。
    settings = Settings(
        APP_ENV="production",
        END_USER_AUTH_SECRET="end-user-secret-for-test",
        ASKAI_ADMIN_JWT_SECRET="admin-secret-for-test",
        PORTAL_SSO_SECRET="",
    )
    with pytest.raises(ValueError, match="must not equal END_USER_AUTH_SECRET"):
        settings.enforce_production_portal_sso_secret()

    with pytest.raises(ValueError, match="must not equal END_USER_AUTH_SECRET"):
        Settings(
            APP_ENV="production",
            END_USER_AUTH_SECRET="shared-secret-for-test",
            ASKAI_ADMIN_JWT_SECRET="admin-secret-for-test",
            PORTAL_SSO_SECRET="shared-secret-for-test",
        ).enforce_production_portal_sso_secret()


    settings = Settings(
        APP_ENV="production",
        END_USER_AUTH_SECRET="end-user-secret-for-test",
        ASKAI_ADMIN_JWT_SECRET="admin-secret-for-test",
        PORTAL_SSO_SECRET="portal-secret-for-test",
    )
    assert settings.PORTAL_SSO_SECRET == "portal-secret-for-test"

def test_get_settings_falls_back_from_secret_file_before_production_guard(monkeypatch):
    """生产密钥来自 secret file 时，不能因 env 为空而误判为复用。"""
    import app.core.config as config

    config.get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    for key in (
        "END_USER_AUTH_SECRET",
        "ASKAI_ADMIN_JWT_SECRET",
        "PORTAL_SSO_SECRET",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(
        config,
        "_read_secret_file",
        lambda: {
            "END_USER_AUTH_SECRET": "end-user-from-file",
            "ASKAI_ADMIN_JWT_SECRET": "admin-from-file",
            "PORTAL_SSO_SECRET": "portal-from-file",
        },
    )
    try:
        settings = config.get_settings()
        assert settings.END_USER_AUTH_SECRET == "end-user-from-file"
        assert settings.ASKAI_ADMIN_JWT_SECRET == "admin-from-file"
        assert settings.PORTAL_SSO_SECRET == "portal-from-file"
    finally:
        config.get_settings.cache_clear()
