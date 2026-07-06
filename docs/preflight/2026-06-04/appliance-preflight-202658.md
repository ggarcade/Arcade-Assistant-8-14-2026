# Arcade Assistant Appliance Preflight - 2026-06-04 20:26:58

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `d3cbceb`
**Report:** `docs/preflight/2026-06-04/appliance-preflight-202658.md`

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
- Duration: 0.5s
- Command: `git diff --check`
- Summary: completed

```text
warning: in the working copy of 'backend/services/cabinet_overview_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/tests/test_cabinet_overview_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/panels/system-health/SystemHealthPanel.jsx', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/panels/system-health/docContextAssembler.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/panels/system-health/system-health.css', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'package.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/frontend/cabinetOverviewContracts.test.js', LF will be replaced by CRLF the next time Git touches it
```

### Git staged whitespace check

- Status: `PASS`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: completed

### Backend appliance safety tests

- Status: `PASS`
- Duration: 8.9s
- Command: `python -m pytest backend/tests/test_cabinet_security_static.py backend/tests/test_no_pipe_agent_routing.py backend/tests/test_doc_constitution.py backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_cabinet_overview_service.py backend/tests/test_profile_active_actor_routes.py backend/tests/test_profile_state_service.py backend/tests/test_tendency_vicky_guards.py backend/tests/test_vicky_constitution.py backend/tests/test_vicky_readiness_routes.py backend/tests/test_sam_constitution.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_active_arcade_session.py backend/tests/test_sam_player_context.py backend/tests/test_gunner_constitution.py backend/tests/test_gunner_routes_appliance.py backend/tests/test_gunner_readiness_service.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_chuck_readiness_service.py backend/tests/test_chuck_readiness_routes.py backend/tests/test_wiz_constitution.py backend/tests/test_blinky_constitution.py backend/tests/test_lora_constitution.py tests/test_preflight_appliance.py tests/test_release_candidate_check.py -q`
- Summary: completed

