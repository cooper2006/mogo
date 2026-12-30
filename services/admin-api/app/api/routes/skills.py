from __future__ import annotations

import datetime
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.core.http_limits import open_no_redirect_url, read_bounded
from app.product.authorization import scoped
from app.product.resource_lifecycle import notify_resource_created
from app.security.service_token import service_token_headers
from app.services.skill_readiness import attach_environment_status
from app.api.deps import get_current_admin_user
from app.api.time_utils import utc_iso
from app.core.config import settings
from app.core.db import get_db
from app.services.skill_market.adoption_client import (
    apply_low_quality_ranking,
    fetch_marked_skill_keys,
)
from app.services.skill_package_proxy import (
    install_organization_skill_zip,
    organization_skill_dependency_status,
)
from app.services.skill_lifecycle import OrganizationSkillLifecycle, RELEASE_COLLECTION
from app.services.trust_rating.skill_visibility import (
    L1SkillNotVisible,
    assert_skill_visible,
    hidden_l1_skill_ids,
)
from app.services.workflow_validation import validate_workflow_config

router = APIRouter()

SKILL_TYPES = {"writing_style", "workflow", "ordinary", "expert_package"}
# Batch list fields must be bounded so a single request cannot push an
# unbounded array into model generation or persistence.
MAX_BATCH_STEPS = 500
MAX_BATCH_NODES = 500
MAX_BATCH_ISSUES = 200
MAX_BATCH_INPUT_TYPES = 200


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _time_text(value: Any) -> str:
    return utc_iso(value)


def _safe_dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def _safe_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "on"}:
        return True
    if text in {"false", "0", "no", "off"}:
        return False
    return default


def _serialize(doc: dict[str, Any]) -> dict[str, Any]:
    lifecycle = OrganizationSkillLifecycle()
    doc = lifecycle.display(doc)
    return {
        "id": str(doc.get("_id") or ""),
        "tenantId": str(doc.get("tenant_id") or "default"),
        "name": str(doc.get("name") or ""),
        "description": str(doc.get("description") or ""),
        "scenario": str(doc.get("scenario") or ""),
        "type": str(doc.get("type") or "writing_style"),
        "config": _safe_dict(doc.get("config")),
        "enabled": _safe_bool(doc.get("enabled"), True),
        "createdAt": _time_text(doc.get("created_at")),
        "updatedAt": _time_text(doc.get("updated_at")),
        "lifecycle": lifecycle.view(doc),
        "package": {
            "slug": str(doc.get("package_slug") or ""),
            "version": str(doc.get("package_version") or ""),
            "digest": str(doc.get("package_digest") or ""),
            "files": _safe_list(doc.get("package_files")),
            "warnings": _safe_list(doc.get("package_warnings")),
            "kind": str(doc.get("package_kind") or doc.get("type") or "ordinary"),
            "children": _safe_list(doc.get("package_children")),
        } if doc.get("package_id") else None,
    }


def _backend_url(path: str, tenant_id: str) -> str:
    base_url = str(settings.backend_base_url or "http://127.0.0.1:8000").rstrip("/")
    separator = "&" if "?" in path else "?"
    return f"{base_url}/api{path}{separator}{urllib.parse.urlencode({'tenantId': tenant_id})}"


def _request_backend(method: str, path: str, tenant_id: str, body: Any | None = None) -> Any:
    data = None
    headers = {
        "Accept": "application/json",
        **service_token_headers(settings.backend_service_token),
    }
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(_backend_url(path, tenant_id), data=data, headers=headers, method=method)
    try:
        with open_no_redirect_url(request, timeout=60) as response:
            raw = read_bounded(response).decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = read_bounded(exc).decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            message = parsed.get("detail") or parsed.get("message") or detail
        except json.JSONDecodeError:
            message = detail or str(exc)
        raise HTTPException(status_code=exc.code, detail=message) from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"backend 不可用：{exc.reason}") from exc
    return json.loads(raw) if raw else {"code": 0, "data": None}


def _backend_data(response: Any) -> Any:
    if isinstance(response, dict) and "data" in response:
        return response.get("data")
    return response


def _normalize_writing_style_config(*, tenant_id: str, name: str, description: str, scenario: str, config: dict[str, Any]) -> dict[str, Any]:
    normalized = _safe_dict(config)
    contract_json = _safe_dict(normalized.get("contractJson") or normalized.get("contract_json"))
    normalized.pop("compiledPrompt", None)
    normalized.pop("compiled_prompt", None)
    if contract_json:
        normalized["contractJson"] = contract_json
    return normalized


