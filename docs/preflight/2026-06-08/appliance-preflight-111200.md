# Arcade Assistant Appliance Preflight - 2026-06-08 11:12:00

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `b5b7e6e`
**Report:** `docs/preflight/2026-06-08/appliance-preflight-111200.md`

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

- .env.production: contains a public/read-only Supabase-style JWT; review before cloning

## Checks

### Git whitespace check

- Status: `PASS`
- Duration: 0.1s
- Command: `git diff --check`
- Summary: completed

```text
warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of '.gitignore', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'ROLLING_LOG.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/data/known_encoders.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/requirements.txt', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/chuck_hardware.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/console_wizard.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/dewey.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/dewey_chat.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/hotkey.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/scorekeeper.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/tts.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/cabinet_overview_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/cabinet_registration.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/dewey/trivia_generator.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/drive_a_ai_client.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/game_lifecy

... output trimmed ...

y/tests/launchbox_ai.compat.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/spa_shell.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/startup_manager.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/utils/driveDetection.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'register_cabinet.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/arcade_launcher_agent.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'start-aa.bat', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/anthropic-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/elevenlabs-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/gemini-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/register_device/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/send_command/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/sign_url/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/frontend/scorekeeperClient.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/test_preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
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
292 passed, 23 warnings in 6.55s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 32.1s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:33076) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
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
      [LaunchBox Index] ✅ Ready — 2 games indexed from 1 platforms in 357ms

      at initIndex (gateway/services/launchboxIndex.js:779:11)

    console.log
      [LaunchBox Index]    Arcade MAME: 2 games

      at initIndex (gateway/services/launchboxIndex.js:789:13)

    console.log
      [La

... output trimmed ...

AME)

      at extractSubjectMatch (gateway/services/launchboxIndex.js:959:17)

PASS gateway/tests/cors.not_configured.spec.js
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

PASS gateway/tests/sttAdapter.spec.js

Test Suites: 7 passed, 7 total
Tests:       45 passed, 45 total
Snapshots:   0 total
Time:        1.48 s, estimated 6 s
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

(node:36160) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/scorekeeperClient.spec.js
PASS tests/frontend/vickyActiveActorContracts.test.js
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

PASS frontend/src/services/__tests__/systemHealthApi.test.js
PASS tests/frontend/cabinetOverviewContracts.test.js
PASS frontend/src/services/__tests__/newsClient.test.js
PASS tests/frontend/deweyPanelA1Contracts.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js

Test Suites: 9 passed, 9 total
Tests:       44 passed, 44 total
Snapshots:   0 total
Time:        0.735 s, estimated 1 s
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
  duration_ms: 1.6474
  type: 'test'
  ...
# Subtest: LED orientation wizard uses UI-only output-first wording
ok 2 - LED orientation wizard uses UI-only output-first wording
  ---
  duration_ms: 0.7896
  type: 'test'
  ...
# Subtest: LED Device Doctor is wired as a user-triggered repair flow
ok 3 - LED Device Doctor is wired as a user-triggered repair flow
  ---
  duration_ms: 0.6746
  type: 'test'
  ...
# Subtest: Blinky appliance actions use mounted local LED routes and one capability schema
ok 4 - Blinky appliance actions use mounted local LED routes and one capability schema
  ---
  duration_ms: 1.0212
  type: 'test'
  ...
# Subtest: LED client exposes appliance readiness, export sync, and confirmed voice headers
ok 5 - LED client exposes appliance readiness, export sync, and confirmed voice headers
  ---
  duration_ms: 0.2894
  type: 'test'
  ...
# Subtest: LED panel dispatcher handles easy-win appliance capabilities
ok 6 - LED panel dispatcher handles easy-win appliance capabilities
  ---
  duration_ms: 0.3955
  type: 'test'
  ...
# Subtest: Blinky diagnostic proof mode records spoken visual evidence without GUI changes
ok 7 - Blinky diagnostic proof mode records spoken visual evidence without GUI changes
  ---
  duration_ms: 0.8515
  type: 'test'
  ...
# Subtest: Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
ok 8 - Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
  ---
  duration_ms: 1.5175
  type: 'test'
  ...
# Subtest: MAME lane imports from shared previewLaneSafety.jsx
ok 9 - MAME lane imports from shared previewLaneSafety.jsx
  ---
  duration_ms: 1.7421
  type: 'test'
  ...
# Subtest: MAME lane does NOT make its own fetch calls
ok 10 - MAME lane does NOT make its own fetch calls
  ---
  duration_ms: 0.1147
  type: 'test'
  ...
# Su

... output trimmed ...

54 - Chuck panel exposes configure-all preview/apply appliance controls
  ---
  duration_ms: 0.3654
  type: 'test'
  ...
# Subtest: Chuck panel wires profile-game override capability actions separately from controls.json
ok 55 - Chuck panel wires profile-game override capability actions separately from controls.json
  ---
  duration_ms: 0.3356
  type: 'test'
  ...
# Subtest: Chuck panel wires read-only diagnostic input test mode
ok 56 - Chuck panel wires read-only diagnostic input test mode
  ---
  duration_ms: 0.9698
  type: 'test'
  ...
# Subtest: Chuck panel renders the appliance readiness strip before detailed status
ok 57 - Chuck panel renders the appliance readiness strip before detailed status
  ---
  duration_ms: 0.506
  type: 'test'
  ...
# Subtest: Chuck readiness strip uses read-only readiness and diagnosis endpoints
ok 58 - Chuck readiness strip uses read-only readiness and diagnosis endpoints
  ---
  duration_ms: 0.2406
  type: 'test'
  ...
# Subtest: EngineeringBaySidebar auto-exec support is explicit and optional
ok 59 - EngineeringBaySidebar auto-exec support is explicit and optional
  ---
  duration_ms: 0.2263
  type: 'test'
  ...
# Subtest: Chuck panel passes write props to ALL 6 lanes
ok 60 - Chuck panel passes write props to ALL 6 lanes
  ---
  duration_ms: 0.4274
  type: 'test'
  ...
# Subtest: Flycast Arcade lane documents Chuck/Wizard split boundary
ok 61 - Flycast Arcade lane documents Chuck/Wizard split boundary
  ---
  duration_ms: 0.1945
  type: 'test'
  ...
# Subtest: Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
ok 62 - Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
  ---
  duration_ms: 0.1652
  type: 'test'
  ...
# Subtest: Flycast Arcade lane renders visible boundary alert in UI
ok 63 - Flycast Arcade lane renders visible boundary alert in UI
  ---
  duration_ms: 0.1692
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
# duration_ms 83.7063
```

