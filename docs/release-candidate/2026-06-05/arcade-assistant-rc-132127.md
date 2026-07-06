# Arcade Assistant Release Candidate Checklist - 2026-06-05 13:21:27

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `e216667`
**Report:** `docs/release-candidate/2026-06-05/arcade-assistant-rc-132127.md`
**Latest Appliance Preflight:** `docs/preflight/2026-06-05/appliance-preflight-131954.md`
**Preflight Verdict:** `NEEDS ATTENTION`

## Summary

- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.
- This report is suitable for release-candidate planning, not final customer ship approval.
- Controller Wizard voice casting is deferred; current `voice_profile: "wiz"` remains unchanged.

## Blockers

None.

## Warnings

- .env.production: contains a public/read-only Supabase-style JWT; review before cloning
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
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04
D  .agent/workflows/deploy-edge-functions.md
D  .agent/workflows/panel-roles.md
D  .agent/workflows/scorekeeper-sam-design.md
D  .claude/agents/argus-hardware-monitor.md
D  .claude/agents/firebase-cloud-ops.md
D  .claude/agents/hephaestus-diagnostics.md
D  .claude/agents/hera-visual-engineer.md
D  .claude/agents/lexicon-navigator.md
D  .claude/agents/oracle-auditor.md
D  .claude/agents/promethea-design-interpreter.md
D  .claude/agents/pythia-python-optimizer.md
D  .claude/agents/react-optimizer-aether.md
D  .claude/agents/security-guardian.md
D  .claude/agents/voice-audio-integration.md
D  .claude/settings.local.json
D  .cursor/plans/fastapi_local-only_surface_88ccb8d1.plan.md
D  .dev_root/LaunchBox/Data/Platforms/Dev.xml
M  .gitignore
D  .grok/settings.json
D  .tmp_insert_log.py
D  .tmp_readme_head.txt
D  .tmp_readme_head_raw.md
D  .tmp_rolling_log_insert.md
D  AA_Session_Briefing_04-10-2026.md
D  BASEMENT_BRIEFING.md
D  HANDOFF_2026-04-03.md
D  JULES_TASKS.md
D  LAUNCHBOX_PREFLIGHT_REPORT.json
D  README_2026-04-11_INSERT.md
D  ROLLING_LOG_2026-04-11_INSERT.md
D  SESSION_HANDOFF.md
D  __screenshots/README.md
D  backend/services/launcher.py.daphne_backup
D  checkpoint-2026-04-11.bat
A  docs/HISTORICAL_DEVELOPMENT_ARCHIVE.md
D  docs/archive/basement-migration/BASEMENT_DEPLOYMENT_PLAN.md
D  docs/archive/basement-migration/BASEMENT_MIGRATION_CHECKLIST.md
D  docs/archive/basement-migration/GOLDEN_A_DRIVE_CLONE_CHECKLIST.md
D  docs/archive/basement-migration/GOLDEN_DRIVE_CONTRACT.md
D  docs/archive/codex/CODEX_CLAUDE_TODO.md
D  docs/archive/codex/CODEX_HANDOFF.md
D  docs/archive/codex/CODEX_INFO_REQUEST.md
D  docs/archive/codex/CODEX_TASK_001_SHADER_BACKEND.md
D  docs/archive/codex/CODEX_TASK_002_GATEWAY_WEBSOCKET.md
D  docs/archive/codex/CODEX_URGENT_QUESTIONS.md
D  docs/archive/codex/CODEX_VOICE_FIX_INSTRUCTIONS.md
D  docs/archive/codex/FOR_DRIVE_A_CODEX.md
D  docs/archive/codex/RULES_Codex_Operating_Manual.md
D  docs/archive/controller-chuck/BUTTON_MAPPING_TECHNICAL_QUESTIONS.md
D  docs/archive/controller-chuck/CHUCK_STATUS_IMPLEMENTATION.md
D  docs/archive/controller-chuck/CONTROLLER_AUTOCONFIG_CAPSULE.md
D  docs/archive/controller-chuck/CONTROLLER_AUTOCONFIG_DELIVERY_SUMMARY.md
D  docs/archive/controller-chuck/CONTROLLER_AUTOCONFIG_DELTA_REPORT.md
D  docs/archive/controller-chuck/CONTROLLER_AUTOCONFIG_UX_REVIEW.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK_CACHE_PLAN.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK_DIAGNOSTIC_REPORT.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK_IMPLEMENTATION.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK_PROFILE_INTEGRATION.md
D  docs/archive/controller-chuck/CONTROLLER_CHUCK_VOICE_FIX_SUMMARY.md
D  docs/archive/controller-chuck/CONTROLLER_PANELS_AUDIT.md
D  docs/archive/controller-chuck/PLAYER_2_CLICK_TO_MAP_FIX.md
D  docs/archive/controller-chuck/PLAYER_2_GAMEPAD_FIX.md
D  docs/archive/controller-chuck/PLAYER_2_MAPPING_FIX.md
D  docs/archive/emulators/ATARI_7800_SETUP_SUMMARY.md
D  docs/archive/emulators/DAPHNE_SETUP_SUMMARY.md
D  docs/archive/emulators/EMULATOR_COVERAGE_VERIFICATION.md
D  docs/archive/emulators/MAME_CONFIG_OR_CHAIN_FIX.md
D  docs/archive/emulators/PS2_COMMAND_LINE_FIX.md
D  docs/archive/emulators/PS2_SETUP_SUMMARY.md
D  docs/archive/emulators/SEGA_NAOMI_SETUP.md
D  docs/archive/emulators/TAITO_TYPE_X_SETUP.md
D  docs/archive/gunner/GUNNER_AI_INTEGRATION_PLAN.md
D  docs/archive/gunner/GUNNER_SERVICE_DELIVERY.md
D  docs/archive/gunner/GUNNER_SESSION_SUMMARY.md
D  docs/archive/gunner/GUNNER_STREAMING_ENHANCEMENT.md
D  docs/archive/gunner/GUNNER_TROUBLESHOOTING_LOG.md
D  docs/archive/gunner/GUNNER_UNIVERSAL_PLATFORM.md
D  docs/archive/gunner/GUNNER_VOICE_AUDIT.md
D  docs/archive/gunner/GUNNER_VOICE_FIX_SUMMARY.md
D  docs/archive/gunner/GUN_GAMES_ARCHITECTURE.txt
D  docs/archive/gunner/GUN_GAMES_QUICK_REFERENCE.md
D  docs/archive/gunner/MAME_GUN_GAMES_ANALYSIS.md
D  docs/archive/gunner/MAME_GUN_GAMES_FIX_SUMMARY.md
D  docs/archive/hotkeys/HOTKEY_AUDIT_QUESTIONS.md
D  docs/archive/hotkeys/HOTKEY_AUDIT_RESULTS.md
D  docs/archive/hotkeys/HOTKEY_CONSOLIDATED_PLAN.md
D  docs/archive/hotkeys/HOTKEY_EXACT_TEST_PLAN.md
D  docs/archive/hotkeys/HOTKEY_READY_FOR_TESTING.md
D  docs/archive/launchbox/FEATURE_AUTO_DETECT_LAUNCHBOX.md
D  docs/archive/launchbox/LAUNCHBOX_ACTUAL_STATUS.md
D  docs/archive/launchbox/LAUNCHBOX_AI_INTEGRATION.md
D  docs/archive/launchbox/LAUNCHBOX_IMAGE_CACHE_PLAN.md
D  docs/archive/launchbox/LAUNCHBOX_IMPLEMENTATION_SUMMARY.md
D  docs/archive/launchbox/LAUNCHBOX_LORA_TODO.md
D  docs/archive/launchbox/LAUNCHBOX_PLUGIN_INTEGRATION.md
D  docs/archive/launchbox/LAUNCHBOX_STARTUP_GUIDE.md
D  docs/archive/led-blinky/LED.md
D  docs/archive/led-blinky/LEDBlinky.md
D  docs/archive/led-blinky/LED_BLINKY_AUDIT_2026-01-13.md
D  docs/archive/led-blinky/LED_BLINKY_AUDIT_AND_PLAN.md
D  docs/archive/led-blinky/LED_BLINKY_CACHE_PLAN.md
D  docs/archive/led-blinky/LED_BLINKY_CONTROLLER_CHUCK_AUDIT_2025-12-26_1541.md
D  docs/archive/led-blinky/LED_BLINKY_ENHANCEMENT_SUMMARY.md
D  docs/archive/led-blinky/LED_BLINKY_INTEGRATION_PLAN.md
D  docs/archive/led-blinky/LED_BLINKY_OPTIMIZATION_REPORT.md
D  docs/archive/led-blinky/LED_BLINKY_STATUS_AND_ROADMAP_2025-12-03.md
D  docs/archive/led-blinky/LED_Blinky_Plan.md
D  docs/archive/led-blinky/LED_FIX_COMPLETE_2026-01-13.md
D  docs/archive/led-blinky/LED_SUCCESS_REPORT_2026-01-13.md
D  docs/archive/led-blinky/PYTHON_LED_DIAGNOSIS_2026-01-13.md
D  docs/archive/misc/AI_HELPERS.md
D  docs/archive/misc/A_DRIVE_MAP.md
D  docs/archive/misc/BACKEND_DEBT_FIX_SUMMARY.md
D  docs/archive/misc/CABINET_INSTALL.md
D  docs/archive/misc/CABINET_TROUBLESHOOTING.md
D  docs/archive/misc/CANONICAL_DATA_CONTRACT.md
D  docs/archive/misc/CONFIDENCE_REPORT_8.5.md
D  docs/archive/misc/CONSOLE_WIZARD_CHAT_FIXES.md
D  docs/archive/misc/CONSOLE_WIZARD_IMPLEMENTATION.md
D  docs/archive/misc/CONSOLE_WIZARD_SESSION_SUMMARY.md
D  docs/archive/misc/DEWEY_AI_CACHE_PLAN.md
D  docs/archive/misc/DIAGNOSIS_A_KEY_NOT_DETECTED.md
D  docs/archive/misc/EXPLORATION_INDEX.md
D  docs/archive/misc/FEATURE3_DEPLOYMENT_READY.md
D  docs/archive/misc/GEMS_PIVOT_VIGILANCE.md
D  docs/archive/misc/GUI_UPDATE_FIX.md
D  docs/archive/misc/LEARN_WIZARD_DEBUG_SESSION.md
D  docs/archive/misc/MVP_DELIVERY_SUMMARY.md
D  docs/archive/misc/MVP_QUICK_REFERENCE.md
D  docs/archive/misc/NAVIGATION_GUIDE.md
D  docs/archive/misc/ONBOARDING_README.md
D  docs/archive/misc/OPTIMIZATION_SUMMARY.md
D  docs/archive/misc/PLUGIN_CONSOLIDATION_SUMMARY.md
D  docs/archive/misc/PRESS_A_NOW.md
D  docs/archive/misc/README-NEXT.md
D  docs/archive/misc/README_CABINET.md
D  docs/archive/misc/README_DAILY_SLICE.md
D  docs/archive/misc/SERIAL_REGISTRY.md
D  docs/archive/misc/SIMPLE_TEST_GUIDE.md
D  docs/archive/misc/STARTUP_GUIDE.md
D  docs/archive/misc/WIZARD_AUTO_DETECT_FIX.md
D  docs/archive/plans/COMPLETION_PLAN.md
D  docs/archive/plans/COMPLETION_PROGRESS.md
D  docs/archive/plans/PHASE_1_TODO.md
D  docs/archive/plans/PLAN.md
D  docs/archive/plans/PROJECT_STATUS.md
D  docs/archive/plans/V2_IMPLEMENTATION_PLAN.md
D  docs/archive/plans/V2_STATUS_TEMPLATE.md
D  docs/archive/scorekeeper-sam/ELO_GLICKO2_IMPLEMENTATION_SUMMARY.md
D  docs/archive/scorekeeper-sam/ELO_GLICKO2_QUICK_REFERENCE.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_CHAT_IMPLEMENTATION.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_CHAT_TESTING.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_INTEGRATION_COMPLETE.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_INTEGRATION_PHASE1.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_INTEGRATION_PHASE2.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_INTEGRATION_PHASE3.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_MIC_DEBUG_SESSION.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_SAM_DELIVERY.md
D  docs/archive/scorekeeper-sam/SCOREKEEPER_SAM_IMPLEMENTATION_SUMMARY.md
D  docs/archive/sessions/AGENT_HANDOFF.md
D  docs/archive/sessions/CONTEXT_HANDOFF_IMPLEMENTATION.md
D  docs/archive/sessions/HANDOFF_2025-09-29.md
D  docs/archive/sessions/NEXT_SESSION_HANDOFF.md
D  docs/archive/sessions/NEXT_SESSION_TODO.md
D  docs/archive/sessions/PROJECT_MANAGER_HANDOFF.md
D  docs/archive/sessions/SESSION_2025-10-17_SUMMARY.txt
D  docs/archive/sessions/SESSION_2025-10-18_EMULATOR_SETUP.md
D  docs/archive/sessions/SESSION_2025-10-27_EVENING.md
D  docs/archive/sessions/SESSION_2025-10-28_SCOREKEEPER_SAM.md
D  docs/archive/sessions/SESSION_2025-10-30_IMPLEMENTATION_SUMMARY.md
D  docs/archive/sessions/SESSION_2025-11-23_CONSOLE_WIZARD.md
D  docs/archive/sessions/SESSION_2025_12_30.md
D  docs/archive/sessions/SESSION_HANDOFF_2025-10-24.md
D  docs/archive/sessions/SOUNDBUG_SCOREKEEPER_SAM_SESSION_2025-12-05.md
D  docs/archive/supabase/BASEMENT_SUPABASE_TOUCHPOINTS.md
D  docs/archive/supabase/SUPABASE_DELIVERY_SUMMARY.md
D  docs/archive/supabase/SUPABASE_DEPLOYMENT_GUIDE.md
D  docs/archive/supabase/SUPABASE_FLEET_MANAGER_READINESS.md
D  docs/archive/supabase/SUPABASE_QUICK_REFERENCE.md
D  docs/archive/supabase/SUPABASE_SETUP_GUIDE.md
D  docs/archive/voice-vicky/VOICE_ASSISTANT_CACHE_PLAN.md
D  docs/archive/voice-vicky/VOICE_TRANSCRIPTION_DEBUG_HANDOFF.md
D  docs/archive/voice-vicky/VOICE_VICKY_ADVANCED_NLP_SUMMARY.md
D  docs/archive/voice-vicky/VOICE_VICKY_LIGHTING_IMPLEMENTATION_SUMMARY.md
D  docs/archive/voice-vicky/VOICE_VICKY_LIGHTING_INTEGRATION_PLAN.md
D  docs/archive/voice-vicky/vicky_voice_restructure_11-18-2025_1-45am.md
D  docs/archive/voice-vicky/vicky_voice_restructure_plan_11-18-2025.md
D  docs/preflight/console-wizard/2025-11-09/changes_excerpt.txt
D  docs/preflight/console-wizard/2025-11-09/codex_console-wizard_2025-11-09.md
D  docs/preflight/console-wizard/2025-11-09/curl_apply.txt
D  docs/preflight/console-wizard/2025-11-09/curl_preview.txt
D  docs/preflight/console-wizard/2025-11-09/curl_restore.txt
D  docs/preflight/console-wizard/2025-11-09/curl_restore_dry_run.txt
D  docs/preflight/console-wizard/2025-11-09/extracted_backup_path.txt
D  docs/preflight/console-wizard/2025-11-09/extracted_target_file.txt
D  docs/preflight/console-wizard/2025-11-09/ls_backups_retroarch.txt
D  docs/preflight/console-wizard/2025-11-09/run_acceptance_console_wizard.ps1
D  docs/preflight/gateway/2025-11-09/bootstrap_report.md
D  docs/preflight/gateway/2025-11-09/changes_excerpt.txt
D  docs/preflight/gateway/2025-11-09/codex_gateway_2025-11-09.md
D  docs/preflight/gateway/2025-11-09/curl_led_apply.txt
D  docs/preflight/gateway/2025-11-09/curl_led_apply_dry_run.txt
D  docs/preflight/gateway/2025-11-09/curl_lightguns_apply.txt
D  docs/preflight/gateway/2025-11-09/curl_scorekeeper_create.txt
D  docs/preflight/gateway/2025-11-09/ls_backups_led.txt
D  docs/preflight/gateway/2025-11-09/ls_backups_lightguns.txt
D  docs/preflight/gateway/2025-11-09/ls_backups_scorekeeper.txt
D  docs/preflight/scorekeeper/2025-11-10/changes_excerpt.txt
D  docs/preflight/scorekeeper/2025-11-10/codex_scorekeeper_2025-11-10.md
D  docs/preflight/scorekeeper/2025-11-10/curl_create.txt
D  docs/preflight/scorekeeper/2025-11-10/curl_restore.txt
D  docs/preflight/scorekeeper/2025-11-10/curl_restore_dry_run.txt
D  docs/preflight/scorekeeper/2025-11-10/curl_undo.txt
D  docs/preflight/scorekeeper/2025-11-10/ls_backups_scorekeeper.txt
D  docs/preflight/scorekeeper/2025-11-10/preflight.md
D  docs/preflight/scorekeeper/2025-11-10/ui_diff.patch
D  frontend/dist/lora-hero.backup.png
D  frontend/public/lora-hero.backup.png
D  git-push-launcher.bat
D  insert_daily_slice.py
D  logs/2026-02-13.md
D  logs/2026-02-16.md
D  logs/2026-02-17.md
D  plugin/bin/Release/ArcadeAssistantPlugin.deps.json
D  plugin/bin/Release/ArcadeAssistantPlugin.pdb
D  plugin/obj/ArcadeAssistantPlugin.csproj.nuget.dgspec.json
D  plugin/obj/ArcadeAssistantPlugin.csproj.nuget.g.props
D  plugin/obj/ArcadeAssistantPlugin.csproj.nuget.g.targets
D  plugin/obj/Debug/ArcadeAssistantPlugin.csproj.FileListAbsolute.txt
D  plugin/obj/Release/.NETCoreApp,Version=v8.0.AssemblyAttributes.cs
D  plugin/obj/Release/.NETCoreApp,Version=v9.0.AssemblyAttributes.cs
D  plugin/obj/Release/.NETFramework,Version=v4.7.2.AssemblyAttributes.cs
D  plugin/obj/Release/.NETFramework,Version=v4.8.AssemblyAttributes.cs
D  plugin/obj/Release/ArcadeAssistantPlugin.AssemblyInfo.cs
D  plugin/obj/Release/ArcadeAssistantPlugin.GeneratedMSBuildEditorConfig.editorconfig
D  plugin/obj/Release/ArcadeAssistantPlugin.GlobalUsings.g.cs
D  plugin/obj/Release/ArcadeAssistantPlugin.csproj.FileListAbsolute.txt
D  plugin/obj/Release/ArcadeAssistantPlugin.pdb
D  plugin/obj/Release/net9.0-windows/.NETCoreApp,Version=v9.0.AssemblyAttributes.cs
D  plugin/obj/Release/net9.0-windows/ArcadeAssistantPlugin.AssemblyInfo.cs
D  plugin/obj/Release/net9.0-windows/ArcadeAssistantPlugin.GeneratedMSBuildEditorConfig.editorconfig
D  plugin/obj/Release/net9.0-windows/ArcadeAssistantPlugin.GlobalUsings.g.cs
D  plugin/obj/Release/net9.0-windows/ArcadeAssistantPlugin.csproj.FileListAbsolute.txt
D  plugin/obj/project.assets.json
D  push-checkpoint.bat
D  push-lora-session-04-10-2026.bat
 M register_cabinet.py
D  test-results/.last-run.json
?? docs/preflight/2026-06-05/
```
