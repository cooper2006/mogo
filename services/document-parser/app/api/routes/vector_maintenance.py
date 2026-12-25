from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.core.security import verify_service_token
from app.domain.jobs import DeleteDocumentVectorsRequest, DeleteChunkVectorsRequest, CleanupDocumentVectorsRequest
from app.services.vector_store import get_vector_store
from app.services.question_index import question_store

router = APIRouter()


@router.post("/vectors/documents/deletion")
async def delete_document_vectors(
    payload: DeleteDocumentVectorsRequest,
    _: None = Depends(verify_service_token),
) -> dict[str, int | str]:
    config = dict(payload.config or {})
    vector_store = get_vector_store(config)
    deleted = vector_store.delete_document_chunks(
        tenant_id=payload.tenantId,
        document_id=payload.documentId,
    )
    deleted += question_store(vector_store).delete_document_chunks(
        tenant_id=payload.tenantId, document_id=payload.documentId,
    )
    return {
        "documentId": payload.documentId,
        "deleted": deleted,
        "vectorStoreType": "weaviate",
        "collectionName": vector_store.collection,
    }


@router.post("/vectors/documents/delete", include_in_schema=False, deprecated=True)
async def delete_document_vectors_legacy(request: Request, _: None = Depends(verify_service_token)):
    """向后兼容别名：旧路径 `POST /vectors/documents/delete`（025 T010）。

    308 永久重定向保留 POST 方法（301 会被客户端改成 GET），
    客户端按 308 重发 POST + body + 服务 token。
    """
    return RedirectResponse(
        request.url_for("delete_document_vectors"),
        status_code=308,
    )


@router.post("/vectors/chunks/deletion")
async def delete_chunk_vectors(
    payload: DeleteChunkVectorsRequest,
    _: None = Depends(verify_service_token),
) -> dict[str, int]:
    store = get_vector_store(dict(payload.config or {}))
    deleted = store.delete_chunk_ids(
        tenant_id=payload.tenantId, document_id=payload.documentId, chunk_ids=payload.chunkIds,
    )
    return {"deleted": deleted}


@router.post("/vectors/chunks/delete", include_in_schema=False, deprecated=True)
async def delete_chunk_vectors_legacy(request: Request, _: None = Depends(verify_service_token)):
    """Backward-compatible alias for the old `POST /vectors/chunks/delete` route."""
    return RedirectResponse(
        request.url_for("delete_chunk_vectors"),
        status_code=308,
    )


@router.post("/vectors/documents/cleanup")
async def cleanup_document_vectors(
    payload: CleanupDocumentVectorsRequest,
    _: None = Depends(verify_service_token),
) -> dict[str, int]:
    from app.services.generation_retention import protected_generations
    if protected_generations(payload.tenantId, payload.documentId) - {payload.activeGenerationId}:
        return {"deleted": 0}
    store = get_vector_store(dict(payload.config or {}))
    deleted = sum(index.delete_obsolete_chunks(
        tenant_id=payload.tenantId, document_id=payload.documentId,
        active_generation_id=payload.activeGenerationId,
    ) for index in (store, question_store(store)))
    return {"deleted": deleted}
