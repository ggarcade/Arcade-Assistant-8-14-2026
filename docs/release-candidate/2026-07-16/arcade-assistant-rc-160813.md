# Arcade Assistant Release Candidate Checklist - 2026-07-16 16:08:13

**Verdict:** NEEDS ATTENTION
**Branch:** `v2-clean`
**Commit:** `266a7974`
**Report:** `docs/release-candidate/2026-07-16/arcade-assistant-rc-160813.md`
**Latest Appliance Preflight:** `docs/preflight/2026-07-16/appliance-preflight-160626.md`
**Preflight Verdict:** `NEEDS ATTENTION`

## Summary

- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.
- This report is suitable for release-candidate planning, not final customer ship approval.
- Controller Wizard voice casting is deferred; current `voice_profile: "wiz"` remains unchanged.

## Blockers

None.

## Warnings

- Current branch 'v2-clean' does not use the preferred codex/* prefix.
- Latest appliance preflight needs attention; review its warnings before RC use.
- Working tree has uncommitted changes; review before treating this as an RC snapshot.

## Panel Validation Matrix

| Panel | Software | Dry Run | Physical Clone | Note |
| --- | --- | --- | --- | --- |
| Doc | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Cabinet overview and preflight are software-verifiable; cloned-cabinet behavior is still deferred. |
| Vicky | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Active actor, consent, and voice transcript flows can be dry-run; real mic/room behavior waits for cabinet proof. |
| LoRa | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Launch context and SAM handoff can be tested locally; cloned-cabinet launch reliability is unknown. |
| Dewey | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Local LaunchBox media lookup can be dry-run; cabinet display/voice timing remains physical proof. |
| SAM | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | MAME score/tournament evidence can be dry-run in the office; cabinet tournament flow remains unknown. |
| Chuck | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Readiness, catalog, and config safety are testable; live encoder proof waits for cloned hardware. |
| Wiz | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Controller Wizard config previews can be dry-run; voice casting is explicitly deferred. |
| Blinky | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | LED contracts can be checked; actual device output remains not measured until cabinet testing. |
| Gunner | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Retro Shooter readiness logic is testable; physical HID/calibration proof is deferred. |

## Dry-Run Acceptance

- SAM/LoRa: office MAME launch, score baseline, tournament binding, pending winner review.
- Chuck/Wiz: controller config previews, mapping file validation, and voice-write rejection.
- Dewey: LaunchBox title/media/video snap lookup with inline response behavior.
- Vicky: active actor, consent, visible transcript, and TTS/STT readiness context.
- Gunner/Blinky: report not measured unless real hardware evidence exists.

## Deferred Physical Validation

- `physical_validation_unknown`: Vicky microphone and room timing on the cloned cabinet.
- `physical_validation_unknown`: LoRa launch reliability from cloned drive paths.
- `physical_validation_unknown`: Dewey media playback on the cabinet display/audio stack.
- `physical_validation_unknown`: SAM MAME score observation during real cabinet play.
- `physical_validation_unknown`: Chuck live encoder input proof.
- `physical_validation_unknown`: Wiz handheld/gamepad physical capture.
- `physical_validation_unknown`: Blinky live LED output.
- `physical_validation_unknown`: Gunner Retro Shooter HID detection and calibration.

## Git Status

```text
## v2-clean
 M backend/app.py
 M backend/constants/drive_root.py
 M backend/mame/plugins/arcade_assistant_scores/init.lua
 M backend/routers/health.py
 M backend/routers/led.py
 M backend/routers/scorekeeper.py
 M backend/routers/supabase_health.py
 M backend/routers/tts.py
 M backend/services/cabinet_overview_service.py
 M backend/services/cabinet_registration.py
 M backend/services/chuck/ai.py
 M backend/services/drive_a_ai_client.py
 M backend/services/heartbeat.py
 M backend/services/hiscore_watcher.py
 M backend/services/led_calibration_service.py
 M backend/services/led_device_doctor_service.py
 M backend/services/sam_mame_readiness.py
 M backend/services/supabase_client.py
 M backend/services/supabase_proxy_auth.py
 M backend/services/vicky_readiness_service.py
 M backend/tests/test_cabinet_registration.py
 M backend/tests/test_drive_a_ai_client.py
 M backend/tests/test_hiscore_watcher.py
 M backend/tests/test_launcher_runtime_placeholders.py
 M backend/tests/test_led_blinky_translator.py
 M backend/tests/test_led_mapping_service.py
 M backend/tests/test_lua_score_pinning.py
 M backend/tests/test_no_pipe_agent_routing.py
 M backend/tests/test_scorekeeper_endpoints.py
 M backend/tests/test_scorekeeper_mame_status.py
 M backend/tests/test_supabase_outbox.py
 M backend/tests/test_supabase_proxy_auth.py
 M backend/tests/test_tts_voice_profiles.py
 M backend/tests/test_vicky_readiness_service.py
 M frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx
 M frontend/src/hooks/useLEDCalibrationWizard.js
 M frontend/src/services/ttsClient.js
 M gateway/adapters/ollama.js
 M gateway/lib/sttAdapter.js
 M gateway/lib/supabaseProxyAuth.js
 M gateway/routes/tts.js
 M gateway/services/panel_config_resolver.js
 M gateway/services/supabase_client.js
 M gateway/tests/sttAdapter.spec.js
 M gateway/tests/supabaseProxyAuth.spec.js
 M gateway/tests/test_panel_config_resolver.js
 M gateway/tests/tts.dewey_profile.spec.js
 M scripts/playnite/Restore-ArcadeAssistant.ps1
 M scripts/run-backend.bat
 M scripts/run-gateway.bat
 M supabase/functions/_shared/auth.ts
 M supabase/functions/anthropic-proxy/index.ts
 M supabase/functions/elevenlabs-proxy/index.ts
 M supabase/functions/gemini-proxy/index.ts
 M tests/frontend/deweyPanelA1Contracts.test.js
 M tests/test_preflight_appliance.py
?? backend/services/cabinet_api_client.py
?? backend/services/launchbox_emulator_inventory.py
?? backend/services/mame_score_plugin.py
?? backend/services/prime_time_readiness.py
?? backend/services/state_root_migration.py
?? backend/tests/test_canonical_aa_root.py
?? backend/tests/test_launchbox_emulator_inventory.py
?? backend/tests/test_log_redaction.py
?? backend/tests/test_mame_score_plugin.py
?? backend/tests/test_prime_time_readiness.py
?? backend/tests/test_rotate_log.py
?? backend/tests/test_state_root_migration.py
?? docs/preflight/2026-07-16/
?? gateway/tests/supabaseScoreSync.spec.js
?? scripts/consolidate_state_root.ps1
?? scripts/repair_launchbox_emulator_refs.py
?? scripts/rotate_log.py
?? scripts/run_gateway_with_vault.py
?? scripts/scrub_local_secrets.py
?? supabase/functions/_shared/panel_config.ts
?? supabase/functions/cabinet-api/
?? supabase/functions/grok-proxy/
?? supabase/functions/openai-proxy/
?? supabase/functions/whisper-proxy/
?? supabase/migrations/20260716184739_cabinet_device_credentials.sql
?? supabase/migrations/20260716193200_add_score_scope_to_cabinet_credentials.sql
```
