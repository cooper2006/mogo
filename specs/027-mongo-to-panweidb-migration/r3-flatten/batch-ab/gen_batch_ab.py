#!/usr/bin/env python3
"""027-R3 批次 A/B 扁平化产物生成器。

输入是内嵌的 ``SPEC``（doc_key → 列名/类型 + 索引需求），输出：

* ``batch_ab_spec.json`` —— 供 ``apply_column_map.py`` 复用同一份清单
* ``01_add_columns.sql`` —— 加列（DO 块查 information_schema，可重跑）
* ``02_backfill.sql`` —— doc → 列回填（带形态正则，非法值跳过，可重跑）
* ``03_indexes.sql`` —— 索引（DO 块查 pg_indexes，可重跑）

字段选择与类型依据见同目录 README.md。
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: 表 → {列: (doc_key, 类型)}；doc_key 与列名同名，类型按 2026-11-30 实测值形态定
TEXT, INT, BIG, BOOL, TS, DOUBLE = "TEXT", "INTEGER", "BIGINT", "BOOLEAN", "TIMESTAMPTZ", "DOUBLE PRECISION"

TABLES: dict[str, dict[str, tuple[str, str]]] = {
    # ---------------- 批次 A ----------------
    "admin_refresh_tokens": {
        "token_id": ("token_id", TEXT),
        "family_id": ("family_id", TEXT),
        "username": ("username", TEXT),
        "is_current": ("is_current", BOOL),
    },
    "memories": {
        "memory_id": ("memory_id", TEXT),
        "owner_id": ("owner_id", TEXT),
        "scope": ("scope", TEXT),
        "source_type": ("source_type", TEXT),
        "archived": ("archived", BOOL),
        "tierable": ("tierable", BOOL),
    },
    "position_role_audit_logs": {
        "action": ("action", TEXT),
        "actor": ("actor", TEXT),
        "target_type": ("target_type", TEXT),
        "target_id": ("target_id", TEXT),
    },
    "system_audit_logs": {
        "action": ("action", TEXT),
        "actor": ("actor", TEXT),
        "route": ("route", TEXT),
        "target": ("target", TEXT),
        "module_label": ("module_label", TEXT),
        "client_ip": ("client_ip", TEXT),
        "method": ("method", TEXT),
        "status_code": ("status_code", INT),
        "duration_ms": ("duration_ms", INT),
    },
    "enterprise_tool_audit": {
        "event": ("event", TEXT),
        "user_id": ("user_id", TEXT),
        "action_id": ("action_id", TEXT),
    },
    "gate_events": {
        "decision": ("decision", TEXT),
        "user_id": ("user_id", TEXT),
        "tool": ("tool", TEXT),
        "layer": ("layer", TEXT),
        "event_id": ("event_id", TEXT),
    },
    "kernel_event_inbox": {
        "conversation_id": ("conversation_id", TEXT),
        "user_id": ("user_id", TEXT),
        "runtime_id": ("runtime_id", TEXT),
        "profile_version": ("profile_version", TEXT),
        "received_at": ("received_at", TS),
    },
    "kernel_event_projections": {
        "conversation_id": ("conversation_id", TEXT),
        "kernel_session_id": ("kernel_session_id", TEXT),
        "stream_seq": ("stream_seq", BIG),
        "stream_seq_end": ("stream_seq_end", BIG),
        "type": ("type", TEXT),
        "item_kind": ("item_kind", TEXT),
        "revision": ("revision", BIG),
    },
    "enterprise_action_receipts": {
        "status": ("status", TEXT),
        "user_id": ("user_id", TEXT),
        "conversation_id": ("conversation_id", TEXT),
        "tool_name": ("tool_name", TEXT),
        "kernel_session_id": ("kernel_session_id", TEXT),
        "schema_version": ("schema_version", TEXT),
    },
    "token_usage_logs": {
        "user_id": ("user_id", TEXT),
        "model_name": ("model_name", TEXT),
        "status": ("status", TEXT),
        # start_time/end_time 实测是 13 位 epoch 毫秒整数
        "start_time": ("start_time", BIG),
        "end_time": ("end_time", BIG),
        "total_tokens": ("total_tokens", BIG),
        "prompt_tokens": ("prompt_tokens", BIG),
        "completion_tokens": ("completion_tokens", BIG),
        "cost_estimate_usd": ("cost_estimate_usd", DOUBLE),
    },
    "admin_login_challenges": {
        "challenge_token": ("challenge_token", TEXT),
        "username": ("username", TEXT),
        "status": ("status", TEXT),
        "expires_at": ("expires_at", TS),
    },
    "end_user_sessions": {
        "token_id": ("token_id", TEXT),
        "user_id": ("user_id", TEXT),
        "status": ("status", TEXT),
        "last_seen_at": ("last_seen_at", TS),
    },
    # ---------------- 批次 B ----------------
    "admin_sessions": {
        "session_id": ("session_id", TEXT),
        "username": ("username", TEXT),
        # last_activity_at 暂缓：写入侧存在 datetime（admin_session_repository）与
        # epoch int（middleware/timeout）两种形态，扁平化成单一列会让其中一条路径
        # cast 失败，须先统一写入侧。见 README「暂缓项」。
        "status": ("status", TEXT),
        "expires_at": ("expires_at", TS),
    },
    "scheduled_jobs": {
        "next_run_at": ("next_run_at", TS),
        "lease_until": ("lease_until", TS),
        "lease_owner": ("lease_owner", TEXT),
        "schedule_kind": ("schedule_kind", TEXT),
        "last_run_status": ("last_run_status", TEXT),
        "timezone": ("timezone", TEXT),
    },
    "scheduled_job_runs": {
        "status": ("status", TEXT),
        "started_at": ("started_at", TS),
        "finished_at": ("finished_at", TS),
        "run_id": ("run_id", TEXT),
        "job_id": ("job_id", TEXT),
    },
    "runtime_profile_versions": {
        "profile_version": ("profile_version", TEXT),
        "status": ("status", TEXT),
        "active": ("active", BOOL),
        "model_instance_id": ("model_instance_id", TEXT),
        "context_window": ("context_window", INT),
        "max_output_tokens": ("max_output_tokens", INT),
    },
    "agent_kernel_bindings": {
        "execution_mode": ("execution_mode", TEXT),
        "execution_location": ("execution_location", TEXT),
        "runtime_id": ("runtime_id", TEXT),
        "kernel_version": ("kernel_version", TEXT),
        "event_cursor": ("event_cursor", BIG),
        "isolation_key": ("isolation_key", TEXT),
        "detached_head": ("detached_head", BOOL),
        "worktree": ("worktree", BOOL),
    },
    "runtime_profile_audit": {
        "action": ("action", TEXT),
        "actor_id": ("actor_id", TEXT),
        "profile_version": ("profile_version", TEXT),
    },
    "autonomy_matrix": {
        "decision": ("decision", TEXT),
        "level": ("level", TEXT),
        "risk": ("risk", TEXT),
    },
}

#: (索引名, 表, 列元组, 是否唯一)
INDEXES: list[tuple[str, str, tuple[str, ...], bool]] = [
    ("ab_admin_refresh_tokens_token_id_uq", "admin_refresh_tokens", ("token_id",), True),
    ("ab_admin_refresh_tokens_family", "admin_refresh_tokens", ("tenant_id", "family_id"), False),
    ("ab_admin_refresh_tokens_username", "admin_refresh_tokens", ("tenant_id", "username"), False),
    ("ab_memories_memory_id_uq", "memories", ("memory_id",), True),
    ("ab_memories_owner_scope", "memories", ("tenant_id", "owner_id", "scope"), False),
    ("ab_memories_archived", "memories", ("tenant_id", "archived"), False),
    ("ab_pra_action", "position_role_audit_logs", ("tenant_id", "action"), False),
    ("ab_pra_actor", "position_role_audit_logs", ("tenant_id", "actor"), False),
    ("ab_sal_status", "system_audit_logs", ("tenant_id", "status_code"), False),
    ("ab_sal_module", "system_audit_logs", ("tenant_id", "module_label"), False),
    ("ab_eta_event", "enterprise_tool_audit", ("tenant_id", "event"), False),
    ("ab_eta_user", "enterprise_tool_audit", ("tenant_id", "user_id"), False),
    ("ab_eta_action", "enterprise_tool_audit", ("tenant_id", "action_id"), False),
    ("ab_ge_decision", "gate_events", ("tenant_id", "decision"), False),
    ("ab_ge_user", "gate_events", ("tenant_id", "user_id"), False),
    ("ab_kei_conv", "kernel_event_inbox", ("tenant_id", "conversation_id"), False),
    ("ab_kei_user", "kernel_event_inbox", ("tenant_id", "user_id"), False),
    ("ab_kep_conv_seq", "kernel_event_projections", ("tenant_id", "conversation_id", "stream_seq"), False),
    ("ab_ear_status", "enterprise_action_receipts", ("tenant_id", "status"), False),
    ("ab_ear_conv", "enterprise_action_receipts", ("tenant_id", "conversation_id"), False),
    ("ab_tul_start", "token_usage_logs", ("tenant_id", "start_time"), False),
    ("ab_tul_model", "token_usage_logs", ("tenant_id", "model_name"), False),
    ("ab_tul_user", "token_usage_logs", ("tenant_id", "user_id"), False),
    ("ab_alc_token_uq", "admin_login_challenges", ("challenge_token",), True),
    ("ab_alc_username", "admin_login_challenges", ("tenant_id", "username"), False),
    ("ab_eus_token_uq", "end_user_sessions", ("token_id",), True),
    ("ab_eus_user", "end_user_sessions", ("tenant_id", "user_id"), False),
    ("ab_as_session_uq", "admin_sessions", ("session_id",), True),
    ("ab_as_status", "admin_sessions", ("tenant_id", "status"), False),
    ("ab_sj_next_run", "scheduled_jobs", ("next_run_at",), False),
    ("ab_sjr_job_start", "scheduled_job_runs", ("job_id", "started_at"), False),
    ("ab_sjr_status", "scheduled_job_runs", ("tenant_id", "status"), False),
    ("ab_rpv_active", "runtime_profile_versions", ("tenant_id", "active"), False),
    ("ab_akb_runtime", "agent_kernel_bindings", ("tenant_id", "runtime_id"), False),
    ("ab_rpa_version", "runtime_profile_audit", ("tenant_id", "profile_version"), False),
]

SCHEMA = "public"

#: 回填时用于判定“能否安全 cast”的形态正则
CAST_GUARD = {
    TEXT: None,
    INT: "'^-?[0-9]{1,9}$'",
    BIG: "'^-?[0-9]{1,18}$'",
    DOUBLE: "'^-?[0-9]+(\\.[0-9]+)?$'",
    BOOL: None,
    TS: "'^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}'",
}


def add_columns_sql() -> str:
    out = [
        "-- 027-R3 批次 A/B：加列（%s schema）。可重跑：openGauss A 模式不支持"
        " ADD COLUMN IF NOT EXISTS，故统一用 DO 块查 information_schema。" % SCHEMA,
        "-- 生成器：gen_batch_ab.py（勿手改）",
        "",
    ]
    for table, cols in TABLES.items():
        for col, (_key, typ) in cols.items():
            out.append(
                "DO $$\nBEGIN\n"
                "  IF NOT EXISTS (SELECT 1 FROM information_schema.columns\n"
                "                 WHERE table_schema = '%s' AND table_name = '%s' AND column_name = '%s') THEN\n"
                '    ALTER TABLE %s."%s" ADD COLUMN "%s" %s;\n'
                "  END IF;\n"
                "END $$;" % (SCHEMA, table, col, SCHEMA, table, col, typ)
            )
    out.append("")
    out.append("-- 列数：%d，表数：%d" % (sum(len(c) for c in TABLES.values()), len(TABLES)))
    return "\n".join(out) + "\n"


def backfill_sql() -> str:
    out = [
        "-- 027-R3 批次 A/B：doc → 列回填。可重跑：只填 NULL 列，且带形态正则，"
        "非法/历史异形值跳过而不是让整条语句失败。",
        "-- 生成器：gen_batch_ab.py（勿手改）",
        "",
    ]
    for table, cols in TABLES.items():
        for col, (key, typ) in cols.items():
            src = "doc->>'%s'" % key
            stmts: list[tuple[str, str]] = []
            if typ == TEXT:
                stmts.append((src, "%s IS NOT NULL" % src))
            elif typ == BOOL:
                stmts.append(("(%s)::boolean" % src, "%s IN ('true','false')" % src))
            elif typ == TS:
                # 时间戳在 doc 里有两种形态：ISO 字符串（2026-11-27T10:00:00+00:00）
                # 与 epoch 秒的数值字符串（1794568658.39445）。拆成两条语句，各自带
                # 形态正则，其中一条不匹配也不会互相干扰。
                stmts.append(
                    ("(%s)::timestamptz" % src, "%s ~ %s" % (src, CAST_GUARD[TS])))
                stmts.append((
                    "TIMESTAMPTZ '1970-01-01 00:00:00+00'"
                    " + ((%s)::double precision * INTERVAL '1 second')" % src,
                    r"%s ~ '^[0-9]{10}(\.[0-9]+)?$'" % src,
                ))
            else:
                stmts.append(
                    ("(%s)::%s" % (src, typ.lower()),
                     "%s ~ %s" % (src, CAST_GUARD[typ])))
            for value, cond in stmts:
                out.append(
                    'UPDATE %s."%s"\n   SET "%s" = %s\n WHERE "%s" IS NULL\n   AND %s;'
                    % (SCHEMA, table, col, value, col, cond)
                )
    out.append("")
    return "\n".join(out) + "\n"


def indexes_sql() -> str:
    out = [
        "-- 027-R3 批次 A/B：索引（%s schema）。可重跑：openGauss 不支持"
        " CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。" % SCHEMA,
        "-- 生成器：gen_batch_ab.py（勿手改）",
        "",
    ]
    for name, table, cols, unique in INDEXES:
        collist = ", ".join('"%s"' % c for c in cols)
        stmt = 'CREATE %sINDEX %s ON %s."%s" (%s)' % (
            "UNIQUE " if unique else "", '"%s"' % name, SCHEMA, table, collist)
        out.append(
            "DO $$\nBEGIN\n"
            "  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = '%s' AND indexname = '%s') THEN\n"
            "    EXECUTE '%s';\n"
            "  END IF;\n"
            "END $$;" % (SCHEMA, name, stmt.replace("'", "''"))
        )
    out.append("")
    out.append("-- 索引数：%d" % len(INDEXES))
    return "\n".join(out) + "\n"


def spec_json() -> dict:
    return {
        "schema": SCHEMA,
        "generated_by": "gen_batch_ab.py",
        "tables": {
            t: [{"doc_key": k, "column": c, "type": ty} for c, (k, ty) in cols.items()]
            for t, cols in TABLES.items()
        },
        "indexes": [
            {"name": n, "table": t, "columns": list(c), "unique": u}
            for n, t, c, u in INDEXES
        ],
    }


if __name__ == "__main__":
    (HERE / "01_add_columns.sql").write_text(add_columns_sql(), encoding="utf-8")
    (HERE / "02_backfill.sql").write_text(backfill_sql(), encoding="utf-8")
    (HERE / "03_indexes.sql").write_text(indexes_sql(), encoding="utf-8")
    (HERE / "batch_ab_spec.json").write_text(
        json.dumps(spec_json(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("columns:", sum(len(c) for c in TABLES.values()),
          "tables:", len(TABLES), "indexes:", len(INDEXES))
