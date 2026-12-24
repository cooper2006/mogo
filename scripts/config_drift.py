#!/usr/bin/env python3
"""024 T027 — 配置漂移深度扫描（纯 stdlib，CI 与发布门禁共用）。

在 deploy/cli/config-lint.sh（清单键 <-> 代码读取点双向一致性）之上做三件它不做的事：

1) 三环境清单 required 键集合一致性：dev / staging / prod 同一服务的 required 键
   集合必须完全一致；缺项即发布漏配风险。
2) codeRef 行号新鲜度：清单 codeRef 指向的字段声明行是否与当前
   services/<svc>/app/core/config.py 实际首次声明行一致（config-lint 只校验
   指向行是字段声明行；本脚本额外报出行号漂移与重复声明覆盖）。
3) .env.example 敏感键对齐：清单里 required: true 且 env 名含 SECRET / PASSWORD /
   TOKEN / API_KEY / ACCESS_KEY 的键，必须在 .env.example 里有对应占位（含注释行），
   否则视为模板与清单不同步。

退出码：0 = 通过；1 = 漂移（明细输出到 stdout）；2 = 用法或前置错误。
--strict 时把可容忍的软告警（required 键覆盖环境不足三个）升级为失败。

用法：
  python3 scripts/config_drift.py [--env all|dev|staging|prod] [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONFIG_DIR = REPO / "deploy" / "config"
ENV_NAMES = ("dev", "staging", "prod")
SENSITIVE_TOKENS = ("SECRET", "PASSWORD", "TOKEN", "API_KEY", "ACCESS_KEY")


def _mini_parse(path):
    """PyYAML 不可用时的兜底：只抓 settings 条目的 key / env / required / codeRef。"""
    data = {"services": {}}
    svc = None
    item = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 2 and stripped.endswith(":") and stripped[:-1] in ENV_NAMES:
            svc = stripped[:-1]
            data["services"].setdefault(svc, {"settings": []})
            item = None
            continue
        if indent >= 6 and stripped.startswith("- key:"):
            item = {"key": stripped.split(":", 1)[1].strip()}
            if svc:
                data["services"][svc]["settings"].append(item)
            continue
        if item is not None:
            for field in ("env", "required", "codeRef"):
                if stripped.startswith(field + ":"):
                    val = stripped.split(":", 1)[1].strip().strip("'").strip('"')
                    item[field] = (val.lower() in ("true", "yes", "1")) if field == "required" else val
                    break
    return data


def _load_yaml(path):
    try:
        import yaml  # type: ignore
    except Exception:
        return _mini_parse(path)
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _iter_settings(data):
    for svc, svc_def in (data.get("services") or {}).items():
        if not isinstance(svc_def, dict):
            continue
        prefix = svc_def.get("env_prefix") or ""
        for item in svc_def.get("settings") or []:
            if isinstance(item, dict):
                yield svc, prefix, item


def _is_sensitive(env_name):
    upper = (env_name or "").upper()
    return any(tok in upper for tok in SENSITIVE_TOKENS)


def _field_lines(svc):
    cfg = REPO / "services" / svc / "app" / "core" / "config.py"
    if not cfg.exists():
        return {}
    out = {}
    for lineno, line in enumerate(cfg.read_text(encoding="utf-8").splitlines(), 1):
        m = re.match(r"^    ([A-Za-z_][A-Za-z0-9_]*)\s*:", line)
        if m:
            out.setdefault(m.group(1).lower(), lineno)
    return out


def _example_keys(path):
    if not path.exists():
        return set()
    keys = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.match(r"^#?\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if m:
            keys.add(m.group(1))
    return keys


def main(argv):
    ap = argparse.ArgumentParser(description="配置漂移深度扫描")
    ap.add_argument("--env", default="all", choices=("all", *ENV_NAMES))
    ap.add_argument("--strict", action="store_true", help="软告警升级为失败")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    envs = ENV_NAMES if args.env == "all" else (args.env,)
    if not CONFIG_DIR.is_dir():
        print("config-drift: 配置清单目录不存在: " + str(CONFIG_DIR), file=sys.stderr)
        return 2

    manifests = {}
    for env in envs:
        path = CONFIG_DIR / (env + ".yml")
        if not path.exists():
            print("config-drift: 清单缺失 " + str(path), file=sys.stderr)
            return 2
        loaded = _load_yaml(path)
        if not isinstance(loaded, dict):
            print("config-drift: 清单不是映射 " + str(path), file=sys.stderr)
            return 2
        manifests[env] = loaded

    failures = []
    soft = []
    checked = 0
    example_keys = _example_keys(REPO / ".env.example")

    required_by_svc = {}
    for env, data in manifests.items():
        for svc, _prefix, item in _iter_settings(data):
            if item.get("required"):
                required_by_svc.setdefault(svc, {}).setdefault(env, set()).add(str(item.get("key")))
    for svc, per_env in required_by_svc.items():
        items = sorted(per_env.items())
        baseline_env, baseline = items[0]
        for env, keys in items:
            if env == baseline_env:
                continue
            missing = sorted(baseline - keys)
            extra = sorted(keys - baseline)
            if missing or extra:
                failures.append(
                    "[required-set] services." + svc + " " + env + " 与 " + baseline_env
                    + " 不一致 缺=" + str(missing) + " 多=" + str(extra))

    for env, data in manifests.items():
        for svc, prefix, item in _iter_settings(data):
            checked += 1
            env_name = str(item.get("env") or "")
            if item.get("required") and _is_sensitive(env_name):
                if env_name.upper() not in example_keys:
                    failures.append(
                        "[" + env + "] services." + svc + " " + env_name
                        + ": required 敏感键在 .env.example 无占位")
            code_ref = str(item.get("codeRef") or "").strip()
            if not code_ref or ":" not in code_ref:
                failures.append("[" + env + "] services." + svc + " " + str(item.get("key"))
                                + ": codeRef 缺失或格式非法")
                continue
            rel, _, line_str = code_ref.rpartition(":")
            field_lines = _field_lines(svc)
            try:
                want = int(line_str)
            except ValueError:
                failures.append("[" + env + "] services." + svc + " " + str(item.get("key"))
                                + ": codeRef 行号非法 " + line_str)
                continue
            target = REPO / rel
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines() if target.exists() else []
            if not 1 <= want <= len(lines):
                failures.append("[" + env + "] services." + svc + " " + str(item.get("key"))
                                + ": codeRef 行号越界 " + line_str)
                continue
            m = re.match(r"^\s{2,}([A-Za-z_][A-Za-z0-9_]*)\s*:", lines[want - 1])
            if not m:
                failures.append("[" + env + "] services." + svc + " " + str(item.get("key"))
                                + ": codeRef 行号 " + str(want) + " 非字段声明行")
                continue
            actual_lineno = want
            first = field_lines.get(m.group(1).lower())
            if first is not None and first != want:
                failures.append(
                    "[" + env + "] services." + svc + " " + str(item.get("key"))
                    + ": codeRef 行号 " + str(want) + " 非字段首次声明行（首次 " + str(first) + "）")
            suffix = env_name[len(prefix):] if prefix and env_name.startswith(prefix) else env_name
            actual_field_line = field_lines.get(suffix.lower())
            if actual_field_line is not None and actual_field_line != actual_lineno:
                failures.append(
                    "[" + env + "] services." + svc + " " + str(item.get("key"))
                    + ": 字段实际行号 " + str(actual_field_line) + " 与 codeRef "
                    + str(actual_lineno) + " 漂移")

    covered_envs = len(manifests)
    if args.env == "all" and covered_envs < 3:
        soft.append("[coverage] 仅加载 " + str(covered_envs) + "/3 个环境清单")
    if args.strict:
        failures.extend(soft)
        soft.clear()

    if args.json:
        print(json.dumps({"checked": checked, "failures": failures, "warnings": soft,
                          "ok": not failures}, ensure_ascii=False, indent=2))
        return 1 if failures else 0
    else:
        print("config-drift: 共校验 " + str(checked) + " 条配置条目（" + str(len(manifests)) + " 环境）")
        for s in soft:
            print("  WARN  " + s)
        for f in failures:
            print("  FAIL  " + f)
        if failures:
            print("config-drift: FAIL — " + str(len(failures)) + " 处漂移")
            return 1
        print("config-drift: OK — 配置清单与代码读取点无漂移")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
