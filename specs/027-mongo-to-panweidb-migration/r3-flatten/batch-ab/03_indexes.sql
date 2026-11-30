-- 027-R3 批次 A/B：索引（public schema）。可重跑：openGauss 不支持 CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。
-- 生成器：gen_batch_ab.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_admin_refresh_tokens_token_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "ab_admin_refresh_tokens_token_id_uq" ON public."admin_refresh_tokens" ("token_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_admin_refresh_tokens_family') THEN
    EXECUTE 'CREATE INDEX "ab_admin_refresh_tokens_family" ON public."admin_refresh_tokens" ("tenant_id", "family_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_admin_refresh_tokens_username') THEN
    EXECUTE 'CREATE INDEX "ab_admin_refresh_tokens_username" ON public."admin_refresh_tokens" ("tenant_id", "username")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_memories_memory_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "ab_memories_memory_id_uq" ON public."memories" ("memory_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_memories_owner_scope') THEN
    EXECUTE 'CREATE INDEX "ab_memories_owner_scope" ON public."memories" ("tenant_id", "owner_id", "scope")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_memories_archived') THEN
    EXECUTE 'CREATE INDEX "ab_memories_archived" ON public."memories" ("tenant_id", "archived")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_pra_action') THEN
    EXECUTE 'CREATE INDEX "ab_pra_action" ON public."position_role_audit_logs" ("tenant_id", "action")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_pra_actor') THEN
    EXECUTE 'CREATE INDEX "ab_pra_actor" ON public."position_role_audit_logs" ("tenant_id", "actor")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_sal_status') THEN
    EXECUTE 'CREATE INDEX "ab_sal_status" ON public."system_audit_logs" ("tenant_id", "status_code")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_sal_module') THEN
    EXECUTE 'CREATE INDEX "ab_sal_module" ON public."system_audit_logs" ("tenant_id", "module_label")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_eta_event') THEN
    EXECUTE 'CREATE INDEX "ab_eta_event" ON public."enterprise_tool_audit" ("tenant_id", "event")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_eta_user') THEN
    EXECUTE 'CREATE INDEX "ab_eta_user" ON public."enterprise_tool_audit" ("tenant_id", "user_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_eta_action') THEN
    EXECUTE 'CREATE INDEX "ab_eta_action" ON public."enterprise_tool_audit" ("tenant_id", "action_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_ge_decision') THEN
    EXECUTE 'CREATE INDEX "ab_ge_decision" ON public."gate_events" ("tenant_id", "decision")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_ge_user') THEN
    EXECUTE 'CREATE INDEX "ab_ge_user" ON public."gate_events" ("tenant_id", "user_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_kei_conv') THEN
    EXECUTE 'CREATE INDEX "ab_kei_conv" ON public."kernel_event_inbox" ("tenant_id", "conversation_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_kei_user') THEN
    EXECUTE 'CREATE INDEX "ab_kei_user" ON public."kernel_event_inbox" ("tenant_id", "user_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_kep_conv_seq') THEN
    EXECUTE 'CREATE INDEX "ab_kep_conv_seq" ON public."kernel_event_projections" ("tenant_id", "conversation_id", "stream_seq")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_ear_status') THEN
    EXECUTE 'CREATE INDEX "ab_ear_status" ON public."enterprise_action_receipts" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_ear_conv') THEN
    EXECUTE 'CREATE INDEX "ab_ear_conv" ON public."enterprise_action_receipts" ("tenant_id", "conversation_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_tul_start') THEN
    EXECUTE 'CREATE INDEX "ab_tul_start" ON public."token_usage_logs" ("tenant_id", "start_time")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_tul_model') THEN
    EXECUTE 'CREATE INDEX "ab_tul_model" ON public."token_usage_logs" ("tenant_id", "model_name")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_tul_user') THEN
    EXECUTE 'CREATE INDEX "ab_tul_user" ON public."token_usage_logs" ("tenant_id", "user_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_alc_token_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "ab_alc_token_uq" ON public."admin_login_challenges" ("challenge_token")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_alc_username') THEN
    EXECUTE 'CREATE INDEX "ab_alc_username" ON public."admin_login_challenges" ("tenant_id", "username")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_eus_token_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "ab_eus_token_uq" ON public."end_user_sessions" ("token_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_eus_user') THEN
    EXECUTE 'CREATE INDEX "ab_eus_user" ON public."end_user_sessions" ("tenant_id", "user_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_as_session_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "ab_as_session_uq" ON public."admin_sessions" ("session_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_as_status') THEN
    EXECUTE 'CREATE INDEX "ab_as_status" ON public."admin_sessions" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_sj_next_run') THEN
    EXECUTE 'CREATE INDEX "ab_sj_next_run" ON public."scheduled_jobs" ("next_run_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_sjr_job_start') THEN
    EXECUTE 'CREATE INDEX "ab_sjr_job_start" ON public."scheduled_job_runs" ("job_id", "started_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_sjr_status') THEN
    EXECUTE 'CREATE INDEX "ab_sjr_status" ON public."scheduled_job_runs" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_rpv_active') THEN
    EXECUTE 'CREATE INDEX "ab_rpv_active" ON public."runtime_profile_versions" ("tenant_id", "active")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_akb_runtime') THEN
    EXECUTE 'CREATE INDEX "ab_akb_runtime" ON public."agent_kernel_bindings" ("tenant_id", "runtime_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'ab_rpa_version') THEN
    EXECUTE 'CREATE INDEX "ab_rpa_version" ON public."runtime_profile_audit" ("tenant_id", "profile_version")';
  END IF;
END $$;

-- 索引数：35
