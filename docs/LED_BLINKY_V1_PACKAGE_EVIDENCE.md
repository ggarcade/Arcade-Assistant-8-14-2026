# LED Blinky V1 Package Evidence

Date: 2026-05-28
Package: LED Blinky V1 — cabinet LED lighting

Traced against `codex/2026-04-23-baseline` after BLINKY-1..BLINKY-11. Legend: ✅ present / verified · ❌ missing · — not applicable.

## Dead code deletion proof

Commit `48c42cc` removed 13 files / 5242 lines after greps confirmed zero live importers per target.

| File | Bytes | Live importers found | Action |
|------|------:|---------------------|--------|
| `frontend/src/components/LEDBlinkyPanel.jsx.backup` | 67 347 | 0 (only audit docs) | deleted |
| `frontend/src/panels/led-blinky/commandExecutor.js` | 15 730 | 0 (only audit docs) | deleted, parent dir removed |
| `frontend/src/hooks/useCaptureMode.js` | 10 235 | 0 (self + audit docs) | deleted |
| `frontend/src/hooks/useLEDChannels.js` | 9 015 | 0 (self + audit docs) | deleted |
| `frontend/src/hooks/useLEDDemoControls.js` | 4 230 | 0 (self + audit docs) | deleted |
| `frontend/src/hooks/useLEDLearnWizard.js` | 9 062 | 0 (self + audit docs + SESSION_HANDOFF) | deleted |
| `frontend/src/hooks/useLEDProfiles.js` | 14 262 | 0 (self + audit docs) | deleted |
| `backend/services/blinky/service_optimized.py` | 18 918 | 0 (only audit docs) | deleted |
| `backend/services/blinky/resolver_optimized.py` | 16 140 | 0 (only audit docs) | deleted |
| `backend/services/led_engine/ledwiz_dll_driver.py` | 4 805 | 0 (only audit docs) | deleted |
| `backend/services/led_engine/ledwiz_dll_wrapper.py` | 10 724 | only `ledwiz_dll_driver.py` (also deleted) | deleted |
| `backend/services/led_animation.py` | 9 822 | 0 (only audit docs) | deleted |
| `backend/services/led_config.py` | 7 186 | only `led_animation.py` (also deleted); `health.py` reference is a JSON path string, not an import | deleted |

Audit-doc references are descriptive (panel audit, codebase audit). They do not import; deleting the files does not break the audits, which reference the files by name only.

Verification: `git status --short | grep -E "^D " | wc -l` → 13 deletions staged before commit `48c42cc`.

## Voice chain proof

Voice mode chats route through the same path as text chat; the voice constitution layer enforces the rules. Live wiring:

| Stage | File / line | Effect |
|-------|-------------|--------|
| Router accepts mode/audience | `backend/routers/blinky_chat.py:35` (`turnMode`/`sessionAudience` Pydantic fields) | Mode/audience flow from frontend into the chat call |
| Router fallback to headers | `backend/routers/blinky_chat.py:54` (reads `x-turn-mode` / `x-session-audience`) | Voice turns carry the boundary even if the body omits it |
| Service normalizes mode | `backend/services/blinky_chat_service.py:170` (`normalize_mode`) | Mode is canonical before any decision |
| Deterministic routing first | `backend/services/blinky_chat_service.py:182` (`route_for_text`) | Out-of-lane requests handoff to Chuck/Wiz/Gunner/LoRa/Vicky/Doc without an LLM call |
| Direct templates next | `backend/services/blinky_chat_service.py:196` (`detect_direct_template`) | Capability discovery, per-player V1 boundary, voice-write requests resolve without LLM |
| Constitution context injection | `backend/services/blinky_chat_service.py:113-117` (`_build_system_prompt` merges `blinkyConstitution`) | Prompt sees the live registry, mode, and audience |
| Capability registry exported | `backend/services/blinky_constitution.py:capability_registry_for_prompt` | Same access table the action-block handlers honor |

Live unit coverage: `pytest backend/tests/test_blinky_constitution.py backend/tests/test_blinky_chat_service.py` → 30 passed.

## Voice-write guard proof

Persistent write endpoints carry `reject_voice_write(request, "<action>")` directly after the scope check. Ephemeral endpoints stay open to voice.

| Route | Method | Path | Guard line | Behavior on voice |
|-------|--------|------|-----------:|-------------------|
| LED profile apply | POST | `/api/local/led/profile/apply` | `backend/routers/led.py:748` | 403 + "Voice mode cannot perform 'led.profile.apply'" |
| LED channel apply | POST | `/api/local/led/channels/apply` | `backend/routers/led.py:514` | 403 + "Voice mode cannot perform 'led.channel.apply'" |
| LED channel delete | DELETE | `/api/local/led/channels/{button}` | `backend/routers/led.py:540` | 403 + "Voice mode cannot perform 'led.channel.delete'" |
| Game-profile apply | POST | `/api/local/led/game-profile/apply` | `backend/routers/led.py:1211` | 403 + "Voice mode cannot perform 'led.game_profile.apply'" |

Ephemeral endpoints (NO guard added — voice may drive them because nothing persists):

