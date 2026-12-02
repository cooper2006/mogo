-- 027-R3 批次 F：加列（public schema）。可重跑：openGauss A 模式不支持 ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。
-- 生成器：build_batch_f.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_model_instances' AND column_name = 'max_context_tokens') THEN
    ALTER TABLE public."admin_model_instances" ADD COLUMN "max_context_tokens" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'a2a_exposed') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "a2a_exposed" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'display_name') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "display_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'endpoint') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "endpoint" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'kind') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "kind" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'method') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "method" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'name') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'state') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "state" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'status') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "status" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'capability_assets' AND column_name = 'version') THEN
    ALTER TABLE public."capability_assets" ADD COLUMN "version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'document_jobs' AND column_name = 'main_id') THEN
    ALTER TABLE public."document_jobs" ADD COLUMN "main_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_user_position_roles' AND column_name = 'is_primary') THEN
    ALTER TABLE public."end_user_position_roles" ADD COLUMN "is_primary" BOOLEAN;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_users' AND column_name = 'org_name') THEN
    ALTER TABLE public."end_users" ADD COLUMN "org_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_users' AND column_name = 'source') THEN
    ALTER TABLE public."end_users" ADD COLUMN "source" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'end_users' AND column_name = 'space_type') THEN
    ALTER TABLE public."end_users" ADD COLUMN "space_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'v') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "v" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'knowledge_directories' AND column_name = '_seed') THEN
    ALTER TABLE public."knowledge_directories" ADD COLUMN "_seed" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'summary_refresh_days') THEN
    ALTER TABLE public."memories" ADD COLUMN "summary_refresh_days" INTEGER;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'organizations' AND column_name = 'org_name') THEN
    ALTER TABLE public."organizations" ADD COLUMN "org_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'provider_id') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "provider_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'provider_name') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "provider_name" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'provider_type') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "provider_type" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'runtime_profile_versions' AND column_name = 'schema_version') THEN
    ALTER TABLE public."runtime_profile_versions" ADD COLUMN "schema_version" TEXT;
  END IF;
END $$;

-- 列数：23，表数：10
