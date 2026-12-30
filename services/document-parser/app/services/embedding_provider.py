from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from app.common.http_limits import open_no_redirect_url, read_bounded, read_error_detail
from app.common.numeric_limits import bounded_int
from app.core.config import settings
from app.services.knowledge_usage import record_usage
from app.services.model_center_runtime import ModelCenterConfigError, resolve_model_instance


class EmbeddingProviderError(RuntimeError):
    pass


class EmbeddingTimeoutError(EmbeddingProviderError):
    """Raised when the embedding endpoint does not answer within the timeout."""


_DEFAULT_TIMEOUT_SECONDS = 30
# Budget of input characters carried by a single embedding request. Markdown
# chunks reach the parser's 1500-token chunk limit, so a 32-item batch could
# hold well over 50k characters and need far more time than the request timeout
# on CPU-only embedding servers. Bounding the batch by characters keeps each
# request inside the timeout window while still filling it as much as possible.
_DEFAULT_MAX_BATCH_CHARS = 8000
_MIN_MAX_BATCH_CHARS = 500
_MAX_MAX_BATCH_CHARS = 200000
_MIN_BATCH_SIZE = 1
_MAX_BATCH_SIZE = 512
_MIN_TIMEOUT_SECONDS = 1
_MAX_TIMEOUT_SECONDS = 120

_BATCH_LIMIT_PATTERNS = (
    re.compile(r"should not be larger than\s+(\d+)", re.IGNORECASE),
    re.compile(r"(?:maximum|max)\s+batch\s+size(?:\s+is|:)?\s+(\d+)", re.IGNORECASE),
)


def _batch_limit_from_error(error: Exception) -> int | None:
    message = str(error)
    for pattern in _BATCH_LIMIT_PATTERNS:
        match = pattern.search(message)
        if match:
            limit = int(match.group(1))
            return limit if limit > 0 else None
    return None


def _bounded_max_batch_chars(value: Any) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return _DEFAULT_MAX_BATCH_CHARS
    if parsed <= 0:
        return _DEFAULT_MAX_BATCH_CHARS
    return max(_MIN_MAX_BATCH_CHARS, min(parsed, _MAX_MAX_BATCH_CHARS))


def embed_texts(texts: list[str], config: dict[str, Any]) -> list[list[float]]:
    embedding_config = dict(config.get("embedding") or {})
    provider = str(embedding_config.get("provider") or "model_center")
    batch_size = bounded_int(embedding_config.get("batchSize"), 32, _MIN_BATCH_SIZE, _MAX_BATCH_SIZE)
    timeout = bounded_int(embedding_config.get("timeoutSeconds"), _DEFAULT_TIMEOUT_SECONDS, _MIN_TIMEOUT_SECONDS, _MAX_TIMEOUT_SECONDS)
    max_batch_chars = _bounded_max_batch_chars(embedding_config.get("maxBatchChars"))
    if provider == "model_center":
        try:
            runtime = resolve_model_instance(
                str(config.get("_tenantId") or ""),
                str(embedding_config.get("modelInstanceId") or ""),
                "embedding",
            )
        except ModelCenterConfigError as exc:
            raise EmbeddingProviderError(str(exc)) from exc
        return _model_center_embed_texts(
            texts,
            runtime=runtime,
            batch_size=batch_size,
            timeout=timeout,
            max_batch_chars=max_batch_chars,
            main_id=str(config.get("_tenantId") or config.get("_mainId") or ""),
            model_id=str(embedding_config.get("modelInstanceId") or ""),
        )
    if provider != "default_azure":
        raise EmbeddingProviderError(f"不支持的 embedding provider: {provider}")
    return _azure_embed_texts(
        texts,
        batch_size=batch_size,
        timeout=timeout,
        max_batch_chars=max_batch_chars,
        main_id=str(config.get("_tenantId") or config.get("_mainId") or ""),
    )


def embed_query(query: str, config: dict[str, Any]) -> list[float]:
    embeddings = embed_texts([query], config)
    if not embeddings:
        raise EmbeddingProviderError("embedding service returned empty result")
    return embeddings[0]


def _next_batch(texts: list[str], start: int, batch: int, max_batch_chars: int) -> list[str]:
    """Take at most ``batch`` texts without exceeding the character budget.

    A single text longer than the budget is still sent on its own, otherwise a
    very long chunk would block the loop forever.
    """
    current: list[str] = []
    chars = 0
    for text in texts[start : start + batch]:
        if current and chars + len(text) > max_batch_chars:
            break
        current.append(text)
        chars += len(text)
    return current