```text
........................................................................ [ 25%]
........................................................................ [ 51%]
........................................................................ [ 76%]
..................................................................       [100%]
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
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\models.py:102: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are d

... output trimmed ...

py:69: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('mode')

backend\services\scorekeeper\service.py:81
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:81: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('rating_variant')

backend\services\scorekeeper\service.py:90
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:90: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('bracket_size', pre=True, always=True)

backend\services\scorekeeper\service.py:158
  W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\scorekeeper\service.py:158: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
    @validator('score_a')

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
282 passed, 23 warnings in 7.92s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 31.4s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:39960) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS gateway/tests/cors.not_configured.spec.js
PASS gateway/tests/turn_mode_proxy.spec.js
  ● Console

    console.log
      [LaunchBox Proxy] POST /api/launchbox/launch/game-1 → http://fastapi.test/api/launchbox/launch/game-1

      at gateway/routes/launchboxProxy.js:242:13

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

      at gateway/routes/tts.js:89:11

    console.log
      [TTS Route] Request received: {
        body: {
          text: 'The cabinet art is part of the story.',
          voice_profile: 'dewey'
        },
        headers: undefined
      }

      at gateway/routes/tts.js:89:11

PASS gateway/tests/healthProxy.spec.js
PASS gateway/tests/dewey_media_resolver.spec.js
  ● Console

    console.log
      [LaunchBox Index] Video snap manifest ready - 1 files across 1 platforms

      at buildVideoManifest (gateway/services/launchboxIndex.js:340:13)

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


Test Suites: 6 passed, 6 total
Tests:       37 passed, 37 total
Snapshots:   0 total
Time:        1.038 s, estimated 6 s
Ran all test suites matching /gateway\\tests\\cors.not_configured.spec.js|gateway\\tests\\healthProxy.spec.js|gateway\\tests\\turn_mode_proxy.spec.js|gateway\\tests\\platformResolver.spec.js|gateway\\tests\\dewey_media_resolver.spec.js|gateway\\tests\\tts.dewey_profile.spec.js/i.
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

(node:37184) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/cabinetOverviewContracts.test.js
PASS tests/frontend/scorekeeperClient.spec.js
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

PASS tests/frontend/deweyMediaUtils.test.js
PASS tests/frontend/vickyActiveActorContracts.test.js
PASS frontend/src/services/__tests__/newsClient.test.js
PASS frontend/src/services/__tests__/systemHealthApi.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js
PASS tests/frontend/deweyPanelA1Contracts.test.js

Test Suites: 9 passed, 9 total
Tests:       43 passed, 43 total
Snapshots:   0 total
Time:        0.764 s, estimated 1 s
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
  duration_ms: 1.6431
  type: 'test'
  ...
# Subtest: LED orientation wizard uses UI-only output-first wording
ok 2 - LED orientation wizard uses UI-only output-first wording
  ---
  duration_ms: 0.7651
  type: 'test'
  ...
# Subtest: LED Device Doctor is wired as a user-triggered repair flow
ok 3 - LED Device Doctor is wired as a user-triggered repair flow
  ---
  duration_ms: 0.6722
  type: 'test'
  ...
# Subtest: Blinky appliance actions use mounted local LED routes and one capability schema
ok 4 - Blinky appliance actions use mounted local LED routes and one capability schema
  ---
  duration_ms: 1.154
  type: 'test'
  ...
# Subtest: LED client exposes appliance readiness, export sync, and confirmed voice headers
ok 5 - LED client exposes appliance readiness, export sync, and confirmed voice headers
  ---
  duration_ms: 0.2687
  type: 'test'
  ...
# Subtest: LED panel dispatcher handles easy-win appliance capabilities
ok 6 - LED panel dispatcher handles easy-win appliance capabilities
  ---
  duration_ms: 0.3806
  type: 'test'
  ...
# Subtest: Blinky diagnostic proof mode records spoken visual evidence without GUI changes
ok 7 - Blinky diagnostic proof mode records spoken visual evidence without GUI changes
  ---
  duration_ms: 0.893
  type: 'test'
  ...
# Subtest: Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
ok 8 - Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
  ---
  duration_ms: 1.55
  type: 'test'
  ...
# Subtest: MAME lane imports from shared previewLaneSafety.jsx
ok 9 - MAME lane imports from shared previewLaneSafety.jsx
  ---
  duration_ms: 1.5349
  type: 'test'
  ...
# Subtest: MAME lane does NOT make its own fetch calls
ok 10 - MAME lane does NOT make its own fetch calls
  ---
  duration_ms: 0.1125
  type: 'test'
  ...
# Subtes

... output trimmed ...

54 - Chuck panel exposes configure-all preview/apply appliance controls
  ---
  duration_ms: 0.3602
  type: 'test'
  ...
# Subtest: Chuck panel wires profile-game override capability actions separately from controls.json
ok 55 - Chuck panel wires profile-game override capability actions separately from controls.json
  ---
  duration_ms: 0.4408
  type: 'test'
  ...
# Subtest: Chuck panel wires read-only diagnostic input test mode
ok 56 - Chuck panel wires read-only diagnostic input test mode
  ---
  duration_ms: 0.8164
  type: 'test'
  ...
# Subtest: Chuck panel renders the appliance readiness strip before detailed status
ok 57 - Chuck panel renders the appliance readiness strip before detailed status
  ---
  duration_ms: 0.4423
  type: 'test'
  ...
# Subtest: Chuck readiness strip uses read-only readiness and diagnosis endpoints
ok 58 - Chuck readiness strip uses read-only readiness and diagnosis endpoints
  ---
  duration_ms: 0.2176
  type: 'test'
  ...
# Subtest: EngineeringBaySidebar auto-exec support is explicit and optional
ok 59 - EngineeringBaySidebar auto-exec support is explicit and optional
  ---
  duration_ms: 0.1947
  type: 'test'
  ...
# Subtest: Chuck panel passes write props to ALL 6 lanes
ok 60 - Chuck panel passes write props to ALL 6 lanes
  ---
  duration_ms: 0.3898
  type: 'test'
  ...
# Subtest: Flycast Arcade lane documents Chuck/Wizard split boundary
ok 61 - Flycast Arcade lane documents Chuck/Wizard split boundary
  ---
  duration_ms: 0.1973
  type: 'test'
  ...
# Subtest: Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
ok 62 - Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
  ---
  duration_ms: 0.1639
  type: 'test'
  ...
# Subtest: Flycast Arcade lane renders visible boundary alert in UI
ok 63 - Flycast Arcade lane renders visible boundary alert in UI
  ---
  duration_ms: 0.1763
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
# duration_ms 83.6004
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
[2mdist/[22m[35massets/LaunchBoxPanel-707f9416.css         [39m[1m[2m 25.45 kB[22m[1m[22m[2m │ gzip:  5.17 kB[22m
[2mdist/[22m[35massets/ScoreKeeperPanel-a383c386.css       [39m[1m[2m 34.77 kB[22m[1m[22m[2m │ gzip:  6.06 kB[22m
[2mdist/[22m[35massets/ControllerChuckPanel-d3b45f81.css   [39m[1m[2m 49.28 kB[22m[1m[22m[2m │ gzip:  9.63 kB[22m
[2mdist/[22m[35massets/DeweyPanel-3f3229e7.css             [39m[1m[2m 56.06 kB[22m[1m[22m[2m │ gzip: 10.09 kB[22m
[2mdist/[22m[35massets/ConsoleWizardPanel-b6dc2f48.css     [39m[1m[2m 64.65 kB[22m[1

... output trimmed ...

ttsClient-3bdc6dac.js               [39m[1m[2m 10.82 kB[22m[1m[22m[2m │ gzip:  3.81 kB[22m
[2mdist/[22m[36massets/Assistants-a32a6188.js              [39m[1m[2m 12.32 kB[22m[1m[22m[2m │ gzip:  2.87 kB[22m
[2mdist/[22m[36massets/index-9f13fa80.js                   [39m[1m[2m 14.13 kB[22m[1m[22m[2m │ gzip:  4.98 kB[22m
[2mdist/[22m[36massets/ContentDisplayManager-ea75724a.js   [39m[1m[2m 20.26 kB[22m[1m[22m[2m │ gzip:  4.72 kB[22m
[2mdist/[22m[36massets/router-d232bbb8.js                  [39m[1m[2m 21.57 kB[22m[1m[22m[2m │ gzip:  8.01 kB[22m
[2mdist/[22m[36massets/EngineeringBaySidebar-ece663d1.js   [39m[1m[2m 25.17 kB[22m[1m[22m[2m │ gzip:  8.07 kB[22m
[2mdist/[22m[36massets/GunnerPanel-d392be35.js             [39m[1m[2m 26.02 kB[22m[1m[22m[2m │ gzip:  7.75 kB[22m
[2mdist/[22m[36massets/VoicePanel-1527d2c5.js              [39m[1m[2m 43.57 kB[22m[1m[22m[2m │ gzip: 13.47 kB[22m
[2mdist/[22m[36massets/SystemHealthPanel-63ee936e.js       [39m[1m[2m 45.71 kB[22m[1m[22m[2m │ gzip: 13.09 kB[22m
[2mdist/[22m[36massets/LaunchBoxPanel-439011b3.js          [39m[1m[2m 84.09 kB[22m[1m[22m[2m │ gzip: 25.72 kB[22m
[2mdist/[22m[36massets/ControllerChuckPanel-7e135ef6.js    [39m[1m[2m 84.38 kB[22m[1m[22m[2m │ gzip: 21.46 kB[22m
[2mdist/[22m[36massets/ScoreKeeperPanel-6dce93ca.js        [39m[1m[2m 88.15 kB[22m[1m[22m[2m │ gzip: 23.34 kB[22m
[2mdist/[22m[36massets/DeweyPanel-8dfeb41a.js              [39m[1m[2m 89.27 kB[22m[1m[22m[2m │ gzip: 27.17 kB[22m
[2mdist/[22m[36massets/react-vendor-a836bac0.js            [39m[1m[2m142.24 kB[22m[1m[22m[2m │ gzip: 45.59 kB[22m
[2mdist/[22m[36massets/LEDBlinkyPanelWrapper-5ff8b4ab.js   [39m[1m[2m161.76 kB[22m[1m[22m[2m │ gzip: 38.88 kB[22m
[2mdist/[22m[36massets/ConsoleWizardPanel-a82f49da.js      [39m[1m[2m321.18 kB[22m[1m[22m[2m │ gzip: 72.03 kB[22m
[32m✓ built in 2.17s[39m
```

