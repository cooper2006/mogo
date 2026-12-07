from unittest.mock import patch

from app.services.vector_store import WeaviateVectorStore, _weaviate_page_no


def _chunk(page_no=None):
    chunk = {
        "tenant_id": "tenant-1",
        "document_id": "doc-1",
        "chunk_id": "chunk-1",
        "text": "hello",
    }
    if page_no is not None:
        chunk["page_no"] = page_no
    return chunk


def _upserted_properties(page_no):
    captured = {}
    store = WeaviateVectorStore({})

    def fake_request(method, path, body=None, *, allow_404=False):
        captured.update(body or {})
        return []

    with patch.object(store, "_request_json", side_effect=fake_request):
        store.upsert_chunks([_chunk(page_no)], [[0.1]])
    return captured["objects"][0]["properties"]


def test_page_no_normalization():
    assert _weaviate_page_no("1") == 1
    assert _weaviate_page_no(0) == 0
    assert _weaviate_page_no(3) == 3
    assert _weaviate_page_no(None) is None
    assert _weaviate_page_no("") is None
    assert _weaviate_page_no("cover") is None


def test_upsert_sends_integer_page_no():
    properties = _upserted_properties("1")
    assert properties["pageNo"] == 1
    assert isinstance(properties["pageNo"], int)


def test_upsert_omits_missing_page_no():
    properties = _upserted_properties(None)
    assert "pageNo" not in properties


def test_upsert_omits_invalid_page_no():
    properties = _upserted_properties("cover")
    assert "pageNo" not in properties
