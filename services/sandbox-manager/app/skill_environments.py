"""Build and reuse isolated dependency images for immutable Skill bundles."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError
from pathlib import Path
from uuid import uuid4

from .docker_engine import DockerEngine, merged_docker_logs, split_docker_logs
from .dependency_sources import build_attempts, retryable_failure
from .skill_build_records import SkillBuildRecords, _safe_log, MAX_LOG_CHARS
from .offline_collections import record as record_offline_package
from app.sandbox_env import sandbox_env


LOG = logging.getLogger(__name__)

MAX_PENDING_IMAGES = 256


class DependencyPreparationError(RuntimeError):
    pass


class SkillEnvironments:
    def __init__(self, engine: DockerEngine) -> None:
        self.engine = engine
        self.root = Path(sandbox_env("SANDBOX_WORKSPACE_ROOT", "/workspaces")) / "skill-cache"
        self.volume = sandbox_env("SANDBOX_WORKSPACE_VOLUME", required=True)
        # 062：共享包源卷（准备容器挂此卷落盘 pip/npm/apt 缓存）。未配置时
        # offline 收集退化为空操作（记录/挂载跳过），不破坏既有准备流程。
        self.offline_volume = sandbox_env("OFFLINE_PACKAGE_VOLUME", "")
        self.offline_root = Path(sandbox_env("OFFLINE_PACKAGE_ROOT", "/offline-packages"))
        self.base_image = sandbox_env("SANDBOX_SCRIPT_IMAGE", required=True)
        self.project = sandbox_env("SANDBOX_COMPOSE_PROJECT", "mogo")
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mogo-skill-deps")
        self.lock = threading.Lock()
        self.builds = 0
        self.pending: dict[str, Future[str]] = {}
        self.records = SkillBuildRecords()

    def _skill_root(self, digest: str) -> Path:
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("Invalid Skill digest")
        bundle = self.root / digest
        roots = [path.parent for path in bundle.glob("SKILL.md")]
        roots.extend(path.parent for path in bundle.glob("*/SKILL.md"))
        if len(roots) != 1:
            raise ValueError("Skill package root is missing or ambiguous")
        return roots[0]

    def _image_name(self, digest: str) -> str | None:
        root = self._skill_root(digest)
        if not any((root / name).is_file() for name in (
            "requirements.txt", "package.json", "apt-packages.txt",
        )):
            return None
        base_id = self.engine.image_id(self.base_image)
        if not base_id:
            raise ValueError("Sandbox script base image is missing")
        key = hashlib.sha256(f"{base_id}:{digest}".encode()).hexdigest()[:40]
        return f"mogo-skill-deps:{key}"

    def start(self, digest: str, *, retry_failed: bool = False) -> str:
        image = self._image_name(digest)
        if image is None:
            return "not_required"
        if self.engine.image_id(image):
            return "ready"
        with self.lock:
            existing = self.pending.get(image)
            if existing is None or (retry_failed and existing.done() and existing.exception()):
                self.builds += 1
                existing = self.pool.submit(self._build, digest, image)
                self._remember_pending(image, existing)
        return "failed" if existing.done() and existing.exception() else "preparing"

    def _remember_pending(self, image: str, future: Future[str]) -> None:
        self.pending[image] = future
        if len(self.pending) <= MAX_PENDING_IMAGES:
            return
        for old_image, old_future in list(self.pending.items()):
            if old_future.done():
                self.pending.pop(old_image, None)
                if len(self.pending) <= MAX_PENDING_IMAGES:
                    return
        # Never evict an in-flight future: a duplicate submit would queue a
        # second _build for the same image tag. The cap applies to idle entries.

    def ready_image(self, digest: str, timeout: float = 5) -> str:
        image = self._image_name(digest)
        if image is None:
            return self.base_image
        if self.engine.image_id(image):
            return image
        if self.start(digest) == "ready":
            return image
        with self.lock:
            # Another caller may have finished the build between the image
            # check above and start(); start() then returns early without
            # registering a future, so a plain pending[image] would KeyError.
            future = self.pending.get(image)
        if future is None:
            if self.engine.image_id(image):
                return image
            raise DependencyPreparationError(
                "Skill dependency preparation is unavailable; retry shortly"
            )

        try:
            return future.result(timeout=timeout)
        except TimeoutError as exc:
            raise DependencyPreparationError("Skill dependencies are still preparing; retry shortly") from exc
        except Exception as exc:
            raise DependencyPreparationError(
                "Skill dependency preparation failed; check sandbox manager logs"
            ) from exc

    def status(self, digest: str) -> str:
        image = self._image_name(digest)
        if image is None:
            return "not_required"
        if self.engine.image_id(image):
            return "ready"
        with self.lock:
            future = self.pending.get(image)
        if future is None or (future.done() and future.exception() is None):
            # A manager restart loses in-memory futures, but the cached bundle
            # survives. Resume preparation when the installer polls again.
            return self.start(digest)
        return "failed" if future.done() and future.exception() else "preparing"

    def metrics(self):
        with self.lock:
            return dict(skill_builds=self.builds,
                        skill_preparing=sum(not job.done() for job in self.pending.values()),
                        skill_failed=sum(job.done() and job.exception() is not None for job in self.pending.values()))

    def live_output(self, digest: str) -> str:
        """Tail the running build container so the UI can show live progress."""
        response = self.engine.request("GET", "/containers/json", params={
            "filters": json.dumps({"label": ["mogo.role=skill-dependency-build", f"mogo.skill_digest={digest}"]}),
        })
        containers = response.json()
        if not containers:
            return ""
        raw = self.engine.recent_logs(containers[0]["Id"])
        return _safe_log(merged_docker_logs(raw).decode(errors="replace"))[-MAX_LOG_CHARS:]

    def _container_output(self, container_id: str, digest: str) -> tuple[bytes, bytes, str]:
        try:
            raw = self.engine.logs(container_id)
            stdout, stderr = split_docker_logs(raw)
            return stdout, stderr, merged_docker_logs(raw).decode(errors="replace")
        except Exception:
            LOG.exception("Skill dependency build output unavailable for %s", digest)
            return b"", b"", ""

    def _build(self, digest: str, image: str) -> str:
        lease = uuid4().hex
        network_id = proxy_id = None
        deadline = time.monotonic() + self._build_timeout()
        record_id: str | None = None
        try:
            base_image_id = self.engine.image_id(self.base_image) or ""
            record_id = self.records.create(digest, base_image_id)
            proxy_id = self.engine.find_compose_service(self.project, "sandbox-egress")
            network_id = self.engine.create_internal_network(f"mogo-deps-{lease}")
            self.engine.connect_network(network_id, proxy_id, ["sandbox-egress"])
            environment = [
                "HOME=/tmp",
                "HTTP_PROXY=http://sandbox-egress:3128",
                "HTTPS_PROXY=http://sandbox-egress:3128",
                "http_proxy=http://sandbox-egress:3128",
                "https_proxy=http://sandbox-egress:3128",
                "PIP_DISABLE_PIP_VERSION_CHECK=1",
                # Node 内置 Mozilla CA 库可能滞后于系统 CA 库（pip/apt 所用），
                # 导致 npm 对正常 registry 证书链报 UNABLE_TO_VERIFY_LEAF_SIGNATURE。
                # 与 pip 对齐：用系统 CA 库（Node >=22.15 支持，镜像为 node:24）。
                "NODE_OPTIONS=--use-system-ca",
                f"MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT={self._step_timeout()}",
            ]
            # 062：缓存目录指向共享包源卷（卷内不进 commit 镜像层）。
            if self.offline_volume:
                root = str(self.offline_root)
                environment.extend([
                    f"MOGO_OFFLINE_PACKAGE_ROOT={root}",
                    f"PIP_CACHE_DIR={root}/pip",
                    f"npm_config_cache={root}/npm",
                    # npm 调试日志默认写 <cache>/_logs；改指容器临时目录，
                    # 避免日志混入包源卷被当作包文件收集/导出。
                    "npm_config_logs_dir=/tmp/mogo-npm-logs",
                ])
                # apt 的 Dir::Cache::archives 通过环境变量不可靠，prepare_skill.py
                # 在成功后主动把 lists/archives 副本写进卷内对应目录。
            mounts = [{
                "Type": "volume", "Source": self.volume, "Target": "/skill",
                "ReadOnly": True,
                "VolumeOptions": {"Subpath": str(self._skill_root(digest).relative_to(self.root.parent)), "NoCopy": True},
            }]
            if self.offline_volume:
                mounts.append({
                    "Type": "volume", "Source": self.offline_volume,
                    "Target": str(self.offline_root), "ReadOnly": False,
                })
            payload = {
                "Image": self.base_image,
                "User": "0:0",
                "Entrypoint": ["python"],
                "Cmd": ["/opt/mogo-sandbox/prepare_skill.py"],
                "WorkingDir": "/tmp",
                "Env": environment,
                "HostConfig": {
                    "NetworkMode": network_id,
                    "CapDrop": ["ALL"],
                    "CapAdd": ["CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID"],
                    "SecurityOpt": ["no-new-privileges:true"],
                    "PidsLimit": 256,
                    "Memory": 2 * 1024 * 1024 * 1024,
                    "NanoCpus": 2_000_000_000,
                    "Mounts": mounts,
                },
                "Labels": {"mogo.role": "skill-dependency-build", "mogo.skill_digest": digest},
            }
            sources = build_attempts()
            for index, source in enumerate(sources):
                container_id = None
                output_captured = False
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("Skill dependency preparation exceeded its total time limit")
                    payload["Env"] = environment + source.environment()
                    container_id = self.engine.create(f"mogo-deps-{lease}-{index}", payload)
                    self.engine.start(container_id)
                    exit_code = self.engine.wait(container_id, remaining)
                    stdout, stderr, ordered_output = self._container_output(container_id, digest)
                    self.records.append_attempt(
                        digest, record_id, source=source.name, exit_code=exit_code,
                        output=ordered_output,
                    )
                    output_captured = True
                    if exit_code == 0:
                        self.engine.commit(container_id, "mogo-skill-deps", image.rsplit(":", 1)[1])
                        # 062 FR-004：成功写 kind=skill 离线包记录（旁路，失败不影响
                        # 已成功的准备）。baseImageId 用基础脚本镜像 ID（与导出
                        # manifest/import 身份校验同口径），而非派生 skill-deps 镜像。
                        if self.offline_volume:
                            try:
                                record_offline_package(
                                    self.offline_root, digest=digest, record_id=record_id,
                                    source=source.name, base_image_id=base_image_id,
                                    skill_root=self._skill_root(digest),
                                )
                            except Exception:
                                LOG.warning("Offline package record failed for %s", digest, exc_info=True)
                        self.records.finish(digest, record_id, "ready", "Image prepared")
                        return image
                    detail = (stderr or stdout)[-4000:].decode(errors="replace")
                    if index < len(sources) - 1 and retryable_failure(detail):
                        LOG.warning("Skill dependency source %s failed; retrying with %s for %s: %s", source.name, sources[index + 1].name, digest, detail)
                        continue
                    raise RuntimeError(f"Skill dependency installation failed using {source.name}: {detail}")
                finally:
                    if container_id:
                        if not output_captured:
                            _, _, ordered_output = self._container_output(container_id, digest)
                            self.records.append_attempt(
                                digest, record_id, source=source.name, exit_code=-1,
                                output=ordered_output,
                            )
                        self.engine.remove(container_id)
            raise RuntimeError("Skill dependency installation failed after all sources")
        except Exception:
            if record_id:
                self.records.finish(digest, record_id, "failed", "Preparation failed; see sandbox manager logs for infrastructure errors")
            LOG.exception("Skill dependency build failed for %s", digest)
            raise
        finally:
            if network_id:
                try:
                    if proxy_id:
                        self.engine.disconnect_network(network_id, proxy_id)
                finally:
                    self.engine.remove_network(network_id)

    @staticmethod
    def _step_timeout() -> int:
        return SkillEnvironments._bounded_timeout("MOGO_SKILL_DEPENDENCY_STEP_TIMEOUT", 480, 60, 1200)

    @staticmethod
    def _build_timeout() -> int:
        return SkillEnvironments._bounded_timeout("MOGO_SKILL_DEPENDENCY_BUILD_TIMEOUT", 1800, 300, 3600)

    @staticmethod
    def _bounded_timeout(name: str, default: int, minimum: int, maximum: int) -> int:
        try:
            value = int(os.environ.get(name, str(default)))
        except ValueError:
            value = default
        return max(minimum, min(value, maximum))