## Git Status

### Initial

```text
## codex/git-discipline-2026-06-04
 M backend/services/cabinet_overview_service.py
 M backend/tests/test_cabinet_overview_service.py
 D frontend/dist/assets/Assistants-bb6f3fc4.js
 D frontend/dist/assets/CabinetHighScoresPanel-8195158b.js
 D frontend/dist/assets/ConsoleWizardPanel-30866a20.js
 D frontend/dist/assets/ContentDisplayManager-f6de7809.js
 D frontend/dist/assets/ControllerChuckPanel-b15c2942.js
 D frontend/dist/assets/ControllerChuckPanel-df781ff9.js
 D frontend/dist/assets/ControllerPanel-f2fe0afa.js
 D frontend/dist/assets/DeweyPanel-13296835.js
 D frontend/dist/assets/EngineeringBaySidebar-1612475f.js
 D frontend/dist/assets/GunnerPanel-0dd344d8.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-52e3f2c4.js
 D frontend/dist/assets/LaunchBoxPanel-77e93c70.js
 D frontend/dist/assets/MarqueeDisplay-3d82432a.js
 D frontend/dist/assets/MarqueeDisplayV2-7914eaec.js
 D frontend/dist/assets/MarqueeMedia-57d9ea1e.js
 D frontend/dist/assets/MarqueeText-d6020c22.js
 D frontend/dist/assets/ScoreKeeperPanel-1a5fadfa.js
 D frontend/dist/assets/SystemHealthPanel-37e04bac.js
 D frontend/dist/assets/SystemHealthPanel-b177518a.css
 D frontend/dist/assets/VoicePanel-313e0bcb.js
 D frontend/dist/assets/index-46502e26.js
 D frontend/dist/assets/ttsClient-55ee9c90.js
 D frontend/dist/assets/useGemSpeech-3ba70a5f.js
 M frontend/dist/index.html
 M frontend/src/panels/system-health/SystemHealthPanel.jsx
 M frontend/src/panels/system-health/docContextAssembler.js
 M frontend/src/panels/system-health/system-health.css
 M package.json
 M register_cabinet.py
 M scripts/preflight_appliance.py
 M tests/frontend/cabinetOverviewContracts.test.js
?? docs/preflight/2026-06-04/appliance-preflight-202440.md
?? docs/release-candidate/
?? frontend/dist/assets/Assistants-a32a6188.js
?? frontend/dist/assets/CabinetHighScoresPanel-2646e431.js
?? frontend/dist/assets/ConsoleWizardPanel-a82f49da.js
?? frontend/dist/assets/ContentDisplayManager-ea75724a.js
?? frontend/dist/assets/ControllerChuckPanel-7e135ef6.js
?? frontend/dist/assets/ControllerChuckPanel-7ed149d0.js
?? frontend/dist/assets/ControllerPanel-8df825c6.js
?? frontend/dist/assets/DeweyPanel-8dfeb41a.js
?? frontend/dist/assets/EngineeringBaySidebar-ece663d1.js
?? frontend/dist/assets/GunnerPanel-d392be35.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-5ff8b4ab.js
?? frontend/dist/assets/LaunchBoxPanel-439011b3.js
?? frontend/dist/assets/MarqueeDisplay-5ffb6165.js
?? frontend/dist/assets/MarqueeDisplayV2-f5c67f32.js
?? frontend/dist/assets/MarqueeMedia-0c6ed245.js
?? frontend/dist/assets/MarqueeText-614b0c05.js
?? frontend/dist/assets/ScoreKeeperPanel-6dce93ca.js
?? frontend/dist/assets/SystemHealthPanel-63ee936e.js
?? frontend/dist/assets/SystemHealthPanel-e12be45b.css
?? frontend/dist/assets/VoicePanel-1527d2c5.js
?? frontend/dist/assets/index-9f13fa80.js
?? frontend/dist/assets/ttsClient-3bdc6dac.js
?? frontend/dist/assets/useGemSpeech-fa3ad21f.js
?? scripts/release_candidate_check.py
?? tests/test_release_candidate_check.py
```

