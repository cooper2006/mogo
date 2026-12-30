from __future__ import annotations
from app.enterprise_capabilities.artifacts.references import safe_owner_prefix
from app.infrastructure.observability.config import log_print

import json
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.core.ids import is_valid_backend_id, to_backend_id, to_backend_id_strict
from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import AliasChoices, BaseModel, Field
from pymongo.errors import BulkWriteError, DuplicateKeyError

from app.core.db import get_db
from app.api.endpoints.auth import _resolve_session_user
from app.api.principal import _identity_tenant
from app.core.tenant import DEFAULT_TENANT_ID, add_tenant_scope, resolve_tenant_id
from app.dsh_runtime.conversation import ConversationRepository
from app.dsh_runtime.conversation.repository import MessageSequenceConflict
from app.dsh_runtime.conversation.participants_repository import SessionParticipantsRepository
from app.dsh_runtime.events import KernelEventRepository
from app.dsh_runtime.session_live import (
    CURSOR_VERSION,
    TERMINAL_TURN_STATUSES,
    build_live_cursor,
    revision_digest,
)
from app.utils.oss_uploader import AliyunOSSUploader
from app.capability_preferences.baseline import materialize_quietly
from app.llm.factory import get_llm_client
from app.llm.types import Message, Role
from app.context_engine.compactor import context_compactor
from app.context_engine.project_memory import project_memory_service
from app.services.session_persistence_service import session_persistence_service
from app.services.session_identity_projection import message_identity, resolve_author_projections
from app.employees.session_binding import (
    EmployeeBindError,
    bind_employee_to_session,
    resolve_bindable_employee,
)
from app.services.session_runtime_context import attach_session_runtime_contexts
from app.infrastructure.execution_events.history import normalize_execution_history

router = APIRouter()

COMPACTION_TRIGGER_MESSAGES = 40
COMPACTION_KEEP_RECENT = 20
MAX_UNPAGED_SESSIONS = 2000
MAX_SHARED_SESSION_PARTICIPANTS = 5000
MAX_FORK_MESSAGES = 2000
# 会话创建/追加消息一次性载入内存并写库，必须限制批量大小。
MAX_SESSION_CREATE_MESSAGES = 200
MAX_SESSION_APPEND_MESSAGES = 200
# 分页深度上限：offset 无上界时 skip 会线性放大查询窗口（search 的 message_limit
# 也随 offset 线性增长），因此给分页参数一个硬上限。
MAX_SESSION_LIST_OFFSET = 10000
MAX_SESSION_SEARCH_OFFSET = 1000


async def _authorized_scope(
    authorization: str | None,
    *,
    claimed_user_id: str,
    claimed_tenant_id: str | None,
) -> tuple[str, str]:
    resolved = await _resolve_session_user(authorization if isinstance(authorization, str) else None)
    actual_user_id = str(resolved["user"].get("_id") or "")
    actual_tenant_id = _identity_tenant(resolved)
    if claimed_user_id and claimed_user_id != actual_user_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if claimed_tenant_id and resolve_tenant_id(claimed_tenant_id) != actual_tenant_id:
        raise HTTPException(status_code=404, detail="Session not found")
    return actual_user_id, actual_tenant_id


class MessageIn(BaseModel):
    role: str = Field(..., description="Message role: user/assistant/system")
    content: str = Field(..., description="Message content")
    user_id: Optional[str] = Field(None, description="Message author (server-side addition on session GET)")
    plan: Optional[dict] = Field(None, description="Optional plan payload")
    progress: Optional[list] = Field(None, description="Optional progress logs")
    documents: Optional[list] = Field(None, description="Optional generated documents")
    images: Optional[list] = Field(None, description="Optional uploaded image metadata")
    evidence_bundles: Optional[list] = Field(None, validation_alias=AliasChoices("evidence_bundles", "evidenceBundles"), description="Optional persisted evidence bundles")
    message_id: Optional[str] = Field(None, description="Streaming message id from chat completion (X-Message-Id)")
    execution_events: Optional[list] = Field(None, description="Replayed V3 execution events on session GET (read-only)")
    trigger_source: Optional[str] = None
    scheduled_job_id: Optional[str] = None
    scheduled_run_id: Optional[str] = None
    created_at: Optional[datetime] = None
    seq: int = Field(0, description="Server-side per-session ordinal; 0 marks a degraded unsequenced row")
    legacy_key: str = Field("", description="Server-side stable per-row fallback identity")
    author: Optional[dict] = Field(None, description="Server-side author projection for user messages")


class SessionCreate(BaseModel):
    user_id: str = Field(..., description="User ID from login")
    tenant_id: Optional[str] = Field(None, validation_alias=AliasChoices("tenantId", "tenant_id"), description="Tenant / main account ID")
    title: Optional[str] = Field(None, description="Session title")
    messages: Optional[List[MessageIn]] = Field(default_factory=list, max_length=MAX_SESSION_CREATE_MESSAGES)
    # 051 FR-003: 会话创建可选 employee_id；声明后档案注入（边界/知识库/记忆/模型）。
    # 未声明员工的会话行为零改动（零回归硬约束）。
    employee_id: Optional[str] = Field(None, validation_alias=AliasChoices("employeeId", "employee_id"), description="Digital employee id to bind")


class SessionSummary(BaseModel):
    id: str
    user_id: str
    tenant_id: str = DEFAULT_TENANT_ID
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_at: Optional[datetime] = None
    last_message_preview: Optional[str] = None
    message_count: int = 0
    latest_artifact_ref: Optional[dict] = None
    active_document: Optional[dict] = None
    active_document_id: Optional[str] = None
    document_count: int = 0
    active_run: Optional[dict] = None
    scheduled_unread: bool = False
    last_scheduled_run: Optional[dict] = None
    pending_approval_count: int = 0
    execution_location: str = "server"
    runtime_preset_id: str = "askai-enterprise"
    model_instance_id: Optional[str] = None
    code_project: Optional[dict] = None
    # Pinned by todo 9: the detail response captures the viewer's access and
    # the active-participant count (owners never hold a participant row).
    access: str = "owner"
    owner_user_id: str = ""
    participant_count: int = 0
    # 046 FR-011: 项目维度分组键。必须在 SessionSummary 上显式声明，否则
    # list_sessions/search_sessions 的 `SessionSummary(**_serialize_session_summary(doc))`
    # 会因模型缺字段把 project_id 剥离，前端收不到归属 → 会话被误归「默认工作区」。
    project_id: str = "default"
    # 侧边栏扩展项：置顶时间戳（null/缺省 = 未置顶）。
    pinned_at: Optional[datetime] = None
    # 侧边栏扩展项：是否已归档。
    archived: bool = False


class SessionDetail(SessionSummary):
    messages: List[MessageIn] = Field(default_factory=list)
    live_cursor: str = ""


class SessionSearchResult(SessionSummary):
    match_type: str = "message"
    snippets: List[str] = Field(default_factory=list)
    matched_message_count: int = 0


class MessageAppend(BaseModel):
    user_id: str = Field(..., description="User ID from login")
    tenant_id: Optional[str] = Field(None, validation_alias=AliasChoices("tenantId", "tenant_id"), description="Tenant / main account ID")
    messages: List[MessageIn] = Field(..., max_length=MAX_SESSION_APPEND_MESSAGES, description="Messages to append")


class SessionUpdate(BaseModel):
    user_id: str = Field(..., description="User ID from login")
    tenant_id: Optional[str] = Field(None, validation_alias=AliasChoices("tenantId", "tenant_id"), description="Tenant / main account ID")
    title: str = Field(..., min_length=1, max_length=160, description="Session title")


class SessionFlagUpdate(BaseModel):
    """侧边栏扩展项：置顶 / 归档 的开关载荷。"""
    user_id: str = Field(..., description="User ID from login")
    tenant_id: Optional[str] = Field(None, validation_alias=AliasChoices("tenantId", "tenant_id"), description="Tenant / main account ID")
    pinned: Optional[bool] = Field(None, description="置顶开关（pin 端点使用）")
    archived: Optional[bool] = Field(None, description="归档开关（archive 端点使用）")


