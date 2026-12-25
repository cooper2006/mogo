"""Small, allowlisted Docker Engine client for ephemeral jobs."""

from __future__ import annotations

import json
import time

import httpx

MAX_CAPTURED_OUTPUT_BYTES = 4 * 1024 * 1024


def _read_bounded_log_stream(response, limit: int = MAX_CAPTURED_OUTPUT_BYTES) -> bytes:
    """Read a Docker multiplexed stream up to ``limit`` bytes, dropping the rest."""
    buf = bytearray()
    for chunk in response.iter_bytes():
        buf.extend(chunk)
        if len(buf) >= limit:
            break
    accepted = 0
    offset = 0
    while offset + 8 <= len(buf):
        size = int.from_bytes(buf[offset + 4:offset + 8], "big")
        frame_end = offset + 8 + size
        if frame_end > len(buf) or frame_end > limit:
            break
        accepted = frame_end
        offset = frame_end
    return bytes(buf[:accepted])


def split_docker_logs(raw: bytes) -> tuple[bytes, bytes]:
    stdout = bytearray()
    stderr = bytearray()
    offset = 0
    while offset + 8 <= len(raw):
        stream = raw[offset]
        size = int.from_bytes(raw[offset + 4:offset + 8], "big")
        offset += 8
        if size > len(raw) - offset:
            raise ValueError("Docker returned a truncated log frame")
        target = stderr if stream == 2 else stdout
        target.extend(raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError("Docker returned an invalid log frame")
    return bytes(stdout), bytes(stderr)


def merged_docker_logs(raw: bytes) -> bytes:
    """Preserve Docker's interleaved stdout/stderr frame order."""
    output = bytearray()
    offset = 0
    while offset + 8 <= len(raw):
        size = int.from_bytes(raw[offset + 4:offset + 8], "big")
        offset += 8
        if size > len(raw) - offset:
            raise ValueError("Docker returned a truncated log frame")
        output.extend(raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError("Docker returned an invalid log frame")
    return bytes(output)


class ScriptExecutionTimeout(TimeoutError):
    """Docker stopped responding while the script was running."""

    def __init__(self, seconds: float):
        super().__init__(f"Script execution timed out after {seconds:g} seconds")
        self.seconds = seconds


class DockerEngine:
    def __init__(self, socket_path: str = "/var/run/docker.sock") -> None:
        self.client = httpx.Client(
            base_url="http://docker/v1.45",
            transport=httpx.HTTPTransport(uds=socket_path),
            timeout=120,
            trust_env=False,
        )

    def __enter__(self) -> "DockerEngine":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.client.close()

    def close(self) -> None:
        self.client.close()

    def request(self, method: str, path: str, **kwargs):
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        return response

    def create(self, name: str, payload: dict) -> str:
        return self.request("POST", "/containers/create", params={"name": name}, json=payload).json()["Id"]

    def start(self, container_id: str) -> None:
        self.request("POST", f"/containers/{container_id}/start")

    def wait(self, container_id: str, timeout: float) -> int:
        response = self.client.post(f"/containers/{container_id}/wait", params={"condition": "not-running"}, timeout=timeout)
        response.raise_for_status()
        return int(response.json()["StatusCode"])

    def logs(self, container_id: str) -> bytes:
        with self.client.stream(
            "GET", f"/containers/{container_id}/logs",
            params={"stdout": 1, "stderr": 1},
        ) as response:
            response.raise_for_status()
            return _read_bounded_log_stream(response)

    def recent_logs(self, container_id: str, lines: int = 200) -> bytes:
        """Tail logs of a still-running build container for live output."""
        with self.client.stream(
            "GET", f"/containers/{container_id}/logs",
            params={"stdout": 1, "stderr": 1, "tail": lines},
        ) as response:
            response.raise_for_status()
            return _read_bounded_log_stream(response)

    def _kill_exec(self, exec_id: str) -> None:
        try:
            self.request("POST", f"/exec/{exec_id}/kill")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in {304, 404, 409}:
                raise

    def execute(self, container_id: str, command: list[str], timeout: float) -> tuple[int, bytes, bytes]:
        created = self.request("POST", f"/containers/{container_id}/exec", json={
            "AttachStdout": True, "AttachStderr": True, "Cmd": command,
            "User": "65534:65534", "WorkingDir": "/job/work",
        }).json()["Id"]
        deadline = time.monotonic() + timeout
        timed_out = False
        truncated = False
        buf = bytearray()
        try:
            with self.client.stream(
                "POST", f"/exec/{created}/start",
                json={"Detach": False, "Tty": False}, timeout=min(70, timeout),
            ) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    buf.extend(chunk)
                    if len(buf) >= MAX_CAPTURED_OUTPUT_BYTES:
                        truncated = True
                        break
        except httpx.ReadTimeout as exc:
            raise ScriptExecutionTimeout(timeout) from exc

        if timed_out or truncated:
            self._kill_exec(created)
        if timed_out:
            raise ScriptExecutionTimeout(timeout)

        accepted = 0
        offset = 0
        while offset + 8 <= len(buf):
            size = int.from_bytes(buf[offset + 4:offset + 8], "big")
            frame_end = offset + 8 + size
            if frame_end > len(buf) or frame_end > MAX_CAPTURED_OUTPUT_BYTES:
                break
            accepted = frame_end
            offset = frame_end
        raw = bytes(buf[:accepted])

        status = self.request("GET", f"/exec/{created}/json").json()
        if status.get("ExitCode") is None:
            self._kill_exec(created)
            raise ScriptExecutionTimeout(timeout)
        stdout, stderr = split_docker_logs(raw)
        return int(status["ExitCode"]), stdout, stderr

    def kill(self, container_id: str) -> None:
        try:
            self.request("POST", f"/containers/{container_id}/kill")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in {304, 404, 409}:
                raise

    def inspect(self, container_id: str) -> dict:
        return self.request("GET", f"/containers/{container_id}/json").json()

    def remove(self, container_id: str) -> None:
        try:
            self.request("DELETE", f"/containers/{container_id}", params={"force": 1, "v": 1})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                raise

    def create_outbound_network(self, name: str) -> str:
        """任务脚本专用网络：允许外部访问（e4a0b4fc 起开放出网沙箱）。"""
        payload = {
            "Name": name, "Driver": "bridge", "Internal": False,
            "CheckDuplicate": True,
            "Labels": {"mogo.role": "sandbox-script-network"},
        }
        return self.request("POST", "/networks/create", json=payload).json()["Id"]

    def create_internal_network(self, name: str) -> str:
        payload = {
            "Name": name, "Driver": "bridge", "Internal": True,
            "CheckDuplicate": True,
            "Labels": {"mogo.role": "sandbox-job-network"},
        }
        return self.request("POST", "/networks/create", json=payload).json()["Id"]

    def connect_network(self, network_id: str, container_id: str, aliases: list[str] | None = None) -> None:
        self.request("POST", f"/networks/{network_id}/connect", json={
            "Container": container_id,
            "EndpointConfig": {"Aliases": aliases or []},
        })

    def disconnect_network(self, network_id: str, container_id: str) -> None:
        try:
            self.request("POST", f"/networks/{network_id}/disconnect", json={"Container": container_id, "Force": True})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in {403, 404}:
                raise

    def remove_network(self, network_id: str) -> None:
        try:
            self.request("DELETE", f"/networks/{network_id}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                raise

    def find_compose_service(self, project: str, service: str) -> str:
        filters = {"label": [f"com.docker.compose.project={project}", f"com.docker.compose.service={service}"]}
        rows = self.request("GET", "/containers/json", params={"filters": json.dumps(filters)}).json()
        if len(rows) != 1:
            raise RuntimeError(f"Expected one running {service} container for project {project}")
        return rows[0]["Id"]

    def image_id(self, name: str) -> str | None:
        try:
            return str(self.request("GET", f"/images/{name}/json").json()["Id"])
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise

    def commit(self, container_id: str, repository: str, tag: str) -> str:
        return str(self.request("POST", "/commit", params={
            "container": container_id, "repo": repository, "tag": tag,
        }, timeout=300).json()["Id"])
