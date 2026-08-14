# Arcade Assistant Appliance Preflight - 2026-08-03 12:52:39

**Verdict:** NEEDS ATTENTION
**Branch:** `v2-clean`
**Commit:** `4158fdf1`
**Report:** `docs/preflight/2026-08-03/appliance-preflight-125239.md`

## Summary

- Blockers: 0
- Warnings: 1
- Checks: 8 passed / 0 failed / 0 skipped
- The report is the only generated repository artifact; the frontend build used temporary output that was removed.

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
warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'ROLLING_LOG.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/app.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/controller.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/dewey.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/game_lifecycle.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/health.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/led.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/scorekeeper.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/tendencies.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/voice.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/routers/voice_advanced.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/scripts/regenerate_scores_jsonl.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/blinky_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/cabinet_bindings.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/doc_service.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'backend/services/game_lifecycle.py', LF will be

... output trimmed ...

end/src/services/ttsClient.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/routes/health.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/routes/launchboxScores.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/routes/tts.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/platformResolver.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tests/tts.health.spec.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'gateway/tools/launchbox.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'package.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'prompts/doc.prompt', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'register_cabinet.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/factory_seal.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'scripts/preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'stop-aa.bat', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/_shared/auth.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'supabase/functions/elevenlabs-proxy/index.ts', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/test_factory_seal.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/test_preflight_appliance.py', LF will be replaced by CRLF the next time Git touches it
```

### Git staged whitespace check

- Status: `PASS`
- Duration: 0.0s
- Command: `git diff --cached --check`
- Summary: completed

### Backend appliance safety tests

- Status: `PASS`
- Duration: 29.2s
- Command: `.venv\Scripts\python.exe -m pytest backend/tests/test_cabinet_security_static.py backend/tests/test_no_pipe_agent_routing.py backend/tests/test_doc_constitution.py backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_cabinet_overview_service.py backend/tests/test_profile_active_actor_routes.py backend/tests/test_profile_state_service.py backend/tests/test_tendency_vicky_guards.py backend/tests/test_vicky_constitution.py backend/tests/test_vicky_readiness_routes.py backend/tests/test_sam_constitution.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_active_arcade_session.py backend/tests/test_sam_player_context.py backend/tests/test_gunner_constitution.py backend/tests/test_gunner_routes_appliance.py backend/tests/test_gunner_readiness_service.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_chuck_readiness_service.py backend/tests/test_chuck_readiness_routes.py backend/tests/test_wiz_constitution.py backend/tests/test_blinky_constitution.py backend/tests/test_lora_constitution.py tests/test_preflight_appliance.py tests/test_release_candidate_check.py -q`
- Summary: completed

```text
........................................................................ [ 20%]
........................................................................ [ 40%]
........................................................................ [ 60%]
........................................................................ [ 80%]
....................................................................     [100%]
============================== warnings summary ===============================
backend\models\game.py:9
  W:\Arcade Assistant Local\backend\models\game.py:9: PydanticDeprecatedSince20: Support for class-based `config` is deprecated, use ConfigDict instead. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.13/migration/
    class Game(BaseModel):

.venv\Lib\site-packages\fastapi\testclient.py:1
  W:\Arcade Assistant Local\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

backend\routers\launchbox.py:250
  W:\Arcade Assistant Local\backend\routers\launchbox.py:250: PydanticDeprecatedSince20: Support for class-based `config` is deprecated, use ConfigDict instead. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.13/migration/
    class ResolveRequest(BaseModel):

.venv\Lib\site-packages\pydantic\_internal\_config.py:386
  W:\Arcade Assistant Local\.venv\Lib\site-packages\pydantic\_internal\_config.py:386: UserWarning: Valid config keys have changed in V2:
  * 'allow_population_by_field_name' has been renamed to 'validate_by_name'
    warnings.warn(message, UserWarning)

backend\services\scorekeeper\models.py:47
  W:\Arcade Assistant Local\backend\services\scorekeeper\models.py:47: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You

... output trimmed ...

t_cabinet_security_static.py::test_backend_cors_accepts_local_safety_preflight_and_rejects_remote_origin
  W:\Arcade Assistant Local\backend\services\voice\models.py:91: PydanticDeprecatedSince20: Pydantic V1 style `@validator` validators are deprecated. You should migrate to Pydantic V2 style `@field_validator` validators, see the migration guide for more details. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.13/migration/
    @validator('action', always=True)

backend/tests/test_cabinet_security_static.py::test_backend_cors_accepts_local_safety_preflight_and_rejects_remote_origin
  W:\Arcade Assistant Local\backend\routers\hotkey.py:206: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @router.on_event("startup")

