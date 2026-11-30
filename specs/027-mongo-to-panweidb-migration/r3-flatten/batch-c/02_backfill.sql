-- 027-R3 批次 C：doc → 列回填。可重跑：只填 NULL 列且带形态正则，非法/历史异形值跳过而不是让整条语句失败。
-- 生成器：build_batch_c.py（勿手改）

UPDATE public."admin_account_groups"
   SET "code" = doc->>'code'
 WHERE "code" IS NULL
   AND doc->>'code' IS NOT NULL;
UPDATE public."admin_accounts"
   SET "group_code" = doc->>'group_code'
 WHERE "group_code" IS NULL
   AND doc->>'group_code' IS NOT NULL;
UPDATE public."admin_accounts"
   SET "is_protected" = (doc->>'is_protected')::boolean
 WHERE "is_protected" IS NULL
   AND doc->>'is_protected' IN ('true','false');
UPDATE public."admin_model_groups"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."admin_model_instances"
   SET "group_id" = doc->>'group_id'
 WHERE "group_id" IS NULL
   AND doc->>'group_id' IS NOT NULL;
UPDATE public."admin_model_providers"
   SET "code" = doc->>'code'
 WHERE "code" IS NULL
   AND doc->>'code' IS NOT NULL;
UPDATE public."admin_recovery_tokens"
   SET "expires_at" = (doc->>'expires_at')::timestamptz
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_recovery_tokens"
   SET "expires_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'expires_at')::double precision * INTERVAL '1 second')
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."admin_recovery_tokens"
   SET "used" = (doc->>'used')::boolean
 WHERE "used" IS NULL
   AND doc->>'used' IN ('true','false');
UPDATE public."admin_sessions"
   SET "backfilled_at" = (doc->>'backfilled_at')::timestamptz
 WHERE "backfilled_at" IS NULL
   AND doc->>'backfilled_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_sessions"
   SET "backfilled_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'backfilled_at')::double precision * INTERVAL '1 second')
 WHERE "backfilled_at" IS NULL
   AND doc->>'backfilled_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."admin_sessions"
   SET "revoked_at" = (doc->>'revoked_at')::timestamptz
 WHERE "revoked_at" IS NULL
   AND doc->>'revoked_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_sessions"
   SET "revoked_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'revoked_at')::double precision * INTERVAL '1 second')
 WHERE "revoked_at" IS NULL
   AND doc->>'revoked_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."agent_kernel_bindings"
   SET "binding_id" = doc->>'binding_id'
 WHERE "binding_id" IS NULL
   AND doc->>'binding_id' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "current" = (doc->>'current')::boolean
 WHERE "current" IS NULL
   AND doc->>'current' IN ('true','false');
UPDATE public."agent_kernel_bindings"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."autonomy_matrix"
   SET "cell" = doc->>'cell'
 WHERE "cell" IS NULL
   AND doc->>'cell' IS NOT NULL;
UPDATE public."chat_messages"
   SET "message_id" = doc->>'message_id'
 WHERE "message_id" IS NULL
   AND doc->>'message_id' IS NOT NULL;
UPDATE public."chat_messages"
   SET "seq" = (doc->>'seq')::integer
 WHERE "seq" IS NULL
   AND doc->>'seq' ~ '^-?[0-9]{1,9}$';
UPDATE public."chat_sessions"
   SET "message_count" = (doc->>'message_count')::integer
 WHERE "message_count" IS NULL
   AND doc->>'message_count' ~ '^-?[0-9]{1,9}$';
UPDATE public."chat_sessions"
   SET "next_message_seq" = (doc->>'next_message_seq')::integer
 WHERE "next_message_seq" IS NULL
   AND doc->>'next_message_seq' ~ '^-?[0-9]{1,9}$';
UPDATE public."document_jobs"
   SET "attempts" = (doc->>'attempts')::integer
 WHERE "attempts" IS NULL
   AND doc->>'attempts' ~ '^-?[0-9]{1,9}$';
UPDATE public."document_jobs"
   SET "finished_at" = (doc->>'finishedAt')::timestamptz
 WHERE "finished_at" IS NULL
   AND doc->>'finishedAt' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."document_jobs"
   SET "finished_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'finishedAt')::double precision * INTERVAL '1 second')
 WHERE "finished_at" IS NULL
   AND doc->>'finishedAt' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."document_jobs"
   SET "progress" = (doc->>'progress')::integer
 WHERE "progress" IS NULL
   AND doc->>'progress' ~ '^-?[0-9]{1,9}$';
