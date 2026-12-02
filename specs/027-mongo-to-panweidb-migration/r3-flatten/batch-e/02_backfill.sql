-- 027-R3 批次 E：doc → 列回填。可重跑：只填 NULL 列且带形态正则，非法/历史异形值跳过而不是让整条语句失败。
-- 生成器：build_batch_e.py（勿手改）

UPDATE public."admin_account_groups"
   SET "description" = doc->>'description'
 WHERE "description" IS NULL
   AND doc->>'description' IS NOT NULL;
UPDATE public."admin_accounts"
   SET "org_name" = doc->>'org_name'
 WHERE "org_name" IS NULL
   AND doc->>'org_name' IS NOT NULL;
UPDATE public."admin_accounts"
   SET "password_salt" = doc->>'password_salt'
 WHERE "password_salt" IS NULL
   AND doc->>'password_salt' IS NOT NULL;
UPDATE public."admin_accounts"
   SET "role_name" = doc->>'role_name'
 WHERE "role_name" IS NULL
   AND doc->>'role_name' IS NOT NULL;
UPDATE public."admin_login_challenges"
   SET "used_tenant_id" = doc->>'used_tenant_id'
 WHERE "used_tenant_id" IS NULL
   AND doc->>'used_tenant_id' IS NOT NULL;
UPDATE public."admin_model_groups"
   SET "api_key_encrypted" = doc->>'api_key_encrypted'
 WHERE "api_key_encrypted" IS NULL
   AND doc->>'api_key_encrypted' IS NOT NULL;
UPDATE public."admin_model_groups"
   SET "api_key_masked" = doc->>'api_key_masked'
 WHERE "api_key_masked" IS NULL
   AND doc->>'api_key_masked' IS NOT NULL;
UPDATE public."admin_model_groups"
   SET "api_version" = doc->>'api_version'
 WHERE "api_version" IS NULL
   AND doc->>'api_version' IS NOT NULL;
UPDATE public."admin_model_groups"
   SET "base_url" = doc->>'base_url'
 WHERE "base_url" IS NULL
   AND doc->>'base_url' IS NOT NULL;
UPDATE public."admin_model_groups"
   SET "description" = doc->>'description'
 WHERE "description" IS NULL
   AND doc->>'description' IS NOT NULL;
UPDATE public."admin_model_instances"
   SET "api_key_masked" = doc->>'api_key_masked'
 WHERE "api_key_masked" IS NULL
   AND doc->>'api_key_masked' IS NOT NULL;
UPDATE public."admin_model_instances"
   SET "health_status" = doc->>'health_status'
 WHERE "health_status" IS NULL
   AND doc->>'health_status' IS NOT NULL;
UPDATE public."admin_model_providers"
   SET "provider_type" = doc->>'provider_type'
 WHERE "provider_type" IS NULL
   AND doc->>'provider_type' IS NOT NULL;
UPDATE public."admin_recovery_tokens"
   SET "token_hash" = doc->>'token_hash'
 WHERE "token_hash" IS NULL
   AND doc->>'token_hash' IS NOT NULL;
UPDATE public."admin_recovery_tokens"
   SET "username" = doc->>'username'
 WHERE "username" IS NULL
   AND doc->>'username' IS NOT NULL;
UPDATE public."approval_requests"
   SET "asset_id" = doc->>'asset_id'
 WHERE "asset_id" IS NULL
   AND doc->>'asset_id' IS NOT NULL;
UPDATE public."approval_requests"
   SET "asset_type" = doc->>'asset_type'
 WHERE "asset_type" IS NULL
   AND doc->>'asset_type' IS NOT NULL;
UPDATE public."approval_requests"
   SET "reason" = doc->>'reason'
 WHERE "reason" IS NULL
   AND doc->>'reason' IS NOT NULL;
UPDATE public."approval_requests"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."approval_tickets"
   SET "deadline" = (doc->>'deadline')::timestamptz
 WHERE "deadline" IS NULL
   AND doc->>'deadline' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."approval_tickets"
   SET "deadline" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'deadline')::double precision * INTERVAL '1 second')
 WHERE "deadline" IS NULL
   AND doc->>'deadline' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."approval_tickets"
   SET "revision" = (doc->>'revision')::bigint
 WHERE "revision" IS NULL
   AND doc->>'revision' ~ '^-?[0-9]{1,18}$';
