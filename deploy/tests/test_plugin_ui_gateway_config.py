"""Plugin UI（DSH 原生轨迹 iframe）网关配置的静态回归守卫。

user-web 会话页把官方 DSH 轨迹嵌在 iframe 里，chat-api 要求 plugin-ui 的公开
origin 与主站不同，因此正式部署由 gateway 的独立 3100 监听器反代到
`/plugin-ui/`。这些检查确保四件事不漂移：

1. HTTP 与 TLS 侧配置都提供 3100 监听器；
2. 该监听器不带 `X-Frame-Options`（否则跨 origin iframe 被浏览器拦截）；
3. CSP 与开发脚本 `scripts/dev/plugin-ui-gateway.mjs` 保持一致；
4. Compose 暴露 3100 端口并向 chat-api 注入 plugin-ui 环境变量。
"""

from __future__ import annotations

import re
import base64
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HTTP_CONFIG = "deploy/docker/nginx.conf"
TLS_CONFIGS = [
    "deploy/nginx/nginx.conf",
    "deploy/docker/nginx-https.conf",
]


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _server_block(text: str, listen: str) -> str:
    """Return the server block whose listen directive matches listen."""
    for match in re.finditer(r"^server\s*\{", text, re.M):
        depth = 0
        start = match.start()
        for index in range(match.end() - 1, len(text)):
            char = text[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    block = text[start:index + 1]
                    if re.search(r"^\s*listen\s+" + re.escape(listen) + r"\s*;\s*$", block, re.M):
                        return block
                    break
    raise AssertionError(f"no server block with listen {listen}")


def _dev_csp() -> str:
    match = re.search(
        r'^const csp = "([^"]+)"', _read("scripts/dev/plugin-ui-gateway.mjs"), re.M
    )
    assert match, "scripts/dev/plugin-ui-gateway.mjs no longer defines const csp"
    return match.group(1)


def _nginx_csp(block: str, rel: str) -> str:
    match = re.search(r'add_header\s+Content-Security-Policy\s+"([^"]+)"\s+always;', block)
    assert match, f"{rel}: plugin-ui server block is missing Content-Security-Policy"
    return match.group(1)


def test_http_config_has_plugin_ui_listener() -> None:
    block = _server_block(_read(HTTP_CONFIG), "3100")
    assert "rewrite ^ /plugin-ui$uri break;" in block
    assert "proxy_pass http://$chat_api_up;" in block
    assert "proxy_set_header Host $http_host;" in block
    assert "proxy_set_header X-Forwarded-Host $http_host;" in block
    assert "proxy_set_header X-Forwarded-Proto $scheme;" in block
    assert "proxy_set_header Upgrade $http_upgrade;" in block
    assert "proxy_set_header Connection $connection_upgrade;" in block
    assert "proxy_buffering off;" in block
    assert "X-Frame-Options" not in block, (
        "plugin-ui server 不能发送 X-Frame-Options，否则 user-web 无法嵌入 iframe"
    )


@pytest.mark.parametrize("rel", TLS_CONFIGS)
def test_tls_configs_have_plugin_ui_listener(rel: str) -> None:
    block = _server_block(_read(rel), "3100 ssl")
    assert "http2 on;" in block
    assert "ssl_certificate     /etc/nginx/certs/fullchain.pem;" in block
    assert "ssl_certificate_key /etc/nginx/certs/privkey.pem;" in block
    assert "rewrite ^ /plugin-ui$uri break;" in block
    assert "proxy_pass http://$chat_api_up;" in block
    assert "X-Frame-Options" not in block, (
        f"{rel}: plugin-ui server 不能发送 X-Frame-Options，否则 user-web 无法嵌入 iframe"
    )


@pytest.mark.parametrize("rel", [HTTP_CONFIG, *TLS_CONFIGS])
def test_plugin_ui_csp_matches_dev_gateway(rel: str) -> None:
    listen = "3100" if rel == HTTP_CONFIG else "3100 ssl"
    block = _server_block(_read(rel), listen)
    assert _nginx_csp(block, rel) == _dev_csp()


def test_compose_and_example_wire_plugin_ui_origin() -> None:
    compose = _read("docker-compose.yml")
    assert '- "${MOGO_PLUGIN_UI_PORT:-3100}:3100"' in compose
    assert "MOGO_PLUGIN_UI_PORT: ${MOGO_PLUGIN_UI_PORT:-3100}" in compose
    assert "MOGO_PLUGIN_UI_PUBLIC_ORIGIN: ${MOGO_PLUGIN_UI_PUBLIC_ORIGIN:-}" in compose
    example = _read(".env.example")
    assert "MOGO_PLUGIN_UI_PUBLIC_ORIGIN=https://your-domain:3100" in example
    assert "EXPOSE 3100" in _read("deploy/docker/gateway.Dockerfile")


@pytest.mark.parametrize(
    "rel",
    [
        "deploy/production/docker-compose.portainer.yml.tpl",
        "deploy/production/docker-compose.portainer-external-panweidb.yml.tpl",
    ],
)
def test_portainer_templates_expose_plugin_ui_gateway(rel: str) -> None:
    template = _read(rel)
    match = re.search(r'MOGO_GATEWAY_NGINX_CONF_B64: "([^"]+)"', template)
    assert match, f"{rel}: missing MOGO_GATEWAY_NGINX_CONF_B64"
    nginx_config = base64.b64decode(match.group(1)).decode("utf-8")
    block = _server_block(nginx_config, "3100")
    assert "rewrite ^ /plugin-ui$uri break;" in block
    assert "proxy_pass http://$chat_api_up;" in block
    assert "proxy_set_header X-Forwarded-Proto $scheme;" in block
    assert "proxy_set_header Upgrade $http_upgrade;" in block
    assert "proxy_set_header Connection $connection_upgrade;" in block
    assert "proxy_buffering off;" in block
    assert "X-Frame-Options" not in block
    assert _nginx_csp(block, rel) == _dev_csp()
    assert '      - "3100:3100"' in template
    assert '      MOGO_PLUGIN_UI_PORT: "3100"' in template
