from __future__ import annotations

import io

import pytest
from fastapi import HTTPException

from app.api.routes import knowledge_documents


class _OversizedStorage:
    def open_file(self, storage_key: str):
        return io.BytesIO(b"x" * (knowledge_documents.MAX_JSON_STORAGE_BYTES + 1))


def test_read_json_storage_rejects_oversized_metadata(monkeypatch):
    monkeypatch.setattr(knowledge_documents, "get_storage_service", lambda storage_type: _OversizedStorage())
    with pytest.raises(HTTPException) as error:
        knowledge_documents._read_json_storage("local", "chunks.json")
    assert error.value.status_code == 413
