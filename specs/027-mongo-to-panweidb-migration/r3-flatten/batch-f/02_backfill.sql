-- 027-R3 批次 F：doc → 列回填。可重跑：只填 NULL 列且带形态正则，非法/历史异形值跳过而不是让整条语句失败。
-- 生成器：build_batch_f.py（勿手改）

UPDATE public."admin_model_instances"
   SET "max_context_tokens" = (doc->>'max_context_tokens')::integer
 WHERE "max_context_tokens" IS NULL
   AND doc->>'max_context_tokens' ~ '^-?[0-9]{1,9}$';
UPDATE public."capability_assets"
   SET "a2a_exposed" = (doc->>'a2a_exposed')::boolean
 WHERE "a2a_exposed" IS NULL
   AND doc->>'a2a_exposed' IN ('true','false');
UPDATE public."capability_assets"
   SET "display_name" = doc->>'display_name'
 WHERE "display_name" IS NULL
   AND doc->>'display_name' IS NOT NULL;
UPDATE public."capability_assets"
   SET "endpoint" = doc->>'endpoint'
 WHERE "endpoint" IS NULL
   AND doc->>'endpoint' IS NOT NULL;
UPDATE public."capability_assets"
   SET "kind" = doc->>'kind'
 WHERE "kind" IS NULL
   AND doc->>'kind' IS NOT NULL;
UPDATE public."capability_assets"
   SET "method" = doc->>'method'
 WHERE "method" IS NULL
   AND doc->>'method' IS NOT NULL;
UPDATE public."capability_assets"
   SET "name" = doc->>'name'
 WHERE "name" IS NULL
   AND doc->>'name' IS NOT NULL;
UPDATE public."capability_assets"
   SET "state" = doc->>'state'
 WHERE "state" IS NULL
   AND doc->>'state' IS NOT NULL;
UPDATE public."capability_assets"
   SET "status" = doc->>'status'
 WHERE "status" IS NULL
   AND doc->>'status' IS NOT NULL;
UPDATE public."capability_assets"
   SET "version" = doc->>'version'
 WHERE "version" IS NULL
   AND doc->>'version' IS NOT NULL;
UPDATE public."document_jobs"
   SET "main_id" = doc->>'mainId'
 WHERE "main_id" IS NULL
   AND doc->>'mainId' IS NOT NULL;
UPDATE public."end_user_position_roles"
   SET "is_primary" = (doc->>'is_primary')::boolean
 WHERE "is_primary" IS NULL
   AND doc->>'is_primary' IN ('true','false');
UPDATE public."end_users"
   SET "org_name" = doc->>'org_name'
 WHERE "org_name" IS NULL
   AND doc->>'org_name' IS NOT NULL;
UPDATE public."end_users"
   SET "source" = doc->>'source'
 WHERE "source" IS NULL
   AND doc->>'source' IS NOT NULL;
UPDATE public."end_users"
   SET "space_type" = doc->>'space_type'
 WHERE "space_type" IS NULL
   AND doc->>'space_type' IS NOT NULL;
UPDATE public."kernel_event_projections"
   SET "v" = (doc->>'v')::integer
 WHERE "v" IS NULL
   AND doc->>'v' ~ '^-?[0-9]{1,9}$';
UPDATE public."knowledge_directories"
   SET "_seed" = doc->>'_seed'
 WHERE "_seed" IS NULL
   AND doc->>'_seed' IS NOT NULL;
UPDATE public."memories"
   SET "summary_refresh_days" = (doc->>'summary_refresh_days')::integer
 WHERE "summary_refresh_days" IS NULL
   AND doc->>'summary_refresh_days' ~ '^-?[0-9]{1,9}$';
UPDATE public."organizations"
   SET "org_name" = doc->>'org_name'
 WHERE "org_name" IS NULL
   AND doc->>'org_name' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "provider_id" = doc->>'provider_id'
 WHERE "provider_id" IS NULL
   AND doc->>'provider_id' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "provider_name" = doc->>'provider_name'
 WHERE "provider_name" IS NULL
   AND doc->>'provider_name' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "provider_type" = doc->>'provider_type'
 WHERE "provider_type" IS NULL
   AND doc->>'provider_type' IS NOT NULL;
UPDATE public."runtime_profile_versions"
   SET "schema_version" = doc->>'schema_version'
 WHERE "schema_version" IS NULL
   AND doc->>'schema_version' IS NOT NULL;

