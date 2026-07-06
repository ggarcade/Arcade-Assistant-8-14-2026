# Arcade Assistant Appliance Preflight - 2026-06-08 10:54:51

**Verdict:** BLOCKED
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `b5b7e6e`
**Report:** `docs/preflight/2026-06-08/appliance-preflight-105451.md`

## Summary

- Blockers: 11
- Warnings: 1
- Checks: 0 passed / 0 failed / 7 skipped
- Generated report and refreshed frontend dist are expected commit artifacts.

## Next Action

Fix blockers or failing checks, then rerun `npm run preflight:appliance`.

## Blockers

- .aa/state/wiz/canonical_configs/atari_2600.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/atari_jaguar.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/atari_lynx.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/nec_turbografx-16.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/nintendo_entertainment_system.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/nintendo_game_boy.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/nintendo_game_boy_advance.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/sega_32x.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/sega_genesis.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/sony_playstation.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'
- .aa/state/wiz/canonical_configs/super_nintendo_entertainment_system.cfg: contains clone-hostile absolute cabinet path 'W:/Arcade Assistant Master Build'

## Warnings

- .env.production: contains a public/read-only Supabase-style JWT; review before cloning

## Checks

### Git whitespace check

- Status: `SKIP`
- Duration: 0.0s
- Command: `git diff --check`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Git staged whitespace check

- Status: `SKIP`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Backend appliance safety tests

- Status: `SKIP`
- Duration: 0.0s
- Command: `python -m pytest backend/tests/test_cabinet_security_static.py backend/tests/test_no_pipe_agent_routing.py backend/tests/test_doc_constitution.py backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_cabinet_overview_service.py backend/tests/test_profile_active_actor_routes.py backend/tests/test_profile_state_service.py backend/tests/test_tendency_vicky_guards.py backend/tests/test_vicky_constitution.py backend/tests/test_vicky_readiness_routes.py backend/tests/test_sam_constitution.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_active_arcade_session.py backend/tests/test_sam_player_context.py backend/tests/test_gunner_constitution.py backend/tests/test_gunner_routes_appliance.py backend/tests/test_gunner_readiness_service.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_chuck_readiness_service.py backend/tests/test_chuck_readiness_routes.py backend/tests/test_wiz_constitution.py backend/tests/test_blinky_constitution.py backend/tests/test_lora_constitution.py tests/test_preflight_appliance.py tests/test_release_candidate_check.py -q`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Gateway appliance safety tests

- Status: `SKIP`
- Duration: 0.0s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Frontend appliance contract tests

- Status: `SKIP`
- Duration: 0.0s
- Command: `npm test -- tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Node TAP source contract tests

- Status: `SKIP`
- Duration: 0.0s
- Command: `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

### Frontend production build

- Status: `SKIP`
- Duration: 0.0s
- Command: `npm run build:frontend`
- Summary: skipped due to static blockers

```text
Skipped because static preflight blockers were found.
```

## Git Status

### Initial

