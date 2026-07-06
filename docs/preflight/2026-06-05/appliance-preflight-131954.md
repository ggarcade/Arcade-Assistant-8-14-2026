# Arcade Assistant Appliance Preflight - 2026-06-05 13:19:54

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `e216667`
**Report:** `docs/preflight/2026-06-05/appliance-preflight-131954.md`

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
- Duration: 0.0s
- Command: `git diff --check`
- Summary: completed

### Git staged whitespace check

- Status: `PASS`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: completed

### Backend appliance safety tests

- Status: `PASS`
- Duration: 16.6s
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

y:69: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.12/migration/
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
282 passed, 23 warnings in 14.80s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 53.8s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:32700) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS gateway/tests/cors.not_configured.spec.js (5.317 s)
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
Time:        7.172 s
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

(node:32716) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/cabinetOverviewContracts.test.js
PASS tests/frontend/scorekeeperClient.spec.js
PASS frontend/src/services/__tests__/newsClient.test.js
PASS tests/frontend/deweyMediaUtils.test.js
PASS frontend/src/services/__tests__/systemHealthApi.test.js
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

PASS tests/frontend/deweyPanelA1Contracts.test.js
PASS tests/frontend/vickyActiveActorContracts.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js

Test Suites: 9 passed, 9 total
Tests:       43 passed, 43 total
Snapshots:   0 total
Time:        0.809 s, estimated 1 s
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
  duration_ms: 1.5737
  type: 'test'
  ...
# Subtest: LED orientation wizard uses UI-only output-first wording
ok 2 - LED orientation wizard uses UI-only output-first wording
  ---
  duration_ms: 1.0214
  type: 'test'
  ...
# Subtest: LED Device Doctor is wired as a user-triggered repair flow
ok 3 - LED Device Doctor is wired as a user-triggered repair flow
  ---
  duration_ms: 0.8782
  type: 'test'
  ...
# Subtest: Blinky appliance actions use mounted local LED routes and one capability schema
ok 4 - Blinky appliance actions use mounted local LED routes and one capability schema
  ---
  duration_ms: 0.5653
  type: 'test'
  ...
# Subtest: LED client exposes appliance readiness, export sync, and confirmed voice headers
ok 5 - LED client exposes appliance readiness, export sync, and confirmed voice headers
  ---
  duration_ms: 0.7066
  type: 'test'
  ...
# Subtest: LED panel dispatcher handles easy-win appliance capabilities
ok 6 - LED panel dispatcher handles easy-win appliance capabilities
  ---
  duration_ms: 0.4474
  type: 'test'
  ...
# Subtest: Blinky diagnostic proof mode records spoken visual evidence without GUI changes
ok 7 - Blinky diagnostic proof mode records spoken visual evidence without GUI changes
  ---
  duration_ms: 0.8542
  type: 'test'
  ...
# Subtest: Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
ok 8 - Blinky voice confirmation is phrase-based and does not add keyboard shortcuts
  ---
  duration_ms: 1.3368
  type: 'test'
  ...
# Subtest: MAME lane imports from shared previewLaneSafety.jsx
ok 9 - MAME lane imports from shared previewLaneSafety.jsx
  ---
  duration_ms: 1.3791
  type: 'test'
  ...
# Subtest: MAME lane does NOT make its own fetch calls
ok 10 - MAME lane does NOT make its own fetch calls
  ---
  duration_ms: 0.1095
  type: 'test'
  ...
# Su

... output trimmed ...

ok 54 - Chuck panel exposes configure-all preview/apply appliance controls
  ---
  duration_ms: 0.5169
  type: 'test'
  ...
# Subtest: Chuck panel wires profile-game override capability actions separately from controls.json
ok 55 - Chuck panel wires profile-game override capability actions separately from controls.json
  ---
  duration_ms: 0.4355
  type: 'test'
  ...
# Subtest: Chuck panel wires read-only diagnostic input test mode
ok 56 - Chuck panel wires read-only diagnostic input test mode
  ---
  duration_ms: 0.9194
  type: 'test'
  ...
# Subtest: Chuck panel renders the appliance readiness strip before detailed status
ok 57 - Chuck panel renders the appliance readiness strip before detailed status
  ---
  duration_ms: 0.4799
  type: 'test'
  ...
# Subtest: Chuck readiness strip uses read-only readiness and diagnosis endpoints
ok 58 - Chuck readiness strip uses read-only readiness and diagnosis endpoints
  ---
  duration_ms: 0.2393
  type: 'test'
  ...
# Subtest: EngineeringBaySidebar auto-exec support is explicit and optional
ok 59 - EngineeringBaySidebar auto-exec support is explicit and optional
  ---
  duration_ms: 0.2254
  type: 'test'
  ...
# Subtest: Chuck panel passes write props to ALL 6 lanes
ok 60 - Chuck panel passes write props to ALL 6 lanes
  ---
  duration_ms: 0.409
  type: 'test'
  ...
# Subtest: Flycast Arcade lane documents Chuck/Wizard split boundary
ok 61 - Flycast Arcade lane documents Chuck/Wizard split boundary
  ---
  duration_ms: 0.202
  type: 'test'
  ...
# Subtest: Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
ok 62 - Flycast Arcade lane explicitly states Dreamcast is NOT Chuck domain
  ---
  duration_ms: 0.1811
  type: 'test'
  ...
# Subtest: Flycast Arcade lane renders visible boundary alert in UI
ok 63 - Flycast Arcade lane renders visible boundary alert in UI
  ---
  duration_ms: 0.178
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
# duration_ms 84.129
```

### Frontend production build

- Status: `PASS`
- Duration: 7.5s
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
[32m✓ built in 5.59s[39m
```

## Git Status

### Initial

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
```

### Final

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

## Generated Artifacts

- docs/preflight/2026-06-05/appliance-preflight-131954.md
- frontend/dist/
