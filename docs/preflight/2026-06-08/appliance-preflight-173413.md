# Arcade Assistant Appliance Preflight - 2026-06-08 17:34:13

**Verdict:** READY TO COMMIT
**Branch:** `codex/appliance-readiness-2026-06-08`
**Commit:** `5ef6a5a`
**Report:** `docs/preflight/2026-06-08/appliance-preflight-173413.md`

## Summary

- Blockers: 0
- Warnings: 0
- Checks: 7 passed / 0 failed / 0 skipped
- Generated report and refreshed frontend dist are expected commit artifacts.

## Next Action

Commit the pending source, report, and generated build artifacts by subsystem.

## Blockers

None.

## Warnings

None.

## Checks

### Git whitespace check

- Status: `PASS`
- Duration: 0.1s
- Command: `git diff --check`
- Summary: completed

```text
warning: in the working copy of 'backend/constants/sanctioned_paths.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/console_wizard.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/blinky_constitution.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_blinky_constitution.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_canonical_to_cemu_profile_preview.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_canonical_to_retroarch_preview.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_apply.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_apply_plan.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_backup.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_backup_list.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_parser.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_preview.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cemu_controller_config_restore.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy o

... output trimmed ...

ntroller_config_preview.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_dolphin_controller_config_renderer.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_dolphin_controller_config_restore.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_dolphin_controller_config_routes.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/panels/launchbox/LaunchBoxPanel.jsx', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/services/ledBlinkyClient.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/gems/aa-blinky/ledwiz_driver.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/gems/aa-lora/conversation_engine.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/server.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/launchbox_ai.compat.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/spa_shell.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/ws/audio.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/ws/identity.js', LF will be replaced by CRLF the next time Git touches it
```

### Git staged whitespace check

- Status: `PASS`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: completed

### Backend appliance safety tests

- Status: `PASS`
- Duration: 7.6s
- Command: `python -m pytest backend/tests/test_cabinet_security_static.py backend/tests/test_no_pipe_agent_routing.py backend/tests/test_doc_constitution.py backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_cabinet_overview_service.py backend/tests/test_profile_active_actor_routes.py backend/tests/test_profile_state_service.py backend/tests/test_tendency_vicky_guards.py backend/tests/test_vicky_constitution.py backend/tests/test_vicky_readiness_routes.py backend/tests/test_sam_constitution.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_active_arcade_session.py backend/tests/test_sam_player_context.py backend/tests/test_gunner_constitution.py backend/tests/test_gunner_routes_appliance.py backend/tests/test_gunner_readiness_service.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_chuck_readiness_service.py backend/tests/test_chuck_readiness_routes.py backend/tests/test_wiz_constitution.py backend/tests/test_blinky_constitution.py backend/tests/test_lora_constitution.py tests/test_preflight_appliance.py tests/test_release_candidate_check.py -q`
- Summary: completed

