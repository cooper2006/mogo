-- 027-R3 批次 D：doc → 列回填。可重跑：只填 NULL 列且带形态正则，非法/历史异形值跳过而不是让整条语句失败。
-- 生成器：build_batch_d.py（勿手改）

UPDATE public."admin_sessions"
   SET "ip" = doc->>'ip'
 WHERE "ip" IS NULL
   AND doc->>'ip' IS NOT NULL;
UPDATE public."admin_sessions"
   SET "last_activity_at" = (doc->>'last_activity_at')::timestamptz
 WHERE "last_activity_at" IS NULL
   AND doc->>'last_activity_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}';
UPDATE public."admin_sessions"
   SET "last_activity_at" = TIMESTAMPTZ '1970-01-01 00:00:00+00' + ((doc->>'last_activity_at')::double precision * INTERVAL '1 second')
 WHERE "last_activity_at" IS NULL
   AND doc->>'last_activity_at' ~ '^[0-9]{10}(\.[0-9]+)?$';
UPDATE public."admin_sessions"
   SET "user_agent" = doc->>'user_agent'
 WHERE "user_agent" IS NULL
   AND doc->>'user_agent' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "model_instance_id" = doc->>'model_instance_id'
 WHERE "model_instance_id" IS NULL
   AND doc->>'model_instance_id' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "preset_id" = doc->>'preset_id'
 WHERE "preset_id" IS NULL
   AND doc->>'preset_id' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."agent_kernel_bindings"
   SET "replaces_binding_id" = doc->>'replaces_binding_id'
 WHERE "replaces_binding_id" IS NULL
   AND doc->>'replaces_binding_id' IS NOT NULL;
UPDATE public."enterprise_action_receipts"
   SET "profile_version" = doc->>'profile_version'
 WHERE "profile_version" IS NULL
   AND doc->>'profile_version' IS NOT NULL;
UPDATE public."gate_events"
   SET "reason" = doc->>'reason'
 WHERE "reason" IS NULL
   AND doc->>'reason' IS NOT NULL;
UPDATE public."gate_events"
   SET "risk_level" = doc->>'risk_level'
 WHERE "risk_level" IS NULL
   AND doc->>'risk_level' IS NOT NULL;
UPDATE public."kernel_event_inbox"
   SET "message_id" = doc->>'message_id'
 WHERE "message_id" IS NULL
   AND doc->>'message_id' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "item_id" = doc->>'item_id'
 WHERE "item_id" IS NULL
   AND doc->>'item_id' IS NOT NULL;
UPDATE public."memories"
   SET "l0_summary" = doc->>'l0_summary'
 WHERE "l0_summary" IS NULL
   AND doc->>'l0_summary' IS NOT NULL;
UPDATE public."memories"
   SET "source_session_id" = doc->>'source_session_id'
 WHERE "source_session_id" IS NULL
   AND doc->>'source_session_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "intent" = doc->>'intent'
 WHERE "intent" IS NULL
   AND doc->>'intent' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "model_id" = doc->>'model_id'
 WHERE "model_id" IS NULL
   AND doc->>'model_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "project_id" = doc->>'project_id'
 WHERE "project_id" IS NULL
   AND doc->>'project_id' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "request_title_en" = doc->>'request_title_en'
 WHERE "request_title_en" IS NULL
   AND doc->>'request_title_en' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "request_title_zh" = doc->>'request_title_zh'
 WHERE "request_title_zh" IS NULL
   AND doc->>'request_title_zh' IS NOT NULL;
UPDATE public."token_usage_logs"
   SET "stage" = doc->>'stage'
 WHERE "stage" IS NULL
   AND doc->>'stage' IS NOT NULL;