```text
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04 [ahead 8]
 M .env.example
 M .gitignore
 M ROLLING_LOG.md
 M backend/data/known_encoders.json
 M backend/requirements.txt
 M backend/routers/chuck_hardware.py
 M backend/routers/console_wizard.py
 M backend/routers/dewey.py
 M backend/routers/dewey_chat.py
 M backend/routers/hotkey.py
 M backend/routers/scorekeeper.py
 M backend/routers/tts.py
 M backend/services/cabinet_overview_service.py
 M backend/services/cabinet_registration.py
 M backend/services/dewey/trivia_generator.py
 M backend/services/drive_a_ai_client.py
 M backend/services/game_lifecycle.py
 M backend/services/heartbeat.py
 M backend/services/hiscore_watcher.py
 M backend/services/launchbox_parser.py
 M backend/services/launchbox_search.py
 M backend/services/launcher.py
 M backend/services/mapping_recovery.py
 M backend/services/scorekeeper/service.py
 M backend/services/supabase_client.py
 M backend/services/supabase_proxy_auth.py
 M backend/services/update_assistant.py
 M backend/services/wiz_constitution.py
 M backend/tests/test_cabinet_overview_service.py
 M backend/tests/test_cabinet_registration.py
 M backend/tests/test_controller_board_routes.py
 M backend/tests/test_drive_a_ai_client.py
 M backend/tests/test_game_lifecycle_exit_dedup.py
 M backend/tests/test_hiscore_watcher.py
 M backend/tests/test_launchbox_bm25_search.py
 M backend/tests/test_launchbox_router.py
 M backend/tests/test_no_pipe_agent_routing.py
 M backend/tests/test_scorekeeper_endpoints.py
 M backend/tests/test_update_assistant.py
 M backend/tests/test_wiz_constitution.py
 D frontend/dist/assets/Assistants-c5ace120.js
 D frontend/dist/assets/CabinetHighScoresPanel-d49f8e75.js
 D frontend/dist/assets/ConsoleWizardPanel-c3d9cc52.js
 D frontend/dist/assets/ContentDisplayManager-b962e854.js
 D frontend/dist/assets/ControllerChuckPanel-4c7b3164.js
 D frontend/dist/assets/ControllerChuckPanel-cf5ad69b.js
 D frontend/dist/assets/ControllerPanel-461a4511.js
 D frontend/dist/assets/DeweyPanel-9f85f94c.js
 D frontend/dist/assets/EngineeringBaySidebar-ae09768a.js
 D frontend/dist/assets/GunnerPanel-66a64b04.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-ad694d89.js
 D frontend/dist/assets/LaunchBoxPanel-707f9416.css
 D frontend/dist/assets/LaunchBoxPanel-c9adf712.js
 D frontend/dist/assets/MarqueeDisplay-61582847.js
 D frontend/dist/assets/MarqueeDisplayV2-b643d17e.js
 D frontend/dist/assets/MarqueeMedia-947d45c8.js
 D frontend/dist/assets/MarqueeText-3c5cb8f7.js
 D frontend/dist/assets/ScoreKeeperPanel-568848b8.js
 D frontend/dist/assets/SystemHealthPanel-13e782c3.js
 D frontend/dist/assets/VoicePanel-8736d73c.js
 D frontend/dist/assets/index-157e0db4.js
 D frontend/dist/assets/ttsClient-349d9775.js
 D frontend/dist/assets/useGemSpeech-84c6d833.js
 M frontend/dist/index.html
 M frontend/src/components/HotkeyOverlay.jsx
 M frontend/src/main.jsx
 M frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx
 M frontend/src/panels/console-wizard/DashboardTab.jsx
 M frontend/src/panels/console-wizard/__tests__/autoConfigurePrimaryFlow.test.js
 M frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js
 M frontend/src/panels/console-wizard/wizContextAssembler.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/panels/launchbox/launchbox.css
 M frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx
 M frontend/src/services/hotkeyClient.js
 M frontend/src/services/scorekeeperClient.js
 M gateway/lib/supabaseProxyAuth.js
 M gateway/routes/launchboxAI.js
 M gateway/routes/tts.js
 M gateway/server.js
 M gateway/services/launchboxIndex.js
 M gateway/startup_manager.js
 M gateway/tests/dewey_media_resolver.spec.js
 M gateway/tests/launchbox_ai.compat.spec.js
 M gateway/tests/spa_shell.spec.js
 M gateway/tests/startup_manager.spec.js
 M gateway/utils/driveDetection.js
 M register_cabinet.py
 M scripts/preflight_appliance.py
 M supabase/functions/anthropic-proxy/index.ts
 M supabase/functions/elevenlabs-proxy/index.ts
 M supabase/functions/gemini-proxy/index.ts
 M supabase/functions/register_device/index.ts
 M supabase/functions/send_command/index.ts
 M supabase/functions/sign_url/index.ts
 M tests/frontend/scorekeeperClient.spec.js
 M tests/test_preflight_appliance.py
?? backend/services/dewey/context_assembler.py
?? backend/services/dewey/trivia_sanitizer.py
?? backend/services/embedding_engine.py
?? backend/services/network_identity.py
?? backend/services/scorekeeper/rating_bridge.py
?? backend/tests/test_console_wizard_routing.py
?? backend/tests/test_dewey_collection_trivia.py
?? backend/tests/test_dewey_context.py
?? backend/tests/test_dewey_router.py
?? backend/tests/test_dewey_service.py
?? backend/tests/test_encoder_registry.py
?? backend/tests/test_hotkey_router.py
?? backend/tests/test_mapping_recovery.py
?? backend/tests/test_scorekeeper_rating_bridge.py
?? backend/tests/test_supabase_client_commands.py
?? backend/tests/test_supabase_proxy_auth.py
?? backend/tests/test_trivia_sanitizer.py
?? docs/release-readiness/
?? frontend/dist/assets/Assistants-3930d6d6.js
?? frontend/dist/assets/CabinetHighScoresPanel-e65b6912.js
?? frontend/dist/assets/ConsoleWizardPanel-5185ded7.js
?? frontend/dist/assets/ContentDisplayManager-3922e66f.js
?? frontend/dist/assets/ControllerChuckPanel-791cea4c.js
?? frontend/dist/assets/ControllerChuckPanel-c42d36ac.js
?? frontend/dist/assets/ControllerPanel-c1f5875a.js
?? frontend/dist/assets/DeweyPanel-1b04f838.js
?? frontend/dist/assets/EngineeringBaySidebar-379f8a50.js
?? frontend/dist/assets/GunnerPanel-b6dc0eea.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-f6658f0e.js
?? frontend/dist/assets/LaunchBoxPanel-0a11a425.js
?? frontend/dist/assets/LaunchBoxPanel-8a569b04.css
?? frontend/dist/assets/MarqueeDisplay-9fe89f23.js
?? frontend/dist/assets/MarqueeDisplayV2-22e35f7d.js
?? frontend/dist/assets/MarqueeMedia-db8aa289.js
?? frontend/dist/assets/MarqueeText-711625e8.js
?? frontend/dist/assets/ScoreKeeperPanel-55ad764b.js
?? frontend/dist/assets/SystemHealthPanel-e7e12974.js
?? frontend/dist/assets/VoicePanel-97c46e0f.js
?? frontend/dist/assets/index-8cd987c4.js
?? frontend/dist/assets/ttsClient-417f321b.js
?? frontend/dist/assets/useGemSpeech-6079485e.js
?? gateway/tests/supabaseProxyAuth.spec.js
?? supabase/functions/_shared/
```