### Frontend production build

- Status: `PASS`
- Duration: 2.9s
- Command: `npm run build:frontend`
- Summary: completed

```text
> arcade-assistant@1.0.0 build:frontend
> cd frontend && npm run build


> arcade-assistant-frontend@1.0.0 build
> vite build

[36mvite v4.5.14 [32mbuilding for production...[36m[39m
transforming...
[32m✓[39m 205 modules transformed.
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

ttsClient-6f81ab60.js               [39m[1m[2m 10.82 kB[22m[1m[22m[2m │ gzip:  3.81 kB[22m
[2mdist/[22m[36massets/Assistants-1d035995.js              [39m[1m[2m 12.32 kB[22m[1m[22m[2m │ gzip:  2.87 kB[22m
[2mdist/[22m[36massets/index-01df518e.js                   [39m[1m[2m 15.26 kB[22m[1m[22m[2m │ gzip:  5.36 kB[22m
[2mdist/[22m[36massets/ContentDisplayManager-8afa6558.js   [39m[1m[2m 20.26 kB[22m[1m[22m[2m │ gzip:  4.73 kB[22m
[2mdist/[22m[36massets/router-d232bbb8.js                  [39m[1m[2m 21.57 kB[22m[1m[22m[2m │ gzip:  8.01 kB[22m
[2mdist/[22m[36massets/EngineeringBaySidebar-00fa184f.js   [39m[1m[2m 25.17 kB[22m[1m[22m[2m │ gzip:  8.07 kB[22m
[2mdist/[22m[36massets/GunnerPanel-10341091.js             [39m[1m[2m 26.02 kB[22m[1m[22m[2m │ gzip:  7.75 kB[22m
[2mdist/[22m[36massets/VoicePanel-0a2244a6.js              [39m[1m[2m 43.57 kB[22m[1m[22m[2m │ gzip: 13.47 kB[22m
[2mdist/[22m[36massets/SystemHealthPanel-fb2a12d0.js       [39m[1m[2m 45.61 kB[22m[1m[22m[2m │ gzip: 13.04 kB[22m
[2mdist/[22m[36massets/ControllerChuckPanel-963ea126.js    [39m[1m[2m 84.38 kB[22m[1m[22m[2m │ gzip: 21.46 kB[22m
[2mdist/[22m[36massets/ScoreKeeperPanel-292fdeec.js        [39m[1m[2m 88.47 kB[22m[1m[22m[2m │ gzip: 23.40 kB[22m
[2mdist/[22m[36massets/DeweyPanel-2e975f37.js              [39m[1m[2m 89.27 kB[22m[1m[22m[2m │ gzip: 27.17 kB[22m
[2mdist/[22m[36massets/LaunchBoxPanel-ce02ce05.js          [39m[1m[2m 90.75 kB[22m[1m[22m[2m │ gzip: 27.64 kB[22m
[2mdist/[22m[36massets/react-vendor-a836bac0.js            [39m[1m[2m142.24 kB[22m[1m[22m[2m │ gzip: 45.59 kB[22m
[2mdist/[22m[36massets/LEDBlinkyPanelWrapper-050471a7.js   [39m[1m[2m161.76 kB[22m[1m[22m[2m │ gzip: 38.88 kB[22m
[2mdist/[22m[36massets/ConsoleWizardPanel-b9395836.js      [39m[1m[2m322.41 kB[22m[1m[22m[2m │ gzip: 72.45 kB[22m
[32m✓ built in 2.12s[39m
```