```text
........................................................................ [ 24%]
........................................................................ [ 49%]
........................................................................ [ 73%]
........................................................................ [ 98%]
....                                                                     [100%]
============================== warnings summary ===============================
backend\models\game.py:9
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\models\game.py:9: PydanticDeprecatedSince20: Support for class-based `config` is deprecated, use ConfigDict instead. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    class Game(BaseModel):

backend\services\scorekeeper\models.py:47
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\models.py:47: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('is_kid', pre=True, always=True)

backend\services\scorekeeper\models.py:71
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\models.py:71: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('mode')

backend\services\scorekeeper\models.py:102
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\models.py

... output trimmed ...

py:72: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('mode')

backend\services\scorekeeper\service.py:84
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:84: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('rating_variant')

backend\services\scorekeeper\service.py:93
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:93: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('bracket_size', pre=True, always=True)

backend\services\scorekeeper\service.py:161
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:161: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('score_a')

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
292 passed, 23 warnings in 6.57s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 32.1s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:43004) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS gateway/tests/tts.dewey_profile.spec.js
  ● Console

    console.log
      [TTS Route] Request received: {
        body: {
          text: 'Robotron is a twin-stick landmark.',
          voice_profile: 'dewey'
        },
        headers: undefined
      }

      at gateway/routes/tts.js:130:11

    console.log
      [TTS Route] Request received: {
        body: {
          text: 'The cabinet art is part of the story.',
          voice_profile: 'dewey'
        },
        headers: undefined
      }

      at gateway/routes/tts.js:130:11

    console.log
      [TTS Route] Request received: {
        body: { text: 'The archive lights are on.', voice_profile: 'dewey' },
        headers: undefined
      }

      at gateway/routes/tts.js:130:11

PASS gateway/tests/dewey_media_resolver.spec.js
  ● Console

    console.log
      [LaunchBox Index] Dewey image index ready - 168,850 entries loaded

      at loadDeweyImageIndex (gateway/services/launchboxIndex.js:582:13)

    console.log
      [LaunchBox Index] Initializing — scanning all platform XMLs...

      at initIndex (gateway/services/launchboxIndex.js:705:11)

    console.log
      [LaunchBox Index] ✅ Ready — 2 games indexed from 1 platforms in 337ms

      at initIndex (gateway/services/launchboxIndex.js:779:11)

    console.log
      [LaunchBox Index]    Arcade MAME: 2 games

      at initIndex (gateway/services/launchboxIndex.js:789:13)

    console.log
      [La

... output trimmed ...

E)

      at extractSubjectMatch (gateway/services/launchboxIndex.js:959:17)

PASS gateway/tests/cors.not_configured.spec.js
PASS gateway/tests/sttAdapter.spec.js
PASS gateway/tests/turn_mode_proxy.spec.js
  ● Console

    console.log
      [LaunchBox Proxy] POST /api/launchbox/launch/game-1 → http://fastapi.test/api/launchbox/launch/game-1

      at gateway/routes/launchboxProxy.js:242:13

PASS gateway/tests/healthProxy.spec.js
PASS gateway/tests/platformResolver.spec.js
  ● Console

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: '32x', canonical: 'Sega 32X' }

      at normalizePlatformName (gateway/services/platformResolver.js:373:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: 'snes', canonical: 'Super Nintendo Entertainment System' }

      at normalizePlatformName (gateway/services/platformResolver.js:373:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: 'snes', canonical: 'Super Nintendo Entertainment System' }

      at normalizePlatformName (gateway/services/platformResolver.js:373:15)

    console.debug
      [Platform Resolver] Normalized platform filter: { requested: '32x', canonical: 'Sega 32X' }

      at normalizePlatformName (gateway/services/platformResolver.js:373:15)


Test Suites: 7 passed, 7 total
Tests:       45 passed, 45 total
Snapshots:   0 total
Time:        1.391 s, estimated 12 s
Ran all test suites matching /gateway\\tests\\cors.not_configured.spec.js|gateway\\tests\\healthProxy.spec.js|gateway\\tests\\turn_mode_proxy.spec.js|gateway\\tests\\platformResolver.spec.js|gateway\\tests\\dewey_media_resolver.spec.js|gateway\\tests\\sttAdapter.spec.js|gateway\\tests\\tts.dewey_profile.spec.js/i.
Jest did not exit one second after the test run has completed.

'This usually means that there are asynchronous operations that weren't stopped in your tests. Consider running Jest with `--detectOpenHandles` to troubleshoot this issue.
```

### Frontend appliance contract tests

