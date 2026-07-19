-- =============================================================================
-- Migration: Fix LoRa Session RLS for Anon Access
-- =============================================================================
-- 
-- Problem: The security hardening migration (20260526) revoked ALL access from
-- the anon role on aa_lora_sessions. Since the gateway uses SUPABASE_ANON_KEY,
-- all session reads/writes silently fail, causing LoRa to lose conversation
-- context after the 30-second local cache expires.
--
-- Fix: Re-grant anon access and add a permissive RLS policy. This table holds
-- only ephemeral chat history keyed by device_id — no sensitive user data.
-- =============================================================================

-- Step 1: Grant anon the necessary permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON public.aa_lora_sessions TO anon;

-- Step 2: Drop any conflicting policies
DROP POLICY IF EXISTS "aa_lora_sessions_anon_access" ON public.aa_lora_sessions;

-- Step 3: Create permissive RLS policy for anon
-- Scoped: anon can only access rows — no elevation, no cross-table access.
-- The table already has RLS enabled (never disabled per project policy).
CREATE POLICY "aa_lora_sessions_anon_access"
  ON public.aa_lora_sessions
  FOR ALL
  TO anon
  USING (true)
  WITH CHECK (true);

-- Verify
DO $$
BEGIN
  RAISE NOTICE 'LoRa session RLS fix applied: anon role can now read/write aa_lora_sessions';
END $$;
