from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from app.domain.jobs import PreviewConvertJobRequest
from app.integrations.callbacks.admin_api_client import post_callback
from app.integrations.converters.libreoffice import convert_office_to_pdf
from app.integrations.storage import get_storage_adapter
from app.repositories.job_repository import mark_job_succeeded, update_job_progress
from app.services.bounded_copy import write_bounded


logger = logging.getLogger(__name__)


def run_preview_conversion(job_id: str, request: PreviewConvertJobRequest) -> None:
    source_storage = get_storage_adapter(request.source.storageType)
    target_storage = get_storage_adapter(request.target.storageType)
    with tempfile.TemporaryDirectory(prefix="askai-preview-") as temp_dir:
        temp_path = Path(temp_dir)
        suffix = Path(request.source.filename or request.source.storageKey).suffix or ".document"
        source_path = temp_path / f"source{suffix}"
        with source_storage.open_file(request.source.storageKey) as source, source_path.open("wb") as output:
            write_bounded(source, output)
        update_job_progress(job_id, 35)

        pdf_path = convert_office_to_pdf(source_path, temp_path)
        update_job_progress(job_id, 75)
        with pdf_path.open("rb") as pdf_file:
            target_storage.put_file(pdf_file, request.target.storageKey)

    result = {
        "previewKey": request.target.storageKey,
        "previewMimeType": request.target.mimeType or "application/pdf",
    }
    update_job_progress(job_id, 90)
    # Persist the local terminal state before notifying admin-api; a callback
    # transport failure must not trigger a non-idempotent duplicate delivery.
    mark_job_succeeded(job_id, result)
    try:
        post_callback(
            request.callback.url,
            request.callback.token,
            {
                "jobId": job_id,
                "status": "succeeded",
                "previewKey": result["previewKey"],
                "previewMimeType": result["previewMimeType"],
                "error": "",
            },
        )
    except Exception:
        logger.warning(
            "success callback failed after job succeeded",
            extra={"jobId": job_id},
            exc_info=True,
        )


def post_preview_failure_callback(job_id: str, request: PreviewConvertJobRequest, error: str) -> None:
    # Callback delivery failure must not mask the local terminal state or turn a
    # conversion failure into an unbounded Celery retry loop.
    try:
        post_callback(
            request.callback.url,
            request.callback.token,
            {
                "jobId": job_id,
                "status": "failed",
                "previewKey": "",
                "previewMimeType": "",
                "error": error[:2000],
            },
        )
    except Exception:
        logger.warning(
            "failure callback failed after job failed",
            extra={"jobId": job_id},
            exc_info=True,
        )