- Status: `PASS`
- Duration: 1.5s
- Command: `npm test -- tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand

(node:17588) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/scorekeeperClient.spec.js
PASS frontend/src/services/__tests__/systemHealthApi.test.js
PASS tests/frontend/deweyMediaUtils.test.js
PASS frontend/src/services/__tests__/ttsClient.test.js
  ● Console

    console.log
      [TTS Client] Module loaded

      at frontend/src/services/ttsClient.js:14:9

    console.log
      [TTS] Speaking: {
        text: 'Robotron is a twin-stick landmark.',
        voice_profile: 'dewey',
        voice_id: undefined,
        model_id: undefined,
        textLength: 34,
        maxDurationMs: null
      }

      at speak (frontend/src/services/ttsClient.js:385:11)

    console.log
      [TTS] Sending request to: http://localhost:8787/api/voice/tts

      at speak (frontend/src/services/ttsClient.js:411:13)

    console.log
      [TTS] Response status: 501 Content-Type: application/json

      at speak (frontend/src/services/ttsClient.js:432:13)

    console.warn
      [TTS] TTS not configured; falling back to browser speech if available { code: 'NOT_CONFIGURED', service: 'tts' }

    [0m [90m 434 |[39m     [36mif[39m (response[33m.[39mstatus [33m===[39m [35m501[39m) {
     [90m 435 |[39m       [36mconst[39m data [33m=[39m [36mawait[39m readTtsErrorPayload(response)
    [31m[1m>[22m[39m[90m 436 |[39m       console[33m.[39mwarn([32m'[TTS] TTS not configured; falling back to browser speech if available'[39m[33m,[39m data)
     [90m     |[39m               [31m[1m^[22m[39m
     [90m 437 |[39m       clearSpeechReservation(speechReservation[33m.[39mtoken[33m,[39m speechReservation[33m.[39mpendingAudio)
     [90m 438 |[39m       [36mreturn[39m speakWithBrowserFallbackOrThrow(
     [90m 439 |[39m         speechText[33m,[39m[0m

      at speak (frontend/src/services/ttsClient.js:436:15)
      at Object.<anonymous> (frontend/src/services/__tests__/ttsClient.test.js:27:5)

PASS frontend/src/services/__tests__/newsClient.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js
PASS tests/frontend/vickyActiveActorContracts.test.js
PASS tests/frontend/cabinetOverviewContracts.test.js
PASS tests/frontend/deweyPanelA1Contracts.test.js

Test Suites: 9 passed, 9 total
Tests:       44 passed, 44 total
Snapshots:   0 total
Time:        0.728 s, estimated 1 s
Ran all test suites matching /tests\\frontend\\cabinetOverviewContracts.test.js|tests\\frontend\\vickyActiveActorContracts.test.js|tests\\frontend\\gunnerApplianceContracts.test.js|tests\\frontend\\deweyMediaUtils.test.js|tests\\frontend\\deweyPanelA1Contracts.test.js|tests\\frontend\\scorekeeperClient.spec.js|frontend\\src\\services\\__tests__\\systemHealthApi.test.js|frontend\\src\\services\\__tests__\\ttsClient.test.js|frontend\\src\\services\\__tests__\\newsClient.test.js/i.
```

### Node TAP source contract tests

- Status: `PASS`
- Duration: 0.1s
- Command: `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js`
- Summary: completed

