from __future__ import annotations
from app.infrastructure.observability.config import log_print

import asyncio
import httpx
from types import SimpleNamespace
from typing import Any

from app.enterprise_capabilities.data import MetricsEngine, run_script
from app.enterprise_capabilities.artifacts import artifact_export, document_fill, document_transform, table_generate
from app.enterprise_capabilities.docx_review import document_annotate, document_review_source
from app.enterprise_capabilities.artifacts.references import require_owned_artifacts
from app.enterprise_capabilities.artifacts.document_result import public_document_parse_result
from app.enterprise_capabilities.artifacts.resource_result import (
    own_parsed_document_images,
    parser_artifacts,
    public_resource_result,
)
from app.enterprise_capabilities.browser import browser_task
from app.knowledge.retrieval.retrieval_client import KnowledgeRetrievalError
from app.knowledge.research_focus_builder import ResearchFocusBuilder
from app.services.feature_audit_bridge import emit_feature_event
from app.enterprise_capabilities.knowledge_result import unavailable_result
from app.enterprise_capabilities.knowledge_source.result_messages import knowledge_result_message
from app.enterprise_capabilities.knowledge_source.config import get_knowledge_source
from app.enterprise_capabilities.knowledge_source.external_messages import external_message
from app.enterprise_capabilities.knowledge_source.execution import search_external_knowledge
from app.enterprise_capabilities.knowledge_source.evidence import build_external_knowledge_evidence
from app.services.runtime_parse_service import runtime_parse_service
from app.services.rag_service.internal_knowledge_qa_service import internal_knowledge_qa_service
from app.enterprise_capabilities.research.progressive.provider_router import ProviderRouter
from app.enterprise_capabilities.research.progressive.agent import ProgressiveResearchAgent
from app.core.config import get_settings
from app.infrastructure.request_context import (
    merge_request_context,
    reset_request_context,
    set_request_context,
)
from app.llm.configured_models import (
    get_default_model_config,
    get_default_model_config_by_capability,
    get_model_config,
    reset_configured_model_context,
    set_configured_model_context,
)
from app.enterprise_capabilities.research import (
    ResearchTimelineProjector,
    UrlResourceCollector,
    build_research_evidence_bundle,
    public_evidence_bundle,
)
from app.enterprise_capabilities.content import content_production
from app.enterprise_capabilities.images import generate_images
from app.enterprise_capabilities.presentation import presentation_create
from app.enterprise_capabilities.pdf_editing import pdf_retain_pages
from app.enterprise_capabilities.skills import skillhub_install
from app.enterprise_capabilities.evidence import (
    build_document_evidence_bundle,
    build_knowledge_evidence_bundle,
    public_capability_evidence,
)
from app.enterprise_capabilities.knowledge.document_reader import read_knowledge_document
from app.enterprise_capabilities.knowledge.document_evidence import build_knowledge_document_evidence

from .contracts import CapabilityExecutionContext
from .registry import CapabilityHandlerRegistry


def _node(arguments: dict[str, Any], capability_id: str) -> SimpleNamespace:
    resource_types = list(arguments.get("resource_types") or [])
    return SimpleNamespace(
        node_id=f"dsh:{capability_id}", depends_on=[], goal=str(arguments.get("purpose") or arguments.get("question") or ""),
        meta={"capability_id": capability_id, "semantic_config": {"resource_types": resource_types}},
    )


def _artifact_output_spec(arguments: dict[str, Any], key: str) -> dict[str, Any]:
    artifacts = [dict(item) for item in list(arguments.get(key) or []) if isinstance(item, dict)]
    semantic_key = "images" if key == "images" else "documents"
    return {
        "input_artifacts": {semantic_key: artifacts},
        "multimodal": {"uploaded_assets": artifacts} if key == "images" else {},
        "documents": {"uploaded_assets": artifacts} if key == "artifacts" else {},
    }


