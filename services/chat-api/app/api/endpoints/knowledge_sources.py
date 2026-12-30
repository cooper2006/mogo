from __future__ import annotations
from app.core.tenant import resolve_tenant_id

import mimetypes
import re
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request, status

from app.api.endpoints.auth import _resolve_session_user
from app.api.principal import _identity_tenant
from app.core.db import get_db
from app.services.knowledge_preview_stream import preview_response
from app.services.personal_knowledge.access import PersonalKnowledgeAccessService
from app.product.extensions import get_product_extension

router = APIRouter()

DOCUMENT_COLLECTION = "knowledge_documents"
CHUNK_COLLECTION = "knowledge_document_chunks"
OFFICE_EXTENSIONS = {"doc", "docx", "xls", "xlsx", "ppt", "pptx"}


def _needs_preview_conversion(file_ext: str) -> bool:
    return file_ext.strip().lower() in OFFICE_EXTENSIONS


def _serialize_chunk(chunk: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(chunk.get("_id") or ""),
        "documentId": str(chunk.get("document_id") or ""),
        "chunkId": str(chunk.get("chunk_id") or ""),
        "chunkStage": str(chunk.get("chunk_stage") or "rag"),
        "ordinal": int(chunk.get("ordinal") or 0),
        "text": str(chunk.get("text") or ""),
        "contextualText": str(chunk.get("contextual_text") or ""),
        "titlePath": list(chunk.get("title_path") or []),
        "pageNo": chunk.get("page_no"),
        "contentType": str(chunk.get("content_type") or "text"),
        "sourceChunkIds": list(chunk.get("source_chunk_ids") or []),
        "metadata": chunk.get("metadata") or {},
    }


async def _current_scope(authorization: str | None) -> tuple[str, str]:
    resolved = await _resolve_session_user(authorization)
    user_id = str(resolved["user"].get("_id") or "")
    tenant_id = _identity_tenant(resolved)
    return user_id, tenant_id


@router.get("/knowledge/organization/documents")
async def list_organization_documents(
    keyword: str = "",
    page: int = Query(default=1, ge=1, le=200),
    pageSize: int = Query(default=12, ge=1, le=100),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id, tenant_id = await _current_scope(authorization)
    query: dict[str, Any] = {
        "tenant_id": tenant_id,
        "deleted_at": None,
        "scope": {"$ne": "personal"},
    }
    needle = str(keyword or "").strip()[:120]
    if needle:
        pattern = {"$regex": re.escape(needle), "$options": "i"}
        query["$or"] = [{"name": pattern}, {"description": pattern}, {"tags": pattern}]
    collection = get_db()[DOCUMENT_COLLECTION]
    total = await collection.count_documents(query)
    rows = await collection.find(query).sort("updated_at", -1).skip((page - 1) * pageSize).limit(pageSize).to_list(length=pageSize)
    access_policy = get_product_extension().knowledge_access_policy
    items = []
    for doc in rows:
        document_id = str(doc.get("_id") or "")
        if access_policy is not None:
            try:
                await access_policy.require_view(
                    main_id=tenant_id, user_id=user_id, document_id=document_id,
                )
            except PermissionError:
                continue
        items.append({
            "id": document_id,
            "name": str(doc.get("name") or ""),
            "description": str(doc.get("description") or ""),
            "tags": [str(tag) for tag in doc.get("tags") or []],
            "status": str(doc.get("status") or ""),
            "error": str(doc.get("index_error") or doc.get("parse_error") or ""),
            "fileExt": str(doc.get("file_ext") or ""),
            "chunkCount": int(doc.get("chunk_count") or 0),
            "createdByName": str(doc.get("created_by_name") or ""),
            "createdAt": doc.get("created_at"),
            "updatedAt": doc.get("updated_at"),
        })
    return {"items": items, "total": total, "page": page, "pageSize": pageSize}


async def _find_document_or_404(document_id: str, tenant_id: str, user_id: str = "") -> dict[str, Any]:
    doc = await get_db()[DOCUMENT_COLLECTION].find_one(
        {"_id": document_id, "tenant_id": tenant_id, "deleted_at": None}
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="document not found")
    if str(doc.get("scope") or "organization") == "personal":
        resource_id = str(doc.get("resource_id") or "")
        try:
            await PersonalKnowledgeAccessService().require_view(
                tenant_id=tenant_id, user_id=user_id, resource_id=resource_id,
            )
        except (LookupError, PermissionError) as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="knowledge_forbidden") from exc
    else:
        access_policy = get_product_extension().knowledge_access_policy
        if access_policy is not None:
            try:
                await access_policy.require_view(
                    main_id=tenant_id,
                    user_id=user_id,
                    document_id=document_id,
                )
            except PermissionError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="knowledge_forbidden") from exc
    return doc