def _normalize_payload(payload: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    patch: dict[str, Any] = {}
    if not partial or "name" in payload:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="技能名称不能为空")
        patch["name"] = name[:120]
    if not partial or "description" in payload:
        patch["description"] = str(payload.get("description") or "").strip()
    if not partial or "scenario" in payload:
        patch["scenario"] = str(payload.get("scenario") or "").strip()
    if not partial or "type" in payload:
        skill_type = str(payload.get("type") or "writing_style").strip().lower()
        if skill_type not in SKILL_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="技能类型无效")
        patch["type"] = skill_type
    if not partial or "config" in payload:
        patch["config"] = _safe_dict(payload.get("config"))
    if not partial or "enabled" in payload:
        patch["enabled"] = _safe_bool(payload.get("enabled"), False)
    if patch.get("type") == "workflow":
        try:
            validate_workflow_config(_safe_dict(patch.get("config")))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return patch


class SkillPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    type: str = Field(default="writing_style", pattern=r"^(writing_style|workflow|ordinary)$")
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = False


class SkillEnabledPayload(BaseModel):
    enabled: bool


class WorkflowStepsGeneratePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    existingSteps: list[str] = Field(default_factory=list, max_length=MAX_BATCH_STEPS)
    maxSteps: int = Field(default=8, ge=4, le=10)
    mode: str = "generate"
    supplement: str = ""


class WorkflowNodesGeneratePayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    existingNodes: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)
    maxNodes: int = Field(default=8, ge=4, le=12)
    mode: str = "generate"
    supplement: str = ""
    nodeCatalog: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)


class WorkflowLogicCheckPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    steps: list[str] = Field(default_factory=list, max_length=MAX_BATCH_STEPS)
    nodes: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)


class WorkflowNodePolishPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    node: dict[str, Any] = Field(default_factory=dict)
    existingNodes: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)
    nodeCatalog: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)


class ScriptPluginCheckPayload(BaseModel):
    code: str = Field(min_length=1, max_length=262144)
    nodeTitle: str = ""
    nodeDescription: str = ""


class ScriptPluginFixPayload(ScriptPluginCheckPayload):
    issues: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_ISSUES)


class ScriptPluginGeneratePayload(BaseModel):
    processingInstruction: str = Field(min_length=1, max_length=8000)
    nodeTitle: str = ""
    nodeDescription: str = ""
    skillName: str = ""
    skillDescription: str = ""
    scenario: str = ""
    selectedInputSource: str = "all"
    selectedInputTypes: list[str] = Field(default_factory=list, max_length=MAX_BATCH_INPUT_TYPES)
    workflowNodes: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_BATCH_NODES)


class WritingStyleEnrichPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    scenario: str = ""
    draft: dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def list_skills(current_user: dict = Depends(get_current_admin_user)) -> list[dict[str, Any]]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    cursor = db.skills.find(scoped(current_user, "skills", {"tenant_id": tenant_id})).sort("updated_at", -1)
    rows = [doc async for doc in cursor]
    # 上游新增：给声明依赖的 Skill 补 environment_status（隔离构建环境状态）。
    await attach_environment_status(rows, tenant_id)
    skills = [_serialize(doc) for doc in rows]
    # T014-3 / T015-2: read the 011-shared ``marked_low_quality`` bit back so a
    # flagged skill is down-ranked (still visible, sorted last) in the market.
    marked = await fetch_marked_skill_keys(db, tenant_id=tenant_id)
    # 036 FR-014: an L1 skill is owner-only; hide it from unrelated callers in the
    # catalogue/market listing (non-invasive filter, list semantics unchanged).
    hidden = await hidden_l1_skill_ids(
        db, tenant_id=tenant_id, viewer_id=str(current_user.get("_id") or current_user.get("id") or "")
    )
    if hidden:
        skills = [row for row in skills if str(row.get("id") or "") not in hidden]
    return apply_low_quality_ranking(skills, marked=marked)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_skill(payload: SkillPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    now = _now()
    normalized_payload = _normalize_payload(payload.model_dump())
    if str(normalized_payload.get("type") or "") == "writing_style":
        normalized_payload["config"] = _normalize_writing_style_config(
            tenant_id=tenant_id,
            name=str(normalized_payload.get("name") or ""),
            description=str(normalized_payload.get("description") or ""),
            scenario=str(normalized_payload.get("scenario") or ""),
            config=_safe_dict(normalized_payload.get("config")),
        )
    doc = {
        "_id": uuid.uuid4().hex,
        "tenant_id": tenant_id,
        **normalized_payload,
        "created_at": now,
        "updated_at": now,
    }
    doc["admin_owner_id"] = str(current_user.get("_id", ""))
    await db.skills.insert_one(doc)
    if str(doc.get("type") or "") in {"writing_style", "workflow"}:
        await OrganizationSkillLifecycle().initialize(tenant_id=tenant_id, skill_id=doc["_id"], draft=doc)
    return _serialize(await db.skills.find_one({"_id": doc["_id"], "tenant_id": tenant_id}) or doc)


@router.post("/generate-workflow-steps")
async def generate_workflow_steps(payload: WorkflowStepsGeneratePayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    body = payload.model_dump()
    body["existing_steps"] = _safe_list(body.pop("existingSteps", []))
    max_steps = body.pop("maxSteps", None)
    if max_steps is not None:
        body["max_steps"] = max_steps
    try:
        return _backend_data(_request_backend("POST", "/skills/generate-workflow-steps", tenant_id, body))
    except HTTPException as exc:
        return {
            "steps": [],
            "source": "error",
            "message": str(exc.detail or "生成服务不可用"),
        }


@router.post("/generate-workflow-nodes")
async def generate_workflow_nodes(payload: WorkflowNodesGeneratePayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    body = payload.model_dump()
    body["existing_nodes"] = _safe_list(body.pop("existingNodes", []))
    body["node_catalog"] = _safe_list(body.pop("nodeCatalog", []))
    max_nodes = body.pop("maxNodes", None)
    if max_nodes is not None:
        body["max_nodes"] = max_nodes
    try:
        return _backend_data(_request_backend("POST", "/skills/generate-workflow-nodes", tenant_id, body))
    except HTTPException as exc:
        return {
            "nodes": [],
            "source": "error",
            "message": str(exc.detail or "生成服务不可用"),
        }


@router.post("/polish-workflow-node")
async def polish_workflow_node(payload: WorkflowNodePolishPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    body = payload.model_dump()
    body["existing_nodes"] = _safe_list(body.pop("existingNodes", []))
    body["node_catalog"] = _safe_list(body.pop("nodeCatalog", []))
    try:
        return _backend_data(_request_backend("POST", "/skills/polish-workflow-node", tenant_id, body))
    except HTTPException as exc:
        return {
            "text": "",
            "source": "error",
            "message": str(exc.detail or "润色服务不可用"),
        }


@router.post("/check-workflow-logic")
async def check_workflow_logic(payload: WorkflowLogicCheckPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    body = payload.model_dump()
    try:
        return _backend_data(_request_backend("POST", "/skills/check-workflow-logic", tenant_id, body))
    except HTTPException as exc:
        return {
            "pass": False,
            "logic": {
                "label": "检查失败",
                "level": "warning",
                "summary": str(exc.detail or "检查服务不可用"),
            },
            "coverage": [],
            "readiness": [],
            "suggestions": ["后端检查服务暂不可用，请稍后重试。"],
            "conclusion": "本次未完成后端语义检查。",
            "source": "error",
            "message": str(exc.detail or "检查服务不可用"),
        }


@router.post("/check-workflow-nodes")
async def check_workflow_nodes(payload: WorkflowLogicCheckPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    body = payload.model_dump()
    try:
        return _backend_data(_request_backend("POST", "/skills/check-workflow-nodes", tenant_id, body))
    except HTTPException as exc:
        return {
            "pass": False,
            "logic": {
                "label": "检查失败",
                "level": "warning",
                "summary": str(exc.detail or "检查服务不可用"),
            },
            "coverage": [],
            "readiness": [],
            "suggestions": ["后端检查服务暂不可用，请稍后重试。"],
            "conclusion": "本次未完成后端语义节点检查。",
            "source": "error",
            "message": str(exc.detail or "检查服务不可用"),
        }


@router.post("/check-script-plugin")
async def check_script_plugin(payload: ScriptPluginCheckPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    return _backend_data(_request_backend("POST", "/skills/check-script-plugin", tenant_id, payload.model_dump()))


@router.post("/fix-script-plugin")
async def fix_script_plugin(payload: ScriptPluginFixPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    return _backend_data(_request_backend("POST", "/skills/fix-script-plugin", tenant_id, payload.model_dump()))


@router.post("/generate-script-plugin")
async def generate_script_plugin(payload: ScriptPluginGeneratePayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    return _backend_data(_request_backend("POST", "/skills/generate-script-plugin", tenant_id, payload.model_dump()))


@router.post("/enrich-writing-style")
async def enrich_writing_style(payload: WritingStyleEnrichPayload, current_user: dict = Depends(get_current_admin_user)) -> Any:
    tenant_id = str(current_user.get("tenant_id") or "default")
    draft = _safe_dict(payload.draft)
    body = {
        "user_id": "organization",
        "name": payload.name,
        "description": payload.description,
        "skill_type": "style",
        "input_profile": {
            "skill_type": "style",
            "name": payload.name,
            "summary": payload.description,
            "applicable_scenarios": payload.scenario,
            "publish_channel": _safe_list(draft.get("publishChannel")),
            "content_form": _safe_list(draft.get("contentForm")),
            "target_audience": _safe_list(draft.get("targetAudience")),
            "preferred_style": _safe_list(draft.get("preferredStyle")),
            "target_length": _safe_dict(draft.get("targetLength")),
            "section_structure": _safe_list(draft.get("sectionStructure")),
            "required_sections": _safe_list(draft.get("requiredSections")),
            "required_elements": _safe_list(draft.get("requiredElements")),
            "forbidden_elements": _safe_list(draft.get("forbiddenElements")),
            "notes": str(draft.get("notes") or "").strip(),
        },
    }
    try:
        data = _backend_data(_request_backend("POST", "/skills/enrich_draft", tenant_id, body))
    except HTTPException as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc.detail or "写作规范补全失败")) from exc
    if not isinstance(data, dict):
        return {"inputProfile": body["input_profile"], "contractJson": body["input_profile"], "skillMarkdown": ""}
    normalized_config = _normalize_writing_style_config(
        tenant_id=tenant_id,
        name=payload.name,
        description=payload.description,
        scenario=payload.scenario,
        config={"contractJson": _safe_dict(data.get("contract_json"))},
    )
    return {
        "inputProfile": _safe_dict(data.get("input_profile")),
        "contractJson": _safe_dict(normalized_config.get("contractJson") or data.get("contract_json")),
        "skillMarkdown": str(data.get("skill_markdown") or ""),
    }


@router.post("/install-zip", status_code=status.HTTP_201_CREATED)
async def install_skill_zip(
    file: UploadFile = File(...),
    confirm_replace: bool = Form(default=False, alias="confirmReplace"),
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, Any]:
    filename = str(file.filename or "").strip()
    if not filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail={
            "code": "zip_required", "message": "请选择 ZIP 格式的 Skill 安装包", "file": filename,
        })
    content = await file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail={
            "code": "archive_too_large", "message": "Skill ZIP 不能超过 5 MiB",
        })
    if confirm_replace and "_limits" in current_user:
        from app.product.authorization import deny
        deny()
    result = install_organization_skill_zip(
        tenant_id=str(current_user.get("tenant_id") or "default"),
        filename=filename,
        content=content,
        confirm_replace=confirm_replace,
    )
    skill_id = str(result.get("id") or "")
    if skill_id:
        await get_db().skills.update_one(
            {"tenant_id": current_user["tenant_id"], "_id": skill_id, "admin_owner_id": {"$exists": False}},
            {"$set": {"admin_owner_id": str(current_user.get("_id", ""))}})
        await notify_resource_created(
            "skill", str(current_user.get("tenant_id") or "default"), skill_id,
        )
    return result


# Where the isolated build environment for a Skill's declared dependencies
# currently stands. A Skill that ships requirements.txt / package.json /
# apt-packages.txt gets one prepared for it in the background; the installer
# UI polls this endpoint until the status settles.
@router.get("/{skill_id}/dependency-status")
async def skill_dependency_status(
    skill_id: str,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, Any]:
    return organization_skill_dependency_status(
        main_id=str(current_user.get("tenant_id") or "default"),
        skill_id=skill_id,
    )


@router.get("/{skill_id}")
async def get_skill(skill_id: str, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    doc = await db.skills.find_one({"_id": str(skill_id), "tenant_id": tenant_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    # 036 FR-014: direct reads of an L1 skill are restricted to its owner; surface the
    # same 404 as "not found" so we never disclose that the asset exists.
    try:
        await assert_skill_visible(
            db,
            tenant_id=tenant_id,
            viewer_id=str(current_user.get("_id") or current_user.get("id") or ""),
            skill_key=str(skill_id),
        )
    except L1SkillNotVisible:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    return _serialize(doc)


@router.put("/{skill_id}")
async def update_skill(skill_id: str, payload: SkillPayload, current_user: dict = Depends(get_current_admin_user)) -> dict[str, Any]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    normalized_payload = _normalize_payload(payload.model_dump())
    if str(normalized_payload.get("type") or "") == "writing_style":
        normalized_payload["config"] = _normalize_writing_style_config(
            tenant_id=tenant_id,
            name=str(normalized_payload.get("name") or ""),
            description=str(normalized_payload.get("description") or ""),
            scenario=str(normalized_payload.get("scenario") or ""),
            config=_safe_dict(normalized_payload.get("config")),
        )
    current = await db.skills.find_one({"_id": str(skill_id), "tenant_id": tenant_id})
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    if current.get("package_id") or str(current.get("type") or "") not in {"writing_style", "workflow"}:
        await db.skills.update_one({"_id": str(skill_id), "tenant_id": tenant_id}, {"$set": {**normalized_payload, "updated_at": _now()}})
        return _serialize(await db.skills.find_one({"_id": str(skill_id), "tenant_id": tenant_id}) or current)
    try:
        doc = await OrganizationSkillLifecycle().save(tenant_id=tenant_id, skill_id=str(skill_id), draft=normalized_payload)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    return _serialize(doc)


@router.patch("/{skill_id}/enabled")
async def set_skill_enabled(
    skill_id: str,
    payload: SkillEnabledPayload,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, Any]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    current = await db.skills.find_one({"_id": str(skill_id), "tenant_id": tenant_id})
    if payload.enabled and current and current.get("publication_status") == "draft" and not current.get("published_version"):
        raise HTTPException(status_code=409, detail="请先发布 Skill，再启用")
    result = await db.skills.update_one(
        {"_id": str(skill_id), "tenant_id": tenant_id},
        {"$set": {"enabled": bool(payload.enabled), "updated_at": _now()}},
    )
    if not result.matched_count:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    doc = await db.skills.find_one({"_id": str(skill_id), "tenant_id": tenant_id})
    return _serialize(doc or {})


@router.delete("/{skill_id}")
async def delete_skill(skill_id: str, current_user: dict = Depends(get_current_admin_user)) -> dict[str, str]:
    tenant_id = str(current_user.get("tenant_id") or "default")
    db = get_db()
    existing = await db.skills.find_one(
        {"_id": str(skill_id), "tenant_id": tenant_id}, {"package_id": 1, "previous_package_ids": 1},
    )
    result = await db.skills.delete_one({"_id": str(skill_id), "tenant_id": tenant_id})
    if not result.deleted_count:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")
    if existing:
        package_ids = [str(existing.get("package_id") or ""), *[str(item) for item in existing.get("previous_package_ids") or []]]
        await db.skill_packages.delete_many({"_id": {"$in": [item for item in package_ids if item]}})
    return {"id": skill_id}


@router.post("/{skill_id}/releases/{release_id}/verify")
async def verify_skill_release(
    skill_id: str,
    release_id: str,
    current_user: dict = Depends(get_current_admin_user),
) -> dict[str, Any]:
    """004 FR-5: verify the integrity of a stored skill release row.

    Recomputes the sha256 digest over the canonical snapshot and compares it
    with the stored digest; a mismatch (or empty digest) is a hard 409 so a
    tampered release can never be accepted silently.
    """
    tenant_id = str(current_user.get("tenant_id") or "default")
    row = await get_db()[RELEASE_COLLECTION].find_one(
        {"_id": release_id, "tenant_id": tenant_id, "skill_id": str(skill_id)}
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="发布物不存在")
    lifecycle = OrganizationSkillLifecycle()
    valid = lifecycle.verify_release(row=row)
    if not valid:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={
            "code": "release_digest_mismatch",
            "message": "发布物摘要校验失败，可能已被篡改",
            "releaseId": release_id,
        })
    return {"id": release_id, "version": str(row.get("version") or ""), "digest": str(row.get("digest") or ""), "valid": True}


async def ensure_indexes() -> None:
    db = get_db()
    await db.skills.create_index([("tenant_id", 1), ("updated_at", -1)], name="skills_tenant_updated")
    await db.skills.create_index([("tenant_id", 1), ("name", 1)], name="skills_tenant_name")
    await db.skills.create_index([("tenant_id", 1), ("enabled", 1), ("updated_at", -1)], name="skills_tenant_enabled_updated")
    await db.skills.create_index(
        [("tenant_id", 1), ("package_slug", 1)], unique=True,
        partialFilterExpression={"source_kind": "zip"}, name="organization_zip_skill_slug",
    )
