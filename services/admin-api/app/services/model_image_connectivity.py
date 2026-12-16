from __future__ import annotations

import asyncio
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

try:
    import certifi
except Exception:  # pragma: no cover - optional dependency
    certifi = None

from app.security.service_token import service_token_headers
from app.core.config import settings
from app.core.http_limits import read_bounded
from app.services.outbound_url import open_no_redirect_url


async def run_saved_image_model_test(
    instance_id: str,
    tenant_id: str,
    *,
    prompt: str,
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _request_image_test,
        instance_id,
        tenant_id,
        prompt,
    )


def _request_image_test(instance_id: str, tenant_id: str, prompt: str) -> dict[str, Any]:
    base_url = str(settings.backend_base_url or "http://127.0.0.1:8000").rstrip("/")
    path_id = urllib.parse.quote(instance_id, safe="")
    request = urllib.request.Request(
        # 025 T045：chat-api 路由主版本已迁到 /api/v1/...，旧 /api/models/... 会被
        # LegacyApiRedirectMiddleware 以 308 重定向；urllib 默认不跟随 308，故直接命中新路径。
        f"{base_url}/api/v1/models/{path_id}/test-image",
        data=json.dumps(
            {
                "tenant_id": tenant_id,
                "prompt": prompt or "生成一张简洁的科技感演示文稿封面，不要文字。",
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            **service_token_headers(settings.backend_service_token),
        },
        method="POST",
    )
    try:
        with open_no_redirect_url(request, timeout=900, context=_build_ssl_context()) as response:
            payload = json.loads(read_bounded(response).decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = read_bounded(exc).decode("utf-8", errors="replace")
        raise RuntimeError(f"图片模型运行时返回 HTTP {exc.code}: {detail[:800]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接图片模型运行时: {exc.reason}") from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError("图片模型运行时返回了无效响应")
    return data


def _build_ssl_context() -> ssl.SSLContext:
    if settings.model_test_insecure_skip_verify:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context
    if settings.model_test_ca_bundle.strip():
        return ssl.create_default_context(cafile=settings.model_test_ca_bundle.strip())
    if certifi is not None:
        try:
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass
    return ssl.create_default_context()


__all__ = ["run_saved_image_model_test"]
