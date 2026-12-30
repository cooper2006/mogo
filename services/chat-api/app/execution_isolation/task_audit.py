"""Durable archive and cleanup for a task's complete script workspace."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import httpx
from pymongo import UpdateOne

from app.core.db import get_db
from app.utils.oss_uploader import AliyunOSSUploader
from .script_backend import container_backend_enabled, task_key, task_workspace
from app.core.sandbox_env import sandbox_env


logger = logging.getLogger(__name__)

MAX_AUDIT_BYTES = 512 * 1024 * 1024
MAX_INDEXED_FILES = 1000
EXCLUDED_ROOTS = {"environments", ".terminal.json", ".binding.json", ".compute-released"}


def _archive(workspace: Path) -> tuple[bytes, list[dict], list[dict]]:
    files: list[dict] = []
    calls: list[dict] = []
    total = 0
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for path in sorted(workspace.rglob("*")):
            if path.relative_to(workspace).parts[0] in EXCLUDED_ROOTS or path.is_symlink():
                continue
            if not path.is_file():
                continue
            relative = path.relative_to(workspace).as_posix()
            size = path.stat().st_size
            total += size
            if total > MAX_AUDIT_BYTES:
                raise ValueError("Audit workspace exceeds the archive limit")
            content = path.read_bytes()
            archive.writestr(relative, content)
            files.append({"path": relative, "size": size, "sha256": hashlib.sha256(content).hexdigest()})
            if path.name == "audit.json" and path.parent.parent.name == "audit":
                calls.append({"call_id": path.parent.name, **json.loads(content)})
        archive.writestr("manifest.json", json.dumps({"files": files, "calls": calls}, ensure_ascii=False))
    return memory.getvalue(), files, calls


def _manager_action(task_id: str, *, freeze: bool) -> None:
    url = sandbox_env("SANDBOX_MANAGER_URL", required=True).rstrip("/")
    token = sandbox_env("SANDBOX_MANAGER_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("Sandbox manager token is missing")
    with httpx.Client(timeout=30, trust_env=False) as client:
        endpoint = f"{url}/v1/script-tasks/{task_key(task_id)}"
        response = (
            client.post(f"{endpoint}/freeze", headers={"Authorization": f"Bearer {token}"})
            if freeze else client.delete(endpoint, headers={"Authorization": f"Bearer {token}"})
        )
        response.raise_for_status()


async def finalize_task_audit(*, message_id: str, tenant_id: str, user_id: str,
                              conversation_id: str, status: str, released: bool = False) -> bool:
    if not container_backend_enabled():
        return
    workspace = task_workspace(message_id)
    if not (workspace / "work").is_dir():
        return False
    if not released:
        await asyncio.to_thread(_manager_action, message_id, freeze=True)
    collection = get_db().sandbox_task_audits
    audit_id = f"{tenant_id}:{message_id}"
    existing = await collection.find_one({"_id": audit_id}, {"object_path": 1, "cleanup_pending": 1})
    if not existing or not existing.get("object_path"):
        archive, files, calls = await asyncio.to_thread(_archive, workspace)
        digest = hashlib.sha256(archive).hexdigest()
        storage = AliyunOSSUploader()
        _, object_path = await asyncio.to_thread(
            storage.upload_bytes_with_path, archive, user_id, f"task-{task_key(message_id)}-audit.zip",
            "application/zip",
        )
        # ③ Sandbox 执行记录：把每次 call 落为可查询的扁平文档
        # （区别于 sandbox_task_audits 的 message 级嵌套 calls[]）。
        # 只有确实存在 call 时才访问集合：无调用的任务（以及只注入
        # sandbox_task_audits 的测试替身）不应因此额外依赖该集合。
        if calls:
            flat_ops = [
                UpdateOne(
                    {"_id": f"{tenant_id}:{message_id}:{c.get('call_id')}"},
                    {"$set": {
                        "tenant_id": tenant_id, "user_id": user_id,
                        "agent_id": c.get("agent_id") or "", "message_id": message_id,
                        "conversation_id": conversation_id, "call_id": c.get("call_id"),
                        "started_at": c.get("started_at") or "",
                        "finished_at": c.get("completed_at") or "",
                        "duration_ms": c.get("duration_ms") or 0,
                        "exit_code": c.get("exit_code"),
                        "status": c.get("status") or "",
                        "rejected": (c.get("status") == "rejected"),
                        "skill_digest": c.get("skill_digest") or "",
                        "image_ref": c.get("image_ref") or "",
                    }},
                    upsert=True,
                )
                for c in calls
            ]
            await get_db().sandbox_execution_records.bulk_write(flat_ops)
        await collection.update_one(
            {"_id": audit_id},
            {"$set": {
                "tenant_id": tenant_id, "user_id": user_id,
                "conversation_id": conversation_id, "message_id": message_id,
                "status": status, "object_path": object_path, "sha256": digest,
                "file_count": len(files), "files": files[:MAX_INDEXED_FILES],
                "files_truncated": len(files) > MAX_INDEXED_FILES, "calls": calls,
                "completed_at": datetime.now(timezone.utc), "cleanup_pending": True,
            }}, upsert=True,
        )
    elif not existing.get("cleanup_pending"):
        await collection.update_one({"_id": audit_id}, {"$set": {"cleanup_pending": True}})
    # 归档完成后只标记 cleanup_pending，容器释放与 workspace 清理由
    # cleanup_task_audit 在会话锁之外执行（the finalization MUST NOT block on
    # Docker cleanup）。finalize 里再做一次 freeze=False 会把 cleanup 的
    # 失败传播回 turn 终态，破坏「归档先于释放」的契约。
    return True


async def cleanup_task_audit(*, message_id: str, audit_id: str, released: bool = False) -> bool:
    """Release archived resources without holding the conversation's run lock."""
    try:
        if not released:
            await asyncio.to_thread(_manager_action, message_id, freeze=False)
        workspace = task_workspace(message_id)
        if workspace.exists():
            await asyncio.to_thread(shutil.rmtree, workspace)
        await get_db().sandbox_task_audits.update_one(
            {"_id": audit_id}, {"$set": {"cleanup_pending": False}}
        )
        return True
    except Exception:
        logger.exception("sandbox task cleanup pending", extra={"message_id": message_id})
        return False
