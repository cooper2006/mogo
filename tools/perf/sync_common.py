#!/usr/bin/env python3
"""同步 vendored 共享模块副本；--check 只校验，不一致时退出 1（CI 门禁用）。

权威源：
- perf_kpi.py：services/common/perf_kpi.py（见文件头注释）
- ttl_purge.py：services/chat-api/app/core/ttl_purge.py（admin-api 为其副本）
- approval_kernel.py：services/common/approval_kernel.py（三个服务 app/common 为其副本）
- pg_compat.py：services/chat-api/app/core/pg_compat.py（admin-api 为其副本；document-parser 为同步变体，不纳入）
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAIRS = {
    "services/common/perf_kpi.py": [
        "services/chat-api/app/common/perf_kpi.py",
        "services/document-parser/app/common/perf_kpi.py",
        "services/admin-api/app/common/perf_kpi.py",
    ],
    "services/common/approval_kernel.py": [
        "services/chat-api/app/common/approval_kernel.py",
        "services/document-parser/app/common/approval_kernel.py",
        "services/admin-api/app/common/approval_kernel.py",
    ],
    "services/chat-api/app/core/ttl_purge.py": [
        "services/admin-api/app/core/ttl_purge.py",
    ],
    "services/chat-api/app/core/pg_compat.py": [
        "services/admin-api/app/core/pg_compat.py",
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
    return 1 if check and out_of_sync else 0


if __name__ == "__main__":
    raise SystemExit(main())
