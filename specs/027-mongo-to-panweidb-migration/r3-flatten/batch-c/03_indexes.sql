-- 027-R3 批次 C：索引（public schema）。可重跑：openGauss 不支持 CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。
-- 生成器：build_batch_c.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_aa_is_protected') THEN
    EXECUTE 'CREATE INDEX "bc_aa_is_protected" ON public."admin_accounts" ("tenant_id", "is_protected")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_art_expires_at') THEN
    EXECUTE 'CREATE INDEX "bc_art_expires_at" ON public."admin_recovery_tokens" ("tenant_id", "expires_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_art_used') THEN
    EXECUTE 'CREATE INDEX "bc_art_used" ON public."admin_recovery_tokens" ("tenant_id", "used")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_as_backfilled_at') THEN
    EXECUTE 'CREATE INDEX "bc_as_backfilled_at" ON public."admin_sessions" ("tenant_id", "backfilled_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_as_revoked_at') THEN
    EXECUTE 'CREATE INDEX "bc_as_revoked_at" ON public."admin_sessions" ("tenant_id", "revoked_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_akb_binding_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_akb_binding_id_uq" ON public."agent_kernel_bindings" ("binding_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_akb_conversation_id') THEN
    EXECUTE 'CREATE INDEX "bc_akb_conversation_id" ON public."agent_kernel_bindings" ("tenant_id", "conversation_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_akb_current') THEN
    EXECUTE 'CREATE INDEX "bc_akb_current" ON public."agent_kernel_bindings" ("tenant_id", "current")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_am_cell') THEN
    EXECUTE 'CREATE INDEX "bc_am_cell" ON public."autonomy_matrix" ("tenant_id", "cell")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_cm_message_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_cm_message_id_uq" ON public."chat_messages" ("message_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_dj_finished_at') THEN
    EXECUTE 'CREATE INDEX "bc_dj_finished_at" ON public."document_jobs" ("tenant_id", "finished_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_dj_started_at') THEN
    EXECUTE 'CREATE INDEX "bc_dj_started_at" ON public."document_jobs" ("tenant_id", "started_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_dj_status') THEN
    EXECUTE 'CREATE INDEX "bc_dj_status" ON public."document_jobs" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_e_status') THEN
    EXECUTE 'CREATE INDEX "bc_e_status" ON public."employees" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_euor_is_primary') THEN
    EXECUTE 'CREATE INDEX "bc_euor_is_primary" ON public."end_user_org_relations" ("tenant_id", "is_primary")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_ear_action_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_ear_action_id_uq" ON public."enterprise_action_receipts" ("action_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_ear_idempotency_key_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_ear_idempotency_key_uq" ON public."enterprise_action_receipts" ("idempotency_key")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_esag_conversation_id') THEN
    EXECUTE 'CREATE INDEX "bc_esag_conversation_id" ON public."enterprise_session_approval_grants" ("tenant_id", "conversation_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_esag_grant_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_esag_grant_id_uq" ON public."enterprise_session_approval_grants" ("grant_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_esag_status') THEN
    EXECUTE 'CREATE INDEX "bc_esag_status" ON public."enterprise_session_approval_grants" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_eta_action_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_eta_action_id_uq" ON public."enterprise_tool_approvals" ("action_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_eta_conversation_id') THEN
    EXECUTE 'CREATE INDEX "bc_eta_conversation_id" ON public."enterprise_tool_approvals" ("tenant_id", "conversation_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_eta_status') THEN
    EXECUTE 'CREATE INDEX "bc_eta_status" ON public."enterprise_tool_approvals" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_eta_occurred_at') THEN
    EXECUTE 'CREATE INDEX "bc_eta_occurred_at" ON public."enterprise_tool_audit" ("tenant_id", "occurred_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_esc_enabled') THEN
    EXECUTE 'CREATE INDEX "bc_esc_enabled" ON public."external_search_configs" ("tenant_id", "enabled")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_esc_last_test_at') THEN
    EXECUTE 'CREATE INDEX "bc_esc_last_test_at" ON public."external_search_configs" ("tenant_id", "last_test_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_et_scope') THEN
    EXECUTE 'CREATE INDEX "bc_et_scope" ON public."external_tools" ("tenant_id", "scope")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_et_type') THEN
    EXECUTE 'CREATE INDEX "bc_et_type" ON public."external_tools" ("tenant_id", "type")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_ge_occurred_at') THEN
    EXECUTE 'CREATE INDEX "bc_ge_occurred_at" ON public."gate_events" ("tenant_id", "occurred_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_gr_kind') THEN
    EXECUTE 'CREATE INDEX "bc_gr_kind" ON public."gatekeeper_rules" ("tenant_id", "kind")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_kei_event_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_kei_event_id_uq" ON public."kernel_event_inbox" ("event_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_kep_event_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_kep_event_id_uq" ON public."kernel_event_projections" ("event_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_m_archived_at') THEN
    EXECUTE 'CREATE INDEX "bc_m_archived_at" ON public."memories" ("tenant_id", "archived_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_m_last_accessed_at') THEN
    EXECUTE 'CREATE INDEX "bc_m_last_accessed_at" ON public."memories" ("tenant_id", "last_accessed_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_pl_asset_type') THEN
    EXECUTE 'CREATE INDEX "bc_pl_asset_type" ON public."portal_listings" ("tenant_id", "asset_type")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_prm_completed_at') THEN
    EXECUTE 'CREATE INDEX "bc_prm_completed_at" ON public."position_role_migrations" ("tenant_id", "completed_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_pr_protected') THEN
    EXECUTE 'CREATE INDEX "bc_pr_protected" ON public."position_roles" ("tenant_id", "protected")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_p_status') THEN
    EXECUTE 'CREATE INDEX "bc_p_status" ON public."projects" ("tenant_id", "status")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_p_workspace_id') THEN
    EXECUTE 'CREATE INDEX "bc_p_workspace_id" ON public."projects" ("tenant_id", "workspace_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_rpa_occurred_at') THEN
    EXECUTE 'CREATE INDEX "bc_rpa_occurred_at" ON public."runtime_profile_audit" ("tenant_id", "occurred_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_rpv_published_at') THEN
    EXECUTE 'CREATE INDEX "bc_rpv_published_at" ON public."runtime_profile_versions" ("tenant_id", "published_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sjr_dispatch_lease_until') THEN
    EXECUTE 'CREATE INDEX "bc_sjr_dispatch_lease_until" ON public."scheduled_job_runs" ("tenant_id", "dispatch_lease_until")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sjr_scheduled_for') THEN
    EXECUTE 'CREATE INDEX "bc_sjr_scheduled_for" ON public."scheduled_job_runs" ("tenant_id", "scheduled_for")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sj_run_at') THEN
    EXECUTE 'CREATE INDEX "bc_sj_run_at" ON public."scheduled_jobs" ("tenant_id", "run_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sp_owner_scope') THEN
    EXECUTE 'CREATE INDEX "bc_sp_owner_scope" ON public."skill_packages" ("tenant_id", "owner_scope")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_s_enabled') THEN
    EXECUTE 'CREATE INDEX "bc_s_enabled" ON public."skills" ("tenant_id", "enabled")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_s_source_kind') THEN
    EXECUTE 'CREATE INDEX "bc_s_source_kind" ON public."skills" ("tenant_id", "source_kind")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sal_module') THEN
    EXECUTE 'CREATE INDEX "bc_sal_module" ON public."system_audit_logs" ("tenant_id", "module")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sal_occurred_at') THEN
    EXECUTE 'CREATE INDEX "bc_sal_occurred_at" ON public."system_audit_logs" ("tenant_id", "occurred_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_sal_result') THEN
    EXECUTE 'CREATE INDEX "bc_sal_result" ON public."system_audit_logs" ("tenant_id", "result")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_tul_request_id_uq') THEN
    EXECUTE 'CREATE UNIQUE INDEX "bc_tul_request_id_uq" ON public."token_usage_logs" ("request_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_tr_asset_type') THEN
    EXECUTE 'CREATE INDEX "bc_tr_asset_type" ON public."trust_ratings" ("tenant_id", "asset_type")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_tr_level') THEN
    EXECUTE 'CREATE INDEX "bc_tr_level" ON public."trust_ratings" ("tenant_id", "level")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_us_draft_updated_at') THEN
    EXECUTE 'CREATE INDEX "bc_us_draft_updated_at" ON public."user_skills" ("tenant_id", "draft_updated_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bc_us_source_kind') THEN
    EXECUTE 'CREATE INDEX "bc_us_source_kind" ON public."user_skills" ("tenant_id", "source_kind")';
  END IF;
END $$;

-- 索引数：55
