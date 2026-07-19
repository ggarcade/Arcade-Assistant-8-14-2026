-- Security Remediation: Fix permissive RLS policies
-- Addresses findings from Grok Security Audit (2026-05-26)
-- 
-- CRITICAL: escalations + tournaments had USING(true) + GRANT ALL TO anon
-- MEDIUM: aa_lora_sessions had GRANT ALL TO anon
-- MEDIUM: align_runtime_names had UPDATE TO anon USING(true) WITH CHECK(true)
--
-- Policy: All tables require authenticated role. Row-level access scoped by device_id
-- where applicable. Anon role revoked from all sensitive tables.

-- ============================================================
-- 1. ESCALATIONS — Fix wide-open RLS
-- ============================================================

-- Drop all existing permissive policies
DROP POLICY IF EXISTS "escalations_select" ON public.escalations;
DROP POLICY IF EXISTS "escalations_insert" ON public.escalations;
DROP POLICY IF EXISTS "escalations_update" ON public.escalations;
DROP POLICY IF EXISTS "Allow select on escalations" ON public.escalations;
DROP POLICY IF EXISTS "Allow insert on escalations" ON public.escalations;
DROP POLICY IF EXISTS "Allow update on escalations" ON public.escalations;

-- Revoke anon access
REVOKE ALL ON public.escalations FROM anon;

-- Grant only to authenticated
GRANT SELECT, INSERT, UPDATE ON public.escalations TO authenticated;

-- Recreate with proper predicates
-- Authenticated users can read all escalations (fleet visibility)
CREATE POLICY "escalations_select_authenticated"
  ON public.escalations
  FOR SELECT
  TO authenticated
  USING (true);

-- Authenticated users can only insert escalations for their own device
CREATE POLICY "escalations_insert_own_device"
  ON public.escalations
  FOR INSERT
  TO authenticated
  WITH CHECK (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

-- Authenticated users can only update their own escalations
CREATE POLICY "escalations_update_own_device"
  ON public.escalations
  FOR UPDATE
  TO authenticated
  USING (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

-- Service role bypass (for backend operations)
CREATE POLICY "escalations_service_role_all"
  ON public.escalations
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);


-- ============================================================
-- 2. TOURNAMENTS — Fix wide-open RLS
-- ============================================================

DROP POLICY IF EXISTS "tournaments_select" ON public.tournaments;
DROP POLICY IF EXISTS "tournaments_insert" ON public.tournaments;
DROP POLICY IF EXISTS "tournaments_update" ON public.tournaments;
DROP POLICY IF EXISTS "Allow select on tournaments" ON public.tournaments;
DROP POLICY IF EXISTS "Allow insert on tournaments" ON public.tournaments;
DROP POLICY IF EXISTS "Allow update on tournaments" ON public.tournaments;

REVOKE ALL ON public.tournaments FROM anon;
GRANT SELECT, INSERT, UPDATE ON public.tournaments TO authenticated;

-- Authenticated users can read all tournaments
CREATE POLICY "tournaments_select_authenticated"
  ON public.tournaments
  FOR SELECT
  TO authenticated
  USING (true);

-- Authenticated users can only create tournaments for their own device
CREATE POLICY "tournaments_insert_own_device"
  ON public.tournaments
  FOR INSERT
  TO authenticated
  WITH CHECK (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

-- Authenticated users can only update their own tournaments
CREATE POLICY "tournaments_update_own_device"
  ON public.tournaments
  FOR UPDATE
  TO authenticated
  USING (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

CREATE POLICY "tournaments_service_role_all"
  ON public.tournaments
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);


-- ============================================================
-- 3. AA_LORA_SESSIONS — Fix anon access
-- ============================================================

DROP POLICY IF EXISTS "aa_lora_sessions_all" ON public.aa_lora_sessions;
DROP POLICY IF EXISTS "Allow all on aa_lora_sessions" ON public.aa_lora_sessions;

REVOKE ALL ON public.aa_lora_sessions FROM anon;
GRANT SELECT, INSERT, UPDATE ON public.aa_lora_sessions TO authenticated;

CREATE POLICY "lora_sessions_select_authenticated"
  ON public.aa_lora_sessions
  FOR SELECT
  TO authenticated
  USING (true);

CREATE POLICY "lora_sessions_insert_own_device"
  ON public.aa_lora_sessions
  FOR INSERT
  TO authenticated
  WITH CHECK (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

CREATE POLICY "lora_sessions_update_own_device"
  ON public.aa_lora_sessions
  FOR UPDATE
  TO authenticated
  USING (
    device_id = coalesce(
      current_setting('request.jwt.claims', true)::json->>'device_id',
      current_setting('request.jwt.claims', true)::json->>'sub'
    )
  );

CREATE POLICY "lora_sessions_service_role_all"
  ON public.aa_lora_sessions
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);


-- ============================================================
-- 4. CABINET_CONFIG — Revoke anon, keep device_id scoping
-- ============================================================

-- cabinet_config already has good device_id JWT policies, but still has GRANT ALL TO anon
REVOKE ALL ON public.cabinet_config FROM anon;
GRANT SELECT, INSERT, UPDATE ON public.cabinet_config TO authenticated;

-- Service role bypass stays for backend operations
CREATE POLICY IF NOT EXISTS "cabinet_config_service_role_all"
  ON public.cabinet_config
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);