backend/tests/test_cabinet_security_static.py::test_backend_cors_accepts_local_safety_preflight_and_rejects_remote_origin
  W:\Arcade Assistant Local\backend\routers\hotkey.py:222: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @router.on_event("shutdown")

backend/tests/test_cabinet_security_static.py::test_backend_cors_accepts_local_safety_preflight_and_rejects_remote_origin
  W:\Arcade Assistant Local\backend\routers\wizard_router.py:187: PydanticDeprecatedSince20: Support for class-based `config` is deprecated, use ConfigDict instead. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.13/migration/
    class ControlsJsonSchema(BaseModel):

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
356 passed, 41 warnings in 26.77s
```

### Gateway appliance safety tests

- Status: `PASS`
- Duration: 9.6s
- Command: `npm test -- gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/cors.not_configured.spec.js gateway/tests/healthProxy.spec.js gateway/tests/turn_mode_proxy.spec.js gateway/tests/platformResolver.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand

(node:10088) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS gateway/tests/dewey_media_resolver.spec.js
  ● Console

    console.log
      [LaunchBox Index] Dewey image index ready - 89 manifest entries loaded, 78 artwork title keys

      at loadDeweyImageIndex (gateway/services/launchboxIndex.js:3299:13)

    console.log
      [LaunchBox Index] Dewey knowledge index ready - 22 game documents across 7 platforms

      at loadDeweyKnowledgeIndex (gateway/services/launchboxIndex.js:3400:13)

    console.log
      [LaunchBox Index] Initializing — scanning all platform XMLs...

      at initIndex (gateway/services/launchboxIndex.js:3824:11)

    console.log
      [LaunchBox Index] ✅ Ready — 85 games indexed from 20 platforms in 75ms

      at initIndex (gateway/services/launchboxIndex.js:3903:11)

    console.log
      [LaunchBox Index]    (10 duplicate/clone entries skipped)

      at initIndex (gateway/services/launchboxIndex.js:3905:13)

    console.log
      [LaunchBox Index]    Arcade MAME: 18 games

      at initIndex (gateway/services/launchboxIndex.js:3913:13)

    console.log
      [LaunchBox Index]    Nintendo Entertainment System: 10 games

      at initIndex (gateway/services/launchboxIndex.js:3913:13)

    console.log
      [LaunchBox Index]    Nintendo Game Boy: 7 games

      at initIndex (gateway/services/launchboxIndex.js:3913:13)

    console.log
      [LaunchBox Index]    Atari Lynx: 6 games

      at initIndex (gateway/services/launchboxIndex.js:3913:13)

... output trimmed ...

,
        text_length: 19,
        provider: 'elevenlabs-direct',
        provider_status: 200,
        result: 'success',
        latency_ms: 1,
        error_code: null
      }

      at gateway/routes/tts.js:151:13

    console.log
      [TTS] {
        device_id: 'unknown',
        persona: 'gunner',
        text_length: 19,
        provider: 'elevenlabs-direct',
        provider_status: 200,
        result: 'success',
        latency_ms: 1,
        error_code: null
      }

      at gateway/routes/tts.js:151:13

    console.log
      [TTS] {
        device_id: 'unknown',
        persona: 'vicky',
        text_length: 18,
        provider: 'elevenlabs-direct',
        provider_status: 200,
        result: 'success',
        latency_ms: 1,
        error_code: null
      }

      at gateway/routes/tts.js:151:13

    console.log
      [TTS] {
        device_id: 'unknown',
        persona: 'dewey',
        text_length: 37,
        provider: 'elevenlabs-direct',
        provider_status: 200,
        result: 'success',
        latency_ms: 1,
        error_code: null
      }

      at gateway/routes/tts.js:151:13

    console.log
      [TTS] {
        device_id: 'unknown',
        persona: 'dewey',
        text_length: 26,
        provider: 'supabase-elevenlabs-proxy',
        provider_status: 200,
        result: 'success',
        latency_ms: 1,
        error_code: null
      }

      at gateway/routes/tts.js:151:13

PASS gateway/tests/healthProxy.spec.js
PASS gateway/tests/platformResolver.spec.js
PASS gateway/tests/sttAdapter.spec.js

