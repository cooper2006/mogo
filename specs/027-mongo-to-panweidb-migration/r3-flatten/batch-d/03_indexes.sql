-- 027-R3 批次 D：索引（public schema）。可重跑：openGauss 不支持 CREATE INDEX IF NOT EXISTS，用 DO 块查 pg_indexes。
-- 生成器：build_batch_d.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_as_ip') THEN
    EXECUTE 'CREATE INDEX "bd_as_ip" ON public."admin_sessions" ("tenant_id", "ip")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_as_last_activity_at') THEN
    EXECUTE 'CREATE INDEX "bd_as_last_activity_at" ON public."admin_sessions" ("last_activity_at")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_akb_model_instance_id') THEN
    EXECUTE 'CREATE INDEX "bd_akb_model_instance_id" ON public."agent_kernel_bindings" ("tenant_id", "model_instance_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_akb_preset_id') THEN
    EXECUTE 'CREATE INDEX "bd_akb_preset_id" ON public."agent_kernel_bindings" ("tenant_id", "preset_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_akb_profile_version') THEN
    EXECUTE 'CREATE INDEX "bd_akb_profile_version" ON public."agent_kernel_bindings" ("tenant_id", "profile_version")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_akb_replaces_binding_id') THEN
    EXECUTE 'CREATE INDEX "bd_akb_replaces_binding_id" ON public."agent_kernel_bindings" ("tenant_id", "replaces_binding_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_ear_profile_version') THEN
    EXECUTE 'CREATE INDEX "bd_ear_profile_version" ON public."enterprise_action_receipts" ("tenant_id", "profile_version")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_ge_reason') THEN
    EXECUTE 'CREATE INDEX "bd_ge_reason" ON public."gate_events" ("tenant_id", "reason")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_ge_risk_level') THEN
    EXECUTE 'CREATE INDEX "bd_ge_risk_level" ON public."gate_events" ("tenant_id", "risk_level")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_kei_message_id') THEN
    EXECUTE 'CREATE INDEX "bd_kei_message_id" ON public."kernel_event_inbox" ("tenant_id", "message_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_kep_item_id') THEN
    EXECUTE 'CREATE INDEX "bd_kep_item_id" ON public."kernel_event_projections" ("tenant_id", "item_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_m_source_session_id') THEN
    EXECUTE 'CREATE INDEX "bd_m_source_session_id" ON public."memories" ("tenant_id", "source_session_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_tul_intent') THEN
    EXECUTE 'CREATE INDEX "bd_tul_intent" ON public."token_usage_logs" ("tenant_id", "intent")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_tul_model_id') THEN
    EXECUTE 'CREATE INDEX "bd_tul_model_id" ON public."token_usage_logs" ("tenant_id", "model_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_tul_project_id') THEN
    EXECUTE 'CREATE INDEX "bd_tul_project_id" ON public."token_usage_logs" ("tenant_id", "project_id")';
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'bd_tul_stage') THEN
    EXECUTE 'CREATE INDEX "bd_tul_stage" ON public."token_usage_logs" ("tenant_id", "stage")';
  END IF;
END $$;

-- 索引数：16
