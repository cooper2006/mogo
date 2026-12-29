from __future__ import annotations

from typing import List

import httpx

from app.core.config import get_settings
from app.core.http_limits import read_bounded_json_async
from app.knowledge.retrieval.schemas import RetrievalChunkItem, RetrievalSearchPayload, RetrievalSearchResult


class KnowledgeRetrievalError(RuntimeError):
    pass


class KnowledgeRetrievalClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = str(getattr(settings, "DOCUMENT_PROCESSING_BASE_URL", "") or "http://127.0.0.1:8200").rstrip("/")
        self.service_token = str(getattr(settings, "DOCUMENT_PROCESSING_SERVICE_TOKEN", "") or "")
        self.timeout = float(getattr(settings, "DOCUMENT_PROCESSING_TIMEOUT_SECONDS", 30.0) or 30.0)

    async def search(
        self,
        *,
        query: str,
        tenant_id: str,
        user_id: str = "",
        knowledge_base_ids: List[str] | None = None,
        document_ids: List[str] | None = None,
        top_n: int = 8,
        rerank: bool | None = None,
    ) -> RetrievalSearchResult:
        if not query.strip():
            return RetrievalSearchResult(query=query, items=[], total=0)
        raw_ids = list(knowledge_base_ids or [])
        ids = [str(item).strip() for item in raw_ids if str(item).strip()]
        doc_ids = [str(item).strip() for item in (document_ids or []) if str(item).strip()]
        # Explicit blank entries and an empty selection both mean the tenant-wide
        # default scope. When organization documents are selected without any
        # knowledge-base id, keep the default query out so retrieval stays scoped.
        if (raw_ids and any(not str(item).strip() for item in raw_ids)) or (not ids and not doc_ids):
            ids.insert(0, "")
        searches: list[tuple[str, list[str]]] = [(knowledge_base_id, []) for knowledge_base_id in ids]
        if doc_ids:
            searches.append(("", doc_ids))

        all_items: list[RetrievalChunkItem] = []
        mode = "vector"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for knowledge_base_id, scoped_document_ids in searches:
                payload = RetrievalSearchPayload(
                    query=query,
                    tenantId=tenant_id,
                    userId=user_id,
                    knowledgeBaseId=knowledge_base_id,
                    filters={"documentIds": scoped_document_ids} if scoped_document_ids else {},
                    topN=top_n,
                    rerank=rerank,
                )
                try:
                    async with client.stream(
                        "POST",
                        f"{self.base_url}/api/v1/retrieval/search",
                        json=payload.model_dump(),
                        headers={
                            "Authorization": f"Bearer {self.service_token}",
                            "Content-Type": "application/json",
                        },
                    ) as resp:
                        resp.raise_for_status()
                        data = await read_bounded_json_async(resp)
                except Exception as exc:
                    raise KnowledgeRetrievalError(f"内部知识检索失败: {type(exc).__name__}: {exc}") from exc
                result = RetrievalSearchResult.model_validate(data)
                mode = result.retrievalMode or mode
                all_items.extend(result.items)

        deduped: list[RetrievalChunkItem] = []
        seen: set[tuple[str, str]] = set()
        for item in all_items:
            key = (str(item.documentId), str(item.chunkId))
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        all_items = deduped
        all_items.sort(
            key=lambda item: float(
                item.rerankScore if item.rerankScore is not None else
                item.fusionScore if item.fusionScore is not None else item.score or 0
            ),
            reverse=True,
        )
        return RetrievalSearchResult(
            query=query,
            retrievalMode=mode,
            topN=top_n,
            items=all_items[:top_n],
            total=len(all_items),
        )


knowledge_retrieval_client = KnowledgeRetrievalClient()