UPDATE public."document_jobs"
   SET "started_at" = (doc->>'startedAt')::timestamptz
 WHERE "started_at" IS NULL
   AND doc->>'startedAt' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."document_jobs"
   SET "started_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'startedAt')::double precision * INTERVAL '1 second')
 WHERE "started_at" IS NULL
   AND doc->>'startedAt' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."document_jobs"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."dsh_plugin_installations"
   SET "engine" = doc->>'engine'
 WHERE "engine" IS NULL
   AND doc->>'engine' IS NOT NULL;
UPDATE public."dsh_plugin_installations"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."employees"
   SET "creator_id" = doc->>'creator_id'
 WHERE "creator_id" IS NULL
   AND doc->>'creator_id' IS NOT NULL;
UPDATE public."employees"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."employees"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."end_user_org_relations"
   SET "is_primary" = (doc->>'is_primary')::boolean
 WHERE "is_primary" IS NULL
   AND doc->>'is_primary' IN ('true','false');
UPDATE public."enterprise_action_receipts"
   SET "action_id" = doc->>'action_id'
 WHERE "action_id" IS NULL
   AND doc->>'action_id' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "idempotency_key" = doc->>'idempotency_key'
 WHERE "idempotency_key" IS NULL
   AND doc->>'idempotency_key' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "grant_id" = doc->>'grant_id'
 WHERE "grant_id" IS NULL
   AND doc->>'grant_id' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "scope_key" = doc->>'scope_key'
 WHERE "scope_key" IS NULL
   AND doc->>'scope_key' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."enterprise_session_approval_grants"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "action_id" = doc->>'action_id'
 WHERE "action_id" IS NULL
   AND doc->>'action_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."enterprise_tool_approvals"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."enterprise_tool_audit"
   SET "occurred_at" = (doc->>'occurred_at')::timestamptz
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."enterprise_tool_audit"
   SET "occurred_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'occurred_at')::double precision * INTERVAL '1 second')
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."external_search_configs"
   SET "enabled" = (doc->>'enabled')::boolean
 WHERE "enabled" IS NULL
   AND doc->>'enabled' IN ('true','false');
UPDATE public."external_search_configs"
   SET "last_test_at" = (doc->>'last_test_at')::timestamptz
 WHERE "last_test_at" IS NULL
   AND doc->>'last_test_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."external_search_configs"
   SET "last_test_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'last_test_at')::double precision * INTERVAL '1 second')
 WHERE "last_test_at" IS NULL
   AND doc->>'last_test_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."external_tools"
   SET "scope" = doc->>'scope'
 WHERE "scope" IS NULL
   AND doc->>'scope' IS NOT NULL;
UPDATE public."external_tools"
   SET "type" = doc->>'type'
 WHERE "type" IS NULL
   AND doc->>'type' IS NOT NULL;
UPDATE public."gate_events"
   SET "occurred_at" = (doc->>'occurred_at')::timestamptz
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."gate_events"
   SET "occurred_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'occurred_at')::double precision * INTERVAL '1 second')
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."gatekeeper_rules"
   SET "kind" = doc->>'kind'
 WHERE "kind" IS NULL
   AND doc->>'kind' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "cursor" = (doc->>'cursor')::integer
 WHERE "cursor" IS NULL
   AND doc->>'cursor' ~ '^-?[0-9]{1,9}$';
UPDATE public."kernel_event_inbox"
   SET "event_id" = doc->>'event_id'
 WHERE "event_id" IS NULL
   AND doc->>'event_id' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "kernel_session_id" = doc->>'kernel_session_id'
 WHERE "kernel_session_id" IS NULL
   AND doc->>'kernel_session_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "event_id" = doc->>'event_id'
 WHERE "event_id" IS NULL
   AND doc->>'event_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "message_id" = doc->>'message_id'
 WHERE "message_id" IS NULL
   AND doc->>'message_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "ts" = (doc->>'ts')::bigint
 WHERE "ts" IS NULL
   AND doc->>'ts' ~ '^-?[0-9]{1,18}$';
UPDATE public."kernel_event_projections"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."knowledge_resources"
   SET "size" = (doc->>'size')::integer
 WHERE "size" IS NULL
   AND doc->>'size' ~ '^-?[0-9]{1,9}$';
