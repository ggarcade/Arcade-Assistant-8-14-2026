-- Migration: Repair Gemini panel_config model values
-- Date: 2026-05-31
-- Purpose: Replace retired or unavailable Gemini models with gemini-2.5-pro.

DO $$
BEGIN
  IF to_regclass('public.panel_config') IS NULL THEN
    RAISE NOTICE 'panel_config table does not exist; skipping Gemini model repair';
    RETURN;
  END IF;

  UPDATE public.panel_config
  SET model = 'gemini-2.5-pro'
  WHERE provider = 'gemini'
    AND model IS DISTINCT FROM 'gemini-2.5-pro';

  UPDATE public.panel_config
  SET fallback_model = 'gemini-2.5-pro'
  WHERE fallback_provider = 'gemini'
    AND fallback_model IS DISTINCT FROM 'gemini-2.5-pro';

  INSERT INTO public.panel_config (panel, provider, model, enabled)
  SELECT 'dewey', 'gemini', 'gemini-2.5-pro', true
  WHERE NOT EXISTS (
    SELECT 1
    FROM public.panel_config
    WHERE panel = 'dewey'
      AND cabinet_id IS NULL
  );
END $$;
