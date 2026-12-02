-- 027-R3 批次 E：加列（public schema）。可重跑：openGauss A 模式不支持 ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。
-- 生成器：build_batch_e.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_account_groups' AND column_name = 'description') THEN
    ALTER TABLE public."admin_account_groups" ADD COLUMN "description" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_accounts' AND column_name = 'org_name') THEN
    ALTER TABLE public."admin_accounts" ADD COLUMN "org_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_accounts' AND column_name = 'password_salt') THEN
    ALTER TABLE public."admin_accounts" ADD COLUMN "password_salt" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_accounts' AND column_name = 'role_name') THEN
    ALTER TABLE public."admin_accounts" ADD COLUMN "role_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_login_challenges' AND column_name = 'used_tenant_id') THEN
    ALTER TABLE public."admin_login_challenges" ADD COLUMN "used_tenant_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'api_key_encrypted') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "api_key_encrypted" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'api_key_masked') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "api_key_masked" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'api_version') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "api_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'base_url') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "base_url" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_groups' AND column_name = 'description') THEN
    ALTER TABLE public."admin_model_groups" ADD COLUMN "description" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_instances' AND column_name = 'api_key_masked') THEN
    ALTER TABLE public."admin_model_instances" ADD COLUMN "api_key_masked" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_instances' AND column_name = 'health_status') THEN
    ALTER TABLE public."admin_model_instances" ADD COLUMN "health_status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_providers' AND column_name = 'provider_type') THEN
    ALTER TABLE public."admin_model_providers" ADD COLUMN "provider_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_recovery_tokens' AND column_name = 'token_hash') THEN
    ALTER TABLE public."admin_recovery_tokens" ADD COLUMN "token_hash" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_recovery_tokens' AND column_name = 'username') THEN
    ALTER TABLE public."admin_recovery_tokens" ADD COLUMN "username" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_requests' AND column_name = 'asset_id') THEN
    ALTER TABLE public."approval_requests" ADD COLUMN "asset_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_requests' AND column_name = 'asset_type') THEN
    ALTER TABLE public."approval_requests" ADD COLUMN "asset_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_requests' AND column_name = 'reason') THEN
    ALTER TABLE public."approval_requests" ADD COLUMN "reason" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_requests' AND column_name = 'status') THEN
    ALTER TABLE public."approval_requests" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'deadline') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "deadline" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'revision') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "revision" BIGINT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'source_id') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "source_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'state') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "state" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'ticket_id') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "ticket_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'approval_tickets' AND column_name = 'token_hash') THEN
    ALTER TABLE public."approval_tickets" ADD COLUMN "token_hash" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'category') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "category" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'description') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "description" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'digest') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "digest" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'name') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'owner_id') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "owner_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'asset_templates' AND column_name = 'template_id') THEN
    ALTER TABLE public."asset_templates" ADD COLUMN "template_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'audit_logs' AND column_name = 'action') THEN
    ALTER TABLE public."audit_logs" ADD COLUMN "action" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'audit_logs' AND column_name = 'operator') THEN
    ALTER TABLE public."audit_logs" ADD COLUMN "operator" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'audit_logs' AND column_name = 'target_id') THEN
    ALTER TABLE public."audit_logs" ADD COLUMN "target_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'audit_logs' AND column_name = 'target_type') THEN
    ALTER TABLE public."audit_logs" ADD COLUMN "target_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'code') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "code" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'entity_type') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "entity_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'name') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'ontology_id') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "ontology_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'order_no') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "order_no" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'business_entity_index' AND column_name = 'sku') THEN
    ALTER TABLE public."business_entity_index" ADD COLUMN "sku" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'asset_id') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "asset_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'key') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chat_sessions' AND column_name = 'ended_at') THEN
    ALTER TABLE public."chat_sessions" ADD COLUMN "ended_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'connector_installs' AND column_name = 'name') THEN
    ALTER TABLE public."connector_installs" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'connector_installs' AND column_name = 'template_id') THEN
    ALTER TABLE public."connector_installs" ADD COLUMN "template_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'connector_installs' AND column_name = 'tool_id') THEN
    ALTER TABLE public."connector_installs" ADD COLUMN "tool_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'dag_definitions' AND column_name = 'orchestration_id') THEN
    ALTER TABLE public."dag_definitions" ADD COLUMN "orchestration_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'document_id') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "document_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'error') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "error" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'job_id') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "job_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'job_type') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "job_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'egress_allowlist' AND column_name = 'entry_id') THEN
    ALTER TABLE public."egress_allowlist" ADD COLUMN "entry_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'egress_allowlist' AND column_name = 'match_domain') THEN
    ALTER TABLE public."egress_allowlist" ADD COLUMN "match_domain" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'description') THEN
    ALTER TABLE public."employees" ADD COLUMN "description" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'employee_id') THEN
    ALTER TABLE public."employees" ADD COLUMN "employee_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'memory_scope') THEN
    ALTER TABLE public."employees" ADD COLUMN "memory_scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'skill_access_mode') THEN
    ALTER TABLE public."employees" ADD COLUMN "skill_access_mode" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'tool_access_mode') THEN
    ALTER TABLE public."employees" ADD COLUMN "tool_access_mode" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_users' AND column_name = 'password_salt') THEN
    ALTER TABLE public."end_users" ADD COLUMN "password_salt" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_session_approval_grants' AND column_name = 'source_action_id') THEN
    ALTER TABLE public."enterprise_session_approval_grants" ADD COLUMN "source_action_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'decided_by') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "decided_by" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'grant_scope') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "grant_scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'kernel_session_id') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "kernel_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'message_id') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "message_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'profile_version') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'reason') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "reason" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_tool_approvals' AND column_name = 'scope_key') THEN
    ALTER TABLE public."enterprise_tool_approvals" ADD COLUMN "scope_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_search_configs' AND column_name = 'health_status') THEN
    ALTER TABLE public."external_search_configs" ADD COLUMN "health_status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_search_configs' AND column_name = 'last_error') THEN
    ALTER TABLE public."external_search_configs" ADD COLUMN "last_error" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'external_tools' AND column_name = 'usage_hint') THEN
    ALTER TABLE public."external_tools" ADD COLUMN "usage_hint" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'autonomy_level') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "autonomy_level" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'hook_rules' AND column_name = 'rule_type') THEN
    ALTER TABLE public."hook_rules" ADD COLUMN "rule_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'hook_rules' AND column_name = 'scope') THEN
    ALTER TABLE public."hook_rules" ADD COLUMN "scope" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'knowledge_resources' AND column_name = 'resource_type') THEN
    ALTER TABLE public."knowledge_resources" ADD COLUMN "resource_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'organizations' AND column_name = 'owner_user_id') THEN
    ALTER TABLE public."organizations" ADD COLUMN "owner_user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'organizations' AND column_name = 'slug') THEN
    ALTER TABLE public."organizations" ADD COLUMN "slug" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_role_migrations' AND column_name = 'completed_by') THEN
    ALTER TABLE public."position_role_migrations" ADD COLUMN "completed_by" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_roles' AND column_name = 'skill_access_mode') THEN
    ALTER TABLE public."position_roles" ADD COLUMN "skill_access_mode" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'position_roles' AND column_name = 'tool_access_mode') THEN
    ALTER TABLE public."position_roles" ADD COLUMN "tool_access_mode" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'presence_heartbeats' AND column_name = 'session_id') THEN
    ALTER TABLE public."presence_heartbeats" ADD COLUMN "session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'projects' AND column_name = 'title') THEN
    ALTER TABLE public."projects" ADD COLUMN "title" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'content_hash') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "content_hash" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'display_name') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "display_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'model_name') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "model_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'model_source_tenant_id') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "model_source_tenant_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'subject_user_id') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "subject_user_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'dispatch_owner') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "dispatch_owner" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'error') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "error" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'message_id') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "message_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_job_runs' AND column_name = 'session_id') THEN
    ALTER TABLE public."scheduled_job_runs" ADD COLUMN "session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'last_session_id') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "last_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'prompt') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "prompt" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'scheduled_jobs' AND column_name = 'session_title_template') THEN
    ALTER TABLE public."scheduled_jobs" ADD COLUMN "session_title_template" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'session_presence_state' AND column_name = 'session_id') THEN
    ALTER TABLE public."session_presence_state" ADD COLUMN "session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'kind') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'root_prefix') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "root_prefix" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_packages' AND column_name = 'slug') THEN
    ALTER TABLE public."skill_packages" ADD COLUMN "slug" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_quality_metrics' AND column_name = 'date') THEN
    ALTER TABLE public."skill_quality_metrics" ADD COLUMN "date" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skill_quality_metrics' AND column_name = 'skill_key') THEN
    ALTER TABLE public."skill_quality_metrics" ADD COLUMN "skill_key" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'category') THEN
    ALTER TABLE public."skills" ADD COLUMN "category" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'notes') THEN
    ALTER TABLE public."skills" ADD COLUMN "notes" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'package_digest') THEN
    ALTER TABLE public."skills" ADD COLUMN "package_digest" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'package_id') THEN
    ALTER TABLE public."skills" ADD COLUMN "package_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'package_kind') THEN
    ALTER TABLE public."skills" ADD COLUMN "package_kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'scenario') THEN
    ALTER TABLE public."skills" ADD COLUMN "scenario" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'skill_type') THEN
    ALTER TABLE public."skills" ADD COLUMN "skill_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'skills' AND column_name = 'summary') THEN
    ALTER TABLE public."skills" ADD COLUMN "summary" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'tenants' AND column_name = 'admin_username') THEN
    ALTER TABLE public."tenants" ADD COLUMN "admin_username" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'trust_ratings' AND column_name = 'asset_id') THEN
    ALTER TABLE public."trust_ratings" ADD COLUMN "asset_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_quota_policies' AND column_name = 'scope_id') THEN
    ALTER TABLE public."user_quota_policies" ADD COLUMN "scope_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_quota_policies' AND column_name = 'scope_type') THEN
    ALTER TABLE public."user_quota_policies" ADD COLUMN "scope_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_quota_policies' AND column_name = 'updated_by') THEN
    ALTER TABLE public."user_quota_policies" ADD COLUMN "updated_by" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'category') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "category" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'description') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "description" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'name') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'notes') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "notes" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'role') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "role" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'scenario') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "scenario" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'skill_contract_version') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "skill_contract_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'skill_type') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "skill_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'summary') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "summary" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_skills' AND column_name = 'type') THEN
    ALTER TABLE public."user_skills" ADD COLUMN "type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'action') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "action" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'before_quota_tokens') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "before_quota_tokens" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'operator') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "operator" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'reason') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "reason" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'user_token_allocation_logs' AND column_name = 'user_id') THEN
    ALTER TABLE public."user_token_allocation_logs" ADD COLUMN "user_id" TEXT;
  END IF;
END $$;

-- 列数：128，表数：44