UPDATE public."approval_tickets"
   SET "source_id" = doc->>'source_id'
 WHERE "source_id" IS NULL
   AND doc->>'source_id' IS NOT NULL;
UPDATE public."approval_tickets"
   SET "state" = doc->>'state'
 WHERE "state" IS NULL
   AND doc->>'state' IS NOT NULL;
UPDATE public."approval_tickets"
   SET "ticket_id" = doc->>'ticket_id'
 WHERE "ticket_id" IS NULL
   AND doc->>'ticket_id' IS NOT NULL;
UPDATE public."approval_tickets"
   SET "token_hash" = doc->>'token_hash'
 WHERE "token_hash" IS NULL
   AND doc->>'token_hash' IS NOT NULL;
UPDATE public."asset_templates"
   SET "category" = doc->>'category'
 WHERE "category" IS NULL
   AND doc->>'category' IS NOT NULL;
UPDATE public."asset_templates"
   SET "description" = doc->>'description'
 WHERE "description" IS NULL
   AND doc->>'description' IS NOT NULL;
UPDATE public."asset_templates"
   SET "digest" = doc->>'digest'
 WHERE "digest" IS NULL
   AND doc->>'digest' IS NOT NULL;
UPDATE public."asset_templates"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."asset_templates"
   SET "owner_id" = doc->>'owner_id'
 WHERE "owner_id" IS NULL
   AND doc->>'owner_id' IS NOT NULL;
UPDATE public."asset_templates"
   SET "template_id" = doc->>'template_id'
 WHERE "template_id" IS NULL
   AND doc->>'template_id' IS NOT NULL;
UPDATE public."audit_logs"
   SET "action" = doc->>'action'
 WHERE "action" IS NULL
   AND doc->>'action' IS NOT NULL;
UPDATE public."audit_logs"
   SET "operator" = doc->>'operator'
 WHERE "operator" IS NULL
   AND doc->>'operator' IS NOT NULL;
UPDATE public."audit_logs"
   SET "target_id" = doc->>'target_id'
 WHERE "target_id" IS NULL
   AND doc->>'target_id' IS NOT NULL;
UPDATE public."audit_logs"
   SET "target_type" = doc->>'target_type'
 WHERE "target_type" IS NULL
   AND doc->>'target_type' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "code" = doc->>'code'
 WHERE "code" IS NULL
   AND doc->>'code' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "entity_type" = doc->>'entity_type'
 WHERE "entity_type" IS NULL
   AND doc->>'entity_type' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "ontology_id" = doc->>'ontology_id'
 WHERE "ontology_id" IS NULL
   AND doc->>'ontology_id' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "order_no" = doc->>'orderNo'
 WHERE "order_no" IS NULL
   AND doc->>'orderNo' IS NOT NULL;
UPDATE public."business_entity_index"
   SET "sku" = doc->>'sku'
 WHERE "sku" IS NULL
   AND doc->>'sku' IS NOT NULL;
UPDATE public."capability_assets"
   SET "asset_id" = doc->>'asset_id'
 WHERE "asset_id" IS NULL
   AND doc->>'asset_id' IS NOT NULL;
UPDATE public."capability_assets"
   SET "key" = doc->>'key'
 WHERE "key" IS NULL
   AND doc->>'key' IS NOT NULL;
UPDATE public."chat_sessions"
   SET "ended_at" = (doc->>'ended_at')::timestamptz
 WHERE "ended_at" IS NULL
   AND doc->>'ended_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."chat_sessions"
   SET "ended_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'ended_at')::double precision * INTERVAL '1 second')
 WHERE "ended_at" IS NULL
   AND doc->>'ended_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."connector_installs"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."connector_installs"
   SET "template_id" = doc->>'template_id'
 WHERE "template_id" IS NULL
   AND doc->>'template_id' IS NOT NULL;
UPDATE public."connector_installs"
   SET "tool_id" = doc->>'tool_id'
 WHERE "tool_id" IS NULL
   AND doc->>'tool_id' IS NOT NULL;
UPDATE public."dag_definitions"
   SET "orchestration_id" = doc->>'orchestration_id'
 WHERE "orchestration_id" IS NULL
   AND doc->>'orchestration_id' IS NOT NULL;