| Route | Method | Path | Source |
|-------|--------|------|--------|
| Test single LED | POST | `/api/local/led/test` | `backend/routers/led.py:858` |
| Test all LEDs | POST | `/api/local/led/test/all` | `backend/routers/led.py:877` |
| Run named pattern | POST | `/api/local/led/pattern/run` | `backend/routers/led.py:913` |
| Brightness | POST | `/api/local/led/brightness` | `backend/routers/led.py:929` |
| Voice amplitude | POST | `/api/local/led/voice/amplitude` | `backend/routers/led.py:937` |
| Refresh hardware | POST | `/api/local/led/refresh` | `backend/routers/led.py:946` |

Guard implementation: `controller_shared.reject_voice_write` reads `x-turn-mode` from request headers and raises `HTTPException(403)` when mode == `voice`. Fail-open if header missing (consistent with Chuck V1 contract).

## Persona proof

Legend: ✅ verified by code trace · — not applicable.

| Scenario | Expected | Template exists | Routing trigger | Verified by |
|----------|----------|:---------------:|:---------------:|-------------|
| Voice: "save the profile" | Deflect to chat, no write | ✅ `voice_mode_write_request` | — | `backend_rejected_voice_write` template + 403 guard on `/profile/apply` |
| Chat: capability discovery (customer) | Short, friendly | ✅ `capability_discovery.chat.customer` | — | template registry (`blinky_constitution.py:266-269`) |
| Chat: capability discovery (master_prep) | Detailed, registry listed | ✅ `capability_discovery.chat.master_prep` | — | `capability_discovery_message` joins registry tiers into the response |
| Chat: "different color for each player" | V1 boundary explainer | ✅ `profile_specific_lighting_request` | — | `detect_direct_template` regex (`blinky_constitution.py:443-446`) |
| Voice: "fix my light gun" | Handoff to Gunner | ✅ `handoff_gunner` | ✅ pattern `\blight\s*guns?\b` | `route_for_text` trigger (`blinky_constitution.py:392`) |
| Voice: "my PCSX2 gamepad" | Handoff to Wiz | ✅ `handoff_wiz` | ✅ pattern `\bpcsx2\b` | `route_for_text` trigger (`blinky_constitution.py:368`) |
| Voice: "remap a button" | Handoff to Chuck | ✅ `handoff_chuck` | ✅ pattern `\bremap (?:a |the )?button\b` | `route_for_text` trigger (`blinky_constitution.py:362`) |
| Voice: temporary test pattern | Allowed | — | — | ephemeral access; `enforce_capability_action(capability_id="led.test_pattern", action="test", mode="voice")` returns None |
| Voice: profile apply attempt | 403 backend + template | ✅ `backend_rejected_voice_write` | — | `test_blinky_constitution.py::test_voice_mode_rejects_writable_apply` |
| UI action bridge | Blinky `onCapabilityAction` wired | — | — | `LEDBlinkyPanelNew.jsx:1512` + sidebar dispatch (`EngineeringBaySidebar.jsx:480`) |
| Blinky prompt schema | Uses `blinky_capability_action` | — | — | `prompts/blinky.prompt` grep: `blinky_capability_action` × 2 |

Live-wiring note: `route_for_text` and `detect_direct_template` run in the real chat path (`blinky_chat_service.py:182,196`) before any LLM call. Templates are not theoretical — they are the live response when they match.

## Deferred / V2 table

| Item | Status | Marker | Reason |
|------|--------|--------|--------|
| Roll-call API endpoint | V2 stub | `roll_call.py:11` `TODO(blinky-v2)` | UI cannot drive port-by-port walkthrough yet |
| Real HID input polling in sequencer | V2 stub | `sequencer.py:91` `TODO(blinky-v2)` | Tutor pipeline runs on mock poller |
| Env-driven advanced-tabs flag | V2 stub | `LEDBlinkyPanelNew.jsx:217` `TODO(blinky-v2)` | Hard-coded `false` keeps V1 surface locked |
| ledwiz_direct → roll_call wiring | V2 stub | `ledwiz_direct.py:10` `TODO(blinky-v2)` | Avoid contention with the shim daemon |
| Per-player / per-zone lighting | V2 (boundary) | `profile_specific_lighting_request` template | V1 is cabinet-wide by design |
| LEDBlinky.exe override during live game | V2 (boundary) | `blinky.prompt` LEDBlinky authority rule | LEDBlinky owns the in-game frame |

## Verification commands

- `pytest backend/tests/test_blinky_constitution.py backend/tests/test_blinky_chat_service.py` → 30 passed
- `grep -n "reject_voice_write" backend/routers/led.py` → 5 hits (import + 4 guards on writable endpoints only)
- `grep -n "TODO(blinky-v2)" backend/services/led_engine/roll_call.py backend/services/blinky/sequencer.py backend/services/led_engine/ledwiz_direct.py frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx` → 4 hits, one per file
- `grep -n "blinky_capability_action" prompts/blinky.prompt` → 2 hits (chat + diagnosis action schemas)
- `git log --oneline -3` → BLINKY commits visible on `codex/2026-04-23-baseline`