UPDATE public."memories"
   SET "archived_at" = (doc->>'archived_at')::timestamptz
 WHERE "archived_at" IS NULL
   AND doc->>'archived_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."memories"
   SET "archived_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'archived_at')::double precision * INTERVAL '1 second')
 WHERE "archived_at" IS NULL
   AND doc->>'archived_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."memories"
   SET "last_accessed_at" = (doc->>'last_accessed_at')::timestamptz
 WHERE "last_accessed_at" IS NULL
   AND doc->>'last_accessed_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."memories"
   SET "last_accessed_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'last_accessed_at')::double precision * INTERVAL '1 second')
 WHERE "last_accessed_at" IS NULL
   AND doc->>'last_accessed_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."org_units"
   SET "code" = doc->>'code'
 WHERE "code" IS NULL
   AND doc->>'code' IS NOT NULL;
UPDATE public."organizations"
   SET "total_points" = (doc->>'total_points')::bigint
 WHERE "total_points" IS NULL
   AND doc->>'total_points' ~ '^-?[0-9]{1,18}$';
UPDATE public."portal_listings"
   SET "asset_key" = doc->>'asset_key'
 WHERE "asset_key" IS NULL
   AND doc->>'asset_key' IS NOT NULL;
UPDATE public."portal_listings"
   SET "asset_type" = doc->>'asset_type'
 WHERE "asset_type" IS NULL
   AND doc->>'asset_type' IS NOT NULL;
UPDATE public."position_role_migrations"
   SET "completed_at" = (doc->>'completed_at')::timestamptz
 WHERE "completed_at" IS NULL
   AND doc->>'completed_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."position_role_migrations"
   SET "completed_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'completed_at')::double precision * INTERVAL '1 second')
 WHERE "completed_at" IS NULL
   AND doc->>'completed_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."position_roles"
   SET "protected" = (doc->>'protected')::boolean
 WHERE "protected" IS NULL
   AND doc->>'protected' IN ('true','false');
UPDATE public."position_roles"
   SET "system_key" = doc->>'system_key'
 WHERE "system_key" IS NULL
   AND doc->>'system_key' IS NOT NULL;
UPDATE public."presence_heartbeats"
   SET "last_beat" = (doc->>'last_beat')::double precision
 WHERE "last_beat" IS NULL
   AND doc->>'last_beat' ~ '^-?[0-9]+(\.[0-9]+)?$';
UPDATE public."projects"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."projects"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."projects"
   SET "workspace_id" = doc->>'workspace_id'
 WHERE "workspace_id" IS NULL
   AND doc->>'workspace_id' IS NOT NULL;
UPDATE public."runtime_profile_audit"
   SET "occurred_at" = (doc->>'occurred_at')::timestamptz
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."runtime_profile_audit"
   SET "occurred_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'occurred_at')::double precision * INTERVAL '1 second')
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."runtime_profile_versions"
   SET "published_at" = (doc->>'published_at')::timestamptz
 WHERE "published_at" IS NULL
   AND doc->>'published_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."runtime_profile_versions"
   SET "published_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'published_at')::double precision * INTERVAL '1 second')
 WHERE "published_at" IS NULL
   AND doc->>'published_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_job_runs"
   SET "dispatch_lease_until" = (doc->>'dispatch_lease_until')::timestamptz
 WHERE "dispatch_lease_until" IS NULL
   AND doc->>'dispatch_lease_until' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_job_runs"
   SET "dispatch_lease_until" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'dispatch_lease_until')::double precision * INTERVAL '1 second')
 WHERE "dispatch_lease_until" IS NULL
   AND doc->>'dispatch_lease_until' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_job_runs"
   SET "owner_user_id" = doc->>'owner_user_id'
 WHERE "owner_user_id" IS NULL
   AND doc->>'owner_user_id' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "scheduled_for" = (doc->>'scheduled_for')::timestamptz
 WHERE "scheduled_for" IS NULL
   AND doc->>'scheduled_for' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_job_runs"
   SET "scheduled_for" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'scheduled_for')::double precision * INTERVAL '1 second')
 WHERE "scheduled_for" IS NULL
   AND doc->>'scheduled_for' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_jobs"
   SET "owner_user_id" = doc->>'owner_user_id'
 WHERE "owner_user_id" IS NULL
   AND doc->>'owner_user_id' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "run_at" = (doc->>'run_at')::timestamptz
 WHERE "run_at" IS NULL
   AND doc->>'run_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_jobs"
   SET "run_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'run_at')::double precision * INTERVAL '1 second')
 WHERE "run_at" IS NULL
   AND doc->>'run_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."skill_packages"
   SET "digest" = doc->>'digest'
 WHERE "digest" IS NULL
   AND doc->>'digest' IS NOT NULL;
UPDATE public."skill_packages"
   SET "owner_id" = doc->>'owner_id'
 WHERE "owner_id" IS NULL
   AND doc->>'owner_id' IS NOT NULL;
