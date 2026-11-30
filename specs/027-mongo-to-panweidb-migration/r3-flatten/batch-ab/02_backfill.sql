-- 027-R3 批次 A/B：doc → 列回填。可重跑：只填 NULL 列，且带形态正则，非法/历史异形值跳过而不是让整条语句失败。
-- 生成器：gen_batch_ab.py（勿手改）

UPDATE public."admin_refresh_tokens"
   SET "token_id" = doc->>'token_id'
 WHERE "token_id" IS NULL
   AND doc->>'token_id' IS NOT NULL;
UPDATE public."admin_refresh_tokens"
   SET "family_id" = doc->>'family_id'
 WHERE "family_id" IS NULL
   AND doc->>'family_id' IS NOT NULL;
UPDATE public."admin_refresh_tokens"
   SET "username" = doc->>'username'
 WHERE "username" IS NULL
   AND doc->>'username' IS NOT NULL;
UPDATE public."admin_refresh_tokens"
   SET "is_current" = (doc->>'is_current')::boolean
 WHERE "is_current" IS NULL
   AND doc->>'is_current' IN ('true','false');
UPDATE public."memories"
   SET "memory_id" = doc->>'memory_id'
 WHERE "memory_id" IS NULL
   AND doc->>'memory_id' IS NOT NULL;
UPDATE public."memories"
   SET "owner_id" = doc->>'owner_id'
 WHERE "owner_id" IS NULL
   AND doc->>'owner_id' IS NOT NULL;
UPDATE public."memories"
   SET "scope" = doc->>'scope'
 WHERE "scope" IS NULL
   AND doc->>'scope' IS NOT NULL;
UPDATE public."memories"
   SET "source_type" = doc->>'source_type'
 WHERE "source_type" IS NULL
   AND doc->>'source_type' IS NOT NULL;
UPDATE public."memories"
   SET "archived" = (doc->>'archived')::boolean
 WHERE "archived" IS NULL
   AND doc->>'archived' IN ('true','false');
UPDATE public."memories"
   SET "tierable" = (doc->>'tierable')::boolean
 WHERE "tierable" IS NULL
   AND doc->>'tierable' IN ('true','false');
UPDATE public."position_role_audit_logs"
   SET "action" = doc->>'action'
 WHERE "action" IS NULL
   AND doc->>'action' IS NOT NULL;
UPDATE public."position_role_audit_logs"
   SET "actor" = doc->>'actor'
 WHERE "actor" IS NULL
   AND doc->>'actor' IS NOT NULL;
UPDATE public."position_role_audit_logs"
   SET "target_type" = doc->>'target_type'
 WHERE "target_type" IS NULL
   AND doc->>'target_type' IS NOT NULL;
UPDATE public."position_role_audit_logs"
   SET "target_id" = doc->>'target_id'
 WHERE "target_id" IS NULL
   AND doc->>'target_id' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "action" = doc->>'action'
 WHERE "action" IS NULL
   AND doc->>'action' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "actor" = doc->>'actor'
 WHERE "actor" IS NULL
   AND doc->>'actor' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "route" = doc->>'route'
 WHERE "route" IS NULL
   AND doc->>'route' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "target" = doc->>'target'
 WHERE "target" IS NULL
   AND doc->>'target' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "module_label" = doc->>'module_label'
 WHERE "module_label" IS NULL
   AND doc->>'module_label' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "client_ip" = doc->>'client_ip'
 WHERE "client_ip" IS NULL
   AND doc->>'client_ip' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "method" = doc->>'method'
 WHERE "method" IS NULL
   AND doc->>'method' IS NOT NULL;
UPDATE public."system_audit_logs"
   SET "status_code" = (doc->>'status_code')::integer
 WHERE "status_code" IS NULL
   AND doc->>'status_code' ~ '^-?[0-9]{1,9}$';
UPDATE public."system_audit_logs"
   SET "duration_ms" = (doc->>'duration_ms')::integer
 WHERE "duration_ms" IS NULL
   AND doc->>'duration_ms' ~ '^-?[0-9]{1,9}$';
