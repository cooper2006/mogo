"""Read-only Docker deployment inventory for the administrator status page."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .docker_engine import DockerEngine
from .dsh_version import running_dsh_version
from .sandbox_image_inventory import inventory as sandbox_images
from app.sandbox_env import sandbox_env


SERVICES = (
    "gateway", "admin-web", "user-web", "admin-api", "chat-api",
    "dsh-runtime-host", "document-api", "document-worker", "mongo",
    "redis", "weaviate", "neo4j", "sandbox-manager", "sandbox-egress", "deployment-observer",
)
SANDBOX_SERVICES = frozenset({"sandbox-manager", "sandbox-egress"})
LOG = logging.getLogger(__name__)


def deployment_record() -> dict:
    path = Path(sandbox_env("DEPLOYMENT_RECORD", "/deployment/deployment.json"))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: data.get(key) for key in ("upgradedAt", "version", "commit") if isinstance(data.get(key), str)}


def recorded_images() -> dict[str, str]:
    path = Path(sandbox_env("DEPLOYMENT_IMAGES", "/deployment/image-ids.txt"))
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    pairs = (line.split(" ", 1) for line in lines if " " in line)
    return {name: image_id for name, image_id in pairs if name in (*SERVICES, "analytics-worker") and image_id.startswith("sha256:")}


def inventory(engine: DockerEngine) -> dict:
    project = sandbox_env("SANDBOX_COMPOSE_PROJECT", "mogo")
    response = engine.request("GET", "/containers/json", params={
        "all": 1, "filters": json.dumps({"label": [f"com.docker.compose.project={project}"]}),
    })
    rows = {item.get("Labels", {}).get("com.docker.compose.service"): item for item in response.json()}
    expected_images = recorded_images()
    record = deployment_record()
    sandbox_enabled = "sandbox-manager" in rows or "sandbox-egress" in rows
    # image-ids.txt 由部署脚本按「本次升级实际启动的容器」写入（见
    # deploy/cli/deployment-status.sh mogo_record_deployment），它是本次部署
    # 拓扑的权威清单。profile 可选服务（mongo=dev、panweidb=panweidb profile）
    # 不在所选 profile 里时既不在记录里也不会有容器——缺席应视为「未启用」，
    # 而不是「缺失」告警，否则 panweidb 后端部署的部署状态页永远黄色。
    # 记录里登记了却没起来的容器，才是真正的「缺失」。
    optional = {name for name in SERVICES if name not in expected_images}
    services = []
    image_revisions: dict[str, str] = {}
    names = SERVICES
    if "analytics-worker" in rows or os.getenv("MOGO_ANALYTICS_EXPECTED") == "1" or "analytics-worker" in expected_images:
        names += ("analytics-worker",)
    for name in names:
        row = rows.get(name)
        if row is None:
            if name in SANDBOX_SERVICES and not sandbox_enabled:
                status = "disabled"
            elif name in optional:
                status = "disabled"
            else:
                status = "missing"
            services.append({"name": name, "status": status})
            continue
        try:
            details = engine.inspect(row["Id"])
        except Exception:
            details = {"Id": row["Id"], "Image": row.get("ImageID"), "State": {"Status": row.get("State") or "unknown"}}
        state = details.get("State") or {}
        health = (state.get("Health") or {}).get("Status") or "unknown"
        image_id = str(details.get("Image") or row.get("ImageID") or "")
        image_name = str((details.get("Config") or {}).get("Image") or row.get("Image") or "")
        if image_id and image_id not in image_revisions:
            try:
                image_details = engine.request("GET", f"/images/{image_id}/json").json()
                image_revisions[image_id] = str((image_details.get("Config") or {}).get("Labels", {}).get("org.opencontainers.image.revision") or "")
            except Exception:
                image_revisions[image_id] = ""
        version_mismatch = bool(expected_images.get(name) and expected_images[name] != image_id)
        services.append({
            "name": name,
            "status": str(state.get("Status") or "unknown"),
            "health": health,
            "image": image_name,
            "imageId": image_id,
            "revision": image_revisions.get(image_id, ""),
            "versionMismatch": version_mismatch,
            "containerId": str(details.get("Id") or row["Id"]),
            "createdAt": details.get("Created"),
            "startedAt": state.get("StartedAt"),
            "restarts": int(details.get("RestartCount") or 0),
        })
    # 本地构建的镜像会把 GIT_SHA 写成 "unknown"（见 admin-api Dockerfile），
    # 这个占位值不是真实 revision，不能当成唯一源码版本覆盖部署记录。
    revisions = sorted({
        service["revision"] for service in services
        if service.get("revision") and service["revision"] not in {"unknown", ""}
        and service["name"] not in {"mongo", "redis", "weaviate"}
    })

    record["revisions"] = revisions
    # 本地构建镜像往往没有 OCI revision label；此时不要抹掉 deployment.json
    # 里由部署脚本写入的源码 commit，否则「代码版本」永远显示 unknown。
    record["commit"] = revisions[0] if len(revisions) == 1 else (record.get("commit") or "")
    record["dshVersion"] = running_dsh_version(engine, str((rows.get("dsh-runtime-host") or {}).get("Id") or ""))
    image_name = sandbox_env("SANDBOX_SCRIPT_IMAGE", "").strip()
    script_image = {"image": image_name, "imageId": "", "available": False}
    if image_name:
        try:
            image = engine.request("GET", f"/images/{image_name}/json").json()
            script_image = {"image": image_name, "imageId": str(image.get("Id") or ""), "available": True}
        except Exception:
            LOG.debug("script image %s not available locally", image_name, exc_info=True)
    return {
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "deployment": record,
        "services": services,
        "scriptImage": script_image,
        "sandboxImages": sandbox_images(engine, services),
    }