UPDATE public."skill_packages"
   SET "owner_scope" = doc->>'owner_scope'
 WHERE "owner_scope" IS NULL
   AND doc->>'owner_scope' IS NOT NULL;
UPDATE public."skill_quality_metrics"
   SET "successful_calls" = (doc->>'successful_calls')::integer
 WHERE "successful_calls" IS NULL
   AND doc->>'successful_calls' ~ '^-?[0-9]{1,9}$';
UPDATE public."skill_quality_metrics"
   SET "total_calls" = (doc->>'total_calls')::integer
 WHERE "total_calls" IS NULL
   AND doc->>'total_calls' ~ '^-?[0-9]{1,9}$';
UPDATE public."skills"
   SET "enabled" = (doc->>'enabled')::boolean
 WHERE "enabled" IS NULL
   AND doc->>'enabled' IN ('true','false');
UPDATE public."skills"
   SET "package_slug" = doc->>'package_slug'
 WHERE "package_slug" IS NULL
   AND doc->>'package_slug' IS NOT NULL;
UPDATE public."skills"
   SET "source_kind" = doc->>'source_kind'
 WHERE "source_kind" IS NULL
   AND doc->>'source_kind' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "module" = doc->>'module'
 WHERE "module" IS NULL
   AND doc->>'module' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "occurred_at" = (doc->>'occurred_at')::timestamptz
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."system_audit_logs"
   SET "occurred_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'occurred_at')::double precision * INTERVAL '1 second')
 WHERE "occurred_at" IS NULL
   AND doc->>'occurred_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."system_audit_logs"
   SET "result" = doc->>'result'
 WHERE "result" IS NULL
   AND doc->>'result' IS NOT NULL;
UPDATE public."system_bootstrap"
   SET "completed" = (doc->>'completed')::boolean
 WHERE "completed" IS NULL
   AND doc->>'completed' IN ('true','false');
UPDATE public."token_usage_logs"
   SET "request_id" = doc->>'request_id'
 WHERE "request_id" IS NULL
   AND doc->>'request_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "session_id" = doc->>'session_id'
 WHERE "session_id" IS NULL
   AND doc->>'session_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "trace_id" = doc->>'trace_id'
 WHERE "trace_id" IS NULL
   AND doc->>'trace_id' IS NOT NULL;
UPDATE public."trust_ratings"
   SET "asset_key" = doc->>'asset_key'
 WHERE "asset_key" IS NULL
   AND doc->>'asset_key' IS NOT NULL;
UPDATE public."trust_ratings"
   SET "asset_type" = doc->>'asset_type'
 WHERE "asset_type" IS NULL
   AND doc->>'asset_type' IS NOT NULL;
UPDATE public."trust_ratings"
   SET "level" = doc->>'level'
 WHERE "level" IS NULL
   AND doc->>'level' IS NOT NULL;
UPDATE public."trust_ratings"
   SET "score" = (doc->>'score')::double precision
 WHERE "score" IS NULL
   AND doc->>'score' ~ '^-?[0-9]+(\.[0-9]+)?$';
UPDATE public."user_quota_policies"
   SET "quota_tokens" = (doc->>'quota_tokens')::integer
 WHERE "quota_tokens" IS NULL
   AND doc->>'quota_tokens' ~ '^-?[0-9]{1,9}$';
UPDATE public."user_skills"
   SET "draft_updated_at" = (doc->>'draft_updated_at')::timestamptz
 WHERE "draft_updated_at" IS NULL
   AND doc->>'draft_updated_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."user_skills"
   SET "draft_updated_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'draft_updated_at')::double precision * INTERVAL '1 second')
 WHERE "draft_updated_at" IS NULL
   AND doc->>'draft_updated_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."user_skills"
   SET "package_slug" = doc->>'package_slug'
 WHERE "package_slug" IS NULL
   AND doc->>'package_slug' IS NOT NULL;
UPDATE public."user_skills"
   SET "source_kind" = doc->>'source_kind'
 WHERE "source_kind" IS NULL
   AND doc->>'source_kind' IS NOT NULL;
UPDATE public."user_skills"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."user_token_allocation_logs"
   SET "after_quota_tokens" = (doc->>'after_quota_tokens')::bigint
 WHERE "after_quota_tokens" IS NULL
   AND doc->>'after_quota_tokens' ~ '^-?[0-9]{1,18}$';
UPDATE public."user_token_allocation_logs"
   SET "delta_tokens" = (doc->>'delta_tokens')::bigint
 WHERE "delta_tokens" IS NULL
   AND doc->>'delta_tokens' ~ '^-?[0-9]{1,18}$';

