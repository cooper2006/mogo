#!/usr/bin/env python3
"""062 T021：机检 sandbox-manager 的镜像 tag 是否与运行栈一致。

背景（062 Phase C）：sandbox-manager 用 `MOGO_SANDBOX_RUNTIME_IMAGE` /
`MOGO_SANDBOX_SCRIPT_IMAGE` 拉准备容器与插件运行时。这两个 tag 若落后于实际
运行的 dsh-runtime-host / sandbox-script，就会出现 2026-11-17 的原始故障
（环境漂移：`dsh-runtime-host:8ecaf61e` 而运行栈已到 `ba636c34` → 导出报
`Plugin runtime image is unavailable`）。

检查三项：
1. `MOGO_SANDBOX_RUNTIME_IMAGE` == 运行中 dsh-runtime-host 容器的镜像；
2. `MOGO_SANDBOX_SCRIPT_IMAGE` == 运行中 sandbox-script 容器的镜像（若存在）；
3. 两个 tag 指向的镜像在本地 daemon 中确实存在（离线环境拉不到等于不可用）。

用法：
    python3 scripts/check_sandbox_image_alignment.py
    python3 scripts/check_sandbox_image_alignment.py --context mogo-remote
    python3 scripts/check_sandbox_image_alignment.py --json

Exit code：0 = 对齐；1 = 漂移或缺失；2 = 找不到 sandbox-manager 容器（栈未启动）。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def _docker(ctx: str | None, *args: str) -> str:
    cmd = ["docker"]
    if ctx:
        cmd += ["--context", ctx]
    cmd += list(args)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"docker {' '.join(args)} 失败")
    return proc.stdout.strip()


def _find_container(ctx: str | None, needle: str) -> str | None:
    """按名字片段找运行中的容器（compose 项目名可能不是 mogo）。"""
    try:
        names = _docker(ctx, "ps", "--format", "{{.Names}}").splitlines()
    except RuntimeError:
        return None
    for name in names:
        if needle in name:
            return name
    return None


def _container_image(ctx: str | None, name: str) -> str:
    return _docker(ctx, "inspect", name, "--format", "{{.Config.Image}}")


def _container_env(ctx: str | None, name: str, key: str) -> str:
    raw = _docker(ctx, "inspect", name, "--format", "{{json .Config.Env}}")
    for item in json.loads(raw or "[]"):
        if item.startswith(f"{key}="):
            return item.split("=", 1)[1]
    return ""


def _image_exists(ctx: str | None, ref: str) -> bool:
    try:
        _docker(ctx, "image", "inspect", ref, "--format", "{{.Id}}")
        return True
    except RuntimeError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="062 T021 sandbox 镜像 tag 对齐机检")
    parser.add_argument("--context", default="", help="docker context（默认当前 context）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    ctx = args.context or None

    manager = _find_container(ctx, "sandbox-manager")
    if not manager:
        print("[error] 未找到运行中的 sandbox-manager 容器（栈未启动？）", file=sys.stderr)
        sys.exit(2)

    runtime_ref = _container_env(ctx, manager, "MOGO_SANDBOX_RUNTIME_IMAGE")
    script_ref = _container_env(ctx, manager, "MOGO_SANDBOX_SCRIPT_IMAGE")

    findings: list[dict[str, object]] = []
    drifted = False

    dsh = _find_container(ctx, "dsh-runtime-host")
    if dsh:
        actual = _container_image(ctx, dsh)
        ok = bool(runtime_ref) and runtime_ref == actual
        drifted |= not ok
        findings.append({
            "check": "runtime-image-matches-running",
            "manager_env": runtime_ref,
            "running_container": dsh,
            "running_image": actual,
            "ok": ok,
        })
    else:
        findings.append({
            "check": "runtime-image-matches-running",
            "note": "未找到运行中的 dsh-runtime-host，无法确认镜像 tag 与运行栈一致",
            "ok": False,
        })
        drifted = True

    script_container = _find_container(ctx, "sandbox-script")
    if script_container:
        actual = _container_image(ctx, script_container)
        ok = bool(script_ref) and script_ref == actual
        drifted |= not ok
        findings.append({
            "check": "script-image-matches-running",
            "manager_env": script_ref,
            "running_container": script_container,
            "running_image": actual,
            "ok": ok,
        })

    for key, ref in (("runtime", runtime_ref), ("script", script_ref)):
        exists = _image_exists(ctx, ref) if ref else False
        drifted |= not exists
        findings.append({
            "check": f"{key}-image-present-locally",
            "image": ref,
            "ok": exists,
        })

    if args.json:
        print(json.dumps({"container": manager, "drifted": drifted, "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        print(f"sandbox-manager 容器: {manager}")
        for f in findings:
            mark = "✓" if f.get("ok") else "✗"
            detail = f.get("note") or " ".join(
                f"{k}={v}" for k, v in f.items() if k not in {"check", "ok"}
            )
            print(f"  {mark} {f['check']}: {detail}")
        if drifted:
            print("\n处置：按 specs/062-offline-package-auto-collection/quickstart.md 的"
                  "「统一 tag 重建」命令显式传 *_IMAGE 并 --force-recreate sandbox-manager。")
        else:
            print("\n✅ sandbox 镜像 tag 与运行栈一致。")

    sys.exit(1 if drifted else 0)


if __name__ == "__main__":
    main()