Test Suites: 7 passed, 7 total
Tests:       213 passed, 213 total
Snapshots:   0 total
Time:        7.758 s, estimated 9 s
Ran all test suites matching /gateway\\tests\\cors.not_configured.spec.js|gateway\\tests\\healthProxy.spec.js|gateway\\tests\\turn_mode_proxy.spec.js|gateway\\tests\\platformResolver.spec.js|gateway\\tests\\dewey_media_resolver.spec.js|gateway\\tests\\sttAdapter.spec.js|gateway\\tests\\tts.dewey_profile.spec.js/i.
```

### Frontend appliance contract tests

- Status: `PASS`
- Duration: 12.5s
- Command: `npm test -- tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand`
- Summary: completed

```text
> arcade-assistant@1.0.0 test
> node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand tests/frontend/cabinetOverviewContracts.test.js tests/frontend/vickyActiveActorContracts.test.js tests/frontend/gunnerApplianceContracts.test.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js frontend/src/services/__tests__/ttsClient.test.js frontend/src/services/__tests__/newsClient.test.js --runInBand

(node:3728) ExperimentalWarning: VM Modules is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
PASS tests/frontend/deweyMediaUtils.test.js (8.879 s)
PASS frontend/src/services/__tests__/ttsClient.test.js
  ● Console

    console.log
      [TTS Client] Module loaded

      at frontend/src/services/ttsClient.js:15:9

    console.debug
      [TTS] Diagnostics reset: test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.log
      [TTS] Speaking: {
        text: 'Robotron is a twin-stick landmark.',
        voice_profile: 'dewey',
        voice_id: undefined,
        model_id: undefined,
        textLength: 34,
        maxDurationMs: null
      }

      at speak (frontend/src/services/ttsClient.js:1124:11)

    console.log
      [TTS] Sending request to: http://localhost:8787/api/voice/tts

      at speak (frontend/src/services/ttsClient.js:1167:13)

    console.log
      [TTS] Response status: 501 Content-Type: application/json

      at speak (frontend/src/services/ttsClient.js:1189:13)

    console.warn
      [TTS] TTS not configured; falling back to browser speech if available { code: 'NOT_CONFIGURED', service: 'tts' }

    [0m [90m 1195 |[39m       }
     [90m 1196 |[39m       ttsCircuitBreaker[33m.[39mreleaseProbe()
    [31m[1m>[22m[39m[90m 1197 |[39m       console[33m.[39mwarn([32m'[TTS] TTS not

... output trimmed ...

cs reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

    console.debug
      [TTS] Diagnostics reset: Blinky playback test setup

      at resetTtsDiagnostics (frontend/src/services/ttsClient.js:465:11)

PASS tests/frontend/deweyPanelA1Contracts.test.js
PASS frontend/src/services/__tests__/systemHealthApi.test.js
PASS tests/frontend/scorekeeperClient.spec.js
PASS tests/frontend/vickyActiveActorContracts.test.js
PASS frontend/src/services/__tests__/newsClient.test.js
PASS tests/frontend/cabinetOverviewContracts.test.js
PASS tests/frontend/gunnerApplianceContracts.test.js

Test Suites: 9 passed, 9 total
Tests:       179 passed, 179 total
Snapshots:   0 total
Time:        10.634 s, estimated 11 s
Ran all test suites matching /tests\\frontend\\cabinetOverviewContracts.test.js|tests\\frontend\\vickyActiveActorContracts.test.js|tests\\frontend\\gunnerApplianceContracts.test.js|tests\\frontend\\deweyMediaUtils.test.js|tests\\frontend\\deweyPanelA1Contracts.test.js|tests\\frontend\\scorekeeperClient.spec.js|frontend\\src\\services\\__tests__\\systemHealthApi.test.js|frontend\\src\\services\\__tests__\\ttsClient.test.js|frontend\\src\\services\\__tests__\\newsClient.test.js/i.
```

### Node TAP source contract tests

- Status: `PASS`
- Duration: 0.3s
- Command: `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js`
- Summary: completed

```text
✔ Blinky capability actions are executable by the shared sidebar (2.6532ms)
✔ Blinky cold-load does not write the default brightness to hardware (1.169ms)
✔ Blinky retains only authoritative Trackball colors in the visible projection (1.3722ms)
✔ LED orientation wizard uses GUI selection without controller input capture (3.44ms)
✔ LED Device Doctor is wired as a user-triggered repair flow (2.8455ms)
✔ Blinky appliance actions use mounted local LED routes and one capability schema (1.2735ms)
✔ LED effects use a visible commercial stop backed by the canonical all-off route (4.473ms)
✔ the visualizer draws what the boards are really outputting, not just the design (2.8239ms)
✔ Stop All Effects stays reachable and clears every mapped board (3.6792ms)
✔ Blinky solid color controls send live mapped output instead of brush-only edits (29.3242ms)
✔ Blinky designer tries visually before promoting a hardware-free persona draft (5.387ms)
✔ LED client exposes appliance readiness, export sync, and confirmed voice headers (0.8488ms)
✔ LED panel dispatcher handles easy-win appliance capabilities (1.9461ms)
✔ Blinky panel separates software readiness from physical LED proof (3.1633ms)
✔ a canonical and foreign LEDBlinky process is blocked instead of shown Live (1.5752ms)
✔ Blinky diagnostic proof mode records spoken visual evidence without GUI changes (4.1636ms)
✔ Blinky voice confirmation is phrase-based and does not add keyboard shortcuts (3.2661ms)
✔ Blinky connects calibration, cabinet proof, and native per-game editing (4.7753ms)
✔ Blinky retains cabinet coordination contracts behind the disabled rollout gate (2.2696ms)
✔ Blinky game launch payload does not use LaunchBox id as rom fallback (0.5859ms)
✔ opening LaunchBox does not start a Blinky hardware session (0.3783ms)
✔ Blinky consumes Dewey handoff before conversation restore can mount (1.3693ms)
✔ MAME lane imports from shared previewLaneSafety.jsx (4.0847ms)
✔ MAME lane does NOT make its own fetch calls (0.4132ms)
✔ MAME

... output trimmed ...

k input learn shows raw capture feedback before a target is mapped (1.6381ms)
✔ Chuck panel exposes guided board input proof before learning controls (1.4669ms)
✔ Chuck panel renders raw input backend truth table during proof (1.2179ms)
✔ Chuck panel renders a durable capture receipt after proof or teach input (1.4795ms)
✔ Chuck raw input monitor CSS exposes moved and unavailable backend states (0.9494ms)
✔ Chuck Save All Controls is gated until physical input proof is accepted (1.3191ms)
✔ Chuck guided teach flow is parent-owned and target-first (2.3279ms)
✔ Chuck guided review exposes missing, duplicate, wrong-source, and pending state (1.7674ms)
✔ Chuck guided save panel provides a MAME-first proof path before Save All (2.3213ms)
✔ Chuck MAME-first save cannot preview emulator lanes from unsaved teach edits (1.5486ms)
✔ Chuck chat mapping preview action opens a visible current mapping and MAME render preview (1.7416ms)
✔ Chuck prompt routes config-health questions to MAME-first configure-all preview (0.7279ms)
✔ Controller Wizard consumes shared input proof status read-only (0.5ms)
✔ Chuck input detection keeps one stable listener for the same expected board source (0.628ms)
✔ Chuck guided teach flow keeps the listener armed and rejects only stale captured input (1.3669ms)
✔ Chuck mapped badges are durable and read pending mappings, not only transient timers (2.0832ms)
✔ Chuck guided flow surfaces listener and rejection status in the main workflow panel (1.209ms)
✔ Chuck panel renders the appliance readiness strip before detailed status (1.2311ms)
✔ Chuck readiness strip uses read-only readiness and diagnosis endpoints (0.4925ms)
✔ EngineeringBaySidebar auto-exec support is explicit and optional (0.563ms)
✔ Controller Chuck Overlay Minor Cleanup keeps overlay anchored, conditional, and grid-styled (1.1349ms)
✔ Chuck panel passes write props to ALL 4 lanes (0.9217ms)
ℹ tests 81
ℹ suites 0
ℹ pass 81
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 213.0706
```

### Frontend production build (temporary output)

- Status: `PASS`
- Duration: 5.4s
- Command: `npm --prefix frontend run build -- --outDir <temporary-build-root>/frontend-dist --emptyOutDir`
- Summary: completed

```text
> arcade-assistant-frontend@1.0.0 build
> vite build --outDir <temporary-build-root>/frontend-dist --emptyOutDir

[36mvite v4.5.14 [32mbuilding for production...[36m[39m
transforming...
[32m✓[39m 226 modules transformed.
rendering chunks...
computing gzip size...
[2m<temporary-build-root>/frontend-dist/[22m[32mindex.html                                 [39m[1m[2m  1.13 kB[22m[1m[22m[2m │ gzip:  0.56 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/ControllerPanel-2cfd30f0.css        [39m[1m[2m  1.09 kB[22m[1m[22m[2m │ gzip:  0.48 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/ControllerChuckPanel-b3e25ecf.css   [39m[1m[2m  5.35 kB[22m[1m[22m[2m │ gzip:  1.43 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/Assistants-b6f90d80.css             [39m[1m[2m  5.43 kB[22m[1m[22m[2m │ gzip:  1.45 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/ContentDisplayManager-889766a1.css  [39m[1m[2m  9.71 kB[22m[1m[22m[2m │ gzip:  2.49 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/VoicePanel-80e92ba3.css             [39m[1m[2m 14.30 kB[22m[1m[22m[2m │ gzip:  3.17 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/EngineeringBaySidebar-fe98c324.css  [39m[1m[2m 16.77 kB[22m[1m[22m[2m │ gzip:  3.84 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/SystemHealthPanel-e12be45b.css      [39m[1m[2m 20.45 kB[22m[1m[22m[2m │ gzip:  3.83 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/GunnerPanel-bda5f8c8.css            [39m[1m[2m 23.00 kB[22m[1m[22m[2m │ gzip:  4.55 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/LEDBlinkyPanelWrapper-aaaec576.css  [39m[1m[2m 23.24 kB[22m[1m[22m[2m │ gzip:  5.15 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[35massets/LaunchBoxPanel-ea7ffb98.css         [39m[1m[2m 27.60 kB[22m[1m[22m[2m │ gzip:  5.57 kB[22m
[2

... output trimmed ...

-a5e27f89.js               [39m[1m[2m 24.29 kB[22m[1m[22m[2m │ gzip:  7.08 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/GunnerPanel-dc20eebd.js             [39m[1m[2m 27.21 kB[22m[1m[22m[2m │ gzip:  8.25 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/index-60b4aa62.js                   [39m[1m[2m 30.12 kB[22m[1m[22m[2m │ gzip:  9.23 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/VoicePanel-74179919.js              [39m[1m[2m 44.27 kB[22m[1m[22m[2m │ gzip: 13.67 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/SystemHealthPanel-0d9a111c.js       [39m[1m[2m 47.07 kB[22m[1m[22m[2m │ gzip: 13.64 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/EngineeringBaySidebar-6f6958d3.js   [39m[1m[2m 61.82 kB[22m[1m[22m[2m │ gzip: 19.02 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/ScoreKeeperPanel-1d647374.js        [39m[1m[2m 90.26 kB[22m[1m[22m[2m │ gzip: 24.69 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/LaunchBoxPanel-0947f772.js          [39m[1m[2m111.75 kB[22m[1m[22m[2m │ gzip: 33.35 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/ControllerChuckPanel-837449a9.js    [39m[1m[2m116.45 kB[22m[1m[22m[2m │ gzip: 32.13 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/react-vendor-a836bac0.js            [39m[1m[2m142.24 kB[22m[1m[22m[2m │ gzip: 45.59 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/DeweyPanel-a049feec.js              [39m[1m[2m195.50 kB[22m[1m[22m[2m │ gzip: 55.01 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/LEDBlinkyPanelWrapper-9a3323cd.js   [39m[1m[2m203.88 kB[22m[1m[22m[2m │ gzip: 57.51 kB[22m
[2m<temporary-build-root>/frontend-dist/[22m[36massets/ConsoleWizardPanel-b1d17a62.js      [39m[1m[2m337.89 kB[22m[1m[22m[2m │ gzip: 77.76 kB[22m
[32m✓ built in 4.53s[39m
```

### Served frontend dist unchanged

- Status: `PASS`
- Duration: 0.0s
- Command: `internal:frontend-dist-manifest`
- Summary: 123 files unchanged

## Git Status

### Initial

```text
## v2-clean
 M .env.example
 M ROLLING_LOG.md
 M backend/app.py
 M backend/data/dewey_image_index_summary.md
 M backend/data/dewey_platforms.json
 M backend/routers/controller.py
 M backend/routers/dewey.py
 M backend/routers/game_lifecycle.py
 M backend/routers/health.py
 M backend/routers/led.py
 M backend/routers/scorekeeper.py
 M backend/routers/tendencies.py
 M backend/routers/voice.py
 M backend/routers/voice_advanced.py
 M backend/scripts/regenerate_scores_jsonl.py
 M backend/services/blinky_service.py
 M backend/services/cabinet_bindings.py
 M backend/services/doc_service.py
 M backend/services/game_lifecycle.py
 M backend/services/hiscore_watcher.py
 M backend/services/launcher.py
 M backend/services/led_blinky_translator.py
 M backend/services/led_calibration_service.py
 M backend/services/natural_fit.py
 M backend/services/player_tendencies.py
 M backend/services/tendency_service.py
 M backend/services/voice/command_buffer.py
 M backend/services/voice/service.py
 M backend/tests/test_blinky_game_stop_lifecycle.py
 M backend/tests/test_cabinet_security_static.py
 M backend/tests/test_dewey_router.py
 M backend/tests/test_game_lifecycle_exit_dedup.py
 M backend/tests/test_game_lifecycle_runtime_state.py
 M backend/tests/test_game_lifecycle_stop_safety.py
 M backend/tests/test_hiscore_watcher.py
 M backend/tests/test_launcher_runtime_placeholders.py
 M backend/tests/test_led_blinky_translator.py
 M backend/tests/test_led_commercial_routes.py
 M backend/tests/test_led_mutation_lock.py
 M backend/tests/test_log_redaction.py
 M backend/tests/test_natural_fit.py
 M backend/tests/test_sam_plugin_write_guards.py
 M backend/tests/test_tendency_vicky_guards.py
 M backend/tests/test_voice_route_safety.py
 M docs/CLONE_PROTOCOL.md
 M docs/LED_Blinky_World_Class_Plan.md
 D frontend/dist/assets/Assistants-a220bdf9.js
 D frontend/dist/assets/CabinetHighScoresPanel-76deea7a.js
 D frontend/dist/assets/ConsoleWizardPanel-bb56387b.js
 D frontend/dist/assets/ContentDisplayManager-9e79a1d4.js
 D frontend/dist/assets/ControllerChuckPanel-2fc9a47b.js
 D frontend/dist/assets/ControllerChuckPanel-c9d668bf.js
 D frontend/dist/assets/ControllerPanel-142ddac3.js
 D frontend/dist/assets/DeweyPanel-5c58ab6c.js
 D frontend/dist/assets/EngineeringBaySidebar-c71dc561.js
 D frontend/dist/assets/GunnerPanel-1ebbea1f.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-1184f51a.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-6f9a81aa.css
 D frontend/dist/assets/LaunchBoxPanel-71ba05db.js
 D frontend/dist/assets/MarqueeDisplay-5e90011a.js
 D frontend/dist/assets/MarqueeDisplayV2-4e1bc956.js
 D frontend/dist/assets/MarqueeMedia-4af1ecac.js
 D frontend/dist/assets/MarqueeText-d99804fd.js
 D frontend/dist/assets/ScoreKeeperPanel-ccff2618.js
 D frontend/dist/assets/SystemHealthPanel-10b8eba4.js
 D frontend/dist/assets/VoicePanel-15a852fe.js
 D frontend/dist/assets/index-adad3c49.js
 D frontend/dist/assets/ttsClient-f9441a2e.js
 M frontend/dist/index.html
 M frontend/index.html
 M frontend/src/components/led-blinky/ButtonVisualizer.jsx
 M frontend/src/components/led-blinky/LEDBlinkyPanel.css
 M frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx
 M frontend/src/components/led-blinky/NaturalFitTab.jsx
 M frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyPreviewLifecycle.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyRealtimePreview.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyUtilityTry.test.js
 M frontend/src/components/led-blinky/blinkyControlGeometry.js
 M frontend/src/hooks/useBlinkyGameSelection.js
 M frontend/src/hooks/useLEDCalibrationWizard.js
 M frontend/src/hooks/useLEDPanelState.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/services/__tests__/ttsClient.test.js
 M frontend/src/services/ledBlinkyClient.js
 M frontend/src/services/ttsClient.js
 M gateway/routes/health.js
 M gateway/routes/launchboxScores.js
 M gateway/routes/tts.js
 M gateway/tests/platformResolver.spec.js
 M gateway/tests/tts.health.spec.js
 M gateway/tools/launchbox.js
 M package.json
 M prompts/doc.prompt
 M register_cabinet.py
 M scripts/factory_seal.py
 M scripts/preflight_appliance.py
 M stop-aa.bat
 M supabase/functions/_shared/auth.ts
 M supabase/functions/elevenlabs-proxy/index.ts
 M tests/test_factory_seal.py
 M tests/test_preflight_appliance.py
?? backend/routers/cabinet_coordination.py
?? backend/services/cabinet_coordination.py
?? backend/tests/test_led_calibration_service.py
?? backend/tests/test_led_single_owner.py
?? data/
?? docs/catalog-foundation/session2-field-taxonomy-v1.md
?? docs/catalog-foundation/session4-cabinet-overlay-v1.md
?? docs/catalog-foundation/session5-persona-projections-v1.md
?? docs/catalog-foundation/session6-shadow-comparison-security-v1.md
?? docs/preflight/2026-08-03/
?? frontend/dist/assets/Assistants-db0dc259.js
?? frontend/dist/assets/CabinetHighScoresPanel-a408f5dc.js
?? frontend/dist/assets/ConsoleWizardPanel-e2c266c6.js
?? frontend/dist/assets/ContentDisplayManager-fbeab9bc.js
?? frontend/dist/assets/ControllerChuckPanel-6c27ae84.js
?? frontend/dist/assets/ControllerChuckPanel-f19be339.js
?? frontend/dist/assets/ControllerPanel-c9071b79.js
?? frontend/dist/assets/DeweyPanel-e2bcb7a2.js
?? frontend/dist/assets/EngineeringBaySidebar-9fca9692.js
?? frontend/dist/assets/GunnerPanel-e54ced1f.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-f60beb5d.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-fe23b665.css
?? frontend/dist/assets/LaunchBoxPanel-2e226301.js
?? frontend/dist/assets/MarqueeDisplay-44c6e14f.js
?? frontend/dist/assets/MarqueeDisplayV2-797baa73.js
?? frontend/dist/assets/MarqueeMedia-efc415f5.js
?? frontend/dist/assets/MarqueeText-393044d7.js
?? frontend/dist/assets/ScoreKeeperPanel-bff3f920.js
?? frontend/dist/assets/SystemHealthPanel-69309f3e.js
?? frontend/dist/assets/VoicePanel-01aeb6c3.js
?? frontend/dist/assets/index-4996875c.js
?? frontend/dist/assets/ttsClient-34a3ee3d.js
?? handoff/LED_BLINKY_COLD_START_HANDOFF.md
?? scripts/build_shadow_catalog.py
?? tests/frontend/blinkyMenuLightingLifecycle.test.js
```

### Final

```text
## v2-clean
 M .env.example
 M ROLLING_LOG.md
 M backend/app.py
 M backend/data/dewey_image_index_summary.md
 M backend/data/dewey_platforms.json
 M backend/routers/controller.py
 M backend/routers/dewey.py
 M backend/routers/game_lifecycle.py
 M backend/routers/health.py
 M backend/routers/led.py
 M backend/routers/scorekeeper.py
 M backend/routers/tendencies.py
 M backend/routers/voice.py
 M backend/routers/voice_advanced.py
 M backend/scripts/regenerate_scores_jsonl.py
 M backend/services/blinky_service.py
 M backend/services/cabinet_bindings.py
 M backend/services/doc_service.py
 M backend/services/game_lifecycle.py
 M backend/services/hiscore_watcher.py
 M backend/services/launcher.py
 M backend/services/led_blinky_translator.py
 M backend/services/led_calibration_service.py
 M backend/services/natural_fit.py
 M backend/services/player_tendencies.py
 M backend/services/tendency_service.py
 M backend/services/voice/command_buffer.py
 M backend/services/voice/service.py
 M backend/tests/test_blinky_game_stop_lifecycle.py
 M backend/tests/test_cabinet_security_static.py
 M backend/tests/test_dewey_router.py
 M backend/tests/test_game_lifecycle_exit_dedup.py
 M backend/tests/test_game_lifecycle_runtime_state.py
 M backend/tests/test_game_lifecycle_stop_safety.py
 M backend/tests/test_hiscore_watcher.py
 M backend/tests/test_launcher_runtime_placeholders.py
 M backend/tests/test_led_blinky_translator.py
 M backend/tests/test_led_commercial_routes.py
 M backend/tests/test_led_mutation_lock.py
 M backend/tests/test_log_redaction.py
 M backend/tests/test_natural_fit.py
 M backend/tests/test_sam_plugin_write_guards.py
 M backend/tests/test_tendency_vicky_guards.py
 M backend/tests/test_voice_route_safety.py
 M docs/CLONE_PROTOCOL.md
 M docs/LED_Blinky_World_Class_Plan.md
 D frontend/dist/assets/Assistants-a220bdf9.js
 D frontend/dist/assets/CabinetHighScoresPanel-76deea7a.js
 D frontend/dist/assets/ConsoleWizardPanel-bb56387b.js
 D frontend/dist/assets/ContentDisplayManager-9e79a1d4.js
 D frontend/dist/assets/ControllerChuckPanel-2fc9a47b.js
 D frontend/dist/assets/ControllerChuckPanel-c9d668bf.js
 D frontend/dist/assets/ControllerPanel-142ddac3.js
 D frontend/dist/assets/DeweyPanel-5c58ab6c.js
 D frontend/dist/assets/EngineeringBaySidebar-c71dc561.js
 D frontend/dist/assets/GunnerPanel-1ebbea1f.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-1184f51a.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-6f9a81aa.css
 D frontend/dist/assets/LaunchBoxPanel-71ba05db.js
 D frontend/dist/assets/MarqueeDisplay-5e90011a.js
 D frontend/dist/assets/MarqueeDisplayV2-4e1bc956.js
 D frontend/dist/assets/MarqueeMedia-4af1ecac.js
 D frontend/dist/assets/MarqueeText-d99804fd.js
 D frontend/dist/assets/ScoreKeeperPanel-ccff2618.js
 D frontend/dist/assets/SystemHealthPanel-10b8eba4.js
 D frontend/dist/assets/VoicePanel-15a852fe.js
 D frontend/dist/assets/index-adad3c49.js
 D frontend/dist/assets/ttsClient-f9441a2e.js
 M frontend/dist/index.html
 M frontend/index.html
 M frontend/src/components/led-blinky/ButtonVisualizer.jsx
 M frontend/src/components/led-blinky/LEDBlinkyPanel.css
 M frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx
 M frontend/src/components/led-blinky/NaturalFitTab.jsx
 M frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyPreviewLifecycle.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyRealtimePreview.test.js
 M frontend/src/components/led-blinky/__tests__/blinkyUtilityTry.test.js
 M frontend/src/components/led-blinky/blinkyControlGeometry.js
 M frontend/src/hooks/useBlinkyGameSelection.js
 M frontend/src/hooks/useLEDCalibrationWizard.js
 M frontend/src/hooks/useLEDPanelState.js
 M frontend/src/panels/launchbox/LaunchBoxPanel.jsx
 M frontend/src/services/__tests__/ttsClient.test.js
 M frontend/src/services/ledBlinkyClient.js
 M frontend/src/services/ttsClient.js
 M gateway/routes/health.js
 M gateway/routes/launchboxScores.js
 M gateway/routes/tts.js
 M gateway/tests/platformResolver.spec.js
 M gateway/tests/tts.health.spec.js
 M gateway/tools/launchbox.js
 M package.json
 M prompts/doc.prompt
 M register_cabinet.py
 M scripts/factory_seal.py
 M scripts/preflight_appliance.py
 M stop-aa.bat
 M supabase/functions/_shared/auth.ts
 M supabase/functions/elevenlabs-proxy/index.ts
 M tests/test_factory_seal.py
 M tests/test_preflight_appliance.py
?? backend/routers/cabinet_coordination.py
?? backend/services/cabinet_coordination.py
?? backend/tests/test_led_calibration_service.py
?? backend/tests/test_led_single_owner.py
?? data/
?? docs/catalog-foundation/session2-field-taxonomy-v1.md
?? docs/catalog-foundation/session4-cabinet-overlay-v1.md
?? docs/catalog-foundation/session5-persona-projections-v1.md
?? docs/catalog-foundation/session6-shadow-comparison-security-v1.md
?? docs/preflight/2026-08-03/
?? frontend/dist/assets/Assistants-db0dc259.js
?? frontend/dist/assets/CabinetHighScoresPanel-a408f5dc.js
?? frontend/dist/assets/ConsoleWizardPanel-e2c266c6.js
?? frontend/dist/assets/ContentDisplayManager-fbeab9bc.js
?? frontend/dist/assets/ControllerChuckPanel-6c27ae84.js
?? frontend/dist/assets/ControllerChuckPanel-f19be339.js
?? frontend/dist/assets/ControllerPanel-c9071b79.js
?? frontend/dist/assets/DeweyPanel-e2bcb7a2.js
?? frontend/dist/assets/EngineeringBaySidebar-9fca9692.js
?? frontend/dist/assets/GunnerPanel-e54ced1f.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-f60beb5d.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-fe23b665.css
?? frontend/dist/assets/LaunchBoxPanel-2e226301.js
?? frontend/dist/assets/MarqueeDisplay-44c6e14f.js
?? frontend/dist/assets/MarqueeDisplayV2-797baa73.js
?? frontend/dist/assets/MarqueeMedia-efc415f5.js
?? frontend/dist/assets/MarqueeText-393044d7.js
?? frontend/dist/assets/ScoreKeeperPanel-bff3f920.js
?? frontend/dist/assets/SystemHealthPanel-69309f3e.js
?? frontend/dist/assets/VoicePanel-01aeb6c3.js
?? frontend/dist/assets/index-4996875c.js
?? frontend/dist/assets/ttsClient-34a3ee3d.js
?? handoff/LED_BLINKY_COLD_START_HANDOFF.md
?? scripts/build_shadow_catalog.py
?? tests/frontend/blinkyMenuLightingLifecycle.test.js
```

## Generated Artifacts

- docs/preflight/2026-08-03/appliance-preflight-125239.md
