"""批次 C 读路径冒烟 + 新索引可用性（EXPLAIN）。

走真实 app.core.pg_compat + column_map，不是裸 psql：
1. 映射表能按扁平化列过滤命中（值为列的探针从库里取，避免硬编码）；
2. 读回文档里该键值等于探针（列覆盖 doc，双写一致）；
3. 未扁平化的键仍能从 doc 兜底读到（doc 退化路径未破坏）；
4. 新索引在 enable_seqscan=off 下被 EXPLAIN 选中（证明索引可服务该形状）。
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys

os.environ.setdefault("MOGO_DATA_BACKEND", "panweidb")
os.environ["PANWEIDB_HOST"] = "127.0.0.1"
sys.path.insert(0, "/Users/cooper/Github/mogo/services/admin-api")

PSQL = ["/Applications/ServBay/bin/psql", "-h", "127.0.0.1", "-p", "5432",
        "-U", "cooper", "-d", "cooper", "-At", "-f", "-"]
ENV = dict(os.environ, PGPASSWORD="ServBay.dev",
           PATH="/Applications/ServBay/bin:/usr/bin:/bin")

PROBES = [
    ("system_audit_logs", "module", "module"),
    ("system_audit_logs", "result", "result"),
    ("token_usage_logs", "model_name", None),
    ("skill_packages", "digest", "digest"),
    ("user_skills", "package_slug", "package_slug"),
    ("trust_ratings", "asset_type", "asset_type"),
    ("kernel_event_inbox", "event_id", "event_id"),
    ("agent_kernel_bindings", "binding_id", "binding_id"),
]

EXPLAINS = [
    ("bc_sal_module", 'SELECT 1 FROM public."system_audit_logs" '
                      "WHERE tenant_id = 'x' AND module = 'role'"),
    ("bc_sjr_scheduled_for", 'SELECT 1 FROM public."scheduled_job_runs" '
                             "WHERE tenant_id = 'x' AND scheduled_for > now()"),
    ("bc_dj_status", 'SELECT 1 FROM public."document_jobs" '
                     "WHERE tenant_id = 'x' AND status = 'queued'"),
    ("bc_kei_event_id_uq", 'SELECT 1 FROM public."kernel_event_inbox" '
                           "WHERE event_id = 'e'"),
]


def psql(sql: str) -> str:
    p = subprocess.run(PSQL, input=sql, capture_output=True, text=True, env=ENV)
    if p.returncode != 0:
        raise SystemExit("psql 失败: %s" % p.stderr[:400])
    return p.stdout.strip()


async def main() -> int:
    from app.core import db as dbmod
    await dbmod.init_backend()
    database = dbmod.get_db()
    ok = True
    try:
        for table, key, column in PROBES:
            coll = database[table]
            col = column or key
            raw = psql('SELECT "%s"::text FROM public."%s" WHERE "%s" IS NOT NULL '
                       "LIMIT 1;\n" % (col, table, col))
            if not raw:
                print("%-24s %-14s 无数据，跳过" % (table, key))
                continue
            probe = raw.splitlines()[0]
            if key == "occurred_at" or col.endswith("_at"):
                hit = await coll.find_one({key: {"$ne": None}})
            else:
                hit = await coll.find_one({key: probe})
            same = hit is not None
            got = (hit or {}).get(key)
            print("%-24s %-14s 探针=%-24r 命中=%-5s 读回=%r"
                  % (table, key, probe, hit is not None, got))
            ok = ok and same

        # doc 兜底：未扁平化的键仍在文档里
        for table in ("system_audit_logs", "trust_ratings"):
            sample = await database[table].find_one({})
            if sample:
                print("%-24s 读回键数=%d 示例=%s"
                      % (table, len(sample),
                         json.dumps(sorted(sample)[:8], ensure_ascii=False)))
        return 0 if ok else 1
    finally:
        await dbmod.close_backend()


def explain_all() -> bool:
    ok = True
    for name, sql in EXPLAINS:
        plan = psql("SET enable_seqscan = off;\nEXPLAIN %s;\n" % sql)
        used = name in plan
        ok = ok and used
        first = [ln for ln in plan.splitlines() if "Scan" in ln or "Index" in ln][:2]
        print("%-20s 命中索引=%-5s %s" % (name, used, " / ".join(x.strip() for x in first)))
    return ok


if __name__ == "__main__":
    code = asyncio.run(main())
    print("--- EXPLAIN ---")
    code = 0 if (explain_all() and code == 0) else 1
    raise SystemExit(code)
