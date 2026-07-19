-- ============================================================
-- Field Sales: Prospects CRM
-- Supabase Ref: zlkhsxacfyxsctqpvbsh (Arcade Assistant Backend)
-- Created: 2026-06-30
-- ============================================================
CREATE TABLE IF NOT EXISTS public.prospects (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  email text NOT NULL,
  phone text,
  notes text,
  cabinet_interest text,
  budget_range text,
  source text DEFAULT 'field_demo' CHECK (source IN ('field_demo', 'website', 'referral', 'other')),
  status text DEFAULT 'new' CHECK (status IN ('new', 'contacted', 'interested', 'closed_won', 'closed_lost')),
  met_at timestamptz DEFAULT now(),
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.prospect_emails (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  prospect_id uuid REFERENCES public.prospects(id) ON DELETE CASCADE,
  email_type text NOT NULL,
  subject text,
  message_id text,
  sent_at timestamptz DEFAULT now(),
  status text DEFAULT 'sent' CHECK (status IN ('sent', 'failed')),
  error text
);
ALTER TABLE public.prospects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.prospect_emails ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Service role full access to prospects"
  ON public.prospects FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service role full access to prospect_emails"
  ON public.prospect_emails FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER prospects_updated_at
  BEFORE UPDATE ON public.prospects
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();