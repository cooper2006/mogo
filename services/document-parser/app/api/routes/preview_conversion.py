from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.error_locale import localize_detail
from app.core.config import settings
from app.core.security import verify_service_token
from app.domain.jobs import PreviewConvertJobRequest, PreviewConvertJobResponse
from app.repositories.job_repository import create_job, get_job, mark_job_failed
from app.services.preview_conversion_service import post_preview_failure_callback
from app.tasks.preview_conversion import preview_convert_task

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/jobs/preview-convert", status_code=status.HTTP_202_ACCEPTED)
async def create_preview_convert_job(
    payload: PreviewConvertJobRequest,
    _: None = Depends(verify_service_token),
) -> PreviewConvertJobResponse:
    job_id = f"preview_{uuid.uuid4().hex}"
    job_payload = payload.model_dump()
    create_job(job_id, "preview_convert", job_payload)
    try:
        preview_convert_task.apply_async(
            args=[job_id, job_payload],
            task_id=job_id,
            queue=settings.celery_queue,
        )
    except Exception as exc:
        mark_job_failed(job_id, str(exc))
        try:
            post_preview_failure_callback(job_id, payload, str(exc))
        except Exception:
            logger.warning("enqueue-failure callback failed", extra={"jobId": job_id}, exc_info=True)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="任务队列不可用") from exc
    return PreviewConvertJobResponse(jobId=job_id, status="queued")


@router.get("/jobs/{job_id}")
async def get_processing_job(job_id: str, request: Request, _: None = Depends(verify_service_token)) -> dict:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    # Only expose display fields. The stored payload carries the worker Bearer
    # callback token (callback.token); returning the raw document would leak it
    # to any service-token holder that knows a jobId.
    safe_fields = (
        "jobId", "jobType", "documentId", "status", "progress", "attempts",
        "result", "error", "createdAt", "updatedAt", "startedAt", "finishedAt",
    )
    view = {key: job[key] for key in safe_fields if key in job}
    error = view.get("error")
    if isinstance(error, str) and error:
        localized = localize_detail(error, status.HTTP_503_SERVICE_UNAVAILABLE, request.headers.get("accept-language"))
        if localized != error:
            view["error"] = localized
    return view
