# Arcade Assistant Release Candidate Checklist - 2026-06-08 11:23:30

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `b5b7e6e`
**Report:** `docs/release-candidate/2026-06-08/arcade-assistant-rc-112330.md`
**Latest Appliance Preflight:** `docs/preflight/2026-06-08/appliance-preflight-112137.md`
**Preflight Verdict:** `READY TO COMMIT`

## Summary

- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.
- This report is suitable for release-candidate planning, not final customer ship approval.
- Controller Wizard voice casting is deferred; current `voice_profile: "wiz"` remains unchanged.

## Blockers

None.

## Warnings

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
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04 [ahead 8]
D  .aa/state/wiz/canonical_configs/atari_2600.cfg
D  .aa/state/wiz/canonical_configs/atari_jaguar.cfg
D  .aa/state/wiz/canonical_configs/atari_lynx.cfg
D  .aa/state/wiz/canonical_configs/nec_turbografx-16.cfg
D  .aa/state/wiz/canonical_configs/nintendo_entertainment_system.cfg
D  .aa/state/wiz/canonical_configs/nintendo_game_boy.cfg
D  .aa/state/wiz/canonical_configs/nintendo_game_boy_advance.cfg
D  .aa/state/wiz/canonical_configs/sega_32x.cfg
D  .aa/state/wiz/canonical_configs/sega_genesis.cfg
D  .aa/state/wiz/canonical_configs/sony_playstation.cfg
D  .aa/state/wiz/canonical_configs/super_nintendo_entertainment_system.cfg
M  .env.example
M  .env.production
M  .gitignore
M  ROLLING_LOG.md
M  backend/data/known_encoders.json
M  backend/requirements.txt
M  backend/routers/chuck_hardware.py
M  backend/routers/console_wizard.py
M  backend/routers/dewey.py
M  backend/routers/dewey_chat.py
M  backend/routers/hotkey.py
M  backend/routers/scorekeeper.py
M  backend/routers/tts.py
M  backend/services/cabinet_overview_service.py
M  backend/services/cabinet_registration.py
A  backend/services/dewey/context_assembler.py
M  backend/services/dewey/trivia_generator.py
A  backend/services/dewey/trivia_sanitizer.py
M  backend/services/drive_a_ai_client.py
A  backend/services/embedding_engine.py
M  backend/services/game_lifecycle.py
M  backend/services/heartbeat.py
M  backend/services/hiscore_watcher.py
M  backend/services/launchbox_parser.py
M  backend/services/launchbox_search.py
M  backend/services/launcher.py
M  backend/services/mapping_recovery.py
A  backend/services/network_identity.py
A  backend/services/scorekeeper/rating_bridge.py
M  backend/services/scorekeeper/service.py
M  backend/services/supabase_client.py
M  backend/services/supabase_proxy_auth.py
M  backend/services/update_assistant.py
M  backend/services/wiz_constitution.py
M  backend/tests/test_cabinet_overview_service.py
M  backend/tests/test_cabinet_registration.py
A  backend/tests/test_console_wizard_routing.py
M  backend/tests/test_controller_board_routes.py
A  backend/tests/test_dewey_collection_trivia.py
A  backend/tests/test_dewey_context.py
A  backend/tests/test_dewey_router.py
A  backend/tests/test_dewey_service.py
M  backend/tests/test_drive_a_ai_client.py
A  backend/tests/test_encoder_registry.py
M  backend/tests/test_game_lifecycle_exit_dedup.py
M  backend/tests/test_hiscore_watcher.py
A  backend/tests/test_hotkey_router.py
M  backend/tests/test_launchbox_bm25_search.py
M  backend/tests/test_launchbox_router.py
A  backend/tests/test_mapping_recovery.py
M  backend/tests/test_no_pipe_agent_routing.py
M  backend/tests/test_scorekeeper_endpoints.py
A  backend/tests/test_scorekeeper_rating_bridge.py
A  backend/tests/test_supabase_client_commands.py
A  backend/tests/test_supabase_proxy_auth.py
A  backend/tests/test_trivia_sanitizer.py
M  backend/tests/test_update_assistant.py
M  backend/tests/test_wiz_constitution.py
A  docs/preflight/2026-06-08/appliance-preflight-105451.md
A  docs/preflight/2026-06-08/appliance-preflight-105613.md
A  docs/preflight/2026-06-08/appliance-preflight-110853.md
A  docs/preflight/2026-06-08/appliance-preflight-111200.md
A  docs/preflight/2026-06-08/appliance-preflight-111347.md
A  docs/preflight/2026-06-08/appliance-preflight-112137.md
A  docs/release-candidate/2026-06-08/arcade-assistant-rc-105720.md
A  docs/release-candidate/2026-06-08/arcade-assistant-rc-110958.md
A  docs/release-candidate/2026-06-08/arcade-assistant-rc-111251.md
A  docs/release-candidate/2026-06-08/arcade-assistant-rc-111440.md
A  docs/release-readiness/2026-06-08-branch-reconciliation.md
A  docs/release-readiness/2026-06-08-log-noise-classification.md
R  frontend/dist/assets/Assistants-c5ace120.js -> frontend/dist/assets/Assistants-1d035995.js
R  frontend/dist/assets/CabinetHighScoresPanel-d49f8e75.js -> frontend/dist/assets/CabinetHighScoresPanel-3f748964.js
A  frontend/dist/assets/ConsoleWizardPanel-b9395836.js
D  frontend/dist/assets/ConsoleWizardPanel-c3d9cc52.js
R  frontend/dist/assets/ContentDisplayManager-b962e854.js -> frontend/dist/assets/ContentDisplayManager-8afa6558.js
R  frontend/dist/assets/ControllerChuckPanel-cf5ad69b.js -> frontend/dist/assets/ControllerChuckPanel-73050581.js
R  frontend/dist/assets/ControllerChuckPanel-4c7b3164.js -> frontend/dist/assets/ControllerChuckPanel-963ea126.js
R  frontend/dist/assets/ControllerPanel-461a4511.js -> frontend/dist/assets/ControllerPanel-f4bcdb90.js
R  frontend/dist/assets/DeweyPanel-9f85f94c.js -> frontend/dist/assets/DeweyPanel-2e975f37.js
R  frontend/dist/assets/EngineeringBaySidebar-ae09768a.js -> frontend/dist/assets/EngineeringBaySidebar-00fa184f.js
R  frontend/dist/assets/GunnerPanel-66a64b04.js -> frontend/dist/assets/GunnerPanel-10341091.js
R  frontend/dist/assets/LEDBlinkyPanelWrapper-ad694d89.js -> frontend/dist/assets/LEDBlinkyPanelWrapper-050471a7.js
R  frontend/dist/assets/LaunchBoxPanel-707f9416.css -> frontend/dist/assets/LaunchBoxPanel-8a569b04.css
D  frontend/dist/assets/LaunchBoxPanel-c9adf712.js
A  frontend/dist/assets/LaunchBoxPanel-ce02ce05.js
R  frontend/dist/assets/MarqueeDisplay-61582847.js -> frontend/dist/assets/MarqueeDisplay-4f29f0a9.js
R  frontend/dist/assets/MarqueeDisplayV2-b643d17e.js -> frontend/dist/assets/MarqueeDisplayV2-838165ee.js
R  frontend/dist/assets/MarqueeMedia-947d45c8.js -> frontend/dist/assets/MarqueeMedia-08f27d8b.js
R  frontend/dist/assets/MarqueeText-3c5cb8f7.js -> frontend/dist/assets/MarqueeText-c0d1f55d.js
A  frontend/dist/assets/ScoreKeeperPanel-292fdeec.js
D  frontend/dist/assets/ScoreKeeperPanel-568848b8.js
R  frontend/dist/assets/SystemHealthPanel-13e782c3.js -> frontend/dist/assets/SystemHealthPanel-fb2a12d0.js
R  frontend/dist/assets/VoicePanel-8736d73c.js -> frontend/dist/assets/VoicePanel-0a2244a6.js
A  frontend/dist/assets/index-01df518e.js
D  frontend/dist/assets/index-157e0db4.js
R  frontend/dist/assets/ttsClient-349d9775.js -> frontend/dist/assets/ttsClient-6f81ab60.js
R  frontend/dist/assets/useGemSpeech-84c6d833.js -> frontend/dist/assets/useGemSpeech-49fb3910.js
M  frontend/dist/index.html
M  frontend/src/components/HotkeyOverlay.jsx
M  frontend/src/main.jsx
M  frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx
M  frontend/src/panels/console-wizard/DashboardTab.jsx
M  frontend/src/panels/console-wizard/__tests__/autoConfigurePrimaryFlow.test.js
M  frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js
M  frontend/src/panels/console-wizard/wizContextAssembler.js
M  frontend/src/panels/launchbox/LaunchBoxPanel.jsx
M  frontend/src/panels/launchbox/launchbox.css
M  frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx
M  frontend/src/panels/system-health/SystemHealthPanel.jsx
M  frontend/src/services/hotkeyClient.js
M  frontend/src/services/scorekeeperClient.js
M  gateway/lib/supabaseProxyAuth.js
M  gateway/routes/launchboxAI.js
M  gateway/routes/tts.js
M  gateway/server.js
M  gateway/services/launchboxIndex.js
M  gateway/startup_manager.js
M  gateway/tests/dewey_media_resolver.spec.js
M  gateway/tests/launchbox_ai.compat.spec.js
M  gateway/tests/spa_shell.spec.js
M  gateway/tests/startup_manager.spec.js
A  gateway/tests/supabaseProxyAuth.spec.js
M  gateway/utils/driveDetection.js
M  register_cabinet.py
M  scripts/arcade_launcher_agent.py
A  scripts/check_launcher_agent.py
M  scripts/preflight_appliance.py
M  start-aa.bat
A  supabase/functions/_shared/auth.ts
M  supabase/functions/anthropic-proxy/index.ts
M  supabase/functions/elevenlabs-proxy/index.ts
M  supabase/functions/gemini-proxy/index.ts
M  supabase/functions/register_device/index.ts
M  supabase/functions/send_command/index.ts
M  supabase/functions/sign_url/index.ts
M  tests/frontend/scorekeeperClient.spec.js
A  tests/test_launcher_agent_check.py
M  tests/test_preflight_appliance.py
```