### Final

```text
## codex/git-discipline-2026-06-04
 M backend/services/cabinet_overview_service.py
 M backend/tests/test_cabinet_overview_service.py
 D frontend/dist/assets/Assistants-bb6f3fc4.js
 D frontend/dist/assets/CabinetHighScoresPanel-8195158b.js
 D frontend/dist/assets/ConsoleWizardPanel-30866a20.js
 D frontend/dist/assets/ContentDisplayManager-f6de7809.js
 D frontend/dist/assets/ControllerChuckPanel-b15c2942.js
 D frontend/dist/assets/ControllerChuckPanel-df781ff9.js
 D frontend/dist/assets/ControllerPanel-f2fe0afa.js
 D frontend/dist/assets/DeweyPanel-13296835.js
 D frontend/dist/assets/EngineeringBaySidebar-1612475f.js
 D frontend/dist/assets/GunnerPanel-0dd344d8.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-52e3f2c4.js
 D frontend/dist/assets/LaunchBoxPanel-77e93c70.js
 D frontend/dist/assets/MarqueeDisplay-3d82432a.js
 D frontend/dist/assets/MarqueeDisplayV2-7914eaec.js
 D frontend/dist/assets/MarqueeMedia-57d9ea1e.js
 D frontend/dist/assets/MarqueeText-d6020c22.js
 D frontend/dist/assets/ScoreKeeperPanel-1a5fadfa.js
 D frontend/dist/assets/SystemHealthPanel-37e04bac.js
 D frontend/dist/assets/SystemHealthPanel-b177518a.css
 D frontend/dist/assets/VoicePanel-313e0bcb.js
 D frontend/dist/assets/index-46502e26.js
 D frontend/dist/assets/ttsClient-55ee9c90.js
 D frontend/dist/assets/useGemSpeech-3ba70a5f.js
 M frontend/dist/index.html
 M frontend/src/panels/system-health/SystemHealthPanel.jsx
 M frontend/src/panels/system-health/docContextAssembler.js
 M frontend/src/panels/system-health/system-health.css
 M package.json
 M register_cabinet.py
 M scripts/preflight_appliance.py
 M tests/frontend/cabinetOverviewContracts.test.js
?? docs/preflight/2026-06-04/appliance-preflight-202440.md
?? docs/preflight/2026-06-04/appliance-preflight-202658.md
?? docs/release-candidate/
?? frontend/dist/assets/Assistants-a32a6188.js
?? frontend/dist/assets/CabinetHighScoresPanel-2646e431.js
?? frontend/dist/assets/ConsoleWizardPanel-a82f49da.js
?? frontend/dist/assets/ContentDisplayManager-ea75724a.js
?? frontend/dist/assets/ControllerChuckPanel-7e135ef6.js
?? frontend/dist/assets/ControllerChuckPanel-7ed149d0.js
?? frontend/dist/assets/ControllerPanel-8df825c6.js
?? frontend/dist/assets/DeweyPanel-8dfeb41a.js
?? frontend/dist/assets/EngineeringBaySidebar-ece663d1.js
?? frontend/dist/assets/GunnerPanel-d392be35.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-5ff8b4ab.js
?? frontend/dist/assets/LaunchBoxPanel-439011b3.js
?? frontend/dist/assets/MarqueeDisplay-5ffb6165.js
?? frontend/dist/assets/MarqueeDisplayV2-f5c67f32.js
?? frontend/dist/assets/MarqueeMedia-0c6ed245.js
?? frontend/dist/assets/MarqueeText-614b0c05.js
?? frontend/dist/assets/ScoreKeeperPanel-6dce93ca.js
?? frontend/dist/assets/SystemHealthPanel-63ee936e.js
?? frontend/dist/assets/SystemHealthPanel-e12be45b.css
?? frontend/dist/assets/VoicePanel-1527d2c5.js
?? frontend/dist/assets/index-9f13fa80.js
?? frontend/dist/assets/ttsClient-3bdc6dac.js
?? frontend/dist/assets/useGemSpeech-fa3ad21f.js
?? scripts/release_candidate_check.py
?? tests/test_release_candidate_check.py
```

## Generated Artifacts

- docs/preflight/2026-06-04/appliance-preflight-202658.md
- frontend/dist/
