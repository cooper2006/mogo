#!/usr/bin/env python3
"""同步/校验 vendored 共享模块副本；--check 只校验，不一致时退出 1（CI 门禁用）。

单一清单（PAIRS）：每个共享模块指定一个权威源路径及其副本。权威源优先为
``services/common/<mod>.py``（服务镜像按服务目录构建，运行时用 app/common 副本），
其余以 chat-api 为权威源并同步到 admin-api / document-parser 的同内容副本。
覆盖探测到的全部跨服务重复模块（cache / core / middleware / security /
token_usage / app/common）；``scripts/check_common_sync.py`` 委托本脚本执行。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAIRS = {
    "services/admin-api/app/core/errors.py": [
        "services/document-parser/app/core/errors.py",
    ],
    "services/admin-api/app/middleware/trace_id.py": [
        "services/document-parser/app/middleware/trace_id.py",
    ],
    "services/chat-api/app/cache/hotspots.py": [
        "services/admin-api/app/cache/hotspots.py",
        "services/document-parser/app/cache/hotspots.py",
    ],
    "services/chat-api/app/cache/manager.py": [
        "services/admin-api/app/cache/manager.py",
        "services/document-parser/app/cache/manager.py",
    ],
    "services/chat-api/app/cache/memoize.py": [
        "services/admin-api/app/cache/memoize.py",
        "services/document-parser/app/cache/memoize.py",
    ],
    "services/chat-api/app/cache/metrics.py": [
        "services/admin-api/app/cache/metrics.py",
        "services/document-parser/app/cache/metrics.py",
    ],
    "services/chat-api/app/cache/policies.py": [
        "services/admin-api/app/cache/policies.py",
        "services/document-parser/app/cache/policies.py",
    ],
    "services/chat-api/app/cache/protection.py": [
        "services/admin-api/app/cache/protection.py",
        "services/document-parser/app/cache/protection.py",
    ],
    "services/chat-api/app/core/column_map.py": [
        "services/admin-api/app/core/column_map.py",
        "services/document-parser/app/core/column_map.py",
    ],
    "services/chat-api/app/core/hex32_db.py": [
        "services/admin-api/app/core/hex32_db.py",
    ],
    "services/chat-api/app/core/ids.py": [
        "services/admin-api/app/core/ids.py",
    ],
    "services/chat-api/app/core/pg_compat.py": [
        "services/admin-api/app/core/pg_compat.py",
    ],
    "services/chat-api/app/core/sandbox_env.py": [
        "services/admin-api/app/core/sandbox_env.py",
        "services/document-parser/app/core/sandbox_env.py",
    ],
    "services/chat-api/app/core/ttl_purge.py": [
        "services/admin-api/app/core/ttl_purge.py",
    ],
    "services/chat-api/app/middleware/cors.py": [
        "services/admin-api/app/middleware/cors.py",
    ],
    "services/chat-api/app/middleware/perf_guards.py": [
        "services/admin-api/app/middleware/perf_guards.py",
        "services/document-parser/app/middleware/perf_guards.py",
    ],
    "services/chat-api/app/security/encryption.py": [
        "services/admin-api/app/security/encryption.py",
    ],
    "services/chat-api/app/security/mfa_policy.py": [
        "services/admin-api/app/security/mfa_policy.py",
    ],
    "services/chat-api/app/security/password_policy.py": [
        "services/admin-api/app/security/password_policy.py",
    ],
    "services/chat-api/app/security/redaction.py": [
        "services/admin-api/app/security/redaction.py",
    ],
    "services/chat-api/app/security/service_token.py": [
        "services/admin-api/app/security/service_token.py",
    ],
    "services/chat-api/app/security/tool_credentials.py": [
        "services/admin-api/app/security/tool_credentials.py",
    ],
    "services/chat-api/app/token_usage/status.py": [
        "services/admin-api/app/services/token_usage_status.py",
    ],
    "services/common/api_version.py": [
        "services/chat-api/app/common/api_version.py",
        "services/document-parser/app/common/api_version.py",
    ],
    "services/common/approval_kernel.py": [
        "services/admin-api/app/common/approval_kernel.py",
        "services/chat-api/app/common/approval_kernel.py",
        "services/document-parser/app/common/approval_kernel.py",
    ],
    "services/common/approval_mirror.py": [
        "services/admin-api/app/common/approval_mirror.py",
        "services/chat-api/app/common/approval_mirror.py",
        "services/document-parser/app/common/approval_mirror.py",
    ],
    "services/common/batch_prefetch.py": [
        "services/admin-api/app/common/batch_prefetch.py",
        "services/chat-api/app/common/batch_prefetch.py",
        "services/document-parser/app/common/batch_prefetch.py",
    ],
    "services/common/dependency_guard.py": [
        "services/admin-api/app/common/dependency_guard.py",
        "services/chat-api/app/common/dependency_guard.py",
        "services/document-parser/app/common/dependency_guard.py",
    ],
    "services/common/fail_open_guard.py": [
        "services/admin-api/app/common/fail_open_guard.py",
        "services/chat-api/app/common/fail_open_guard.py",
        "services/document-parser/app/common/fail_open_guard.py",
    ],
    "services/common/gold_signals.py": [
        "services/admin-api/app/common/gold_signals.py",
        "services/chat-api/app/common/gold_signals.py",
        "services/document-parser/app/common/gold_signals.py",
    ],
    "services/common/high_cardinality.py": [
        "services/admin-api/app/common/high_cardinality.py",
        "services/chat-api/app/common/high_cardinality.py",
        "services/document-parser/app/common/high_cardinality.py",
    ],
    "services/common/observability_base.py": [
        "services/admin-api/app/common/observability_base.py",
        "services/chat-api/app/common/observability_base.py",
        "services/document-parser/app/common/observability_base.py",
    ],
    "services/common/perf_kpi.py": [
        "services/admin-api/app/common/perf_kpi.py",
        "services/chat-api/app/common/perf_kpi.py",
        "services/document-parser/app/common/perf_kpi.py",
    ],
    "services/common/pydantic_base.py": [
        "services/admin-api/app/common/pydantic_base.py",
        "services/chat-api/app/common/pydantic_base.py",
        "services/document-parser/app/common/pydantic_base.py",
    ],
    "services/common/resilience_middleware.py": [
        "services/admin-api/app/common/resilience_middleware.py",
        "services/chat-api/app/common/resilience_middleware.py",
        "services/document-parser/app/common/resilience_middleware.py",
    ],
    "services/common/shared_constants.py": [
        "services/admin-api/app/common/shared_constants.py",
        "services/chat-api/app/common/shared_constants.py",
        "services/document-parser/app/common/shared_constants.py",
    ],
    "services/common/shortcut_svg.py": [
        "services/admin-api/app/common/shortcut_svg.py",
        "services/chat-api/app/common/shortcut_svg.py",
        "services/document-parser/app/common/shortcut_svg.py",
    ],
    "services/common/slo.py": [
        "services/admin-api/app/common/slo.py",
        "services/chat-api/app/common/slo.py",
        "services/document-parser/app/common/slo.py",
    ],
}


def main() -> int:
    check = "--check" in sys.argv[1:]
    out_of_sync = 0
    for source, copies in PAIRS.items():
        src = (ROOT / source).read_bytes()
        for copy in copies:
            dst = ROOT / copy
            if dst.read_bytes() == src:
                continue
            out_of_sync += 1
            if check:
                print(f"out of sync: {copy} != {source}", file=sys.stderr)
            else:
                dst.write_bytes(src)
                print(f"synced: {copy}")
    if check and out_of_sync == 0:
        print(f"common module sync check OK — {len(PAIRS)} groups")
    return 1 if check and out_of_sync else 0


if __name__ == "__main__":
    raise SystemExit(main())
