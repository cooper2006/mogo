"""Regression tests for deterministic document parse failure handling."""

from __future__ import annotations

import importlib.util
import sys
import types

import pytest


def _install_celery_stub() -> None:
    """Minimal in-process Celery stub for environments without the dependency."""
    celery = types.ModuleType("celery")

    class _Request(dict):
        retries = 0

    class Task:
        def __init__(self) -> None:
            self.request = _Request()
            self.max_retries = 3

        def __call__(self, *args, **kwargs):
            return self.run(*args, **kwargs)

        def apply_async(self, args=None, kwargs=None, **options):
            return None

        def retry(self, exc=None, countdown=None, **kwargs):
            raise RuntimeError("retry-signalled")

    class Celery:
        def __init__(self, name, broker=None, backend=None, include=None) -> None:
            self.conf = types.SimpleNamespace(update=lambda **kwargs: None)

        def task(self, *args, **kwargs):
            def decorator(fn):
                base = kwargs.get("base", Task)
                task = base()
                task.max_retries = kwargs.get("max_retries", 3)
                task.run = fn.__get__(task, base)
                return task
            return decorator

    celery.Task = Task
    celery.Celery = Celery
    sys.modules["celery"] = celery


if importlib.util.find_spec("celery") is None:
    _install_celery_stub()

from app.tasks import document_parsing as task_module


_PAYLOAD = {
    "documentId": "doc-1",
    "source": {"storageKey": "uploads/file.pdf"},
    "artifacts": {"storagePrefix": "parsed"},
    "callback": {
        "url": "http://127.0.0.1:8101/api/v1/knowledge/documents/callback",
        "token": "cb-token",
    },
}


def test_value_error_fails_without_retry(monkeypatch) -> None:
    events: list = []

    def _raise(job_id, request):
        raise ValueError("bad input")

    def _retry(**kwargs):
        raise AssertionError("deterministic error must not be retried")

    monkeypatch.setattr(task_module, "mark_job_running", lambda job_id: events.append("running") or True)
    monkeypatch.setattr(
        task_module, "mark_job_failed", lambda job_id, msg: events.append(("failed", msg))
    )
    monkeypatch.setattr(
        task_module,
        "post_parse_failure_callback",
        lambda job_id, request, msg: events.append(("callback", msg)),
    )
    monkeypatch.setattr(task_module, "run_document_parse", _raise)
    monkeypatch.setattr(task_module.document_parse_task, "retry", _retry)

    with pytest.raises(ValueError, match="bad input"):
        task_module.document_parse_task("job-1", _PAYLOAD)

    assert events[0] == "running"
    assert ("failed", "bad input") in events
    assert ("callback", "bad input") in events


def test_generic_error_still_retries(monkeypatch) -> None:
    retried: list = []

    def _raise(job_id, request):
        raise RuntimeError("transient failure")

    def _retry(**kwargs):
        retried.append(kwargs)
        raise RuntimeError("retry-signalled")

    monkeypatch.setattr(task_module, "mark_job_running", lambda job_id: True)
    monkeypatch.setattr(task_module, "run_document_parse", _raise)
    monkeypatch.setattr(task_module.document_parse_task, "retry", _retry)

    with pytest.raises(RuntimeError, match="retry-signalled"):
        task_module.document_parse_task("job-1", _PAYLOAD)

    assert len(retried) == 1
    assert retried[0]["countdown"] == 15


def test_parse_failure_callback_transport_error_is_swallowed(monkeypatch) -> None:
    from app.domain.jobs import ParseDocumentJobRequest
    from app.services import document_parsing_service as service

    def _fail(*_args, **_kwargs):
        raise RuntimeError("callback endpoint unreachable")

    monkeypatch.setattr(service, "post_callback", _fail)
    request = ParseDocumentJobRequest.model_validate(_PAYLOAD)
    service.post_parse_failure_callback("job-1", request, "bad input")


def test_preview_failure_callback_transport_error_is_swallowed(monkeypatch) -> None:
    from app.domain.jobs import PreviewConvertJobRequest
    from app.services import preview_conversion_service as service

    def _fail(*_args, **_kwargs):
        raise RuntimeError("callback endpoint unreachable")

    monkeypatch.setattr(service, "post_callback", _fail)
    payload = {
        "documentId": "doc-1",
        "source": {"storageKey": "uploads/file.docx", "filename": "file.docx"},
        "target": {"storageKey": "preview/doc-1.pdf", "mimeType": "application/pdf"},
        "callback": _PAYLOAD["callback"],
    }
    request = PreviewConvertJobRequest.model_validate(payload)
    service.post_preview_failure_callback("job-1", request, "conversion failed")