UPDATE public."enterprise_tool_audit"
   SET "event" = doc->>'event'
 WHERE "event" IS NULL
   AND doc->>'event' IS NOT NULL;
UPDATE public."enterprise_tool_audit"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."enterprise_tool_audit"
   SET "action_id" = doc->>'action_id'
 WHERE "action_id" IS NULL
   AND doc->>'action_id' IS NOT NULL;
UPDATE public."gate_events"
   SET "decision" = doc->>'decision'
 WHERE "decision" IS NULL
   AND doc->>'decision' IS NOT NULL;
UPDATE public."gate_events"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."gate_events"
   SET "tool" = doc->>'tool'
 WHERE "tool" IS NULL
   AND doc->>'tool' IS NOT NULL;
UPDATE public."gate_events"
   SET "layer" = doc->>'layer'
 WHERE "layer" IS NULL
   AND doc->>'layer' IS NOT NULL;
UPDATE public."gate_events"
   SET "event_id" = doc->>'event_id'
 WHERE "event_id" IS NULL
   AND doc->>'event_id' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "runtime_id" = doc->>'runtime_id'
 WHERE "runtime_id" IS NULL
   AND doc->>'runtime_id' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "received_at" = (doc->>'received_at')::timestamptz
 WHERE "received_at" IS NULL
   AND doc->>'received_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."kernel_event_inbox"
   SET "received_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'received_at')::double precision * INTERVAL '1 second')
 WHERE "received_at" IS NULL
   AND doc->>'received_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."kernel_event_projections"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "kernel_session_id" = doc->>'kernel_session_id'
 WHERE "kernel_session_id" IS NULL
   AND doc->>'kernel_session_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "stream_seq" = (doc->>'stream_seq')::bigint
 WHERE "stream_seq" IS NULL
   AND doc->>'stream_seq' ~ '^-?[0-9]{1,18}$';
UPDATE public."kernel_event_projections"
   SET "stream_seq_end" = (doc->>'stream_seq_end')::bigint
 WHERE "stream_seq_end" IS NULL
   AND doc->>'stream_seq_end' ~ '^-?[0-9]{1,18}$';
UPDATE public."kernel_event_projections"
   SET "type" = doc->>'type'
 WHERE "type" IS NULL
   AND doc->>'type' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "item_kind" = doc->>'item_kind'
 WHERE "item_kind" IS NULL
   AND doc->>'item_kind' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "revision" = (doc->>'revision')::bigint
 WHERE "revision" IS NULL
   AND doc->>'revision' ~ '^-?[0-9]{1,18}$';
UPDATE public."enterprise_action_receipts"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "conversation_id" = doc->>'conversation_id'
 WHERE "conversation_id" IS NULL
   AND doc->>'conversation_id' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "tool_name" = doc->>'tool_name'
 WHERE "tool_name" IS NULL
   AND doc->>'tool_name' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "kernel_session_id" = doc->>'kernel_session_id'
 WHERE "kernel_session_id" IS NULL
   AND doc->>'kernel_session_id' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "schema_version" = doc->>'schema_version'
 WHERE "schema_version" IS NULL
   AND doc->>'schema_version' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "model_name" = doc->>'model_name'
 WHERE "model_name" IS NULL
   AND doc->>'model_name' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "start_time" = (doc->>'start_time')::bigint
 WHERE "start_time" IS NULL
   AND doc->>'start_time' ~ '^-?[0-9]{1,18}$';
UPDATE public."token_usage_logs"
   SET "end_time" = (doc->>'end_time')::bigint
 WHERE "end_time" IS NULL
   AND doc->>'end_time' ~ '^-?[0-9]{1,18}$';
UPDATE public."token_usage_logs"
   SET "total_tokens" = (doc->>'total_tokens')::bigint
 WHERE "total_tokens" IS NULL
   AND doc->>'total_tokens' ~ '^-?[0-9]{1,18}$';
