-- 027-R3 批次 A/B：加列（public schema）。可重跑：openGauss A 模式不支持 ADD COLUMN IF NOT EXISTS，故统一用 DO 块查 information_schema。
-- 生成器：gen_batch_ab.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_refresh_tokens' AND column_name = 'token_id') THEN
    ALTER TABLE public."admin_refresh_tokens" ADD COLUMN "token_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_refresh_tokens' AND column_name = 'family_id') THEN
    ALTER TABLE public."admin_refresh_tokens" ADD COLUMN "family_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_refresh_tokens' AND column_name = 'username') THEN
    ALTER TABLE public."admin_refresh_tokens" ADD COLUMN "username" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_refresh_tokens' AND column_name = 'is_current') THEN
    ALTER TABLE public."admin_refresh_tokens" ADD COLUMN "is_current" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'memory_id') THEN
    ALTER TABLE public."memories" ADD COLUMN "memory_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'owner_id') THEN
    ALTER TABLE public."memories" ADD COLUMN "owner_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'scope') THEN
    ALTER TABLE public."memories" ADD COLUMN "scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'source_type') THEN
    ALTER TABLE public."memories" ADD COLUMN "source_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'archived') THEN
    ALTER TABLE public."memories" ADD COLUMN "archived" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'tierable') THEN
    ALTER TABLE public."memories" ADD COLUMN "tierable" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_audit_logs' AND column_name = 'action') THEN
    ALTER TABLE public."position_role_audit_logs" ADD COLUMN "action" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_audit_logs' AND column_name = 'actor') THEN
    ALTER TABLE public."position_role_audit_logs" ADD COLUMN "actor" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_audit_logs' AND column_name = 'target_type') THEN
    ALTER TABLE public."position_role_audit_logs" ADD COLUMN "target_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_audit_logs' AND column_name = 'target_id') THEN
    ALTER TABLE public."position_role_audit_logs" ADD COLUMN "target_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'action') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "action" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'actor') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "actor" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'route') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "route" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'target') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "target" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'module_label') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "module_label" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'client_ip') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "client_ip" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'method') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "method" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'status_code') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "status_code" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'duration_ms') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "duration_ms" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_audit' AND column_name = 'event') THEN
    ALTER TABLE public."enterprise_tool_audit" ADD COLUMN "event" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_audit' AND column_name = 'user_id') THEN
    ALTER TABLE public."enterprise_tool_audit" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_audit' AND column_name = 'action_id') THEN
    ALTER TABLE public."enterprise_tool_audit" ADD COLUMN "action_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'decision') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "decision" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'user_id') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'tool') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "tool" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'layer') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "layer" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'event_id') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "event_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'user_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'runtime_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "runtime_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'profile_version') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'received_at') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "received_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'kernel_session_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "kernel_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'stream_seq') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "stream_seq" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'stream_seq_end') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "stream_seq_end" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'type') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'item_kind') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "item_kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'revision') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "revision" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'status') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'user_id') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'tool_name') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "tool_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'kernel_session_id') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "kernel_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'schema_version') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "schema_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'user_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'model_name') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "model_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'status') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'start_time') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "start_time" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'end_time') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "end_time" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'total_tokens') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "total_tokens" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'prompt_tokens') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "prompt_tokens" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'completion_tokens') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "completion_tokens" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'cost_estimate_usd') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "cost_estimate_usd" DOUBLE PRECISION;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_login_challenges' AND column_name = 'challenge_token') THEN
    ALTER TABLE public."admin_login_challenges" ADD COLUMN "challenge_token" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_login_challenges' AND column_name = 'username') THEN
    ALTER TABLE public."admin_login_challenges" ADD COLUMN "username" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_login_challenges' AND column_name = 'status') THEN
    ALTER TABLE public."admin_login_challenges" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_login_challenges' AND column_name = 'expires_at') THEN
    ALTER TABLE public."admin_login_challenges" ADD COLUMN "expires_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_sessions' AND column_name = 'token_id') THEN
    ALTER TABLE public."end_user_sessions" ADD COLUMN "token_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_sessions' AND column_name = 'user_id') THEN
    ALTER TABLE public."end_user_sessions" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_sessions' AND column_name = 'status') THEN
    ALTER TABLE public."end_user_sessions" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_sessions' AND column_name = 'last_seen_at') THEN
    ALTER TABLE public."end_user_sessions" ADD COLUMN "last_seen_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'session_id') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'username') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "username" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'status') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'expires_at') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "expires_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'next_run_at') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "next_run_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'lease_until') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "lease_until" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'lease_owner') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "lease_owner" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'schedule_kind') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "schedule_kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'last_run_status') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "last_run_status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'timezone') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "timezone" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'status') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'started_at') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "started_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'finished_at') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "finished_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'run_id') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "run_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'job_id') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "job_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'profile_version') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'status') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'active') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "active" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'model_instance_id') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "model_instance_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'context_window') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "context_window" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'max_output_tokens') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "max_output_tokens" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'execution_mode') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "execution_mode" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'execution_location') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "execution_location" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'runtime_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "runtime_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'kernel_version') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "kernel_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'event_cursor') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "event_cursor" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'isolation_key') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "isolation_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'detached_head') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "detached_head" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'worktree') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "worktree" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_audit' AND column_name = 'action') THEN
    ALTER TABLE public."runtime_profile_audit" ADD COLUMN "action" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_audit' AND column_name = 'actor_id') THEN
    ALTER TABLE public."runtime_profile_audit" ADD COLUMN "actor_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_audit' AND column_name = 'profile_version') THEN
    ALTER TABLE public."runtime_profile_audit" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'autonomy_matrix' AND column_name = 'decision') THEN
    ALTER TABLE public."autonomy_matrix" ADD COLUMN "decision" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'autonomy_matrix' AND column_name = 'level') THEN
    ALTER TABLE public."autonomy_matrix" ADD COLUMN "level" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'autonomy_matrix' AND column_name = 'risk') THEN
    ALTER TABLE public."autonomy_matrix" ADD COLUMN "risk" TEXT;
  END IF;
END $$;

-- 列数：101，表数：19