def _post_embedding_batches(
    texts: list[str],
    *,
    batch_size: int,
    timeout: int,
    max_batch_chars: int,
    build_request: Callable[[list[str]], urllib.request.Request],
    parse_response: Callable[[dict[str, Any], float], list[list[float]]],
) -> list[list[float]]:
    results: list[list[float]] = []
    batch = max(1, min(batch_size, 256))
    start = 0
    while start < len(texts):
        current = _next_batch(texts, start, batch, max_batch_chars)
        try:
            started = time.time()
            body = _open_json_with_retry(build_request(current), timeout=timeout)
        except EmbeddingTimeoutError as exc:
            # The endpoint is reachable but needs more time than one request is
            # allowed to take. Re-sending the same oversized batch would just
            # burn another timeout window, so halve it and continue.
            if len(current) <= 1:
                raise EmbeddingProviderError(
                    f"{exc}（单条分段仍然超时，请缩短分段长度或调大知识库 embedding 的 timeoutSeconds）"
                ) from exc
            batch = max(1, len(current) // 2)
            continue
        except EmbeddingProviderError as exc:
            # OpenAI-compatible providers do not expose a standard batch-limit
            # capability. If one reports its limit, honor it and retry the same
            # slice instead of making deployments hard-code provider specifics.
            reported_limit = _batch_limit_from_error(exc)
            if reported_limit is None or reported_limit >= len(current):
                raise
            batch = min(batch, reported_limit)
            continue
        results.extend(parse_response(body, started))
        start += len(current)
    return results


def _azure_embed_texts(
    texts: list[str],
    *,
    batch_size: int,
    timeout: int,
    max_batch_chars: int | None = None,
    main_id: str = "",
) -> list[list[float]]:
    endpoint = settings.azure_embedding_endpoint.rstrip("/")
    deployment = settings.azure_embedding_deployment_name.strip()
    api_key = settings.azure_embedding_api_key.strip()
    api_version = settings.azure_embedding_api_version.strip() or "2025-04-01-preview"
    if not endpoint or not deployment or not api_key:
        raise EmbeddingProviderError("Azure embedding 配置不完整，请设置 endpoint、deployment 和 API Key")

    def build_request(current: list[str]) -> urllib.request.Request:
        payload = json.dumps({"input": current}, ensure_ascii=False).encode("utf-8")
        return urllib.request.Request(
            f"{endpoint}/openai/deployments/{deployment}/embeddings?api-version={api_version}",
            data=payload,
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

    def parse_response(body: dict[str, Any], started: float) -> list[list[float]]:
        data = body.get("data")
        if not isinstance(data, list):
            raise EmbeddingProviderError("Azure embedding 返回格式不正确")
        vectors: list[list[float]] = []
        for item in sorted(data, key=lambda value: int(value.get("index") or 0)):
            embedding = item.get("embedding")
            if not isinstance(embedding, list):
                raise EmbeddingProviderError("Azure embedding 缺少 embedding 字段")
            vectors.append([float(value) for value in embedding])
        record_usage(main_id, "knowledge_embedding", "", deployment, started, body)
        return vectors

    return _post_embedding_batches(
        texts,
        batch_size=batch_size,
        timeout=timeout,
        max_batch_chars=_bounded_max_batch_chars(max_batch_chars),
        build_request=build_request,
        parse_response=parse_response,
    )


def _model_center_embed_texts(
    texts: list[str],
    *,
    runtime: dict[str, str],
    batch_size: int,
    timeout: int,
    max_batch_chars: int | None = None,
    main_id: str = "",
    model_id: str = "",
) -> list[list[float]]:
    base_url = runtime["baseUrl"]
    model_name = runtime["modelName"]
    api_key = runtime["apiKey"]
    if not base_url or not model_name:
        raise EmbeddingProviderError("模型中心 embedding 的 Base URL 或模型 ID 为空")
    is_azure = runtime["providerType"] == "azure_openai"
    if is_azure:
        api_version = runtime["apiVersion"] or "2025-04-01-preview"
        url = f"{base_url}/openai/deployments/{model_name}/embeddings?api-version={api_version}"
        headers = {"api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"}
    else:
        url = base_url if base_url.endswith("/embeddings") else f"{base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def build_request(current: list[str]) -> urllib.request.Request:
        payload: dict[str, Any] = {"input": current}
        if not is_azure:
            payload["model"] = model_name
        return urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )

    def parse_response(body: dict[str, Any], started: float) -> list[list[float]]:
        data = body.get("data")
        if not isinstance(data, list):
            raise EmbeddingProviderError("模型中心 embedding 返回格式不正确")
        vectors: list[list[float]] = []
        for item in sorted(data, key=lambda value: int(value.get("index") or 0)):
            embedding = item.get("embedding")
            if not isinstance(embedding, list):
                raise EmbeddingProviderError("模型中心 embedding 缺少 embedding 字段")
            vectors.append([float(value) for value in embedding])
        record_usage(main_id, "knowledge_embedding", model_id, model_name, started, body)
        return vectors

    return _post_embedding_batches(
        texts,
        batch_size=batch_size,
        timeout=timeout,
        max_batch_chars=_bounded_max_batch_chars(max_batch_chars),
        build_request=build_request,
        parse_response=parse_response,
    )


def _open_json_with_retry(request: urllib.request.Request, *, timeout: int) -> dict[str, Any]:
    attempts = 3
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            with open_no_redirect_url(request, timeout=timeout) as response:
                raw = read_bounded(response).decode("utf-8", errors="replace")
                body = json.loads(raw) if raw else {}
                return body if isinstance(body, dict) else {}
        except urllib.error.HTTPError as exc:
            detail = read_error_detail(exc)
            raise EmbeddingProviderError(f"Embedding 请求失败: HTTP {exc.code} {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise EmbeddingTimeoutError(f"Embedding 请求超时: {exc.reason}") from exc
            last_exc = exc
            if attempt >= attempts - 1:
                break
            time.sleep(0.4 * (attempt + 1))
        except TimeoutError as exc:
            # socket.timeout is an OSError/TimeoutError rather than a URLError, so
            # it escapes the branch above. Retrying the same request would only
            # spend another full timeout window; the caller splits the batch.
            raise EmbeddingTimeoutError(f"Embedding 请求超时: {exc}") from exc
        except OSError as exc:
            raise EmbeddingProviderError(f"Embedding 调用失败: {exc}") from exc
    raise EmbeddingProviderError(f"Embedding 调用失败: {last_exc}") from last_exc
