// Arcade Assistant - Device Registration Edge Function
// LEGACY FUNCTION - DISABLED
// This function uses the old Fleet Manager schema (devices/telemetry tables).
// Canonical replacement: Use cabinet / cabinet_telemetry tables via Python backend.
// See: backend/services/cabinet_registration.py
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { corsHeaders } from "../_shared/auth.ts";

Deno.serve(async (req: Request) => {
  // Handle CORS preflight
  if (req.method === 'OPTIONS') {
    return new Response('ok', { headers: corsHeaders });
  }

  // LEGACY FUNCTION DISABLED - Use canonical tables via Python backend
  return new Response(
    JSON.stringify({
      error: "LEGACY FUNCTION DISABLED: register_device uses deprecated schema. Use cabinet table via Python backend.",
      canonical_tables: {
        devices: "cabinet",
        telemetry: "cabinet_telemetry"
      }
    }),
    {
      status: 410, // Gone
      headers: { ...corsHeaders, 'Content-Type': 'application/json' }
    }
  );
});
