from __future__ import annotations

import os
from typing import Literal
from urllib.parse import unquote, urlsplit

from fastapi import HTTPException, status
from pydantic import AliasChoices, BaseModel, Field, field_validator


JobStatus = Literal["queued", "running", "succeeded", "failed"]


class StorageRef(BaseModel):
    storageType: Literal["local", "oss"] = "local"
    storageBucket: str = ""
    storageKey: str = Field(min_length=1)
    filename: str = ""
    mimeType: str = ""


# Only fixed internal callback endpoints may receive the worker Bearer token.
_CALLBACK_BASE_URLS_ENV = "MOGO_DOC_PROCESSING_ALLOWED_CALLBACK_BASE_URLS"
_DEFAULT_ALLOWED_CALLBACK_BASE_URLS = (
    "http://127.0.0.1:8101",
    "http://127.0.0.1:8100",
    "http://admin-api:8100",
    "http://127.0.0.1:8000",
    "http://chat-api:8000",
    "http://backend:8000",
)
_ALLOWED_CALLBACK_PATH_PREFIXES = (
    "/api/v1/knowledge/documents/",
    "/api/v1/chat/file-previews/",
)


def _allowed_callback_targets() -> tuple[tuple[str, int | None], ...]:
    configured = os.environ.get(_CALLBACK_BASE_URLS_ENV, "")
    bases = [item.strip() for item in configured.split(",") if item.strip()]
    if not bases:
        bases = list(_DEFAULT_ALLOWED_CALLBACK_BASE_URLS)
    targets: list[tuple[str, int | None]] = []
    for base in bases:
        parts = urlsplit(base)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            continue
        if parts.username or parts.password or parts.query or parts.fragment:
            continue
        targets.append((parts.hostname.lower(), parts.port))
    return tuple(targets)


def validate_callback_url(url: str) -> None:
    """Reject callback URLs outside the configured internal allowlist."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("callback url must be an absolute http(s) URL")
    if parts.username or parts.password:
        raise ValueError("callback url must not contain credentials")
    if parts.fragment:
        raise ValueError("callback url must not contain a fragment")
    path = unquote(parts.path)
    if not any(path.startswith(prefix) for prefix in _ALLOWED_CALLBACK_PATH_PREFIXES):
        raise ValueError("callback url path is not an allowed internal callback")
    if any(segment in {".", ".."} for segment in path.split("/")):
        raise ValueError("callback url path must not contain traversal segments")
    if (parts.hostname.lower(), parts.port) not in _allowed_callback_targets():
        raise ValueError("callback url host is not in the internal callback allowlist")


class CallbackRef(BaseModel):
    url: str = Field(min_length=1)
    token: str = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def _validate_callback_url(cls, value: str) -> str:
        try:
            validate_callback_url(value)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        return value


class PreviewConvertJobRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = "default"
    source: StorageRef
    target: StorageRef
    callback: CallbackRef


class ArtifactTarget(BaseModel):
    storageType: Literal["local", "oss"] = "local"
    storageBucket: str = ""
    storagePrefix: str = Field(min_length=1)


class ParseDocumentJobRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = Field(default="default", validation_alias=AliasChoices("tenantId", "mainId"))
    generationId: str = ""
    source: StorageRef
    artifacts: ArtifactTarget
    callback: CallbackRef
    minChunkSize: int = Field(default=800, ge=50, le=4000)
    chunkSize: int = Field(default=1500, ge=200, le=8000)
    chunkOverlap: int = Field(default=80, ge=0, le=2000)


class ParseMarkdownRequest(BaseModel):
    source: StorageRef
    sourceUrl: str = ""
    minChunkSize: int = Field(default=800, ge=50, le=4000)
    chunkSize: int = Field(default=1500, ge=200, le=8000)
    chunkOverlap: int = Field(default=80, ge=0, le=2000)


class ParseMarkdownResponse(BaseModel):
    markdown: str
    raw: dict = Field(default_factory=dict)
    rawChunks: list[dict] = Field(default_factory=list)
    ragChunks: list[dict] = Field(default_factory=list)
    parser: str = ""
    markdownChars: int = 0


class IndexDocumentJobRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = Field(default="default", validation_alias=AliasChoices("tenantId", "mainId"))
    generationId: str = ""
    knowledgeBaseId: str = ""
    chunkStage: Literal["rag", "raw"] = "rag"
    config: dict = Field(default_factory=dict)
    callback: CallbackRef


class DeleteDocumentVectorsRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = "default"
    config: dict = Field(default_factory=dict)


class DeleteChunkVectorsRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = Field(default="default", validation_alias=AliasChoices("tenantId", "mainId"))
    chunkIds: list[str] = Field(default_factory=list, max_length=10000)
    config: dict = Field(default_factory=dict)


class CleanupDocumentVectorsRequest(BaseModel):
    documentId: str = Field(min_length=1)
    tenantId: str = Field(default="default", validation_alias=AliasChoices("tenantId", "mainId"))
    activeGenerationId: str = Field(min_length=1)
    config: dict = Field(default_factory=dict)


class RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    tenantId: str = Field(default="default", validation_alias=AliasChoices("tenantId", "mainId"))
    userId: str = ""
    knowledgeBaseId: str = ""
    topN: int | None = Field(default=None, ge=1, le=100)
    candidateTopK: int | None = Field(default=None, ge=1, le=500)
    retrievalMode: Literal["vector", "hybrid"] | None = None
    filters: dict = Field(default_factory=dict)
    rerank: bool | None = None


class PreviewConvertJobResponse(BaseModel):
    jobId: str
    status: JobStatus


class ParseDocumentJobResponse(BaseModel):
    jobId: str
    status: JobStatus


class IndexDocumentJobResponse(BaseModel):
    jobId: str
    status: JobStatus
