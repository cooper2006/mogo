from __future__ import annotations

from app.domain.jobs import ParseDocumentJobRequest
from app.repositories.job_repository import mark_job_failed, mark_job_running
from app.services.document_parsing_service import post_parse_failure_callback, run_document_parse
from app.tasks.base import TracedTask
from app.workers.celery_app import celery_app


@celery_app.task(name="document.parse", base=TracedTask, bind=True, max_retries=2)
def document_parse_task(self, job_id: str, payload: dict) -> None:
    request = ParseDocumentJobRequest.model_validate(payload)
    try:
        if not mark_job_running(job_id):
            return
        run_document_parse(job_id, request)
    except (ValueError, TypeError) as exc:
        # Deterministic input/format errors will never succeed on a retry.
        message = str(exc)
        mark_job_failed(job_id, message)
        post_parse_failure_callback(job_id, request, message)
        raise
    except Exception as exc:
        message = str(exc)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=15 * (self.request.retries + 1))
        mark_job_failed(job_id, message)
        post_parse_failure_callback(job_id, request, message)
        raise