UPDATE public."token_usage_logs"
   SET "prompt_tokens" = (doc->>'prompt_tokens')::bigint
 WHERE "prompt_tokens" IS NULL
   AND doc->>'prompt_tokens' ~ '^-?[0-9]{1,18}$';
UPDATE public."token_usage_logs"
   SET "completion_tokens" = (doc->>'completion_tokens')::bigint
 WHERE "completion_tokens" IS NULL
   AND doc->>'completion_tokens' ~ '^-?[0-9]{1,18}$';
UPDATE public."token_usage_logs"
   SET "cost_estimate_usd" = (doc->>'cost_estimate_usd')::double precision
 WHERE "cost_estimate_usd" IS NULL
   AND doc->>'cost_estimate_usd' ~ '^-?[0-9]+(\.[0-9]+)?$';
UPDATE public."admin_login_challenges"
   SET "challenge_token" = doc->>'challenge_token'
 WHERE "challenge_token" IS NULL
   AND doc->>'challenge_token' IS NOT NULL;
UPDATE public."admin_login_challenges"
   SET "username" = doc->>'username'
 WHERE "username" IS NULL
   AND doc->>'username' IS NOT NULL;
UPDATE public."admin_login_challenges"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."admin_login_challenges"
   SET "expires_at" = (doc->>'expires_at')::timestamptz
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_login_challenges"
   SET "expires_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'expires_at')::double precision * INTERVAL '1 second')
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."end_user_sessions"
   SET "token_id" = doc->>'token_id'
 WHERE "token_id" IS NULL
   AND doc->>'token_id' IS NOT NULL;
UPDATE public."end_user_sessions"
   SET "user_id" = doc->>'user_id'
 WHERE "user_id" IS NULL
   AND doc->>'user_id' IS NOT NULL;
UPDATE public."end_user_sessions"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."end_user_sessions"
   SET "last_seen_at" = (doc->>'last_seen_at')::timestamptz
 WHERE "last_seen_at" IS NULL
   AND doc->>'last_seen_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."end_user_sessions"
   SET "last_seen_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'last_seen_at')::double precision * INTERVAL '1 second')
 WHERE "last_seen_at" IS NULL
   AND doc->>'last_seen_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."admin_sessions"
   SET "session_id" = doc->>'session_id'
 WHERE "session_id" IS NULL
   AND doc->>'session_id' IS NOT NULL;
UPDATE public."admin_sessions"
   SET "username" = doc->>'username'
 WHERE "username" IS NULL
   AND doc->>'username' IS NOT NULL;
UPDATE public."admin_sessions"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."admin_sessions"
   SET "expires_at" = (doc->>'expires_at')::timestamptz
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_sessions"
   SET "expires_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'expires_at')::double precision * INTERVAL '1 second')
 WHERE "expires_at" IS NULL
   AND doc->>'expires_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_jobs"
   SET "next_run_at" = (doc->>'next_run_at')::timestamptz
 WHERE "next_run_at" IS NULL
   AND doc->>'next_run_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_jobs"
   SET "next_run_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'next_run_at')::double precision * INTERVAL '1 second')
 WHERE "next_run_at" IS NULL
   AND doc->>'next_run_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_jobs"
   SET "lease_until" = (doc->>'lease_until')::timestamptz
 WHERE "lease_until" IS NULL
   AND doc->>'lease_until' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_jobs"
   SET "lease_until" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'lease_until')::double precision * INTERVAL '1 second')
 WHERE "lease_until" IS NULL
   AND doc->>'lease_until' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_jobs"
   SET "lease_owner" = doc->>'lease_owner'
 WHERE "lease_owner" IS NULL
   AND doc->>'lease_owner' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "schedule_kind" = doc->>'schedule_kind'
 WHERE "schedule_kind" IS NULL
   AND doc->>'schedule_kind' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "last_run_status" = doc->>'last_run_status'
 WHERE "last_run_status" IS NULL
   AND doc->>'last_run_status' IS NOT NULL;
