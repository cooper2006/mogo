from __future__ import annotations

import json
import logging
import os
import re
import uuid
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.common.http_limits import open_no_redirect_url, read_bounded, read_error_detail
from app.core.config import settings
from app.services.secret_codec import decrypt_admin_secret


# Weaviate (>= 1.38) reads this header to attribute traffic to the integration.
INTEGRATION_HEADER = "X-Weaviate-Client-Integration"

logger = logging.getLogger(__name__)


class VectorStoreError(RuntimeError):
    pass


def get_vector_store(config: dict[str, Any]) -> "WeaviateVectorStore":
    configured_store = dict(config.get("vectorStore") or {})
    configured_endpoint = str(configured_store.get("endpoint") or "").rstrip("/")
    env_endpoint = str(settings.weaviate_endpoint or "").rstrip("/")
    if _is_local_default_endpoint(configured_endpoint) and env_endpoint and not _is_local_default_endpoint(env_endpoint):
        configured_store["endpoint"] = env_endpoint

    vector_config = {
        "type": "weaviate",
        "endpoint": settings.weaviate_endpoint,
        "apiKey": settings.weaviate_api_key,
        "collectionName": settings.weaviate_collection_name,
        "distanceMetric": settings.weaviate_distance_metric,
        **configured_store,
    }
    store_type = str(vector_config.get("type") or "weaviate")
    if store_type != "weaviate":
        raise VectorStoreError(f"向量库 {store_type} 已预留，当前默认实现为 Weaviate")
    return WeaviateVectorStore(vector_config)


