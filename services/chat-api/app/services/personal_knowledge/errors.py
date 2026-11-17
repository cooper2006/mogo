from __future__ import annotations


# Downstream admin-api lifecycle codes -> human-readable Chinese text.
# The browser shows `message`; `code` stays machine-readable so the UI can
# branch on it (e.g. offer "re-upload" instead of "retry").
_LIFECYCLE_MESSAGES: dict[str, str] = {
    "knowledge_not_found": "知识条目不存在或已被删除",
    "knowledge_document_unavailable": "该知识尚无可用的文档版本，请重新上传文件后再试",
    "文件内容与扩展名不匹配": "文件内容与扩展名不匹配",
    "文件类型不支持": "不支持该文件类型",
    "文件超过大小限制": "文件超过大小限制",
}


class KnowledgeLifecycleError(RuntimeError):
    """A downstream admin-api lifecycle call failed.

    The admin-api already answers with meaningful status codes (404 not
    found, 409 document unavailable, 400 invalid file...). Collapsing those
    into a plain ``RuntimeError`` turned every business failure into an
    opaque ``500 Internal Server Error`` for the browser.

    This error keeps the downstream status code and detail so the API layer
    can propagate them faithfully instead of guessing.
    """

    def __init__(self, status_code: int, detail: str, *, action: str = "") -> None:
        super().__init__(f"knowledge_lifecycle_{action}_failed:{status_code}:{detail}")
        self.status_code = int(status_code)
        self.detail = str(detail or "")
        self.action = action

    @property
    def code(self) -> str:
        """Stable machine-readable code derived from the downstream detail."""
        detail = self.detail
        if detail.startswith("{"):
            # FastAPI serializes HTTPException detail as a JSON object; the
            # upstream code lives under "code" or "detail".
            try:
                import json

                payload = json.loads(detail)
                if isinstance(payload, dict):
                    for key in ("code", "detail"):
                        value = payload.get(key)
                        if isinstance(value, str) and value:
                            return value
            except Exception:  # pragma: no cover - malformed upstream body
                pass
        return detail or "knowledge_lifecycle_failed"

    @property
    def message(self) -> str:
        """Readable text for the end user."""
        code = self.code
        if code in _LIFECYCLE_MESSAGES:
            return _LIFECYCLE_MESSAGES[code]
        return code or "知识操作失败"

    def as_detail(self) -> str:
        """Detail body for the HTTP response.

        A plain string on purpose: the user-web client renders
        ``response.data.detail`` directly in its toast (60 call sites), so an
        object here would surface as ``[object Object]``.
        """
        return self.message