@router.get("/knowledge/sources/documents/{document_id}")
async def get_knowledge_source_document(
    document_id: str,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id, tenant_id = await _current_scope(authorization)
    doc = await _find_document_or_404(document_id, tenant_id, user_id)
    can_download = True
    if str(doc.get("scope") or "organization") != "personal":
        access_policy = get_product_extension().knowledge_access_policy
        check_download = getattr(access_policy, "can_download", None)
        if callable(check_download):
            can_download = bool(await check_download(
                tenant_id=tenant_id, user_id=user_id, document_id=document_id,
            ))
    return {
        "id": str(doc.get("_id") or ""),
        "scope": str(doc.get("scope") or "organization"),
        "name": str(doc.get("name") or ""),
        "originalFilename": str(doc.get("original_filename") or ""),
        "fileExt": str(doc.get("file_ext") or ""),
        "mimeType": str(doc.get("mime_type") or ""),
        "previewMimeType": str(doc.get("preview_mime_type") or ""),
        "previewStatus": str(doc.get("preview_status") or ""),
        "chunkCount": int(doc.get("chunk_count") or 0),
        "canDownload": can_download,
    }


@router.get("/knowledge/sources/documents/{document_id}/chunks/{chunk_id}")
async def get_knowledge_source_chunk(
    document_id: str,
    chunk_id: str,
    authorization: str | None = Header(default=None),
    generationId: str | None = Query(default=None),
) -> dict[str, Any]:
    user_id, tenant_id = await _current_scope(authorization)
    doc = await _find_document_or_404(document_id, tenant_id, user_id)
    generation = str(doc.get("active_generation_id") or "")
    if generationId is not None and generationId != generation:
        raise HTTPException(status_code=409, detail="knowledge_source_version_changed")
    chunk = await get_db()[CHUNK_COLLECTION].find_one({
        "tenant_id": tenant_id, "document_id": document_id, "chunk_id": chunk_id,
        "deleted_at": None,
        "generation_id": generation if generation else {"$in": ["", None]},
        "$or": [{"chunk_stage": {"$in": ["raw", "rag", "parent"]}}, {"chunk_stage": {"$exists": False}}],
    })
    if not chunk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="chunk not found")
    return {**_serialize_chunk(chunk), "generationId": generation}


@router.get("/knowledge/sources/documents/{document_id}/preview")
async def get_knowledge_source_preview(
    document_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    user_id, tenant_id = await _current_scope(authorization)
    doc = await _find_document_or_404(document_id, tenant_id, user_id)
    preview_status = str(doc.get("preview_status") or "")
    if _needs_preview_conversion(str(doc.get("file_ext") or "")):
        if preview_status != "succeeded":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="preview not ready")
        storage_field = "preview_key"
    else:
        storage_field = "preview_key" if str(doc.get("preview_key") or "") else "storage_key"
    storage_key = str(doc.get(storage_field) or "")
    mime = (
        str(doc.get("preview_mime_type") or "")
        if storage_field == "preview_key"
        else str(doc.get("mime_type") or "")
    ) or mimetypes.guess_type(storage_key)[0] or "application/octet-stream"
    return preview_response(
        document=doc,
        storage_field=storage_field,
        media_type=mime,
        range_header=request.headers.get("range", ""),
    )
