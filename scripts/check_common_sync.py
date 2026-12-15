#!/usr/bin/env python3
"""023 — vendored 共享模块字节一致性校验（CI 门禁，纯 stdlib）。

清单已统一到 ``tools/perf/sync_common.py``（PAIRS，覆盖 app/common 与全部跨服务
重复模块）；本脚本保留为兼容入口，等价于 ``python3 tools/perf/sync_common.py --check``。
退出码：0 一致；1 漂移（列明细）。
用法：python3 scripts/check_common_sync.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    return subprocess.call(
        [sys.executable, str(REPO / "tools" / "perf" / "sync_common.py"), "--check"]
    )


if __name__ == "__main__":
    raise SystemExit(main())