UPDATE public."document_jobs"
   SET "document_id" = doc->>'documentId'
 WHERE "document_id" IS NULL
   AND doc->>'documentId' IS NOT NULL;
UPDATE public."document_jobs"
   SET "error" = doc->>'error'
 WHERE "error" IS NULL
   AND doc->>'error' IS NOT NULL;
UPDATE public."document_jobs"
   SET "job_id" = doc->>'jobId'
 WHERE "job_id" IS NULL
   AND doc->>'jobId' IS NOT NULL;
UPDATE public."document_jobs"
   SET "job_type" = doc->>'jobType'
 WHERE "job_type" IS NULL
   AND doc->>'jobType' IS NOT NULL;
UPDATE public."egress_allowlist"
   SET "entry_id" = doc->>'entry_id'
 WHERE "entry_id" IS NULL
   AND doc->>'entry_id' IS NOT NULL;
UPDATE public."egress_allowlist"
   SET "match_domain" = doc->>'match_domain'
 WHERE "match_domain" IS NULL
   AND doc->>'match_domain' IS NOT NULL;
UPDATE public."employees"
   SET "description" = doc->>'description'
 WHERE "description" IS NULL
   AND doc->>'description' IS NOT NULL;
UPDATE public."employees"
   SET "employee_id" = doc->>'employee_id'
 WHERE "employee_id" IS NULL
   AND doc->>'employee_id' IS NOT NULL;
UPDATE public."employees"
   SET "memory_scope" = doc->>'memory_scope'
 WHERE "memory_scope" IS NULL
   AND doc->>'memory_scope' IS NOT NULL;
UPDATE public."employees"
   SET "skill_access_mode" = doc->>'skill_access_mode'
 WHERE "skill_access_mode" IS NULL
   AND doc->>'skill_access_mode' IS NOT NULL;
UPDATE public."employees"
   SET "tool_access_mode" = doc->>'tool_access_mode'
 WHERE "tool_access_mode" IS NULL
   AND doc->>'tool_access_mode' IS NOT NULL;
UPDATE public."end_users"
   SET "password_salt" = doc->>'password_salt'
 WHERE "password_salt" IS NULL
   AND doc->>'password_salt' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "source_action_id" = doc->>'source_action_id'
 WHERE "source_action_id" IS NULL
   AND doc->>'source_action_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "decided_by" = doc->>'decided_by'
 WHERE "decided_by" IS NULL
   AND doc->>'decided_by' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "grant_scope" = doc->>'grant_scope'
 WHERE "grant_scope" IS NULL
   AND doc->>'grant_scope' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "kernel_session_id" = doc->>'kernel_session_id'
 WHERE "kernel_session_id" IS NULL
   AND doc->>'kernel_session_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "message_id" = doc->>'message_id'
 WHERE "message_id" IS NULL
   AND doc->>'message_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "reason" = doc->>'reason'
 WHERE "reason" IS NULL
   AND doc->>'reason' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "scope_key" = doc->>'scope_key'
 WHERE "scope_key" IS NULL
   AND doc->>'scope_key' IS NOT NULL;
UPDATE public."external_search_configs"
   SET "health_status" = doc->>'health_status'
 WHERE "health_status" IS NULL
   AND doc->>'health_status' IS NOT NULL;
UPDATE public."external_search_configs"
   SET "last_error" = doc->>'last_error'
 WHERE "last_error" IS NULL
   AND doc->>'last_error' IS NOT NULL;
UPDATE public."external_tools"
   SET "usage_hint" = doc->>'usage_hint'
 WHERE "usage_hint" IS NULL
   AND doc->>'usage_hint' IS NOT NULL;
UPDATE public."gate_events"
   SET "autonomy_level" = doc->>'autonomy_level'
 WHERE "autonomy_level" IS NULL
   AND doc->>'autonomy_level' IS NOT NULL;
UPDATE public."hook_rules"
   SET "rule_type" = doc->>'rule_type'
 WHERE "rule_type" IS NULL
   AND doc->>'rule_type' IS NOT NULL;
UPDATE public."hook_rules"
   SET "scope" = doc->>'scope'
 WHERE "scope" IS NULL
   AND doc->>'scope' IS NOT NULL;
UPDATE public."knowledge_resources"
   SET "resource_type" = doc->>'resource_type'
 WHERE "resource_type" IS NULL
   AND doc->>'resource_type' IS NOT NULL;
