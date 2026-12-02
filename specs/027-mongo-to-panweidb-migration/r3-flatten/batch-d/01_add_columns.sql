-- 027-R3 批次 D：加列（public schema）。可重跑：openGauss A 模式不支持 ADD COLUMN IF NOT EXISTS，统一用 DO 块查 information_schema。
-- 生成器：build_batch_d.py（勿手改）

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'ip') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "ip" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'last_activity_at') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "last_activity_at" TIMESTAMPTZ;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'admin_sessions' AND column_name = 'user_agent') THEN
    ALTER TABLE public."admin_sessions" ADD COLUMN "user_agent" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'model_instance_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "model_instance_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'preset_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "preset_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'profile_version') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'agent_kernel_bindings' AND column_name = 'replaces_binding_id') THEN
    ALTER TABLE public."agent_kernel_bindings" ADD COLUMN "replaces_binding_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'enterprise_action_receipts' AND column_name = 'profile_version') THEN
    ALTER TABLE public."enterprise_action_receipts" ADD COLUMN "profile_version" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'reason') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "reason" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'gate_events' AND column_name = 'risk_level') THEN
    ALTER TABLE public."gate_events" ADD COLUMN "risk_level" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_inbox' AND column_name = 'message_id') THEN
    ALTER TABLE public."kernel_event_inbox" ADD COLUMN "message_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'kernel_event_projections' AND column_name = 'item_id') THEN
    ALTER TABLE public."kernel_event_projections" ADD COLUMN "item_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'l0_summary') THEN
    ALTER TABLE public."memories" ADD COLUMN "l0_summary" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'memories' AND column_name = 'source_session_id') THEN
    ALTER TABLE public."memories" ADD COLUMN "source_session_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'intent') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "intent" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'model_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "model_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'project_id') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "project_id" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'request_title_en') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "request_title_en" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'request_title_zh') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "request_title_zh" TEXT;
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'token_usage_logs' AND column_name = 'stage') THEN
    ALTER TABLE public."token_usage_logs" ADD COLUMN "stage" TEXT;
  END IF;
END $$;

-- 列数：20，表数：8
