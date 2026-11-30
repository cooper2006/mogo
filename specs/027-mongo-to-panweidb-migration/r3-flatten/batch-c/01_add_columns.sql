-- 027-R3 批次 C：加列（public schema）。可重跑：openGauss A 模式不支持 ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。
-- 生成器：build_batch_c.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_account_groups' AND column_name = 'code') THEN
    ALTER TABLE public."admin_account_groups" ADD COLUMN "code" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_accounts' AND column_name = 'group_code') THEN
    ALTER TABLE public."admin_accounts" ADD COLUMN "group_code" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_accounts' AND column_name = 'is_protected') THEN
    ALTER TABLE public."admin_accounts" ADD COLUMN "is_protected" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'name') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_instances' AND column_name = 'group_id') THEN
    ALTER TABLE public."admin_model_instances" ADD COLUMN "group_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_providers' AND column_name = 'code') THEN
    ALTER TABLE public."admin_model_providers" ADD COLUMN "code" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_recovery_tokens' AND column_name = 'expires_at') THEN
    ALTER TABLE public."admin_recovery_tokens" ADD COLUMN "expires_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_recovery_tokens' AND column_name = 'used') THEN
    ALTER TABLE public."admin_recovery_tokens" ADD COLUMN "used" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'backfilled_at') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "backfilled_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'revoked_at') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "revoked_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'binding_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "binding_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'current') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "current" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'user_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'autonomy_matrix' AND column_name = 'cell') THEN
    ALTER TABLE public."autonomy_matrix" ADD COLUMN "cell" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chat_messages' AND column_name = 'message_id') THEN
    ALTER TABLE public."chat_messages" ADD COLUMN "message_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chat_messages' AND column_name = 'seq') THEN
    ALTER TABLE public."chat_messages" ADD COLUMN "seq" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chat_sessions' AND column_name = 'message_count') THEN
    ALTER TABLE public."chat_sessions" ADD COLUMN "message_count" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chat_sessions' AND column_name = 'next_message_seq') THEN
    ALTER TABLE public."chat_sessions" ADD COLUMN "next_message_seq" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'attempts') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "attempts" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'finished_at') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "finished_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'progress') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "progress" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'started_at') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "started_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'status') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'dsh_plugin_installations' AND column_name = 'engine') THEN
    ALTER TABLE public."dsh_plugin_installations" ADD COLUMN "engine" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'dsh_plugin_installations' AND column_name = 'name') THEN
    ALTER TABLE public."dsh_plugin_installations" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'creator_id') THEN
    ALTER TABLE public."employees" ADD COLUMN "creator_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'name') THEN
    ALTER TABLE public."employees" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'status') THEN
    ALTER TABLE public."employees" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_org_relations' AND column_name = 'is_primary') THEN
    ALTER TABLE public."end_user_org_relations" ADD COLUMN "is_primary" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'action_id') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "action_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'idempotency_key') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "idempotency_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'grant_id') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "grant_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'profile_version') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'scope_key') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "scope_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'status') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'user_id') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'action_id') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "action_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'conversation_id') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "conversation_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'status') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'user_id') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_audit' AND column_name = 'occurred_at') THEN
    ALTER TABLE public."enterprise_tool_audit" ADD COLUMN "occurred_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_search_configs' AND column_name = 'enabled') THEN
    ALTER TABLE public."external_search_configs" ADD COLUMN "enabled" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_search_configs' AND column_name = 'last_test_at') THEN
    ALTER TABLE public."external_search_configs" ADD COLUMN "last_test_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_tools' AND column_name = 'scope') THEN
    ALTER TABLE public."external_tools" ADD COLUMN "scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_tools' AND column_name = 'type') THEN
    ALTER TABLE public."external_tools" ADD COLUMN "type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'occurred_at') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "occurred_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gatekeeper_rules' AND column_name = 'kind') THEN
    ALTER TABLE public."gatekeeper_rules" ADD COLUMN "kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'cursor') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "cursor" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'event_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "event_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'kernel_session_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "kernel_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'event_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "event_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'message_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "message_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'ts') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "ts" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'user_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'knowledge_resources' AND column_name = 'size') THEN
    ALTER TABLE public."knowledge_resources" ADD COLUMN "size" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'archived_at') THEN
    ALTER TABLE public."memories" ADD COLUMN "archived_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'last_accessed_at') THEN
    ALTER TABLE public."memories" ADD COLUMN "last_accessed_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'org_units' AND column_name = 'code') THEN
    ALTER TABLE public."org_units" ADD COLUMN "code" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'organizations' AND column_name = 'total_points') THEN
    ALTER TABLE public."organizations" ADD COLUMN "total_points" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'portal_listings' AND column_name = 'asset_key') THEN
    ALTER TABLE public."portal_listings" ADD COLUMN "asset_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'portal_listings' AND column_name = 'asset_type') THEN
    ALTER TABLE public."portal_listings" ADD COLUMN "asset_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_migrations' AND column_name = 'completed_at') THEN
    ALTER TABLE public."position_role_migrations" ADD COLUMN "completed_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_roles' AND column_name = 'protected') THEN
    ALTER TABLE public."position_roles" ADD COLUMN "protected" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_roles' AND column_name = 'system_key') THEN
    ALTER TABLE public."position_roles" ADD COLUMN "system_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'presence_heartbeats' AND column_name = 'last_beat') THEN
    ALTER TABLE public."presence_heartbeats" ADD COLUMN "last_beat" DOUBLE PRECISION;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'projects' AND column_name = 'status') THEN
    ALTER TABLE public."projects" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'projects' AND column_name = 'user_id') THEN
    ALTER TABLE public."projects" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'projects' AND column_name = 'workspace_id') THEN
    ALTER TABLE public."projects" ADD COLUMN "workspace_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_audit' AND column_name = 'occurred_at') THEN
    ALTER TABLE public."runtime_profile_audit" ADD COLUMN "occurred_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'published_at') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "published_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'dispatch_lease_until') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "dispatch_lease_until" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'owner_user_id') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "owner_user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'scheduled_for') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "scheduled_for" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'owner_user_id') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "owner_user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'run_at') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "run_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'digest') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "digest" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'owner_id') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "owner_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'owner_scope') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "owner_scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_quality_metrics' AND column_name = 'successful_calls') THEN
    ALTER TABLE public."skill_quality_metrics" ADD COLUMN "successful_calls" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_quality_metrics' AND column_name = 'total_calls') THEN
    ALTER TABLE public."skill_quality_metrics" ADD COLUMN "total_calls" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'enabled') THEN
    ALTER TABLE public."skills" ADD COLUMN "enabled" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'package_slug') THEN
    ALTER TABLE public."skills" ADD COLUMN "package_slug" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'source_kind') THEN
    ALTER TABLE public."skills" ADD COLUMN "source_kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'module') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "module" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'occurred_at') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "occurred_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_audit_logs' AND column_name = 'result') THEN
    ALTER TABLE public."system_audit_logs" ADD COLUMN "result" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'system_bootstrap' AND column_name = 'completed') THEN
    ALTER TABLE public."system_bootstrap" ADD COLUMN "completed" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'request_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "request_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'session_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'trace_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "trace_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'trust_ratings' AND column_name = 'asset_key') THEN
    ALTER TABLE public."trust_ratings" ADD COLUMN "asset_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'trust_ratings' AND column_name = 'asset_type') THEN
    ALTER TABLE public."trust_ratings" ADD COLUMN "asset_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'trust_ratings' AND column_name = 'level') THEN
    ALTER TABLE public."trust_ratings" ADD COLUMN "level" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'trust_ratings' AND column_name = 'score') THEN
    ALTER TABLE public."trust_ratings" ADD COLUMN "score" DOUBLE PRECISION;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_quota_policies' AND column_name = 'quota_tokens') THEN
    ALTER TABLE public."user_quota_policies" ADD COLUMN "quota_tokens" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'draft_updated_at') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "draft_updated_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'package_slug') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "package_slug" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'source_kind') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "source_kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'user_id') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'after_quota_tokens') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "after_quota_tokens" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'delta_tokens') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "delta_tokens" BIGINT;
  END IF;
END $$;

-- 列数：103，表数：48