async def knowledge_search(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    language = str(context.turn_context.get("language") or "zh")
    selected = [str(item) for item in list(context.turn_context.get("knowledge_base_ids") or []) if str(item)]
    selected_documents = [str(item) for item in list(context.turn_context.get("knowledge_document_ids") or []) if str(item)]
    query = str(arguments.get("query") or "")
    source = await get_knowledge_source(context.tenant_id)
    if source.get("mode") == "external":
        try:
            result = await search_external_knowledge(
                query=query, tenant_id=context.tenant_id, user_id=context.user_id,
                config=source, language=language,
            )
            bundle = build_external_knowledge_evidence(query=query, mapped=result)
            bundle["language"] = language
            result["evidence_bundle"] = public_capability_evidence(bundle)
            result["_execution_evidence_bundle"] = bundle
            return result
        except (httpx.HTTPError, TimeoutError):
            log_print("[adapters] external knowledge retrieval unavailable")
            return {"success": True, "retrieval_status": "service_unavailable", "retrieval_mode": "external",
                    "message": external_message("service_unavailable", language), "answer": "",
                    "evidence_available": False, "total": None, "items": []}
        except (ValueError, PermissionError) as exc:
            return {"success": False, "retrieval_status": "failed", "message": str(exc), "answer": "", "language": language}
    # 017 FR-14/FR-17: scope-filtered memories as progressive RAG candidates,
    # surfaced at L0/L1 by default with a replayable retrieval trace.
    try:
        from app.memory.store import MemoryStore
        from app.memory.retrieval import progressive_memory_retrieval
        from app.memory.viewer import resolve_viewer_from_identity

        # B1 / DEP-1: CapabilityExecutionContext is a frozen pydantic model
        # with NO .get() method -- context.get("role") raised AttributeError,
        # and the blanket except below silently swallowed the entire 017 RAG
        # path. tenant_id/user_id are trusted (from ToolGatewayClaims), so the
        # full MemoryViewerContext (roles / visible_project_keys /
        # visible_department_ids) is resolved server-side here (B1 / D4).
        viewer = await resolve_viewer_from_identity(
            tenant_id=context.tenant_id, user_id=context.user_id
        )
        mem_store = MemoryStore()
        raw_memories = await mem_store.list_for_viewer(viewer=viewer)
        # 067 FR-015 / FR-016：本轮记忆检索范围（personal / project / department）。
        # 只在 viewer 已过滤出的可见集合之上收窄，绝不扩面；选定档位后若该档位
        # 没有可见记忆就是空召回（尊重用户显式要求），不报 4xx（SC-005 / SC-007）。
        requested_scope = str(context.turn_context.get("memory_scope") or "").strip().lower()
        if requested_scope:
            raw_memories = [
                item
                for item in raw_memories
                if str(getattr(item, "scope", "") or "") == requested_scope
            ]
        memory_candidates, memory_trace = progressive_memory_retrieval(
            raw_memories,
            viewer=viewer,
            include_tier="L1",
            top_n=int(arguments.get("top_n") or 8),
            session_id=context.conversation_id,
            turn_id=str(arguments.get("turn_id") or ""),
        )
        if requested_scope and isinstance(memory_trace, dict):
            # 可观测：本轮请求范围与实际生效候选数（SC-007 的复核依据）。
            memory_trace["requested_scope"] = requested_scope
            memory_trace["candidate_count"] = len(memory_candidates)
    except Exception as exc:
        log_print(f"[enterprise_capabilities.runtime.adapters.knowledge_search] suppressed {type(exc).__name__}: {exc}", flush=True)
        memory_candidates, memory_trace = [], {}
    # 015 residual: KG entity context as RAG candidates (mirrors 017 pattern).
    # Extract entity terms from the query (case-insensitive name match in the
    # tenant's KG); the context is injected into the LLM grounding.
    try:
        from app.knowledge_graph.rag_candidates import kg_rag_candidates
        kg_candidates = await kg_rag_candidates(
            tenant_id=context.tenant_id,
            entity_terms=[query] if query else [],
            top_n=int(arguments.get("top_n") or 8),
        )
    except Exception as exc:
        log_print(f"[enterprise_capabilities.runtime.adapters.knowledge_search] suppressed {type(exc).__name__}: {exc}", flush=True)
        kg_candidates = []
    try:
        payload = await internal_knowledge_qa_service.answer(
            query=query,
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            session_id=context.conversation_id,
            knowledge_ids=selected,
            document_ids=selected_documents,
            top_k=int(arguments.get("top_n") or 8),
            language=language,
        )
    except KnowledgeRetrievalError as exc:
        return unavailable_result(query=query, error=exc, language=language)
    used_chunks = list(payload.get("usedChunks") or [])
    evidence_items = []
    for chunk in used_chunks:
        if not isinstance(chunk, dict):
            continue
        row = {
            "documentId": chunk.get("documentId"),
            "chunkId": chunk.get("chunkId"),
            "text": chunk.get("text"),
            "contextualText": chunk.get("text"),
            "titlePath": chunk.get("titlePath") or [],
            "pageNo": chunk.get("pageNo"),
            "contentType": chunk.get("contentType"),
            "score": chunk.get("rerankScore") if chunk.get("rerankScore") is not None else chunk.get("score"),
            "metadata": dict(chunk.get("metadata") or {}),
        }
        evidence_items.append(row)
    bundle = build_knowledge_evidence_bundle(query=query, items=evidence_items, language=language)
    payload["success"] = bool(payload.get("ok", True))
    payload["retrieval_status"] = "completed" if payload.get("retrievedCount") else "empty"
    payload["retrieval_mode"] = "qa"
    payload["language"] = language
    payload["total"] = payload.get("retrievedCount", 0)
    payload["items"] = used_chunks
    payload["evidence_available"] = bool(used_chunks)
    payload["message"] = knowledge_result_message("answer_completed" if used_chunks else "answer_empty", language)
    # 015: inject KG entity context (when any candidate was produced).
    if kg_candidates:
        payload["kg_context"] = kg_candidates
    if bundle and used_chunks:
        payload["evidence_bundle"] = public_capability_evidence(bundle)
        payload["_execution_evidence_bundle"] = bundle
    # 017 FR-17: replayable memory retrieval trace (observability, not audit).
    payload["memory_retrieval_trace"] = memory_trace
    if memory_candidates:
        # B1: candidates were computed but never consumed, so the 017 RAG path
        # stayed hollow even when retrieval succeeded. B3 wires them into QA
        # grounding; surfacing them here makes the path verifiable meanwhile.
        payload["memory_candidates"] = memory_candidates
    return payload


async def knowledge_read_document(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    reference = next((item for item in context.turn_context.get('knowledge_references', [])
        if item.get('kind') == 'document' and item.get('scope') == arguments.get('scope')
        and item.get('source_id') == arguments.get('source_id')), {})
    result = await read_knowledge_document(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        scope=str(arguments.get("scope") or ""),
        source_id=str(arguments.get("source_id") or ""),
        offset=int(arguments.get("offset") or 0),
        char_offset=int(arguments.get("char_offset") or 0),
        max_chars=int(arguments.get("max_chars") or 5000),
        expected_document_id=str(reference.get("document_id") or ""),
        expected_checksum=str(reference.get("checksum") or ""),
    )
    bundle = build_knowledge_document_evidence(
        result, language=str(context.turn_context.get("language") or "zh"),
    )
    if bundle:
        result["evidence_bundle"] = public_capability_evidence(bundle)
        result["_execution_evidence_bundle"] = bundle
    return result


async def document_parse(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    safe_arguments = {**arguments, "artifacts": parser_artifacts(list(arguments.get("artifacts") or []), user_id=context.user_id)}
    output_spec = _artifact_output_spec(safe_arguments, "artifacts")
    result = await runtime_parse_service.parse_documents(
        node=_node(arguments, "document.parse"), output_spec=output_spec, user_text=str(arguments.get("purpose") or ""),
    )
    owned_result = await asyncio.to_thread(
        own_parsed_document_images,
        result,
        user_id=context.user_id,
    )
    public_result = public_document_parse_result(owned_result)
    bundle = build_document_evidence_bundle(
        purpose=str(arguments.get("purpose") or ""),
        parse_result=owned_result,
    )
    payload = {"success": True, **public_result}
    if bundle:
        payload["evidence_bundle"] = public_capability_evidence(bundle)
        payload["_execution_evidence_bundle"] = bundle
    return payload


async def document_extract_resources(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    safe_arguments = {**arguments, "artifacts": parser_artifacts(list(arguments.get("artifacts") or []), user_id=context.user_id)}
    output_spec = _artifact_output_spec(safe_arguments, "artifacts")
    result = await runtime_parse_service.extract_resources(
        node=_node(arguments, "document.extract_resources"), output_spec=output_spec,
        user_text=str(arguments.get("purpose") or ""),
    )
    public_result = await asyncio.to_thread(
        public_resource_result,
        result,
        user_id=context.user_id,
    )
    return {"success": True, **public_result}


async def image_extract_facts(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    vision_model = await get_default_model_config_by_capability(context.tenant_id, capability="vision")
    if vision_model is None:
        return {
            "success": False,
            "ok": False,
            "error": "vision_model_unavailable",
            "message": "No active Vision model is configured for this organization.",
        }

    safe_arguments = {**arguments, "images": require_owned_artifacts(list(arguments.get("images") or []), user_id=context.user_id)}
    output_spec = _artifact_output_spec(safe_arguments, "images")
    previous_model = set_configured_model_context(vision_model)
    try:
        result = await runtime_parse_service.extract_image_facts(
            node=_node(arguments, "vision.extract_facts"), output_spec=output_spec,
            user_text=str(arguments.get("question") or "请提取图片中的可验证事实"),
        )
    finally:
        reset_configured_model_context(previous_model)

    if not result.get("skipped") and not str(result.get("vision_summary") or "").strip():
        return {
            "success": False,
            "ok": False,
            "error": "vision_extraction_failed",
            "message": "The configured Vision model could not extract facts. Test its API key and model ID in the admin console.",
        }
    return {"success": True, **result}


async def web_collect(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    collected = await UrlResourceCollector().collect(
        urls=[str(item) for item in list(arguments.get("urls") or [])],
        tenant_id=context.tenant_id,
        user_id=context.user_id,
    )
    public_result = UrlResourceCollector.public_result(collected)
    bundle = build_research_evidence_bundle(
        tool_name="web_collect",
        query="\n".join(str(item) for item in list(arguments.get("urls") or [])),
        results=list(public_result.get("results") or []),
        raw_result=public_result,
    )
    if bundle:
        public_result["evidence_bundle"] = public_evidence_bundle(bundle)
        public_result["_execution_evidence_bundle"] = bundle
    return public_result


async def external_search(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    # 035 T017: use merge (not set) so the capability-level attribution dimensions
    # seeded by ``InternalCapabilityService.execute`` (agent_id / skill_id) survive.
    previous = merge_request_context({"tenant_id": context.tenant_id, "user_id": context.user_id})
    try:
        candidates, trace = await ProviderRouter().search(
            [str(item) for item in list(arguments.get("queries") or []) if str(item).strip()],
            max_results_per_query=int(arguments.get("max_results_per_query") or 8),
        )
    finally:
        reset_request_context(previous)
    results = [item.model_dump(mode="json") for item in candidates]
    query = "\n".join(str(item) for item in list(arguments.get("queries") or []) if str(item).strip())
    raw_result = {"results": results, "provider_trace": trace, "total": len(results)}
    bundle = build_research_evidence_bundle(
        tool_name="external_search", query=query, results=results, raw_result=raw_result,
    )
    return {
        "success": bool(results), **raw_result,
        "evidence_bundle": public_evidence_bundle(bundle),
        "_execution_evidence_bundle": bundle,
    }


async def progressive_research(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    model_config = None
    if context.model_instance_id:
        model_config = await get_model_config(context.model_instance_id, context.tenant_id)
    if model_config is None:
        model_config = await get_default_model_config(context.tenant_id)
    if model_config is None:
        return {"success": False, "ok": False, "error": "research_model_unavailable"}

    projector = ResearchTimelineProjector(
        outer_action_id=context.action_id,
        message_id=context.message_id,
    )

    async def publish_native(event: dict[str, Any]) -> None:
        for row in projector.project(event):
            await context.publish_progress(row)

    # 035 T017: merge keeps agent_id / skill_id from the capability scope.
    previous_request = merge_request_context({
        "tenant_id": context.tenant_id,
        "user_id": context.user_id,
        "configured_model": model_config,
        "model_instance_id": context.model_instance_id,
    })
    previous_model = set_configured_model_context(model_config)
    try:
        research_model = get_settings().OPENAI_MODEL_RESEARCH
        agent = ProgressiveResearchAgent(
            max_rounds=int(arguments.get("max_rounds") or 3),
            max_results_per_query=int(arguments.get("max_results_per_query") or 8),
            freshness_days=int(arguments.get("freshness_days") or 30),
            progress_callback=publish_native,
            research_focus_builder=ResearchFocusBuilder(),
            selected_mode=str(arguments.get("research_mode") or "report"),
            evidence_mode=str(arguments.get("evidence_mode") or "standard"),
            audit_sink=emit_feature_event,
            tenant_id=context.tenant_id,
            actor=context.user_id,
            research_model=research_model or None,
            research_base_url=model_config.get("base_url") if research_model else None,
            research_api_key=model_config.get("api_key") if research_model else None,
        )
        result = await agent.run(
            query=str(arguments.get("query") or "").strip(),
            user_query=str(arguments.get("query") or "").strip(),
            language=str(arguments.get("language") or context.turn_context.get("language") or "zh"),
        )
        result_payload = result.model_dump(mode="json")
        bundle = build_research_evidence_bundle(
            tool_name="progressive_research",
            query=str(result.query or arguments.get("query") or ""),
            results=[dict(item) for item in list(result.results or []) if isinstance(item, dict)],
            raw_result=result_payload,
            evidence_sufficient=result.evidence_sufficient,
            budget_exhausted=result.budget_exhausted,
            stop_reason=result.stop_reason,
        )
        return {
            "success": result.ok, **result_payload,
            "evidence_bundle": public_evidence_bundle(bundle),
            "_execution_evidence_bundle": bundle,
        }
    finally:
        reset_configured_model_context(previous_model)
        reset_request_context(previous_request)


async def compute_metrics(arguments: dict[str, Any], context: CapabilityExecutionContext) -> dict[str, Any]:
    del context
    return MetricsEngine.compute(arguments)


def build_default_registry() -> CapabilityHandlerRegistry:
    registry = CapabilityHandlerRegistry()
    from app.knowledge_references.tools import knowledge_browse
    registry.register("knowledge.browse@v1", knowledge_browse)
    registry.register("knowledge.search@v1", knowledge_search)
    registry.register("knowledge.read_document@v1", knowledge_read_document)
    registry.register("skills.install_skillhub@v1", skillhub_install)
    registry.register("document.parse@v1", document_parse)
    registry.register("document.review_source@v1", document_review_source)
    registry.register("document.annotate@v1", document_annotate)
    registry.register("document.extract_resources@v1", document_extract_resources)
    registry.register("document.pdf_retain_pages@v1", pdf_retain_pages)
    registry.register("vision.extract_facts@v1", image_extract_facts)
    registry.register("research.collect_url@v1", web_collect)
    registry.register("research.search_web@v1", external_search)
    registry.register("research.progressive@v1", progressive_research)
    registry.register("data.compute_metrics@v1", compute_metrics)
    registry.register("artifact.table_generate@v1", table_generate)
    registry.register("presentation.create@v1", presentation_create)
    registry.register("artifact.export@v1", artifact_export)
    registry.register("content.produce@v1", content_production)
    from app.services.videos.jobs import generate_video
    registry.register("video.generate@v1", generate_video)
    registry.register("image.generate@v1", generate_images)
    registry.register("document.transform@v1", document_transform)
    registry.register("document.fill_form@v1", document_fill)
    registry.register("browser.task@v1", browser_task)
    registry.register("data.run_script@v1", run_script)
    return registry