class WeaviateVectorStore:
    def __init__(self, config: dict[str, Any]) -> None:
        self.endpoint = str(config.get("endpoint") or "http://127.0.0.1:8080").rstrip("/")
        self.collection = _sanitize_class_name(str(config.get("collectionName") or "AskAIKnowledgeChunks"))
        self.distance = str(config.get("distanceMetric") or "cosine").lower()
        self.api_key = str(config.get("apiKey") or "") or decrypt_admin_secret(str(config.get("apiKeyEncrypted") or ""))

    def ensure_schema(self) -> None:
        schema = self._request_json("GET", f"/v1/schema/{self.collection}", allow_404=True)
        if schema:
            return
        body = {
            "class": self.collection,
            "description": "MOGO knowledge RAG chunks",
            "vectorizer": "none",
            "vectorIndexConfig": {"distance": _weaviate_distance(self.distance)},
            "properties": [
                {"name": "tenantId", "dataType": ["text"]},
                {"name": "knowledgeBaseId", "dataType": ["text"]},
                {"name": "documentId", "dataType": ["text"]},
                {"name": "chunkId", "dataType": ["text"]},
                {"name": "chunkStage", "dataType": ["text"]},
                {"name": "text", "dataType": ["text"]},
                {"name": "contextualText", "dataType": ["text"]},
                {"name": "titlePath", "dataType": ["text[]"]},
                {"name": "pageNo", "dataType": ["int"]},
                {"name": "contentType", "dataType": ["text"]},
                {"name": "sourceChunkIds", "dataType": ["text[]"]},
                {"name": "ordinal", "dataType": ["int"]},
                # 003 anchor channel (audit 2026-10-03): the producer writes
                # metadata.sourceAnchor (page bbox / table context) on Mongo
                # chunks; Weaviate now carries it as a JSON string so the
                # consumer (citation_resolver) can read it back instead of
                # always getting an empty anchor.
                {"name": "anchorJson", "dataType": ["text"]},
            ],
        }
        self._request_json("POST", "/v1/schema", body)

    def delete_document_chunks(self, *, tenant_id: str = "", main_id: str = "", document_id: str) -> int:
        tenant_id = tenant_id or main_id
        if not tenant_id or not document_id:
            return 0
        schema = self._request_json("GET", f"/v1/schema/{self.collection}", allow_404=True)
        if not schema:
            return 0
        where = {
            "operator": "And",
            "operands": [
                {"path": ["tenantId"], "operator": "Equal", "valueText": tenant_id},
                {"path": ["documentId"], "operator": "Equal", "valueText": document_id},
            ],
        }
        body = self._request_json(
            "DELETE",
            "/v1/batch/objects",
            {
                "match": {
                    "class": self.collection,
                    "where": where,
                },
                "output": "minimal",
            },
        )
        if isinstance(body, dict):
            result = body.get("results") or body.get("result") or {}
            matches = result.get("matches") if isinstance(result, dict) else None
            successful = result.get("successful") if isinstance(result, dict) else None
            for value in (successful, matches):
                try:
                    if value is not None:
                        return int(value)
                except (TypeError, ValueError):
                    continue
        return 0

    def delete_chunk_ids(self, *, tenant_id: str = "", main_id: str = "", document_id: str, chunk_ids: list[str]) -> int:
        tenant_id = tenant_id or main_id
        if not tenant_id or not document_id:
            return 0
        deleted = 0
        for chunk_id in chunk_ids:
            object_id = _stable_uuid(tenant_id, document_id, chunk_id)
            self._request_json("DELETE", f"/v1/objects/{self.collection}/{object_id}", allow_404=True)
            deleted += 1
        return deleted

    def delete_obsolete_chunks(self, *, tenant_id: str = "", main_id: str = "", document_id: str, active_generation_id: str) -> int:
        tenant_id = tenant_id or main_id
        if not tenant_id or not document_id or not active_generation_id:
            return 0
        schema = self._request_json("GET", f"/v1/schema/{self.collection}", allow_404=True)
        if not schema:
            return 0
        where = _graphql_value({"operator": "And", "operands": [
            {"path": ["tenantId"], "operator": "Equal", "valueText": tenant_id},
            {"path": ["documentId"], "operator": "Equal", "valueText": document_id},
        ]})
        offset = 0
        stale: list[str] = []
        while True:
            query = {"query": f"{{ Get {{ {self.collection}(where: {where}, limit: 500, offset: {offset}) {{ chunkId }} }} }}"}
            body = self._request_json("POST", "/v1/graphql", query)
            if isinstance(body, dict) and body.get("errors"):
                raise VectorStoreError(f"Weaviate cleanup query failed: {body['errors']}")
            rows = (((body.get("data") or {}).get("Get") or {}).get(self.collection) or []) if isinstance(body, dict) else []
            stale.extend(str(row.get("chunkId") or "") for row in rows
                         if row.get("chunkId") and not str(row.get("chunkId")).startswith(f"g_{active_generation_id}_"))
            if len(rows) < 500:
                break
            offset += len(rows)
        return self.delete_chunk_ids(tenant_id=tenant_id, document_id=document_id, chunk_ids=stale)

    def upsert_chunks(self, chunks: list[dict[str, Any]], vectors: list[list[float]]) -> int:
        if len(chunks) != len(vectors):
            raise VectorStoreError("chunk 数量和向量数量不一致")
        objects = []
        for chunk, vector in zip(chunks, vectors):
            tenant_id = str(chunk.get("tenant_id") or "")
            object_id = _stable_uuid(tenant_id, str(chunk.get("document_id") or ""), str(chunk.get("chunk_id") or ""))
            properties = {
                "tenantId": tenant_id,
                "knowledgeBaseId": str(chunk.get("knowledge_base_id") or ""),
                "documentId": str(chunk.get("document_id") or ""),
                "chunkId": str(chunk.get("chunk_id") or ""),
                "chunkStage": str(chunk.get("chunk_stage") or "rag"),
                "text": str(chunk.get("text") or ""),
                "contextualText": str(chunk.get("contextual_text") or chunk.get("text") or ""),
                "titlePath": [str(item) for item in chunk.get("title_path") or []],
                "pageNo": _weaviate_page_no(chunk.get("page_no")),
                "contentType": str(chunk.get("content_type") or "text"),
                "sourceChunkIds": [str(item) for item in chunk.get("source_chunk_ids") or []],
                "ordinal": int(chunk.get("ordinal") or 0),
                # 003 anchor channel: serialize the producer's sourceAnchor
                # (bbox / table context) so search results carry it back.
                "anchorJson": _anchor_json(chunk),
            }
            if properties["pageNo"] is None:
                properties.pop("pageNo", None)
            if properties.get("anchorJson") in (None, ""):
                properties.pop("anchorJson", None)
            objects.append(
                {
                    "class": self.collection,
                    "id": object_id,
                    "properties": properties,
                    "vector": vector,
                }
            )
        body = self._request_json("POST", "/v1/batch/objects", {"objects": objects})
        errors = [item for item in body if isinstance(item, dict) and item.get("result", {}).get("errors")] if isinstance(body, list) else []
        if errors:
            from app.services.vector_errors import batch_error_message
            raise VectorStoreError(batch_error_message(errors))
        return len(objects)

    def search(
        self,
        *,
        query_vector: list[float],
        query: str,
        tenant_id: str = "",
        main_id: str = "",
        knowledge_base_id: str,
        mode: str,
        limit: int,
        offset: int = 0,
        score_threshold: float,
    ) -> list[dict[str, Any]]:
        tenant_id = tenant_id or main_id
        where_operands = [
            {"path": ["tenantId"], "operator": "Equal", "valueText": tenant_id},
        ]
        if knowledge_base_id:
            where_operands.append({"path": ["knowledgeBaseId"], "operator": "Equal", "valueText": knowledge_base_id})
        where = {"operator": "And", "operands": where_operands}
        fields = "tenantId knowledgeBaseId documentId chunkId chunkStage text contextualText titlePath pageNo contentType sourceChunkIds ordinal anchorJson _additional { distance score }"
        if mode == "keyword":
            bm25 = _graphql_value({"query": query, "properties": ["text", "contextualText"]})
            selector = f"bm25: {bm25}"
        elif mode == "hybrid":
            hybrid = _graphql_value({"query": query, "vector": query_vector, "alpha": 0.7})
            selector = f"hybrid: {hybrid}"
        else:
            near_vector = _graphql_value({"vector": query_vector})
            selector = f"nearVector: {near_vector}"
        where_text = _graphql_value(where)
        graphql = {
            "query": f"{{ Get {{ {self.collection}({selector}, where: {where_text}, limit: {int(limit)}, offset: {int(offset)}) {{ {fields} }} }} }}"
        }
        body = self._request_json("POST", "/v1/graphql", graphql)
        if isinstance(body, dict) and body.get("errors"):
            raise VectorStoreError(f"Weaviate GraphQL failed: {body.get('errors')}")
        rows = (((body.get("data") or {}).get("Get") or {}).get(self.collection) or []) if isinstance(body, dict) else []
        results: list[dict[str, Any]] = []
        for row in rows:
            additional = row.get("_additional") or {}
            distance = additional.get("distance")
            score = additional.get("score")
            normalized = _normalize_score(score, distance)
            if score_threshold and normalized < score_threshold:
                continue
            anchor = _parse_anchor_json(row.get("anchorJson"))
            results.append(
                {
                    "documentId": str(row.get("documentId") or ""),
                    "chunkId": str(row.get("chunkId") or ""),
                    "chunkStage": str(row.get("chunkStage") or "rag"),
                    "text": str(row.get("text") or ""),
                    "contextualText": str(row.get("contextualText") or row.get("text") or ""),
                    "titlePath": list(row.get("titlePath") or []),
                    "pageNo": row.get("pageNo"),
                    "contentType": str(row.get("contentType") or "text"),
                    "sourceChunkIds": list(row.get("sourceChunkIds") or []),
                    "ordinal": int(row.get("ordinal") or 0),
                    "score": normalized,
                    "distance": distance,
                    # 003 anchor channel: the search result now carries the
                    # sourceAnchor back to the consumer (citation_resolver) via
                    # a metadata block, mirroring the Mongo chunk shape.
                    "metadata": {"sourceAnchor": anchor} if anchor else {},
                }
            )
        return results

    def _request_json(self, method: str, path: str, body: dict[str, Any] | None = None, *, allow_404: bool = False) -> Any:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            f"{self.endpoint}{path}",
            data=data,
            headers=self._headers(),
            method=method,
        )
        try:
            # Weaviate is an internal service. Bypass desktop proxies, refuse
            # redirects, and bound the response body before decoding JSON.
            with open_no_redirect_url(request, timeout=30, bypass_proxy=True) as response:
                raw = read_bounded(response).decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if allow_404 and exc.code == 404:
                return {}
            detail = read_error_detail(exc)
            raise VectorStoreError(f"Weaviate request failed: HTTP {exc.code} {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            raise VectorStoreError(f"Weaviate unavailable: {exc}") from exc

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            INTEGRATION_HEADER: _integration_header_value(),
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers


def _integration_header_value() -> str:
    version = os.getenv("MOGO_VERSION", "").strip() or "unknown"
    return f"mogo/{version}"


def _sanitize_class_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "", value or "")
    if not cleaned:
        return "AskAIKnowledgeChunks"
    if not cleaned[0].isalpha():
        cleaned = f"AskAI{cleaned}"
    return cleaned[:120]


