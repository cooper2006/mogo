"""Public, secret-free identity for desktop compatibility checks."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.request

from fastapi import APIRouter

router = APIRouter(tags=["desktop-release"])
logger = logging.getLogger(__name__)

_SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


def _deployed_release() -> dict[str, str]:
    """Read the code version recorded by the deployment status service."""
    base = os.environ.get("MOGO_DEPLOYMENT_STATUS_URL", "").strip().rstrip("/")
    token = os.environ.get("MOGO_SANDBOX_MANAGER_TOKEN", "").strip()
    if not base or not token:
        return {}
    request = urllib.request.Request(
        f"{base}/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=5) as response:
            data = json.loads(response.read(1024 * 1024).decode("utf-8"))
    except Exception as exc:
        logger.debug("deployment status unavailable for desktop release: %s", exc)
        return {}
    deployment = data.get("deployment") if isinstance(data, dict) else None
    if not isinstance(deployment, dict):
        return {}
    commit = deployment.get("commit")
    version = deployment.get("version")
    source_revision = commit.strip() if isinstance(commit, str) else ""
    raw_version = version.strip() if isinstance(version, str) else ""
    # `deployment.version` is normally the image tag (a short git SHA), not a
    # release version. Only expose it when it is an actual semantic version;
    # otherwise the About dialog renders `source_revision` as the code version.
    source_version = raw_version if _SEMVER_RE.fullmatch(raw_version) else ""
    return {"source_revision": source_revision, "source_version": source_version}


@router.get("/desktop/release")
def desktop_release() -> dict[str, str]:
    deployed = _deployed_release()
    return {
        "source_revision": deployed.get("source_revision") or os.getenv("MOGO_SOURCE_REVISION", "").strip(),
        "source_version": deployed.get("source_version") or os.getenv("MOGO_SOURCE_VERSION", "").strip(),
    }