class SessionFork(BaseModel):
    """分叉会话：以源会话的消息为副本创建一个新会话。"""
    user_id: str = Field(..., description="User ID from login")
    tenant_id: Optional[str] = Field(None, validation_alias=AliasChoices("tenantId", "tenant_id"), description="Tenant / main account ID")
    title: Optional[str] = Field(None, min_length=1, max_length=160, description="新会话标题（缺省为「原标题 - 副本」）")


class ApiResponse(BaseModel):
    code: int = 0
    message: str | None = None
    data: object | None = None


def _serialize_session(doc: dict, *, access: str = "owner", participant_count: int = 0) -> dict:
    return {
        "id": str(doc.get("_id")),
        "user_id": doc.get("user_id"),
        "access": access,
        "owner_user_id": doc.get("user_id"),
        "participant_count": participant_count,
        "tenant_id": resolve_tenant_id(doc.get("tenant_id")),
        "title": doc.get("title"),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
        "last_message_at": doc.get("last_message_at"),
        "last_message_preview": doc.get("last_message_preview"),
        "message_count": doc.get("message_count", 0),
        "latest_artifact_ref": doc.get("latest_artifact_ref"),
        "active_document": doc.get("active_document"),
        "active_document_id": doc.get("active_document_id"),
        "document_count": len(list(doc.get("document_registry") or [])),
        "active_run": doc.get("active_run"),
        "scheduled_unread": bool(doc.get("scheduled_unread")),
        "last_scheduled_run": doc.get("last_scheduled_run"),
        "pending_approval_count": int(doc.get("pending_approval_count") or 0),
        "execution_location": str(doc.get("execution_location") or "server"),
        "runtime_preset_id": str(doc.get("runtime_preset_id") or "askai-enterprise"),
        "model_instance_id": str(doc.get("model_instance_id") or "") or None,
        "code_project": doc.get("code_project"),
        "project_id": str(doc.get("project_id") or "").strip() or str(
            (doc.get("code_project") or {}).get("workspace_id") or ""
        ).strip() or "default",
        "pinned_at": doc.get("pinned_at"),
        "archived": bool(doc.get("archived")),
    }


def _serialize_session_summary(doc: dict) -> dict:
    # Lightweight payload for sidebar history list; avoid returning large active_document content.
    return {
        "id": str(doc.get("_id")),
        "user_id": doc.get("user_id"),
        "tenant_id": resolve_tenant_id(doc.get("tenant_id")),
        "title": doc.get("title"),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
        "last_message_at": doc.get("last_message_at"),
        "last_message_preview": doc.get("last_message_preview"),
        "message_count": doc.get("message_count", 0),
        "latest_artifact_ref": doc.get("latest_artifact_ref"),
        "active_document": None,
        "active_document_id": doc.get("active_document_id"),
        "document_count": int(doc.get("document_count") or 0),
        "active_run": doc.get("active_run"),
        "scheduled_unread": bool(doc.get("scheduled_unread")),
        "last_scheduled_run": doc.get("last_scheduled_run"),
        "pending_approval_count": int(doc.get("pending_approval_count") or 0),
        "execution_location": str(doc.get("execution_location") or "server"),
        "runtime_preset_id": str(doc.get("runtime_preset_id") or "askai-enterprise"),
        "model_instance_id": str(doc.get("model_instance_id") or "") or None,
        "code_project": doc.get("code_project"),
        # 046 FR-011: 迁移期读侧兼容 —— project_id 优先，回退 code_project.workspace_id，最终落 "default"。
        # TODO(046-P2-cleanup): 回填完成后移除 workspace_id 回退，仅保留 project_id。
        "project_id": str(doc.get("project_id") or "").strip() or str(
            (doc.get("code_project") or {}).get("workspace_id") or ""
        ).strip() or "default",
        # 侧边栏扩展项：置顶（pinned_at）与归档（archived）状态随行返回，前端据此排序/过滤。
        "pinned_at": doc.get("pinned_at"),
        "archived": bool(doc.get("archived")),
    }


async def _serialize_shared_sessions(
    db: Any,
    documents: List[Dict[str, Any]],
    *,
    tenant_id: str,
    read_cursors: Dict[str, int],
) -> List[dict]:
    # Active non-owner participant rows per session (owners never hold a row),
    # matching the share response's participant_count convention.
    by_id = {str(doc.get("_id")): doc for doc in documents if doc.get("_id") is not None}
    count_by_id: Dict[str, int] = {}
    if by_id:
        pipeline = [
            {"$match": add_tenant_scope(
                {"conversation_id": {"$in": list(by_id)}, "removed_at": None}, tenant_id
            )},
            {"$group": {"_id": "$conversation_id", "count": {"$sum": 1}}},
        ]
        async for row in db.session_participants.aggregate(pipeline):
            count_by_id[str(row.get("_id") or "")] = int(row.get("count") or 0)
    # Unread reference: the session's max message seq. DSH sessions carry
    # next_message_seq — every DSH append mints the message's seq AS the new
    # counter value, so after each append next_message_seq EQUALS the session's
    # max seq and doubles as the unread reference. Legacy sessions never set
    # the field: fall back to the messages' max seq (one indexed aggregation
    # for the legacy subset) so pre-feature sessions still surface unread
    # state instead of silently reading as clear.
    max_seq_by_id: Dict[str, int] = {}
    legacy_ids = [
        doc_id for doc_id, doc in by_id.items() if doc.get("next_message_seq") is None
    ]
    if legacy_ids:
        pipeline = [
            {"$match": {
                "tenant_id": resolve_tenant_id(tenant_id),
                "session_id": {"$in": [to_backend_id(doc_id) for doc_id in legacy_ids]},
            }},
            {"$group": {"_id": "$session_id", "max_seq": {"$max": "$seq"}}},
        ]
        async for row in db.chat_messages.aggregate(pipeline):
            max_seq_by_id[str(row.get("_id") or "")] = int(row.get("max_seq") or 0)
    items: List[dict] = []
    for doc in documents:
        doc_id = str(doc.get("_id"))
        next_seq = doc.get("next_message_seq")
        max_seq = int(next_seq or 0) if next_seq is not None else max_seq_by_id.get(doc_id, 0)
        item = _serialize_session(
            doc,
            access="shared",
            participant_count=count_by_id.get(doc_id, 0),
        )
        # shared_unread: the viewer's last_read_seq vs the session's max seq.
        # The owner's scheduled_unread (serialized as-is above) is untouched —
        # the participant cursor never writes the session doc.
        item["shared_unread"] = bool(int(read_cursors.get(doc_id) or 0) < max_seq)
        items.append(item)
    return items


async def _attach_pending_approval_counts(
    db: Any,
    documents: List[Dict[str, Any]],
    *,
    tenant_id: str,
    user_id: str,
) -> None:
    by_id = {str(doc.get("_id")): doc for doc in documents if doc.get("_id") is not None}
    if not by_id:
        return
    pipeline = [
        {"$match": {
            "tenant_id": resolve_tenant_id(tenant_id),
            "user_id": str(user_id),
            "conversation_id": {"$in": list(by_id)},
            "status": "pending",
        }},
        {"$group": {"_id": "$conversation_id", "count": {"$sum": 1}}},
    ]
    async for row in db.enterprise_tool_approvals.aggregate(pipeline):
        target = by_id.get(str(row.get("_id") or ""))
        if target is not None:
            target["pending_approval_count"] = int(row.get("count") or 0)


def _build_match_snippet(text: str, query: str, radius: int = 72) -> str:
    source = str(text or "").strip()
    needle = str(query or "").strip()
    if not source:
        return ""
    if not needle:
        return source[: radius * 2].strip()
    lower_source = source.lower()
    lower_needle = needle.lower()
    idx = lower_source.find(lower_needle)
    if idx < 0:
        return source[: radius * 2].strip()
    start = max(0, idx - radius)
    end = min(len(source), idx + len(needle) + radius)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(source) else ""
    return f"{prefix}{source[start:end].strip()}{suffix}"