```text
TAP version 13
# Subtest: Blinky capability actions are executable by the shared sidebar
ok 1 - Blinky capability actions are executable by the shared sidebar
  ---
  duration_ms: 1.4865
  type: 'test'
  ...
# Subtest: LED orientation wizard uses UI-only output-first wording
ok 2 - LED orientation wizard uses UI-only output-first wording
  ---
  duration_ms: 0.7174
  type: 'test'
  ...
# Subtest: LED Device Doctor is wired as a user-triggered repair flow
ok 3 - LED Device Doctor is wired as a user-triggered repair flow
  ---
  duration_ms: 0.6227
  type: 'test'
  ...
# Subtest: Blinky appliance actions use mounted local LED routes and one capability schema
ok 4 - Blinky appliance actions use mounted local LED routes and one capability schema
  ---
  duration_ms: 1.0371
  type: 'test'
  ...
# Subtest: LED client exposes appliance readiness, export sync, and confirmed voice headers
ok 5 - LED client exposes appliance readiness, export sync, and confirmed voice headers
  ---
  duration_ms: 0.2726
  type: 'test'
  ...
# Subtest: LED panel dispatcher handles easy-win appliance capabilities
ok 6 - LED panel dispatcher handles easy-win appliance capabilities
  ---
  duration_ms: 0.3898
  type: 'test'
  ...
# Subtest: Blinky diagnostic proof mode records spoken visual evidence without GUI changes
ok 7 - Blinky diagnostic proof mode records spoken visual evidence without GUI changes
  ---
  duration_ms: 0.789
  type: 'test'
  ...
# Subtest: Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
ok 8 - Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
  ---
  duration_ms: 1.1326
  type: 'test'
  ...
# Subtest: MAME lane imports from shared previewLaneSafety.jsx
ok 9 - MAME lane imports from shared previewLaneSafety.jsx
  ---
  duration_ms: 1.3321
  type: 'test'
  ...
# Subtest: MAME lane does NOT make its own fetch calls
ok 10 - MAME lane does NOT make its own fetch calls
  ---
  duration_ms: 0.1043
  type: 'test'
  ...
# Sub

... output trimmed ...

54 - Chuck panel exposes configure-all preview/apply appliance controls
  ---
  duration_ms: 0.5134
  type: 'test'
  ...
# Subtest: Chuck panel wires profile-game override capability actions separately from controls.json
ok 55 - Chuck panel wires profile-game override capability actions separately from controls.json
  ---
  duration_ms: 0.5215
  type: 'test'
  ...
# Subtest: Chuck panel wires read-only diagnostic input test mode
ok 56 - Chuck panel wires read-only diagnostic input test mode
  ---
  duration_ms: 0.9637
  type: 'test'
  ...
# Subtest: Chuck panel renders the appliance readiness strip before detailed status
ok 57 - Chuck panel renders the appliance readiness strip before detailed status
  ---
  duration_ms: 0.5088
  type: 'test'
  ...
# Subtest: Chuck readiness strip uses read-only readiness and diagnosis endpoints
ok 58 - Chuck readiness strip uses read-only readiness and diagnosis endpoints
  ---
  duration_ms: 0.2256
  type: 'test'
  ...
# Subtest: EngineeringBaySidebar auto-exec support is explicit and optional
ok 59 - EngineeringBaySidebar auto-exec support is explicit and optional
  ---
  duration_ms: 0.1952
  type: 'test'
  ...
# Subtest: Chuck panel passes write props to ALL 6 lanes
ok 60 - Chuck panel passes write props to ALL 6 lanes
  ---
  duration_ms: 0.3896
  type: 'test'
  ...
# Subtest: Flycast Arcade lane documents Chuck/Wizard split boundary
ok 61 - Flycast Arcade lane documents Chuck/Wizard split boundary
  ---
  duration_ms: 0.2312
  type: 'test'
  ...
# Subtest: Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
ok 62 - Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
  ---
  duration_ms: 0.1719
  type: 'test'
  ...
# Subtest: Flycast Arcade lane renders visible boundary alert in UI
ok 63 - Flycast Arcade lane renders visible boundary alert in UI
  ---
  duration_ms: 0.1647
  type: 'test'
  ...
1..63
# tests 63
# suites 0
# pass 63
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 81.9564
```

### Frontend production build

- Status: `PASS`
- Duration: 3.5s
- Command: `npm run build:frontend`
- Summary: completed

