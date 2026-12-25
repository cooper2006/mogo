from __future__ import annotations

from app.connectors.sync_engine import redact_secrets


def test_redact_secrets_covers_dingtalk_and_wecom_query_credentials():
    dingtalk = (
        "Server error '500 Internal Server Error' for url "
        "'https://oapi.dingtalk.com/gettoken?appkey=app-id&appsecret=ding-secret'"
    )
    wecom = "Client error for url 'https://qyapi.weixin.qq.com/cgi-bin/gettoken?corpid=c1&corpsecret=wecom-secret'"
    for raw, secret in ((dingtalk, 'ding-secret'), (wecom, 'wecom-secret')):
        redacted = redact_secrets(raw)
        assert secret not in redacted
        assert '***' in redacted
    assert 'appkey=app-id' in redact_secrets(dingtalk)
    assert 'corpid=c1' in redact_secrets(wecom)


def test_redact_secrets_keeps_non_secret_urls_unchanged():
    url = "https://open.feishu.cn/open-apis/contact/v3/departments/0/children?page_size=50&department_id_type=open_department_id"
    assert redact_secrets(url) == url


def test_redact_secrets_handles_all_known_secret_parameters():
    params = [
        ('access_token', 'aa1'),
        ('token', 'bb2'),
        ('app_secret', 'cc3'),
        ('appsecret', 'dd4'),
        ('client_secret', 'ee5'),
        ('corpsecret', 'ff6'),
        ('secret', 'gg7'),
        ('password', 'hh8'),
        ('encrypt_key', 'ii9'),
        ('verification_token', 'jj10'),
    ]
    message = 'https://example.test/cb?' + '&'.join(f'{k}={v}' for k, v in params) + '&keep=ok'
    redacted = redact_secrets(message)
    for _, secret in params:
        assert secret not in redacted
    assert redacted.endswith('&keep=ok')
    assert redacted.count('***') == 10
