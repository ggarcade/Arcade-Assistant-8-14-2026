# Arcade Assistant Appliance Preflight - 2026-07-16 16:45:58

**Verdict:** NEEDS ATTENTION
**Branch:** `v2-clean`
**Commit:** `266a7974`
**Report:** `docs/preflight/2026-07-16/appliance-preflight-164558.md`

## Summary

- Blockers: 0
- Warnings: 1
- Checks: 7 passed / 0 failed / 0 skipped
- Generated report and refreshed frontend dist are expected commit artifacts.

## Next Action

Review warnings, then commit if the warnings are understood and acceptable.

## Blockers

None.

## Warnings

- Current branch 'v2-clean' does not use the preferred codex/* prefix.

## Checks

### Git whitespace check

- Status: `PASS`
- Duration: 0.1s
- Command: `git diff --check`
- Summary: completed

```text
warning: in the working copy of 'backend/app.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/constants/drive_root.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/mame/plugins/arcade_assistant_scores/init.lua', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/health.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/led.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/scorekeeper.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/supabase_health.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/tts.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/cabinet_overview_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/cabinet_registration.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/chuck/ai.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/dewey_vision_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/drive_a_ai_client.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/heartbeat.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/hiscore_watcher.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/led_calibration_service.py', LF will be replaced by CRLF the next time

... output trimmed ...

config_resolver.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/services/supabase_client.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/sttAdapter.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/supabaseProxyAuth.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/test_panel_config_resolver.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/tts.dewey_profile.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/playnite/Restore-ArcadeAssistant.ps1', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/run-backend.bat', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/run-gateway.bat', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'start-aa.bat', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/_shared/auth.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/anthropic-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/elevenlabs-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/gemini-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/frontend/deweyPanelA1Contracts.test.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/test_preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
```

### Git staged whitespace check

- Status: `PASS`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: completed

### Backend appliance safety tests

- Status: `PASS`
- Duration: 9.6s
- Command: `python -m pytest backend/tests/test_cabinet_security_static.py backend/tests/test_no_pipe_agent_routing.py backend/tests/test_doc_constitution.py backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_cabinet_overview_service.py backend/tests/test_profile_active_actor_routes.py backend/tests/test_profile_state_service.py backend/tests/test_tendency_vicky_guards.py backend/tests/test_vicky_constitution.py backend/tests/test_vicky_readiness_routes.py backend/tests/test_sam_constitution.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_active_arcade_session.py backend/tests/test_sam_player_context.py backend/tests/test_gunner_constitution.py backend/tests/test_gunner_routes_appliance.py backend/tests/test_gunner_readiness_service.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_chuck_readiness_service.py backend/tests/test_chuck_readiness_routes.py backend/tests/test_wiz_constitution.py backend/tests/test_blinky_constitution.py backend/tests/test_lora_constitution.py tests/test_preflight_appliance.py tests/test_release_candidate_check.py -q`
- Summary: completed

```text
........................................................................ [ 22%]
........................................................................ [ 45%]
........................................................................ [ 68%]
........................................................................ [ 91%]
...........................                                              [100%]
============================== warnings summary ===============================
backend\models\game.py:9
  W:\Arcade Assistant Local\backend\models\game.py:9: PydanticDeprecatedSince20: Support for class-based `config` is deprecated, use ConfigDict instead. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    class Game(BaseModel):

backend\services\scorekeeper\models.py:47
  W:\Arcade Assistant Local\backend\services\scorekeeper\models.py:47: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('is_kid', pre=True, always=True)

backend\services\scorekeeper\models.py:71
  W:\Arcade Assistant Local\backend\services\scorekeeper\models.py:71: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('mode')

backend\services\scorekeeper\models.py:102
  W:\Arcade Assistant Local\backend\services\scorekeeper\models.py:102: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydanti

... output trimmed ...

corekeeper\service.py:72
  W:\Arcade Assistant Local\backend\services\scorekeeper\service.py:72: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('mode')

backend\services\scorekeeper\service.py:84
  W:\Arcade Assistant Local\backend\services\scorekeeper\service.py:84: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('rating_variant')

backend\services\scorekeeper\service.py:93
  W:\Arcade Assistant Local\backend\services\scorekeeper\service.py:93: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('bracket_size', pre=True, always=True)

backend\services\scorekeeper\service.py:161
  W:\Arcade Assistant Local\backend\services\scorekeeper\service.py:161: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('score_a')

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
315 passed, 23 warnings in 8.51s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 37.0s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:23040) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS gateway/tests/dewey_media_resolver.spec.js
  ● Console

    console.log
      [LaunchBox Index] Dewey image index ready - 89 manifest entries loaded, 78 artwork title keys

      at loadDeweyImageIndex (gateway/services/launchboxIndex.js:3265:13)

    console.log
      [LaunchBox Index] Dewey knowledge index ready - 22 game documents across 7 platforms

      at loadDeweyKnowledgeIndex (gateway/services/launchboxIndex.js:3366:13)

    console.log
      [LaunchBox Index] Initializing — scanning all platform XMLs...

      at initIndex (gateway/services/launchboxIndex.js:3790:11)

    console.log
      [LaunchBox Index] ✅ Ready — 85 games indexed from 20 platforms in 70ms

      at initIndex (gateway/services/launchboxIndex.js:3869:11)

    console.log
      [LaunchBox Index]    (10 duplicate/clone entries skipped)

      at initIndex (gateway/services/launchboxIndex.js:3871:13)

    console.log
      [LaunchBox Index]    Arcade MAME: 18 games

      at initIndex (gateway/services/launchboxIndex.js:3879:13)

    console.log
      [LaunchBox Index]    Nintendo Entertainment System: 10 games

      at initIndex (gateway/services/launchboxIndex.js:3879:13)

    console.log
      [LaunchBox Index]    Nintendo Game Boy: 7 games

      at initIndex (gateway/services/launchboxIndex.js:3879:13)

    console.log
      [LaunchBox Index]    Atari Lynx: 6 games

      at initIndex (gateway/services/launchboxIndex.js:3879:13)

... output trimmed ...

profile: 'dewey'
        },
        headers: undefined
      }

      at gateway/routes/tts.js:96:11

    console.log
      [TTS Route] Request received: {
        body: { text: 'The archive lights are on.', voice_profile: 'dewey' },
        headers: undefined
      }

      at gateway/routes/tts.js:96:11

PASS gateway/tests/cors.not_configured.spec.js
PASS gateway/tests/healthProxy.spec.js
PASS gateway/tests/platformResolver.spec.js
  ● Console

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: '32x', canonical: 'Sega 32X' }

      at normalizePlatformName (gateway/services/platformResolver.js:381:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: 'snes', canonical: 'Super Nintendo Entertainment System' }

      at normalizePlatformName (gateway/services/platformResolver.js:381:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: 'snes', canonical: 'Super Nintendo Entertainment System' }

      at normalizePlatformName (gateway/services/platformResolver.js:381:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: '32x', canonical: 'Sega 32X' }

      at normalizePlatformName (gateway/services/platformResolver.js:381:15)

PASS gateway/tests/sttAdapter.spec.js

Test Suites: 7 passed, 7 total
Tests:       205 passed, 205 total
Snapshots:   0 total
Time:        6.589 s, estimated 7 s
Ran all test suites matching /gateway\\tests\\cors.not_configured.spec.js|gateway\\tests\\healthProxy.spec.js|gateway\\tests\\turn_mode_proxy.spec.js|gateway\\tests\\platformResolver.spec.js|gateway\\tests\\dewey_media_resolver.spec.js|gateway\\tests\\sttAdapter.spec.js|gateway\\tests\\tts.dewey_profile.spec.js/i.
Jest did not exit one second after the test run has completed.

'This usually means that there are asynchronous operations that weren't stopped in your tests. Consider running Jest with `--detectOpenHandles` to troubleshoot this issue.
```

### Frontend appliance contract tests

- Status: `PASS`
- Duration: 10.7s
- Command: `npm test -- tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand

(node:30944) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/deweyMediaUtils.test.js (7.896 s)
PASS tests/frontend/deweyPanelA1Contracts.test.js
PASS frontend/src/services/__tests__/ttsClient.test.js
  ● Console

    console.log
      [TTS Client] Module loaded

      at frontend/src/services/ttsClient.js:14:9

    console.debug
      [TTS] Diagnostics reset: test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:414:11)

    console.log
      [TTS] Speaking: {
        text: 'Robotron is a twin-stick landmark.',
        voice_profile: 'dewey',
        voice_id: undefined,
        model_id: undefined,
        textLength: 34,
        maxDurationMs: null
      }

      at speak (frontend/src/services/ttsClient.js:1030:11)

    console.log
      [TTS] Sending request to: http://localhost:8787/api/voice/tts

      at speak (frontend/src/services/ttsClient.js:1066:13)

    console.log
      [TTS] Response status: 501 Content-Type: application/json

      at speak (frontend/src/services/ttsClient.js:1087:13)

    console.warn
      [TTS] TTS not configured; falling back to browser speech if available { code: 'NOT_CONFIGURED', service: 'tts' }

      1089 |     if (response.status === 501) {
      1090 |       const data = await readTtsErrorPayload(response)
    > 1091 |       console.war

... output trimmed ...

}

      at speak (frontend/src/services/ttsClient.js:1030:11)

    console.log
      [TTS] Sending request to: http://localhost:8787/api/voice/tts

      at speak (frontend/src/services/ttsClient.js:1066:13)

    console.log
      [TTS] Response status: 501 Content-Type: application/json

      at speak (frontend/src/services/ttsClient.js:1087:13)

    console.warn
      [TTS] TTS not configured; falling back to browser speech if available { code: 'NOT_CONFIGURED', service: 'tts' }

      1089 |     if (response.status === 501) {
      1090 |       const data = await readTtsErrorPayload(response)
    > 1091 |       console.warn('[TTS] TTS not configured; falling back to browser speech if available', data)
           |               ^
      1092 |       setTtsOutcome('browser_fallback', {
      1093 |         code: data.code || 'TTS_NOT_CONFIGURED',
      1094 |         message: 'TTS is not configured',

      at speak (frontend/src/services/ttsClient.js:1091:15)
      at Object.<anonymous> (frontend/src/services/__tests__/ttsClient.test.js:63:5)

PASS tests/frontend/cabinetOverviewContracts.test.js
PASS tests/frontend/vickyActiveActorContracts.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js
PASS frontend/src/services/__tests__/newsClient.test.js
PASS tests/frontend/scorekeeperClient.spec.js
PASS frontend/src/services/__tests__/systemHealthApi.test.js

Test Suites: 9 passed, 9 total
Tests:       155 passed, 155 total
Snapshots:   0 total
Time:        9.224 s, estimated 10 s
Ran all test suites matching /tests\\frontend\\cabinetOverviewContracts.test.js|tests\\frontend\\vickyActiveActorContracts.test.js|tests\\frontend\\gunnerApplianceContracts.test.js|tests\\frontend\\deweyMediaUtils.test.js|tests\\frontend\\deweyPanelA1Contracts.test.js|tests\\frontend\\scorekeeperClient.spec.js|frontend\\src\\services\\__tests__\\systemHealthApi.test.js|frontend\\src\\services\\__tests__\\ttsClient.test.js|frontend\\src\\services\\__tests__\\newsClient.test.js/i.
```

### Node TAP source contract tests

- Status: `PASS`
- Duration: 0.2s
- Command: `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js`
- Summary: completed

```text
✔ Blinky capability actions are executable by the shared sidebar (2.886ms)
✔ LED orientation wizard prefers cabinet input with screen fallback wording (1.2752ms)
✔ LED Device Doctor is wired as a user-triggered repair flow (1.2289ms)
✔ Blinky appliance actions use mounted local LED routes and one capability schema (1.7107ms)
✔ LED client exposes appliance readiness, export sync, and confirmed voice headers (0.4378ms)
✔ LED panel dispatcher handles easy-win appliance capabilities (0.7275ms)
✔ Blinky panel separates software readiness from physical LED proof (1.1852ms)
✔ Blinky diagnostic proof mode records spoken visual evidence without GUI changes (1.64ms)
✔ Blinky voice confirmation is phrase-based and does not add keyboard shortcuts (1.8959ms)
✔ MAME lane imports from shared previewLaneSafety.jsx (2.5706ms)
✔ MAME lane does NOT make its own fetch calls (0.2272ms)
✔ MAME lane accepts write props from parent (onApply, onRestore) (0.1403ms)
✔ MAME lane conditionally renders write controls based on write_support (0.1291ms)
✔ MAME lane does NOT reference ConsoleWizard in executable code (0.2426ms)
✔ MAME lane uses data-emulator="mame" attribute (0.1359ms)
✔ MAME Gamepad lane imports from shared previewLaneSafety.jsx (0.1218ms)
✔ MAME Gamepad lane does NOT make its own fetch calls (0.1096ms)
✔ MAME Gamepad lane accepts write props from parent (onApply, onRestore) (0.1029ms)
✔ MAME Gamepad lane conditionally renders write controls based on write_support (0.1661ms)
✔ MAME Gamepad lane does NOT reference ConsoleWizard in executable code (0.1368ms)
✔ MAME Gamepad lane uses data-emulator="mame_gamepad" attribute (0.0949ms)
✔ Model 2 lane imports from shared previewLaneSafety.jsx (0.0591ms)
✔ Model 2 lane does NOT make its own fetch calls (0.0573ms)
✔ Model 2 lane accepts write props from parent (onApply, onRestore) (0.0549ms)
✔ Model 2 lane conditionally renders write controls based on write_support (0.0617ms)
✔ Model 2 lane does NOT reference ConsoleWizard in executable cod

... output trimmed ...

put learn shows raw capture feedback before a target is mapped (0.7939ms)
✔ Chuck panel exposes guided board input proof before learning controls (0.9293ms)
✔ Chuck panel renders raw input backend truth table during proof (0.8094ms)
✔ Chuck panel renders a durable capture receipt after proof or teach input (0.9282ms)
✔ Chuck raw input monitor CSS exposes moved and unavailable backend states (0.5326ms)
✔ Chuck Save All Controls is gated until physical input proof is accepted (0.7604ms)
✔ Chuck guided teach flow is parent-owned and target-first (1.4847ms)
✔ Chuck guided review exposes missing, duplicate, wrong-source, and pending state (1.1247ms)
✔ Chuck guided save panel provides a MAME-first proof path before Save All (1.3792ms)
✔ Chuck MAME-first save cannot preview emulator lanes from unsaved teach edits (0.8168ms)
✔ Chuck chat mapping preview action opens a visible current mapping and MAME render preview (0.898ms)
✔ Chuck prompt routes config-health questions to MAME-first configure-all preview (0.3053ms)
✔ Controller Wizard consumes shared input proof status read-only (0.3031ms)
✔ Chuck input detection keeps one stable listener for the same expected board source (0.3977ms)
✔ Chuck guided teach flow keeps the listener armed and rejects only stale captured input (0.8457ms)
✔ Chuck mapped badges are durable and read pending mappings, not only transient timers (1.3009ms)
✔ Chuck guided flow surfaces listener and rejection status in the main workflow panel (1.0294ms)
✔ Chuck panel renders the appliance readiness strip before detailed status (1.0642ms)
✔ Chuck readiness strip uses read-only readiness and diagnosis endpoints (0.292ms)
✔ EngineeringBaySidebar auto-exec support is explicit and optional (0.3478ms)
✔ Controller Chuck Overlay Minor Cleanup keeps overlay anchored, conditional, and grid-styled (0.8951ms)
✔ Chuck panel passes write props to ALL 4 lanes (0.7994ms)
ℹ tests 68
ℹ suites 0
ℹ pass 68
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 146.3074
```

### Frontend production build

- Status: `PASS`
- Duration: 6.6s
- Command: `npm run build:frontend`
- Summary: completed

```text
> arcade-assistant@1.0.0 build:frontend
> cd frontend && npm run build


> arcade-assistant-frontend@1.0.0 build
> vite build

vite v4.5.14 building for production...
transforming...
✓ 229 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                                   1.13 kB │ gzip:  0.56 kB
dist/assets/ControllerPanel-2cfd30f0.css          1.09 kB │ gzip:  0.48 kB
dist/assets/ControllerChuckPanel-b3e25ecf.css     5.35 kB │ gzip:  1.43 kB
dist/assets/Assistants-b6f90d80.css               5.43 kB │ gzip:  1.45 kB
dist/assets/ContentDisplayManager-889766a1.css    9.71 kB │ gzip:  2.49 kB
dist/assets/VoicePanel-80e92ba3.css              14.30 kB │ gzip:  3.17 kB
dist/assets/EngineeringBaySidebar-c09dc5b8.css   15.05 kB │ gzip:  3.47 kB
dist/assets/LEDBlinkyPanelWrapper-f25cdda5.css   16.14 kB │ gzip:  3.72 kB
dist/assets/SystemHealthPanel-e12be45b.css       20.45 kB │ gzip:  3.83 kB
dist/assets/GunnerPanel-bda5f8c8.css             23.00 kB │ gzip:  4.55 kB
dist/assets/LaunchBoxPanel-ea7ffb98.css          27.60 kB │ gzip:  5.57 kB
dist/assets/ScoreKeeperPanel-2d137f3b.css        35.45 kB │ gzip:  6.22 kB
dist/assets/DeweyPanel-3b24a5a6.css              59.45 kB │ gzip: 10.67 kB
dist/assets/ControllerChuckPanel-2c9c976b.css    60.11 kB │ gzip: 11.27 kB
dist/assets/ConsoleWizardPanel-b6dc2f48.css      64.65 kB │ gzip: 11.67 kB
dist/assets/index-d4849f8c.css                   89.68 kB │ gzip: 15.45 kB
dist/assets/DiagnosticsPanel-ab2fcd74.js          0.82 kB │ gzip:  0.46 kB
dist/assets/PanelShell-231c6e25.js                0.83 kB │ gzip:  0.40 kB
dist/assets/previewLaneSafety-84e1bdc5.js         0.93 kB │ gzip:  0.51 kB
dist/assets/ConfigManager-00cd0db6.js             1.58 kB │ gzip:  0.74 kB
dist/assets/ControllerPanel-2f2f1afd.js           1.58 kB │ gzip:  0.82 kB
dist/assets/MicTest-ebd4b2fe.js                   1.78 kB │ gzip:  0.93 kB
dist/assets/MarqueeDisplay-28ac1592.js            2.56 kB │ gzip:  1.23 kB
dist/assets/SystemHealth-cd8bf3ec.js              3.41 kB │ gzip:  1.22 kB
dist/assets/MarqueeText-b2a8552f.js               5.33 kB │ gzip:  2.02 kB
dist/assets/Home-554eedb9.js                      7.09 kB │ gzip:  2.01 kB
dist/assets/ControllerChuckPanel-e72efea1.js      7.31 kB │ gzip:  2.76 kB
dist/assets/MarqueeDisplayV2-f02660e4.js          7.45 kB │ gzip:  2.48 kB
dist/assets/MarqueeMedia-acc22b6a.js              9.94 kB │ gzip:  3.07 kB
dist/assets/CabinetHighScoresPanel-9eee343e.js   10.61 kB │ gzip:  3.21 kB
dist/assets/Assistants-23256ab2.js               14.54 kB │ gzip:  3.52 kB
dist/assets/ContentDisplayManager-fa5de0d6.js    20.26 kB │ gzip:  4.72 kB
dist/assets/ttsClient-43e766ff.js                21.52 kB │ gzip:  6.25 kB
dist/assets/router-d232bbb8.js                   21.57 kB │ gzip:  8.01 kB
dist/assets/GunnerPanel-96ab31dd.js              27.21 kB │ gzip:  8.25 kB
dist/assets/index-a0ffa2a1.js                    30.12 kB │ gzip:  9.23 kB
dist/assets/VoicePanel-26e3f8b3.js               44.27 kB │ gzip: 13.67 kB
dist/assets/EngineeringBaySidebar-c42e7b99.js    44.39 kB │ gzip: 14.53 kB
dist/assets/SystemHealthPanel-f3b6ffdb.js        47.07 kB │ gzip: 13.64 kB
dist/assets/ScoreKeeperPanel-76bd75d2.js         90.26 kB │ gzip: 24.69 kB
dist/assets/LaunchBoxPanel-323c92b4.js          107.68 kB │ gzip: 32.10 kB
dist/assets/ControllerChuckPanel-b45f0c70.js    111.00 kB │ gzip: 30.55 kB
dist/assets/react-vendor-a836bac0.js            142.24 kB │ gzip: 45.59 kB
dist/assets/LEDBlinkyPanelWrapper-58aa4d8b.js   172.70 kB │ gzip: 42.29 kB
dist/assets/DeweyPanel-ef7afe89.js              193.47 kB │ gzip: 54.22 kB
dist/assets/ConsoleWizardPanel-b23d683e.js      331.99 kB │ gzip: 76.20 kB
✓ built in 5.37s
```

## Git Status

### Initial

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
 M backend/services/dewey_vision_service.py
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
 M backend/tests/test_dewey_vision_service.py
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
 M gateway/server.js
 M gateway/services/panel_config_resolver.js
 M gateway/services/supabase_client.js
 M gateway/tests/sttAdapter.spec.js
 M gateway/tests/supabaseProxyAuth.spec.js
 M gateway/tests/test_panel_config_resolver.js
 M gateway/tests/tts.dewey_profile.spec.js
 M scripts/playnite/Restore-ArcadeAssistant.ps1
 M scripts/run-backend.bat
 M scripts/run-gateway.bat
 M start-aa.bat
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
?? docs/release-candidate/2026-07-16/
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

### Final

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
 M backend/services/dewey_vision_service.py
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
 M backend/tests/test_dewey_vision_service.py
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
 M gateway/server.js
 M gateway/services/panel_config_resolver.js
 M gateway/services/supabase_client.js
 M gateway/tests/sttAdapter.spec.js
 M gateway/tests/supabaseProxyAuth.spec.js
 M gateway/tests/test_panel_config_resolver.js
 M gateway/tests/tts.dewey_profile.spec.js
 M scripts/playnite/Restore-ArcadeAssistant.ps1
 M scripts/run-backend.bat
 M scripts/run-gateway.bat
 M start-aa.bat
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
?? docs/release-candidate/2026-07-16/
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

## Generated Artifacts

- docs/preflight/2026-07-16/appliance-preflight-164558.md
- frontend/dist/