```text
> arcade-assistant@1.0.0 build:frontend
> cd frontend && npm run build


> arcade-assistant-frontend@1.0.0 build
> vite build

[36mvite v4.5.14 [32mbuilding for production...[36m[39m
transforming...
[32m✓[39m 208 modules transformed.
rendering chunks...
computing gzip size...
[2mdist/[22m[32mindex.html                                 [39m[1m[2m  1.13 kB[22m[1m[22m[2m │ gzip:  0.56 kB[22m
[2mdist/[22m[35massets/ControllerPanel-2cfd30f0.css        [39m[1m[2m  1.09 kB[22m[1m[22m[2m │ gzip:  0.48 kB[22m
[2mdist/[22m[35massets/ControllerChuckPanel-b3e25ecf.css   [39m[1m[2m  5.35 kB[22m[1m[22m[2m │ gzip:  1.43 kB[22m
[2mdist/[22m[35massets/ContentDisplayManager-889766a1.css  [39m[1m[2m  9.71 kB[22m[1m[22m[2m │ gzip:  2.49 kB[22m
[2mdist/[22m[35massets/EngineeringBaySidebar-de77b8d4.css  [39m[1m[2m 13.92 kB[22m[1m[22m[2m │ gzip:  3.22 kB[22m
[2mdist/[22m[35massets/VoicePanel-2c21cc89.css             [39m[1m[2m 14.14 kB[22m[1m[22m[2m │ gzip:  3.12 kB[22m
[2mdist/[22m[35massets/LEDBlinkyPanelWrapper-f25cdda5.css  [39m[1m[2m 16.14 kB[22m[1m[22m[2m │ gzip:  3.72 kB[22m
[2mdist/[22m[35massets/SystemHealthPanel-e12be45b.css      [39m[1m[2m 20.45 kB[22m[1m[22m[2m │ gzip:  3.83 kB[22m
[2mdist/[22m[35massets/GunnerPanel-bda5f8c8.css            [39m[1m[2m 23.00 kB[22m[1m[22m[2m │ gzip:  4.55 kB[22m
[2mdist/[22m[35massets/LaunchBoxPanel-8a569b04.css         [39m[1m[2m 26.48 kB[22m[1m[22m[2m │ gzip:  5.36 kB[22m
[2mdist/[22m[35massets/ScoreKeeperPanel-a383c386.css       [39m[1m[2m 34.77 kB[22m[1m[22m[2m │ gzip:  6.06 kB[22m
[2mdist/[22m[35massets/ControllerChuckPanel-d3b45f81.css   [39m[1m[2m 49.28 kB[22m[1m[22m[2m │ gzip:  9.63 kB[22m
[2mdist/[22m[35massets/DeweyPanel-3f3229e7.css             [39m[1m[2m 56.06 kB[22m[1m[22m[2m │ gzip: 10.09 kB[22m
[2mdist/[22m[35massets/ConsoleWizardPanel-b6dc2f48.css     [39m[1m[2m 64.65 kB[22m[1

... output trimmed ...

ttsClient-a905d030.js               [39m[1m[2m 10.82 kB[22m[1m[22m[2m │ gzip:  3.81 kB[22m
[2mdist/[22m[36massets/Assistants-0ef02b08.js              [39m[1m[2m 12.32 kB[22m[1m[22m[2m │ gzip:  2.88 kB[22m
[2mdist/[22m[36massets/index-6bc2670b.js                   [39m[1m[2m 15.26 kB[22m[1m[22m[2m │ gzip:  5.36 kB[22m
[2mdist/[22m[36massets/ContentDisplayManager-aea88da1.js   [39m[1m[2m 20.26 kB[22m[1m[22m[2m │ gzip:  4.73 kB[22m
[2mdist/[22m[36massets/router-d232bbb8.js                  [39m[1m[2m 21.57 kB[22m[1m[22m[2m │ gzip:  8.01 kB[22m
[2mdist/[22m[36massets/EngineeringBaySidebar-eceb1e81.js   [39m[1m[2m 25.17 kB[22m[1m[22m[2m │ gzip:  8.07 kB[22m
[2mdist/[22m[36massets/GunnerPanel-5007d361.js             [39m[1m[2m 26.02 kB[22m[1m[22m[2m │ gzip:  7.75 kB[22m
[2mdist/[22m[36massets/VoicePanel-48003d99.js              [39m[1m[2m 43.57 kB[22m[1m[22m[2m │ gzip: 13.47 kB[22m
[2mdist/[22m[36massets/SystemHealthPanel-095b5468.js       [39m[1m[2m 45.61 kB[22m[1m[22m[2m │ gzip: 13.04 kB[22m
[2mdist/[22m[36massets/ControllerChuckPanel-859cf9a8.js    [39m[1m[2m 84.38 kB[22m[1m[22m[2m │ gzip: 21.46 kB[22m
[2mdist/[22m[36massets/ScoreKeeperPanel-22f84588.js        [39m[1m[2m 88.47 kB[22m[1m[22m[2m │ gzip: 23.40 kB[22m
[2mdist/[22m[36massets/DeweyPanel-5d85ef05.js              [39m[1m[2m 89.27 kB[22m[1m[22m[2m │ gzip: 27.18 kB[22m
[2mdist/[22m[36massets/LaunchBoxPanel-f9b9e347.js          [39m[1m[2m 93.41 kB[22m[1m[22m[2m │ gzip: 28.37 kB[22m
[2mdist/[22m[36massets/react-vendor-a836bac0.js            [39m[1m[2m142.24 kB[22m[1m[22m[2m │ gzip: 45.59 kB[22m
[2mdist/[22m[36massets/LEDBlinkyPanelWrapper-6973e58b.js   [39m[1m[2m161.75 kB[22m[1m[22m[2m │ gzip: 38.88 kB[22m
[2mdist/[22m[36massets/ConsoleWizardPanel-bed84896.js      [39m[1m[2m322.41 kB[22m[1m[22m[2m │ gzip: 72.45 kB[22m
[32m✓ built in 2.77s[39m
```