### Final

```text
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04 [ahead 8]
 M .env.example
 M .gitignore
 M ROLLING_LOG.md
 M backend/data/known_encoders.json
 M backend/requirements.txt
 M backend/routers/chuck_hardware.py
 M backend/routers/console_wizard.py
 M backend/routers/dewey.py
 M backend/routers/dewey_chat.py
 M backend/routers/hotkey.py
 M backend/routers/scorekeeper.py
 M backend/routers/tts.py
 M backend/services/cabinet_overview_service.py
 M backend/services/cabinet_registration.py
 M backend/services/dewey/trivia_generator.py
 M backend/services/drive_a_ai_client.py
 M backend/services/game_lifecycle.py
 M backend/services/heartbeat.py
 M backend/services/hiscore_watcher.py
 M backend/services/launchbox_parser.py
 M backend/services/launchbox_search.py
 M backend/services/launcher.py
 M backend/services/mapping_recovery.py
 M backend/services/scorekeeper/service.py
 M backend/services/supabase_client.py
 M backend/services/supabase_proxy_auth.py
 M backend/services/update_assistant.py
 M backend/services/wiz_constitution.py
 M backend/tests/test_cabinet_overview_service.py
 M backend/tests/test_cabinet_registration.py
 M backend/tests/test_controller_board_routes.py
 M backend/tests/test_drive_a_ai_client.py
 M backend/tests/test_game_lifecycle_exit_dedup.py
 M backend/tests/test_hiscore_watcher.py
 M backend/tests/test_launchbox_bm25_search.py
 M backend/tests/test_launchbox_router.py
 M backend/tests/test_no_pipe_agent_routing.py
 M backend/tests/test_scorekeeper_endpoints.py
 M backend/tests/test_update_assistant.py
 M backend/tests/test_wiz_constitution.py
 D frontend/dist/assets/Assistants-c5ace120.js
 D frontend/dist/assets/CabinetHighScoresPanel-d49f8e75.js
 D frontend/dist/assets/ConsoleWizardPanel-c3d9cc52.js
 D frontend/dist/assets/ContentDisplayManager-b962e854.js
 D frontend/dist/assets/ControllerChuckPanel-4c7b3164.js
 D frontend/dist/assets/ControllerChuckPanel-cf5ad69b.js
 D frontend/dist/assets/ControllerPanel-461a4511.js
 D frontend/dist/assets/DeweyPanel-9f85f94c.js
 D frontend/dist/assets/EngineeringBaySidebar-ae09768a.js
 D frontend/dist/assets/GunnerPanel-66a64b04.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-ad694d89.js
 D frontend/dist/assets/LaunchBoxPanel-707f9416.css
 D frontend/dist/assets/LaunchBoxPanel-c9adf712.js
 D frontend/dist/assets/MarqueeDisplay-61582847.js
 D frontend/dist/assets/MarqueeDisplayV2-b643d17e.js
 D frontend/dist/assets/MarqueeMedia-947d45c8.js
 D frontend/dist/assets/MarqueeText-3c5cb8f7.js
 D frontend/dist/assets/ScoreKeeperPanel-568848b8.js
 D frontend/dist/assets/SystemHealthPanel-13e782c3.js
 D frontend/dist/assets/VoicePanel-8736d73c.js
 D frontend/dist/assets/index-157e0db4.js
 D frontend/dist/assets/ttsClient-349d9775.js
 D frontend/dist/assets/useGemSpeech-84c6d833.js
 M frontend/dist/index.html
 M frontend/src/components/HotkeyOverlay.jsx
 M frontend/src/main.jsx
 M frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx
 M frontend/src/panels/console-wizard/DashboardTab.jsx
 M frontend/src/panels/console-wizard/__tests__/autoConfigurePrimaryFlow.test.js
 M frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js
 M frontend/src/panels/console-wizard/wizContextAssembler.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/panels/launchbox/launchbox.css
 M frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx
 M frontend/src/services/hotkeyClient.js
 M frontend/src/services/scorekeeperClient.js
 M gateway/lib/supabaseProxyAuth.js
 M gateway/routes/launchboxAI.js
 M gateway/routes/tts.js
 M gateway/server.js
 M gateway/services/launchboxIndex.js
 M gateway/startup_manager.js
 M gateway/tests/dewey_media_resolver.spec.js
 M gateway/tests/launchbox_ai.compat.spec.js
 M gateway/tests/spa_shell.spec.js
 M gateway/tests/startup_manager.spec.js
 M gateway/utils/driveDetection.js
 M register_cabinet.py
 M scripts/preflight_appliance.py
 M supabase/functions/anthropic-proxy/index.ts
 M supabase/functions/elevenlabs-proxy/index.ts
 M supabase/functions/gemini-proxy/index.ts
 M supabase/functions/register_device/index.ts
 M supabase/functions/send_command/index.ts
 M supabase/functions/sign_url/index.ts
 M tests/frontend/scorekeeperClient.spec.js
 M tests/test_preflight_appliance.py
?? backend/services/dewey/context_assembler.py
?? backend/services/dewey/trivia_sanitizer.py
?? backend/services/embedding_engine.py
?? backend/services/network_identity.py
?? backend/services/scorekeeper/rating_bridge.py
?? backend/tests/test_console_wizard_routing.py
?? backend/tests/test_dewey_collection_trivia.py
?? backend/tests/test_dewey_context.py
?? backend/tests/test_dewey_router.py
?? backend/tests/test_dewey_service.py
?? backend/tests/test_encoder_registry.py
?? backend/tests/test_hotkey_router.py
?? backend/tests/test_mapping_recovery.py
?? backend/tests/test_scorekeeper_rating_bridge.py
?? backend/tests/test_supabase_client_commands.py
?? backend/tests/test_supabase_proxy_auth.py
?? backend/tests/test_trivia_sanitizer.py
?? docs/preflight/2026-06-08/
?? docs/release-readiness/
?? frontend/dist/assets/Assistants-3930d6d6.js
?? frontend/dist/assets/CabinetHighScoresPanel-e65b6912.js
?? frontend/dist/assets/ConsoleWizardPanel-5185ded7.js
?? frontend/dist/assets/ContentDisplayManager-3922e66f.js
?? frontend/dist/assets/ControllerChuckPanel-791cea4c.js
?? frontend/dist/assets/ControllerChuckPanel-c42d36ac.js
?? frontend/dist/assets/ControllerPanel-c1f5875a.js
?? frontend/dist/assets/DeweyPanel-1b04f838.js
?? frontend/dist/assets/EngineeringBaySidebar-379f8a50.js
?? frontend/dist/assets/GunnerPanel-b6dc0eea.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-f6658f0e.js
?? frontend/dist/assets/LaunchBoxPanel-0a11a425.js
?? frontend/dist/assets/LaunchBoxPanel-8a569b04.css
?? frontend/dist/assets/MarqueeDisplay-9fe89f23.js
?? frontend/dist/assets/MarqueeDisplayV2-22e35f7d.js
?? frontend/dist/assets/MarqueeMedia-db8aa289.js
?? frontend/dist/assets/MarqueeText-711625e8.js
?? frontend/dist/assets/ScoreKeeperPanel-55ad764b.js
?? frontend/dist/assets/SystemHealthPanel-e7e12974.js
?? frontend/dist/assets/VoicePanel-97c46e0f.js
?? frontend/dist/assets/index-8cd987c4.js
?? frontend/dist/assets/ttsClient-417f321b.js
?? frontend/dist/assets/useGemSpeech-6079485e.js
?? gateway/tests/supabaseProxyAuth.spec.js
?? supabase/functions/_shared/
```

## Generated Artifacts

- docs/preflight/2026-06-08/appliance-preflight-105451.md
- frontend/dist/
