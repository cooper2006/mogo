"""Document-processing job submissions must use versioned API paths."""

import io

from app.core.config import settings
from app.services import graph_jobs, wiki_jobs


def _capture_urlopen(monkeypatch, urls):
    def fake_urlopen(request, timeout=0):
        urls.append(request.full_url)
        return io.BytesIO(b'{"jobId":"job-1"}')

    monkeypatch.setattr(settings, "document_processing_base_url", "http://document-api:8200")
    monkeypatch.setattr(wiki_jobs.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(graph_jobs.urllib.request, "urlopen", fake_urlopen)


def test_wiki_and_graph_backfill_use_v1_job_paths(monkeypatch):
    urls = []
    _capture_urlopen(monkeypatch, urls)
    document = {
        "_id": "doc-1",
        "tenant_id": "tenant-1",
        "active_generation_id": "gen-1",
    }
    config = {"wiki": {"enabled": True}, "graph": {"enabled": True}}

    assert wiki_jobs._submit(document, config) == "job-1"
    assert graph_jobs._submit(document, config) == "job-1"
    assert urls == [
        "http://document-api:8200/api/v1/jobs/wiki-generate",
        "http://document-api:8200/api/v1/jobs/graph-generate",
    ]


def test_wiki_tree_and_graph_removal_use_v1_job_paths(monkeypatch):
    urls = []
    _capture_urlopen(monkeypatch, urls)
    config = {"wiki": {"enabled": True}}

    assert wiki_jobs.enqueue_wiki_tree("tenant-1", config) == "job-1"
    assert graph_jobs.enqueue_graph_removal("tenant-1", "doc-1") == "job-1"
    assert urls == [
        "http://document-api:8200/api/v1/jobs/wiki-tree-rebuild",
        "http://document-api:8200/api/v1/jobs/graph-remove",
    ]