UPDATE public."organizations"
   SET "owner_user_id" = doc->>'owner_user_id'
 WHERE "owner_user_id" IS NULL
   AND doc->>'owner_user_id' IS NOT NULL;
UPDATE public."organizations"
   SET "slug" = doc->>'slug'
 WHERE "slug" IS NULL
   AND doc->>'slug' IS NOT NULL;
UPDATE public."position_role_migrations"
   SET "completed_by" = doc->>'completed_by'
 WHERE "completed_by" IS NULL
   AND doc->>'completed_by' IS NOT NULL;
UPDATE public."position_roles"
   SET "skill_access_mode" = doc->>'skill_access_mode'
 WHERE "skill_access_mode" IS NULL
   AND doc->>'skill_access_mode' IS NOT NULL;
UPDATE public."position_roles"
   SET "tool_access_mode" = doc->>'tool_access_mode'
 WHERE "tool_access_mode" IS NULL
   AND doc->>'tool_access_mode' IS NOT NULL;
UPDATE public."presence_heartbeats"
   SET "session_id" = doc->>'session_id'
 WHERE "session_id" IS NULL
   AND doc->>'session_id' IS NOT NULL;
UPDATE public."projects"
   SET "title" = doc->>'title'
 WHERE "title" IS NULL
   AND doc->>'title' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "content_hash" = doc->>'content_hash'
 WHERE "content_hash" IS NULL
   AND doc->>'content_hash' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "display_name" = doc->>'display_name'
 WHERE "display_name" IS NULL
   AND doc->>'display_name' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "model_name" = doc->>'model_name'
 WHERE "model_name" IS NULL
   AND doc->>'model_name' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "model_source_tenant_id" = doc->>'model_source_tenant_id'
 WHERE "model_source_tenant_id" IS NULL
   AND doc->>'model_source_tenant_id' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "subject_user_id" = doc->>'subject_user_id'
 WHERE "subject_user_id" IS NULL
   AND doc->>'subject_user_id' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "dispatch_owner" = doc->>'dispatch_owner'
 WHERE "dispatch_owner" IS NULL
   AND doc->>'dispatch_owner' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "error" = doc->>'error'
 WHERE "error" IS NULL
   AND doc->>'error' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "message_id" = doc->>'message_id'
 WHERE "message_id" IS NULL
   AND doc->>'message_id' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "session_id" = doc->>'session_id'
 WHERE "session_id" IS NULL
   AND doc->>'session_id' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "last_session_id" = doc->>'last_session_id'
 WHERE "last_session_id" IS NULL
   AND doc->>'last_session_id' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "prompt" = doc->>'prompt'
 WHERE "prompt" IS NULL
   AND doc->>'prompt' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "session_title_template" = doc->>'session_title_template'
 WHERE "session_title_template" IS NULL
   AND doc->>'session_title_template' IS NOT NULL;
UPDATE public."session_presence_state"
   SET "session_id" = doc->>'session_id'
 WHERE "session_id" IS NULL
   AND doc->>'session_id' IS NOT NULL;
UPDATE public."skill_packages"
   SET "kind" = doc->>'kind'
 WHERE "kind" IS NULL
   AND doc->>'kind' IS NOT NULL;
UPDATE public."skill_packages"
   SET "root_prefix" = doc->>'root_prefix'
 WHERE "root_prefix" IS NULL
   AND doc->>'root_prefix' IS NOT NULL;
UPDATE public."skill_packages"
   SET "slug" = doc->>'slug'
 WHERE "slug" IS NULL
   AND doc->>'slug' IS NOT NULL;
UPDATE public."skill_quality_metrics"
   SET "date" = doc->>'date'
 WHERE "date" IS NULL
   AND doc->>'date' IS NOT NULL;
UPDATE public."skill_quality_metrics"
   SET "skill_key" = doc->>'skill_key'
 WHERE "skill_key" IS NULL
   AND doc->>'skill_key' IS NOT NULL;
UPDATE public."skills"
   SET "category" = doc->>'category'
 WHERE "category" IS NULL
   AND doc->>'category' IS NOT NULL;
UPDATE public."skills"
   SET "notes" = doc->>'notes'
 WHERE "notes" IS NULL
   AND doc->>'notes' IS NOT NULL;
UPDATE public."skills"
   SET "package_digest" = doc->>'package_digest'
 WHERE "package_digest" IS NULL
   AND doc->>'package_digest' IS NOT NULL;