def _weaviate_distance(value: str) -> str:
    return {"cosine": "cosine", "dot": "dot", "l2": "l2-squared"}.get(value, "cosine")


def _is_local_default_endpoint(value: str) -> bool:
    normalized = (value or "").rstrip("/")
    return normalized in {
        "",
        "http://127.0.0.1:8080",
        "https://127.0.0.1:8080",
        "http://localhost:8080",
        "https://localhost:8080",
    }


def _stable_uuid(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, ":".join(parts)))


def _weaviate_page_no(value: Any) -> int | None:
    """Normalize a flattened page_no value for Weaviate's int property.

    PanWeiDB returns flat TEXT columns as strings, so page_no is read back
    as e.g. ``"1"`` while Weaviate's ``pageNo`` property is an integer.
    Invalid or missing values are omitted instead of failing the batch.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        logger.warning("Invalid page_no value for Weaviate int property: %r", value)
        return None


def _anchor_json(chunk: dict[str, Any]) -> str:
    """Serialize a chunk's producer-side ``metadata.sourceAnchor`` for Weaviate.

    003 anchor channel (audit 2026-10-03): the producer
    (``document_parsing_service``) writes ``metadata.sourceAnchor`` (page
    bbox / table context) on Mongo chunks, but Weaviate had **no** field or
    metadata channel for it, so the consumer (``citation_resolver``) always
    read an empty anchor. The anchor is carried as a compact JSON string
    (``text`` property) — Weaviate's legacy schema API has no nested object
    property, so this is the honest, minimal channel. Empty anchors are
    returned as ``""`` so the upsert omits the field rather than storing
    noise.
    """
    metadata = chunk.get("metadata") or {}
    if isinstance(metadata, dict):
        anchor = metadata.get("sourceAnchor") or metadata.get("anchor")
    else:
        anchor = chunk.get("source_anchor") or chunk.get("anchor")
    if not anchor:
        return ""
    try:
        return json.dumps(anchor, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return ""


def _parse_anchor_json(value: Any) -> dict[str, Any]:
    """Parse an ``anchorJson`` property back into the sourceAnchor dict.

    Unknown / empty / non-JSON values yield ``{}`` so a missing anchor is
    always an empty dict (never a fabricated value).
    """
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _normalize_score(score: Any, distance: Any) -> float:
    try:
        if distance is not None:
            return max(0.0, 1.0 - float(distance))
        if score is not None:
            return float(score)
    except (TypeError, ValueError):
        return 0.0
    return 0.0


def _graphql_value(value: Any, *, key: str = "") -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{item_key}: {_graphql_value(item, key=item_key)}" for item_key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_graphql_value(item) for item in value) + "]"
    if isinstance(value, str):
        if key == "operator":
            return value
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    return str(value)
