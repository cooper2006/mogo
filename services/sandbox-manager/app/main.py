"""Narrow control-plane API for per-job containers."""

from __future__ import annotations

import hmac
import httpx
import logging
import os
import threading
from uuid import uuid4
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .docker_engine import DockerEngine, ScriptExecutionTimeout
from .jobs import ScriptJobs

LOG = logging.getLogger(__name__)
from .plugin_runtimes import PluginRuntimes
from .skill_environments import DependencyPreparationError
from .skill_build_records import MAX_LOG_CHARS, SkillBuildRecords
from .task_containers import TaskContainers
from .offline_routes import router as offline_router
from .image_archive_routes import router as image_archive_router
from .json_body_limit import JsonBodyLimitMiddleware
from app.sandbox_env import sandbox_env


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 上次进程退出时处于 preparing 的准备记录，重启后应标记为 interrupted，
    # 否则前端会一直停在「准备中」。
    SkillBuildRecords().recover_interrupted()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(JsonBodyLimitMiddleware)
# 离线包导入导出与 Sandbox 镜像归档：A1 合并时这两组路由被回退，
# 导致 /v1/offline-packages 与 /v1/sandbox-images 全部 404。
app.include_router(offline_router)
app.include_router(image_archive_router)
_jobs: ScriptJobs | None = None
_plugins: PluginRuntimes | None = None
_tasks: TaskContainers | None = None
_jobs_lock = threading.Lock()
_instance_id = uuid4().hex


def jobs() -> ScriptJobs:
    global _jobs
    with _jobs_lock:
        if _jobs is None:
            _jobs = ScriptJobs(DockerEngine())
    return _jobs


def plugins() -> PluginRuntimes:
    global _plugins
    with _jobs_lock:
        if _plugins is None:
            _plugins = PluginRuntimes(DockerEngine())
    return _plugins


def tasks() -> TaskContainers:
    global _tasks
    with _jobs_lock:
        if _tasks is None:
            _tasks = TaskContainers(DockerEngine())
    return _tasks


class ExecuteScriptRequest(BaseModel):
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class ExecuteTaskCallRequest(BaseModel):
    task_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    call_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class CreatePluginRuntimeRequest(BaseModel):
    isolation_key: str = Field(min_length=1, max_length=512)


class UpdateSettingsRequest(BaseModel):
    max_pending: int | None = Field(default=None, ge=0, le=100)
    # Literal 让非法值在 pydantic 层直接 422，不到 store；off 为默认安全侧。
    runtime_mode: Literal["off", "on_demand", "forced"] | None = None


class PrepareSkillRequest(BaseModel):
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def _authorize(authorization: str | None) -> None:
    # 前缀已统一为 MOGO_，密钥在 bootstrap 时写入同一个名字。
    # 用 .get 而不是 os.environ[...]：密钥缺失时返回 401 而不是抛 KeyError 变 500。
    token = sandbox_env("SANDBOX_MANAGER_TOKEN")
    supplied = (authorization or "").removeprefix("Bearer ")
    if not token or not supplied or not hmac.compare_digest(
        supplied.encode("utf-8", "surrogatepass"), token.encode("utf-8", "surrogatepass")
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
def health(authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        with DockerEngine() as engine:
            engine.request("GET", "/_ping")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Docker Engine unavailable") from exc
    return {"ok": True, **jobs().status(), **plugins().status()}


@app.get("/v1/readiness")
def readiness(authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    from .readiness import script_readiness
    return script_readiness()


@app.get("/v1/skill-environments/base")
def skill_environment_base(authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    image = sandbox_env("SANDBOX_SCRIPT_IMAGE").strip()
    engine = DockerEngine()
    try:
        return {"instanceId": _instance_id, "baseImageId": engine.image_id(image) if image else ""}
    finally:
        engine.client.close()


@app.post("/v1/script-jobs")
def run_script(payload: ExecuteScriptRequest, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        return jobs().execute(payload.job_id)
    except ScriptExecutionTimeout as exc:
        raise HTTPException(
            status_code=504,
            detail={"code": "SCRIPT_EXECUTION_TIMEOUT", "timeout_seconds": exc.seconds},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DependencyPreparationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@app.post("/v1/script-task-calls")
def run_task_call(payload: ExecuteTaskCallRequest, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        return tasks().execute(payload.task_id, payload.call_id)
    except ScriptExecutionTimeout as exc:
        raise HTTPException(
            status_code=504,
            detail={"code": "SCRIPT_EXECUTION_TIMEOUT", "timeout_seconds": exc.seconds},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DependencyPreparationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        if "Sandbox task was disposed" in str(exc):
            raise HTTPException(status_code=409, detail="Sandbox task was disposed") from exc
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(status_code=409, detail="Sandbox task was disposed") from exc
        raise


@app.delete("/v1/script-tasks/{task_id}")
def dispose_task(task_id: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        tasks().dispose(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"disposed": True}


@app.post("/v1/script-tasks/{task_id}/freeze")
def freeze_task(task_id: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        tasks().freeze(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"frozen": True}


@app.post("/v1/skill-environments", status_code=202)
def prepare_skill(payload: PrepareSkillRequest, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        return {"status": jobs().environments.start(payload.digest, retry_failed=True)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/v1/skill-environments/{digest}")
def skill_environment_status(digest: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        return {"status": jobs().environments.status(digest)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/v1/skill-environments/{digest}/records")
def skill_environment_records(digest: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        return {"items": jobs().environments.records.list(digest)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/v1/skill-environments/{digest}/records/{record_id}")
def skill_environment_record(digest: str, record_id: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    try:
        record = jobs().environments.records.get(digest, record_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Preparation record not found")
    if record["status"] == "preparing":
        # 正在构建时把运行中容器的实时日志拼到历史记录尾部。
        try:
            live = jobs().environments.live_output(digest)
            combined = record["log"] + live
            record["truncated"] = record["truncated"] or len(combined) > MAX_LOG_CHARS
            record["log"] = combined[-MAX_LOG_CHARS:]
        except Exception:
            LOG.debug("live build log unavailable for %s", digest, exc_info=True)
    return record


@app.get("/v1/settings")
def get_settings(authorization: str | None = Header(default=None)) -> dict:
    """Runtime placement settings for the chat-api control-plane reader."""
    _authorize(authorization)
    return jobs().settings()


@app.put("/v1/settings")
def update_settings(payload: UpdateSettingsRequest, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    result: dict[str, object] = {}
    if payload.max_pending is not None:
        result.update(jobs().set_max_pending(payload.max_pending))
    if payload.runtime_mode is not None:
        result.update(jobs().set_runtime_mode(payload.runtime_mode))
    if not result:
        raise HTTPException(status_code=400, detail="No setting supplied")
    return result


@app.post("/v1/plugin-runtimes")
def create_plugin_runtime(payload: CreatePluginRuntimeRequest, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    return plugins().create(payload.isolation_key)


@app.delete("/v1/plugin-runtimes/{lease_id}")
def dispose_plugin_runtime(lease_id: str, authorization: str | None = Header(default=None)) -> dict:
    _authorize(authorization)
    plugins().dispose(lease_id)
    return {"disposed": True}