UPDATE public."scheduled_jobs"
   SET "timezone" = doc->>'timezone'
 WHERE "timezone" IS NULL
   AND doc->>'timezone' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "started_at" = (doc->>'started_at')::timestamptz
 WHERE "started_at" IS NULL
   AND doc->>'started_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_job_runs"
   SET "started_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'started_at')::double precision * INTERVAL '1 second')
 WHERE "started_at" IS NULL
   AND doc->>'started_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_job_runs"
   SET "finished_at" = (doc->>'finished_at')::timestamptz
 WHERE "finished_at" IS NULL
   AND doc->>'finished_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."scheduled_job_runs"
   SET "finished_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'finished_at')::double precision * INTERVAL '1 second')
 WHERE "finished_at" IS NULL
   AND doc->>'finished_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."scheduled_job_runs"
   SET "run_id" = doc->>'run_id'
 WHERE "run_id" IS NULL
   AND doc->>'run_id' IS NOT NULL;
UPDATE public."scheduled_job_runs"
   SET "job_id" = doc->>'job_id'
 WHERE "job_id" IS NULL
   AND doc->>'job_id' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "active" = (doc->>'active')::boolean
 WHERE "active" IS NULL
   AND doc->>'active' IN ('true','false');
UPDATE public."runtime_profile_versions"
   SET "model_instance_id" = doc->>'model_instance_id'
 WHERE "model_instance_id" IS NULL
   AND doc->>'model_instance_id' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "context_window" = (doc->>'context_window')::integer
 WHERE "context_window" IS NULL
   AND doc->>'context_window' ~ '^-?[0-9]{1,9}$';
UPDATE public."runtime_profile_versions"
   SET "max_output_tokens" = (doc->>'max_output_tokens')::integer
 WHERE "max_output_tokens" IS NULL
   AND doc->>'max_output_tokens' ~ '^-?[0-9]{1,9}$';
UPDATE public."agent_kernel_bindings"
   SET "execution_mode" = doc->>'execution_mode'
 WHERE "execution_mode" IS NULL
   AND doc->>'execution_mode' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "execution_location" = doc->>'execution_location'
 WHERE "execution_location" IS NULL
   AND doc->>'execution_location' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "runtime_id" = doc->>'runtime_id'
 WHERE "runtime_id" IS NULL
   AND doc->>'runtime_id' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "kernel_version" = doc->>'kernel_version'
 WHERE "kernel_version" IS NULL
   AND doc->>'kernel_version' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "event_cursor" = (doc->>'event_cursor')::bigint
 WHERE "event_cursor" IS NULL
   AND doc->>'event_cursor' ~ '^-?[0-9]{1,18}$';
UPDATE public."agent_kernel_bindings"
   SET "isolation_key" = doc->>'isolation_key'
 WHERE "isolation_key" IS NULL
   AND doc->>'isolation_key' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "detached_head" = (doc->>'detached_head')::boolean
 WHERE "detached_head" IS NULL
   AND doc->>'detached_head' IN ('true','false');
UPDATE public."agent_kernel_bindings"
   SET "worktree" = (doc->>'worktree')::boolean
 WHERE "worktree" IS NULL
   AND doc->>'worktree' IN ('true','false');
UPDATE public."runtime_profile_audit"
   SET "action" = doc->>'action'
 WHERE "action" IS NULL
   AND doc->>'action' IS NOT NULL;
UPDATE public."runtime_profile_audit"
   SET "actor_id" = doc->>'actor_id'
 WHERE "actor_id" IS NULL
   AND doc->>'actor_id' IS NOT NULL;
UPDATE public."runtime_profile_audit"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."autonomy_matrix"
   SET "decision" = doc->>'decision'
 WHERE "decision" IS NULL
   AND doc->>'decision' IS NOT NULL;
UPDATE public."autonomy_matrix"
   SET "level" = doc->>'level'
 WHERE "level" IS NULL
   AND doc->>'level' IS NOT NULL;
UPDATE public."autonomy_matrix"
   SET "risk" = doc->>'risk'
 WHERE "risk" IS NULL
   AND doc->>'risk' IS NOT NULL;