## Git Status

### Initial

```text
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04 [ahead 8]
 D .aa/state/wiz/canonical_configs/atari_2600.cfg
 D .aa/state/wiz/canonical_configs/atari_jaguar.cfg
 D .aa/state/wiz/canonical_configs/atari_lynx.cfg
 D .aa/state/wiz/canonical_configs/nec_turbografx-16.cfg
 D .aa/state/wiz/canonical_configs/nintendo_entertainment_system.cfg
 D .aa/state/wiz/canonical_configs/nintendo_game_boy.cfg
 D .aa/state/wiz/canonical_configs/nintendo_game_boy_advance.cfg
 D .aa/state/wiz/canonical_configs/sega_32x.cfg
 D .aa/state/wiz/canonical_configs/sega_genesis.cfg
 D .aa/state/wiz/canonical_configs/sony_playstation.cfg
 D .aa/state/wiz/canonical_configs/super_nintendo_entertainment_system.cfg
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
 M frontend/src/panels/system-health/SystemHealthPanel.jsx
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
 M scripts/arcade_launcher_agent.py
 M scripts/preflight_appliance.py
 M start-aa.bat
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
?? docs/release-candidate/2026-06-08/
?? docs/release-readiness/
?? frontend/dist/assets/Assistants-1d035995.js
?? frontend/dist/assets/CabinetHighScoresPanel-3f748964.js
?? frontend/dist/assets/ConsoleWizardPanel-b9395836.js
?? frontend/dist/assets/ContentDisplayManager-8afa6558.js
?? frontend/dist/assets/ControllerChuckPanel-73050581.js
?? frontend/dist/assets/ControllerChuckPanel-963ea126.js
?? frontend/dist/assets/ControllerPanel-f4bcdb90.js
?? frontend/dist/assets/DeweyPanel-2e975f37.js
?? frontend/dist/assets/EngineeringBaySidebar-00fa184f.js
?? frontend/dist/assets/GunnerPanel-10341091.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-050471a7.js
?? frontend/dist/assets/LaunchBoxPanel-8a569b04.css
?? frontend/dist/assets/LaunchBoxPanel-ce02ce05.js
?? frontend/dist/assets/MarqueeDisplay-4f29f0a9.js
?? frontend/dist/assets/MarqueeDisplayV2-838165ee.js
?? frontend/dist/assets/MarqueeMedia-08f27d8b.js
?? frontend/dist/assets/MarqueeText-c0d1f55d.js
?? frontend/dist/assets/ScoreKeeperPanel-292fdeec.js
?? frontend/dist/assets/SystemHealthPanel-fb2a12d0.js
?? frontend/dist/assets/VoicePanel-0a2244a6.js
?? frontend/dist/assets/index-01df518e.js
?? frontend/dist/assets/ttsClient-6f81ab60.js
?? frontend/dist/assets/useGemSpeech-49fb3910.js
?? gateway/tests/supabaseProxyAuth.spec.js
?? scripts/check_launcher_agent.py
?? supabase/functions/_shared/
?? tests/test_launcher_agent_check.py
```