UPDATE public."skills"
   SET "package_id" = doc->>'package_id'
 WHERE "package_id" IS NULL
   AND doc->>'package_id' IS NOT NULL;
UPDATE public."skills"
   SET "package_kind" = doc->>'package_kind'
 WHERE "package_kind" IS NULL
   AND doc->>'package_kind' IS NOT NULL;
UPDATE public."skills"
   SET "scenario" = doc->>'scenario'
 WHERE "scenario" IS NULL
   AND doc->>'scenario' IS NOT NULL;
UPDATE public."skills"
   SET "skill_type" = doc->>'skill_type'
 WHERE "skill_type" IS NULL
   AND doc->>'skill_type' IS NOT NULL;
UPDATE public."skills"
   SET "summary" = doc->>'summary'
 WHERE "summary" IS NULL
   AND doc->>'summary' IS NOT NULL;
UPDATE public."tenants"
   SET "admin_username" = doc->>'admin_username'
 WHERE "admin_username" IS NULL
   AND doc->>'admin_username' IS NOT NULL;
UPDATE public."trust_ratings"
   SET "asset_id" = doc->>'asset_id'
 WHERE "asset_id" IS NULL
   AND doc->>'asset_id' IS NOT NULL;
UPDATE public."user_quota_policies"
   SET "scope_id" = doc->>'scope_id'
 WHERE "scope_id" IS NULL
   AND doc->>'scope_id' IS NOT NULL;
UPDATE public."user_quota_policies"
   SET "scope_type" = doc->>'scope_type'
 WHERE "scope_type" IS NULL
   AND doc->>'scope_type' IS NOT NULL;
UPDATE public."user_quota_policies"
   SET "updated_by" = doc->>'updated_by'
 WHERE "updated_by" IS NULL
   AND doc->>'updated_by' IS NOT NULL;
UPDATE public."user_skills"
   SET "category" = doc->>'category'
 WHERE "category" IS NULL
   AND doc->>'category' IS NOT NULL;
UPDATE public."user_skills"
   SET "description" = doc->>'description'
 WHERE "description" IS NULL
   AND doc->>'description' IS NOT NULL;
UPDATE public."user_skills"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."user_skills"
   SET "notes" = doc->>'notes'
 WHERE "notes" IS NULL
   AND doc->>'notes' IS NOT NULL;
UPDATE public."user_skills"
   SET "role" = doc->>'role'
 WHERE "role" IS NULL
   AND doc->>'role' IS NOT NULL;
UPDATE public."user_skills"
   SET "scenario" = doc->>'scenario'
 WHERE "scenario" IS NULL
   AND doc->>'scenario' IS NOT NULL;
UPDATE public."user_skills"
   SET "skill_contract_version" = doc->>'skill_contract_version'
 WHERE "skill_contract_version" IS NULL
   AND doc->>'skill_contract_version' IS NOT NULL;
UPDATE public."user_skills"
   SET "skill_type" = doc->>'skill_type'
 WHERE "skill_type" IS NULL
   AND doc->>'skill_type' IS NOT NULL;
UPDATE public."user_skills"
   SET "summary" = doc->>'summary'
 WHERE "summary" IS NULL
   AND doc->>'summary' IS NOT NULL;
UPDATE public."user_skills"
   SET "type" = doc->>'type'
 WHERE "type" IS NULL
   AND doc->>'type' IS NOT NULL;
UPDATE public."user_token_allocation_logs"
   SET "action" = doc->>'action'
 WHERE "action" IS NULL
   AND doc->>'action' IS NOT NULL;
UPDATE public."user_token_allocation_logs"
   SET "before_quota_tokens" = (doc->>'before_quota_tokens')::integer
 WHERE "before_quota_tokens" IS NULL
   AND doc->>'before_quota_tokens' ~ '^-?[0-9]{1,9}$';
UPDATE public."user_token_allocation_logs"
   SET "operator" = doc->>'operator'
 WHERE "operator" IS NULL
   AND doc->>'operator' IS NOT NULL;
UPDATE public."user_token_allocation_logs"
   SET "reason" = doc->>'reason'
 WHERE "reason" IS NULL
   AND doc->>'reason' IS NOT NULL;
UPDATE public."user_token_allocation_logs"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;

