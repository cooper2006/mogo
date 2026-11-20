"""离线 bundle 必须走「前置解包阶段」，不得在主阶段直接 bind 挂载 tar。

背景（2026-11-20 实测）：`--mount=type=bind,source=<bundle>.tar.gz` 虽然不产生
镜像层，却让**所在 RUN 每次构建都 cache miss** —— 同平台、同 bundle、同参数
重复构建仍只有 5%~10% 命中，pip/apt/playwright/pnpm 四步全量重跑：

| 服务 | 改造前（重复构建） | 改造后 |
| --- | --- | --- |
| chat-api | 3m24s（冷构建 11m17s） | 1~2s |
| dsh-runtime-host | 16m | 3s |
| document-api | 17m23s | 2s |
| admin-web | 12m21s | 1s |
| admin-api | 2m40s | 1s |
| user-web（`Dockerfile.prod`） | 7m57s | 0.5s |
| user-web（`Dockerfile.prod`） | 7m57s | 0.5s |

做法：每个用到 bundle 的 Dockerfile 顶部加 `FROM ... AS offline-bundles`，在其中
`COPY` + `tar -xzf` 到 `/out/<kind>`；主阶段用
`--mount=type=bind,from=offline-bundles,source=/out/<kind>` 只读挂载。

本测试锁死这条约定，避免后续有人"顺手"改回 bind tar 挂载而无声退化成慢构建。
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: 用到离线 bundle 的 Dockerfile（与 docs/offline-bundle-system.md 的清单一致）
DOCKERFILES = (
    "services/chat-api/Dockerfile",
    "services/admin-api/Dockerfile",
    "services/document-parser/Dockerfile",
    "services/chat-api/dsh/runtime-host/Dockerfile",
    "apps/admin-web/Dockerfile",
    # user-web 的正式构建走 Dockerfile.prod（同目录的 Dockerfile 只用于 vite dev）
    "apps/user-web/Dockerfile.prod",
)

BUNDLE_BIND = re.compile(r"--mount=type=bind,source=[\w-]*bundle\.tar\.gz")


def _read(rel: str) -> str:
    path = REPO_ROOT / rel
    assert path.is_file(), f"缺少 {rel}"
    return path.read_text(encoding="utf-8")


def test_no_direct_bundle_bind_mounts() -> None:
    offenders = []
    for rel in DOCKERFILES:
        for lineno, line in enumerate(_read(rel).splitlines(), start=1):
            stripped = line.lstrip()
            # 注释里会引用旧写法作为反例，只校验真正的指令行
            if stripped.startswith("#"):
                continue
            if BUNDLE_BIND.search(line):
                offenders.append(f"{rel}:{lineno}: {line.strip()}")
    assert not offenders, (
        "以下位置仍在主阶段直接 bind 挂载 bundle tar —— 每次构建都会 cache miss，"
        "请改为前置 `offline-bundles` 阶段（见 docs/offline-bundle-system.md"
        "「为什么解包要单独一个阶段」）：\n  " + "\n  ".join(offenders)
    )


def test_offline_bundles_stage_present() -> None:
    for rel in DOCKERFILES:
        src = _read(rel)
        assert "AS offline-bundles" in src, f"{rel} 缺少 offline-bundles 解包阶段"
        assert "from=offline-bundles" in src, (
            f"{rel} 的主阶段没有从 offline-bundles 阶段挂载解包结果"
        )


def test_extraction_stage_tolerates_placeholder_bundle() -> None:
    """占位 bundle（<1KB，入库的占位文件）解包会失败，必须容忍并回退联网。"""
    for rel in DOCKERFILES:
        src = _read(rel)
        stage = src[src.index("AS offline-bundles"):]
        stage = stage[: stage.index("\nFROM ")]
        assert "tar -xzf" in stage
        assert "|| true" in stage, (
            f"{rel} 的解包阶段必须容忍占位 bundle（tar ... || true），否则离线依赖"
            "缺失时构建直接失败而不是回退联网"
        )


def test_no_rm_of_readonly_mounts() -> None:
    """解包产物是只读 bind 挂载，RUN 里 rm 它会以 exit 1 失败（2026-11-20 踩过）。"""
    bad = re.compile(r"rm -rf [^\n]*/tmp/(pip-wheels|apt-offline|pnpm-offline|docling-models)")
    offenders = []
    for rel in DOCKERFILES:
        for lineno, line in enumerate(_read(rel).splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            if bad.search(line):
                offenders.append(f"{rel}:{lineno}: {line.strip()}")
    assert not offenders, (
        "以下位置清理了只读挂载目录，会让构建以 exit 1 失败（删掉该 rm 或改成 true）：\n  "
        + "\n  ".join(offenders)
    )