### Final

```text
## codex/git-discipline-2026-06-04...jules/codex/git-discipline-2026-06-04 [ahead 8]
 D .aa/state/wiz/canonical_configs/atari_2600.cfg
 D .aa/state/wiz/canonical_configs/atari_jaguar.cfg
 D .aa/state/wiz/canonical_configs/atari_lynx.cfg
 D .aa/state/wiz/canonical_configs/nec_turbografx-16.cfg
 D .aa/state/wiz/canonical_configs/nintendo_entertainment_system.cfg
 D .aa/state/wiz/canonical_configs/nintendo_game_boy.cfg
 D .aa/state/wiz/canonical_configs/nintendo_game_boy_advance.cfg
 D .aa/state/wiz/canonical_configs/sega_32x.cfg
 D .aa/state/wiz/canonical_configs/sega_genesis.cfg
 D .aa/state/wiz/canonical_configs/sony_playstation.cfg
 D .aa/state/wiz/canonical_configs/super_nintendo_entertainment_system.cfg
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
 M frontend/src/panels/system-health/SystemHealthPanel.jsx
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
 M scripts/arcade_launcher_agent.py
 M scripts/preflight_appliance.py
 M start-aa.bat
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
?? docs/release-candidate/2026-06-08/
?? docs/release-readiness/
?? frontend/dist/assets/Assistants-1d035995.js
?? frontend/dist/assets/CabinetHighScoresPanel-3f748964.js
?? frontend/dist/assets/ConsoleWizardPanel-b9395836.js
?? frontend/dist/assets/ContentDisplayManager-8afa6558.js
?? frontend/dist/assets/ControllerChuckPanel-73050581.js
?? frontend/dist/assets/ControllerChuckPanel-963ea126.js
?? frontend/dist/assets/ControllerPanel-f4bcdb90.js
?? frontend/dist/assets/DeweyPanel-2e975f37.js
?? frontend/dist/assets/EngineeringBaySidebar-00fa184f.js
?? frontend/dist/assets/GunnerPanel-10341091.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-050471a7.js
?? frontend/dist/assets/LaunchBoxPanel-8a569b04.css
?? frontend/dist/assets/LaunchBoxPanel-ce02ce05.js
?? frontend/dist/assets/MarqueeDisplay-4f29f0a9.js
?? frontend/dist/assets/MarqueeDisplayV2-838165ee.js
?? frontend/dist/assets/MarqueeMedia-08f27d8b.js
?? frontend/dist/assets/MarqueeText-c0d1f55d.js
?? frontend/dist/assets/ScoreKeeperPanel-292fdeec.js
?? frontend/dist/assets/SystemHealthPanel-fb2a12d0.js
?? frontend/dist/assets/VoicePanel-0a2244a6.js
?? frontend/dist/assets/index-01df518e.js
?? frontend/dist/assets/ttsClient-6f81ab60.js
?? frontend/dist/assets/useGemSpeech-49fb3910.js
?? gateway/tests/supabaseProxyAuth.spec.js
?? scripts/check_launcher_agent.py
?? supabase/functions/_shared/
?? tests/test_launcher_agent_check.py
```

## Generated Artifacts

- docs/preflight/2026-06-08/appliance-preflight-111200.md
- frontend/dist/
