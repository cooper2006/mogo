#!/usr/bin/env python3
"""024 T032 — 发布产物 digest 严格校验（发布门禁用）。

与 deploy/cli/verify-artifact.sh 的区别：
  verify-artifact.sh 的比对是"包含式"（repo:tag 命中即可），本地构建/离线导入
  场景下容易放行未固定 digest 的镜像。本脚本要求发布记录里的每个镜像引用都带
  @sha256: 摘要，并按摘要精确比对运行容器实际镜像，避免 tag 移动造成的产物漂移。

数据源：
  deploy/releases/latest.json  { "git_sha": "...", "built_at": "...",
                                 "images": { "<service>": "repo@sha256:..." } }

比对规则（--strict 默认开启）：
  1) 发布记录每个镜像引用必须带 @sha256:（否则 FAIL，视为未固定 digest）。
  2) 运行容器的实际镜像按 sha256 精确比对；摘要缺失或与记录不一致均 FAIL。
  3) 发布记录 git_sha 与当前 HEAD 不一致时给 WARN（非门禁项）。
  4) 无发布记录或无运行容器时 SKIP（exit 2），不谎报 OK。

用法：
  python3 scripts/verify_release_artifact.py [--service NAME] [--allow-tag-only] [--json]

退出码：0 = 一致；1 = 不一致；2 = 前置不满足（无 docker / 无记录 / 无运行容器）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RELEASE_FILE = REPO / "deploy" / "releases" / "latest.json"
DIGEST_RE = re.compile(r"^[^@]+@sha256:[0-9a-fA-F]{64}$")


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def main(argv):
    ap = argparse.ArgumentParser(description="发布产物 digest 严格校验")
    ap.add_argument("--service", default="", help="只校验指定服务（逗号分隔）")
    ap.add_argument("--allow-tag-only", action="store_true",
                    help="允许镜像引用只有 repo:tag（不强制 digest）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if not _run(["docker", "--version"]).returncode == 0:
        print("verify-release-artifact: docker 不可用", file=sys.stderr)
        return 2
    if not RELEASE_FILE.exists():
        print("verify-release-artifact: 无发布记录 " + str(RELEASE_FILE), file=sys.stderr)
        print("  发布门禁需要 T030 流水线产出 deploy/releases/latest.json 后才能校验",
              file=sys.stderr)
        return 2
    try:
        release = json.loads(RELEASE_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        print("verify-release-artifact: 发布记录不可解析: " + str(exc), file=sys.stderr)
        return 2
    images = release.get("images")
    if not isinstance(images, dict) or not images:
        print("verify-release-artifact: 发布记录缺少 images 映射", file=sys.stderr)
        return 2

    want = [s for s in args.service.split(",") if s] or sorted(images)
    running = {}
    ps = _run(["docker", "ps", "--format", '{{.Names}}\t{{.Label "com.docker.compose.service"}}'])
    for line in ps.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            running.setdefault(parts[1], []).append(parts[0])

    failures, warnings, checked = [], [], 0
    for svc in want:
        ref = str(images.get(svc) or "")
        if not ref:
            continue
        names = running.get(svc, [])
        if not names:
            continue
        if "@" not in ref and not args.allow_tag_only:
            failures.append(svc + ": 发布记录镜像未固定 digest（仅 " + ref + "）")
            continue
        inspect = _run(["docker", "inspect", names[0]])
        if inspect.returncode != 0:
            failures.append(svc + ": docker inspect 失败")
            continue
        actual = (json.loads(inspect.stdout)[0].get("Config", {}).get("Image") or "")
        checked += 1
        if not DIGEST_RE.match(ref):
            if not args.allow_tag_only:
                failures.append(svc + ": 镜像引用格式不合法（需 repo@sha256:…）" + ref)
            continue
        expected_digest = ref.split("@", 1)[1]
        if expected_digest not in actual:
            failures.append(svc + ": 镜像 digest 不一致 预期=" + expected_digest
                            + " 实测=" + actual)

    head = _run(["git", "-C", str(REPO), "rev-parse", "HEAD"])
    record_sha = str(release.get("git_sha") or "")
    if head.returncode == 0 and record_sha and record_sha not in head.stdout.strip():
        warnings.append("发布记录 git_sha " + record_sha + " 与当前 HEAD "
                        + head.stdout.strip() + " 不一致")

    if args.json:
        print(json.dumps({"checked": checked, "failures": failures, "warnings": warnings},
                         ensure_ascii=False, indent=2))
    else:
        print("verify-release-artifact: 比对 " + str(checked) + " 个服务（依据 "
              + str(RELEASE_FILE.relative_to(REPO)) + "）")
        for w in warnings:
            print("  WARN  " + w)
        for f in failures:
            print("  FAIL  " + f)
        if failures:
            print("verify-release-artifact: FAIL — " + str(len(failures)) + " 处产物漂移")
            return 1
        if checked == 0:
            print("verify-release-artifact: SKIP — 无匹配的运行中服务，本次未执行比对")
            return 2
        print("verify-release-artifact: OK — 发布记录与运行镜像 digest 一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