## Git Status

### Initial

```text
## codex/appliance-readiness-2026-06-08
 M backend/constants/sanctioned_paths.py
 M backend/routers/console_wizard.py
 M backend/services/blinky_constitution.py
 M backend/tests/test_blinky_constitution.py
 M backend/tests/test_canonical_to_cemu_profile_preview.py
 M backend/tests/test_canonical_to_retroarch_preview.py
 M backend/tests/test_cemu_controller_config.py
 M backend/tests/test_cemu_controller_config_apply.py
 M backend/tests/test_cemu_controller_config_apply_plan.py
 M backend/tests/test_cemu_controller_config_backup.py
 M backend/tests/test_cemu_controller_config_backup_list.py
 M backend/tests/test_cemu_controller_config_parser.py
 M backend/tests/test_cemu_controller_config_preview.py
 M backend/tests/test_cemu_controller_config_restore.py
 M backend/tests/test_cemu_environmental_proof.py
 M backend/tests/test_console_gamepad_canonical.py
 M backend/tests/test_console_wizard_cemu_apply_plan_route.py
 M backend/tests/test_console_wizard_cemu_apply_route.py
 M backend/tests/test_console_wizard_cemu_backup_create_route.py
 M backend/tests/test_console_wizard_cemu_backups_route.py
 M backend/tests/test_console_wizard_cemu_preview_route.py
 M backend/tests/test_console_wizard_cemu_proposed_config_route.py
 M backend/tests/test_console_wizard_cemu_restore_route.py
 M backend/tests/test_dolphin_controller_config.py
 M backend/tests/test_dolphin_controller_config_apply.py
 M backend/tests/test_dolphin_controller_config_backup.py
 M backend/tests/test_dolphin_controller_config_parser.py
 M backend/tests/test_dolphin_controller_config_preview.py
 M backend/tests/test_dolphin_controller_config_renderer.py
 M backend/tests/test_dolphin_controller_config_restore.py
 M backend/tests/test_dolphin_controller_config_routes.py
 D frontend/dist/assets/Assistants-1d035995.js
 D frontend/dist/assets/CabinetHighScoresPanel-3f748964.js
 D frontend/dist/assets/ConsoleWizardPanel-b9395836.js
 D frontend/dist/assets/ContentDisplayManager-8afa6558.js
 D frontend/dist/assets/ControllerChuckPanel-73050581.js
 D frontend/dist/assets/ControllerChuckPanel-963ea126.js
 D frontend/dist/assets/ControllerPanel-f4bcdb90.js
 D frontend/dist/assets/DeweyPanel-2e975f37.js
 D frontend/dist/assets/EngineeringBaySidebar-00fa184f.js
 D frontend/dist/assets/GunnerPanel-10341091.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-050471a7.js
 D frontend/dist/assets/LaunchBoxPanel-ce02ce05.js
 D frontend/dist/assets/MarqueeDisplay-4f29f0a9.js
 D frontend/dist/assets/MarqueeDisplayV2-838165ee.js
 D frontend/dist/assets/MarqueeMedia-08f27d8b.js
 D frontend/dist/assets/MarqueeText-c0d1f55d.js
 D frontend/dist/assets/ScoreKeeperPanel-292fdeec.js
 D frontend/dist/assets/SystemHealthPanel-fb2a12d0.js
 D frontend/dist/assets/VoicePanel-0a2244a6.js
 D frontend/dist/assets/index-01df518e.js
 D frontend/dist/assets/ttsClient-6f81ab60.js
 D frontend/dist/assets/useGemSpeech-49fb3910.js
 M frontend/dist/index.html
 M frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js
 M frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/services/ledBlinkyClient.js
 M gateway/gems/aa-blinky/ledwiz_driver.js
 M gateway/gems/aa-lora/conversation_engine.js
 M gateway/server.js
 M gateway/tests/launchbox_ai.compat.spec.js
 M gateway/tests/spa_shell.spec.js
 M gateway/ws/audio.js
 M gateway/ws/identity.js
?? docs/preflight/2026-06-08/appliance-preflight-173123.md
?? frontend/dist/assets/Assistants-0ef02b08.js
?? frontend/dist/assets/CabinetHighScoresPanel-6017b981.js
?? frontend/dist/assets/ConsoleWizardPanel-bed84896.js
?? frontend/dist/assets/ContentDisplayManager-aea88da1.js
?? frontend/dist/assets/ControllerChuckPanel-859cf9a8.js
?? frontend/dist/assets/ControllerChuckPanel-a5dc82b8.js
?? frontend/dist/assets/ControllerPanel-ce47f720.js
?? frontend/dist/assets/DeweyPanel-5d85ef05.js
?? frontend/dist/assets/EngineeringBaySidebar-eceb1e81.js
?? frontend/dist/assets/GunnerPanel-5007d361.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-6973e58b.js
?? frontend/dist/assets/LaunchBoxPanel-f9b9e347.js
?? frontend/dist/assets/MarqueeDisplay-21c390e0.js
?? frontend/dist/assets/MarqueeDisplayV2-6ca2394b.js
?? frontend/dist/assets/MarqueeMedia-3fa045e1.js
?? frontend/dist/assets/MarqueeText-713730c6.js
?? frontend/dist/assets/ScoreKeeperPanel-22f84588.js
?? frontend/dist/assets/SystemHealthPanel-095b5468.js
?? frontend/dist/assets/VoicePanel-48003d99.js
?? frontend/dist/assets/index-6bc2670b.js
?? frontend/dist/assets/ttsClient-a905d030.js
?? frontend/dist/assets/useGemSpeech-d6203e53.js
?? frontend/src/panels/launchbox/launchResultMessaging.js
?? frontend/src/panels/launchbox/launchSelectionIntent.js
?? frontend/src/panels/launchbox/pacManArcadeIntent.js
?? tests/frontend/launchboxLaunchResultMessaging.test.js
?? tests/frontend/launchboxPacManArcadeIntent.test.js
?? tests/frontend/launchboxPendingLaunchAffirmation.test.js
```

