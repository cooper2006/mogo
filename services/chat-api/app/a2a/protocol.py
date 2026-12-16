"""A2A JSON-RPC protocol shapes (012 FR-2 / FR-7 / FR-10).

Standard methods: ``message/send`` (dispatch), ``tasks/get`` (status),
``tasks/result`` (result). Errors follow the JSON-RPC spec; a MOGO gatekeeper
denial is mapped into the server-error range with the denial reason preserved
(FR-7) so callers can distinguish "rejected by governance" from other failures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

# A2A standard method names (FR-2).
METHOD_MESSAGE_SEND = "message/send"
METHOD_TASKS_GET = "tasks/get"
METHOD_TASKS_RESULT = "tasks/result"
SUPPORTED_METHODS = (METHOD_MESSAGE_SEND, METHOD_TASKS_GET, METHOD_TASKS_RESULT)

# JSON-RPC standard error codes.
ERROR_PARSE = -32700
ERROR_INVALID_REQUEST = -32600
ERROR_METHOD_NOT_FOUND = -32601
ERROR_INVALID_PARAMS = -32602
ERROR_INTERNAL = -32603
# Server-error range used for governance denials (FR-7).
ERROR_MOGO_DENIED = -32000

ERROR_CODES: dict[str, int] = {
    "parse_error": ERROR_PARSE,
    "invalid_request": ERROR_INVALID_REQUEST,
    "method_not_found": ERROR_METHOD_NOT_FOUND,
    "invalid_params": ERROR_INVALID_PARAMS,
    "internal_error": ERROR_INTERNAL,
    "mogo_denied": ERROR_MOGO_DENIED,
}

# Hard cap for the in-process task lifecycle map: the oldest entry is
# evicted on overflow so repeated message/send calls cannot grow it forever.
TASK_LIFECYCLE_MAX_TASKS = 10000


class TaskState(str, Enum):
    SUBMITTED = "submitted"
    WORKING = "working"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class JsonRpcRequest:
    method: str
    params: dict[str, Any] = field(default_factory=dict)
    id: Any = None
    jsonrpc: str = "2.0"

    def validate(self) -> Optional["JsonRpcError"]:
        if self.jsonrpc != "2.0":
            return JsonRpcError(ERROR_INVALID_REQUEST, "jsonrpc must be '2.0'")
        if self.method not in SUPPORTED_METHODS:
            return JsonRpcError(ERROR_METHOD_NOT_FOUND, f"unsupported method: {self.method}")
        if not isinstance(self.params, dict):
            return JsonRpcError(ERROR_INVALID_PARAMS, "params must be an object")
        return None


@dataclass
class JsonRpcError:
    code: int
    message: str
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data:
            payload["data"] = self.data
        return payload


@dataclass
class JsonRpcResponse:
    id: Any = None
    result: Optional[dict[str, Any]] = None
    error: Optional[JsonRpcError] = None
    jsonrpc: str = "2.0"

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": self.jsonrpc, "id": self.id}
        if self.error is not None:
            payload["error"] = self.error.as_dict()
        else:
            payload["result"] = self.result or {}
        return payload


def rpc_error_from_denial(*, layer: str, reason: str, status_code: Optional[int] = None) -> JsonRpcError:
    """Map a gatekeeper denial into a JSON-RPC error (FR-7)."""
    return JsonRpcError(
        ERROR_MOGO_DENIED,
        "调用被治理层拒绝",
        data={"layer": layer, "reason": reason, "statusCode": status_code},
    )


class TaskLifecycle:
    """Tracks task state and enforces ``task id`` idempotency (FR-10).

    B4 (2026-11-16 design review): tasks are keyed on ``(tenant_id, task_id)``
    so that two tenants that happen to use the same external ``task_id``
    cannot collide (or replay each other's task). The legacy no-tenant API
    remains available for backwards compatibility; callers that do not
    supply a tenant_id fall back to ``""`` (platform-wide / unscoped).
    """

    def __init__(self, *, max_tasks: int = TASK_LIFECYCLE_MAX_TASKS) -> None:
        self._max_tasks = max(1, int(max_tasks))
        self._tasks: dict[tuple[str, str], dict[str, Any]] = {}
        # Keep a flat task-id -> task alias map so existing callers that look
        # up by task_id alone (pre-B4) keep working for the common single-tenant
        # case. The alias is updated on submit; on collision (same task_id
        # under different tenants) the first writer wins — the composite key
        # is the authoritative lookup, the alias is best-effort.
        self._by_task_id: dict[str, tuple[str, str]] = {}

    @staticmethod
    def _key(tenant_id: str, task_id: str) -> tuple[str, str]:
        return (str(tenant_id or ""), str(task_id or ""))

    def submit(
        self,
        task_id: str,
        *,
        tenant_id: str = "",
        payload: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Register a task; returns ``(task, created)``.

        ``created`` is False when the ``(tenant_id, task_id)`` pair already
        exists (idempotent replay within the same tenant).
        """
        key = self._key(tenant_id, task_id)
        existing = self._tasks.get(key)
        if existing is not None:
            return existing, False
        if len(self._tasks) >= self._max_tasks:
            oldest_key = next(iter(self._tasks))
            self._tasks.pop(oldest_key, None)
            alias = oldest_key[1]
            if self._by_task_id.get(alias) == oldest_key:
                self._by_task_id.pop(alias, None)
        task = {
            "id": task_id,
            "tenant_id": str(tenant_id or ""),
            "state": TaskState.SUBMITTED.value,
            "payload": dict(payload or {}),
            "result": None,
            "error": None,
        }
        self._tasks[key] = task
        alias = str(task_id or "")
        if alias and alias not in self._by_task_id:
            self._by_task_id[alias] = key
        return task, True

    def get(self, task_id: str, *, tenant_id: str = "") -> Optional[dict[str, Any]]:
        key = self._key(tenant_id, task_id)
        task = self._tasks.get(key)
        if task is not None:
            return task
        # Legacy fallback: resolve by task_id alone (pre-B4 callers).
        if not tenant_id:
            alias_key = self._by_task_id.get(str(task_id or ""))
            if alias_key:
                task = self._tasks.get(alias_key)
                if task is not None and not task.get("tenant_id"):
                    return task
        return None

    def set_state(self, task_id: str, state: str, *, tenant_id: str = "") -> Optional[dict[str, Any]]:
        task = self.get(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        task["state"] = state
        return task

    def complete(self, task_id: str, result: dict[str, Any], *, tenant_id: str = "") -> Optional[dict[str, Any]]:
        task = self.get(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        task["state"] = TaskState.COMPLETED.value
        task["result"] = dict(result)
        return task

    def fail(self, task_id: str, error: JsonRpcError, *, tenant_id: str = "") -> Optional[dict[str, Any]]:
        task = self.get(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        task["state"] = TaskState.FAILED.value
        task["error"] = error.as_dict()
        return task

    def result(self, task_id: str, *, tenant_id: str = "") -> Optional[dict[str, Any]]:
        task = self.get(task_id, tenant_id=tenant_id)
        if task is None:
            return None
        return {
            "id": task["id"],
            "state": task["state"],
            "result": task.get("result"),
            "error": task.get("error"),
        }


__all__ = [
    "TaskState",
    "TaskLifecycle",
    "METHOD_MESSAGE_SEND",
    "METHOD_TASKS_GET",
    "METHOD_TASKS_RESULT",
    "SUPPORTED_METHODS",
    "ERROR_PARSE",
    "ERROR_INVALID_REQUEST",
    "ERROR_METHOD_NOT_FOUND",
    "ERROR_INVALID_PARAMS",
    "ERROR_INTERNAL",
    "ERROR_MOGO_DENIED",
    "ERROR_CODES",
    "JsonRpcRequest",
    "JsonRpcResponse",
    "JsonRpcError",
    "rpc_error_from_denial",
]