async def _next_seq(db, session_id: str, user_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> int:
    last = await db.chat_messages.find_one(
        add_tenant_scope({"session_id": session_id, "user_id": str(user_id)}, tenant_id),
        sort=[("seq", -1), ("created_at", -1)],
    )
    if not last:
        return 1
    try:
        return int(last.get("seq") or 0) + 1
    except Exception as exc:
        log_print(f"[api.endpoints.sessions] silent exception caught: {exc}", flush=True)
        return 1


def _extract_latest_artifact_ref_from_messages(messages: List[MessageIn]) -> Optional[Dict[str, Any]]:
    for m in reversed(messages or []):
        docs = list(m.documents or [])
        if not docs:
            continue
        md_doc = next((d for d in docs if isinstance(d, dict) and str(d.get("type") or "").lower() in {"md", "markdown"}), None)
        target = md_doc or next((d for d in docs if isinstance(d, dict) and d.get("object_path")), None)
        if not isinstance(target, dict):
            continue
        object_path = str(target.get("object_path") or "").strip()
        url = str(target.get("url") or "").strip()
        if not object_path and not url:
            continue
        return {
            "type": str(target.get("type") or ""),
            "object_path": object_path,
            "url": url,
            "filename": str(target.get("filename") or ""),
            "title": str(target.get("title") or ""),
            "updated_at": datetime.now(tz=timezone.utc),
        }
    return None


def _looks_like_document_message(message: MessageIn) -> bool:
    if str(message.role or "").strip().lower() != "assistant":
        return False
    content = str(message.content or "").strip()
    docs = list(message.documents or [])
    return bool(len(content) >= 180 or docs)


def _looks_like_reader_facing_document_content(content: str) -> bool:
    text = str(content or "").strip()
    if len(text) < 120:
        return False
    lines = [line.strip() for line in text.splitlines() if str(line or "").strip()]
    if not lines:
        return False
    has_heading = any(line.startswith("#") or (line.startswith("**") and line.endswith("**")) for line in lines[:12])
    has_paragraph = any(len(line) >= 40 and not line.startswith("![") for line in lines)
    return has_paragraph and (has_heading or len(lines) >= 3)


def _derive_document_title(content: str, docs: List[dict]) -> str:
    for doc in list(docs or []):
        if not isinstance(doc, dict):
            continue
        title = str(doc.get("title") or doc.get("filename") or doc.get("name") or "").strip()
        if title:
            return title[:160]
    text = str(content or "").strip()
    if not text:
        return ""
    first = next((line.strip() for line in text.splitlines() if str(line or "").strip()), "")
    first = first.lstrip("#").strip().strip("*").strip()
    return first[:160]


def _build_active_document_from_messages(
    messages: List[MessageIn],
    *,
    previous_active: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    latest = next((m for m in reversed(list(messages or [])) if _looks_like_document_message(m)), None)
    if latest is None:
        return previous_active
    previous = dict(previous_active or {})
    previous_id = str(previous.get("document_id") or "").strip()
    previous_version = int(previous.get("version") or 0)
    content = str(latest.content or "").strip()
    if not _looks_like_reader_facing_document_content(content):
        return previous_active
    docs = [dict(d) for d in list(latest.documents or []) if isinstance(d, dict)]
    md_doc = next((d for d in docs if str(d.get("type") or "").strip().lower() in {"md", "markdown"}), None)
    target = md_doc or next((d for d in docs if d.get("object_path") or d.get("url")), None) or {}
    return {
        "document_id": previous_id or f"doc_{uuid4().hex[:12]}",
        "version": previous_version + 1 if previous_id else 1,
        "title": _derive_document_title(content, docs),
        "content": content,
        "content_preview": content[:1200],
        "type": str(target.get("type") or "markdown").strip() or "markdown",
        "object_path": str(target.get("object_path") or "").strip(),
        "url": str(target.get("url") or "").strip(),
        "updated_at": datetime.now(tz=timezone.utc),
    }


def _make_version_entry(doc: Dict[str, Any], version: int) -> Dict[str, Any]:
    return {
        "version": int(version or 1),
        "title": str(doc.get("title") or "").strip(),
        "content": str(doc.get("content") or "").strip(),
        "content_preview": str(doc.get("content_preview") or "")[:600],
        "updated_at": doc.get("updated_at") or datetime.now(tz=timezone.utc),
        "object_path": str(doc.get("object_path") or "").strip(),
        "url": str(doc.get("url") or "").strip(),
        "type": str(doc.get("type") or "markdown").strip() or "markdown",
    }


async def _latest_user_request_from_db(db, session_id: str, user_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> str:
    row = await db.chat_messages.find_one(
        add_tenant_scope({"session_id": session_id, "user_id": str(user_id), "role": "user"}, tenant_id),
        sort=[("seq", -1), ("created_at", -1)],
    )
    return str((row or {}).get("content") or "").strip()


async def _resolve_document_registry_update(
    *,
    latest_user_request: str,
    latest_document: Dict[str, Any],
    previous_registry: List[Dict[str, Any]],
    previous_active_id: str,
) -> Dict[str, Any]:
    doc = dict(latest_document or {})
    registry = [dict(item) for item in list(previous_registry or []) if isinstance(item, dict)]
    if not doc:
        return {"registry": registry, "active_document_id": previous_active_id}
    if not _looks_like_reader_facing_document_content(str(doc.get("content") or "")):
        return {"registry": registry, "active_document_id": previous_active_id}
    if not registry:
        doc_id = str(doc.get("document_id") or f"doc_{uuid4().hex[:12]}").strip()
        doc["document_id"] = doc_id
        doc["version"] = 1
        doc["versions"] = [_make_version_entry(doc, 1)]
        return {"registry": [doc], "active_document_id": doc_id}

    payload = {
        "latest_user_request": str(latest_user_request or "").strip(),
        "latest_document_preview": str(doc.get("content_preview") or doc.get("content") or "")[:1200],
        "active_document_id": str(previous_active_id or "").strip(),
        "candidates": [
            {
                "document_id": str(item.get("document_id") or "").strip(),
                "title": str(item.get("title") or "").strip(),
                "version": int(item.get("version") or 0),
                "content_preview": str(item.get("content_preview") or "")[:600],
            }
            for item in registry[-8:]
        ],
    }
    system = (
        "You maintain a session-level document registry.\n"
        "Return strict JSON only with fields:\n"
        "{\"action\":\"update_existing|create_new\","
        "\"target_document_id\":\"doc_xxx|NEW\","
        "\"reason\":\"...\"}\n"
        "Guidance:\n"
        "- update_existing: the latest assistant document is a new version or incremental update of an existing document.\n"
        "- create_new: the latest assistant document is a distinct new document topic/deliverable.\n"
        "- Prefer update_existing for revisions, exports, added images, retitles, compressions, or section patches of an existing document.\n"
        "- Prefer create_new only when the user clearly started a different document topic."
    )
    action = "update_existing"
    target_document_id = str(previous_active_id or "").strip() or "NEW"
    try:
        llm = get_llm_client(streaming=False, stage="intent_routing")
        resp = await llm.ainvoke(
            [Message(role=Role.SYSTEM, content=system), Message(role=Role.USER, content=str(payload).replace("'", '"'))]
        )
        raw = str(getattr(resp, "content", "") or "").strip()
        data = raw.replace("```json", "").replace("```", "").strip()
        import json as _json
        parsed = _json.loads(data)
        action = str(parsed.get("action") or action).strip()
        target_document_id = str(parsed.get("target_document_id") or target_document_id).strip() or target_document_id
    except Exception as exc:
        log_print(f"[sessions] intent routing LLM failed: {exc}", flush=True)

    if action == "create_new" or target_document_id == "NEW":
        doc_id = f"doc_{uuid4().hex[:12]}"
        doc["document_id"] = doc_id
        doc["version"] = 1
        doc["versions"] = [_make_version_entry(doc, 1)]
        registry.append(doc)
        return {"registry": registry[-12:], "active_document_id": doc_id}

    matched = False
    for idx, item in enumerate(registry):
        if str(item.get("document_id") or "").strip() != target_document_id:
            continue
        updated = dict(item)
        updated.update(doc)
        updated["document_id"] = target_document_id
        updated["version"] = int(item.get("version") or 0) + 1
        prev_versions = [dict(v) for v in list(item.get("versions") or []) if isinstance(v, dict)]
        prev_versions.append(_make_version_entry(updated, int(updated["version"])))
        updated["versions"] = prev_versions[-12:]
        registry[idx] = updated
        matched = True
        break
    if not matched:
        doc["document_id"] = target_document_id
        doc["version"] = 1
        doc["versions"] = [_make_version_entry(doc, 1)]
        registry.append(doc)
    return {"registry": registry[-12:], "active_document_id": target_document_id}


def _clean_message_images_for_storage(images: Optional[List[Any]]) -> List[Dict[str, Any]]:
    if not images:
        return []
    cleaned = []
    for img in images:
        item = img.model_dump() if hasattr(img, "model_dump") else dict(img)
        # Drop volatile signature
        item.pop("signed_url", None)
        # Strip query parameters from the main URL to store only the raw path
        url = item.get("url")
        if url and "?" in url:
            item["url"] = url.split("?")[0]
        cleaned.append(item)
    return cleaned


def _build_context_summary_from_messages(rows: List[Dict[str, Any]]) -> str:
    return context_compactor.heuristic_summary(rows)


async def _maybe_compact_session_messages(db, *, session_id: str, user_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> None:
    cursor = db.chat_messages.find(
        add_tenant_scope({
            "session_id": session_id,
            "user_id": str(user_id),
            "message_type": {"$ne": "context_summary"},
            "compacted": {"$ne": True},
        }, tenant_id)
    ).sort("seq", 1)
    rows = await cursor.to_list(length=1000)
    if len(rows) <= COMPACTION_TRIGGER_MESSAGES:
        return
    to_compact = rows[:-COMPACTION_KEEP_RECENT]
    if not to_compact:
        return
    compaction_id = f"cmp_{uuid4().hex[:12]}"
    compaction = await context_compactor.compact_messages(
        to_compact,
        output_spec={"user_id": str(user_id), "tenant_id": resolve_tenant_id(tenant_id), "session_id": str(session_id)},
    )
    summary_text = compaction.summary or _build_context_summary_from_messages(to_compact)
    if compaction.memories:
        await project_memory_service.upsert_memories(
            user_id=str(user_id),
            tenant_id=resolve_tenant_id(tenant_id),
            project_id="default",
            memories=compaction.memories,
            source=f"session_compaction:{compaction_id}",
        )
    ids = [r.get("_id") for r in to_compact if r.get("_id")]
    if ids:
        await db.chat_messages.update_many(
            {"_id": {"$in": ids}},
            {"$set": {"compacted": True, "compaction_id": compaction_id, "compacted_at": datetime.now(tz=timezone.utc)}},
        )
    start_seq = int(to_compact[0].get("seq") or 0)
    end_seq = int(to_compact[-1].get("seq") or 0)
    next_seq = await _next_seq(db, session_id, user_id, tenant_id)
    await db.chat_messages.insert_one(
        {
            "session_id": session_id,
            "user_id": str(user_id),
            "tenant_id": resolve_tenant_id(tenant_id),
            "role": "system",
            "content": summary_text,
            "plan": None,
            "progress": None,
            "documents": [],
            "images": [],
            "created_at": datetime.now(tz=timezone.utc),
            "seq": next_seq,
            "message_type": "context_summary",
            "summary_source": compaction.source,
            "compacted": False,
            "compaction_id": compaction_id,
            "covers": {"start_seq": start_seq, "end_seq": end_seq},
        }
    )
    await db.chat_sessions.update_one(
        {"_id": session_id},
        {"$set": {"last_compaction_at": datetime.now(tz=timezone.utc), "latest_compaction_id": compaction_id}},
    )


async def _bind_session_employee(
    session_doc: dict,
    *,
    user_id: str,
    tenant_id: str,
    employee_id: str,
) -> dict:
    """051 FR-003 兼容包装：物化员工档案快照并内嵌会话文档。

    实现已抽到 ``app.employees.session_binding``（2026-11-19 D1/D2 修复：
    ``POST /sessions`` 与 ``POST /chat`` 新会话共用同一份校验/物化/写回）。
    员工不可用（不存在 / 软删 / 非 active / 引用失效 / 跨租户 / 不可见）一律
    fail-closed 拒绝并落 001 审计。
    """
    try:
        return await bind_employee_to_session(
            session_doc=session_doc,
            user_id=user_id,
            tenant_id=tenant_id,
            employee_id=employee_id,
        )
    except EmployeeBindError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/sessions", response_model=ApiResponse)
async def create_session(
    payload: SessionCreate,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    # 051 FR-003 / D2 修复（2026-11-19）：员工校验先于落库——不可用员工直接
    # 4xx 返回，不再留下「会话已建但绑定失败」的孤儿会话。
    resolved_profile = None
    if payload.employee_id:
        try:
            resolved_profile = await resolve_bindable_employee(
                tenant_id=tenant_id,
                user_id=user_id,
                employee_id=str(payload.employee_id),
            )
        except EmployeeBindError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    session_doc = await session_persistence_service.create_session(
        user_id=user_id,
        tenant_id=tenant_id,
        title=payload.title or "New Chat",
        messages=payload.messages or [],
    )
    # 声明 employee_id 时物化档案快照注入会话（边界/知识库/记忆/模型）。
    # 未声明路径零改动；员工不可用（不存在/软删/非 active/引用失效/跨租户）fail-closed。
    if resolved_profile is not None:
        session_doc = await bind_employee_to_session(
            session_doc=session_doc,
            user_id=user_id,
            tenant_id=tenant_id,
            employee_id=str(payload.employee_id),
            profile=resolved_profile,
        )
    # 066 FR-005：新建会话时把"我的默认"物化为本会话基线；物化失败不影响建会话。
    await materialize_quietly(
        tenant_id=tenant_id,
        user_id=user_id,
        session_id=str(session_doc.get("_id") or ""),
    )
    return ApiResponse(code=0, message="success", data=_serialize_session(session_doc))


@router.get("/sessions", response_model=ApiResponse)
async def list_sessions(
    user_id: str = Query(..., alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    scope: str = Query("owner"),
    paged: bool = Query(False),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_SESSION_LIST_OFFSET),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    t0 = time.perf_counter()
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=user_id, claimed_tenant_id=tenant_id
    )
    # Anything other than an exact "shared" resolves to the owner scope (pinned
    # decision: the endpoint's lenient Query style has no strict validation).
    shared_scope = str(scope or "").strip() == "shared"
    log_print(
        "[perf][sessions] list_sessions:start user_id=%s tenant_id=%s scope=%s paged=%s limit=%s offset=%s"
        % (str(user_id), resolve_tenant_id(tenant_id), scope, bool(paged), int(limit), int(offset)),
        flush=True,
    )
    db = get_db()
    projection = {
        "user_id": 1,
        "tenant_id": 1,
        "title": 1,
        "created_at": 1,
        "updated_at": 1,
        "last_message_at": 1,
        "last_message_preview": 1,
        "message_count": 1,
        "latest_artifact_ref": 1,
        "active_document_id": 1,
        "document_count": 1,
        "active_run": 1,
        "scheduled_unread": 1,
        "last_scheduled_run": 1,
        # 046 FR-011: 项目维度分组键与会话工作区绑定必须随行返回；遗漏会令
        # _serialize_session_summary 的 project_id 回退链落到 "default"，
        # 导致「增加会话到项目」的新会话在侧边栏被误归到默认工作区。
        "execution_location": 1,
        "runtime_preset_id": 1,
        "model_instance_id": 1,
        "code_project": 1,
        "project_id": 1,
        # 侧边栏扩展项：置顶 / 归档状态随行返回。
        "pinned_at": 1,
        "archived": 1,
    }
    if shared_scope:
        participants = SessionParticipantsRepository(db)
        conversation_ids: List[str] = []
        read_cursors: Dict[str, int] = {}
        batch_size = 100
        batch_offset = 0
        while True:
            rows = await participants.list_for_user(
                resolve_tenant_id(tenant_id), user_id=str(user_id), limit=batch_size, offset=batch_offset
            )
            conversation_ids.extend(
                str(row.get("conversation_id")) for row in rows if row.get("conversation_id")
            )
            if len(conversation_ids) > MAX_SHARED_SESSION_PARTICIPANTS:
                raise HTTPException(status_code=413, detail="shared_session_list_too_large")
            read_cursors.update(
                {
                    str(row.get("conversation_id")): int(row.get("last_read_seq") or 0)
                    for row in rows
                    if row.get("conversation_id")
                }
            )
            if len(rows) < batch_size:
                break
            batch_offset += batch_size
        base_cursor = (
            db.chat_sessions.find(
                add_tenant_scope({"_id": {"$in": [to_backend_id(cid) for cid in conversation_ids]}}, tenant_id),
                {**projection, "next_message_seq": 1},
            )
            .sort([("updated_at", -1), ("_id", -1)])
        )
    else:
        base_cursor = (
            db.chat_sessions.find(add_tenant_scope({"user_id": str(user_id)}, tenant_id), projection)
            .sort([("updated_at", -1), ("_id", -1)])
            .hint([("user_id", 1), ("updated_at", -1), ("_id", -1)])
        )

    if not paged:
        documents = []
        async for doc in base_cursor.limit(MAX_UNPAGED_SESSIONS + 1):
            documents.append(doc)
            if len(documents) > MAX_UNPAGED_SESSIONS:
                raise HTTPException(status_code=413, detail="session_list_requires_pagination")
        await _attach_pending_approval_counts(
            db, documents, tenant_id=tenant_id, user_id=user_id
        )
        await attach_session_runtime_contexts(
            db, documents, tenant_id=tenant_id, user_id=user_id
        )
        if shared_scope:
            sessions = await _serialize_shared_sessions(
                db, documents, tenant_id=tenant_id, read_cursors=read_cursors
            )
        else:
            sessions = [SessionSummary(**_serialize_session_summary(doc)) for doc in documents]
        duration_ms = int((time.perf_counter() - t0) * 1000)
        log_print(
            "[perf][sessions] list_sessions:done user_id=%s tenant_id=%s paged=false count=%s duration_ms=%s"
            % (str(user_id), resolve_tenant_id(tenant_id), len(sessions), duration_ms),
            flush=True,
        )
        return ApiResponse(code=0, message="success", data=sessions)

    cursor = base_cursor.skip(offset).limit(limit + 1)
    documents = []
    async for doc in cursor:
        documents.append(doc)
    has_more = len(documents) > limit
    if has_more:
        documents = documents[:limit]
    await _attach_pending_approval_counts(
        db, documents, tenant_id=tenant_id, user_id=user_id
    )
    await attach_session_runtime_contexts(
        db, documents, tenant_id=tenant_id, user_id=user_id
    )
    if shared_scope:
        sessions = await _serialize_shared_sessions(
            db, documents, tenant_id=tenant_id, read_cursors=read_cursors
        )
    else:
        sessions = [SessionSummary(**_serialize_session_summary(doc)) for doc in documents]
    duration_ms = int((time.perf_counter() - t0) * 1000)
    log_print(
        "[perf][sessions] list_sessions:done user_id=%s tenant_id=%s paged=true count=%s has_more=%s duration_ms=%s"
        % (str(user_id), resolve_tenant_id(tenant_id), len(sessions), bool(has_more), duration_ms),
        flush=True,
    )
    return ApiResponse(
        code=0,
        message="success",
        data={
            "items": sessions,
            "offset": offset,
            "limit": limit,
            "has_more": has_more,
        },
    )


@router.get("/sessions/search", response_model=ApiResponse)
async def search_sessions(
    user_id: str = Query(..., alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=MAX_SESSION_SEARCH_OFFSET),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    db = get_db()
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=user_id, claimed_tenant_id=tenant_id
    )
    query_text = str(q or "").strip()
    if not query_text:
        return ApiResponse(
            code=0,
            message="success",
            data={"items": [], "offset": offset, "limit": limit, "has_more": False},
        )

    regex = re.compile(re.escape(query_text), re.IGNORECASE)
    projection = {
        "user_id": 1,
        "tenant_id": 1,
        "title": 1,
        "created_at": 1,
        "updated_at": 1,
        "last_message_at": 1,
        "last_message_preview": 1,
        "message_count": 1,
        "latest_artifact_ref": 1,
        "active_document_id": 1,
        "document_count": 1,
        "active_run": 1,
        "scheduled_unread": 1,
        "last_scheduled_run": 1,
        # 046 FR-011: 项目维度分组键与会话工作区绑定必须随行返回；遗漏会令
        # _serialize_session_summary 的 project_id 回退链落到 "default"，
        # 导致「增加会话到项目」的新会话在侧边栏被误归到默认工作区。
        "execution_location": 1,
        "runtime_preset_id": 1,
        "model_instance_id": 1,
        "code_project": 1,
        "project_id": 1,
        # 侧边栏扩展项：置顶 / 归档状态随行返回。
        "pinned_at": 1,
        "archived": 1,
    }

    candidates: Dict[str, Dict[str, Any]] = {}

    async for doc in db.chat_sessions.find(
        add_tenant_scope({
            "user_id": str(user_id),
            "$or": [
                {"title": {"$regex": regex}},
                {"last_message_preview": {"$regex": regex}},
            ],
        }, tenant_id),
        projection,
    ).sort("updated_at", -1).limit(max(limit * 4, 40)):
        sid = str(doc.get("_id"))
        snippets: List[str] = []
        match_type = "title"
        score = 120
        title = str(doc.get("title") or "")
        preview = str(doc.get("last_message_preview") or "")
        if query_text.lower() in title.lower():
            snippets.append(_build_match_snippet(title, query_text, radius=36))
        elif preview:
            snippets.append(_build_match_snippet(preview, query_text))
            match_type = "preview"
            score = 80
        candidates[sid] = {
            "session": doc,
            "snippets": snippets[:3],
            "match_type": match_type,
            "matched_message_count": 0,
            "score": score,
        }

    message_limit = max((offset + limit) * 12, 120)
    async for msg in db.chat_messages.find(
        add_tenant_scope({
            "user_id": str(user_id),
            "message_type": {"$ne": "context_summary"},
            "content": {"$regex": regex},
        }, tenant_id),
        {
            "session_id": 1,
            "content": 1,
            "created_at": 1,
        },
    ).sort("created_at", -1).limit(message_limit):
        raw_session_id = msg.get("session_id")
        if not raw_session_id:
            continue
        sid = str(raw_session_id)
        entry = candidates.get(sid)
        if entry is None:
            session_doc = await db.chat_sessions.find_one(
                add_tenant_scope({"_id": raw_session_id, "user_id": str(user_id)}, tenant_id),
                projection,
            )
            if not session_doc:
                continue
            entry = {
                "session": session_doc,
                "snippets": [],
                "match_type": "message",
                "matched_message_count": 0,
                "score": 0,
            }
            candidates[sid] = entry
        entry["matched_message_count"] = int(entry.get("matched_message_count") or 0) + 1
        snippets = list(entry.get("snippets") or [])
        snippet = _build_match_snippet(str(msg.get("content") or ""), query_text)
        if snippet and snippet not in snippets and len(snippets) < 3:
            snippets.append(snippet)
        entry["snippets"] = snippets
        if entry.get("match_type") not in {"title", "preview"}:
            entry["match_type"] = "message"
        entry["score"] = int(entry.get("score") or 0) + (60 if entry["matched_message_count"] == 1 else 10)

    ordered = sorted(
        candidates.values(),
        key=lambda item: (
            int(item.get("score") or 0),
            item.get("session", {}).get("updated_at") or datetime.min,
        ),
        reverse=True,
    )
    paged = ordered[offset : offset + limit + 1]
    has_more = len(paged) > limit
    if has_more:
        paged = paged[:limit]

    await _attach_pending_approval_counts(
        db,
        [item.get("session") or {} for item in paged],
        tenant_id=tenant_id,
        user_id=user_id,
    )
    await attach_session_runtime_contexts(
        db,
        [item.get("session") or {} for item in paged],
        tenant_id=tenant_id,
        user_id=user_id,
    )

    items = []
    for item in paged:
        session_doc = item.get("session") or {}
        payload = _serialize_session_summary(session_doc)
        payload["match_type"] = str(item.get("match_type") or "message")
        payload["snippets"] = list(item.get("snippets") or [])[:3]
        payload["matched_message_count"] = int(item.get("matched_message_count") or 0)
        items.append(SessionSearchResult(**payload))

    return ApiResponse(
        code=0,
        message="success",
        data={
            "items": items,
            "offset": offset,
            "limit": limit,
            "has_more": has_more,
        },
    )


@router.get("/sessions/{session_id}", response_model=ApiResponse)
async def get_session(
    session_id: str,
    user_id: str = Query(..., alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    include_context_summary: bool = Query(False, alias="includeContextSummary"),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    db = get_db()
    try:
        oid = to_backend_id_strict(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc

    user_id, tenant_id = await _authorized_scope(
        authorization,
        claimed_user_id=user_id,
        claimed_tenant_id=tenant_id,
    )
    # Membership authorization. Every caller who cannot see the session — a
    # non-member, a removed participant, a cross-tenant id — receives 404,
    # never 403: the session's existence is not disclosed (todo 4's pinned
    # status mapping).
    session_doc = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid}, tenant_id))
    if session_doc is None:
        raise HTTPException(status_code=404, detail="Session not found")
    participants = SessionParticipantsRepository(db)
    if str(session_doc.get("user_id") or "") == user_id:
        role = "owner"
    elif await participants.is_member(str(oid), tenant_id=tenant_id, user_id=user_id):
        role = "participant"
    else:
        raise HTTPException(status_code=404, detail="Session not found")
    await _attach_pending_approval_counts(
        db, [session_doc], tenant_id=tenant_id, user_id=user_id
    )
    await attach_session_runtime_contexts(
        db, [session_doc], tenant_id=tenant_id, user_id=user_id
    )

    messages = []
    # Session-scoped read (todo 6): deliberately no viewer filter — the
    # (tenant_id, session_id) query is served by the unique_main_session_seq
    # index and every member reads the full thread.
    query: Dict[str, Any] = {
        "session_id": oid,
    }
    query = add_tenant_scope(query, tenant_id)
    if not include_context_summary:
        # Frontend should display original dialogue turns only.
        # Context summaries are runtime-only compression artifacts.
        query["message_type"] = {"$ne": "context_summary"}

    # Todo 5: durably backfill seq ordinals onto wholly-legacy sessions before
    # reading (a MIXED session is left untouched and degrades below).
    conversations = ConversationRepository(db)
    await conversations.backfill_message_sequences(tenant_id, str(oid))

    uploader: Optional[AliyunOSSUploader] = None

    def _sign_oss_paths_in_events(events: Any, uploader_obj: AliyunOSSUploader) -> None:
        """Walk persisted execution events and attach a fresh signed_url to
        every ``{"_oss_object_path": "..."}`` descriptor so the frontend can
        display screenshots from historical sessions. In-place mutation."""
        if isinstance(events, dict):
            op = events.get("_oss_object_path")
            if isinstance(op, str) and op:
                try:
                    events["signed_url"] = uploader_obj.sign_url(op)
                except Exception as exc:
                    log_print(f"[sessions] failed to sign event screenshot {op}: {exc}", flush=True)
            for v in events.values():
                if isinstance(v, (dict, list)):
                    _sign_oss_paths_in_events(v, uploader_obj)
        elif isinstance(events, list):
            for item in events:
                if isinstance(item, (dict, list)):
                    _sign_oss_paths_in_events(item, uploader_obj)

    # Prefer finalized V3 logs. Older records are imported at this read boundary
    # so the client still receives one V3 contract.
    exec_events_by_msg_id: Dict[str, list] = {}
    try:
        from app.historical.legacy_execution_logs import LegacyExecutionLogStore
        from app.infrastructure.execution_events.persistence import ExecutionV3Store
        exec_store = LegacyExecutionLogStore(db)
        exec_events_by_msg_id = await exec_store.get_events_for_session(str(oid), tenant_id=tenant_id)
        v3_events = await ExecutionV3Store(db).get_events_for_session(str(oid), tenant_id=tenant_id)
        for message_id, events in v3_events.items():
            exec_events_by_msg_id[message_id] = events
    except Exception as exc:
        log_print(f"[sessions] execution_events fetch failed: {exc}", flush=True)

    messages_rows: list[dict[str, Any]] = [row async for row in db.chat_messages.find(query).sort("seq", 1)]
    authors = await resolve_author_projections(
        db,
        tenant_id=tenant_id,
        user_ids=[
            str(row.get("user_id") or "")
            for row in messages_rows
            if str(row.get("role") or "") == "user"
        ],
    )
    messages: list[MessageIn] = []
    for msg in messages_rows:
        msg_images = msg.get("images") or []
        content = msg.get("content") or ""

        has_refreshable_content = bool(content and ("![" in content or "<img" in content or "http" in content))
        if msg_images or has_refreshable_content:
            if uploader is None:
                uploader = AliyunOSSUploader()

            # Re-sign specific images in the 'images' field
            for img in msg_images:
                if isinstance(img, dict) and img.get("object_path"):
                    try:
                        img["signed_url"] = uploader.sign_url(img["object_path"])
                    except Exception as e:
                        log_print(f"[sessions] Failed to re-sign image {img['object_path']}: {e}")

            # Refresh file URLs embedded in markdown when the active backend requires it.
            if content:
                content = uploader.refresh_markdown_urls(
                    content, allowed_prefix=safe_owner_prefix(user_id)
                )

        msg_id_val = str(msg.get("message_id") or "")
        events_for_msg = exec_events_by_msg_id.get(msg_id_val) if msg_id_val else None
        stored_events_for_msg = msg.get("execution_events") if isinstance(msg.get("execution_events"), list) else None
        if stored_events_for_msg and not events_for_msg:
            events_for_msg = stored_events_for_msg
        if events_for_msg:
            from app.dsh_runtime.steering.projection import initiator, snapshot_rows
            events_for_msg = snapshot_rows(events_for_msg, initiator(msg, user_id), msg.get("steering_drafts"))
            events_for_msg = normalize_execution_history(events_for_msg)

        if events_for_msg:
            if uploader is None:
                try:
                    uploader = AliyunOSSUploader()
                except Exception as exc:
                    log_print(f"[sessions] OSS uploader init failed, screenshots won't be signed: {exc}", flush=True)
                    uploader = None
            if uploader is not None:
                _sign_oss_paths_in_events(events_for_msg, uploader)

        seq_value, row_legacy_key = message_identity(msg)
        row_role = str(msg.get("role") or "")
        row_author = (
            authors.get(str(msg.get("user_id") or "")) if row_role == "user" else None
        )
        messages.append(
            MessageIn(
                role=msg.get("role"),
                content=content,
                user_id=msg.get("user_id"),
                plan=msg.get("plan"),
                progress=msg.get("progress"),
                documents=msg.get("documents"),
                images=msg_images,
                evidence_bundles=msg.get("evidence_bundles"),
                message_id=msg_id_val or None,
                execution_events=events_for_msg or None,
                trigger_source=msg.get("trigger_source"),
                scheduled_job_id=msg.get("scheduled_job_id"),
                scheduled_run_id=msg.get("scheduled_run_id"),
                created_at=msg.get("created_at"),
                seq=seq_value,
                legacy_key=row_legacy_key,
                author=row_author,
            )
        )
    # Pinned by todo 9: the detail response carries the viewer's access
    # ("owner" | "shared") and the active-participant count (todo 4's
    # convention: active non-owner rows; owners never hold a row) -- uniform
    # with the scope=shared list (todo 8).
    participant_rows = await participants.list(str(oid), tenant_id=tenant_id)
    data = _serialize_session(
        session_doc,
        access="owner" if role == "owner" else "shared",
        participant_count=len(participant_rows),
    )
    # Todo 19: an active participant's read advances their read cursor to the
    # session's max seq (set_read_cursor). Owners hold no participant row, and
    # a removed participant 404s above, so the advance is participant-scoped.
    # The max seq comes from the UNFILTERED rows -- the participant has read
    # the full thread, so the context_summary filter below must not stall the
    # cursor. A session with no messages has max seq 0: nothing to advance,
    # and the cursor is never moved backward.
    if role == "participant":
        max_seq = max((int(row.get("seq") or 0) for row in messages_rows), default=0)
        if max_seq > 0:
            await participants.set_read_cursor(
                str(oid), tenant_id=tenant_id, user_id=user_id, last_read_seq=max_seq
            )
    # Todo 5: the authoritative live position, minted with the canonical
    # serializer from durable state only, so a client can always reopen with
    # after=<live_cursor> after a control invalidation.
    active_run = session_doc.get("active_run")
    if not isinstance(active_run, dict):
        active_run = {}
    active_message_id: Optional[str] = None
    active_stream_seq: Optional[int] = None
    active_candidate = str(active_run.get("message_id") or "")
    # MESSAGE_ID_RE imported from session_live via the shared module below.
    from app.dsh_runtime.session_live import MESSAGE_ID_RE

    if (
        active_candidate
        and MESSAGE_ID_RE.match(active_candidate)
        and str(active_run.get("status") or "") not in TERMINAL_TURN_STATUSES
    ):
        active_message_id = active_candidate
        latest_projection = await db[KernelEventRepository.PROJECTIONS].find_one(
            {"tenant_id": tenant_id, "message_id": active_message_id},
            {"stream_seq": 1},
            sort=[("stream_seq", -1)],
        )
        active_stream_seq = int((latest_projection or {}).get("stream_seq") or 0)
    live_cursor = build_live_cursor({
        "v": CURSOR_VERSION,
        "session_id": str(oid),
        "revision": revision_digest(
            session=session_doc, messages=messages_rows, participants=participant_rows
        ),
        "last_message_seq": int(session_doc.get("next_message_seq") or 0),
        "active_message_id": active_message_id,
        "active_stream_seq": active_stream_seq,
    })
    # 022 FR-15（T032 / QF-637）：GET 必须无副作用。原先读取会话详情时会顺手
    # 把 ``scheduled_unread`` 置为 False，属于惰性写语义 —— GET 重放（代理缓存、
    # 浏览器重试）确实会产生数据变更。标记已读拆到显式的
    # ``POST /sessions/{id}/read``（见 :func:`mark_scheduled_read`）。
    return ApiResponse(
        code=0,
        message="success",
        data=SessionDetail(**data, messages=messages, live_cursor=live_cursor).model_dump(),
    )


@router.post("/sessions/{session_id}/read", response_model=ApiResponse)
async def mark_scheduled_read(
    session_id: str,
    user_id: str = Query(..., alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    """显式标记会话的计划任务消息为已读（022 FR-15 / T032）。

    从 ``GET /sessions/{id}`` 拆出的写操作：把 ``scheduled_unread`` 置为 False。
    用 POST 显式声明副作用，前端在用户真正打开会话后再调用。
    """
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc
    actor_user_id, actor_tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(user_id), claimed_tenant_id=tenant_id
    )
    updated = await db.chat_sessions.update_one(
        add_tenant_scope({"_id": oid, "user_id": actor_user_id, "scheduled_unread": True}, actor_tenant_id),
        {"$set": {"scheduled_unread": False, "updated_at": datetime.now(timezone.utc)}},
    )
    return ApiResponse(
        code=0,
        message="success",
        data={"acknowledged": bool(getattr(updated, "modified_count", 0))},
    )


@router.patch("/sessions/{session_id}", response_model=ApiResponse)
async def update_session(
    session_id: str,
    payload: SessionUpdate,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc

    title = str(payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")

    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    result = await db.chat_sessions.update_one(
        add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id),
        {
            "$set": {
                "title": title[:160],
            }
        },
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")

    session_doc = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id))
    if not session_doc:
        raise HTTPException(status_code=404, detail="Session not found")
    return ApiResponse(code=0, message="success", data=SessionSummary(**_serialize_session_summary(session_doc)).model_dump())


@router.patch("/sessions/{session_id}/pin", response_model=ApiResponse)
async def pin_session(
    session_id: str,
    payload: SessionFlagUpdate,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    """置顶 / 取消置顶会话（侧边栏扩展项）。"""
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    now = datetime.now(tz=timezone.utc)
    set_value: Dict[str, Any] = {"pinned_at": now if payload.pinned else None, "updated_at": now}
    result = await db.chat_sessions.update_one(
        add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id),
        {"$set": set_value},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")
    session_doc = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id))
    if not session_doc:
        raise HTTPException(status_code=404, detail="Session not found")
    return ApiResponse(code=0, message="success", data=SessionSummary(**_serialize_session_summary(session_doc)).model_dump())


@router.patch("/sessions/{session_id}/archive", response_model=ApiResponse)
async def archive_session(
    session_id: str,
    payload: SessionFlagUpdate,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    """归档 / 取消归档会话（侧边栏扩展项）。"""
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    now = datetime.now(tz=timezone.utc)
    set_value: Dict[str, Any] = {
        "archived": bool(payload.archived),
        "archived_at": now if payload.archived else None,
        "updated_at": now,
    }
    result = await db.chat_sessions.update_one(
        add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id),
        {"$set": set_value},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")
    session_doc = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id))
    if not session_doc:
        raise HTTPException(status_code=404, detail="Session not found")
    return ApiResponse(code=0, message="success", data=SessionSummary(**_serialize_session_summary(session_doc)).model_dump())


@router.post("/sessions/{session_id}/fork", response_model=ApiResponse)
async def fork_session(
    session_id: str,
    payload: SessionFork,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    """分叉会话：复制源会话及其消息为一份新会话（侧边栏扩展项）。

    会话时间线是硬线性约束（resume 永不 fork），因此「分叉」落地为「以源会话的
    消息副本新建一条独立会话」，而不是在同一会话内产生分支。
    """
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    source = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid, "user_id": user_id}, tenant_id))
    if not source:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = await db.chat_messages.find(
        add_tenant_scope(
            {
                "session_id": oid,
                "user_id": user_id,
                "message_type": {"$ne": "context_summary"},
                "compacted": {"$ne": True},
            },
            tenant_id,
        )
    ).sort("seq", 1).to_list(length=MAX_FORK_MESSAGES + 1)
    if len(messages) > MAX_FORK_MESSAGES:
        raise HTTPException(
            status_code=413,
            detail=f"Session has too many messages to fork (limit {MAX_FORK_MESSAGES})",
        )

    def _to_inbound(m: Any) -> Dict[str, Any]:
        return {
            "role": str(m.get("role") or "user"),
            "content": m.get("content") if m.get("content") is not None else "",
            "documents": m.get("documents"),
            "images": m.get("images"),
            "plan": m.get("plan"),
            "progress": m.get("progress"),
        }

    inbound = [_to_inbound(m) for m in messages]
    new_title = str(payload.title or "").strip() or f"{str(source.get('title') or 'New Chat')} - 副本"
    # 继承源会话的项目归属，分叉仍在同一工作区下。
    project_id = str(source.get("project_id") or "").strip() or str(
        (source.get("code_project") or {}).get("workspace_id") or ""
    ).strip() or "default"
    new_doc = await session_persistence_service.create_session(
        user_id=user_id,
        tenant_id=tenant_id,
        title=new_title[:160],
        messages=inbound,
    )
    # 继承 code_project / project_id 归属（create_session 不接收，落库后回填）。
    patch: Dict[str, Any] = {"project_id": project_id}
    if source.get("code_project"):
        patch["code_project"] = source.get("code_project")
    await db.chat_sessions.update_one(
        add_tenant_scope({"_id": new_doc["_id"], "user_id": user_id}, tenant_id),
        {"$set": patch},
    )
    new_doc["project_id"] = project_id
    if source.get("code_project"):
        new_doc["code_project"] = source.get("code_project")
    return ApiResponse(code=0, message="success", data=_serialize_session(new_doc))


@router.post("/sessions/{session_id}/end", response_model=ApiResponse)
async def end_session(
    session_id: str,
    user_id: str = Query(..., alias="userId"),
    tenant_id: str | None = Query(default=None, alias="tenantId"),
    reason: str = Query(default="user_ended"),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    """End a 002 session → emits the 009 ``SessionEnd`` event (FR-1 / FR-12).

    This is the normal end-of-session seam. It is what drives the 017 tiered
    memory sedimentation; ``delete_session`` is for removal, not for ending.

    Idempotent — ending an already-ended session is a no-op that returns the
    current state without re-triggering sedimentation.
    """
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc

    authorized_user_id, authorized_tenant_id = await _authorized_scope(
        authorization, claimed_user_id=user_id, claimed_tenant_id=tenant_id
    )
    from app.services.session_persistence_service import session_persistence_service

    try:
        session_doc = await session_persistence_service.end_session(
            session_id=str(oid),
            user_id=authorized_user_id,
            tenant_id=authorized_tenant_id,
            reason=reason,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc

    return ApiResponse(
        code=0,
        message="success",
        data=SessionSummary(**_serialize_session_summary(session_doc)).model_dump(),
    )


@router.delete("/sessions/{session_id}", response_model=ApiResponse)
async def delete_session(
    session_id: str,
    user_id: str = Query(..., alias="userId"),
    tenant_id: str = Query(DEFAULT_TENANT_ID, alias="tenantId"),
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    db = get_db()
    try:
        oid = to_backend_id(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc

    user_id, tenant_id = await _authorized_scope(
        authorization,
        claimed_user_id=user_id,
        claimed_tenant_id=tenant_id,
    )
    session_doc = await db.chat_sessions.find_one(add_tenant_scope({"_id": oid, "user_id": str(user_id)}, tenant_id))
    if not session_doc:
        raise HTTPException(status_code=404, detail="Session not found")

    # 009 SessionEnd → 017 sedimentation normally happens in ``end_session``
    # (the 002 lifecycle carrier). Here we only sediment as a *fallback* for a
    # session that is being deleted without ever having been ended, so a removal
    # still does not silently lose the memory. The ledger keeps this from
    # double-sedimenting a session that was already ended.
    try:
        from app.memory.project_context import resolve_project_context
        from app.memory.sediment import mark_sedimented, sediment_session_end
        from app.memory.store import MemoryStore

        if mark_sedimented(str(oid)):
            # E-2 / N1: resolve (project_id, project_owner_id) from the session;
            # an unusable project makes sediment fall back to personal (N2).
            project_id, project_owner_id = await resolve_project_context(
                db, tenant_id=tenant_id, session_doc=session_doc
            )
            await sediment_session_end(
                session_id=str(oid),
                session_doc=session_doc,
                store=MemoryStore(),
                owner_id=str(user_id),
                tenant_id=tenant_id,
                project_id=project_id,
                project_owner_id=project_owner_id,
                workspace_id=str(session_doc.get("workspace_id") or ""),
            )
    except Exception as exc:  # noqa: BLE001 — sedimentation is non-fatal
        log_print(f"[sessions] delete-path sedimentation skipped: {exc}", flush=True)

    from app.dsh_runtime.application import dsh_runtime_application
    try:
        await dsh_runtime_application.require_chat().dispose_conversation(
            str(oid), tenant_id=tenant_id, user_id=user_id
        )
    except Exception as exc:  # noqa: BLE001 — conversation may have never existed
        log_print(f"[sessions] delete-path dispose_conversation skipped: {exc}", flush=True)
    await db.chat_sessions.delete_one(add_tenant_scope({"_id": oid, "user_id": str(user_id)}, tenant_id))
    # Cascade (plan todo 12): chat_messages and execution_logs are removed
    # by session_id (keeping tenant_id) regardless of author -- the user_id
    # filter here orphaned participant-authored rows; every
    # session_participants row for the conversation is hard-deleted too.
    await db.chat_messages.delete_many(add_tenant_scope({"session_id": oid}, tenant_id))
    try:
        await db.execution_logs.delete_many(add_tenant_scope({"session_id": str(oid)}, tenant_id))
    except Exception as exc:
        log_print(f"[sessions] delete execution_logs failed: {exc}", flush=True)
    await SessionParticipantsRepository(db).delete_for_conversation(str(oid), tenant_id=tenant_id)

    return ApiResponse(
        code=0,
        message="success",
        data={"id": str(oid)},
    )


@router.post("/sessions/{session_id}/messages", response_model=ApiResponse)
async def append_messages(
    session_id: str,
    payload: MessageAppend,
    authorization: str | None = Header(default=None),
) -> ApiResponse:
    try:
        backend_session_id = to_backend_id_strict(session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid session id") from exc
    if not payload.messages:
        raise HTTPException(status_code=400, detail="No messages to append")
    user_id, tenant_id = await _authorized_scope(
        authorization, claimed_user_id=str(payload.user_id), claimed_tenant_id=payload.tenant_id
    )
    # Guard (plan todo 10): the legacy max(seq)+1 writer below is
    # per-(session,user) (sessions.py:_next_seq) — in a shared thread it would
    # mint sequence numbers that collide with the DSH writer's session-scoped
    # counter. Block it for ANY session with an active participant, regardless
    # of runtime_owner; single-member sessions keep today's behaviour.
    guard_db = get_db()
    guard_session = await guard_db.chat_sessions.find_one(
        add_tenant_scope({"_id": to_backend_id(session_id)}, tenant_id)
    )
    if guard_session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    active_participants = await SessionParticipantsRepository(guard_db).list(
        backend_session_id, tenant_id=tenant_id
    )
    if active_participants:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "session_shared_legacy_append_blocked",
                "message": (
                    "this session has an active participant; the legacy append"
                    " writer is per-(session,user) and would duplicate sequence"
                    " numbers - use the DSH chat path"
                ),
                "session_id": backend_session_id,
            },
        )
    try:
        session_doc = await session_persistence_service.append_messages(
            session_id=backend_session_id,
            user_id=user_id,
            tenant_id=tenant_id,
            messages=payload.messages or [],
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": MessageSequenceConflict.code,
                "message": str(exc),
                "session_id": backend_session_id,
            },
        ) from exc
    except BulkWriteError as exc:
        write_errors = list(exc.details.get("writeErrors") or [])
        if not any(int(item.get("code") or 0) == 11000 for item in write_errors):
            raise
        raise HTTPException(
            status_code=409,
            detail={
                "code": MessageSequenceConflict.code,
                "message": str(exc),
                "session_id": backend_session_id,
            },
        ) from exc
    return ApiResponse(code=0, message="success", data=_serialize_session(session_doc))