### Final

```text
## codex/appliance-readiness-2026-06-08
 M backend/constants/sanctioned_paths.py
 M backend/routers/console_wizard.py
 M backend/services/blinky_constitution.py
 M backend/tests/test_blinky_constitution.py
 M backend/tests/test_canonical_to_cemu_profile_preview.py
 M backend/tests/test_canonical_to_retroarch_preview.py
 M backend/tests/test_cemu_controller_config.py
 M backend/tests/test_cemu_controller_config_apply.py
 M backend/tests/test_cemu_controller_config_apply_plan.py
 M backend/tests/test_cemu_controller_config_backup.py
 M backend/tests/test_cemu_controller_config_backup_list.py
 M backend/tests/test_cemu_controller_config_parser.py
 M backend/tests/test_cemu_controller_config_preview.py
 M backend/tests/test_cemu_controller_config_restore.py
 M backend/tests/test_cemu_environmental_proof.py
 M backend/tests/test_console_gamepad_canonical.py
 M backend/tests/test_console_wizard_cemu_apply_plan_route.py
 M backend/tests/test_console_wizard_cemu_apply_route.py
 M backend/tests/test_console_wizard_cemu_backup_create_route.py
 M backend/tests/test_console_wizard_cemu_backups_route.py
 M backend/tests/test_console_wizard_cemu_preview_route.py
 M backend/tests/test_console_wizard_cemu_proposed_config_route.py
 M backend/tests/test_console_wizard_cemu_restore_route.py
 M backend/tests/test_dolphin_controller_config.py
 M backend/tests/test_dolphin_controller_config_apply.py
 M backend/tests/test_dolphin_controller_config_backup.py
 M backend/tests/test_dolphin_controller_config_parser.py
 M backend/tests/test_dolphin_controller_config_preview.py
 M backend/tests/test_dolphin_controller_config_renderer.py
 M backend/tests/test_dolphin_controller_config_restore.py
 M backend/tests/test_dolphin_controller_config_routes.py
 D frontend/dist/assets/Assistants-1d035995.js
 D frontend/dist/assets/CabinetHighScoresPanel-3f748964.js
 D frontend/dist/assets/ConsoleWizardPanel-b9395836.js
 D frontend/dist/assets/ContentDisplayManager-8afa6558.js
 D frontend/dist/assets/ControllerChuckPanel-73050581.js
 D frontend/dist/assets/ControllerChuckPanel-963ea126.js
 D frontend/dist/assets/ControllerPanel-f4bcdb90.js
 D frontend/dist/assets/DeweyPanel-2e975f37.js
 D frontend/dist/assets/EngineeringBaySidebar-00fa184f.js
 D frontend/dist/assets/GunnerPanel-10341091.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-050471a7.js
 D frontend/dist/assets/LaunchBoxPanel-ce02ce05.js
 D frontend/dist/assets/MarqueeDisplay-4f29f0a9.js
 D frontend/dist/assets/MarqueeDisplayV2-838165ee.js
 D frontend/dist/assets/MarqueeMedia-08f27d8b.js
 D frontend/dist/assets/MarqueeText-c0d1f55d.js
 D frontend/dist/assets/ScoreKeeperPanel-292fdeec.js
 D frontend/dist/assets/SystemHealthPanel-fb2a12d0.js
 D frontend/dist/assets/VoicePanel-0a2244a6.js
 D frontend/dist/assets/index-01df518e.js
 D frontend/dist/assets/ttsClient-6f81ab60.js
 D frontend/dist/assets/useGemSpeech-49fb3910.js
 M frontend/dist/index.html
 M frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js
 M frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/services/ledBlinkyClient.js
 M gateway/gems/aa-blinky/ledwiz_driver.js
 M gateway/gems/aa-lora/conversation_engine.js
 M gateway/server.js
 M gateway/tests/launchbox_ai.compat.spec.js
 M gateway/tests/spa_shell.spec.js
 M gateway/ws/audio.js
 M gateway/ws/identity.js
?? docs/preflight/2026-06-08/appliance-preflight-173123.md
?? docs/preflight/2026-06-08/appliance-preflight-173413.md
?? frontend/dist/assets/Assistants-0ef02b08.js
?? frontend/dist/assets/CabinetHighScoresPanel-6017b981.js
?? frontend/dist/assets/ConsoleWizardPanel-bed84896.js
?? frontend/dist/assets/ContentDisplayManager-aea88da1.js
?? frontend/dist/assets/ControllerChuckPanel-859cf9a8.js
?? frontend/dist/assets/ControllerChuckPanel-a5dc82b8.js
?? frontend/dist/assets/ControllerPanel-ce47f720.js
?? frontend/dist/assets/DeweyPanel-5d85ef05.js
?? frontend/dist/assets/EngineeringBaySidebar-eceb1e81.js
?? frontend/dist/assets/GunnerPanel-5007d361.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-6973e58b.js
?? frontend/dist/assets/LaunchBoxPanel-f9b9e347.js
?? frontend/dist/assets/MarqueeDisplay-21c390e0.js
?? frontend/dist/assets/MarqueeDisplayV2-6ca2394b.js
?? frontend/dist/assets/MarqueeMedia-3fa045e1.js
?? frontend/dist/assets/MarqueeText-713730c6.js
?? frontend/dist/assets/ScoreKeeperPanel-22f84588.js
?? frontend/dist/assets/SystemHealthPanel-095b5468.js
?? frontend/dist/assets/VoicePanel-48003d99.js
?? frontend/dist/assets/index-6bc2670b.js
?? frontend/dist/assets/ttsClient-a905d030.js
?? frontend/dist/assets/useGemSpeech-d6203e53.js
?? frontend/src/panels/launchbox/launchResultMessaging.js
?? frontend/src/panels/launchbox/launchSelectionIntent.js
?? frontend/src/panels/launchbox/pacManArcadeIntent.js
?? tests/frontend/launchboxLaunchResultMessaging.test.js
?? tests/frontend/launchboxPacManArcadeIntent.test.js
?? tests/frontend/launchboxPendingLaunchAffirmation.test.js
```

## Generated Artifacts

- docs/preflight/2026-06-08/appliance-preflight-173413.md
- frontend/dist/
