"""Round 23 audit regression tests for bounded document I/O and config values."""

from __future__ import annotations

import json
import urllib.error
from io import BytesIO
from pathlib import Path

import pytest

from app.common.numeric_limits import bounded_int
from app.services import bounded_copy


def test_write_bounded_rejects_declared_oversized_source(monkeypatch):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 8)
    with pytest.raises(ValueError, match="size limit"):
        bounded_copy.write_bounded(BytesIO(b"123"), BytesIO(), "9")


def test_write_bounded_rejects_stream_exceeding_limit(monkeypatch):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 4)
    with pytest.raises(ValueError, match="size limit"):
        bounded_copy.write_bounded(BytesIO(b"12345"), BytesIO())


def test_write_bounded_copies_within_limit(monkeypatch):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 8)
    output = BytesIO()
    bounded_copy.write_bounded(BytesIO(b"12345"), output)
    assert output.getvalue() == b"12345"


def test_write_bounded_accepts_non_numeric_content_length(monkeypatch):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 8)
    output = BytesIO()
    bounded_copy.write_bounded(BytesIO(b"123"), output, "unknown")
    assert output.getvalue() == b"123"


def test_read_text_bounded_rejects_oversized_file(monkeypatch, tmp_path):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 4)
    path = tmp_path / "text.txt"
    path.write_text("12345", encoding="utf-8")
    with pytest.raises(ValueError, match="size limit"):
        bounded_copy.read_text_bounded(path)


def test_read_text_bounded_reads_file_within_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(bounded_copy, "MAX_SOURCE_BYTES", 64)
    path = tmp_path / "text.txt"
    path.write_text("hello", encoding="utf-8")
    assert bounded_copy.read_text_bounded(path) == "hello"


@pytest.mark.parametrize(
    ("value", "default", "minimum", "maximum", "expected"),
    [
        ("100000", 32, 1, 512, 512),
        ("0", 32, 1, 512, 1),
        ("not-a-number", 32, 1, 512, 32),
        (None, 10, 1, 120, 10),
        (50, 10, 1, 120, 50),
    ],
)
def test_bounded_int_clamps_untrusted_configuration(value, default, minimum, maximum, expected):
    assert bounded_int(value, default, minimum, maximum) == expected


def test_document_services_use_bounded_helpers():
    from app.services import document_parsing_service, preview_conversion_service

    parsing_source = Path(document_parsing_service.__file__).read_text(encoding="utf-8")
    preview_source = Path(preview_conversion_service.__file__).read_text(encoding="utf-8")
    assert "write_bounded(source, output)" in parsing_source
    assert "write_bounded(source, output)" in preview_source
    assert "read_text_bounded(path)" in parsing_source


def test_embedding_provider_clamps_batch_size_and_timeout(monkeypatch):
    from app.services import embedding_provider

    captured = {}

    def fake_resolve(tenant_id, model_id, kind):
        return {"baseUrl": "http://127.0.0.1:1", "model": "test"}

    def fake_model_center(texts, *, runtime, batch_size, timeout, max_batch_chars, main_id="", model_id=""):
        captured.update(batch_size=batch_size, timeout=timeout)
        return [[0.1] for _ in texts]

    monkeypatch.setattr(embedding_provider, "resolve_model_instance", fake_resolve)
    monkeypatch.setattr(embedding_provider, "_model_center_embed_texts", fake_model_center)
    embedding_provider.embed_texts(
        ["a"],
        {"embedding": {"provider": "model_center", "batchSize": 999999, "timeoutSeconds": 999999}},
    )
    assert captured == {"batch_size": 512, "timeout": 120}


def test_dashscope_rerank_clamps_top_k_and_timeout(monkeypatch):
    from app.services import reranker_provider

    captured = {}

    def fake_open(request, *, timeout):
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        raise urllib.error.URLError("stop here")

    monkeypatch.setattr(reranker_provider.settings, "dashscope_api_key", "test-key")
    monkeypatch.setattr(reranker_provider, "open_no_redirect_url", fake_open)
    with pytest.raises(reranker_provider.RerankerError):
        reranker_provider._dashscope_rerank(
            "q",
            [{"text": "document"}],
            {"endpoint": "https://example.invalid/rerank", "topK": 99999, "timeoutSeconds": 99999},
        )
    assert captured["timeout"] == 120
    assert captured["payload"]["parameters"]["top_n"] == 1