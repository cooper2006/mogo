"""镜像命名与本地引擎约定（2026-11-20 定型）。

锁三件事，避免回退成历史上的错误写法：

1. **默认本地 context = `orbstack`**：kiri 引擎已下线，脚本默认值若回到 `kiri`，
   不带参数运行会直接连不上（`docker --context kiri inspect` 失败）。
2. **registry 前缀只能来自变量**：`REMOTE_IMAGE_REGISTRY`（推送）/ `APP_IMAGE_REGISTRY`
   （清理），默认取 `MOGO_IMAGE_REGISTRY`。硬编码 `ghcr.io/mogoai` 是永远拉不到的
   分发名，切换后会让清理逻辑静默失效（2026-11-20 实测 prune 匹配不到任何镜像）。
3. **清理只碰 10 个应用仓库**：切到本地 Harbor 后，`movo-mongo` / `movo-redis` /
   `movo-weaviate` 与应镜像同属 `movo` 项目 —— 不按仓库名限定就会把基础镜像删掉。
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

PUSH = "deploy/production/deploy-remote-push.sh"
PRUNE = "deploy/production/prune-old-app-images.sh"
SWITCH = "deploy/production/switch-base-image-arch.sh"


def _read(rel: str) -> str:
    path = REPO_ROOT / rel
    assert path.is_file(), f"缺少 {rel}"
    return path.read_text(encoding="utf-8")


def test_default_local_context_is_orbstack() -> None:
    assert 'LOCAL_CONTEXT="${LOCAL_CONTEXT:-orbstack}"' in _read(PUSH)
    assert 'LOCAL_CONTEXT="${LOCAL_CONTEXT:-orbstack}"' in _read(PRUNE)
    assert 'CTX="${MOGO_DOCKER_CONTEXT:-orbstack}"' in _read(SWITCH)


def test_no_hardcoded_ghcr_registry_in_commands() -> None:
    """只允许出现在注释里作为历史说明；指令行不得硬编码。"""
    offenders = []
    for rel in (PUSH, PRUNE):
        for lineno, line in enumerate(_read(rel).splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            if "ghcr.io/mogoai" in line:
                offenders.append(f"{rel}:{lineno}: {line.strip()}")
    assert not offenders, "以下指令行仍硬编码 ghcr.io/mogoai，应改用 registry 变量：\n  " + "\n  ".join(offenders)


def test_registry_variables_are_defined() -> None:
    push = _read(PUSH)
    assert 'REMOTE_IMAGE_REGISTRY="${REMOTE_IMAGE_REGISTRY:-${MOGO_IMAGE_REGISTRY:-' in push
    prune = _read(PRUNE)
    assert 'APP_IMAGE_REGISTRY="${APP_IMAGE_REGISTRY:-' in prune


def test_prune_matches_only_application_repos() -> None:
    src = _read(PRUNE)
    assert "APP_IMAGES=(" in src
    # 枚举必须同时带 registry 前缀与应用仓库名过滤
    assert re.search(r'grep -E "\^\$\{registry_re\}/\(\$\{app_re\}\)', src), (
        "prune 的镜像枚举必须同时限定 registry 前缀与 10 个应用仓库名，"
        "否则会把 movo-mongo/redis/weaviate 等基础镜像当成旧版本删除"
    )


def test_prune_keep_refs_use_variable() -> None:
    src = _read(PRUNE)
    assert 'keep_refs+=("${APP_IMAGE_REGISTRY}/${svc}:${MOGO_VERSION}")' in src
