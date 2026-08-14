# ROLLING LOG — Arcade Assistant

## 2026-08-14 (Grok Session — Controller Wizard Configure All finish + 2P topology)

**Net Progress:** Finished the Controller Wizard **backend** so Configure All is the only customer write door on this 2-player Pacto (`pacto_2000t`) cabinet. Live-read disproved an unverified Claude “done” report. Physical id (`controller-physical-v1`) is now prefs/compile identity; `joystick_index` is a this-boot lookup only. Certified apply is 7 lanes (not 9). Leftover subset writers and `sync_from_chuck` 409. This cabinet was declared `pacto_2000t` / 2 via the existing encoder-declaration path (saved `2026-08-14T13:49:31`). A live 2P declaration now excludes cabinet endpoints even when Chuck publishes **no** XInput slots, so leftover 8BitDo XInput can become P1/P2. Leftover RA/Dolphin helpers no longer compile slot into mappings. Frontend frozen. No commit/push.

### What landed

1. **Live vs Claude claim** — manager.py 560126 bytes / 13052 lines. Shared bind helper and encoder-declaration routes were real; joystick_index-as-identity, 5-lane STRICT set, leftover subset preview, and missing declaration were not.
2. **7-lane physical-id compile** — RA, Dolphin, PCSX2, Cemu, RPCS3, DuckStation, PPSSPP bind physical first, then look up boot slot. Prefs no longer hash/persist `joystick_index`.
3. **Configure All gates** — `controlled_presence` + `physical_identity_joined`; reject `slot_projection` as identity. Redream/Yuzu installed no longer block the inventory.
4. **Subset writers dead** — `preview_auto_configure_all`, `apply_auto_configure_all`, POST `/auto-configure-all`, and `sync_from_chuck` / POST `/sync-from-chuck` are 409 `legacy_batch_disabled`.
5. **Cabinet declare** — `W:\.aa\state\controller\encoder_declaration.json` is `pacto_2000t` / 2. Same-model idempotent. Not 4P. No declare UI.
6. **8BitDo detect** — leftover Xbox-360-named XInput after cabinet exclude is a handheld (no name match). `2dc8` receivers are `selectable_by_wizard`. Live scan still showed 8BitDos as `2dc8` HID with **0 leftover XInput slots** until they are woken in XInput mode.
7. **Chuck-silent topology** — empty `chuck_slot_owners` no longer fail-closes if a valid 2P/4P declaration exists. Declaration VID/PID + declared player count exclude cabinet endpoints. 4P zero-leftover still fail-closes.
8. **Leftover RA/Dolphin helpers** — `_retroarch_mapping_for_device` and `_dolphin_mapping_for_device` require physical id and do **not** write `input_player1_joypad_index` or `GCPad1/Device = XInput/{slot}/Gamepad`.

### Tests

- Pass 2 wizard/scanner/prefs suite: 437 passed, 1 skipped (project `.venv`).
- Pass 4 scanner + leftover RA/Dolphin + roster/pairing: 75 passed.
- System Python FastAPI 0.124 still cannot collect some router-import tests (separate env task).

### Handoff

- Full narrative: `logs/2026-08-14.md`
- First-read snapshot (partially superseded): `logs/auditor-live-read-2026-08-14.txt`
- Restart backend, wake both 8BitDos in XInput (leftover slots 2/3), Configure All once.
- Configure All still needs `controlled_presence` + a live physical pair (July 2026 prefs on this cab are not that pair).
- Auditor confirm, then Lead commit. Do not push from this agent.

---

## 2026-06-18 (Antigravity Session — Local AI + Fleet Readiness + Dewey Console Cataloging)

**Net Progress:** Completed Local AI agent installation (Ollama + Gemma 4 models on W: drive, Phases 1–5), verified fleet update readiness infrastructure, discovered and audited the ARCADE_CLONE Drive Manager tool, orchestrated Grok for Dewey console game cataloging, and audited all working tree changes across 3 agents (Antigravity, Grok, Codex). Dewey now has a data-driven platform manifest (`dewey_platforms.json`, 162 platforms) and platform-filtered artwork lookup for consoles.

### What Changed

#### 1. Local AI Agent Installation (Phases 1–5) ✅
- Verified Ollama v0.30.6 available with 17 models on I: drive
- Created `W:\Arcade Assistant Master Build\local-ai\` directory structure
- Copied portable Ollama binary (127.8 MB, Vulkan + CPU only)
- Copied Gemma 4 12B (7.04 GB) and Gemma 4 E4B (8.95 GB) blobs to W: drive
- Created `start-local-ai.bat` and `local-ai/README.md`
- Verified both models load and respond from W: drive paths

#### 2. Integration (Ollama Wired into Arcade Assistant)
- **`gateway/adapters/ollama.js`** — Full Ollama adapter created (clean copy from dev repo)
- **`gateway/routes/ai.js`** — Ollama added as Tier 4 fallback after Gemini (+70 lines)
  - `tryLocalOllama()` helper with activation check, panel filtering (controller, console_wizard, led-blinky only), graceful decline
- **`backend/services/heartbeat.py`** — HMAC-SHA256 signed activation merged (+70 lines)
  - `_ensure_local_ai_activated()` writes signed `.activated` token after first successful Supabase heartbeat
  - Anti-piracy: Ollama only activates on legitimately registered cabinets
- All 25/25 logic tests passed (adapter loading, activation check, panel filtering, fallback chain)

#### 3. Fleet Update Readiness Audit
- Confirmed fleet update pipeline is code-complete on both cabinet and console sides
- Audited `backend/services/fleet_sync.py`, `update_manager.py`, `backend/routers/fleet.py`
- Verified Supabase tables: `fleet_updates`, `fleet_update_deployments`, `fleet_devices`
- Identified remaining work: Supabase Edge Function for console-side push, production smoke test
- Created fleet_update_readiness_report.md artifact

#### 4. ARCADE_CLONE Drive Manager Discovery
- Found custom-built drive cloning tool at `C:\Users\Dad's PC\Desktop\Arcade Drive Manager\`
- Architecture: React + Vite frontend, Python FastAPI backend (port 8420)
- Engine: `robocopy /MIR /MT:16` (validated at ~50 MB/s, 3x faster than AOMEI)
- 3-screen workflow: Drive Select → Confirm → Clone
- Safety: direction lock (W: never a destination), Vault locked, SMART health check, session resume
- Verified production-ready for single-drive cloning

#### 5. Grok Handoff & Orchestration
- Created `GROK_HANDOFF_2026-06-18.md` briefing document
- Narrowed Grok's scope to ONE job: Dewey console game cataloging
- Established agent division of labor:
  - Grok = speed/bulk cataloging
  - Codex = fine-grained fixes (LoRa voice, Herc quirks, ScoreKeeper Sam)
  - Antigravity = architecture, orchestration, handoffs
- Included 66-file incident safety rules (≤3 files per pass, revert before build)

#### 6. Grok Change Audit (45 files reviewed)
- Categorized all working tree changes across 3 agents:
  - **Our Ollama merge** (3 files) — ✅ Keep
  - **Grok's Dewey knowledge work** (13 modified + 11 new) — ✅ On-task
  - **Codex's LoRa voice rewrite** (useVoiceRecording.js, last night) — ✅ Authorized
  - **SSE streaming fix** (localProxy.js) — ✅ Real bug fix
  - **frontend/dist rebuild** (20 deleted + 20 new hashes) — ✅ Expected
  - **README.md handoff note** — ⚠️ Low risk, documentation only
- Confirmed no unauthorized changes. All work accounted for.

#### 7. Dewey Console Cataloging (Grok, directed by Antigravity)

**Pass 1 (Grok, 3 files):**
- Added `_filter_dewey_paths_by_platform()` to `dewey_chat.py`
- Wired platform filtering into `_resolve_local_images()` and `_resolve_local_video_media()`
- `get_dewey_artwork_paths` primitive returns `{"paths": [...], "facts": {"box front": 12, "total": 45, ...}}`
- `show_game_media` tool schema updated with optional `platform` field
- Precomputed `nested_catalog` + `media_types` in registry (build-time)
- Injected DEWEY CUSTOM ARTWORK ARCHIVE context block into every Gemini prompt

**Pass 2 (Grok, 3 files):**
- `tools/build_dewey_image_index.py` — Now emits `dewey_platforms.json` as second output
- `backend/data/dewey_platforms.json` — 162 platforms, aliases, game counts, media types (generated)
- `backend/routers/dewey_chat.py` — Loads manifest at startup (replaces hardcoded alias dict)
  - Fuzzy near-miss candidates (score 0.6–0.9): returns top 3 so Gemini can offer suggestions
  - Platform manifest summary injected into player context block

**New files created by Grok (all in-scope):**
- `backend/data/dewey_knowledge_base.xml`, `dewey_knowledge_index.json`, `dewey_knowledge_search_cache.json`
- `backend/services/dewey/knowledge_retriever.py`, `knowledge_store.py`, `wikipedia_service.py`
- `backend/tests/test_dewey_knowledge_store.py`, `test_dewey_subject_lifecycle.py`, `test_dewey_wikipedia_service.py`, `test_launchbox_cache_status.py`
- `scripts/build-dewey-knowledge.cjs`

### Verification

- Ollama logic tests: 25/25 passed
- Dewey builder: `python tools/build_dewey_image_index.py` — produced 162-platform manifest
- Console coverage verified: NES (17.5K files), SNES (15K), PS1 (22K), Genesis (16K), Arcade (64K), N64, GameCube, Dreamcast, Saturn all present
- Smoke tests passed: NES platform filtering, Arcade regression, fuzzy matching

### Alias Gaps Identified (Codex Follow-up)

| Platform | Missing Aliases |
|----------|----------------|
| Sony Playstation | `ps1`, `psx`, `playstation 1` |
| Sony Playstation 2 | `ps2`, `playstation 2` |
| Nintendo GameCube | `gamecube`, `gc` |
| Sega Dreamcast | `dreamcast`, `dc` |
| Sega Saturn | `saturn` |
| Sega 32X | `32x` |
| Atari 2600 | `atari`, `vcs` |

### Outstanding Work

| Item | Status | Owner | Notes |
|------|--------|-------|-------|
| Platform alias gaps | 🟡 NEXT | Codex | See table above |
| Gateway resolver platform filter | ⬜ NOT STARTED | Codex | Wire platform filtering into gateway side |
| LoRa voice polish | 🟡 IN PROGRESS | Codex | "A little off" — Codex rewrote last night, needs fine-tuning |
| LoRa Herc quirks | ⬜ NOT STARTED | Codex | Greg to describe specifics |
| ScoreKeeper Sam | ⬜ NOT STARTED | Codex | Tournament switching (8→16) + button audit |
| Dewey subject lifecycle | 🟡 UNSTAGED | Codex | Grok's previous 81+85 lines need review |
| Clone prep (clean_for_clone.bat update) | ⬜ NOT STARTED | Antigravity | Catch test artifacts per golden image audit |

### Carry-Forward Rules

1. **Agent division of labor:** Grok = bulk/speed, Codex = fine-grained, Antigravity = architecture.
2. **Grok 3-file limit** is effective. Enforce every session.
3. **Revert unstaged before building.** Only stage specific intended files.
4. **dewey_platforms.json is generated, not hand-written.** Run the builder to regenerate.
5. **Arcade path must not regress.** Always smoke test arcade lookups after console changes.

---

## 2026-06-17 (Antigravity Session — Dewey Golden Drive Day)

**Net Progress:** Major Dewey refinement session. Fixed media awareness (AI no longer claims images are missing), removed top gallery carousel (images now inline in chat), added image disambiguation engine (year/developer filtering), added follow-up media request support. Voice regression discovered late in session — still unresolved, Codex diagnostic dispatched.

### What Changed (Committed)

1. **Media Awareness Sweep** (`backend/routers/dewey_chat.py`, `prompts/dewey.prompt`)
   - Removed ALL hardcoded "could not find" fallback strings
   - `_build_grounded_media_context()` now always returns status "ok"
   - Dewey's prompt no longer instructs the AI to claim media is missing
   - Hardware entity fallbacks, Robotron special case, video snap fallbacks all cleaned

2. **BM25 Caching** (`backend/services/launchbox_search.py`)
   - Thread-safe SHA-256 fingerprinting for BM25 disk cache

3. **Carousel Removal** (`frontend/src/panels/dewey/DeweyPanel.jsx`)
   - Disabled top gallery carousel (line ~2383: `false && showGallery`)
   - Images now appear ONLY inline within chat messages via archiveCards
   - Code preserved behind false gate for easy revert (WHY: DEWEY-UX-01)

4. **Image Disambiguation Engine** (`backend/routers/dewey_chat.py`, `backend/services/dewey_intent_classifier.py`)
   - Added `_extract_release_year()` — extracts 4-digit year from user message
   - Added `_extract_developer_mention()` — curated list of 22 arcade studios
   - Added `_disambiguate_image_title_key()` — cross-references knowledge catalog
   - Added `_collect_image_index_title_candidates()` with similarity scoring
   - Added `_document_matches_disambiguation_hints()` for year/developer filtering
   - Grok Premium authored this code; reviewed and committed by Antigravity

5. **Follow-up Media Request Fix** (`backend/routers/dewey_chat.py`)
   - `_media_request_from_verdict()` no longer returns None when game_title is missing
   - Main chat endpoint populates game_title from active_subject for follow-up requests
   - Normalizes "control panel" to canonical "Arcade - Control Panel" media type
   - WHY: DEWEY-FOLLOWUP-01

### What's Broken (CRITICAL — Next Session Priority)

**Dewey's voice/TTS is not working.** All other panels have working voice.

- **Root cause is NOT FastAPI being down** — we confirmed both FastAPI (8000) and Gateway (8787) return 200
- **Root cause is NOT the circuit breaker** — diagnostics show CLOSED state, 0 chunks enqueued
- **Root cause is NOT the TTS endpoint** — POST to /api/voice/tts returns audio/mpeg successfully
- **Likely root cause:** Gateway's localProxy.js (line ~102) buffers SSE responses with `response.text()` instead of streaming them, OR Grok's 270-line addition to dewey_chat.py broke the StreamingResponse before deltas start
- **Codex diagnostic order prepared** — see session log below for the exact prompt

### Grok Damage Report

Grok (free tier, then premium) was used as an execution agent. He was fast but touched 66 files when asked to change 3. Specific damage:
- Modified `useGemSpeech.js`, `gateway/ws/audio.js`, `VoicePanel.jsx`, and other voice files — **REVERTED**
- Deleted `ClickableCabinetDisplay.jsx`, `ControllerWizardPanel.jsx`, `LEDBlinkyPanel.css` — **REVERTED**
- Deleted entire `frontend/dist/` — **REVERTED**
- Modified `.gitignore`, `ROLLING_LOG.md`, `backend/app.py`, `frontend/index.html` — **REVERTED**
- Only his backend changes to `dewey_chat.py` and `dewey_intent_classifier.py` were kept

**Lesson learned:** After Grok finishes, revert ALL unstaged changes BEFORE building. Only stage specific files.

### Unstaged Changes (DO NOT COMMIT WITHOUT REVIEW)

- `backend/routers/dewey_chat.py` — 81 lines of Grok's subject lifecycle changes (second task, unreviewed)
- `backend/services/dewey_intent_classifier.py` — 85 lines of additional classifier changes (unreviewed)
- `backend/tests/test_dewey_media_intent.py` — new test file from Grok

### Outstanding Work

| Item | Status | Notes |
|------|--------|-------|
| Dewey voice regression | 🔴 BLOCKED | Codex order ready, see session log |
| Subject lifecycle (sticky subject) | 🟡 UNSTAGED | Grok wrote it, needs review |
| LoRa quirk | ⬜ NOT STARTED | User to provide details |
| Favicon | ⬜ NOT STARTED | Replace Vite icon |
| Desktop shortcut | ⬜ NOT STARTED | |
| ScoreKeeper/LED/Voice polish | ⬜ NOT STARTED | Per punch list |

### Carry-Forward Rules

1. **Grok scope discipline:** Always revert unstaged changes before building. Only stage intended files.
2. **FastAPI must be running** for Dewey to work — the gateway proxies Dewey chat through FastAPI on port 8000.
3. **Active subject lifecycle:** When user names a NEW game explicitly, clear old active_subject. Only inherit for pronoun references.
4. **Media awareness contract:** Backend image index is a hinting system. Frontend resolves independently. Never tell the user media is missing.
5. **Carousel is disabled, not deleted.** To re-enable: change `false` back to `showGallery` at line ~2383 of DeweyPanel.jsx.

### Codex Order Ready to Deploy (Voice Fix)

The Codex prompt for the voice fix is in the previous conversation turn. Key investigation points:
- Gateway localProxy.js SSE buffering (line ~102)
- Grok's committed changes to dewey_chat.py potentially breaking StreamingResponse
- Test POST directly to http://127.0.0.1:8000/api/dewey/chat with minimal payload

---

## 2026-06-09 (Codex Session - LoRa Football Count Determinism)

**Net Progress:** Fixed the live LoRa failure where `How many football games do you have` returned `Sorry, LoRa could not finish that request right now` instead of answering from the LaunchBox library.

### What Changed

- **Count parser expanded:** LoRa now treats `how many ... do you have` / `how many ... you have` as library-count questions, matching the way users naturally ask the panel.
- **Football category protected:** football count requests now stay in deterministic browse/count mode and never become title searches or launch attempts.
- **Fast local count path:** football category counts use the gateway's in-memory LaunchBox index first, avoiding the slow backend genre/search path that could time out during a demo.
- **Index ID repaired:** LaunchBox XML `<ID>` values are now carried into gateway index records so football highlights survive the existing browse-ranking filters.
- **No false launch:** the count response returns `game_launched=false` and asks for a title before teeing up anything.

### Verification Used

- `npm test -- gateway/tests/launchbox_ai.compat.spec.js` -> `69 passed`
- Restarted gateway and live-smoked `http://127.0.0.1:8787/api/launchbox/chat`:
  - `How many football games do you have` -> `200` in `323ms`
  - Response: `We have 119 football games in the LaunchBox library... Tell me one of those titles and I will tee it up.`
  - `rounds=0`, `game_launched=false`

### Carry-Forward Rules

1. Category count questions must use local library facts before AI.
2. Broad sports/category questions must not launch a game without user confirmation.
3. If backend genre/search paths are slow, demo-critical category flows should prefer the already-loaded LaunchBox index.

---

## 2026-06-09 (Codex Session - Production Launcher Startup Repair)

**Net Progress:** Reproduced the reported "application would not start" symptom through `start-aa.bat` and found that the app could reach the final banner while still printing failure-looking warnings because the launcher used the heavy gateway `/api/health` route and an 8-second backend health request timeout during warmup.

### What Changed

- **Gateway boot gate:** `start-aa.bat` now waits on the lightweight gateway listener route `/healthz` instead of `/api/health`, so gateway startup is not blocked by a slow FastAPI sub-check.
- **Backend warmup gate:** FastAPI health wait now allows a longer production warmup window: 180 seconds total with 15 seconds per request.
- **No panel behavior changed:** LoRa, Dewey, TTS, LaunchBox, controller, and LED routes were not modified in this pass.

### Verification Used

- Ran `start-aa.bat` after the fix and captured a clean startup:
  - `[OK] Gateway listener is ready.`
  - `[OK] FastAPI backend is ready.`
  - `[OK] LaunchBox gateway route is ready.`
- Live endpoint probes:
  - `http://127.0.0.1:8787/healthz` -> `200`
  - `http://127.0.0.1:8787/api/health` -> `200`
  - `http://127.0.0.1:8000/health` -> `200`
  - `http://127.0.0.1:8787/api/launchbox/platforms?exclude_lora_specialized=1` -> `200`
  - `http://127.0.0.1:8787/assistants` -> `200`

### Carry-Forward Rules

1. Startup gates must use lightweight listener checks first, then heavier readiness checks.
2. A slow backend warmup should not make the gateway look down.
3. If `start-aa.bat` prints the final running banner, verify live ports before treating it as a hard boot failure.

---

## 2026-06-09 (Codex Session - LoRa Atari Count Determinism)

**Net Progress:** Fixed LoRa library-count questions that should be deterministic but were falling through to AI or slow title search. The reported phrases were `How many Atari games do we have in this uh game library` and `How many tar games do we have`.

### What Changed

- **Count parser cleanup:** library-count extraction now handles filler endings like `in this uh game library` and correctly extracts `Atari`.
- **Speech repair:** count-context `tar` / `tari` is treated as a likely spoken `Atari`, not as a title search for `tar`.
- **Atari family count:** `Atari` now counts the live Atari platform family directly instead of asking Gemini or forcing an ambiguous platform clarification. Live platforms are `Atari 2600`, `Atari 7800`, `Atari Jaguar`, and `Atari Lynx`.
- **No AI dependency:** the repaired path returns `rounds=0`, so current Gemini quota errors cannot break this count flow.

### Verification Used

- `npm test -- gateway/tests/launchbox_ai.compat.spec.js --runInBand` -> `68 passed`
- Live smoke through `http://127.0.0.1:8787/api/launchbox/chat`:
  - `How many Atari games do we have in this uh game library` -> `We have 853 Atari games...`, `rounds=0`, `game_launched=false`
  - `How many tar games do we have` -> `I heard that as Atari. We have 853 Atari games...`, `rounds=0`, `game_launched=false`

### Carry-Forward Rules

1. Broad library count questions for known platform families should use local LaunchBox facts, not AI.
2. Speech repair is allowed only when the intended platform is strong and the response says what LoRa heard.
3. Do not let title-search timeouts turn simple platform counts into generic apology messages.

---

## 2026-06-09 (Codex Session - LoRa MAME Launch Truth / 88 Games)

**Net Progress:** Fixed the LoRa path that could say `Launching` after a MAME Launcher Agent timeout even when no game process actually appeared. The reported case was `I want to play 88 games`: LoRa resolved the correct LaunchBox game (`'88 Games`, Arcade MAME) and the ROM was valid, but the older backend timeout rule assumed the Launcher Agent had taken over and returned success without process proof.

### What Changed

- **MAME timeout handling:** Launcher Agent timeouts now check Windows for a newly-started matching `mame.exe` process before suppressing fallback.
- **Fallback launch restored:** if the agent times out and no matching process is visible, the existing detached MAME fallback runs instead of returning a false-positive success.
- **Duplicate prevention preserved:** if a matching process is observed after timeout, the fallback is still suppressed to avoid launching the same game twice.
- **LoRa truth guard:** LoRa now treats backend `direct_unconfirmed` / `could not be confirmed` / `confirmation timed out` results as command-sent-but-not-proven, with `game_launched=false` instead of a confident launch claim.
- **Extracted LoRa fast-path aligned:** the copied `aa-lora/fast_path.js` launch wording now follows the same unconfirmed-result rule.

### Verification Used

- `.\.venv\Scripts\python.exe -m pytest backend\tests\test_no_pipe_agent_routing.py -q` -> `7 passed`
- `.\.venv\Scripts\python.exe -m pytest backend\tests\test_launchbox_router.py -k "unconfirmed or policy_success" -q` -> `2 passed`
- `npm test -- gateway/tests/launchbox_ai.compat.spec.js --runInBand` -> `66 passed`
- Live smoke through `http://127.0.0.1:8787/api/launchbox/chat` with `I want to play 88 games` returned `game_launched=true`, launched `W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe` with PID `29844`, and the process was stopped after evidence capture.
- Launch trace for the live smoke showed `after_launcher_agent_spawn pid=29844`, `mame_return success=true`, and route return `method=direct`, not the prior `direct_unconfirmed` timeout path.

### Carry-Forward Rules

1. Do not mark a LoRa launch as fully launched unless the backend has a confirmed process or a successful concrete fallback launch.
2. Keep `direct_unconfirmed` truthful and smooth in the UI: command sent, not proven opened.
3. For MAME, Launcher Agent timeout alone is no longer launch proof.

---

## 2026-06-09 (Codex Session - LEDBlinky Software-Ready / Physical-Pending)

**Net Progress:** Brought the LEDBlinky lane to an honest upstairs readiness state: software contract is green, the office LED-Wiz board is detected as `FAFA:00F0`, commercial `LEDBlinky.exe` is installed and process-visible, Arcade Assistant direct LED output remains simulation/no logical output device, the AA shim daemon is not built, the drive-root `configs/ledblinky/led_channels.json` and `LEDBlinkyInputMap.xml` are missing, and physical LED output proof remains pending downstairs.

### What Changed

- **Manager/process reconciliation:** Blinky manager status now reports both managed state and OS process state, so it no longer says LEDBlinky is simply "not running" while Windows sees `LEDBlinky.exe`.
- **Truth surface alignment:** `/api/local/led/devices`, `/engine-health`, `/device-doctor/status`, `/ownership-status`, `/appliance-readiness`, `/api/local/blinky/manager-status`, `/translator-status`, and `/validate-xml` now expose compatible evidence fields for physical boards, runtime devices, logical device count, commercial process state, software readiness, physical validation status, and next action.
- **Mapping/export honesty:** missing `LEDBlinkyInputMap.xml` now explains whether the source channel map is missing or whether export sync is the next step. No channel map was fabricated upstairs.
- **Panel/UI truth:** LED panel now visibly separates `LED-Wiz detected` from `physical LED proof complete`. It shows AA simulation mode, LEDBlinky.exe availability/process state, missing drive-root channel map/XML, shim build state, and downstairs validation pending.
- **Chat/TTS context:** Blinky chat context now carries physical validation status so spoken/readable answers match the panel and readiness endpoints.
- **Regression coverage:** added tests for missing channel-map/export wording and for the panel's software-ready/physical-proof separation.

### Verification Used

- `.\.venv\Scripts\python.exe -m pytest backend\tests\test_led_diagnostic_proof_service.py backend\tests\test_led_mapping_service.py backend\tests\test_led_blinky_translator.py backend\tests\test_led_device_doctor_service.py backend\tests\test_led_engine_diagnostics.py -q` -> `35 passed`
- `node gateway\tests\verify_blinky.js` -> passed; node-hid saw one LED-Wiz `FAFA:00F0`; shim pipe unavailable remained truthful.
- `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js` -> `9 passed`
- `npm run build:frontend` -> passed; gateway served frontend build `ea13cd14`
- `cmd /c backend\services\led_engine\build_daemon.bat` -> failed because `cl` is not available; manual Visual Studio Developer Command Prompt build remains required for AA direct-output shim.
- Live endpoints through `127.0.0.1:8787` returned `200` for health, LED status/devices/engine-health/device-doctor/appliance-readiness, Blinky status/manager-status/translator-status/validate-xml.
- Live readiness key fields: `status=software_ready_physical_pending`, `software_ready=True`, `physical_validation_status=pending_downstairs_channel_map_and_roll_call`, `physical_boards=1`, `commercial_process.running=True`.
- Browser smoke at `/assistants?agent=led` showed LED-Wiz detected, AA engine simulation, `SOFTWARE_READY_PHYSICAL_PENDING`, channel map missing, InputMap XML missing, and `Mapping calibration required downstairs`.
- Blinky TTS check: `/api/voice/tts` with `voice_profile=blinky` returned `200 audio/mpeg`, `81964` bytes.

### Carry-Forward Rules

1. Commercial `LEDBlinky.exe` remains the production lighting authority unless the AA shim is built and physically proven.
2. Do not claim physical-ready until the real cabinet passes channel-map calibration, LED roll-call, voice-triggered lighting proof, and proof-history recording.
3. Do not fabricate `W:\Arcade Assistant Master Build\configs\ledblinky\led_channels.json`; create or replace it only through real calibration/proof work.
4. Missing AA shim is degraded direct-output readiness, not a commercial LEDBlinky blocker.

---

## 2026-06-02 (Codex Session - Controller Wizard/Chuck Simple Identity Dropdowns)

**Net Progress:** Implemented the simple, siloed controller identity dropdown mechanic for Controller Wizard and Controller Chuck. Wizard can now mark specific Xbox/XInput-looking endpoints as cabinet hardware and ignore them in Wizard gamepad/configure-all selection. Chuck can now mark specific detected devices/endpoints as Pacto/Paxco 2000T, Pacto/Paxco 4000T, or generic cabinet encoder hardware without offering handheld-controller choices or writing config files.

### What Changed

- **Controller Wizard device routing:** added `Use as gamepad`, `Ignore: Pacto/Paxco Tech encoder board`, and `Ignore: cabinet encoder board` dropdowns on Wizard gamepad device cards.
- **Wizard persistence:** saved ignored devices under the active user's `panels.console_wizard.cabinet_device_exclusions` tendency memory. This stays Wizard-owned and survives restart.
- **Wizard one-click safety:** `/api/local/console_wizard/devices` and the configure-all backend selector now filter Wizard-ignored devices before choosing a gamepad, while returning `ignored_devices` so the UI can show `Ignored by Wizard: ...` and allow undo.
- **Controller Chuck device declarations:** replaced the old rail `Force Profile Override` behavior with a Chuck-only declaration dropdown: `Not an encoder`, `Pacto/Paxco Tech 2000T encoder board`, `Pacto/Paxco Tech 4000T encoder board`, `Cabinet encoder board`.
- **Chuck persistence:** added `.aa/state/controller/chuck_encoder_declarations.json` via a new state-only endpoint, `/api/local/controller/encoder-declarations`.
- **Chuck status/device truth:** `/api/local/controller/status` and `/api/local/controller/devices` now annotate declared devices as Chuck-owned arcade hardware and show `Declared in Chuck: ...` without touching `controls.json`.
- **Removed confusion:** Chuck no longer offers `Xbox 360 Controller`, `8BitDo Pad`, or `Generic XInput Pad` in that hardware declaration dropdown.

### Safety Rules Preserved

- No global `045E:028E` or VID/PID-wide declaration was added. Decisions are fingerprinted from the selected detected device entry, preferring instance `device_id` when present.
- Wizard and Chuck do not share an identity store or business logic.
- Dropdown writes reject voice-mode mutation and do not write emulator configs.
- Wizard ignores affect Wizard visibility/routing only; Chuck declarations affect Chuck status/routing only.

### Verification Used

- `python -m py_compile backend/services/gamepad_preferences.py backend/services/chuck_encoder_declarations.py backend/routers/console.py backend/routers/console_wizard.py backend/services/console_wizard_manager.py backend/routers/chuck_hardware.py`
- `python -m pytest backend/tests/test_controller_identity_declarations.py backend/tests/test_console_gamepad_canonical.py backend/tests/test_controller_board_routes.py -q` -> `23 passed`
- `npm run build --prefix frontend` -> passed

### Carry-Forward Rules

1. Keep this mechanic simple: dropdowns only route device visibility/identity inside the current panel.
2. Do not promote every Xbox-looking VID/PID to Pacto/Paxco. Only remember the specific selected device entry.
3. Keep Wizard and Chuck data stacks siloed. Wizard uses user tendency memory; Chuck uses controller state.
4. If the cabinet has Pacto/Paxco endpoints plus a real Xbox/8BitDo controller, Wizard should ignore only the declared encoder endpoints and still show the real gamepad.

---

## 2026-06-02 (Codex Session - LoRa Launch Stabilization + Console Wizard V1 Scope)

**Net Progress:** Launching from LoRa is working again in the real cabinet flow, RetroArch SNES bezels were restored, the LaunchBox/LoRa browser surface became more usable, and Console Wizard was pulled back into a focused V1 target set. The biggest Control-A-Wizard correction was re-establishing the single configure-all path for current Wizard-owned gamepad/console emulator lanes while keeping Controller Chuck's arcade/cabinet domain separate.

### What Changed

- **LoRa launch path:** reviewed the recent LoRa LIB2C resolver/count/alias/launch-path orders and validated the Donkey Kong Arcade launch flow. The user confirmed Donkey Kong launched and that game launching is now working reliably.
- **RetroArch SNES bezels:** investigated the missing Super Nintendo bezel path and restored the RetroArch/SNES bezel behavior. User confirmed the bezel appeared in live use.
- **LaunchBox/LoRa scrolling:** fixed the central game-grid mouse-wheel dead zone so the main tile area scrolls correctly, not only the side regions.
- **Console Wizard ownership boundary:** locked the panel intent back down:
  - Console Wizard owns handheld/gamepad emulator controls.
  - Controller Chuck owns arcade cabinet/control-panel mappings.
  - Wizard should not default to encoder boards.
- **Configure-all flow:** restored the primary one-button flow as `CONFIGURE ALL WIZARD TARGETS`, with guarded preview/apply/backup/restore behavior for the current Wizard-owned emulator lanes.
- **Gamepad detection fix:** Console Wizard now scans/selects handheld/gamepad devices and rejects arcade encoder boards as default Wizard devices.
- **V1 emulator scope cleanup:** Xenia and Vita3K were removed from the visible/current-version Console Wizard GUI because they are not installed for this cabinet release.
  - Backend policies now classify Xenia/Vita3K as deferred/parked, not live/actionable.
  - They were removed from live-write allowlists and active Wiz capability registries.
  - Frontend configure-all chips/counts filter them out defensively.
  - Dashboard no longer renders dedicated Xenia/Vita3K lanes.
  - They remain only as backend/audit knowledge for a later cabinet version.

### Root Causes Preserved

- The Xenia/Vita3K issue was not a detection failure. The source of truth still said they were supported live Wizard targets, so the UI correctly surfaced them as `[NOT INSTALLED]`. The fix was to park them explicitly across backend policy, frontend visibility, configure-all summaries, and Wiz capability knowledge.
- The encoder-board issue was a domain-boundary regression. Wizard's gamepad flow was allowed to promote arcade/control-panel hardware that belongs to Controller Chuck.
- The configure-all value proposition is the current win. Per-emulator specialty buttons can wait unless a specific customer workflow proves they are worth the added surface area.

### Verification Used

- `python -m pytest backend/tests/test_console_wizard.py backend/tests/test_console_wizard_domains.py backend/tests/test_chuck_voice_write_rejection.py backend/tests/test_wiz_constitution.py -q` -> `105 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__` -> `158 passed`
- `npm run build:frontend` -> passed
- restarted backend on port `8000`
- live gateway dry-run against `/api/local/console_wizard/auto-configure-all`
  - returned 9 current lanes only: `cemu`, `dolphin`, `duckstation`, `pcsx2`, `ppsspp`, `redream`, `retroarch`, `rpcs3`, `yuzu`
  - no `xenia`
  - no `vita3k`
  - no missing emulator count
- in-app browser verification at `http://127.0.0.1:8787/console-wizard`
  - page shows 9 Wizard targets
  - preview chips show no Xenia/Vita3K
  - no `[NOT INSTALLED]` emulator chips

### Carry-Forward Rules

1. Keep Wizard and Chuck domains separate: Wizard = handheld/gamepad emulator controls; Chuck = arcade/cabinet/control-panel mappings.
2. Do not re-promote Xenia or Vita3K into the V1 Console Wizard GUI unless the cabinet release actually installs and supports those emulators.
3. Preserve the one-button configure-all flow as the primary Console Wizard sale. Add per-emulator buttons only when a real workflow demands them.
4. When a not-installed emulator appears in the Wizard preview, first check backend domain policy/default visibility/live-write allowlists before treating it as a frontend chip bug.
5. Keep the LoRa launch pipeline tied to the shared platform resolver and count-path/alias contract so "Donkey Kong arcade" continues to resolve and launch through the same canonical path.

---

## 2026-06-01 (Evening) | LoRa Platform-Resolution SSOT Convergence - Steps 1-3 of 5 (Claude directs / Codex implements)

**Net Progress**: Escalated the LoRa "missing inventory" fix into a comprehensive **platform-resolution single-source-of-truth convergence** (campaign "LIB-2C") after confirming the owner's "How many Sega 32 games?" bug was the 4th face of one systemic disease: **5+ divergent platform-alias maps** across gateway + backend + frontend. Ran a 5-order campaign - **Steps 1-3 complete and verified** (Claude verified EACH change against the LIVE code and re-ran the suites; Codex implemented). **The owner's repro is FIXED and confirmed on the live backend.** Working tree only - NO commits/push.

**Method**: Claude = traffic director (writes orders to the Human-Auditable Code Standard, verifies each diff vs live code, re-runs tests). Codex = implementation. One order per step; fix -> verify -> next.

**Live-traced root cause**: the deterministic COUNT fast-path classified platforms with the static `PLATFORM_ALIASES` map (gems/aa-lora/parsers.js); "Sega 32" was not a key -> misread as a title -> "could not find." Inventory (Codex, Claude-verified) found the canonical live-data resolver was TRAPPED module-private in `gateway/tools/launchbox.js` - which is exactly why every other path grew its own map. Re-sequenced the count-path fix ahead of the alias-contract redesign to land the owner's visible win first.

**Step 1 - Shared resolver foundation (DONE, verified)**: extracted the live-data resolver into **`gateway/services/platformResolver.js`** (single source); hardened it to expose ambiguity (`resolvePlatform -> { canonical, candidates, ambiguous }`); routed `filter_games` / `search_games` / `get_random_game` through it (fixed `get_random_game` forwarding raw - a LIB-2 gap); URL-keyed metadata cache; offline unit tests. fastapiUrl handled by parameterizing `getPlatformMetadata(fastapiUrl)` - no orphaned global, `launchboxAI.js` untouched.

**Step 2 - Count/inventory path migrated (DONE, verified LIVE)**: count path now classifies platforms via the shared resolver (title aliases still first; static map left for Step 4). Ambiguous platforms now **list candidates** ("Which system: Sega 32X, Sega Saturn, ...?") with a working two-turn follow-up. Caught + fixed a live edge case (**Genesis Gun Games** shadowing "Genesis" -> `preferPrimaryLibraryCandidates`, applied only to partial matches). **OBSERVED on live backend (127.0.0.1:8000), rounds=0**: "how many Sega 32" -> **35 Sega 32X**; broad "Sega" -> candidate list (no guess); follow-up "Genesis" -> **757 Sega Genesis**; "Pac-Man" -> title count (regression intact). 53 tests green.

**Step 3 - Canonical alias contract (DONE, verified offline)**: redesigned `/api/launchbox/platform-aliases` from 7 keyword family-buckets into a **live-validated nickname->canonical contract** (`build_platform_alias_contract` in `backend/services/platform_names.py`); consolidated the scattered nicknames into ONE curated backend source; every target validated against the live platform list, **dead/ambiguous targets dropped + WARNED** (fail loud / don't lie; production passes the logger). Nicknames now resolve: **mega drive -> Sega Genesis, psx/ps1 -> Sony Playstation, tg16/pc engine -> NEC TurboGrafx-16**. 56 gateway tests + backend route test green. **CAVEAT**: the running FastAPI on :8000 did NOT reload -> Step 3 verified by unit tests + the working-tree route, **NOT yet against the live running service**.

**Cleared**: Codex-flagged failure `test_get_games_platform_normalization_failure_is_graceful` - verified (traceback + `normalize_platform` unchanged) to be **pre-existing and unrelated** (a real pre-existing `/games` graceful-degradation gap, out of scope here).

**Remaining (Steps 4-5)**:
- **Step 4** = migrate the LAUNCH path (`parseRequestedGame` in parsers.js, `fast_path.js`, the inline-launch route, `refinementParser.js`) onto the shared resolver + DELETE `PLATFORM_ALIASES`. **Highest regression-risk step** - it sits on the launch/disambiguation flow the owner calls "perfect," and `parseRequestedGame` does sync embedded-token matching (migration makes it async). Needs a heavy launch-regression net + owner by-ear test.
- **Step 5** = migrate `launchboxIndex.js` (Dewey/media) + Dewey's own `_PLATFORM_HINT_ALIASES` + frontend `LAUNCH_PLATFORM_SUFFIXES` + DELETE `PLATFORM_HINT_ALIASES`.
- **Pending**: live-backend reload + a full behavioral pass to confirm Steps 1-3 on the running cabinet.
- Leftover gateway maps are documented (temporary comments added) and harm nothing live - the inventory-lying disease is fixed; what remains is SSOT cleanup.

**Decisions**:
- **NO push** (owner directive, reaffirmed). Origin still points at the stale `Arcade-Assistant-Basement-Build` (wrong ~100k-line diff + embedded PAT). **Owner go-forward ship plan: create a NEW repository seeded with the latest LaunchBox LoRa build** rather than reconcile the wrong remote ("a non-starter"). Working tree only until then.
- Re-sequenced count-path ahead of alias-contract to front-load the owner's visible fix.

**Standing constraints**: Human-Auditable Code Standard embedded in every order; keep gemini-2.5-pro; verify by BEHAVIOR; no commits.

**Order artifacts (W: root, uncommitted)**: `CODEX_ORDER_LORA_LIB2C_PLATFORM_RESOLUTION_SSOT_2026-06-01.md` (master) + `_STEP1_SHARED_RESOLVER` / `_STEP2_COUNT_PATH` / `_STEP3_ALIAS_CONTRACT`. (`LIB2B_COUNT_PATH` superseded + deleted.)

**Files (working tree, uncommitted)**: gateway/services/platformResolver.js (new), gateway/tools/launchbox.js, gateway/gems/aa-lora/conversation_engine.js, gateway/gems/aa-lora/parsers.js (comment), gateway/routes/launchboxAI.js, gateway/services/launchboxIndex.js (comment), backend/services/platform_names.py, backend/routers/launchbox.py, + tests.

**Step 4 - Launch/browse embedded-platform extraction migrated (DONE, verified offline)**: the two remaining static-map consumers (`parseRequestedGame` in parsers.js, `extractPlatformHintFromText` in conversation_engine.js) now route through ONE shared resolver-backed helper `extractPlatformFromText` (platformResolver.js:263); both KEEP their signatures (cached-metadata default) so launch callers are unchanged; metadata warmed once at `handleLoRaChat` entry. **`PLATFORM_ALIASES` / `SORTED_PLATFORM_ALIASES` DELETED - grep-proven gone from all gateway code** (single source achieved for the launch path). 58 gateway tests green incl. the magic-preserving assertions ("007"/"play pac-man" -> platform null, so multi-platform disambiguation still fires) + new launch cases (Galaga arcade 1981, Sonic mega drive -> Sega Genesis, 007 on gba). Clean refactor, no hacks. Full gateway Jest blocked only by `spa_shell.spec.js` (boots the whole gateway server, times out - environmental/pre-existing; Step 4 runs per-request, not at boot).

**STATUS - the LoRa panel is functionally COMPLETE (pending live verify).** The inventory-lying disease is cured: every platform-RESOLUTION path (count, browse, launch) reads the one shared resolver; the static maps that caused the drift are deleted. Steps 1-4 done. NOT done: (1) LIVE VERIFICATION - the running backend AND gateway still serve OLD code (neither reloaded), so a restart + owner by-ear pass is the real finish line; (2) Step 5 RE-SCOPED - its targets (`launchboxIndex.js` media hints, `dewey_chat.py` `_PLATFORM_HINT_ALIASES`, frontend `LAUNCH_PLATFORM_SUFFIXES`) are platform-HINT/preference/suffix maps in 3 different runtimes (no shared module possible), mostly Dewey's concern - NOT LoRa resolution. Verdict: fold Step 5 into a future Dewey pass; do not pad LoRa with it.

**Session close**: 2026-06-01 ~23:31 owner-time. Owner took the (partial) win and deliberately did NOT boot the app (a boot = a 2-hour rabbit hole at this hour - correct call). Resume tomorrow, fresh session.

---

### CARRY-FORWARD LESSONS (panel-to-panel - today's CONTENT won't transfer to Dewey, but these PRINCIPLES will)
1. **Verify against the LIVE code, always - never trust a handed-in plan, a Codex summary, or a green test at face value.** This caught the most this session: the prior LIB2 order didn't actually cover the count path; a Codex-flagged "failing test" was genuinely pre-existing (proved it by reading the traceback); Codex had quietly changed the foundation file (caught by reading it); mocked/fixture tests do NOT prove live plumbing (the `fastapiUrl` cold-cache trap). Pasted plans are written against a different snapshot - reconcile every claim against the W: tree first.
2. **A symptom is often one face of a systemic disease.** "How many Sega 32?" was not a count bug - it was the 4th face of a 5+-map platform-resolution single-source-of-truth disease. A one-line patch would have left the disease to resurface months later (the owner's own hard-won lesson). For each panel: look for the systemic version of a symptom before patching.
3. **Comprehensive != reckless. Make big changes AUDITABLE + SEPARABLE + REVERSIBLE.** The method that worked: inventory every site first -> establish ONE canonical source -> migrate consumers as separate, individually-verified steps -> regression-net the parts that already work -> a STOP-and-report checkpoint when scope exceeds one safe pass. A 5-order campaign, fix -> verify -> next. Reuse this shape for Dewey.
4. **Protect the magic.** When a path already delights the owner (LoRa's "007" launch disambiguation), the migration MUST preserve it with an explicit regression net + the owner's by-ear test as the definition-of-done. Identify what already works on each panel and guard it before changing anything near it.
5. **Reversibility is what makes boldness safe.** Everything stayed working-tree-only (no push) - so the single riskiest change (the launch-path migration) was safe to attempt because we could revert just that one step. Keep the no-push posture until the new repo exists.
6. **Sequence for the owner's visible win.** Re-sequenced the count-path fix AHEAD of the alias-contract redesign so the owner SAW his exact bug fixed first. Front-load the visible win - it validates the work, and morale matters.
7. **THE HUMAN-AUDITABLE CODE STANDARD IS THE THROUGH-LINE.** Every order embedded `CODE_STANDARD.md` (fail loud / don't lie / leave the why) and demanded OBSERVED verification, not "should work." The orders/prompts being orchestrated are themselves artifacts a human must be able to read COLD someday - they are written to be human-readable and human-auditable ON PURPOSE. That is the industry-standard, best-practice discipline, and it carries panel-to-panel, every panel, no exceptions. Concrete wins today: stopped the appliance saying "we don't have Sega 32" when it owned 35 (a lie); dead aliases dropped + WARNED, never silently emitted; cold cache degrades to "no hint" with a debug log, never a crash.

### KNOWN CROSS-PANEL ISSUE (will affect Dewey too) - voice / latency timing
The panels' "magic-killer" is LLM-side latency + TTS dead-air, NOT the TTS engine. gemini-2.5-pro thinks ~5-15s before replying (measured pro 4.7-8.6s vs flash 1.1-2.3s); the frontend awaits the FULL reply before speaking (EngineeringBaySidebar.jsx ~:402/447). The cure is the `gemini-proxy` `thinkingConfig.thinkingBudget` cap (Antigravity's domain; spec written - `ANTIGRAVITY_SPEC_GEMINI_PROXY_2026-06-01.md` - but still UNDISPATCHED). **Blinky's TTS timing is the GOLD STANDARD** the owner wants replicated across all 9 panels. Until the proxy thinkingBudget ships, nothing feels fast - so on Dewey, expect the same latency symptom and remember the cure lives in the PROXY, not the panel.

### NOTE TO NEXT SESSION (you, tomorrow - get us back in fast)
- Read this entry + the `lora-platform-convergence` and `prefer-comprehensive-over-incremental` memories. LoRa panel = DONE (Steps 1-4, verified offline; owner's repro fixed live).
- IMMEDIATE first move if the owner wants to close LoRa out: guide a backend + gateway restart, then run the by-ear script - "how many Sega 32 games" -> 35 Sega 32X; "how many mega drive games" -> Sega Genesis; "how many sega games" -> asks which; "play 007" -> offers platforms; "Sonic on genesis" -> launches on Sega Genesis. If those sing, LoRa is shipped-quality pending the new repo.
- THEN the next panel is **Dewey**. Apply the SAME method (Claude directs human-auditable orders -> Codex implements -> Claude verifies vs LIVE code). Watch for the voice/latency issue above. Step 5's Dewey/index/frontend-suffix cleanup folds into the Dewey pass.
- Ship plan: a NEW repo seeded with the latest LaunchBox/LoRa build (do NOT try to reconcile the stale `Arcade-Assistant-Basement-Build` remote - the owner has ruled that a non-starter). Working tree only until then.
- The goal the owner named many sessions ago, still the north star: get the whole Arcade Assistant **across the finish line and make it an appliance.** As of tonight we are measurably closer than this morning - one panel converged onto a single source of truth, and a repeatable, auditable method proven end-to-end.

---

## 2026-06-01 | LoRa hardening + library stale-cache root-caused + 3 research papers + Windows-update lockdown discussed (Claude session w/ greg)

**Session summary**: Continued panel-by-panel hardening on LaunchBox LoRa via the Claude→Codex loop (Claude
writes orders to the Human-Auditable Code Standard; Codex implements; Claude verifies EACH change against the
LIVE code, not Codex's summary). Ingested 3 Gemini deep-research papers; root-caused LoRa's "missing the entire
32X library / wrong Pinball launch"; reconciled the owner's custom architecture gem; discussed baking a
Windows-Update lockdown into the cloned cabinet image. NO commits/push (origin still wrong — see constraints).

**Research ingested → GO decisions** (full verdicts in the RESEARCH_INBOX files):
- Phase-1 (latency/muteness): GO — keep gemini-2.5-pro; cap `thinkingConfig.thinkingBudget` + size
  `maxOutputTokens` headroom (≥4096; 20–30% over the budget) at the `gemini-proxy` chokepoint. This is the
  SPEED + never-mute lever; it lives in the proxy (Antigravity) and is still UNDISPATCHED.
- Phase-2 (tool calls): GO — `thoughtSignature` rides on the `functionCall` part, so a thought-filtering proxy
  is signature-safe; tool panels (LoRa) want `thinkingBudget:-1` or ≥1024, `maxOutputTokens`≥4096, non-stream
  tool turns.
- Phase-3 (deep-dive): added proxy-side principles → don't "lobotomize"/preserve thought structure (our
  Gemini↔Claude proxy translation is the top flattening risk), `systemInstruction` as a binding role, public
  endpoint, includeThoughts/typed config, tiered inference. Folded into ANTIGRAVITY_SPEC §6.
- ⚠️ CONFLICT: one paper says 2.5-pro REJECTS `thinkingBudget:0` (HTTP 400, floor 128); the deep-dive says
  0/omit turns thinking OFF for pro. VERIFY live before trusting either.

**Architecture verified vs live code (corrects HANDOFF_2026-05-31)**:
- LoRa's live chat = gateway Claude-format tool loop (launchboxAI.js `handleLoRaChat` → `executeToolCallingLoop`
  → `callClaudeAPI` provider DISPATCHER); provider chosen by `panel_config`. DECISION: keep LoRa on 2.5-pro.
- `/api/local/lora/chat` → `lora_service.py` is the LEGACY/VOICE path (VoicePanel uses it).
- Muteness landmine was live in 5 services: gunner, vicky, sam, lora, blinky (NOT wiz — wiz_service already
  fixed but DEAD; Console Wizard routes to Chuck).
- TTS dead-air is LLM-side (frontend awaits full reply before speak — EngineeringBaySidebar.jsx ~:402/447),
  not TTS; cure = proxy thinkingBudget.
- Library is ~14,000 games / 47 platforms (NOT the handoff's 9000/20).
- Wiz DECISION: give Wiz its OWN brain + a SHARED controller-detection module (extract Chuck's detection).

**Code changes via Codex (each Claude-verified vs live code; working tree only)**:
- T1-A muteness sweep — gunner_chat_service, vicky_service, sam_service, blinky_chat_service + dewey_chat now
  mirror doc_service (4096 → retry 8192 → graceful never-empty fallback; never raise on empty). Live-endpoint
  200-check pending backend-up.
- T1-B output sanitize — Blinky `[mode=audience]` strip (copies Chuck's `_strip_turn_context_tag`); 6 panel
  routers (blinky_chat, chuck, gunner_chat, vicky, sam, lora) now `logger.exception` the raw error + return a
  sanitized panel-voiced detail (grep confirmed no `str(exc)` leaks).
- LoRa Step 3 (hygiene) — lora_service voice-path muteness fix + LaunchBoxPanel.jsx routes 6 launch/error
  sites through `sanitizeUiErrorMessage` (raw kept in console).
- LoRa Step 4 (resilience) — AbortController timeouts on launch/library/resolve/Big-Box fetches + bounded
  voice-WS reconnect (3 tries, only on unexpected close); Claude caught + had Codex fix a reconnect-counter
  that wasn't reset on a successful reopen.
- LoRa Step 5 (model SSOT + WS reset) — converged 3 conflicting Gemini defaults (ai_config.py /
  panel_config_resolver.js / adapters/gemini.js) to ONE source (`DEFAULT_GEMINI_MODEL='gemini-2.5-pro'` +
  documented Python mirror); all callers read `getEnvGeminiModel(panel)`; fail-loud warning on hardcoded-
  fallback use; telemetry reports the model ACTUALLY returned (else 'unknown'). 9 files; verified to the
  elevated standard (grep-proven single source).

**LoRa library-grounding — ROOT CAUSE FOUND** (owner: missing the entire 32X library; asked Pinball FX, got NES Pinball):
- STALE SPLIT CACHE. `backend/services/launchbox_json_cache.py` `_ensure_loaded()` loads
  `<DRIVE>/.aa/launchbox_games.json` if it merely EXISTS — NO freshness check. That file = **Dec 7 2025**;
  `…/LaunchBox/Data/Platforms/Sega 32X.xml` = **May 5 2026** (35 games, incl. `<Title>NBA Jam Tournament
  Edition</Title>`). `filter_games` + `/api/launchbox/games` read the STALE cache (launchbox.py:2245);
  `resolve` reads the FRESH parser. SSOT violation (Rule 2). `dewey_chat.py` reads the same stale .aa json
  directly (:468/:1209) → hurts Dewey too.
- ⚠️ CORRECTION (Order-1 verify, same day): Codex observed the STALE Dec-2025 cache ALREADY contained the 35
  Sega 32X games incl. NBA Jam — so the staleness was a REAL latent defect (now fixed: mtime freshness guard in
  launchbox_json_cache.py, rebuilds from XML) but it was NOT the cause of the owner's "missing 32X" symptom.
  Claude's "May-2026 mtime ⇒ new/missing content" inference was WRONG (the May edit was a metadata touch; the
  32X games + NBA Jam predate it and were in the library, and the stale cache, all along). Leading NEW
  hypothesis (code-backed, UNCONFIRMED): `json_cache.filter_games` does an EXACT platform match
  (`g['platform']==platform`); the data's platform string is "Sega 32X", so a query for "32X"/"32x" returns
  ZERO → "entire 32X library missing." That's an awareness+matching bug → Orders 2 (inject canonical platform
  list) & 3 (tolerant platform match + confirm), NOT cache. Reproduce to confirm. Real library ≈ 9,845 games /
  47 platforms (the earlier "14k" was a stale doc); minor 9,889-vs-9,845 parser-vs-build count delta to reconcile.
- Pinball FX = separate matching/awareness bug: `Pinball FX3.xml` (92 tables, Oct 2025) IS present + in cache;
  lexical fuzzy (rapidfuzz, 70%) matched "pinball"→NES Pinball; LoRa didn't know Pinball FX3 is a platform.
- System prompt ALREADY says search-before-promise + pass platform hints → fix is data freshness + platform
  awareness, NOT a prompt rewrite. Fresh-rebuild path already exists (`_load_from_parser`); rebuild script =
  `scripts/build_launchbox_cache.py` (manual → why it's stale).
- FIX = 3 orders: (1) cache freshness guard (rebuild from parser when .aa json older than newest XML) +
  regenerate — **Order 1 written + handed to Codex** (CODEX_ORDER_LORA_LIB1...); (2) facet index (plain dicts,
  NO splay/5-wise hashing) + JIT inject platform/genre/count snapshot into LoRa's prompt; (3) platform-aware
  resolve + confirm-before-launch.

**Owner's custom architecture-gem reply — reconciled**: AGREED (horsepower≠fix; build catalog from XML; JIT
inject library awareness; backend-only + mediated endpoints). CORRECTED: it MISSED the verified stale-cache
root cause (reasoned from design docs, not live dates); it conflated the C# bridge "outbound /api/game/start
notification" (live SESSION state — orthogonal to LOOKUP; unverified, possibly stale) with the lookup fix; and
it over-engineered (5-wise independent hashing, splay trees, linear probing) — REJECTED per CODE_STANDARD (a
dict is already O(1); clever-not-auditable). Owner kept 2.5-pro (rejected "drop to 2.0-flash"; flash is
sunsetting anyway).

**Windows-Update lockdown / cabinet hardening (NEW — discussion only, no code yet)**:
- Owner: cloned W: drive → arcade cabinet; Windows updates break the build; bake "never update" into the drive?
- Yes — standard kiosk/appliance practice; clones with the OS image (lives in registry/services/policy/tasks on
  the OS partition — confirm the cloned drive includes Windows). Robust = LAYERED: Group Policy (Configure
  Automatic Updates=Disabled) + registry policy + disable services `wuauserv`/`UsoSvc`/`WaaSMedicSvc`
  (self-healer; needs ownership) + disable UpdateOrchestrator scheduled tasks + optional metered/firewall
  allowlist. One switch alone gets healed back by WaaSMedicSvc.
- Strategic option: Windows IoT Enterprise LTSC (purpose-built appliance OS, ~10yr no feature updates). Win10
  is past EOL (Oct 2025).
- Tradeoff: no security patches; cabinet isn't air-gapped (Supabase/Gemini) → mitigate w/ firewall allowlist.
- PLAN: scripted, version-controlled, REVERSIBLE PowerShell "cabinet lockdown" in the Tier-3 golden-image build.
  Not written yet; offered to check clean_for_clone.bat/deploy-to-golden.bat + draft it.

**Artifacts created this session (W: repo root, all uncommitted)**: RESEARCH_INBOX_2026-06-01.md (verdict),
RESEARCH_INBOX_2026-06-01_TOOLCALLS.md, ANTIGRAVITY_SPEC_GEMINI_PROXY_2026-06-01.md, CODEX_PROMPT_LORA_2026-06-01.md,
CODEX_PROMPT_T1A_MUTENESS_2026-06-01.md, CODEX_PROMPT_T1B_SANITIZE_2026-06-01.md,
CODEX_PROMPT_LORA_STEP3_HYGIENE_2026-06-01.md, CODEX_PROMPT_LORA_STEP4_RESILIENCE_2026-06-01.md,
CODEX_PROMPT_LORA_STEP5_MODEL_SSOT_2026-06-01.md, CODEX_ORDER_LORA_LIB1_CACHE_SSOT_2026-06-01.md.

**Open / pending**:
- Codex Order-1 (cache SSOT/freshness) output INCOMING → Claude verifies.
- Antigravity: gemini-proxy spec (T1-C) UNDISPATCHED — the speed/never-mute lever; nothing is fast until it ships.
- Ship-blocker: origin remote still = stale Arcade-Assistant-Basement-Build; ~147+ uncommitted files; a PAT is
  embedded in the remote URL → rotate.
- Live-endpoint behavioral verification of T1-A/T1-B (pending backend up).
- Owner cabinet checks: LoRa Dewey-handoff echo/amnesia (code says handled — verify by ear), 32X visibility
  after cache fix.
- Queued: LoRa Orders 2 (catalog+JIT) & 3 (confirm-launch); Wiz own-brain+detection; Windows-update lockdown
  script; Dewey direct-read of the stale .aa json.

**Standing constraints reaffirmed**: NO commits/push (working tree only) until origin is fixed; every
Codex/agent prompt embeds the full Human-Auditable Code Standard preamble (owner directive 2026-06-01); keep
gemini-2.5-pro; verify by BEHAVIOR, not a green build.

## 2026-05-30 | Pre-Basement Wave 3 - Verified 4 fixes, implemented 1 (player round-trip)

**Net Progress**: Verified all four Wave 3 architecture fixes (#17 Vicki mic, #18
Lora auto-launch, #2 Lora library context, #14 Vicki session dropdowns) against
the live W: code before editing. Three were stale or already-done; only the FIX
#14 broadcast hardening was genuinely needed. Implemented that one. User approved
this scoping ("skip auto-launch; do the real equivalent for the rest").

**Verification findings (no change needed)**:
- #17 (mic/partial transcripts): FALSE PREMISE. useGemSpeech streams to gateway
  /ws/audio which uses batch Whisper and emits exactly one final transcription
  per utterance (gateway/ws/audio.js:354-361). No partials, no isFinal, single
  transcript->chat path (VoicePanel.jsx:402). An isFinal guard would be a no-op.
- #18 (single-result auto-launch): ALREADY EXISTS for the voice/chat "play X"
  flow (LaunchBoxPanel.jsx:1711, 1837, 1906 all do length===1 -> launchGame).
  The only gap is the browse-grid text filter, where auto-launch would be
  surprising; user chose to skip it.
- #2 (Lora library context): ALREADY WORKS. Lora answers "do we have X" via the
  search_games tool + a deterministic fast path, and the frontend already sends
  extraContext.stats/availableGames/currentFilters (LaunchBoxPanel.jsx:2216-2236)
  which the gateway injects into the system prompt. The prompt's proposed
  top-level "library" payload would have been ignored by the gateway.

**Change applied (#14 - player assignments now round-trip through the broadcast)**:
- backend/routers/profile.py: added `players: List[SessionPlayer]` to
  PrimaryProfilePayload and persisted it in _build_primary_profile_object so
  GET /profile/primary returns it.
- frontend/src/panels/voice/VoicePanel.jsx: broadcast profilePayload now includes
  `players: normalizedPlayers` (the local profile path already carried it; the
  primary/broadcast path did not).
- frontend/src/context/ProfileContext.jsx: primary-only fallback now reads
  primaryData.players instead of hardcoding []. Closes the reset-to-None gap when
  only the primary profile is present (fresh drive / cross-cabinet).

**Verification**: vite build exit 0 (4.79s); py_compile profile.py + launchbox.py
OK; esbuild parse OK for VoicePanel.jsx + ProfileContext.jsx. Diff ~16 lines / 3
files. No new npm/pip dependencies. No Edge Functions or RLS touched. AI remains
cloud-dependent (Supabase whisper-proxy / gateway Gemini).

## 2026-05-30 (Evening Session 2) | Panel-by-Panel Punch List Walkthrough

**Session Summary**: User conducted a full panel-by-panel walkthrough of all
Arcade Assistant panels to compile a pre-basement punch list. 22 items identified
across 9 panels. Model upgrade to gemini-3-pro validated -- intelligence layer is
strong, infrastructure needs tightening.

**Key Findings**:
- CRITICAL: Dewey + Sam AI chat completely down (gemini-proxy Edge Function 404)
- CRITICAL: Wiz emulator configs all broken overnight (possible Phase 1-3B regression)
- HIGH: Lora can't see her game library + single-result won't auto-launch
- HIGH: Doc has no diagnosis toggle (mic always hot, violates chat/diag principle)
- HIGH: Vicki session dropdowns don't populate with saved profiles
- HIGH: Vicki prompt claims mic not working while processing speech
- HIGH: Wiz chat responds as Chuck (persona misroute)
- Blinky TTS timing confirmed as gold standard for all 9 panels
- F9 hotkey activation confirmed WORKING
- Champion trophy asset generated and placed for Sam

**Architectural Decision**: ALL AI must remain cloud-dependent via Supabase proxy
layer. This enables provider-swap flexibility. Do NOT reroute panels to local
engineering_bay/ai.py. The Supabase Edge Function is the model switch.

**User Sentiment**: "We made a month's worth of progress in 3-4 days." Gemini 3
Pro upgrade described as "magical" and "game-changing." Blinky LED capabilities
confirmed real -- full pipeline from AI action blocks to hardware. Lora game
launching "absolutely perfect" for Pac-Man and Atari.

**Next Session**: Pick up punch list execution. Prioritize CRITICAL items first
(deploy gemini-proxy, investigate Wiz regression). Full punch list artifact at:
`implementation_plan.md`

---

**Panel Testing Observations** (user-reported, pre-basement audit):

### Lora (LaunchBox) - gemini-3-pro Impact
- **Improved**: Contextual understanding is "much more fulfilling and magical."
  Pac-Man launch was perfect. Atari query handled well.
- **BROKEN**: Lora is unaware of games in her library. Asked about Nintendo DS
  driving games -- 3 are clearly visible in the menu, but she said none exist.
  She cannot query the game catalog effectively for specific filtering (platform
  + genre). This is likely a context window / RAG issue -- the game list is not
  being injected into the AI prompt, or the search doesn't filter by platform
  before answering.
- **Priority**: HIGH. This is the "wow factor" gap. Model upgrade made her smarter
  at conversation but she still can't see her own inventory.

### Dewey - Transcription Latency
- **Issue**: Pressing the microphone button results in slow transcription. Noticeable
  delay before Dewey processes what was said.
- **Priority**: MEDIUM. Compare against Blinky's pipeline to identify bottleneck.

### Blinky - TTS Gold Standard
- **Status**: TTS timing is "dialed in perfectly." User wants Blinky's TTS timing
  replicated across all 9 panels. Blinky should be the reference implementation
  for voice output latency and pacing.
- **Action**: Audit Blinky's TTS config (voice ID, chunk size, streaming settings)
  and document as the baseline for other panels.

### Doc - Missing Diagnosis Toggle
- **Issue**: `diagPermanent: true` in DOC_PERSONA locks sidebar into diagnosis
  mode with no toggle. Backend `_ALWAYS_DIAGNOSIS = {"doc"}` forces diagnosis
  prompt regardless of frontend state. No way to cut off listening.
- **Also**: Mojibake in SystemHealthPanel.jsx section divider comments (line ~72).
- **Priority**: MEDIUM. Needs chat/diag toggle like Chuck has.

### F9 Hotkey - Needs Hardening
- **Status**: F9 -> Dewey overlay works but pipeline has 3 disconnected layers
  (backend keyboard listener, quarantined HotkeyOverlay component, AHK script
  on F1, and App.jsx overlay mode). Needs consolidation before basement deploy.
- **Priority**: HIGH. Cabinet help button must be rock solid.

---

## 2026-05-30 | Controller Chuck V2 Phase 3B - Architectural Fixes (F-10, F-12, F-11, F-14, F-03)

**Net Progress**: Implemented the 5 remaining architectural findings from the V2
audit. Every claim was re-verified against the live W: tree first; several Phase
1-3A fixes had already landed (known_encoders.json expanded; launchbox.py now
imports the correct generate_mame_config - former F-09), so this batch built on
the current code, not the audit's original snapshot. All modified files compile
(py_compile) and both touched JSX files parse (esbuild).

**Changes Applied**:
- **F-10 (voice guard on writes)**: `EngineeringBaySidebar.jsx` gained an optional
  `onModeChange` prop plus an effect that reports the live turn mode
  ('chat'|'voice'); additive, other personas unaffected. `ControllerChuckPanel.jsx`
  lifts that mode into a `turnMode` state and a mode-aware `getChuckHeaders`
  builder, and routes the 4 panel-owned writes (mapping apply/reset,
  config-apply/restore) through it so the backend reject_voice_write guard can
  finally evaluate voice turns. cascade/apply was already correct and left alone.
  Read calls still use the plain chuckHeaders factory.
- **F-12 (Sacred Button Law on bulk writes)**: extracted `validate_sacred_law`
  from `ControllerBridge` into a module-level function in controller_bridge.py
  (instance method now delegates); `controller.py:validate_mapping_structure`
  calls it per button as a non-blocking warning. This covers /mapping/preview and
  /mapping/apply (the routes that accept arbitrary mappings). /mapping/reset and
  /admin/golden-reset restore the blessed factory-default file and cannot
  introduce deviations, so they are intentionally not gated.
- **F-11 (orphaned ipac_service)**: added a guarded POST endpoint
  `/api/local/controller/ipac/mode-switch` in chuck_hardware.py
  (require_scope config + reject_voice_write + ensure_writes_allowed) that calls
  get_ipac_service().apply_hardware_mode and logs the change.
  IPACManagerService.__init__ now warns once if WinIPAC.exe is absent.
- **F-14 (I-PAC profiles unreachable)**: made BoardCapabilities.from_board_type
  resilient via an alias map (product names / families resolve to ipac2/ipac4/
  zerog), added BoardCapabilities.from_board(board) and MappingService.for_board(),
  and wired the chuck-package validate_mapping_structure to select the profile
  from the mapping's own board block. Profiles are now reachable from real board
  data. NOTE: the controller.py write path uses its own validator and still does
  not consume chuck MappingService - wiring that is a separate, larger task.
- **F-03 (multi-emulator config plumbing)**: added get_key_mapping_rules() to
  emulator_registry.py and routed launchbox.py's MAME generation through it.
  Plumbing only - generate_mame_config does not consume the rules yet (documented).

**Verification**: py_compile OK for controller_bridge.py, controller.py,
chuck_hardware.py, chuck/ipac_service.py, emulator_registry.py, launchbox.py,
chuck/mapping.py. esbuild parse OK for ControllerChuckPanel.jsx and
EngineeringBaySidebar.jsx. Grep checks 8-11 pass (eslint not configured in repo,
so not a build gate). No unrelated files touched.

## 2026-05-30 | Chuck Phase 3A P1 Quick Fixes

**Net Progress**: Completed the scoped Chuck Phase 3A P1 batch for F-06,
F-08, F-09, and F-16.

**Changes Applied**:
- **F-06 Pacto placeholder IDs**:
  `backend/services/chuck/pactotech.py` now uses reserved
  `0x0000:0x0000` placeholder IDs and documents that real PactoTech USB
  enumeration is still required; name-based detection remains the active
  fallback.
- **F-08 MAME router voice guard**:
  `backend/routers/emulator_mame.py` imports `reject_voice_write` and applies
  it after `require_scope(request, "config")` on `/config/apply`.
- **F-09 LaunchBox MAME generator import**:
  `backend/routers/launchbox.py` now imports `generate_mame_config` and passes
  the full `controls_data` dictionary expected by the generator. The same
  mechanical rename was applied to the stale `launchbox.py.bak-0f` backup file
  so the backend-wide grep check is clean.
- **F-16 gateway URL configurability**:
  `backend/services/chuck/ai.py` now builds the Gateway AI endpoint from
  `GATEWAY_URL` with the established localhost fallback and logs the resolved
  base URL.

**Verification**:
- `python -m py_compile backend/services/chuck/pactotech.py` passed.
- `python -m py_compile backend/routers/emulator_mame.py` passed.
- `python -m py_compile backend/routers/launchbox.py` passed.
- `python -m py_compile backend/services/chuck/ai.py` passed.
- Scoped grep checks passed for removed `0x1234`, added
  `reject_voice_write`, removed `generate_mame_config_xml`, and removed the
  hardcoded Gateway AI endpoint literal.

---

## 2026-05-30 | Chuck V2 Batch 2 MAME Path and Guard Fixes

**Net Progress**: Completed the scoped Chuck V2 Batch 2 production-readiness
fixes for F-07, F-13, and the requested F-15 apply-endpoint guard.

**Changes Applied**:
- **F-07 / F-13 MAME config target**:
  `backend/services/mame_config_generator.py` now writes generated MAME
  `default.cfg` files to `Emulators/MAME/cfg/default.cfg`, matching the live
  controller and LaunchBox paths.
- **F-13 log hygiene**: removed the emoji-bearing debug diagnostics from
  `backend/routers/controller.py` and switched them to debug-level structured
  logging; removed emoji and Unicode arrow output from the specified MAME
  generator logger calls; normalized remaining Unicode arrows in the touched
  code files to ASCII arrows so the verification scan is clean.
- **F-15 write-kill-switch guard**: `backend/routers/controller.py`
  `apply_mame_config` now calls `_ensure_writes_allowed(request)` after scope
  and voice-write validation.

**Verification**:
- `python -m py_compile backend/services/mame_config_generator.py` passed.
- `python -m py_compile backend/routers/controller.py` passed.
- Scoped `MAME Gamepad` verification passed for
  `backend/services/mame_config_generator.py`; broader backend references remain
  in unrelated emulator identity, discovery, and high-score code.
- Emoji scan on the changed files passed for the targeted production log
  strings.

---

## 2026-05-30 | Phase 1 Quick Infrastructure Wins

**Net Progress**: Completed the scoped Phase 1 cleanup batch: upgraded three
hardcoded Gemini model defaults, removed four verified dead-code targets, fixed
the two specified Chuck AI mojibake lines, and replaced all bare
`print()` calls in Chuck input detection with logger calls.

**Changes Applied**:
- **Model defaults**: `backend/services/score_announcer.py`,
  `backend/services/vision_score_service.py`, and
  `backend/services/remediation.py` now read `GEMINI_MODEL` with
  `gemini-2.5-flash` as the fallback.
- **Dead code deletion**: removed `backend/services/wiz/`, the stale controller
  `README.md`, the stale controller `PERFORMANCE_AUDIT.md`, and the retired
  `frontend/src/panels/lightguns/GunnerVoiceControls.jsx`. The now-empty
  `frontend/src/panels/lightguns/` directory was removed too.
- **Chuck hygiene**: fixed the two requested mojibake delimiters in
  `backend/services/chuck/ai.py`; handled 20 bare `print()` calls in
  `backend/services/chuck/input_detector.py` by converting 18 to logger calls
  and removing the 2 separator-line prints.

**Verification**:
- `python -m py_compile backend/services/score_announcer.py backend/services/vision_score_service.py backend/services/remediation.py backend/services/chuck/ai.py backend/services/chuck/input_detector.py` passed.
- Deleted-target verification passed: all four requested targets no longer
  exist, and `frontend/src/panels/lightguns/` no longer exists.
- `rg -n "print\(" backend/services/chuck/input_detector.py` returned zero
  matches.
- `rg -n "gemini-2\.0" backend` now matches only
  `backend/tests/test_drive_a_ai_client.py`.
- Emoji scan on the changed production files returned zero matches.

**Scoped Deferrals**:
- Detection, config generation, security guards, Chuck V2 audit fixes, and env
  files were intentionally left untouched per the prompt.

---

## 2026-05-30 | Controller Chuck V2 P0 Fixes - Batch 1

**Net Progress**: Implemented the first Controller Chuck V2 production-readiness
batch for the four scoped findings only: F-04 apply_config security, F-02 live
encoder catalog, F-01 unknown-HID fallback, and F-05 cabinet board identity.

**Changes Applied**:
- **F-04 apply_config lock-down** (`backend/routers/chuck_hardware.py`): added
  config scope enforcement, voice-write rejection for `chuck.apply_config`,
  the drive write-kill-switch check, drive-root containment validation,
  config-extension allowlisting, and `dry_run: true` as the default behavior.
- **F-02 live catalog** (`backend/services/usb_detector.py`,
  `backend/data/known_encoders.json`): replaced the hardcoded `KNOWN_BOARDS`
  source with a JSON loader called once at import time. Existing callers still
  read `KNOWN_BOARDS`; the data now comes from `known_encoders.json`.
- **F-01 unknown-HID fallback** (`backend/services/chuck/detection.py`):
  unknown devices that match the requested VID/PID and carry HID metadata now
  return a low-confidence `unknown_hid_encoder` `BoardInfo`; non-HID devices
  still raise `BoardNotFoundError`.
- **F-05 cabinet board identity** (`backend/data/known_encoders.json`): added
  `0xD209:0x1601` so the catalog matches this drive's configured board VID/PID.
  The local `controls.json` label remains `PacDrive 2000T`; the catalog product
  is `Ultimarc AimTrak` with a note explaining the name mismatch.
- **Detection tests** (`backend/tests/test_chuck_detection.py`): added coverage
  for the generic HID fallback and the non-HID rejection path.

**Verification**:
- `python -m py_compile backend/routers/chuck_hardware.py backend/services/usb_detector.py backend/services/chuck/detection.py backend/tests/test_chuck_detection.py` passed.
- `python -m pytest backend/tests/test_chuck_detection.py -v` passed: 26 tests.
- `python -m pytest backend/tests/test_board_sanity.py -v` still has 1 failure:
  `test_scan_reports_healthy_board` expects zero issues, but current
  `board_sanity.py` records `firmware_unknown` when the fixture has no firmware
  version. That behavior is outside this scoped Batch 1 fix and was not changed.
- JSON catalog validation passed: 15 unique entries, `d209:1601` present,
  `1234:5678` absent, no `_todo` board stub.
- Runtime catalog validation passed: `KNOWN_BOARDS` loads 15 entries from JSON
  and includes `d209:1601`.
- `apply_config` security probes passed: missing scope 403, voice mode 403,
  path traversal 403, `.exe` target 403, valid dry-run success with no file
  written.
- Emoji scan on changed Chuck files passed.

**Scoped Deferrals**:
- F-03, F-06, F-07, and all other P1/P2 audit items were intentionally left
  untouched per the Batch 1 scope constraint.

---

## 2026-05-30 | Controller Chuck V2 Production-Readiness Audit (read-only)

**Net Progress**: Completed a deep, read-only production-readiness audit of the
Controller Chuck panel (the "make Chuck WORK" pass, not a V1 safety sweep).
Evidence pack written to `docs/audits/panels/controller-chuck-v2-audit.md`. Every
file:line reference was verified against the live W: branch
(codex/2026-04-23-baseline) first; the handed-in prompt was stale (only 3 of its
12 numbered claims fully held - see the "Prompt claim verification" table in the
audit). No code was changed.

**Method**: Read all Chuck backend routers (chuck_hardware 1712, controller 1776,
chuck, wiz, diagnostics, emulator_mame), the full chuck/ service package, the
shared detection/config/cascade/bridge services, the frontend panel + hooks +
config lanes, and all 9 chuck tests. Findings cross-checked; the two highest-risk
items (apply_config arbitrary write, MAME apply/validate path divergence) were
re-read line-by-line before being recorded.

**Headline findings (24 total: 4 P0, 12 P1, 8 P2)**:
- P0 F-01/F-02: detection only matches a hardcoded KNOWN_BOARDS VID/PID list plus
  3 name substrings; known_encoders.json is never loaded. A different encoder
  board on a duplicated drive is not detected (BoardNotFoundError).
- P0 F-03: only MAME is wired controls.json -> emulator config; FlyCast/Model2/
  Supermodel/Demul have no writer; the key_mapping_rules translator is dead. The
  "every emulator configured automatically" goal is unmet beyond MAME.
- P0 F-04: chuck_hardware.py:1644 apply_config is an unauthenticated
  arbitrary-file-write (target_path + content from request body, no guards, no
  sanctioned-path check) despite a "Safety Pipeline" docstring.
- Prompt corrections recorded: mapping_recovery.py is complete (no `# rest????`);
  controller_ai.py and test_controller_ai_router.py do not exist; ContextChips
  and DiagnosisToggle are wired (not orphans); the input singleton "mismatch" is
  actually shared between chuck_hardware and wizard_mapping.

**Drive-duplication verdict**: FAILS today for a different encoder board.
Write paths are portable (all derive from AA_DRIVE_ROOT), but detection and
multi-emulator generation are not production-ready for unknown hardware.

**Next**: top-5 P0 fix order is documented at the end of the audit
(F-02 then F-01 detection catalog, F-05 board-identity reconcile, F-03 translator,
F-04 lock down apply_config, F-07 MAME path divergence). Implementation deferred.

## 2026-05-30 | Doc (System Health) V1 Safety Package - Panel 9 of 9

**Net Progress**: Completed the V1 voice-write safety package for the Doc (System
Health) persona, the final panel in the V1 sweep. Doc spans two routers
(doc_diagnostics.py reads + health.py reads/writes); the package adds an
auditable constitution, the two backend voice-write guards, prompt enrichment,
the onCapabilityAction determination, nine V2 TODO stubs, an evidence pack, and a
passing test suite. Every path was verified against the live W: tree first; the
handed-in spec had several stale paths/sizes (documented below and in the
evidence pack).

**Changes Applied**:
- **doc_constitution.py (NEW)**: `backend/services/doc_constitution.py`, modeled
  exactly on gunner_constitution.py / lora_constitution.py (3-tier:
  readable/writable/route_only; no ephemeral). 24 registry entries - readable 13
  (doc_diagnostics bio/vitals/alerts/processes + health summary/performance/
  timeseries/processes/hardware/alerts-active/alerts-history/diagnose + health
  root), writable 2 (alert dismiss, optimize), route_only 9 (the /ws/events
  WebSocket + 8 cross-persona handoff lanes). Exposes DocCapabilityFault,
  normalize_mode, capability_tier_summary, enforce_capability_action,
  reject_voice_write, capability_registry_for_prompt, DOC_CAPABILITY_REGISTRY +
  CAPABILITY_REGISTRY alias.
- **2 backend voice-write guards** (`backend/routers/health.py`): added the
  `from backend.services.controller_shared import reject_voice_write` import (it
  was not previously imported) and called `reject_voice_write(request, ...)`
  immediately after the existing `_require_mutation_headers(request)` on
  POST /alerts/{alert_id}/dismiss ("doc.alert_dismiss") and POST /actions/optimize
  ("doc.optimize"). doc_diagnostics.py has ZERO write endpoints (4 GET reads + 1
  WebSocket), so it received NO guards by design - documented so the absence is
  not mistaken for an oversight.
- **Prompt enrichment** (`prompts/doc.prompt`): inserted a VOICE SAFETY block
  after the existing CAPABILITIES section (before ACTION POLICY); no existing
  content rewritten.
- **onCapabilityAction = N/A** (`SystemHealthPanel.jsx`): documented with a
  comment at the EngineeringBaySidebar mount. Doc's prompt is read-only by policy
  (ACTION POLICY forbids action blocks), and EngineeringBaySidebar.jsx:480 only
  dispatches onCapabilityAction for wizard_/chuck_capability_action blocks. Same
  determination as Gunner/Sam. The two Doc writes remain hard-guarded server-side.
- **9 V2 TODO(panel-v2) stubs** placed at their real code locations (not a bulk
  block): diagnose->System-Wide-Status tab (SystemHealthPanel.jsx), disk
  thresholds (system_health.py), Supabase health (health.py
  _build_dependency_checks), scope /diagnose + /doc/vitals (health.py +
  doc_diagnostics.py), heartbeat IP (heartbeat.py), dual Doc AI backends (doc.py),
  proactive push alerts (doc_diagnostics.py broadcast_health_event), plugin URL
  (SystemHealthPanel.jsx buildTruthCards), docContextAssembler telemetry
  (docContextAssembler.js).
- **Evidence pack (NEW)**: `docs/audits/panels/doc-v1-evidence.md`.
- **Tests (NEW)**: `backend/tests/test_doc_constitution.py`, 31 cases modeled on
  test_gunner_constitution.py.

**Verification**:
- `python -m py_compile` on all changed Python files passed.
- `python -m pytest backend/tests/test_doc_constitution.py -q`: 31 passed.
- Guard count: exactly 2 reject_voice_write call sites, both in health.py.

**Spec deviations (verified against live code)**:
- doc_diagnostics.py is 647 lines; 4 GET reads + 1 WebSocket, no writes.
  health.py is 826 lines and defines
  _require_mutation_headers locally; it did NOT previously import
  reject_voice_write (the import was added).
- The live persona constitutions use a mode-string ("chat"/"voice") dict-based
  API, not the is_voice/tier-count API the spec described. doc_constitution.py
  follows the live formula for cross-panel consistency; all spec-required exports
  are present.
- doc.prompt's spec anchor (a "RESPONSE STYLE" section) does not exist; the VOICE
  SAFETY block was inserted after CAPABILITIES instead.
- Several W: network-drive Read/Grep calls returned transiently empty/partial
  during the session; every recorded fact was re-verified with a second tool.

---

## 2026-05-30 | Doc V1 Safety Package - Final Panel Sweep

**Net Progress**: Completed the Doc/System Health V1 safety package, panel 9 of 9 in the V1 sweep. The package adds Doc's constitution and tests, guards the only two persistent health writes, records the V2 deferrals in-place, enriches the Doc prompt with voice-safety rules, and documents the final state in an evidence pack.

**Changes Applied**:
- **Doc constitution**: added `backend/services/doc_constitution.py` with 24 capabilities: 13 readable, 2 writable, and 9 route_only entries. `doc.alert_dismiss` and `doc.optimize` now own only their matching write verbs.
- **Voice-write guards**: `backend/routers/health.py` guards `POST /alerts/{alert_id}/dismiss` and `POST /actions/optimize` immediately after `_require_mutation_headers`; `doc_diagnostics.py` is explicitly documented as read-only for V1 guard purposes.
- **Gateway safety propagation**: `gateway/routes/healthProxy.js` now forwards `x-turn-mode` with a `chat` default so proxied health writes preserve voice/chat provenance.
- **Prompt and V2 markers**: `prompts/doc.prompt` includes the Doc voice-safety rule, and the nine V2 audit issues are marked at their relevant code locations.
- **Evidence and UI hygiene**: added `docs/audits/panels/doc-v1-evidence.md`; removed pre-existing emoji/glyph literals from Doc persona chips, the Doc chat close button, and Doc voice-control log messages.
- **Served bundle rebuilt**: ran `npm.cmd run build:frontend` and left `frontend/dist` updated.

**Verification**:
- `python -m py_compile backend/services/doc_constitution.py backend/tests/test_doc_constitution.py backend/routers/health.py backend/routers/doc_diagnostics.py backend/routers/doc.py backend/services/system_health.py backend/services/heartbeat.py` passed.
- `python -m pytest backend/tests/test_doc_constitution.py -v` passed: 31 tests.
- `node --check gateway/routes/healthProxy.js` passed.
- Guard count verified at exactly 2, both in `backend/routers/health.py`.
- Doc source/evidence emoji scan passed; rebuilt `SystemHealthPanel-*.js` scan passed.
- `npm.cmd run build:frontend` passed; the existing unrelated Dewey `newsClient.js` mixed static/dynamic import warning remains.
- Playwright smoke opened `http://127.0.0.1:5179/index.html` with title `Arcade Assistant`; gateway proxy errors were expected because the gateway was not running for the isolated frontend check.

---

## 2026-05-30 | Gunner V1 Verification Fix Pass - Evidence Scope + Emoji Cleanup

**Net Progress**: Closed the three Codex verification findings for Gunner V1 and re-verified the built Gunner panel. The evidence pack now declares the V2 marker files, the incorrect 243-line reference was confirmed absent from Gunner docs, and Gunner source/bundle output no longer carries the pre-existing emoji literals.

**Changes Applied**:
- **Evidence pack scope**: `docs/audits/panels/gunner-v1-evidence.md` now lists the four V2 TODO marker files with line references and preserves the verified 242-line count.
- **GunnerPanel emoji cleanup**: replaced literal sidebar/chat/Dewey/scan-status glyphs with ASCII labels/text in `frontend/src/components/gunner/GunnerPanel.jsx`.
- **Generated bundle hygiene**: removed additional Gunner child-component emoji icon literals in `ProfilesTab.jsx` and `RetroModesTab.jsx` so the rebuilt Gunner chunk is clean under the stricter source/bundle scan.

**Verification**:
- `python -m py_compile backend/services/gunner_constitution.py backend/routers/gunner.py backend/routers/lightguns.py` passed.
- `npm.cmd run build:frontend` passed; the existing unrelated Dewey `newsClient.js` mixed static/dynamic import warning remains.
- Source scan found no emoji matches in Gunner V1 source files, prompt, routers, constitution, tests, or evidence pack.
- Generated `frontend/dist/assets/GunnerPanel-*.js` scan found no Gunner emoji matches and includes the ASCII labels (`GNR`, `AIM`, `TC`, `HD`, `DH`, `VC`, `AC`, `CRT`, `CON`, `CST`).
- Playwright Chromium was installed locally for verification, then a Vite preview screenshot check passed on `/assistants?agent=gunner` with `.gunner-panel` rendered.

---

## 2026-05-30 | LaunchBox LoRa Easy-Win Polish - Profile Dropdown + Vicky Profile Carry

**Net Progress**: Closed two customer-facing LoRa polish issues before signing off: the LaunchBox user/profile dropdown no longer renders native options as white-on-white, and Vicky's active voice profile now carries into LaunchBox LoRa even when the shared profile id matches an existing built-in option such as `dad`.

**Changes Applied**:
- **Profile dropdown readability**: added dark native select handling and explicit option background/text colors for LoRa profile and filter dropdowns in `frontend/src/panels/launchbox/launchbox.css`.
- **Vicky profile carry-through**: `LaunchBoxPanel.jsx` now merges `sharedProfile.displayName` into the matching built-in profile option instead of only adding a new option when the id is unknown. LoRa chat labels, `x-user-name`, and AI `extraContext.profile` now use the Vicky display name and mark the source as `Vicky Voice`.
- **Served bundle rebuilt**: ran `npm.cmd run build:frontend` and left `frontend/dist` updated because the gateway serves hashed dist assets.

**Verification**:
- `npm run build:frontend` failed under PowerShell due the local `npm.ps1` execution policy.
- `npm.cmd run build:frontend` passed.
- Grep confirmed source and dist contain `color-scheme: dark`, dark option colors, `source: 'vicky'`, and `Vicky Voice`.
- Existing unrelated Vite warning remains: `newsClient.js` is both dynamically and statically imported by Dewey news code.

**Carry-Forward**:
1. Hard reload the LaunchBox panel before live testing.
2. Confirm the Profile dropdown is readable on the cabinet display.
3. Confirm the Vicky-selected display name appears in LoRa user labels and is sent to LoRa chat context.

---

## 2026-05-29 | LaunchBox LoRa V1 — Infrastructure Standardization + Contextual Intelligence (Claude Code, handoffs #1–#6)

**Net Progress**: Brought LoRa to full production-standardization parity with the other panels, then deepened her conversational intelligence to match the `gemini-3.1-pro` brain she now runs on. Six sequential handoffs on `codex/2026-04-23-baseline`. Every plan was verified against the live W: code first; several were authored against a stale repo copy, so corrections are noted below. All changes are in the working tree, not yet committed.

**Key Wins**:
- **TTS circuit breaker** (`frontend/src/services/ttsClient.js`): CLOSED→OPEN→HALF_OPEN `ttsCircuitBreaker` (trips after 3 failures, 60s→5min backoff, single HALF_OPEN probe) wired into `speak()` — bypass when open, recordFailure on 429/empty-blob/provider-error/playback-error/network-error, recordSuccess on completed playback. (429/empty-blob already had browser fallback on this branch; only the breaker was missing.)
- **lora_constitution.py (NEW)**: 3 tiers (READABLE 7 / EPHEMERAL 3 / WRITABLE 6) + 8 cross-persona handoffs = 24 registry entries, modeled on `sam_constitution.py`. `LoraCapabilityFault`, `enforce_capability_action`, `reject_voice_write`, `capability_tier_summary`, `LORA_CAPABILITY_REGISTRY` + `CAPABILITY_REGISTRY` alias. Launch = EPHEMERAL (voice may launch); shader/diagnostics/images = WRITABLE (chat-only). TEMPLATE_LIBRARY/ROUTING_TRIGGERS deferred to V2.
- **6 backend voice-write guards** (`backend/routers/launchbox.py`): `reject_voice_write(request, "launchbox.*")` on shaders apply/revert/delete, diagnostics autofix/redetect, images/refresh (added `request: Request` to the last two). Launch routes + `/chat` left unguarded by design. Pairs with the gateway `x-turn-mode` propagation logged separately.
- **28-test suite** (`backend/tests/test_lora_constitution.py`): all pass.
- **LORA_PERSONA** (`LaunchBoxPanel.jsx`): single source of truth for name; accent `#ea88ff` (real `launchbox.css` orchid, not the plan's `#8B5CF6`). Deleted dead `LoraChatDrawer.jsx`.
- **handleLoraCapabilityAction** (`LaunchBoxPanel.jsx`): client guard mirroring the backend write policy; gates the voice-path shader tool-call handler (happy path unchanged). `TODO(lora-v2)` to extend past shaders.
- **System prompt deepening** (`gateway/gems/aa-lora/system_prompt.js`): added VOICE SAFETY, ERROR HANDLING, model-secrecy (now hides Gemini/Google too), SESSION AWARENESS, VOICE INPUT HANDLING, RECOMMENDATION STRATEGY, GAME KNOWLEDGE, CONVERSATIONAL FLOW, plus a SESSION CONTEXT render block + grounding guardrail + placeholder safety. ~235 → ~310 lines, all insertions.
- **Contextual intelligence** (`gateway/routes/launchboxAI.js` + `system_prompt.js`): merged live `sess` state (last launched title/time, last search title/platform) into `context` before `buildSystemPrompt`, rendered as a SESSION CONTEXT block — so "Back from Pac-Man? How was it?" is backed by real session data. Verified the `sess.*` fields are genuinely written across the gateway.
- **Latent crash + stale refs** (`launchbox.py`, `launchboxAI.js`): imported `audit_log_append` (fixed 6 NameError call sites); error hint Anthropic→Supabase env vars; telemetry model default → `gemini-3.1-pro`; removed 3 dead functions.
- **Evidence pack**: `docs/evidence/lora-v1-evidence.md`.

**Plan corrections (verified against real code)**: ttsClient already had browser fallback (only the breaker was new); kept `invalidate_caches` (plan said remove, but it has a passing test); two `reject_voice_write` exist (`controller_shared` request-guard vs constitution mode-rule — plan conflated them); test fields are `access`/`actions`/`modeAllowed`, not `tier`/`description`/`voice_allowed`; the 12 router-test failures were already fixed via a spawned task (verified, 58 passed, no edits needed); accent is `#ea88ff` not `#8B5CF6`.

**Files Created**: `backend/services/lora_constitution.py`, `backend/tests/test_lora_constitution.py`, `docs/evidence/lora-v1-evidence.md`.

**Files Modified**: `backend/routers/launchbox.py`, `gateway/gems/aa-lora/system_prompt.js`, `gateway/routes/launchboxAI.js`, `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`, `frontend/src/services/ttsClient.js` (circuit breaker only — the speakAsLora/Pac-Man tuning in this file came from the separate live-tuning pass). Deleted: `frontend/src/panels/launchbox/components/LoraChatDrawer.jsx`.

**Verification**: `pytest test_lora_constitution.py` → 28 passed; `pytest test_launchbox_router.py` → 58 passed; `py_compile` launchbox.py + lora_constitution.py; import test (24 capabilities); `node --check` launchboxAI.js + system_prompt.js; esbuild parse of LaunchBoxPanel.jsx; grep-confirmed the 6 guards, persona, exports, and enrichment-before-call ordering.

**Context (not this session's code)**: LoRa's model is `gemini-3.1-pro` set remotely via Supabase `panel_config` (operator change, no file edit).

**Carry-Forward / What's Next**:
1. Commit the working tree (handoffs #1–#6 still uncommitted) and push to `jules`.
2. Live cabinet demo + video evidence.
3. LoRa V2: TEMPLATE_LIBRARY + ROUTING_TRIGGERS; `launchbox.css`→`accentColor`; `speakAsLora`→`voiceProfile`; extend `handleLoraCapabilityAction` past shaders.
4. Next persona target: **Gunner** (light-gun).

---

## 2026-05-29 | LaunchBox LoRa V1 Voice Safety + Live Voice Tuning Checkpoint

**Net Progress**: LoRa V1 moved from audit findings into live cabinet tuning. Two critical backend/gateway reliability fixes were applied, then the live voice launch flow was tightened until LoRa could speak fast disambiguation prompts, avoid self-cancelling TTS, and reduce wrong-launch risk for Pac-Man / Ms. Pac-Man speech-recognition ambiguity.

**Critical Fixes Applied**:
- **Voice-write guard propagation**: forwarded `x-turn-mode` through LoRa gateway tool calls so backend write guards can distinguish voice from chat when shader, diagnostics, and image tools call LaunchBox backend endpoints. Files touched: `gateway/gems/aa-lora/tool_loop.js`, `gateway/gems/aa-lora/shader_handler.js`, `gateway/routes/launchboxAI.js`.
- **Gemini-to-Gemini fallback**: added fallback support inside `callClaudeAPI` for `fallback_provider='gemini'` plus `fallback_model` from resolved panel config. This lets LoRa fall back from a primary Gemini model to a configured Gemini fallback instead of only supporting Anthropic fallback.

**Live Voice Tuning Applied**:
- **Local resolver TTS**: the voice path for `sendMessageWithText` now passes `speakResponse: true` into `resolveAndLaunch` and pending-selection handling, so local launch disambiguation prompts are spoken instead of only rendered in chat.
- **Assistant reply helper**: added a small LaunchBox helper that adds assistant messages and optionally speaks them through `speakAsLora`, keeping typed chat quiet while voice-originated resolver replies speak.
- **TTS duplicate bypass for LoRa voice turns**: `speakAsLora(text, options)` now accepts options, and LoRa voice replies use `allowRapidRepeat: true` so repeated live tests do not get silently suppressed by the generic duplicate-speech window.
- **Self-cancelling launch speech fixed**: when a voice confirmation already says `Got it - launching...`, the shared launcher suppresses its generic `Loading <game>` TTS for that launch. This prevents LoRa from starting one line and immediately cancelling herself with another.
- **Pac-Man ambiguity guard**: voice-only bare `launch Pac-Man` is now treated as ambiguous arcade-family intent instead of an exact original Pac-Man launch. Follow-up voice replies of just `Pac-Man` also re-prompt while the Pac-Man family selection is pending, because STT can drop the `Ms.` from `Ms. Pac-Man`. Users can still say `original Pac-Man`, `one`, `Ms. Pac-Man`, or `two`.

**Files Modified In This Tuning Pass**:
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
- `frontend/src/services/ttsClient.js`
- `frontend/dist/index.html` and rebuilt hashed `frontend/dist/assets/*` bundles, intentionally left in place because the gateway serves `frontend/dist` when present
- Earlier LoRa V1 critical-fix files remain modified: `gateway/routes/launchboxAI.js`, `gateway/gems/aa-lora/tool_loop.js`, `gateway/gems/aa-lora/shader_handler.js`

**Verification Used**:
- `node --check gateway/routes/launchboxAI.js`
- `node --check gateway/gems/aa-lora/tool_loop.js`
- `node --check gateway/gems/aa-lora/shader_handler.js`
- repeated `npm run build:frontend`
- `http://localhost:8787/api/health` returned `200`
- production bundle grep confirmed the rebuilt LaunchBox bundle includes `allowRapidRepeat`, `speakLaunchAnnouncement`, and the Pac-Man confirmation guard

**Observed Live Behavior**:
- LoRa's reaction time from voice transcript to spoken reply is now very fast.
- Voice disambiguation for `I want to play Pac-Man arcade` now speaks the list of Pac-Man variants.
- Follow-up `The original Pac-Man` launches correctly and no longer fights the generic `Loading Pac Man` speech line.
- Remaining known tuning point: STT may still hear `Ms. Pac-Man` as `Pac-Man`; the voice-only ambiguity guard prevents the most dangerous auto-launch path, but live testing should continue around `Ms. Pac-Man`, `Miss Pac-Man`, and numeric reply `two`.

**Carry-Forward Notes**:
1. Hard reload the LaunchBox panel after frontend builds; the gateway serves hashed `frontend/dist` assets.
2. Keep the Pac-Man guard narrow and voice-only. Typed exact launch should stay fast.
3. If wrong-launch risk appears for other title families, add family-specific voice confirmation rather than global launch delay.
4. Still smoke-test the backend voice-write guard path end to end: voice shader/apply should reach backend with `x-turn-mode: voice` and return a guarded failure; chat-originated write should remain allowed.

---

## 2026-05-29 | ScoreKeeper Sam V1 End-to-End Package Complete

**Net Progress**: Built the missing safety/governance layer for ScoreKeeper Sam - the panel with the deepest backend and, until now, no constitution, no voice-write guards, and no prompt-level safety rules. Followed the proven six-panel formula but aligned with Sam's TWO existing safety layers (frontend `samActionSafety.js` + backend `score_write_contract.py`) instead of forking a third vocabulary. Working branch: `codex/2026-04-23-baseline`. Committed in two commits and pushed to the `jules` remote (range `0371a9a..f128157`).

**Key Wins**:
- **sam_constitution.py (NEW)**: four access tiers (readable / session / writable / route_only), 36 capabilities (28 Sam-owned + 8 handoff lanes), deterministic templates (situation x mode x audience), routing to all eight other personas, plus `reject_voice_write` and `enforce_capability_action`. The `session` tier is Sam's analog of Blinky's `ephemeral` tier: voice may start/end a play session because that is play state, not score truth. 28-test suite passes.
- **19 voice-write guards in scorekeeper.py**: every persistent score/tournament/initials/hidden-score/household write lane now calls `reject_voice_write(request, "sam.<action>")` before its `try:` block. Reads, previews, session start/end, autosubmit, launch events, and mame/sync are intentionally left open.
- **Three disabled lanes future-proofed**: `generate_tournament_stream`, PUT `/submit` (submit_match_result), and DELETE archive currently return the advanced-service-disabled response. Guarded anyway, before the disabled return, with a comment, so re-enabling cannot open a voice-write hole.
- **prompts/sam.json enriched**: kept as the source of truth (loaded by sam_service.py); added voice/chat safety, review-queue triage, routing, and communication-style sections to the system_prompt.
- **onCapabilityAction: N/A (Dewey-consistent)**: Sam is a bespoke chat panel with no EngineeringBaySidebar, so the sidebar-only prop has no consumer. Documented in-panel rather than adding dead code; Sam already dispatches capability actions via `samActionSafety.js`.
- **Persona fix**: `Historian / Scorekeeper` -> `ScoreKeeper Sam`; role -> `AI Agent: Scorekeeper` (kept the roster's function-based form rather than the plan's "AI Agent: Sam").
- **7 TODO(sam-v2) stubs**: monolith split, gameFilter UI, orphaned sam-view listener, time-scoped leaderboards, Kid Shield, initials auto-capture, rating variant.

**Plan corrections (verified against the real code)**: the plan's WARNING was inverted (the guards/constitutions DO exist on this branch); the system prompt is in sam.json, not JSX L1093-L1112; InitialsMappingService is wired for CRUD + manual resolve (only auto-capture deferred); the write count is 19 not 17 (POST `/tournaments/{id}/archive` was missed); PUT `/submit` is `submit_match_result`, not "game autosubmit"; there is no Elo/Glicko in sam_enhanced.py (rating variants live in service.py, disabled path only); there are no Today/Weekly buttons (only a static All-Time label).

**Files Created**:
- `backend/services/sam_constitution.py`
- `backend/tests/test_sam_constitution.py`
- `docs/SCOREKEEPER_SAM_V1_PACKAGE_EVIDENCE.md`

**Files Modified**:
- `backend/routers/scorekeeper.py` - import + 19 voice-write guards + 2 V2 stubs
- `backend/services/scorekeeper/service.py` - rating_variant V2 stub
- `prompts/sam.json` - enriched system_prompt
- `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx` - onCapabilityAction N/A doc comment + 4 V2 stubs
- `frontend/src/components/Assistants.jsx` - persona name/role

**Verification**: `pytest test_sam_constitution.py` -> 28 passed; `pytest test_scorekeeper_endpoints.py` -> 43 passed (no regression); both backend files py_compile; scorekeeper imports (62 routes); 19 guards confirmed by grep; esbuild parses both edited JSX files; sam.json valid JSON loaded by sam_service; ASCII-only across new files.

**Commits (pushed to jules)**: `040333d` ScoreKeeper Sam V1: constitution, voice-write guards, prompt, persona, V2 stubs (7 files, +1252/-4); `f128157` ScoreKeeper Sam V1: evidence pack + rolling log (2 files, +188). Only the 8 source/doc files were staged; the pre-existing `frontend/dist/` build churn was deliberately excluded.

**State of Union - What's Next**:
1. Live cabinet smoke: POST `/api/local/scorekeeper/submit/apply` with `x-turn-mode: voice` -> confirm 403; same for a tournament write; confirm `/session/start` and reads still pass under voice.
2. Model upgrade (deferred from the start of this session): the 1-env-var + few-line Gemini model bump, if/when desired.
3. V2 decisions queued by the 7 markers (monolith split, gameFilter UI, sam-view dispatcher, time-scoped leaderboards, Kid Shield, initials auto-capture, rating variant).
4. Remaining persona V1 packages: Gunner, LoRa, Doc.

---

## 2026-05-28 | SESSION CAPSTONE — Four Persona V1 Packages Shipped

**Session summary**: Executed four end-to-end persona V1 packages back-to-back on `codex/2026-04-23-baseline` — LED Blinky, Console Wizard, Vicky Voice, and Dewey. 9 commits, all pushed to the `jules` remote. Each package followed the same shape: wire the EngineeringBaySidebar capability bridge (where one exists), add backend voice-write safety, annotate V2 deferrals, write a package evidence doc, and log it. Per-package detail entries follow below; this is the roll-up.

**Packages and commits (oldest first)**:
1. **LED Blinky V1** — `48c42cc` (delete 280KB / 13 dead files), `3df49a9` (blinky_constitution four-tier access model + capability action + voice-write guards + prompt rewrite + V2 stubs), `55c0a44` (evidence + service READMEs + log). 30 tests pass.
2. **Console Wizard V1** — `d5187b1` (Wiz->Chuck persona fix + onCapabilityAction + encoder-detection rewiring + 18 voice-write guards), `cd49586` (evidence + V2 stubs + log).
3. **Vicky Voice V1** — `1de3a5a` (onCapabilityAction + vocab endpoint auth + dead-code verification), `de1898c` (evidence + V2 stubs + log).
4. **Dewey V1** — `a8a1b90` (DEWEY-1 N/A documented + Doc chip routing + 3 voice-write guards), `b68db1f` (evidence + V2 stubs + log).

**Cross-cutting outcomes**:
- **Capability bridge**: wired `onCapabilityAction` into Blinky and Vicky; fixed the persona + wiring on Console Wizard; confirmed Dewey has no EngineeringBaySidebar (bespoke chat) and documented DEWEY-1 as N/A per user decision rather than adding dead code.
- **Voice-write safety**: `controller_shared.reject_voice_write` now guards persistent writes across the LED router (4), console + console_wizard routers (18), and the Dewey router (3). Read-only and ephemeral endpoints intentionally left open in every package.
- **New deterministic constitution**: `backend/services/blinky_constitution.py` (four access classes — readable, ephemeral, writable, route_only — voice may run ephemeral effects but not config writes), with a 26-test suite.
- **Dead code**: 13 Blinky files / 280KB deleted after grep-confirming zero live importers; Vicky's two "candidate dead" modules verified LIVE and kept.
- **Evidence docs**: one package evidence doc per persona under `docs/` (LED_BLINKY, CONSOLE_WIZARD, VOICE_VICKY, DEWEY), each with proof tables and verification commands.
- **V2 deferrals**: every package left annotated `TODO(...-v2)` markers instead of implementing out-of-scope work; all explicit guardrails honored (no monolith splits, no TeknoParrot flag flip, no HotkeyOverlay mount, no card system, no vocab persistence, no seat-swap endpoint, hiscore hydration policy unchanged). Zero emojis added to source.

**Persona coverage**: Chuck, Console Wizard, Blinky, Vicky, and Dewey now have V1 packages. Remaining for a future sweep: Gunner, LoRa, Scorekeeper Sam, and Doc.

**Open follow-ups carried forward**: lift the `prompts/dewey.prompt:79` Doc-routing suppression so the now-wired Doc chip can fire; live-cabinet smoke tests for each package's capability dispatch and voice-write 403s; and the V2 decisions queued by the TODO markers.

---

## 2026-05-28 | Dewey V1 End-to-End Package Complete

**Net Progress**: Closed the Dewey V1 package across 6 work items. Headline finding: Dewey does NOT use `EngineeringBaySidebar` (it ships a bespoke chat UI), so DEWEY-1's "wire onCapabilityAction" was N/A by architecture — confirmed with the user and documented rather than adding unconsumed code. The substantive changes landed in DEWEY-2 (Doc chip routing), DEWEY-3 (3 voice-write guards), and DEWEY-4 (6 V2 stub markers), plus the evidence doc. Both backend modules import cleanly. Working branch: `codex/2026-04-23-baseline`.

**Key Wins**:
- **DEWEY-1 (N/A, documented)**: `grep -c EngineeringBaySidebar DeweyPanel.jsx` = 0. Dewey routes via its own `sendMessage` + `/api/local/dewey/handoff` + `PANEL_TARGET_MAP` semantic chips. User chose "mark N/A and document" over adding an unconsumed handler or retrofitting a sidebar (the latter would brush against the conservative no-new-UI rules). No code change.
- **DEWEY-2 Doc chip routing**: added `doc`, `system_health`, `system-health` keys to `PANEL_TARGET_MAP` (all → agent id `doc`, which `Assistants.jsx:293` already recognizes) and added `doc` to `ASSISTANTS_AGENT_ALLOWLIST`. Documented the live dependency: the Dewey prompt (`prompts/dewey.prompt:79`) still says "Never route to ... Doc ... in V1", so the chip path is wired-and-ready but will not fire until that prompt gate is lifted. DEWEY-2's scope was the frontend map only; the prompt was deliberately left unchanged.
- **DEWEY-3 voice-write guards**: imported `reject_voice_write` from `controller_shared.py` and guarded the three persistent user-data writes — `POST /profiles` (create), `PUT /profiles/{user_id}` (update), `POST /trivia/save-stats` (trivia save + tendency write). Read-only endpoints (chat, search, trivia questions, headlines, GET stats) left unguarded. `/handoff` (navigation), `/trivia/generate*` and `/trivia/scheduler/*` (operator/admin) were considered and intentionally not guarded — documented in the evidence doc. `save_trivia_stats` already binds `request` to its body, so the FastAPI Request is `http_request` there.
- **DEWEY-4 V2 stubs**: 6 `TODO(dewey-v2)` markers — HotkeyOverlay.jsx (mount-or-delete), dewey.py:416 (collection trivia / LaunchBox), deweyClient.js (screenshot/sound/versus/badges/challenges/leaderboard card system), DeweyPanel.jsx (monolith extract), player_tendencies.py (migrate to tendency_service.py), ttsClient.js:585 (pin Dewey voice ID).

**Guardrails honored**: monolith not split; HotkeyOverlay not mounted; card system not built; trivia/collection-questions not finished — all annotated only. Zero emojis added to source (existing em-dash in the Dewey TTS comment normalized to ASCII).

**Files Created**:
- `docs/DEWEY_V1_PACKAGE_EVIDENCE.md`

**Files Modified**:
- `frontend/src/panels/dewey/DeweyPanel.jsx` — Doc chip routing (map + allowlist) + monolith TODO(dewey-v2)
- `backend/routers/dewey.py` — `reject_voice_write` import + 3 guards + collection-questions TODO(dewey-v2)
- `frontend/src/components/HotkeyOverlay.jsx` — TODO(dewey-v2) quarantine decision
- `frontend/src/services/deweyClient.js` — TODO(dewey-v2) on the unimplemented stub group
- `frontend/src/services/ttsClient.js` — TODO(dewey-v2) on Dewey voice ID
- `backend/services/player_tendencies.py` — TODO(dewey-v2) migrate-and-delete

**Verification**: `python -c "from backend.routers import dewey"` clean. `grep -n "reject_voice_write" backend/routers/dewey.py` → import + 3 guards. `grep -rn "TODO(dewey-v2)" frontend/src backend` → 6 markers. `grep -c EngineeringBaySidebar DeweyPanel.jsx` → 0.

**State of Union — What's Next**:
1. Prompt decision: lift the `prompts/dewey.prompt:79` Doc-routing suppression so the now-wired Doc chip can actually fire (out of DEWEY-2's scope).
2. Voice-write smoke: POST to `/api/local/dewey/profiles` and `/api/local/dewey/trivia/save-stats` with `x-turn-mode: voice` and confirm the 403.
3. V2 decisions queued by the 6 markers: HotkeyOverlay mount-or-delete, collection trivia, the deweyClient card system, the DeweyPanel monolith split, player_tendencies migration, and the Dewey voice ID pin.
4. Persona coverage: with Dewey closed, the per-persona V1 sweep has covered Chuck, Console Wizard, Blinky, Vicky, and Dewey. Gunner, LoRa, Sam, and Doc remain.

---

## 2026-05-28 | Voice Vicky V1 End-to-End Package Complete

**Net Progress**: Closed the Voice Vicky V1 package across 6 work items: wired the missing `onCapabilityAction` into VoicePanel (same bug fixed for Blinky and Console Wizard), added auth to the previously-open vocab endpoint, verified the two "candidate dead" voice modules are actually live (kept both, documented one), and placed 5 V2 stub markers plus a full evidence doc. Both backend modules import cleanly. Working branch: `codex/2026-04-23-baseline`.

**Key Wins**:
- **VICKY-1 onCapabilityAction**: `EngineeringBaySidebar` mount had no `onCapabilityAction` prop. Added `handleVickyCapabilityAction` (VoicePanel.jsx:1084) dispatching `voice.status` (→ `getPrimaryProfile`), `voice.profile_save` (→ existing `handleSaveProfile` / `PUT /api/local/profile/primary`), `voice.position_assign` (→ sets `playerPosition` state that the existing save persists; no new endpoint), and `voice.vocab_update` (→ existing `POST /api/voice/update-user-vocab`). Wired at VoicePanel.jsx:1636. Turn mode forwarded as `x-turn-mode`.
- **VICKY-2 vocab auth**: `POST /api/voice/update-user-vocab` (voice_advanced.py) was unauthenticated. Added `Request` param + `from ..services.policies import require_scope` + `require_scope(request, "config")`. Now matches the other Vicky write paths; missing/wrong scope returns 400.
- **VICKY-3 dead code**: `VoiceService` (services/voice/service.py) has live importers — `routers/voice.py` mounted at app.py:695 — so it was NOT deleted. Added a module docstring to `services/voice/parser.py` documenting it is the primitive regex parser wrapped by `KeywordStage` (nlp_parser.py:97/109), not dead code. Confirmed `ContextResolver` IS wired (pipeline.py:169 + 287), so no `TODO(vicky-v2)` annotation was warranted. Net: zero deletions — both candidates turned out live.
- **VICKY-4 V2 stubs**: `TODO(vicky-v2)` markers at nlp_parser.py:372 (vocab persistence), VoicePanel.jsx:147 (per-tenant voice form), VoicePanel.jsx:81 (Doc health WS flag), hiscore_watcher.py:306 (hydration policy decision — behavior unchanged), VoicePanel.jsx:149 (position key Literal standardization).

**Guardrails honored**: hiscore hydration policy unchanged; vocab persistence not implemented (annotated only); no seat-swap endpoint built (`voice.position_assign` rides the existing profile save); no per-tenant voice UI built; panel monolith left whole.

**Files Created**:
- `docs/VOICE_VICKY_V1_PACKAGE_EVIDENCE.md`

**Files Modified**:
- `frontend/src/panels/voice/VoicePanel.jsx` — `handleVickyCapabilityAction` + sidebar wiring + 3 TODO(vicky-v2) markers
- `backend/routers/voice_advanced.py` — `require_scope` auth on the vocab endpoint
- `backend/services/voice/parser.py` — module docstring (not dead code)
- `backend/services/voice/nlp_parser.py` — TODO(vicky-v2) on `user_vocab`
- `backend/services/hiscore_watcher.py` — TODO(vicky-v2) on hydration policy

**Verification**: `python -c "from backend.routers import voice_advanced"` clean. `grep -n "require_scope" backend/routers/voice_advanced.py` → import + guard. `grep -rn "TODO(vicky-v2)" backend frontend/src` → 5 markers. `grep -n "onCapabilityAction=" VoicePanel.jsx` → mount present.

**State of Union — What's Next**:
1. Live cabinet test: open the Voice panel, trigger a Vicky chat capability action and confirm the four dispatch branches round-trip (status read, profile save broadcast, seat assign + save, vocab alias add).
2. Vocab auth smoke: call `POST /api/voice/update-user-vocab` without `x-scope` and confirm the 400; then with `x-scope: config` and confirm success.
3. V2 prerequisites: implement vocab persistence to `.aa/state/voice/vocab/{user_id}.json`, decide the hiscore hydration policy, and standardize the position key on a typed literal.
4. Persona coverage: 6 of 9 personas now have capability-action wiring (Chuck, Wiz/Console, Blinky, Vicky + Chuck constitution + Blinky constitution). Gunner, LoRa, Sam, Dewey, Doc remain for a later sweep.

---

## 2026-05-28 | Console Wizard V1 End-to-End Package Complete

**Net Progress**: Closed the Console Wizard V1 package across 7 work items: persona branding fix (Wiz→Chuck), Chuck-style `onCapabilityAction` dispatch into the existing handler, encoder-detection rewiring (gamepad→encoder board) with a new backend endpoint, 18 voice-write guards across `console.py` + `console_wizard.py` (4 + 14), V2 stub markers, and a full evidence doc. Both routers import cleanly; monolith stays intact per the explicit rule. Working branch: `codex/2026-04-23-baseline`.

**Key Wins**:
- **CW-1 persona swap**: `WIZ_PERSONA` (purple, `/api/local/wiz/chat`, `'CONJURING...'`) → `CHUCK_PERSONA` (green `#22c55e`, `/api/local/chuck/chat`, `'ANALYZING...'`). One declaration + one sidebar mount, plus a docstring explaining the cabinet-operator identity rationale. Chuck endpoint already exists in `backend/routers/chuck.py:57`.
- **CW-2 capability dispatch**: existing `handleWizardCapabilityAction` callback extended with a Chuck-specific block before the Wiz fallback. Dispatches `status`/`detect`/`preview`/`restore` against existing endpoints — no new routes created in this step. Action `mode` (chat/voice) is forwarded as `x-turn-mode` so the backend stays authoritative.
- **CW-3 encoder detection**: `handleDetectControllers` was calling `/api/local/console/controllers` (gamepad detection, Wiz's lane). Rewired to `POST /api/local/console/encoder-boards` (NEW) which iterates `encoder_board_profiles()` and calls `chuck.detection.detect_board(vid, pid)` per profile. Returns empty until real PacToTech VIDs land in `configs/encoder_boards.json` — `TODO(console-wizard-v2)` markers placed in both the route and the panel.
- **CW-4 voice-write rejection**: `from ..services.controller_shared import reject_voice_write` added to both routers. Guards placed on every restore/config-apply/auto-configure endpoint (4 in `console.py`, 14 in `console_wizard.py`). Read-only endpoints (status, preview, detection, GETs) intentionally left unguarded. `dry_run` branches guard only the apply path so voice can still preview.
- **CW-5 V2 stubs**: `TODO(console-wizard-v2)` markers at the top of `ConsoleWizardPanel.jsx` (monolith split), at `wizDiagnosticModeActive` (UI toggle / STT / intent classifier), in `console.py` and the panel for "encoder detection returns empty until real PacToTech VIDs are set", and in `input_detector.py:1230,1239` converted `print()` debug noise to `logger.debug` (other prints in the listener-startup paths were out of scope per task).
- **TeknoParrot flag**: the `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS` flag the V1 plan referenced no longer exists in the panel — a prior refactor removed both the flag and the TeknoParrot tab files. Per the explicit "DO NOT flip TeknoParrot flag" rule, this is logged in the evidence doc as already-removed and no new code was added.

**Files Created**:
- `docs/CONSOLE_WIZARD_V1_PACKAGE_EVIDENCE.md`

**Files Modified**:
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` — persona swap, Chuck capability dispatch, encoder-detection rewiring, three TODO(console-wizard-v2) markers
- `backend/routers/console.py` — `/encoder-boards` POST endpoint (wraps `chuck.detection.detect_board`), four `reject_voice_write` guards
- `backend/routers/console_wizard.py` — fourteen `reject_voice_write` guards
- `backend/services/chuck/input_detector.py` — `print()` → `logger.debug` on the key-press path

**Verification**: `python -c "from backend.routers import console, console_wizard"` clean. `grep -c "reject_voice_write" backend/routers/console.py backend/routers/console_wizard.py` → 5 / 15. `grep -n "WIZ_PERSONA\|CHUCK_PERSONA" ConsoleWizardPanel.jsx` → 2 hits, both Chuck. `python -c "from backend.routers import console; print([r.path for r in console.router.routes if 'encoder' in r.path])"` → `['/encoder-boards']`.

**State of Union — What's Next**:
1. Live cabinet test: open the Console Wizard panel, confirm the green Chuck branding renders in the sidebar header, click "Detect controllers" and confirm the encoder-board path is hit (will show 0 boards until V2 VIDs).
2. Voice-mode smoke: send a voice request with `x-turn-mode: voice` to `/api/local/console_wizard/controller-config-apply/dolphin` and confirm the 403.
3. V2 prerequisites: split the 7100-line monolith into ~8 lane modules so per-lane tests can land; populate `configs/encoder_boards.json` with real PacToTech VIDs; wire the `wizDiagnosticModeActive` toggle + STT.
4. Chuck constitution surfaces in console_wizard.py: today the file imports `wiz_constitution`. V2 could optionally also enforce Chuck capability actions through `chuck_constitution.enforce_capability_action` if cabinet operators ever dispatch Chuck-style writes from the Console Wizard panel.

---

## 2026-05-28 | LED Blinky V1 End-to-End Package Complete

**Net Progress**: Closed the LED Blinky V1 package across 11 work items: dead-code purge, four-tier constitution with voice-allows-ephemeral semantics, capability-action wiring, prompt rewrite, voice-write backend guards, READMEs for the two confusing service pairs, deterministic routing/templates injected ahead of the LLM call, V2 stub annotations, and a full evidence doc. All 30 backend tests pass. Working branch: `codex/2026-04-23-baseline`.

**Key Wins**:
- **Dead code (commit `48c42cc`)**: deleted 13 files / 5242 lines after grepping each for live importers. Confirmed all hits were audit/doc mentions or self-references. Frontend: `LEDBlinkyPanel.jsx.backup`, `commandExecutor.js` (+ empty parent dir), 5 unused hooks. Backend: `service_optimized.py`, `resolver_optimized.py`, `ledwiz_dll_driver.py`, `ledwiz_dll_wrapper.py`, `led_animation.py`, `led_config.py`.
- **`backend/services/blinky_constitution.py` (NEW)**: FOUR access classes — `readable`, `ephemeral`, `writable`, `route_only`. Critical departure from Chuck: voice CAN trigger ephemeral actions (test, brightness, voice amplitude, pattern run, refresh) because they revert without writing. Voice still cannot save profile/channel/game-profile changes. 26-test suite covers each lane.
- **`backend/services/blinky_chat_service.py`**: now accepts `turn_mode` / `session_audience`, normalizes via constitution, runs `route_for_text` then `detect_direct_template` before any LLM call, and injects `blinkyConstitution` + mode + audience into the system prompt as JSON context.
- **`backend/routers/blinky_chat.py`**: `BlinkyChatRequest` now carries `turnMode`/`sessionAudience` with header fallback (`x-turn-mode`, `x-session-audience`).
- **`backend/routers/led.py`**: `reject_voice_write(request, "<action>")` guards on the four writable endpoints — `/channels/apply`, `/channels/{button}` DELETE, `/profile/apply`, `/game-profile/apply`. Ephemeral endpoints (`/test`, `/test/all`, `/pattern/run`, `/brightness`, `/voice/amplitude`, `/refresh`) intentionally left unguarded.
- **`prompts/blinky.prompt`**: rewritten end-to-end. Mode/audience rules, `blinky_capability_action` action schemas (chat + diagnosis), voice length cap (1-2 sentences, hard 3), six handoff templates, "LEDBlinky.exe is game-lifecycle authority" rule, "V1 lighting is cabinet-wide" rule, "voice runs ephemeral effects but cannot write config" rule.
- **`frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx`**: imports the ten ledBlinkyClient methods needed for action dispatch, adds `handleCapabilityAction` callback (158 lines) covering all four lanes, passes it as `onCapabilityAction` to `EngineeringBaySidebar`. Mode is forwarded so the backend stays the authoritative boundary.
- **READMEs (NEW)**: `backend/services/led_engine/README.md` explains canonical (`LEDWizShimDriver`) vs fallback (`LEDWizDriver`) driver selection. `backend/services/blinky/README.md` explains the flat `blinky_service.py` (LEDBlinky.exe CLI wrapper, game-lifecycle authority) vs the `blinky/` package (Arcade Assistant's own per-game pattern resolver and sequencer).
- **V2 stub markers**: `TODO(blinky-v2)` added to `roll_call.py` (API endpoint), `sequencer.py:91` (real HID polling), `LEDBlinkyPanelNew.jsx:217` (env-driven advanced-tabs flag), `ledwiz_direct.py` (roll-call wiring).
- **`docs/LED_BLINKY_V1_PACKAGE_EVIDENCE.md` (NEW)**: dead-code proof table, voice chain proof, voice-write guard proof (writable vs ephemeral split), persona proof matrix, deferred/V2 table, and verification commands.

**Files Created**:
- `backend/services/blinky_constitution.py`
- `backend/tests/test_blinky_constitution.py`
- `backend/services/led_engine/README.md`
- `backend/services/blinky/README.md`
- `docs/LED_BLINKY_V1_PACKAGE_EVIDENCE.md`

**Files Modified**:
- `backend/routers/led.py` — voice-write guards on four writable endpoints
- `backend/routers/blinky_chat.py` — `turnMode`/`sessionAudience` payload + header fallback
- `backend/services/blinky_chat_service.py` — constitution routing + template + context injection
- `backend/services/blinky/sequencer.py` — `TODO(blinky-v2)` for real HID polling
- `backend/services/led_engine/roll_call.py` — `TODO(blinky-v2)` for API endpoint
- `backend/services/led_engine/ledwiz_direct.py` — `TODO(blinky-v2)` for roll-call wiring
- `frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx` — `handleCapabilityAction` + `onCapabilityAction` wiring + advanced-tabs `TODO(blinky-v2)`
- `prompts/blinky.prompt` — full rewrite per constitution

**Verification**: `pytest backend/tests/test_blinky_constitution.py backend/tests/test_blinky_chat_service.py` → 30 passed. Greps verified each file edit landed; deletions verified absent on disk.

**State of Union — What's Next**:
1. Live cabinet test: trigger a Blinky chat from the panel, confirm chat→action→backend dispatch round-trips against the writable lane (preview-only allowed) and ephemeral lane (full).
2. Voice-mode smoke: send a voice request with `x-turn-mode: voice` to `/api/local/led/profile/apply` and confirm the 403.
3. Companion-Gem audit: now that 5 of 9 personas (Chuck, Wiz, Blinky, Vicky, Doc) have constitutions, decide whether Gunner / LoRa / Sam / Dewey get the same treatment in V1 or land in V1.1.
4. Per-player lighting V2: confirm the V2 boundary template is the right deflection now that the panel ships only a cabinet-wide profile.

---

## 2026-05-28 - Fresh Session Handoff for Control Wizard Voice and Proof Pass

### Context From End of Session

- User wants the next fresh session to continue on Control/Console Wizard without re-explaining the late-session decisions.
- User confirmed the Cemu locked-action UX correction looked good in the live UI:
  - locked Apply/Restore no longer appear as large red disabled bars.
  - neutral locked standby guidance is preferred for customer-facing safety.
  - red danger buttons should appear only when an action is actually armed or running.
- User also confirmed an important live observation:
  - running the all-emulator configurator changed Dolphin and Cemu from unprogrammed to programmed.
  - Treat Dolphin/Cemu batch happy-path programming as user-proven.
  - Remaining Dolphin/Cemu proof is narrower: restore/rollback behavior and edge cases, not whether the happy-path batch config can write at all.
- User values human-readable and human-audible code/presentation because the codebase may eventually be reviewed by a human patent examiner or similar technical reviewer.
  - Preserve explicit names, clear routes, readable tests, and customer-understandable UI language.
  - Avoid scary customer-facing controls unless they are actually actionable.
  - Keep machine-deterministic internals but human-readable behavior and comments where useful.

### Tomorrow's Priority: Physical Wizard Voice Test

User proposed the correct test setup:

1. User boots the Arcade Assistant application normally while Codex is also running.
2. Open the live Control/Console Wizard page through the gateway:
   - `http://127.0.0.1:8787/assistants?agent=controller-wizard`
3. User presses/taps the Wiz voice control and speaks through the actual cabinet microphone.
4. Codex should observe the live path and logs while the user tests:
   - Browser microphone permission and selected input device.
   - Frontend `getUserMedia` / `MediaRecorder` availability.
   - Wizard voice WebSocket to gateway `/ws/audio` on port `8787`.
   - Gateway device identity on the WebSocket.
   - STT provider response.
   - Transcript handoff into the same Wiz chat drawer through `wizSendRef`.
   - Wiz response mode behavior: voice/Diagnostic Mode is triage only and must not queue config action cards.
   - TTS, if enabled, should speak the resulting response without confusing voice input state.
5. If voice fails, classify the failure by layer:
   - browser mic permission/device routing
   - `MediaRecorder`
   - `/ws/audio` connection
   - device identity rejection
   - STT provider/config
   - transcript handoff into Wiz chat
   - Wiz chat response
   - TTS playback

### Current Technical Truth To Preserve

- Voice transport was already repaired and smoke-tested:
  - `frontend/src/services/gateway.js` routes local dev/preview shells to gateway `8787`.
  - `ConsoleWizardPanel.jsx` and `EngineeringBaySidebar.jsx` now use the gateway resolver for Wizard panel and sidebar chat/action calls.
  - Browser smoke showed:
    - `window.AA_DEVICE_ID` present
    - `navigator.mediaDevices.getUserMedia` present
    - `window.MediaRecorder` present
    - secure local context true
    - `/ws/audio` openable with the cabinet device ID
- STT config check showed:
  - provider: `openai`
  - model: `whisper-1`
  - `useSupabaseProxy: true`
  - provider configured true
- Physical mic input itself has not yet been proven inside Codex because Codex cannot speak into the real cabinet mic.

### Remaining Control Wizard Work As Of This Handoff

1. Physical Wiz voice test with live cabinet mic.
2. Build a practical proof strategy for the remaining non-PCSX2 emulator lanes:
   - RetroArch
   - RPCS3
   - Redream
   - DuckStation
   - PPSSPP
   - Yuzu
   - Xenia
   - Vita3K
3. Suggested proof strategy:
   - capture before hashes/key summaries for each target config
   - run Configure All / relevant Wizard preview/apply path
   - capture after hashes/key summaries
   - report expected changed keys, unchanged lanes, blocked lanes, and missing targets
   - avoid asking user to manually inspect every config file
4. Dolphin/Cemu:
   - mark batch happy path as user-proven from live observation
   - later test backup/restore and failure states
5. Customer wording and duplication readiness:
   - wait-and-see items, not immediate blockers
   - final duplication readiness should become a checklist rather than a redesign

### Files Most Relevant Tomorrow

- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`
- `frontend/src/panels/console-wizard/CemuControllerProfileLane.jsx`
- `frontend/src/panels/console-wizard/console-wizard.css`
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx`
- `frontend/src/services/gateway.js`
- `gateway/ws/audio.js`
- `gateway/lib/sttAdapter.js`
- `backend/services/wiz_constitution.py`
- `frontend/src/panels/console-wizard/wizCapabilityConstitution.js`
- `prompts/controller_wizard.prompt`
- `prompts/wiz_knowledge.md`

### Tests Recently Passing

- `npm test -- frontend/src/panels/console-wizard/__tests__/cemuControllerProfileReadLane.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js`
- `npm test -- frontend/src/services/__tests__/gateway.test.js`
- `npm run build:frontend`
- Earlier focused backend/frontend Wiz constitution and capability suites passed as recorded below.

---

## 2026-05-28 - Cemu Locked Action UX Softening

### Summary

- Adjusted the Cemu Controller Profile lane so locked Apply/Restore controls are customer-usable and less alarming.
- The underlying backend gates did not change: Apply and Restore still require the same preview, rollback backup, proposed diff, pre-flight, exact backend confirmation, chat-mode headers, and arm checkbox flow.
- The UI now hides the red danger button while Apply/Restore is unavailable and shows neutral locked guidance instead.
- Red Apply/Restore buttons appear only when the final action is armed or actively running.

### Validation

- `npm test -- frontend/src/panels/console-wizard/__tests__/cemuControllerProfileReadLane.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js`
- `npm run build:frontend`
- Browser DOM smoke on `http://127.0.0.1:8787/assistants?agent=controller-wizard`: Cemu lane rendered neutral standby rows and no disabled red danger buttons while locked.

---

## 2026-05-28 - Control Wizard Nightly Closeout

### Summary

- Tonight's work moved Control/Console Wizard from a PCSX2-only promise toward a real v1 emulator-configuration assistant.
- The default Wizard-owned emulator registry now covers RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, Yuzu, Xenia, and Vita3K.
- Wiz now has v1 preview/apply/restore action routing beyond PCSX2:
  - PCSX2 remains the dedicated, proven Keyboard/SDL Pad1 lane.
  - Dolphin and Cemu stay guarded structured lanes.
  - The remaining Wizard-owned emulator lanes can use the generic flat patch path when an exact reviewed patch is supplied.
- The Wiz mode contract is now explicit:
  - regular chat is the configuration action surface.
  - Wiz Diagnostic Mode / voice is hands-free brainstorming and triage.
  - voice cannot queue or execute preview/apply/restore config cards.
- The Wizard chat bubble/session remains the continuity point across mode changes.
- Voice availability was checked and repaired at the transport layer:
  - local dev/preview shells now route HTTP and WebSocket traffic to the Node gateway on `8787`.
  - Wizard panel requests and Engineering Bay sidebar chat/action calls now use the same gateway resolver.
  - live `/ws/audio` smoke checks passed with the cabinet device identity.

### Validation Tonight

- `python -m pytest backend/tests/test_wiz_constitution.py`
- `python -m pytest backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch::test_apply_writes_all_ready_wizard_owned_lanes backend/tests/test_pcsx2_controller_config_routes.py`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js`
- broader focused Wiz frontend suite across PCSX2, Dolphin, voice capture, Yuzu, Xenia, Vita3K, RPCS3, PPSSPP, DuckStation, and Redream
- `npm test -- frontend/src/services/__tests__/gateway.test.js`
- `npm run build:frontend`
- Browser smoke: `http://127.0.0.1:8787/assistants?agent=controller-wizard` loaded and opened the Wizard audio WebSocket.

### Tomorrow Start Point

1. Stay on Control/Console Wizard.
2. Re-open with `git status --short`, then review the latest diffs in:
   - `backend/services/wiz_constitution.py`
   - `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`
   - `frontend/src/services/gateway.js`
   - `frontend/src/panels/_kit/EngineeringBaySidebar.jsx`
   - `prompts/controller_wizard.prompt`
   - `prompts/wiz_knowledge.md`
3. Live-test physical Wizard voice with the actual cabinet microphone at `http://127.0.0.1:8787/assistants?agent=controller-wizard`.
4. Continue closing the gap between registry promise and live emulator config proof, especially the non-PCSX2 lanes.

### Assessment

- Control Wizard is not ready to call finished yet, but it is much closer than before tonight.
- The architecture is now in the right shape: deterministic registry, guarded action lanes, chat-only writes, voice-only triage, and shared conversation continuity.
- The remaining work is mostly proof and hardening: physical mic confirmation, live emulator-by-emulator validation, and making sure every Wizard-owned lane behaves as predictably as the PCSX2 lane.

---

## 2026-05-28 - Wizard Voice Transport Availability Check

### Summary

- Investigated the Controller Wizard voice path after the mic surfaced as unavailable.
- Confirmed the Wizard mic handler still uses `getUserMedia` + `MediaRecorder` and sends transcripts into the same Wizard chat drawer.
- Fixed shared gateway URL resolution so local frontend/dev/preview shells, including `127.0.0.1:4173`, route HTTP and WebSocket traffic to the Node gateway on `8787` instead of trying the frontend bundle port.
- Routed Controller Wizard panel requests and shared Engineering Bay sidebar chat/action calls through the same gateway resolver, so voice transcripts can reach Wiz chat after STT.
- Added regression coverage for the gateway resolver so `/ws/audio` stays pointed at the gateway for Vite dev and preview shells.
- Runtime-checked `/ws/audio` with the cabinet device identity and verified the browser page has `getUserMedia`, `MediaRecorder`, a secure local context, injected device identity, and an openable Wizard audio WebSocket.

### Verification

- `npm test -- frontend/src/services/__tests__/gateway.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js`
- `npm run build:frontend`
- Node WebSocket smoke: `/ws/audio` accepted a `console-wizard` connection and returned `NO_AUDIO` for an empty capture.
- Browser smoke: `http://127.0.0.1:8787/assistants?agent=controller-wizard` loaded, exposed `window.AA_DEVICE_ID`, and opened `/ws/audio`.

---

## 2026-05-27/28 - Wiz V1 Capability Action Expansion Beyond PCSX2

### Summary

- Promoted the default Wizard-owned emulator set from discovery-only registry entries to v1 executable capability entries:
  - RetroArch, RPCS3, Redream, DuckStation, PPSSPP, Yuzu, Xenia, and Vita3K use the generic Wizard flat key/value patch writer.
  - PCSX2 remains on the dedicated Keyboard/SDL Pad1 service.
  - Dolphin and Cemu remain guarded structured lanes; AI actions may route to the lane but cannot bypass preview/proof/arm requirements.
- `wizard_capability_action` now supports non-PCSX2 preview/apply/restore dispatch in `ConsoleWizardPanel.jsx`.
- Generic apply actions require an explicit reviewed `patch` object. Wiz must preview first and must not invent config keys or values.
- Voice/Diagnostic Mode remains blocked from preview/apply/restore cards.
- Updated prompt/context rules so Wiz answers broad emulator-fix questions from the registry without overclaiming Chuck sync drift.

### Verification

- `python -m pytest backend/tests/test_wiz_constitution.py`
- `python -m pytest backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch::test_apply_writes_all_ready_wizard_owned_lanes backend/tests/test_pcsx2_controller_config_routes.py`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/dolphinGcpadNewLane.test.js frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js frontend/src/panels/console-wizard/__tests__/yuzuControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/xeniaControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/vita3kControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/rpcs3ControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/ppssppControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/duckStationControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/redreamControllerConfigLane.test.js`
- `npm run build:frontend`

---

## 2026-05-27 - Controller Wiz v3 Handoff and Persona Roadmap Closeout

### Summary

- User is intentionally ending this thread and will reopen in a fresh thread to finish Controller Wiz.
- The working tree remains active and uncommitted. Do not assume a clean repo at the next start.
- Controller Wiz is the next implementation priority, followed by Controller Chuck. The rest of the current agreed order is Dewey, Vicky Voice, LaunchBox LoRa, ScoreKeeper Sam, LED Blinky, Gunner, Doc, then final integration/QA.
- Added a standalone implementation-order roadmap:
  - `docs/ARCADE_ASSISTANT_PERSONA_IMPLEMENTATION_ORDER.md`
- Added panel/persona planning docs for upcoming sessions:
  - `docs/WIZ_EMULATOR_CAPABILITY_EXPANSION_AND_HANDOFF_CHIPS.md`
  - `docs/CONTROLLER_CHUCK_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/DEWEY_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/DOC_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/GUNNER_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/LAUNCHBOX_LORA_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/LED_BLINKY_V1_PANEL_AND_PERSONA_PLAN.md`
  - `docs/SCOREKEEPER_SAM_V1_PANEL_AND_PERSONA_PLAN.md`

### Controller Wiz Work To Preserve

- Wiz is being hardened around the v3 PCSX2 Capability Orchestrator plan:
  - `wizard_capability_action` remains the typed action envelope.
  - PCSX2 preview/apply/restore stay backend-owned.
  - Capability state TTL is 5 minutes.
  - Voice mode diagnoses and prepares only; chat mode is the write surface.
  - Backend must reject voice-mode writes regardless of model output.
  - Session audience is a fixed session-start binary: `master_prep` or `customer`.
  - Prompt and handler behavior use deterministic template keys shaped like `{situation}.{mode}.{sessionAudience}`.
- New deterministic Wiz constitution files are present:
  - `backend/services/wiz_constitution.py`
  - `frontend/src/panels/console-wizard/wizCapabilityConstitution.js`
- New tests are present:
  - `backend/tests/test_wiz_constitution.py`
  - `frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js`
- Wiz routing triggers now have scripted handoff language for:
  - Chuck: MAME, Neo Geo, Naomi, Atomiswave, arcade platforms
  - Gunner: light guns
  - Blinky: LEDs and lighting
  - LoRa: LaunchBox platform routing / platform XML
  - Doc: cross-cabinet system health
- The read/write posture is now explicit:
  - PCSX2 controller capability is writable for this milestone.
  - LaunchBox XML, MAME arcade controls, and other adjacent domains are readable or route-only unless the registry marks them writable.

### Current Working Tree Notes

- `ROLLING_LOG.md` already contains the earlier 2026-05-27 Wiz entries for:
  - voice capture premature cutoff fix
  - Wiz prompt/context intelligence refresh
  - Wiz silo AI configuration checkpoint
  - PCSX2 Auto-Configure SDL follow-up
  - PCSX2 Controller Wizard V1 checkpoint
- Frontend dist assets were rebuilt earlier, so the working tree includes hashed asset deletes/adds under `frontend/dist/assets`.
- The next agent should start with:
  - `git status --short`
  - inspect the Wiz constitution files and tests
  - run the targeted Wiz backend/frontend test suites before continuing implementation

### Carry-Forward Rules

1. Finish Controller Wiz first, then Controller Chuck.
2. Do not soften the voice-can't-write rule. Voice can diagnose, read, and prepare a chat preview, but it cannot commit writes.
3. Keep PCSX2 writes behind preview, explicit confirmation, apply, validation, backup, and restore.
4. Expand Wiz beyond PCSX2 only through the same capability-registry pattern, not through free-form model file editing.
5. Treat per-user emulator preferences as a planned V1-friendly direction for Wiz; treat per-user LED lighting as V2 unless proven tiny.
6. Use Dewey's chip/handoff model later, but do not let that block finishing Wiz.

---

## 2026-05-27 - Wizard Voice Capture Premature Cutoff Fix

### Summary

- User reported that the Wizard voice/TTS path cut off microphone input prematurely while speaking.
- Root cause had two layers:
  - `EngineeringBaySidebar` could still start its older Web Speech auto-listener after Diagnosis Mode replies even when Wizard supplied its own MediaRecorder mic handler.
  - `ConsoleWizardPanel` used a tight 1.5 s lead-in plus 1.5 s silence cutoff and sent `stop_recording` before MediaRecorder had flushed final chunks.
- Updated `EngineeringBaySidebar` so panels with `micHandlers` fully own capture and do not get the fallback Web Speech auto-listener behind the newer `/ws/audio` path.
- Hardened Wizard MediaRecorder capture:
  - min capture window increased to 2.5 s
  - silence window increased to 3.5 s
  - activity threshold lowered for quieter microphones
  - 20 s hard stop retained as the safety limit
  - `stop_recording` now waits for pending audio chunk promises and includes `lastSequence`
- Added `wizardVoiceCapture.test.js` to lock in the mic-handler guard, longer silence policy, and final-chunk flush behavior.

### Validation

- `npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js` - `3 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js` - `9 passed`
- `npm run build:frontend` - passed, with the existing Vite warning about `frontend/src/services/newsClient.js` being both dynamically and statically imported
- Browser smoke: `http://127.0.0.1:8787/assistants?agent=controller-wizard` loaded Console Wizard, WIZ sidebar, the voice input button, and PCSX2 live-write lane. The sidebar was not auto-listening after load.
- During smoke, gateway was running but FastAPI had stopped; restarted backend with `npm run dev:backend`, then health returned `200`.
- `git diff --check` - passed, with existing CRLF normalization warnings only.

### Carry-Forward Rules

1. Wizard voice input should stay push-to-talk through the panel-owned MediaRecorder `/ws/audio` path.
2. Do not re-enable Web Speech auto-listen for panels that pass `micHandlers`; it competes with the recorder and can cut users off.
3. If the user still experiences cutoff with the physical mic, next check real RMS levels and STT response timing from gateway logs; browser automation cannot validate the physical microphone.

---

## 2026-05-27 - Wiz Prompt and Context Intelligence Refresh

### Summary

- Restarted from the rolling log after the interrupted PC reset session.
- Completed the next software slice called out by the prior checkpoint: updated Wiz prompt/knowledge guidance and live chat context so PCSX2 is described as the current Keyboard/SDL Pad1 lane, not keyboard-only.
- Kept PCSX2 write authority backend-owned:
  - exact portable target: `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`
  - `Keyboard = true` and `SDL = true` are intentional
  - `XInput = false` remains intentional until SDL failure is proven in-game
  - no Documents/AppData/drive-letter PCSX2 paths
  - no generic PCSX2 writer claims
- Corrected Wiz prompt/knowledge routing truth:
  - chat endpoint is `/api/local/wiz/chat`
  - Auto-Configure All apply confirmation is `APPLY AUTO-CONFIGURE ALL`
  - TeknoParrot and arcade/cabinet lanes are not described as normal default Wizard-owned live-write lanes unless backend context explicitly marks them actionable
- Enriched `wizContextAssembler` with per-emulator capability cards so chat receives compact backend policy facts:
  - LaunchBox target proof
  - config path and syntax
  - read/preview/write strategies
  - process lock
  - backup/restore support
  - known limitations/current blockers

### Validation

- `npm test -- frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js` - `9 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js` - `8 passed`
- `npm run build:frontend` - passed, with the existing Vite warning about `frontend/src/services/newsClient.js` being both dynamically and statically imported
- Browser smoke: `http://127.0.0.1:8787/assistants?agent=controller-wizard` loaded the Console Wizard panel, scanned 11 visible emulator targets, and showed PCSX2 as a live-write Wizard lane
- `git diff --check` - passed, with existing CRLF normalization warnings only

### Carry-Forward Rules

1. Wiz can explain PCSX2 deeply, but any file mutation must stay behind backend preview/apply/backup/validate/restore contracts.
2. The static prompt and knowledge file are guidance; live backend context and route responses remain source of truth.
3. Do not ask the shared Engineering Bay ExecutionCard to call dedicated PCSX2 apply directly; use the lane UI or Auto-Configure All apply path.
4. Keep controller visibility separate from config validity during the next live PCSX2 test.

---

## 2026-05-27 - Wiz Silo AI Configuration Intelligence Checkpoint

### Summary

- User confirmed the PCSX2 controller fix worked perfectly in the emulator.
- Follow-up question: whether it is realistic for the AI inside the siloed Control/Console Wizard panel to understand and help configure emulator configuration files.
- Answer: yes, but the AI should not free-hand edit files. It should understand emulator config formats, reason from live backend truth, explain fixes, and trigger guarded backend actions only.
- Current implementation already has the right shape:
  - Wiz panel chat endpoint: `/api/local/wiz/chat`
  - frontend persona config: `WIZ_PERSONA` in `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`
  - backend chat service: `backend/services/wiz_service.py`
  - prompt source: `prompts/controller_wizard.prompt`
  - knowledge source: `prompts/wiz_knowledge.md`
  - live context assembler: `frontend/src/panels/console-wizard/wizContextAssembler.js`
  - cabinet truth endpoint: `/api/local/console_wizard/cabinet-context`
  - write execution surface: ExecutionCard-confirmed guarded backend routes

### Findings

- `wiz_service.py` already injects both prompt text and `wiz_knowledge.md`, then appends `extraContext` as `--- CURRENT CABINET CONTEXT ---`.
- `EngineeringBaySidebar` already calls the panel `contextAssembler` before chat and passes `extraContext` to `/api/local/wiz/chat`.
- `assembleWizContext()` already gathers useful live truth:
  - Console Wizard health
  - emulator inventory
  - detected controllers
  - Chuck sync status
  - cabinet/domain context
  - dry-run generate-configs status
- The context already distinguishes Wizard-owned handheld/gamepad domains from Chuck-owned arcade/cabinet domains.
- The backend already exposes domain capability metadata through `console_wizard_domains.py` and `console_wizard_manager.py`.
- Action execution should remain behind allowlisted routes and the existing Preview -> Apply -> Backup -> Validate -> Restore contracts.

### Required Direction

1. Update `prompts/controller_wizard.prompt` and `prompts/wiz_knowledge.md` so Wiz knows the current truth:
   - PCSX2 now uses the exact portable `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini` target.
   - PCSX2 lane is Keyboard/SDL Pad1, not keyboard-only.
   - `SDL = true`, `Keyboard = true`, and `XInput = false` are intentional until SDL failure is proven.
   - Wiz chat is `/api/local/wiz/chat`, not the older `/api/local/console_wizard/chat` text still present in the knowledge file.
   - TeknoParrot and arcade/cabinet domains must not be casually described as normal Wizard-owned live-write lanes unless backend policy says so.
2. Enrich the live context packet with per-emulator capability cards:
   - emulator id/name
   - LaunchBox target proof
   - config path
   - config syntax: INI, YAML, TOML, XML, raw text
   - read strategy
   - preview strategy
   - write strategy
   - process lock
   - backup/restore support
   - known limitations and current blocker
3. Keep model behavior separated by mode:
   - normal chat can explain and guide
   - Diagnosis Mode can reason more deeply and propose structured action blocks
   - file mutation still requires ExecutionCard/operator confirmation
4. Keep AI output structured:
   - no raw file-edit instructions as the primary path
   - no invented paths
   - no claims that a write happened unless the backend result says it happened
   - propose backend actions only for backend-actionable Wizard targets

### Carry-Forward Rules

1. Make Wiz deeply informed, but keep writes deterministic and backend-owned.
2. Live backend truth beats prompt memory.
3. Treat prompts/knowledge as guidance and `/cabinet-context` plus preview/apply responses as the source of truth.
4. Every config-changing AI action must stay behind sanctioned paths, backup creation, process locks, validation, and restore references.
5. After the PC reset, resume by updating the Wiz prompt/knowledge pack and then adding focused tests around `wizContextAssembler` and action filtering.

---

## 2026-05-27 - PCSX2 Auto-Configure SDL Follow-Up

### Summary

- Branch: `codex/2026-04-23-baseline`
- Status: worktree has uncommitted PCSX2 follow-up changes.
- The top Control Wizard Auto-Configure path now includes PCSX2 through the dedicated PCSX2 service path instead of the generic cascade writer.
- PCSX2 Pad1 configuration was expanded from keyboard-only V1 to keyboard fallback plus SDL-0 controller bindings.
- The live portable target was updated and validated:
  - `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`
  - `[InputSources] Keyboard = true`
  - `[InputSources] SDL = true`
  - `[Pad1]` now includes repeated key bindings such as `Cross = Keyboard/K` and `Cross = SDL-0/A`
- The remaining live issue is not currently the written PCSX2 config. Arcade Assistant, raw XInput, and pygame/SDL all reported zero active gamepads during the follow-up diagnostic, while the latest PCSX2 log from the prior emulator run showed `Controller SDL-0 connected`.

### What Changed

- `backend/services/pcsx2_controller_config.py`
  - Added SDL-0 Pad1 bindings for buttons, D-pad, analog sticks, shoulders, triggers, and rumble motors.
  - Preserved keyboard fallback by writing repeated PCSX2 INI keys where appropriate.
  - Enabled `SDL = true` while keeping `Keyboard = true`.
  - Kept `XInput = false` for now to avoid double-input from the same physical controller through both SDL and XInput.
  - Updated parsing, patching, preview fingerprints, validation, and provenance to understand repeated key values.
- `backend/services/console_wizard_manager.py`
  - Routed the top Auto-Configure PCSX2 slice through the dedicated PCSX2 service.
  - Added PCSX2 status mapping so no-change results show as unchanged/verify instead of being treated like generic cascade output.
  - Updated wording from keyboard-only to Keyboard/SDL where applicable.
- `gateway/routes/localProxy.js`
  - Forwarded `x-diagnostic-mode` through the local proxy.
- Tests were updated for SDL-0 binding output and the Auto-Configure All PCSX2 slice.

### Live Verification

- Dedicated PCSX2 preview before apply reported proposed changes.
- Dedicated PCSX2 apply completed with validation passed.
- Backup created:
  - `.aa/backups/pcsx2/keyboard/20260527/20260527T171532219189Z_apply_PCSX2.ini.bak`
- Post-apply preview reported:
  - `service_status: no_changes`
  - `change_count: 0`
  - `implements_sdl_or_xinput: true`
- Top Auto-Configure All through the gateway reported PCSX2 as ready/unchanged with validation pass after the dedicated apply.
- Backend was restarted after the final manager wording patch and was listening again on port `8000`.

### Tests Run

- `python -m py_compile backend\services\pcsx2_controller_config.py backend\services\console_wizard_manager.py` - passed
- `python -m pytest backend/tests/test_pcsx2_controller_config.py backend/tests/test_pcsx2_controller_config_routes.py backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch backend/tests/test_console_wizard_domains.py backend/tests/test_controller_cascade.py` - `53 passed`
- After the final manager patch:
  - `python -m py_compile backend\services\console_wizard_manager.py backend\services\pcsx2_controller_config.py` - passed
  - `python -m pytest backend/tests/test_pcsx2_controller_config.py backend/tests/test_pcsx2_controller_config_routes.py backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch` - `28 passed`

### Current Controller Visibility Finding

- Current Arcade Assistant no-cache scan:
  - `/api/local/console/controllers?use_cache=false`
  - `count: 0`
- Raw XInput diagnostic:
  - XInput DLL loaded
  - slots 0-3 all disconnected
- pygame/SDL diagnostic:
  - `joystick_count: 0`
- Windows PnP still shows the 8BitDo-looking `VID_3554&PID_FA09` device as HID keyboard/mouse/vendor/system-control devices, but not as an active XInput/SDL gamepad at the time of the diagnostic.
- Latest PCSX2 log from the previous emulator run showed:
  - `SDLInputSource: Opened gamepad ... XInput Controller`
  - `OSD [controller_connected_SDL-0]: Controller SDL-0 connected.`

### Interpretation

- The PCSX2 config slice is now written and validated.
- The active blocker appears to be controller visibility/mode/sleep/disconnect state at the Windows device layer.
- If PCSX2 UI says zero XInput controllers, that may not be fatal because the configured path is SDL, not XInput.
- If the in-game controls still fail while PCSX2 logs `SDL-0 connected`, then the next slice should be a controlled PCSX2 binding discovery pass before enabling XInput or changing mapping names.

### Carry-Forward Rules

1. Keep PCSX2 on the dedicated service path. Do not route it through generic cascade writes.
2. Keep backups, process lock, exact target path, and read-back validation in place for every PCSX2 write.
3. Do not enable `XInput = true` just to make a UI count change unless SDL input is proven not to work in game; duplicate physical-device input is a real risk.
4. For the next live test, wake/reconnect the 8BitDo controller, confirm Windows/Arcade Assistant sees it as a gamepad, then run Wizard scan and PCSX2.
5. Preserve the distinction between "configured correctly" and "controller currently visible to Windows."

---

## 2026-05-26 / 2026-05-27 - PCSX2 Controller Wizard V1 Checkpoint

### Summary

- Branch: `codex/2026-04-23-baseline`
- Current HEAD after implementation: `643a502` (`Rebuild frontend dist for PCSX2 lane`)
- PCSX2 is no longer just a hidden/deferred idea in source: it now has a dedicated Controller Wizard Keyboard INI / Pad1-only lane.
- The implementation is safe-path first: exact portable target only, root-relative UI display, PCSX2 process lock, preview fingerprint, backup, apply, validation, rollback, and restore.
- PCSX2 is still not fully operational from the top Auto-Configure control. A live follow-up showed the generic `controller_cascade` path still skips PCSX2, so the Auto-Configure action the user tried did not call the dedicated PCSX2 apply service.
- Keyboard V1 writes the current portable `PCSX2.ini` keyboard convention only. It does not prove SDL/XInput/gamepad behavior.

### Commits This Session

- `382f13b` Add dedicated PCSX2 keyboard backend lane
- `5b0487f` Add dedicated PCSX2 frontend lane
- `9a81597` Enable PCSX2 auto-configure integration
- `643a502` Rebuild frontend dist for PCSX2 lane

### What Was Implemented

- Backend PCSX2 service:
  - Exact target only: `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`
  - Backup root: `.aa/backups/pcsx2/keyboard`
  - Confirmation phrases:
    - `APPLY PCSX2 KEYBOARD`
    - `RESTORE PCSX2 KEYBOARD`
  - Managed sections: `[InputSources]` and `[Pad1]`
  - Validation fails on duplicate `[InputSources]` or `[Pad1]`
  - Apply and restore refuse while `pcsx2-qt.exe` / `PCSX2.exe` is running
  - Rollback restores original bytes exactly if post-write validation fails
- Dedicated backend routes:
  - `POST /api/local/console_wizard/pcsx2/keyboard/preview`
  - `POST /api/local/console_wizard/pcsx2/keyboard/apply`
  - `POST /api/local/console_wizard/pcsx2/keyboard/restore`
- Frontend PCSX2 lane:
  - Uses PCSX2-specific handlers only
  - Shows root-relative target path, not raw drive-letter path
  - Shows Keyboard INI / Pad1-only status, preview diff, process-lock state, backup/restore metadata, validation, and blocked reasons
- Source safety:
  - PCSX2 remains outside `wizard_config_writer`
  - No user-profile Documents/AppData path is used
  - No hard-coded `W:\` or `A:\` path is used
  - Exact sanctioned path was added for `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`

### Live Diagnostic After User Tried Auto-Configure

- Repo was clean at `643a502`.
- Live portable file exists:
  - `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`
- Live file already contains the V1 keyboard map:
  - `[InputSources] Keyboard = true`
  - `[Pad1]` uses keyboard bindings such as `Up = Keyboard/Up`, `Cross = Keyboard/K`, `Square = Keyboard/J`, `Start = Keyboard/Return`
- No `.aa/backups/pcsx2/keyboard` backup directory was found after the user's Auto-Configure attempt.
- Audit log showed PCSX2 was skipped by `controller_cascade`:
  - `emulator: "pcsx2"`
  - `status: "skipped"`
  - `config_path: null`
  - sometimes `mapping_keys: ["Pad1"]`
- Root cause found in `backend/services/controller_cascade.py`:
  - `GENERIC_CASCADE_WRITE_DISABLED_EMULATORS = {"pcsx2"}`
  - `_run_emulator_step()` still returns skipped for PCSX2 before any generic write
- LaunchBox metadata has multiple PS2 candidates:
  - `PCSX2`
  - `PCSX2-Controller`
  - `PCSX2 Joystick`
  - RetroArch PS2 entries
- Current default PS2 LaunchBox entry appears to be `PCSX2-Controller`, pointing at `Emulators\PCSX2\pcsx2-qt.exe`, so it likely uses the same portable PCSX2 install. This still needs to be made explicit in the Wizard report.

### Validation Used

- Backend:
  - `python -m pytest backend/tests/test_pcsx2_controller_config.py backend/tests/test_pcsx2_controller_config_routes.py backend/tests/test_console_wizard_domains.py backend/tests/test_console_wizard.py backend/tests/test_controller_cascade.py`
  - Result: `92 passed`
- Frontend:
  - `npm test -- frontend/src/panels/console-wizard/__tests__`
  - Result: `139 passed`
- Build:
  - `npm run build:frontend`
  - Result: passed, with the existing Vite warning about `frontend/src/services/newsClient.js` being both dynamically and statically imported

### What Is Not Solved Yet

- The top Control Wizard Auto-Configure button is not fully real for PCSX2 yet because the path the user exercised still used the old cascade behavior that skips PCSX2.
- The dedicated PCSX2 lane and service can safely write Keyboard INI / Pad1-only config, but the top orchestration needs to call that dedicated service instead of treating PCSX2 like a generic cascade emulator.
- Keyboard V1 only works if the cabinet controls actually emit the keyboard keys written into `PCSX2.ini`.
- If the cabinet controls present to PCSX2 as XInput/SDL/8BitDo, PCSX2 may ignore the Keyboard INI map during gameplay. That is a separate discovery and implementation slice.

### Recommended Next Fresh Session Plan

1. Confirm repo facts:
   - `git status --short`
   - branch is `codex/2026-04-23-baseline`
   - HEAD should include `643a502` or later
2. Reproduce the current user-visible failure:
   - Run or inspect the top Auto-Configure control
   - Confirm PCSX2 reports skipped in `.aa/logs/audit/changes.jsonl`
   - Confirm no new `.aa/backups/pcsx2/keyboard/...PCSX2.ini.bak` is created
3. Fix orchestration, not the generic writer:
   - Keep `GENERIC_CASCADE_WRITE_DISABLED_EMULATORS = {"pcsx2"}` unless a better explicit guard replaces it
   - Add or adjust the top Auto-Configure flow so PCSX2 is routed through the dedicated PCSX2 keyboard service
   - Return clear UI states: `applied`, `blocked`, `skipped`, `no_changes`, or `failed`
   - Include the PCSX2 target as `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`
4. Add tests for the actual top Auto-Configure path:
   - PCSX2 exact target present, sanctioned, PCSX2 not running -> dedicated service called, backup created, read-back validation passes
   - PCSX2 running -> PCSX2 remains visible but blocked/report-only
   - target missing/unsanctioned/duplicate sections -> blocked with reason
   - generic cascade writer is not used for PCSX2
5. Add LaunchBox-target proof:
   - Parse or surface the default PS2 emulator entry
   - Report whether the default entry resolves to the same portable `LaunchBox/Emulators/PCSX2/pcsx2-qt.exe`
   - If the user launches a different PS2 lane such as `PCSX2 Joystick` or RetroArch PS2, report that the Wizard did not configure that target
6. Decide the next input-model slice:
   - If the cabinet controls emit keyboard keys, finish Keyboard V1 end-to-end and verify in game
   - If the cabinet controls emit XInput/SDL, do not guess. Run a PCSX2 UI binding/diff discovery pass against temp or backed-up portable config, then design a dedicated SDL/XInput writer with the same preview/backup/apply/validate/restore gates
7. Only after proof:
   - Rebuild `frontend/dist` last
   - Commit in separated slices: backend orchestration/tests, frontend status/reporting/tests, dist rebuild

### Carry-Forward Rules

1. PCSX2 must remain on a dedicated writer/service path. Do not route it through `wizard_config_writer` or broad generic cascade writes.
2. Do not touch Documents, AppData, or guessed PCSX2 user-profile paths.
3. Do not hard-code drive letters.
4. Do not claim PCSX2 is fully operational until the same top Auto-Configure button creates a PCSX2 backup, applies through the dedicated route, validates read-back, and the default LaunchBox PS2 emulator responds in game.
5. Treat SDL/XInput as a future slice. It is likely needed if the cabinet presents as a controller rather than a keyboard, but it must be discovered and proven before writing.

---

## 2026-05-25 - Controller Wizard Full Emulator Suite Completion

### Summary

- Branch: `codex/2026-04-23-baseline`
- Current HEAD: `bfca9eb` (`Rebuild frontend dist for 5 new Controller Wizard read-only preview lanes`)
- Controller Wizard now has read-only preview lanes for ALL 11 backend-supported emulators.
- Shared `previewLaneSafety.jsx` extracted from 4 inline implementations (-80 lines duplication).
- 130/130 tests across 12 suites, all green. Build passes.
- Knowledge base session summary uploaded to NotebookLM (Arcade Assistant notebook, source ID `3730761d`).

### Commits This Session

- `d27203c` Extract shared previewLaneSafety.js utility from 4 read-only preview lanes (zero behavior change)
- `07d82f8` Add 5 remaining read-only preview lanes (Yuzu, Citra, Xenia, Vita3K, Flycast) to Controller Wizard
- `bfca9eb` Rebuild frontend dist for 5 new Controller Wizard read-only preview lanes

### Architecture Decisions

1. **previewLaneSafety.jsx is agent-agnostic shared PPE** — path redaction, text sanitization, renderer normalizer, Fact component. No agent identity, no authority, no fetch calls.
2. **Flycast is split-ownership**: Dreamcast = Wizard (this lane), Naomi/Atomiswave = Chuck (NOT this lane). Documented in code + enforced by test.
3. **All 9 read-only lanes use GET + PREVIEW_SCOPE ('state')** — no POST/PUT/PATCH/DELETE.
4. **LIVE_WRITE_DOMAIN_IDS remains {"retroarch"} only**.

### Agent Domain Ownership Map

- Controller Wizard: handheld/console emulator configs (Read: all 11, Write: Cemu + Dolphin only)
- Controller Chuck: arcade cabinet/control-panel configs (next to implement)
- LED Blinky: LED lighting configs (TBD)
- Gunner: light gun configs (TBD)
- Vicky: voice controller (TBD)
- Doc: diagnostics (TBD)
- All 6 lower agents planned for diagnostic mode.

### Test Coverage

| Suite | Tests |
|---|---|
| Cemu | 42 |
| Dolphin | 9 |
| Redream | 8 |
| DuckStation | 8 |
| PPSSPP | 8 |
| RPCS3 | 8 |
| Yuzu | 8 |
| Citra | 8 |
| Xenia | 8 |
| Vita3K | 8 |
| Flycast | 9 |
| wizContext | 6 |
| **TOTAL** | **130** |

### Recommended Next Session Starting Point

- Start by confirming `git status --short`; expected drift is `M ROLLING_LOG.md` and `?? .cursor/` `?? .grok/`.
- Run Claude Code audit against all 9 read-only lanes (prompt provided in session).
- Move to Controller Chuck panel next — apply same read-only pattern to arcade emulators.
- Do not add write authority to read-only lanes until backend safety routes are proven.

---
## 2026-05-17 - Controller Wizard Dolphin pilot closeout

### Summary

- Branch: `codex/2026-04-23-baseline`
- Current HEAD: `eb95a31` (`Update WIZ context to describe completed Dolphin Preview Apply Restore lane`)
- Controller Wizard now has a completed Dolphin-specific GCPadNew.ini Preview → Apply → Restore pilot lane.
- Dolphin has scoped operator-gated live-write authority through its own backend route family, outside the broad live-write registry.
- This closeout replaces stale renderer/provenance notes that named non-current SHAs from another branch and understated the completed Dolphin pilot.

### Controller Wizard Work Completed

- Dolphin backend discovery, parser, renderer, preview, backup/log, apply, restore, and route gates are committed.
- Dolphin frontend Preview, Apply, and Restore controls are committed inside the Dolphin GCPadNew.ini pilot lane.
- WIZ context now describes the completed Dolphin-specific Preview → Apply → Restore lane.

### Preserved Truths

- `LIVE_WRITE_DOMAIN_IDS` remains exactly `{"retroarch"}`.
- RetroArch remains the only broad live-write domain in the registry.
- Dolphin is a scoped Dolphin-specific operator-gated route family, not a registry-wide live-write expansion.
- Cemu, RPCS3, and Redream do not yet have live apply/restore lanes in this branch.
- `gamepad_preferences.json` remains unused by `generate_configs`.
- Chuck/Wizard ownership boundaries remain clean.

### Final Dirty State

- `ROLLING_LOG.md` is intentionally dirty for this corrected Controller Wizard closeout.
- `.cursor/` remains untracked and must not be staged unless Greg explicitly asks.

### Recommended Next Session Starting Point

- Start by confirming `git status --short`; expected drift is `M ROLLING_LOG.md` and `?? .cursor/`.
- If continuing Controller Wizard expansion, plan the next emulator as a new narrow read-only lane first.
- Do not treat Dolphin as proof that every emulator is live-write capable.

---

## 2026-05-14 17:51 - ScoreKeeper Sam finish-line checkpoint

### Summary

- ScoreKeeper Sam S0 through S3 are complete.
- S4 code/config/prompt/test hardening is complete.
- S4 cabinet proof remains deferred until the Arcadia system is complete, duplicated to a cabinet drive, and validated on real cabinet hardware.
- No MAME ROM should be marked V1-proven yet.
- Office MAME proof may be possible later, but full cabinet proof waits until Arcadia is duplicated and running on a cabinet.

### Commits Documented

- `de5d941` - Harden ScoreKeeper Sam score safety paths
- `68d3729` - Guard PID lifecycle exit dedup
- `ded66af` - Unify ScoreKeeper score write contract
- `4670e3d` - Harden Sam tournament persistence and archive flow
- `e8267d3` - Disable advanced Sam routes and cap chat history
- `176691e` - Add Sam MAME support matrix and capture honesty guards
- `9e78fac` - Quiet LED shim fallback when daemon is unavailable

### Phase Status

- S0 strengthened baseline: complete
- S1 score write trust contract: complete
- S2 tournament persistence + local archive: complete
- S3 route surface cleanup + safety parity: complete
- S4 code/config/prompt/test hardening: complete
- S4 cabinet proof: pending
- S5 Big Board/UI honesty: not started

### Proof Boundary

- Manual scoring remains universal.
- hi2txt/MAME post-game capture infrastructure exists, but it is not V1-proven for any ROM until proof is recorded.
- Lua/live scoring remains unproven and disabled.
- OCR/Vision and non-MAME automatic scoring remain cut from V1.
- The supported-game matrix is the authority for customer-facing automatic MAME capture claims.
- Sam must not call any ROM supported or proven unless the matrix says `v1_status: proven` and includes cabinet proof details.

### Next Planned Step

- When Arcadia is cabinet-ready, run the S4 proof runbook against real cabinet hardware and record results in the supported-game matrix.
- S5 Big Board/UI honesty can happen later if Greg chooses that path first.
- Do not begin S4 proof or S5 from this checkpoint.

---

## 2026-05-13 - Dewey historian quality and ScoreKeeper Sam voice/safety/audit checkpoint

### Summary

- Dewey historian answer quality landed in `46082fd816d6626c5ac76e779c4c1fb79b1edcd9` (`Improve Dewey historian response quality`):
  - Relaxed Dewey's old hard 60-word cap into a concise historian target.
  - Added cabinet-aware answer shaping for standard arcade history responses.
  - Added concrete truth anchors for Robotron, Duck Hunt, PlayChoice-10, Nintendo VS. System/red tent, Mortal Kombat, Galaga, Street Fighter II, and Pong.
  - Preserved deterministic media intent behavior and `show_game_media` rules.
  - Added lightweight prompt-contract coverage.
- Dewey hardware/cabinet-family handling exists as a separate source commit in the current history: `7c066cfb22e3a4e8b734318412732f32a3041e40` (`Add Dewey arcade hardware entity handling`):
  - This records the PlayChoice / Nintendo VS. System / red tent pass separately from the later contextual fallback commit.
  - Current Dewey behavior should preserve Robotron, PlayChoice, Vs. Duck Hunt, and contextual Mortal Kombat cabinet media behavior together.
- ScoreKeeper Sam voice auto-send landed in `e5467c3a0edb45be6f61c6f77a840567765b82db` (`Auto-send Sam voice transcripts`):
  - Sam now shows voice draft states in chat: `Listening...`, `Transcribing...`, then the final transcript.
  - Non-empty final voice transcripts auto-send through the same `submitChatMessage(...)` path used by typed chat.
  - Blank/no-speech input gives useful feedback: `No speech detected. Try again when you are ready.`
  - Voice input is blocked while Sam is processing so overlapping chat requests do not fire.
  - Duplicate voice sends are guarded with session id, sent flags, in-flight transcript refs, and auto-send timers.
  - Voice-sourced guarded actions still use the existing preview/confirm safety flow; no destructive action auto-executes from voice.
- ScoreKeeper Sam safety/honesty tightening landed in `327e1092004632811658c2633008c52474d3161a` (`Tighten Sam action safety and score honesty`):
  - Instructional and hypothetical tournament questions are treated as help requests, not actions.
  - Incomplete voice fragments such as `So if I were to...` and `If I wanted to...` no longer trigger action cards.
  - Explicit tournament creation still follows the guarded confirmation path.
  - Sam's score-reading language now leads with local ScoreKeeper truth and avoids overclaiming universal hi2txt, Lua live scoring, OCR, TeknoParrot, Daphne, or Hypseus automation.
  - Regression coverage was added for instruction-vs-action classification and score-reading honesty.
- The accidental tournament created by the old instructional-classification bug was removed from the active local tournament directory and archived instead:
  - Removed from active path: `W:\Arcade Assistant Master Build\.aa\state\scorekeeper\tournaments\8334aa78.json`
  - Archived at: `W:\Arcade Assistant Master Build\.aa\backups\scorekeeper\accidental_tournaments\20260513_193322_8334aa78.json`
  - Historical audit evidence remains in `W:\Arcade Assistant Master Build\.aa\logs\scorekeeper_changes.jsonl`, line 10, as `tournament_create` at `2026-05-13T19:33:22.243009`.
- A read-only ScoreKeeper Sam truth audit was completed after the Sam safety fix:
  - No code, state, build output, or git history was modified during the audit.
  - Current tracked worktree was clean; only `.cursor/` remained untracked.
  - Sam was classified as prototype-ready / V1-partial rather than fully V1-ready.
  - Genuinely usable now: mounted Sam panel, typed chat, final-transcript voice auto-send, guarded actions, local manual score preview/apply, local high-score display, basic local JSON tournament create/load/report/complete, score coverage, and review queue basics.
  - Working but partial: cabinet high-score aggregation, WebSocket refresh, MAME post-game/high-score ingestion, Big Board display, current-game points-to-beat, and live score widget fallback behavior.
  - Risk/gap areas identified: autosubmit write parity with preview/apply/backup rules, direct bracket-click optimistic persistence, advanced tournament route import mismatch, local tournament archive UI, live MAME proof, OCR/Vision proof, and some cosmetic/misleading cabinet analytics labels.

### Verification

- Dewey historian/media verification stayed green:
  - `npm test -- tests/frontend/deweyMediaUtils.test.js --runInBand` passed.
  - `python -m pytest backend/tests/test_dewey_media_intent.py backend/tests/test_dewey_historian_prompt.py -q` passed.
  - `npm run build` from `frontend/` passed.
- ScoreKeeper Sam voice/safety verification stayed green:
  - `npm test -- tests/frontend/scorekeeperActionSafety.spec.js tests/frontend/scorekeeperClient.spec.js tests/frontend/scorekeeperEventNormalization.spec.js tests/frontend/scorekeeperLivePathStatic.spec.js --runInBand` passed.
  - `npm run build` from `frontend/` passed.
- Read-only audit state:
  - `git status --short` showed only `?? .cursor/`.
  - `git diff --name-only` returned no tracked changes before this rolling-log update.
  - Active local tournament `8334aa78.json` was absent from `state\scorekeeper\tournaments`.
  - Archived accidental tournament copy was present under `.aa\backups\scorekeeper\accidental_tournaments`.
  - Current local Sam state included `scores.jsonl` with 132 rows, `score_attempts.jsonl` with 117 rows, `mame_scores.json`, and `high_scores_index.json` with 3 indexed games.
  - `mame_live_score.json` and `ai_scores.json` were not present at audit time, so live MAME/OCR remained unproven on current local state.

### Carry-Forward Rules

1. Keep Sam's safety/honesty fix preserved before adding more Sam features.
2. Treat Sam's reliable source of truth as local ScoreKeeper data first: manual entries, reviewed attempts, saved local tournaments, and supported local high-score paths.
3. Do not let instructional/hypothetical questions or incomplete voice fragments create, queue, preview, or apply tournament/score state.
4. Do not claim live MAME scoring, hi2txt coverage, Lua plugin support, or OCR capture as broadly automatic without fresh proof for the specific route/game/platform.
5. Before V1, harden ScoreKeeper write parity, bracket persistence, tournament archive behavior, and live MAME proof rather than expanding Sam's feature surface.

### Known Unrelated Warnings

- Existing Vite warning: Dewey gaming news `newsClient.js` is both dynamically and statically imported.
- Existing backend pytest warnings include Pydantic deprecation warnings in scorekeeper/model code.
- `.cursor/` remains untracked and unrelated.

---

## 2026-05-13 - Dewey media, hardware, voice draft, and contextual cabinet fallback checkpoint

### Summary

- Dewey cabinet/media intent resolution landed in `e0438e3c2a013faae5e7d210234192da81d0df0e` (`Add Dewey cabinet media intent resolution`):
  - Robotron-style requests such as cabinet pictures, control panels, marquees, side art, and cabinet lookups now resolve through deterministic Dewey/LaunchBox media paths.
  - Resolver output and `/api/local/dewey/chat` SSE `gallery_images` payloads are promoted into Dewey's existing gallery UI.
  - Robotron alias-aware resolution maps `Robotron` to indexed `Robotron: 2084` artwork.
  - Backend and frontend regressions were added for Robotron media intent and gallery payload handling.
- Dewey mic-flow tightening landed in `4661025d64f00e12d059033cb787b3d982af32c7` (`Tighten Dewey voice draft mic flow`):
  - Dewey now shows immediate user-side voice draft states: `Listening...` -> `Transcribing...` -> final transcript.
  - No-audio voice input now gives useful feedback instead of silently failing.
  - `useGemSpeech` gained optional callbacks and configurable VAD timing while preserving shared defaults.
  - Boundary: this remains final-transcript STT, not live word-by-word transcription.
- Dewey hardware/cabinet-family handling was completed as part of the Dewey media/context work represented by `f389405a20e3cf089a7e76410b584eb4b4c90fba` (`Add Dewey contextual cabinet media fallback`):
  - Dewey recognizes `PlayChoice`, `PlayChoice-10`, `Nintendo VS. System`, `Vs. Duck Hunt`, and `red tent` phrasing.
  - Hardware/cabinet-family media requests are not treated as simple failed game-title lookups.
  - Duck Hunt context was corrected: it is famous as an NES Zapper title, but `Vs. Duck Hunt` and PlayChoice-10 gave it Nintendo arcade presence.
- Dewey contextual cabinet media fallback landed in `f389405a20e3cf089a7e76410b584eb4b4c90fba`:
  - Follow-ups like `I would like to see the cabinet` now use Dewey's active subject.
  - Backend can recover media subjects from recent Dewey history.
  - STT drift like `He showed me the arcade cabinet for Mortal Kombat` is treated as media intent.
  - Old production fallback copy containing `braintrust`, `Mind rephrasing`, or `still reaching out` was removed from Dewey production paths.
  - Gateway now has a controlled Wikimedia-backed web image fallback after local Dewey/LaunchBox and hardware/entity paths fail.
  - Gated timing instrumentation is available with `localStorage.DEWEY_MEDIA_TIMING = "1"` on the frontend and `DEWEY_MEDIA_TIMING=1` in backend/gateway.
  - Dewey chat history cap was reduced from 12 to 8 messages to keep media turns lighter.

### Verification

- `npm test -- tests/frontend/deweyMediaUtils.test.js --runInBand` passed.
- `python -m pytest backend/tests/test_dewey_media_intent.py -q` passed.
- `npm run build` from `frontend/` passed.
- Browser smoke loaded `/assistants?agent=dewey`.
- Direct controlled web fallback for `Mortal Kombat arcade cabinet` returned 1 Wikimedia image.
- No production Dewey path contains `braintrust`, `Mind rephrasing`, or `still reaching out`; remaining matches are negative test assertions only.

### Known Unrelated Warnings

- Existing Pydantic deprecation warnings appear in backend scorekeeper/model code during pytest.
- Existing Vite warning: `newsClient.js` is both dynamically and statically imported by Dewey gaming news code.

---

## 2026-05-11 - ScoreKeeper Sam V1 closure, MAME feedback proof, and 1942 RAM-live discovery prep

### Summary

- Closed ScoreKeeper Sam V1 safety and persistence passes:
  - `04652fab04bb1b9e11c6dc18dba96f92e046c951` Tighten ScoreKeeper manual score identity
  - `d6819744adfc1fdfc6bd959e852048d94e2bdf96` Harden ScoreKeeper Sam action safety
  - `b419f193a93ed67bcf8e77732b551308b9fa0aab` Sync ScoreKeeper production bundle
  - `ef8d7f8668889c8c6254a67111eccb89faf8bc0a` Finish ScoreKeeper MAME score feedback
  - `010b7dc44306fabdc1da560f507509fc9c59b0c1` Sync ScoreKeeper MAME feedback production bundle
- Proved manual score preview/apply preserves LaunchBox GUID `e384d6a9-5d03-4074-be52-e189359ef2cd` for 1942 and rejects mismatched typed titles without writing mixed title/GUID state.
- Proved Sam action safety: chat/AI/voice paths cannot directly run destructive score, reset, restore, undo, or tournament-changing actions without the preview/apply or explicit confirmation gates.
- Proved Tournament V1 behavior without code changes: create, persist, resume, advance, complete, list/archive, and chat reset safety all held through the local tournament JSON path.
- Rebuilt and served the production bundle through gateway `8787` for the accepted Sam V1 behavior.
- Implemented and proved the MAME high-score/post-game feedback path:
  - backend startup starts the hiscore watcher
  - watcher observes MAME score sources and `.aa/state/scorekeeper/mame_scores.json`
  - pipeline writes through `scores.jsonl`, gateway broadcast, `/scorekeeper/ws`, LiveScoreWidget, and Sam leaderboard
  - controlled 1942 proof wrote score `40007` for `P7COD`
  - LaunchBox GUID stayed authoritative and `1942` stayed ROM metadata only
- Rebuilt and proved the production bundle for accepted MAME feedback behavior through gateway `8787`.
- Ran Pass 7B RAM-live feasibility:
  - confirmed RAM-live Lua plugin exists and writes `mame_live_score.json`
  - confirmed `/api/scores/live` and LiveScoreWidget can consume live data
  - confirmed 1942 is not in the production RAM-live ROM map
  - confirmed active emulator folders do not have `plugins\arcade_assistant_scores` installed/enabled
  - confirmed `plugin.ini` has no Arcade Assistant plugin entry
  - confirmed the installer script is hard-coded to `A:\`, not current `W:\`
  - concluded 1942 RAM-live implementation is not safe until the active score RAM address and encoding are proven
- Prepared Pass 7C discovery tooling only:
  - `W:\Arcade Assistant Master Build\.aa\state\scorekeeper\discovery\1942_ram_delta_logger.lua`
  - `W:\Arcade Assistant Master Build\.aa\state\scorekeeper\discovery\analyze_1942_ram_delta.py`
  - logger watches candidate 1942 RAM ranges and writes compact JSONL deltas under the project `.aa` discovery path
  - logger does not write `mame_live_score.json`, `mame_scores.json`, `scores.jsonl`, tournaments, broadcasts, plugin config, or frontend bundles
- Cleaned accidental duplicate discovery files under `W:\.aa\state\scorekeeper\discovery\`; the sanctioned copies remain under `W:\Arcade Assistant Master Build\.aa\state\scorekeeper\discovery\`.
- No commit was made for RAM-live feasibility or discovery tooling; discovery files are runtime/research artifacts only unless explicitly promoted later.

### Current 1942 RAM Discovery Command

```powershell
Set-Location "W:\Arcade Assistant Master Build\Emulators\MAME Gamepad"

.\mame.exe 1942 `
  -skip_gameinfo `
  -waitvsync `
  -nofilter `
  -keyboardprovider dinput `
  -rompath "W:\Arcade Assistant Master Build\Roms\MAME" `
  -autoboot_delay 1 `
  -autoboot_script "W:\Arcade Assistant Master Build\.aa\state\scorekeeper\discovery\1942_ram_delta_logger.lua"
```

### Carry-Forward Rules

1. Do not add 1942 to the production RAM-live ROM map until the live in-game score address, byte length, encoding, and reset behavior are proven from runtime logs.
2. Keep LaunchBox GUID as authoritative `game_id`; ROM/MAME names remain metadata or lookup aliases only.
3. Do not modify `plugin.ini`, emulator plugin folders, production ScoreKeeper code, or `frontend/dist` during discovery.
4. Preserve the accepted post-game/high-score MAME feedback path while investigating RAM-live support.

---

## 2026-05-11 19:35 EDT / 23:35 UTC - ScoreKeeper current-game points-to-beat runtime proof

### Summary

- Proven commits:
  - `6e8b361` Record confirmed LaunchBox current-game context for ScoreKeeper
  - `e11ef69` Add ScoreKeeper current-game score context endpoint
  - `a265a3b` Show current-game points to beat in ScoreKeeper Sam
  - `4e5d582` Map MAME ROM aliases for ScoreKeeper current-game scores
- Runtime proof used `1942`, resolved live through LaunchBox as `Arcade MAME` with LaunchBox GUID `e384d6a9-5d03-4074-be52-e189359ef2cd`.
- Launch response was `success=true`, `method_used=direct`, and not `_unconfirmed`.
- ScoreKeeper current-game context returned `fresh=true`, `score_match_type=mame_rom_alias`, `score_lookup_key=mame_1942`, `top_score=40000`, and `points_to_beat=40001`.
- Sam UI displayed `Points to beat for 1942: 40,001`, confirming current-game display instead of cabinet-wide fallback.
- WARN: player label showed mojibake `Â© CAPCOM` from existing score data; identity matching and points-to-beat were unaffected.
- Git status remained clean before and after the runtime proof.

---

## 2026-05-05 - Gateway FastAPI health timeout checkpoint

### Summary

- FastAPI backend was restored on 127.0.0.1:8000 and /health returned 200.
- Gateway was online on 127.0.0.1:8787 but initially reported fastapi.connected=false because the FastAPI sub-check timed out at 2500ms.
- Increased only the gateway FastAPI health sub-check timeout from 2500ms to 10000ms in gateway/routes/health.js.
- Verified node --check passed.
- Verified gateway /api/health now reports fastapi.connected=true.
- No launch proof was attempted in this checkpoint.

---

## 2026-05-04 - RetroArch per-Gem appendconfig migration checkpoint

### Summary

- Migrated active RetroArch appendconfig fragments from the old shared ownership model into per-Gem canonical stores:
  - Wiz: console/handheld fragments
  - Chuck: arcade fragments
  - Gunner: light-gun fragments
- Updated retroarch_adapter.py so platform fragments are written to .aa/state/{owner}/canonical_configs/.
- Added ownership normalization so display names and slug/platform IDs resolve to the same Gem owner.
- Fixed exe-relative overlay resolution so relative overlay refs such as overlays/Nintendo-Game-Boy.cfg resolve against the RetroArch executable directory.
- Verified dry-run command generation still emits --appendconfig for Wiz Game Boy, Chuck Sammy Atomiswave, and Gunner NES Gun Games.
- Verified Game Boy overlay/bezel fragment preservation.
- Runtime visual launch proof remains deferred to a separate W-drive runtime proof.

---

## 2026-05-01 - LoRa Numbered Launch Candidate Hydration

### Status

Implemented a narrow frontend fix for numbered LoRa launch disambiguation selections that resolve from minimal candidate payloads.

### Scope

- Pending launch selections now hydrate a selected candidate from the current loaded game list or `/api/launchbox/games/{id}` before launch when path fields are missing.
- Hydrated candidates preserve title, platform, id, and year while adding LaunchBox path aliases needed by Blinky ROM identity derivation.
- If hydration fails, LoRa logs a warning and continues the existing launch path with the minimal candidate.
- Backend launch behavior, backend Blinky behavior, AI/tool routing, Cemu, and unrelated panels are unchanged.

---

## 2026-05-01 - LoRa Conversational Launch Disambiguation

### Status

Implemented a narrow frontend fix for LoRa typed/voice launch shortcuts when a requested game resolves to multiple LaunchBox matches.

### Scope

- LoRa now stores pending launch candidates after multiple resolve matches and lists numbered choices in chat.
- Numeric follow-up replies launch the selected candidate through the existing LaunchBox launch path.
- `cancel`, `nevermind`, and `never mind` clear the pending selection without launching.
- Launch command parsing now extracts MAME/Wii U platform suffixes such as `Arcade MAME`, `MAME`, `Nintendo Wii U`, `Wii U`, and `Cemu`.
- Backend launch behavior, LoRa AI chat routing, AI provider/tool routing, and prompts are unchanged.

---

## 2026-05-01 - LoRa MAME Blinky Identity Fix

### Status

Implemented a narrow frontend identity fix for LoRa-to-Blinky launch events.

### Scope

- LoRa now passes structured game objects into Blinky launch/selection calls instead of only the display title.
- Blinky payloads derive ROM identity from LaunchBox path fields first, so MAME `puckman.zip` becomes `puckman`.
- MAME-like platform names such as `Arcade MAME` normalize to `MAME` for LEDBlinky.
- Blinky `success:false` HTTP 200 responses are logged as contained frontend warnings instead of clean launch-success feedback.
- Backend launch behavior, backend Blinky timeout behavior, Cemu strategy, and unrelated panels are unchanged.

---

## 2026-05-01 - Cemu No-Pipe Process Strategy Checkpoint

### Status

Implemented the smallest Cemu process-strategy change to reduce display/GPU/DWM freeze risk.

### Scope

- Cemu direct adapter now opts into `no_pipe` detached process handling.
- Fullscreen args and manifest flags are unchanged.
- The duplicate `-g` flag issue is acknowledged but intentionally deferred.
- Launcher-agent escalation is deferred unless `no_pipe` alone does not resolve testing.

### Runtime Impact

- Cemu no longer goes through the stderr-trap stdout/stderr pipe path when launched by the direct adapter.
- No LaunchBox LoRa, LED Blinky, backend launch policy, frontend source, or `frontend/dist` files changed.

---

## 2026-05-01 - LoRa Blinky Launch Side-Effect Containment

### Status

Implemented a narrow frontend containment fix so LoRa game launches keep Blinky lighting as a best-effort side effect.

### Scope

- LoRa still attempts the Blinky launch side-effect before backend launch.
- Blinky side-effect failures are caught locally, logged with launch context, and the backend game launch continues.
- No Cemu launch strategy change yet.
- No backend launch behavior change yet.

### Runtime Impact

- Prevents unhandled promise rejections from the LoRa Blinky launch side-effect.
- No visual UI behavior changed.

---

## 2026-05-01 - STT Provider-Neutral Adapter Checkpoint

### Status

Implemented the smallest safe STT-neutralization pass without changing the live `/ws/audio` voice capture contract.

### Scope

- Added `gateway/lib/sttAdapter.js` as the provider-neutral transcription adapter.
- `gateway/ws/audio.js` still owns WebSocket sessions, MediaRecorder chunk buffering, timing, limits, and transcript message shape.
- Current OpenAI transcription behavior remains the default implementation.
- Existing Supabase proxy behavior remains backward-compatible through `whisper-proxy`; no Supabase function was renamed or redeployed.
- Backend health now reports neutral STT provider/model fields while preserving existing env fallbacks.

### Runtime Impact

- Vicky, Dewey, LoRa, Console Wizard, Gunner, and Doc still use their existing `/ws/audio` paths.
- No frontend source files or `frontend/dist` files were changed.
- Google/Gemini STT selection remains deferred until a provider implementation is added behind the adapter.

---

## 2026-04-30 - MAME Windows Detached Spawn Checkpoint

### Status

Implemented the narrow Windows-safe spawn strategy for built-in MAME direct launches.

### Scope

- `backend/services/launcher.py` now hands built-in MAME direct launches to Windows using `cmd.exe /d /c start`.
- The previous controlled Pac Man retest proved the route reached `before_popen` and then blocked inside direct `subprocess.Popen(...)` before `after_popen`.
- Existing MAME command intent is preserved: `mame.exe -rompath <rompath> <rom> -skip_gameinfo`.
- `AA_LAUNCH_TRACE` timing now records `mame_spawn_strategy_selected`, `before_windows_detached_spawn`, and `after_windows_detached_spawn`.
- Non-MAME launch paths keep their existing stderr-trap, launcher-agent, and fallback behavior.

### Runtime Impact

- No frontend, gateway, plugin, LaunchBox XML, emulator config, STT/voice, Sam, Gunner, or Doc files changed.
- No `frontend/dist` rebuild was performed in this pass.
- Backend restart and one controlled Pac Man retest are required.

---

## 2026-04-30 - LaunchBox Launch Phase Timing Checkpoint

### Status

Added narrow gated instrumentation for the Pac Man / Arcade MAME launch timeout investigation.

### Scope

- `backend/routers/launchbox.py` now writes route-level launch phase timing when `AA_LAUNCH_TRACE` is enabled.
- `backend/services/launcher.py` now writes launcher-level phase timing for method selection, direct launch entry, MAME command construction, and process spawn.
- Timing records are appended to `logs/launch-phase-timing.jsonl`.
- The existing MAME fire-and-forget behavior was retained.

### Runtime Impact

- No launch behavior changed beyond instrumentation.
- No frontend, gateway, plugin, LaunchBox XML, emulator config, or `frontend/dist` files changed.
- Backend restart and one controlled Pac Man retest are required to capture timing evidence.

---

## 2026-04-30 - MAME Direct Launch Fire-and-Forget Checkpoint

### Status

Implemented the narrow backend launch timeout fix for built-in MAME direct launches.

### Scope

- `backend/services/launcher.py` now spawns built-in MAME direct launches as detached fire-and-forget processes.
- The Pac Man / Arcade MAME timeout audit showed the backend route was reaching the direct MAME path but timing out under the 30-second `/api/launchbox/launch/{game_id}` route wrapper.
- MAME command construction is preserved, including `mame.exe -rompath <rompath> <rom> -skip_gameinfo`.
- Non-MAME launch paths keep their existing stderr-trap, launcher-agent, and fallback behavior.

### Runtime Impact

- No frontend, gateway, plugin, LaunchBox XML, emulator config, STT/voice, Sam, Gunner, or Doc files changed.
- No `frontend/dist` rebuild was performed in this pass.
- Controlled launch verification is required after this implementation checkpoint.

---

## 2026-04-30 - LoRa Chat Launch Intent Checkpoint

### Status

Completed the smallest safe frontend-only LoRa chat/voice launch-intent fix.

### Scope

- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` now detects clear launch/play/start/open/run requests in typed chat and voice transcripts.
- Clear launch intents route through the existing `resolveAndLaunch()` flow instead of the text-only `/api/local/lora/chat` AI conversation route.
- `/api/local/lora/chat` remains text-only LoRa conversation for normal non-launch chat.
- The Play button path and `launchGame(game)` behavior were preserved.

### Runtime Impact

- No backend, gateway, emulator, plugin, LaunchBox XML, or external hard-drive configuration changed.
- No real game launch test was run in this pass.
- No `frontend/dist` rebuild was performed in this pass.

---

## 2026-04-30 - Shared AI / Engineering Bay Legacy Cleanup Checkpoint

### Status

Completed the shared AI / Engineering Bay legacy cleanup lane.

### Scope

- Obsolete frontend generic AI/SSE demo paths remain deleted after targeted import checks showed no live imports.
- `frontend/src/panels/_kit/index.ts` no longer exports the retired `useAIAction` hook.
- `frontend/src/panels/index.json` no longer advertises `useAIAction` as a live Panel Kit component or integration path.
- `scripts/smoke_engineering_diag_context.mjs` was formalized as a read-only Engineering Bay diagnostic context smoke test.
- Temporary gateway legacy AI debug probe residue was removed from the worktree.

### Runtime Impact

- No LaunchBox/emulator portability behavior changed.
- No plugin, Sam, Gunner, or Doc/SystemHealth runtime behavior changed.
- No `frontend/dist` rebuild was performed in this pass.

---

## 2026-04-30 - Doc Diagnostic Safety Cleanup Checkpoint

### Status

Completed the Doc/SystemHealth diagnostic safety cleanup lane.

### Scope

- `frontend/src/panels/system-health/SystemHealthPanel.jsx` now documents Doc ownership, permanent Diagnostic Mode behavior, health route safety class, and the no-fake-repair boundary.
- Doc Diagnostic Mode uses supported `EngineeringBaySidebar` persona props: `diagPermanent=true` and `diagLabel="DIAG"`.
- Optimization UI language now reflects request/review behavior, not automatic repair or cleanup.
- `prompts/doc.prompt` no longer advertises nonexistent repair action blocks and now explicitly prohibits invented repair endpoints.

### Runtime Impact

- No LaunchBox/emulator portability behavior changed.
- No plugin, Sam, or Gunner behavior changed.
- No `frontend/dist` rebuild was performed in this pass.

---

## 2026-04-30 - Gunner Engineering Bay Context Checkpoint

### Status

Completed the existing Gunner dirty lane for Engineering Bay context wiring.

### Scope

- `frontend/src/components/gunner/GunnerPanel.jsx` now carries human-indexing context for the canonical live Gunner/light-gun panel and passes a Gunner context assembler into the Engineering Bay sidebar.
- `frontend/src/components/gunner/gunnerContextAssembler.js` was added as a read-only Gunner context source for device scan state, profiles, registry, modes, advice, and panel state.
- `frontend/src/hooks/useGunnerChat.js` remains retired/deleted after targeted import checks found no live imports.
- `frontend/src/panels/lightguns/LightGunsPanel.jsx` remains retired/deleted by prior decision; the canonical live panel is `frontend/src/components/gunner/GunnerPanel.jsx`.

### Runtime Impact

- No LaunchBox/emulator portability behavior changed.
- No external Gun Build folders were touched.
- No `frontend/dist` rebuild was performed in this pass.

---

## 2026-04-30 - Gunner LightGunsPanel Metadata Retirement Checkpoint

### Status

Updated stale light-gun panel metadata so `frontend/src/panels/index.json` points to the canonical live Gunner panel instead of the retired `LightGunsPanel.jsx`.

### Scope

- `frontend/src/panels/index.json` now identifies `frontend/src/components/gunner/GunnerPanel.jsx` as the canonical live Gunner/light-gun panel.
- Legacy `frontend/src/panels/lightguns/LightGunsPanel.jsx` remains retired/deleted and should not be referenced as live.

### Runtime Impact

- Documentation/metadata only.
- No runtime routing changed.
- No frontend behavior changed.
- No `frontend/dist` rebuild was required.

---

## 2026-04-30 - ScoreKeeper Sam Human Indexing Header Checkpoint

### Status

Added human-indexing headers to critical ScoreKeeper Sam path files so future developers can trace owner, layer, route flow, safety class, related files, and lane boundaries.

### Scope

- `frontend/src/services/scorekeeperClient.js`
- `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx`
- `backend/routers/scorekeeper.py`
- `gateway/routes/launchboxScores.js`

### Runtime Impact

- Documentation/comments only.
- No runtime behavior changed.
- No frontend, backend, or gateway route behavior changed.
- No `frontend/dist` rebuild was required.
- Tests were not required because behavior did not change.
- The frontend Sam regression test remains unrun locally until Jest dependencies are restored in `node_modules`.

---

## 2026-04-30 - Human Indexing Standard Documentation Checkpoint

### Status

Added `CODEBASE_HUMAN_INDEXING_STANDARD.md` as a repo-level human-readability and AI-agent indexing standard for future Arcade Assistant code changes.

### Purpose

- Establish durable maintainability discipline for future human developers and AI coding agents.
- Require traceable ownership, route flow, safety class, panel/persona boundaries, AI call indexing, sanctioned path behavior, and write discipline.
- Keep future generated or modified code searchable without relying on chat history.

### Runtime Impact

- No runtime code changed.
- No frontend behavior changed.
- No backend behavior changed.
- No gateway behavior changed.
- No `frontend/dist` rebuild was required.

### Verification

- Documentation review only.
- Lightweight markdown and git whitespace checks are appropriate for this checkpoint.

---

## 2026-04-29 — ScoreKeeper Sam Proof-and-Finish Software Milestone

### Status

ScoreKeeper Sam completed a focused proof-and-finish software pass and is now considered software-demo-ready for the persisted tournament official flow.

This checkpoint does not claim full real-cabinet MAME scoring validation yet. The remaining Sam risk is hardware/source validation only: prove that a real MAME/Lua/hi2txt cabinet session writes `mame_live_score.json` or `.hi` output into the watched local path during gameplay.

### What is now true

- Sam is demo-ready for persisted tournament official flow.
- Typed/spoken winner declarations can be parsed into a proposed tournament result.
- Tournament result proposals are shown for confirmation before apply.
- Confirmed winner results apply through the existing local tournament report path.
- Brackets advance and persist for backend-created tournaments.
- `/assistants?agent=scorekeeper&tournaments=1` now opens Tournament view.
- Tournament creation now uses preview before apply.
- Sam remains local-first for score and tournament truth.
- Supabase remains mirror/fallback only; it does not drive the cabinet experience.
- Top-score lookup is now local-first with Supabase fallback only.
- Undo now sends explicit non-dry-run restore semantics.
- LiveScoreWidget now calls the real local `/api/scores/live` endpoint.
- Live score UI now honestly reports local score states instead of pretending fake live data exists.
- Supported live-score states include MAME live score, stale MAME score, local top score, latest submitted, and waiting for score source.
- Frontend build artifacts were rebuilt because `frontend/dist` is tracked by project policy.
- Targeted backend verification passed.

### Verification

Passed:

```powershell
python -m pytest backend/tests/test_scorekeeper_endpoints.py backend/tests/test_score_tracking.py backend/tests/test_scorekeeper_live_score.py -q
```

---

## 2026-04-28 (Dewey Local Persona Route and Lore Search Hardening PASS)

**Net Progress**: Moved Dewey auxiliary chat/search paths onto the local Dewey persona routes and removed remaining generic AI fallback behavior from Dewey clients.

### Local Dewey Routes

- Dewey lore search now uses `POST /api/local/dewey/search` as the live route.
- Dewey news chat now uses `/api/local/dewey/chat` instead of the generic gateway `/api/ai/chat` route.
- Gateway `/api/dewey/search` remains legacy compatibility only from the prior gateway checkpoint.

### AI Path Cleanup

- Dewey trivia generation now uses `SecureAIClient.call_ai(panel="dewey", ...)` so panel configuration remains authoritative.
- Duplicate Gemini helper code was removed from Dewey routes and active AI calls stay centralized through Dewey persona helpers.

### Overlay Compatibility

- Playnite Dewey overlay now sends scoped Dewey-local chat requests.
- The overlay no longer falls back to generic `/api/ai/chat`; backend errors now surface with response detail when available.

---

## 2026-04-28 (Gateway Identity Root and Legacy AI Route Quarantine PASS)

**Net Progress**: Mirrored the backend identity-root contract into the Node gateway and quarantined the legacy generic AI routes behind an explicit compatibility flag.

### Identity Root Mirroring

- Gateway identity resolution now mirrors `AA_IDENTITY_ROOT` and reads identity `.aa` state from the identity root instead of depending on `AA_DRIVE_ROOT/.aa`.
- `gateway/utils/driveDetection.js` now exposes identity-root `.aa` helpers and `gateway/utils/cabinetIdentity.js` uses them for device ID and cabinet manifest lookup.
- SPA hydration and provider adapters now use identity-root-aware cabinet identity reads.

### Legacy AI Route Quarantine

- Legacy generic `/api/ai/chat` and `/api/ai/chat/stream` now return `410 LEGACY_AI_CHAT_DISABLED` by default.
- `AA_LEGACY_AI_CHAT_ENABLED=true` remains the explicit compatibility opt-in for old generic AI callers.
- Provider adapters now carry panel/cabinet identity through AI proxy payloads and telemetry where supported.
- `docs/api/ai.md` and `tests/gateway/ai.routes.spec.js` were updated around the disabled-by-default compatibility contract.

### Gateway Readiness and Compatibility

- Gateway health now reports TTS availability through direct ElevenLabs or Supabase proxy credentials and bounds the FastAPI readiness sub-check.
- Gateway Dewey search remains mounted only as legacy compatibility; live Dewey search uses FastAPI `/api/local/dewey/search`.
- Vicky/TTS `lighting-command` gateway proxy work remains a separate upcoming lane and was not included in this checkpoint.

---

## 2026-04-28 (Core Cabinet Identity Root and Startup Hardening PASS)

**Net Progress**: Hardened the cabinet identity/bootstrap backbone so repo-owned identity state, startup scripts, cabinet registration, heartbeat, telemetry, health reporting, and `panel_config` cache invalidation use consistent canonical roots.

### Identity Root and Startup

- Added `AA_IDENTITY_ROOT` as the canonical repo-owned identity/state root while `AA_DRIVE_ROOT` remains the cabinet media/runtime drive root.
- Canonical `.aa` path helpers now resolve manifest, state, logs, backups, device ID, cabinet manifest, controls, knowledge base, and DPAPI vault paths consistently.
- Startup scripts now set `AA_REPO_ROOT`, `AA_DRIVE_ROOT`, and `AA_IDENTITY_ROOT`, bootstrap against the intended roots, read device ID from the identity root, and wait for backend/gateway readiness before opening the UI.

### Cabinet Registration, Heartbeat, and Telemetry

- Cabinet registration now ensures a canonical Supabase cabinet row, can promote safe legacy rows, and checks related cabinet tables before automatic promotion.
- Heartbeat now ensures the canonical cabinet row before writing heartbeat data, uses identity MAC data, and updates canonical cabinet timestamps/status to reduce FK drift.
- Telemetry now preserves panel attribution and uses admin writes for telemetry/outbox paths where required.

### Panel Config and Health Truth

- `PanelConfigSync` now starts/stops with FastAPI and reports degraded startup without blocking backend boot.
- Cabinet-scoped `panel_config` changes invalidate both the cabinet override cache key and the panel fleet-default cache key.
- Health reporting now reflects identity-root manifest/vault/policy truth, treats the DPAPI vault as optional for this build, and reports manifest sanctioned-path readiness.
- Gateway identity-root mirroring remains a separate upcoming lane; gateway files were not included in this checkpoint.

---

## 2026-04-28 (ScoreKeeper Sam Live Event Normalization PASS)

**Net Progress**: Completed a frontend-only live event normalization pass so Sam handles renderable score events and refresh-only score notifications without fabricating leaderboard rows.

### Event Normalization

- Added `frontend/src/services/scorekeeperEvents.js` as a pure helper for ScoreKeeper gateway WebSocket payloads.
- `score_updated.entry`, `score_updated.new`, score-like `score_updated`, and `score_record.records[0]` normalize to `kind: "score"`.
- Games-only `score_updated` normalizes to `kind: "refresh"` so it can trigger refresh behavior without rendering `Unknown / 0`.
- Gateway/control and irrelevant events normalize to `null`.
- `frontend/src/services/supabaseClient.js` now emits normalized events from the existing gateway WebSocket helper.
- `LiveScoreWidget.jsx` consumes normalized score/refresh events and keeps top-score hydration.
- `ScoreKeeperPanel.jsx` refreshes on normalized events but only prepends real score rows.

### Verification

- `npm test -- tests/frontend/scorekeeperEventNormalization.spec.js tests/frontend/scorekeeperLivePathStatic.spec.js --runInBand` was blocked because `node_modules/jest/bin/jest.js` is missing; this was not a test assertion failure.
- Direct Node ESM normalization smoke passed.
- `node --check frontend/src/services/scorekeeperEvents.js` -> passed.
- `node --check frontend/src/services/supabaseClient.js` -> passed.
- `node --check tests/frontend/scorekeeperEventNormalization.spec.js` -> passed.
- `node --check tests/frontend/scorekeeperLivePathStatic.spec.js` -> passed.
- Direct static source assertions for widget/panel/helper wiring passed.
- Backend, gateway, `frontend/dist`, tournament creation, Archive, advanced routes, Supabase migrations/schema/RLS, score submit mirror mapping, and unrelated panels/systems were not touched.

---

## 2026-04-28 (ScoreKeeper Sam Supabase Mirror Mapping PASS)

**Net Progress**: Hardened the live Sam `/api/local/scorekeeper/submit/apply` score path so Supabase mirroring uses the correct helper argument mapping while local JSONL remains the source of truth.

### Local-First Mirror Hardening

- Local append to `.aa/state/scorekeeper/scores.jsonl` still happens before Supabase mirror and gateway broadcast.
- Supabase mirror now calls `sb_insert_score` with explicit keyword arguments: `device_id`, `game_id`, `player`, `score`, `game_title`, `source`, and `metadata`.
- Fixed the previous positional risk where the metadata dict could be passed into the helper's `game_title` parameter.
- Supabase mirror failures remain non-blocking.
- Gateway broadcast failures remain non-blocking.
- Regression coverage in `backend/tests/test_scorekeeper_endpoints.py` verifies profile-aware local JSONL persistence, keyword mirror mapping, and non-blocking mirror/broadcast failure behavior.

### Verification

- `python -m pytest backend\tests\test_scorekeeper_endpoints.py::TestScoreSubmitApply::test_apply_preserves_identity_and_uses_keyword_supabase_mirror -q` -> `1 passed`.
- `python -m pytest backend\tests\test_scorekeeper_endpoints.py -q` -> `23 passed, 27 warnings`.
- Warnings are existing Pydantic/Supabase deprecation warnings.

---

## 2026-04-28 (ScoreKeeper Sam Custom Player Persistence PASS)

**Net Progress**: Repaired the live local JSON Sam tournament create path so custom bracket player names persist through backend create, reload/resume, and winner advancement.

### Local Tournament Create Path

- `ScoreKeeperPanel.jsx` now sends ordered custom player names through `applyTournamentCreate`.
- `scorekeeperClient.js` now forwards `players` through tournament preview/apply helpers instead of dropping the field.
- `backend/routers/scorekeeper.py` now accepts optional tournament players for the local JSON create path, trims blank strings, preserves bracket order, truncates extras, and fills missing slots with `Player N`.
- Regression coverage in `backend/tests/test_scorekeeper_endpoints.py` verifies Alice/Bob/Carol/Dave in the response bracket, persisted `.aa/state/scorekeeper/tournaments/{id}.json`, reload/resume, and next-round advancement after reporting a winner.
- Archive, advanced Supabase tournament routes, Supabase migrations, `frontend/dist`, and WebSocket route/behavior were not touched.

### Verification

- `python -m pytest backend\tests\test_scorekeeper_endpoints.py::TestLocalTournamentRoutes -q` -> `4 passed`.
- Focused score preview/apply smoke passed.
- `broadcast_score_failed` timeout was non-blocking test-environment behavior because the gateway WebSocket server was not running; local score preview/apply still completed and persisted.

---

## 2026-04-27 (ScoreKeeper LiveScoreWidget Hydration/Honesty PASS)

**Net Progress**: LiveScoreWidget no longer appears dead or implies running-game detection before a broadcast.

### Widget Truth

- The widget now hydrates from `getTopScore()` on mount and displays existing score data as `TOP SCORE`.
- Fresh `/scorekeeper/ws` `score_updated` broadcasts still replace the hydrated value and display as `LATEST SCORE`.
- The old "Start a MAME game" empty copy was removed because the widget does not detect running MAME sessions.
- Empty state now says `NO SCORES YET` and prompts score submission.
- WebSocket close/error now marks the realtime channel as offline while preserving the last displayed score.
- Backend routes, tournament code, LaunchBox score routes, advanced Supabase tournament routes, ScoreKeeperPanel.jsx, and persona routing were not touched.

### Verification

- `cd frontend && npm run build` -> passed.
- `npm test -- tests/frontend/scorekeeperLivePathStatic.spec.js --runInBand` remains blocked by missing `node_modules/jest/bin/jest.js`.

## 2026-04-27 (ScoreKeeper Sam Tournament Confidence Coverage PASS)

**Net Progress**: Added test-only confidence coverage around the local JSON tournament finalization fix.

### Coverage Added

- Added an 8-player local tournament test covering quarterfinal winners, semifinal winners, final winner, reload, and list status.
- The new backend test asserts `status: "completed"`, top-level `winner`, `champion`, final `current_round`, `current_match: null`, and final match winner.
- Added static frontend coverage that the live Sam panel preserves backend `completed` status and surfaces champion data from completed tournament payloads.
- No production backend code, frontend source, `frontend/dist`, advanced Supabase tournament routes, archive behavior, or LaunchBox score routes changed in this block.

### Verification

- `python -m pytest backend/tests/test_scorekeeper_endpoints.py -q` -> `21 passed`.
- `python -m pytest backend/tests/test_score_tracking.py -q` -> `5 passed`.
- Frontend Jest run is still blocked because `node_modules/jest/bin/jest.js` is missing.

## 2026-04-27 (ScoreKeeper Sam Local Tournament Finalization Truth PASS)

**Net Progress**: Completed a backend-first fix for the live local JSON tournament report/apply path so final match results persist tournament-level completion truth.

### Local Tournament Truth

- Final match reports now set top-level `status: "completed"`, `winner`, `champion`, final `current_round`, and `current_match: null`.
- Non-final reports remain active and continue populating next-round match slots without declaring a champion early.
- Tournament list/resume can distinguish completed local tournaments from active ones because the saved JSON status is updated.
- Local JSON path remains `.aa/state/scorekeeper/tournaments/{id}.json`.
- Advanced Supabase tournament routes, `/api/local/scorekeeper/tournament/generate`, `/resume/{id}`, frontend code, and `frontend/dist` were not touched.

### Verification

- `python -m pytest backend/tests/test_scorekeeper_endpoints.py -q` -> `20 passed`.
- `python -m pytest backend/tests/test_score_tracking.py -q` -> `5 passed`.
- No frontend build or `frontend/dist` rebuild was needed.

## 2026-04-27 (ScoreKeeper Backend Endpoint Test Realignment PASS)

**Net Progress**: Realigned the ScoreKeeper backend endpoint tests to the current Golden Drive/local ScoreKeeper contract without changing production backend behavior.

### Test Contract Updates

- `backend/tests/test_scorekeeper_endpoints.py` now seeds highscores through `.aa/state/scorekeeper/scores.jsonl`.
- The tests document that legacy `LaunchBox/Data/HighScores.json` parsing is not covered unless product requirements restore it.
- Autosubmit fixtures now use a realistic request app state with `manifest: { "sanctioned_paths": [".aa/state"] }`.
- No frontend code, production backend routes, advanced Supabase tournament routes, or local/Supabase tournament architecture changed.

### Verification

- `python -m pytest backend/tests/test_scorekeeper_endpoints.py -q` -> `18 passed`.
- `python -m pytest backend/tests/test_score_tracking.py -q` -> `5 passed`.
- No frontend build or `frontend/dist` rebuild was needed for this backend-test-only block.

## 2026-04-27 (LED Blinky Diagnostic Knowledge Pack PASS)

**Net Progress**: Blinky Diagnosis Mode now loads a narrow verified knowledge pack in addition to the base prompt and runtime context. This gives Blinky stronger LED specialist guidance without adding RAG, endpoints, or behavior changes.

### Knowledge Pack Change

- Added `prompts/blinky_knowledge.md`.
- `backend/services/blinky_chat_service.py` now loads `prompts/blinky.prompt` as before and optionally appends `prompts/blinky_knowledge.md` under `--- BLINKY DIAGNOSTIC KNOWLEDGE PACK ---`.
- If `prompts/blinky_knowledge.md` is missing, Blinky chat still works with the base prompt.
- Knowledge pack covers:
  - purpose/runtime-state precedence
  - custom LED engine vs commercial LEDBlinky architecture
  - safe EngineeringBaySidebar action contract
  - ephemeral vs persistent actions
  - split-brain/ownership reasoning
  - repo-verified LED-Wiz and LEDBlinky.exe facts
  - known unknowns and do-not-guess rules
  - Chuck/Wizard handoff rules
  - camera-demo response behavior

### Runtime Chat Smoke

- Runtime chat smoke passed through `http://127.0.0.1:8787/api/local/blinky/chat`.
- Runtime chat required `x-panel: blinky` and `x-scope: state` headers.
- Response correctly stated that `16` LED devices are detected and the disconnect is the control session.
- Action block remained valid:
  - `endpoint: /api/local/led/refresh`
  - `payload: {}`

### Verification

- `python -m py_compile backend/services/blinky_chat_service.py backend/tests/test_blinky_chat_service.py` -> PASS
- `python -m pytest backend/tests/test_blinky_chat_service.py -q` -> PASS, `4 passed`

### Scope Not Changed

- No RAG index was added.
- No new endpoints.
- No LED behavior changes.
- No LoRa changes.
- No plugin lifecycle changes.
- No GUI changes.
- No advanced tabs enabled.
- No `frontend/dist` rebuild.

### Deferred Risks

- Real physical LED board validation is still needed.
- Ownership is visible but not enforced.
- Panel traffic still bypasses the arbiter.
- Legacy `/api/game/start` may still return `422`.
- Deeper electrical/power/current facts still need a verified hardware facts file.
- Full RAG/indexed Blinky knowledge remains a future phase.

---

## 2026-04-27 (LED Blinky Diagnosis Context / Action Schema Fix PASS)

**Net Progress**: Blinky Diagnosis Mode now distinguishes gateway/WebSocket control disconnects from physical LED hardware detection, and Blinky action blocks now use the executable EngineeringBaySidebar endpoint schema.

### Diagnosis Context / Prompt Change

- Fixed misleading Blinky Diagnosis Mode wording that confused gateway/WebSocket disconnect with physical hardware disconnect.
- Split diagnosis context into explicit fields:
  - `gatewayConnectionStatus`
  - `websocketStatus`
  - `hardwareStatus`
  - `connectedDeviceCount`
  - `engineMode`
  - commercial Blinky summary
  - ownership summary
- Updated Blinky greeting/context wording so it can say the gateway/WebSocket is disconnected while hardware enumeration detects devices.
- Updated `prompts/blinky.prompt` to prohibit saying "all hardware disconnected" when devices are detected.
- Replaced obsolete `led_config_fix` action schema with EngineeringBaySidebar-compatible action blocks using `description`, `endpoint`, and `payload`.
- Fixed Blinky chat response extraction so multi-part AI responses do not truncate executable action blocks.

### Verification

- Runtime chat verification through `http://127.0.0.1:8787/api/local/blinky/chat` returned HTTP `200`.
- Verified response correctly stated LED hardware is connected with `16` devices detected and identified the issue as gateway/WebSocket control connection.
- Verified response did not say all LED hardware is disconnected.
- Verified action block was valid JSON and executable:
  - `endpoint: /api/local/led/refresh`
  - `payload: {}`
- Runtime UI at `http://127.0.0.1:8787/assistants?agent=led` loaded.
- Hardware Validation remained visible.
- LED Ownership Status remained visible.
- Advanced tabs remained hidden.
- `frontend/dist` was rebuilt successfully with Vite.
- Backend verification passed:
  - `python -m py_compile backend/services/blinky_chat_service.py backend/tests/test_blinky_chat_service.py` -> PASS
  - `python -m pytest backend/tests/test_blinky_chat_service.py -q` -> PASS, `1 passed`

### Scope Not Changed

- No LED hardware/backend route behavior changes.
- No new endpoints.
- No LoRa changes.
- No plugin lifecycle changes.
- No GUI layout changes.
- No `ButtonVisualizer` changes.

### Deferred Risks

- Real physical LED board validation is still needed.
- Ownership is visible but not enforced.
- Panel traffic still bypasses the arbiter.
- Legacy `/api/game/start` may still return `422`.

---

## 2026-04-27 (LED Blinky 4-Player Visualizer GUI Fix PASS)

**Net Progress**: LED Blinky 4-player visualizer clipping is fixed with a scoped CSS-only layout change. The lower P1/P2 controls no longer get cut off while Hardware Validation remains visible.

### Visual CSS Change

- Visual-only CSS slice.
- Changed source file:
  - `frontend/src/components/led-blinky/LEDBlinkyPanel.css`
- `frontend/dist` was rebuilt successfully with Vite.
- Added scoped CSS:
  - `.button-visualizer { flex-shrink: 0; }`
  - `.led-panel__tab-content--hardware-validation { min-height: 0; }`
- Purpose: prevent the 4-player `ButtonVisualizer` from being flex-squeezed and clipping the lower P1/P2 controls while letting Hardware Validation shrink/scroll.

### Verification

- Runtime verified at `http://127.0.0.1:8787/assistants?agent=led`.
- 4-player visualizer shows full P1/P2 controls without bottom clipping.
- 2-player visualizer still fits normally.
- Hardware Validation remains visible.
- LED Ownership Status card remains visible.
- Advanced tabs remain hidden.
- Top controls remain visible.
- Dist CSS contains the new flex-shrink and hardware-validation min-height rules.
- Advanced hidden CSS rule remains present.
- Build passed: `cd frontend` then `npx vite build`; only the existing `newsClient.js` mixed static/dynamic import warning was reported.

### Scope Not Changed

- No backend changes.
- No gateway changes.
- No LED route changes.
- No plugin lifecycle changes.
- No LoRa changes.
- No ScoreKeeper changes.
- No advanced-tab enablement.
- No `ButtonVisualizer` geometry or hit-target changes.
- No additional GUI polish was performed.

---

## 2026-04-27 (Plugin Exit to Commercial Blinky Stop PASS)

**Net Progress**: Plugin-exit `/api/game/stop` now queues a best-effort commercial LEDBlinky game stop before legacy cleanup, without blocking the request path.

### Backend Change

- Backend-only slice.
- Changed files:
  - `backend/routers/game_lifecycle.py`
  - `backend/tests/test_game_lifecycle_stop_safety.py`
- `/api/game/stop` still returns quickly with queued cleanup.
- Queued cleanup now performs best-effort commercial LEDBlinky stop first.
- Cleanup checks the existing `BlinkyProcessManager` singleton with `has_game_lighting_state()`.
- If commercial game lighting/current/pending state exists, cleanup calls `BlinkyProcessManager.game_stop()`.
- `BlinkyProcessManager.game_stop()` sends commercial LEDBlinky command `4` and clears state.
- If no commercial Blinky state exists, cleanup no-ops.
- Exceptions are logged as non-fatal.
- Legacy cleanup remains bounded and non-fatal after commercial stop.

### Verification

- `python -m py_compile backend/routers/game_lifecycle.py backend/tests/test_game_lifecycle_stop_safety.py backend/tests/test_blinky_game_stop_lifecycle.py` -> PASS
- `python -m pytest backend/tests/test_game_lifecycle_stop_safety.py backend/tests/test_blinky_game_stop_lifecycle.py backend/tests/test_plugin_lifecycle_proof.py -q` -> PASS, `18 passed`

### Runtime Smoke

- `GET http://127.0.0.1:8000/health` -> `200`
- `GET http://127.0.0.1:8000/api/game/lifecycle-proof/status` -> `200`
- `GET http://127.0.0.1:8000/api/launchbox/plugin-status` -> `200`, `available:true`
- `POST http://127.0.0.1:8000/api/game/stop` -> `200` in `9ms`
- `GET /health` after stop -> `200`
- `GET /api/game/lifecycle-proof/status` after stop -> `200`
- Real plugin launch/exit manual proof was not run in this slice to avoid launching a cabinet game or sending unnecessary live vendor stop beyond safe `/api/game/stop` smoke.

### Scope Not Changed

- No LoRa frontend changes.
- No frontend `finally` hook.
- No plugin source changes in this slice.
- No GUI changes.
- No priority arbiter behavior changes.
- No `frontend/dist` rebuild was needed.

### Deferred Risks

- Legacy `/api/game/start` may still return `422`.
- Real plugin launch/exit with commercial stop still needs manual cabinet proof.
- Hybrid custom/commercial ownership remains unresolved beyond visibility.
- AI action-card schema remains incomplete.
- LED panel traffic bypasses the priority arbiter.
- Physical LED board behavior is not yet validated.
- 4-player visualizer clipping is deferred to a GUI pass.

---

## 2026-04-27 (Legacy /api/game/stop Bounded Safety Fix PASS)

**Net Progress**: Legacy `/api/game/stop` is now bounded and event-loop safe. The route returns quickly with queued cleanup instead of running legacy LED cleanup inline on the FastAPI request path.

### Backend Safety Change

- Backend-only safety slice.
- Changed files:
  - `backend/routers/game_lifecycle.py`
  - `backend/tests/test_game_lifecycle_stop_safety.py`
- `POST /api/game/stop` now returns immediately with queued cleanup.
- Legacy cleanup still exists, but runs as bounded best-effort background work.
- Native HID idle reset now runs through `asyncio.to_thread(...)` with timeout handling.
- Failures and timeouts are logged as non-fatal.

### Runtime Smoke

- `GET http://127.0.0.1:8000/health` -> `200`
- `GET http://127.0.0.1:8000/api/game/lifecycle-proof/status` -> `200`
- `POST http://127.0.0.1:8000/api/game/stop` -> `200` in about 15ms
- Stop response returned `success: true`, `event: game_stop`, `ledblinky_status: queued`, and `score_tracking: queued`.
- `/health` still returned `200` after stop.
- `/api/game/lifecycle-proof/status` still returned `200` after stop.

### Verification

- `python -m py_compile backend/routers/game_lifecycle.py backend/tests/test_game_lifecycle_stop_safety.py` -> PASS
- `python -m pytest backend/tests/test_game_lifecycle_stop_safety.py backend/tests/test_plugin_lifecycle_proof.py -q` -> PASS, `9 passed`

### Scope Not Changed

- No commercial LEDBlinky command `4` wiring.
- No `BlinkyProcessManager.game_stop()`.
- No LoRa frontend changes.
- No frontend `finally` hook.
- No plugin source changes in this slice.
- No GUI changes.
- No ownership enforcement changes.

### Deferred Risks

- Plugin exit hook is not yet wired to commercial LEDBlinky command `4`.
- Legacy `/api/game/start` may still return `422`.
- Hybrid custom/commercial ownership remains unresolved beyond visibility.
- AI action-card schema remains incomplete.
- LED panel traffic bypasses the priority arbiter.
- Physical LED board behavior is not yet validated.
- 4-player visualizer clipping is deferred to a GUI pass.

---

## 2026-04-27 (LED Blinky PID gameStop Lifecycle PASS)

**Net Progress**: PID-tracked game exits now stop commercial LEDBlinky game lighting through the backend lifecycle path without frontend hooks.

### Backend Change

- Backend-only slice; no `frontend/dist` rebuild was needed.
- Changed files:
  - `backend/services/blinky_service.py`
  - `backend/services/game_lifecycle.py`
  - `backend/tests/test_blinky_game_stop_lifecycle.py`
- `BlinkyProcessManager` now tracks commercial game-lighting state separately from `_is_running`.
- Successful `game_launch()` marks game lighting active.
- `game_stop()` sends LEDBlinky command `4` when game lighting/current game/pending game state exists.
- `game_stop()` clears current game, pending game, and game-lighting state after successful stop or graceful no-op.
- Repeated `game_stop()` calls are idempotent and do not repeatedly call the vendor command.
- `GameLifecycleService._on_game_exit()` now checks `blinky.has_game_lighting_state()` instead of `_is_running`.
- PID-tracked game exit can now stop LEDBlinky game lighting even when frontend mode was never marked running.
- Existing `LEDPriority.GAME` release path was preserved.

### Verification

- `python -m py_compile backend/services/blinky_service.py backend/services/game_lifecycle.py backend/tests/test_blinky_game_stop_lifecycle.py` -> PASS
- `python -m pytest backend/tests/test_blinky_game_stop_lifecycle.py -q` -> PASS, `4 passed`
- Runtime vendor `POST /api/local/blinky/game-stop` smoke was not run to avoid sending a real LEDBlinky reset command unnecessarily.

### Scope Not Changed

- No LoRa frontend changes.
- No plugin-bridge lifecycle changes.
- No frontend `finally` hook.
- No GUI changes.
- No priority arbiter behavior changes beyond preserving the existing release behavior.

### Deferred Risks

- Plugin-bridge launches still lack verified game-exit coverage.
- Hybrid custom/commercial ownership remains unresolved beyond visibility.
- AI action-card schema remains incomplete.
- LED panel traffic bypasses the priority arbiter.
- Physical LED board behavior is not yet validated.
- 4-player visualizer clipping is deferred to a GUI pass.

---

## 2026-04-27 (LED Blinky Ownership Status PASS)

**Net Progress**: LED Blinky now has a verified read-only ownership/status surface. This makes the hybrid custom/commercial LED split visible without changing LED behavior or enforcing ownership.

### Verified Runtime State

- Added read-only `GET /api/local/led/ownership-status`.
- Endpoint reports best-effort ownership facts for:
  - `custom_engine`
  - `commercial_blinky`
  - `vendor_tool`
  - `arbiter`
  - `conflict_risk`
  - `warnings`
- Endpoint does not start/stop `LEDBlinky.exe`, run LED effects, launch vendor tools, write config files, or enforce ownership.
- LED Ownership Status appears inside the Hardware Validation area.
- Runtime was verified through `http://127.0.0.1:8787/assistants?agent=led`.
- `frontend/dist` was rebuilt successfully with Vite, and the served UI was verified.
- Hardware Validation remains visible.
- Advanced tabs remain hidden.

### Gateway Smoke

- `GET /api/local/led/ownership-status` -> `200`
- `GET /api/local/blinky/status` -> `200`
- `GET /api/local/blinky/manager-status` -> `200`
- `GET /api/local/led/status` -> `200`
- `GET /api/local/led/devices` -> `200`
- `GET /api/local/led/engine-health` -> `200`

### Observed Ownership Summary

- Custom engine available/running, mode `hardware`.
- Commercial LEDBlinky available, not running.
- Vendor tool not recently launched.
- Arbiter available, no owner, empty stack.
- Conflict risk `low`.

### Scope Not Changed

- No ownership enforcement was added.
- No LoRa, `gameStop`, priority arbiter behavior, profile/pattern persistence, or GUI polish changes were made.

### Deferred Risks

- Hybrid custom/commercial LED ownership remains unresolved beyond visibility.
- `gameStop` remains uncalled by LoRa.
- AI action-card schema remains incomplete.
- LED panel traffic bypasses the priority arbiter.
- Physical LED board behavior is not yet validated.
- 4-player visualizer clipping is deferred to a GUI pass.

---

## 2026-04-27 (LED Blinky Route/Visibility PASS)

**Net Progress**: LED Blinky route/visibility slice is verified through the served gateway runtime. The active panel remains `LEDBlinkyPanelNew.jsx` through `LEDBlinkyPanelWrapper.jsx`.

### Verified Runtime State

- `frontend/dist` was rebuilt successfully with Vite.
- Runtime was verified through `http://127.0.0.1:8787/assistants?agent=led`.
- Hardware Validation is visible in the served UI.
- Advanced tabs remain hidden: Game Profiles, Realtime, LED Layout, Calibration, and the Design tab body.
- Existing top controls still render: layout selector, Calibrate, Design, effect selector, Run Effect, All Channels, brightness, Button Visualizer, and chat toggle.

### Route Verification

- Native commercial Blinky calls now use `/api/local/blinky/*`.
- Gateway smoke passed:
  - `GET /api/local/blinky/status` -> `200`
  - `GET /api/local/blinky/manager-status` -> `200`
  - `POST /api/local/blinky/tools/input-map` -> `200`, opens `GenLEDBlinkyInputMap.exe`
  - old `POST /api/local/led/blinky/tools/input-map` -> `404 route_moved`, intentionally blocked
- Custom LED engine read routes still pass:
  - `GET /api/local/led/status`
  - `GET /api/local/led/devices`
  - `GET /api/local/led/engine-health`

### Scope Not Changed

- No LoRa, Chuck, ScoreKeeper, profile/pattern persistence, gateway route philosophy, or priority arbiter behavior changed.

### Deferred Risks

- Hybrid custom/commercial LED ownership remains unresolved.
- `gameStop` remains uncalled by LoRa.
- AI action-card schema remains incomplete.
- LED panel traffic bypasses the priority arbiter.
- Physical LED board behavior is not yet validated.

---

## 2026-04-27 (Controller Chuck Physical Proof Deferred / LED Blinky Transition Checkpoint)

**Net Progress**: Controller Chuck has reached the limit of useful office validation. Software infrastructure is advanced enough to pause, but physical cabinet input proof is deferred until Greg can validate against the real basement/cabinet controls.

### Chuck Software Status

- PactoTech/PactoTex detection and authority classification are green through `http://127.0.0.1:8787`.
- Current proven detection identity:
  - board: PactoTech 2000T
  - authority: `cabinet_authoritative`
  - confidence: `0.98`
  - interfaces: `IG_00`, `IG_01`
  - registry: `pactotech_2000t`
  - detection source: `windows_pnp_xinput_topology`
  - Windows descriptor: `Xbox 360 Controller for Windows / 045E:028E`
- Encoder-board registry foundation exists for PactoTech/PactoTex 2000T/4000T, Brook, Ultimarc I-PAC, Zero Delay, Xin-Mo/generic HID, and unknown fallback families.
- Detection remains separate from authority across cabinet-authoritative, arcade-stick-authoritative, handheld/gamepad, light gun, unknown HID, and declaration-required classes.
- Input Learn source guard is implemented so wrong-source input should not silently stage as cabinet truth.
- Read-only Chuck diagnostics exist at `/api/local/controller/input/diagnostics`.
- Diagnostics now include pygame joystick visibility/details and Windows-native XInput visibility: connected indexes, packet numbers, button bitmasks, triggers, and thumb values.

### Deferred Physical Proof

- Office validation reached its useful limit without access to the real cabinet controls.
- In office testing, pygame and XInput both detected controller interfaces/indexes, but no physical state changes were observed.
- This does not prove the cabinet controls fail because Greg is not currently in front of the real arcade cabinet controls.
- Physical Pacto button/joystick proof is **DEFERRED**, not passed, until basement/cabinet hardware validation.
- Production readiness is not claimed.
- `config/mappings/controls.json` was not written.
- `APPLY` was not clicked.

### Controller Chuck Basement Validation Gate

- Open `http://127.0.0.1:8787`.
- Open Controller Chuck.
- Click `SCAN`.
- Confirm PactoTech/PactoTex board identity and `cabinet_authoritative` status.
- Open Input Diagnostics.
- Arm visual P1 Button 1.
- Press real cabinet P1 Button 1.
- Confirm `latest_input` appears.
- Confirm `source_matches_cabinet` is `true`.
- Repeat with P1 joystick Up.
- Optional: test wrong-source controller input and confirm it is warned/blocked from silently becoming cabinet truth.
- Do not click `APPLY` unless intentionally writing `config/mappings/controls.json`.

### LED Blinky Transition

- LED Blinky may begin as the next software workstream.
- LED Blinky next scope is lighting hardware, lit-button behavior, LED profiles, LED tests, channel mapping, and visual feedback.
- Do not conflate LED Blinky with Chuck's physical control truth.
- Controller Chuck remains subject to the basement hardware validation gate before any production-ready claim.

---

## 2026-04-26 (Controller Chuck Registry Foundation Closeout Checkpoint)

**Net Progress**: Controller Chuck now has the V1.5 encoder-board registry foundation while preserving the V1 PactoTech/PactoTex cabinet proof. Chuck is no longer structurally Pacto-only, but PactoTech remains the only proven V1 cabinet encoder family.

### Runtime Proof

- PactoTech 2000T still detects through `http://127.0.0.1:8787`.
- Selected registry identity: `pactotech_2000t`.
- Selected authority: `cabinet_authoritative`.
- Selected confidence: `0.98`.
- XInput topology evidence remains `IG_00`, `IG_01`.
- Windows descriptor remains subordinate detail: `Xbox 360 Controller for Windows`.
- Input Learn expected source returns `pactotech_2000t` / `cabinet_authoritative`.

### Registry Foundation

- Added encoder-board registry foundation for:
  - PactoTech/PactoTex 2000T
  - PactoTech/PactoTex 4000T
  - Brook generic fighting/encoder board
  - Brook Universal Fighting Board using codebase hint only
  - Ultimarc I-PAC 2
  - Ultimarc I-PAC 4
  - Zero Delay generic USB encoder
  - Xin-Mo/generic HID encoder
  - unknown arcade encoder fallback
- Detection is not authority: detected device candidates are now separated from selected authority.
- `board_candidates[]` now exists to preserve candidate identity, evidence, confidence, and authority status.
- Brook is first-class V1.5 `fight_stick_encoder` / arcade-stick family, not cabinet-authoritative by default.
- Unknown and generic boards require operator declaration and are never authoritative automatically.

### Validation

- Encoder detector tests passed.
- Input detector raw/source guard tests passed.
- Encoder board registry tests passed.
- Frontend build passed.

### Remaining Chuck Closeout

- Manual real-button proof remains the final Chuck closeout step if Greg has not completed it yet: press a real Pacto-connected cabinet button and confirm Chuck reports captured input from the cabinet encoder.

---

## 2026-04-26 (Controller Chuck V1/V1.5 Encoder Boundary Checkpoint)

**Net Progress**: Controller Chuck's V1 hardware boundary is now documented. V1 proves the PactoTech/PactoTex cabinet encoder family only; V1.5 must introduce a registry/adapter model before Arcade Assistant claims broad encoder-board support.

### Checkpoint Facts

- V1 supported cabinet encoder family:
  - PactoTech/PactoTex 2000T
  - PactoTech/PactoTex 4000T
- Current office proof:
  - PactoTech 2000T detected through `http://127.0.0.1:8787`
  - Windows descriptor evidence: `045E:028E`
  - XInput topology evidence: `IG_00`, `IG_01`
  - logical board identity: PactoTech 2000T cabinet encoder
- Input Learn now includes expected source evidence and source-guard status so another connected controller cannot silently become cabinet mapping truth.
- Manual proof remains open: Greg must press a real Pacto-connected cabinet button and confirm Chuck reports captured input from the cabinet encoder.

### V1 Does Not Claim

- Brook fighting/encoder board support
- Ultimarc I-PAC family support
- Zero Delay/generic USB encoder support
- Xin-Mo/generic HID encoder support
- unknown HID fallback authority
- mixed-device authority across cabinet, arcade stick, handheld/gamepad, light gun, and unknown HID sources

### V1.5 Boundary

- V1.5 must add an encoder-board registry/adapter model.
- Detection must stay separate from authority.
- Cabinet-authoritative is different from arcade-stick-authoritative.
- Brook must be first-class as a `fight_stick_encoder` / arcade-control family.
- Brook must not be auto-promoted to full cabinet authority without topology evidence or explicit operator declaration.
- `config/mappings/controls.json` is currently single-primary-board oriented and must remain backward compatible when V1.5 expands the model.

---

## 2026-04-25 (Codex Session - Golden Drive Pre-Duplication Handoff)

**Net Progress**: Captured the full pre-duplication workstream for tomorrow's pickup. The drive is closer to proof-ready, but duplication should still wait for startup health, Block 3C round-trip evidence, and the remaining office hardware/manual proof checks.

### Completed Today

- **Fleet Manager AI Config Block 3C unblock**: `PanelConfigSync` now starts/stops in FastAPI startup/shutdown and invalidates both cabinet-specific and fleet-default cache keys for cabinet override changes. This removes the cabinet-side listener/cache blocker, but does not complete Block 3C proof.
- **Diagnostic Mode action safety**: `EngineeringBaySidebar.jsx` now validates AI-proposed `action.endpoint` before execution. Absolute URLs, protocol-relative URLs, non-`/api/local/` paths, traversal, query/fragment forms, and unknown local routes are blocked with a visible `Blocked:` message.
- **LED Blinky office validation surface**: The visible LED Blinky UI exposes office hardware validation without enabling all advanced tabs. It surfaces status/devices/engine health and a short diagnostic channel test path for Greg's office LED board.
- **Pixelcade / LoRa scope decision**: V1 uses Pixelcade externally through LaunchBox/BigBox. `AA_MARQUEE_ENABLED=0` stays disabled. LoRa-to-Pixelcade direct integration is deferred and is not a golden-drive duplication blocker.
- **Controller Wizard truth/reporting**: Configure-all results now distinguish Wizard snapshots from live emulator config writes. Snapshot-only output no longer counts as fully configured live emulator state.
- **Controller Wizard source clarity**: Configure-all is explicitly sourced from Cabinet/Chuck `config/mappings/controls.json`. Manual gamepad setup saves `gamepad_preferences.json` separately and is not yet wired into configure-all generation.
- **Controller Wizard customer scope cleanup**: TeknoParrot remains hidden from customer-facing Wizard UI. Chuck-owned arcade/cabinet targets are excluded from Wizard failure scoring and prominent Wizard action banners.
- **Controller Wizard ownership correction**: Wizard owns handheld/gamepad targets; Chuck owns arcade/cabinet controls. Wizard-owned set is now RetroArch, Dolphin, PCSX2, Cemu, RPCS3, and Dreamcast/ReDream. Chuck-owned arcade set remains MAME, MAME Gamepad, Model 2, Supermodel, Demul, Flycast arcade/Naomi, and Hypseus.
- **Custom gamepad profile Stage 1**: Added preview-only Wizard target reporting for selected/in-memory gamepad profiles. RetroArch preview remains real; Dolphin/Cemu/RPCS3/Dreamcast-ReDream report deterministic candidates with renderer/apply pending; PCSX2 remains deferred until a portable in-drive config target is confirmed.
- **Controller Wizard cabinet context**: Added read-only `GET /api/local/console_wizard/cabinet-context` and wired Wizard Engineering Bay context to backend truth for ownership, mapping source, gamepad preferences, Chuck sync, target state, live-write status, blocked/deferred reasons, and next-action hints.
- **ReDream office proof recorded**: Controller Wizard office proof: RetroArch, Dolphin/GameCube, Cemu/Wii U, and ReDream/Dreamcast worked with 8BitDo controller. RPCS3/PS3 remains unverified due to LaunchBox LoRa launch-chain issue.

### Validation Performed

- Backend `py_compile` was run on touched Controller Wizard Python modules after the ReDream/context work and passed.
- Frontend `npm run build` passed after the frontend Wizard/Diagnostic/LED work. `frontend/dist` was regenerated.
- Read-only sanity checks confirmed `redream` is in Wizard-owned targets and `flycast` remains Chuck-owned.

### Tomorrow Pickup

- Start with `start-aa.bat` health. Greg reported startup difficulty during the pre-duplication pass, so boot health should be proven before any deeper product proof.
- Run Fleet Manager AI Config Block 3C proof: Fleet Console edit -> `panel_config` update -> `panel_config_history` row -> cabinet cache invalidation log -> Doc uses changed provider/model -> Dewey/non-Doc does not inherit it.
- Recheck Controller Wizard visible result after configure-all: Wizard-owned targets only, snapshots vs live writes separated, ReDream present as Dreamcast/ReDream, TeknoParrot hidden, Chuck-owned targets not counted as Wizard failures.
- Run office hardware checks: Chuck encoder board, Wizard 8BitDo behavior, LED Blinky board status/test, Diagnostic Mode safety/context.
- Do not reopen Pixelcade/LoRa direct integration, TeknoParrot shipping UI, persona migration, broad emulator research, visual redesign, or unrelated cleanup before the duplication decision.

---

## 2026-04-25 (Codex Session - Controller Wizard ReDream Ownership Checkpoint)

**Net Progress**: Controller Wizard V1 ownership/proof classification now includes ReDream/Dreamcast as a Wizard-owned handheld/gamepad target.

- Controller Wizard office proof: RetroArch, Dolphin/GameCube, Cemu/Wii U, and ReDream/Dreamcast worked with 8BitDo controller. RPCS3/PS3 remains unverified due to LaunchBox LoRa launch-chain issue.
- ReDream/Dreamcast belongs in Controller Wizard's handheld/gamepad lane for V1.
- Flycast remains Chuck-primary for V1 arcade/Naomi use unless separately scoped for handheld Dreamcast support.
- TeknoParrot remains hidden from the customer-facing Controller Wizard UI.

---

## 2026-04-25 (Codex Session - V1 Pixelcade / LaunchBox LoRa Scope Decision)

**Net Progress**: Recorded the V1 marquee scope decision. V1 basement duplication uses Pixelcade as the external marquee path through LaunchBox/BigBox. Arcade Assistant internal marquee auto-launch remains disabled/deferred. LoRa-to-Pixelcade direct integration is deferred and is not a duplication blocker.

- `AA_MARQUEE_ENABLED=0` remains unchanged.
- No Pixelcade adapter was implemented.
- No LaunchBox LoRa launch behavior was changed.
- LoRa launch reliability remains higher priority than marquee flexibility for this duplication pass.

---

## 2026-04-25 (Codex Session - Fleet Manager AI Config Block 3C Sync Unblock)

**Net Progress**: Block 3C cabinet-side `PanelConfigSync` startup/shutdown wiring added; cache invalidation now clears cabinet override and fleet-default keys for `panel_config` changes.

- `backend/app.py` now starts `PanelConfigSync(SecureAIClient())` during FastAPI lifespan startup and stores it on `app.state.panel_config_sync`.
- Shutdown now stops `app.state.panel_config_sync` without masking the rest of backend shutdown.
- `backend/services/panel_config_sync.py` now invalidates the exact changed key and, for cabinet-scoped rows, also invalidates the panel fleet-default cache key.
- This removes the cabinet-side blocker for Block 3C proof; the real Fleet Console edit -> Supabase update -> history row -> cabinet invalidation -> panel AI call proof is still required.

---

## 2026-04-24 (External Repo Checkpoint - Fleet Manager Phase A.3)

**Net Progress**: Recorded tonight's Fleet Manager / Fleet Console work as an external-repo checkpoint. This work was completed in the separate Fleet Manager repo, not in the Arcade Assistant cabinet repo.

### External Repo

- Repo: `ggarcadeV4/Arcade-Network-Fleet-Manager`
- Local path used tonight: `C:\Users\Dad's PC\Desktop\Arcade Network 12-03-2025`

### Completed Fleet Manager Commits

- `734d0c2 Add read-only AI config page`
  - Added `panel_config` read plumbing and the read-only AI Config page.
  - Added config history visibility and filters.
- `b5d2d1d Fix Gemini usage stats shape`
  - Fixed the baseline Fleet Manager build mismatch by adding the Gemini usage stats shape.
- `9751ecb Add AI config write contract`
  - Added the backend write contract for AI Config.
  - Added frontend helpers for updating fleet defaults, creating cabinet overrides, and updating cabinet overrides.
  - Delete behavior was intentionally deferred.
- `cec6645 Wire AI config create and edit UI`
  - Wired the create/edit modal into the AI Config page.
  - Supports editing fleet defaults.
  - Supports creating cabinet overrides.
  - Supports editing cabinet overrides.
  - No delete behavior.
  - `ConfirmDialog` was not included.
  - `npm run build` passed.

### Current Fleet Manager Status

- Phase A.3 Block 1: committed.
- Phase A.3 Block 2: committed.
- Baseline Gemini stats fix: committed.
- Phase A.3 Block 3A: committed.
- Phase A.3 Block 3B: committed.
- Phase A.3 Block 3C round-trip verification remains next.

### Next Planned Fleet Manager Task

Phase A.3 Block 3C - round-trip proof:

- Use Doc as canary if possible.
- Change one config safely.
- Confirm `panel_config` updates.
- Confirm `panel_config_history` records the change.
- Restore the original value.
- Confirm only Doc changed.
- Then return to Phase B persona siloing.

Do not claim Phase A.3 is fully complete until Block 3C verification is done.

---

## 2026-04-24 (Codex Session - Vicky Voice Finish Pass)

**Net Progress**: Completed and verified a narrow Vicky Voice product-completion pass. This pass corrected verified route, data-source, WebSocket, and guest-session honesty issues only; it did not redesign Vicky or change backend behavior.

### What Changed

- Made `POST /api/voice/lighting-command` reachable through the gateway while leaving existing `/api/voice/tts` and `/api/voice/voices` behavior unchanged.
- Moved Vicky's LoRa transcript forwarding from stale `/api/launchbox/chat` to `/api/local/lora/chat` using the active `messages[]` contract.
- Gated the unsupported `/api/doc/ws/events` listener off by default while preserving the code.
- Moved Vicky's visible tendencies card to live `/api/local/scorekeeper/tendencies/*` data instead of static bundled profile JSON.
- Prevented guest profile snapshots from auto-starting a ScoreKeeper session through the profile welcome effect.

### Verified Facts

- Explicit `Start Session` remains available as a temporary guest session path.
- Normal saved-profile session behavior remains unchanged.
- Dewey transcript forwarding remained on `/api/local/dewey/chat`.
- TTS routes remained unchanged.
- Vicky Voice finish verification: PASS for voice lighting route, LoRa transcript forwarding, Doc event WS gate, live tendencies source, and guest session honesty.

---

## 2026-04-24 (Codex Session - Doc/System Health Finish Pass)

**Net Progress**: Completed and verified a narrow Doc/System Health product-completion pass. This pass corrected visible prompt/UI honesty issues only; it did not add backend repair or optimizer behavior.

### What Changed

- Removed the active Doc prompt behavior that could emit `/api/doc/repair` action blocks.
- Updated the Optimize UI so it records an optimization review/request instead of promising automatic cleanup, telemetry recalibration, USB sanity checks, or hardware changes.
- Presented Doc diagnosis behavior honestly as permanent diagnostic mode in the System Health panel.

### Verified Facts

- Backend optimize behavior remains queue/log-only.
- Doc chat endpoint was not changed.
- Other Engineering Bay panels remain unaffected by the Doc-only permanent diagnosis setting.
- Repair action removal verification: PASS.
- Optimize copy honesty verification: PASS.
- Diagnosis mode honesty verification: PASS.

---

## 2026-04-24 (Codex Session - Wizard Compat Cleanup)

**Net Progress**: Completed and verified a narrow Console Wizard compatibility cleanup. The active Console Wizard flow was traced as matched through `/api/local/console_wizard/*`; no backend changes were required.

### What Changed

- Fixed the `/api/console_wizard` compatibility proxy strip so it forwards correctly to `/api/local/console_wizard/*`.
- Corrected the stale Console Wizard comment that said `/status/chuck` was not implemented.

### Verified Facts

- Active Console Wizard frontend routes remain on `/api/local/console_wizard/*`.
- Chuck status dependency `/status/chuck` is implemented and used by the active panel.
- Backend routes did not need changes for this cleanup.
- Wizard compat cleanup verification: PASS.

---

## 2026-04-24 (Codex Session - Blinky V1 Calibration Authority + Surface Lock)

**Net Progress**: Completed and verified a narrow Blinky V1 product-completion pass. LEDBlinky.exe is treated as the V1 production lighting/config authority, while Arcade Assistant remains the control, voice, event, and chat layer.

### What Changed

- The visible Blinky `Calibrate` action now launches native `GenLEDBlinkyInputMap.exe` through `POST /api/local/led/blinky/tools/input-map`.
- The AA calibration wizard and XML translator remain preserved, but are deferred/helper-only and are not the visible production calibration path.
- Advanced Blinky tabs remain disabled/hidden by default.
- Hidden profile, channel, and game-binding auto-load effects are guarded so they do not run from the hidden V1 surface by default.

### Visible V1 Surface Preserved

- `Run Effect`
- `All Channels`
- `Brightness`
- `ButtonVisualizer`
- native `Calibrate` launch
- Blinky chat
- LaunchBox hover/launch lighting

### Verification

- Calibration authority verification: PASS
- V1 surface-lock verification: PASS
- Frontend build passed after the surface-lock changes.

### Not Touched

- Backend routes were not changed in this checkpoint.
- Advanced tab code was not deleted.
- The AA wizard/translator code was not deleted.
- This was not a Blinky UI redesign.

---

## 2026-04-24 (Codex Session - Chuck Finish Pass Cabinet Override Route)

**Net Progress**: Completed a narrow Controller Chuck finish pass for the one verified live broken Cabinet Control Status override action. This was product-completion work only, not a refactor.

### What Changed

- Fixed Cabinet Control Status override save from `/api/local/wizard/save` to `/api/wizard/save`.
- Verified backend `/api/wizard/save` registration through `wizard_router.py` and `backend/app.py`.
- Confirmed Chuck hardware WebSocket, `/api/local/controller/*`, and `/api/local/chuck/chat` are live, gateway-mediated paths.

### Verification

- Route fix: PASS
- Backend route registration: PASS
- Frontend build passed after the route change.

### Not Touched

- Dormant Controller AI/event routes remain untouched because they are not live blockers.
- Backend, gateway, and unrelated Chuck/Wizard logic were not changed.

---

## 2026-04-24 (Codex Session - Sam Finish Pass Score Submit Contract)

**Net Progress**: Completed a narrow ScoreKeeper Sam finish pass for verified score-submit route, payload, and duplicate-submit contract issues. This was product-completion work only, not a refactor.

### What Changed

- Fixed backend game lifecycle score submit forwarding from `/api/scorekeeper/submit/apply` to `/api/local/scorekeeper/submit/apply`.
- Verified the gateway `/api/local` proxy and backend ScoreKeeper `/submit/apply` route support the corrected path.
- Normalized LaunchBox score submit payloads so `/api/launchbox/scores/submit` sends backend `ScoreSubmit` shape with `game` and `game_id`.
- Closed the double-submit risk in `ScoreKeeperPanel.jsx`: successful `submitScoreViaPlugin` no longer falls through to `applyScoreSubmit`.
- Preserved fallback behavior: direct `applyScoreSubmit` still runs if wrapper/plugin submit fails.

### Verification

- Route fix: PASS
- Payload contract: PASS
- Double-submit closure: PASS
- Frontend build passed after the panel change.

### Not Touched

- Duplicate / compatibility Sam surfaces remain untouched unless verified live-critical later.
- Backend, gateway, and frontend behavior outside the score-submit contract was not refactored.

---

## 2026-04-24 (Codex Session - LoRa Finish Pass Search + Resolve)

**Net Progress**: Completed a narrow LaunchBox LoRa finish pass for two verified frontend/backend contract mismatches. This was product-completion work only, not a refactor.

### What Changed

- **Search contract normalized**:
  - active frontend callers of `/api/launchbox/games` now use `search`, not `q`
  - `frontend/src/services/ledBlinkyClient.js` was updated from `params.set('q', query)` to `params.set('search', query)`
  - backend routes were not changed

- **Resolve disambiguation handled**:
  - `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` now handles backend `status: "platform_disambiguation"` in `resolveAndLaunch()`
  - the branch formats platform/game suggestions when provided and asks the user to clarify platform/year
  - the branch returns without launching anything

### Verification

- Post-fix read-only trace: PASS
- No active frontend `/api/launchbox/games` caller still sends `q`
- Existing `resolved`, `multiple_matches`, and `not_found` resolve branches remain intact
- No `launchGame()` call is present in the `platform_disambiguation` branch

### Not Touched

- Duplicate / compatibility LoRa chat endpoints, including `/api/launchbox/chat` and `/api/launchbox/ai/chat`, remain compatibility-only surfaces and were not changed in this pass.

---

## 2026-04-22 (Codex Session - Final Silo Chain: Vicky, Sam, LoRa, Dewey)

**Net Progress**: Completed the last four persona silo transports and finished the full nine-of-nine silo pass on `master`. Vicky, Sam, LoRa, and Dewey all now route their primary chat paths through `SecureAIClient.call_ai(panel=...)`. Dewey's primary SSE chat was migrated in place with no wire-format change. Auxiliary drift paths were audited, preserved, and explicitly deferred.

### What Changed

- **Vicky silo completed**:
  - added `backend/routers/vicky.py`
  - added `backend/services/vicky_service.py`
  - `VoicePanel.jsx` now points the Vicky drawer at `/api/local/vicky/chat`
  - removed `vicky` from both Engineering Bay persona allowlists, leaving the shared dispatcher with no live persona consumers
  - preserved the separate voice-transcript path in `VoicePanel.jsx` by explicit decision; it still routes through `/api/ai/chat` and remains follow-up work

- **Sam silo completed**:
  - added `backend/routers/sam.py`
  - added `backend/services/sam_service.py`
  - `ScoreKeeperPanel.jsx` now posts directly to `/api/local/sam/chat`
  - removed frontend ownership of Sam's inline JSX `systemPrompt`
  - backend prompt ownership moved to `prompts/sam.json` plus `prompts/sam_knowledge.md`
  - tournament backbone and all ScoreKeeper execution routes remained untouched

- **LoRa silo completed in monolith form**:
  - added `backend/routers/lora.py`
  - added `backend/services/lora_service.py`
  - added `prompts/lora.prompt`
  - kept the current monolithic `LaunchBoxPanel.jsx` architecture intact because the planned modular redesign had not actually landed in the repo
  - changed only the approved surfaces in `LaunchBoxPanel.jsx`:
    - added `CHAT_ENDPOINT = "/api/local/lora/chat"`
    - rewired `sendMessage`
    - rewired `sendMessageWithText`
  - request/response shape migrated from:
    - `{ message, profile, context }` + `result.response`
    - to `{ messages, cabinet_id, extraContext }` + `result.reply`
  - voice input inherited the silo automatically because `useVoiceRecording` already calls `sendMessageWithTextRef.current?.(text)`
  - game launch, library browsing, Dewey handoff, Blinky integration, shader preview, TTS, RetroArch toggle, and Pegasus launch remained untouched

- **Dewey silo completed as the final persona**:
  - no new files created
  - only `backend/routers/dewey_chat.py` changed
  - three helper call sites were migrated in place:
    - `_call_gemini`
    - `_call_gemini_custom`
    - `_call_gemini_with_tools`
  - all three now use `SecureAIClient.call_ai(panel="dewey", ...)`
  - the hardcoded `model=os.getenv("DEWEY_GEMINI_MODEL", ...)` override was dropped from the active path so `panel_config` remains authoritative
  - `_call_gemini_grounded()` was left structurally unchanged and now preserves grounding transparently by flowing through `_call_gemini_with_tools -> call_ai(tools=...)`

### Stage 3 / Runtime Verification

- **Vicky**:
  - `/api/local/vicky/chat` passed through `:8787`
  - Gunner regression passed
  - Dewey voice handoff path remained healthy
  - Engineering Bay rejection for `vicky` was confirmed after allowlist removal

- **Sam**:
  - `/api/local/sam/chat` passed through `:8787`
  - Vicky regression passed
  - ScoreKeeper execution-layer coverage and leaderboard routes remained healthy
  - a false 500 incident was traced to malformed inline PowerShell JSON, not a real backend regression
  - later verification with file-backed JSON bodies confirmed the route was healthy end to end

- **LoRa**:
  - `/api/local/lora/chat` passed through `:8787`
  - Sam regression passed
  - `/api/launchbox/games?page=1&limit=5` remained healthy
  - `/api/local/dewey/handoff/launchbox` remained healthy
  - `/api/local/blinky/game-selected` was reverified with the route's actual live contract (`gameId` or `rom`, `x-scope: config`) after the original prompt sample used stale field names

- **Dewey**:
  - `/api/local/dewey/chat` continued to stream valid SSE:
    - `data: {"delta":"..."}`
    - final `data: {"done":true,...}`
  - LoRa regression passed
  - `/api/local/dewey/handoff/launchbox` passed
  - `/api/local/dewey/handoff/voice` passed
  - auxiliary lore search at `/api/dewey/search` returned:
    - `{"code":"PROVIDER_ERROR","message":"Gemini 400: {\"error\":\"Missing required field: panel\"}"}`

### Gate Verification - Dewey Auxiliary Path

Because Dewey Test 5 failed, a stash-based verification pass was run before committing the final silo:

1. stashed the live Dewey silo diff
2. reran `POST /api/dewey/search` on clean master
3. observed the exact same `PROVIDER_ERROR` / `Missing required field: panel`
4. restored the stash cleanly
5. reran the same endpoint with the Dewey silo applied
6. observed the exact same error again

**Verdict**:
- the Dewey lore-search failure is pre-existing auxiliary-path drift
- it is not caused by the Dewey silo
- `gateway/routes/deweySearch.js` remains on the older direct-adapter contract and should be treated as a Phase C cleanup item

### Panel Config / Routing Facts Preserved

- `panel_config` remained authoritative for:
  - Vicky
  - Sam
  - LoRa
  - Dewey
- no new frontend shared-dispatcher work was introduced
- Engineering Bay is now dead-code eligible after Vicky removed the last live consumer, but the files were intentionally left in place for a dedicated cleanup commit

### Commits In This Session Chain

- `f13e431` - Vicky silo complete
- `c8ec4ed` - Sam silo complete
- `86cb3fe` - LoRa silo complete
- `71672d6` - Dewey silo complete

### Nine of Nine - Silo Pass Complete

All persona silo commits now on `master`:

- Doc - within `5e61a4d`
- Chuck - within `5e61a4d`
- Wiz - `1856743`, `7610515`
- Blinky - `391d3ca`, `4eb5243`
- Gunner - `3291360`, gateway hotfix `3b910f6`
- Vicky - `f13e431`
- Sam - `c8ec4ed`
- LoRa - `86cb3fe`
- Dewey - `71672d6`

### Residual Cleanup / Next Sessions

- Engineering Bay dead-code removal
- Dewey auxiliary AI paths:
  - `gateway/routes/deweySearch.js`
  - `frontend/src/panels/dewey/news/useNewsChat.js`
  - `backend/services/dewey/trivia_generator.py`
- Voice pipeline Issue B:
  - `gateway/ws/audio.js` still points STT at `openai-proxy` instead of the intended `whisper-proxy`
- structured panel log markers still do not persist reliably to file
- cabinet identity drift remains visible through `cabinet_heartbeat` foreign-key failures
- LoRa modular redesign still has not landed; the live repo remains on the monolithic `LaunchBoxPanel.jsx`
- `/api/launchbox/chat` compatibility proxy remains mounted for older callers
- `DEWEY_GEMINI_MODEL` env var is now dead code

### Carry-Forward Note

Persona silo pass is complete. Future work should be Phase C cleanup, V1.5 feature work, or operational hardening, not more persona transport silos.

---

## 2026-04-21 (Codex Session - Wiz Silo Complete + Dist Rebuild Follow-up)

**Net Progress**: Completed the full Wiz silo pass, collapsing three concurrent Wiz AI stacks down to one canonical route. Follow-up dist rebuild repaired a stale compiled frontend bundle so live Wiz traffic actually reached `/api/local/wiz/chat`.

### What Changed

- **New Wiz backend silo**:
  - added `backend/routers/wiz.py`
  - added `backend/services/wiz_service.py`
  - Wiz now routes through `SecureAIClient.call_ai(panel="wiz")`
  - `wiz_knowledge.md` is loaded in the silo service
- **Frontend transport cutover**:
  - `WIZ_PERSONA` in `ConsoleWizardPanel.jsx` now carries `chatEndpoint: '/api/local/wiz/chat'`
  - shared `EngineeringBaySidebar` remains the active UI shell
- **Hidden local chat stack removed** from `ConsoleWizardPanel.jsx`:
  - removed hidden `chatMessages` store
  - removed `chatInput`
  - removed `pendingConfirmation`
  - removed `addChatMessage`
  - removed `sendChat`
  - removed the panel-local `/api/ai/chat` fetch path
- **Legacy Wiz stack deleted**:
  - deleted `frontend/src/panels/console-wizard/WizSidebar.jsx`
  - deleted `frontend/src/panels/console-wizard/WizSidebar.css`
  - deleted `backend/services/wiz/ai.py`
  - removed the `/chat` route from `backend/routers/console_wizard.py`
- **Shared-route cleanup**:
  - removed `wiz` from `backend/routers/engineering_bay.py` allowlist
  - deleted dead `backend/routers/controller_ai.py`
  - removed dead `controller_ai` import from `backend/app.py`
- **Prompt/context cleanup**:
  - defense-stripped `prompts/controller_wizard.prompt`
  - lightly cleaned stale defensive wording in `wizContextAssembler.js`

### Stale Dist Incident

- Source cutover landed correctly in commit `1856743`, but live test exposed that the compiled frontend bundle still did not contain the Wiz `chatEndpoint`.
- Because `EngineeringBaySidebar` falls back to `/api/local/engineering-bay/chat` when `persona.chatEndpoint` is absent, live Wiz traffic still hit the shared route.
- The narrowed shared route then rejected `wiz` with:
  - `Unknown persona 'wiz'. Valid: ['blinky', 'doc', 'gunner', 'vicky']`
- Static audit confirmed:
  - source `ConsoleWizardPanel.jsx` had `chatEndpoint: '/api/local/wiz/chat'`
  - compiled `frontend/dist/assets/ConsoleWizardPanel-3af8b653.js` did not
- Follow-up rebuild fixed the compiled output. New built asset contains:
  - `chatEndpoint:"/api/local/wiz/chat"`

### Verification

- `python -m py_compile` passed for all modified Python files
- `npm run build:frontend` passed
- rebuilt `frontend/dist` was explicitly grepped for:
  - `chatEndpoint`
  - `/api/local/wiz/chat`

### Commits

- `1856743` - `Wiz silo: route Wiz AI calls through SecureAIClient.call_ai(panel="wiz") via /api/local/wiz/chat`
- `7610515` - `Wiz silo: rebuild frontend dist with chatEndpoint wiring`

### Known Issues Deferred To Voice Session

These surfaced during live testing but were explicitly kept out of the Wiz silo scope:

- **Frontend voice-pipeline bug**:
  - STT error payloads can be treated as transcript text in `ConsoleWizardPanel.jsx`
  - effect: Wiz may reply to the error string instead of the user's spoken words
- **Gateway STT drift**:
  - `gateway/ws/audio.js` whisper-proxy call path is missing a required `panel` field
  - effect: mic transcription can fail with `Whisper 400: {"error":"Missing required field: panel"}`

### Files Changed In This Session

- `backend/app.py`
- `backend/routers/console_wizard.py`
- `backend/routers/controller_ai.py`
- `backend/routers/engineering_bay.py`
- `backend/routers/wiz.py`
- `backend/services/wiz/ai.py`
- `backend/services/wiz_service.py`
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`
- `frontend/src/panels/console-wizard/WizSidebar.jsx`
- `frontend/src/panels/console-wizard/WizSidebar.css`
- `frontend/src/panels/console-wizard/wizContextAssembler.js`
- `prompts/controller_wizard.prompt`
- `frontend/dist/*` rebuild follow-up

---

## 2026-04-13 NIGHT (Antigravity Session — Console Wizard Milestone + Controller Chuck Progress)

**Net Progress**: Console Wizard accepted as a functional product surface. Controller Chuck made major progress on board-identity detection but still needs one final truth-surface reconciliation pass before it is declared done. Session doctrine was sharpened and carried forward.

---

## 2026-04-20 (Codex Session - Phase B Engineering Bay Full Architecture Reality Check)

**Net Progress**: Completed a read-only architecture audit of the six Engineering Bay personas to establish the real shared-vs-siloed state before any Phase B migration work begins.

### What Was Confirmed

- **Correct repo / tree**:
  - Work was performed in `W:\Arcade Assistant Master Build\Arcade Assistant Local`.
  - The active frontend panel tree is primarily `frontend/src/panels/`.
  - Two active persona entry points still live under `frontend/src/components/`:
    - `components/gunner/GunnerPanel.jsx`
    - `components/led-blinky/LEDBlinkyPanelNew.jsx`

- **Frontend transport is shared**:
  - `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` is the active shared chat UI for:
    - Doc
    - Chuck
    - Wiz
    - Blinky
    - Gunner
    - Vicky
  - Shared diagnosis/action infrastructure also includes:
    - `frontend/src/hooks/useDiagnosisMode.js`
    - `frontend/src/panels/controller/DiagnosisToggle.jsx`
    - `frontend/src/panels/controller/ContextChips.jsx`
    - `frontend/src/panels/controller/ExecutionCard.jsx`

- **Backend transport is only partly shared**:
  - `backend/routers/engineering_bay.py` is the shared route entry point for all six personas.
  - But the service layer is not truly unified:
    - `doc`, `wiz`, `blinky`, `gunner`, `vicky` -> `backend/services/engineering_bay/ai.py`
    - `chuck` -> `backend/services/chuck/ai.py`
  - This means Chuck is already partially siloed on the backend.

- **Provider / transport normalization findings**:
  - The shared Engineering Bay backend still calls Gemini directly through REST in `backend/services/engineering_bay/ai.py`.
  - It still reads `GEMINI_API_KEY` / `GOOGLE_API_KEY` from environment.
  - It does not use `SecureAIClient`.
  - The active frontend shared sidebar does not parse Gemini-native response shapes. It receives normalized `{ reply, persona, isDiagnosisMode }` and works from plain text.

- **Tooling reality**:
  - No active persona-specific backend function/tool registration was found in `engineering_bay/ai.py`.
  - The only attached model-side tool in the shared service is Gemini-native `google_search`, used only for uncertainty retry grounding.
  - The active execution model is prompt-driven fenced action blocks, not registered tool calling.
  - `EngineeringBaySidebar.jsx` extracts:
    - assistant text
    - optional fenced ```action JSON
  - `ExecutionCard.jsx` then gates the write action behind explicit user confirmation.

- **Legacy / parallel AI paths still exist**:
  - `frontend/src/panels/led-blinky/useBlinkyChat.js` still contains Gemini-native tool schemas for Blinky.
  - `frontend/src/hooks/useGunnerChat.js` still contains Gemini-native tool schemas for Gunner.
  - `frontend/src/panels/console-wizard/WizSidebar.jsx` and `backend/services/wiz/ai.py` remain as a parallel Wiz-specific path.
  - `frontend/src/panels/voice/VoicePanel.jsx` also contains separate non-Engineering-Bay AI paths for voice transcript chat and lighting-command SSE handling.

### Important Contradictions to Prior Assumptions

- Engineering Bay is **not** a single clean shared backend service. Chuck already diverges.
- The active shared frontend path is **not** provider-shape-coupled to Gemini. It consumes normalized text.
- The active shared service does **not** have rich backend function-calling definitions for each persona. Most current "tooling" is prompt-defined action-block behavior instead.

### Prompt / Persona Boundary Evidence

Prompt files contain explicit domain walls that strongly suggest prompt authors have already been compensating for shared-service semantic bleed:

- `prompts/doc.prompt`
  - "I'm a doctor, not a MAME config expert."
- `prompts/controller_chuck.prompt`
  - "GUN WALL"
  - Chuck does not touch Blinky / Wiz territory
- `prompts/gunner.prompt`
  - "CONTROLLER WALL"
  - explicit refusal of joystick / encoder / button mapping questions
- `prompts/controller_wizard.prompt`, `prompts/blinky.prompt`, and `prompts/vicky.prompt`
  - all contain redirect rules that reinforce persona boundaries

This is meaningful architectural evidence, not cosmetic prompt flavor.

### Execution / Action Contract Reality

- The real active execution contract is:
  - backend returns `reply` text
  - `EngineeringBaySidebar.jsx` parses optional fenced action JSON from the text
  - `ExecutionCard.jsx` renders the confirmation gate
  - the UI posts to `action.endpoint` only after explicit user confirmation
- This action-block convention is a core part of the current Engineering Bay system and should be treated as such in future refactor estimates.

### Drift Found

- Several prompts declare repair endpoints that were not found as matching backend routes during this audit:
  - `/api/doc/repair`
  - `/api/local/led/repair`
  - `/api/local/lightguns/repair`
  - `/api/voice/repair`
- This means there is prompt-contract drift between persona instructions and the backend route surface.

### Files Audited

- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx`
- `frontend/src/hooks/useDiagnosisMode.js`
- `frontend/src/panels/system-health/SystemHealthPanel.jsx`
- `frontend/src/panels/system-health/docContextAssembler.js`
- `frontend/src/panels/controller/ControllerChuckPanel.jsx`
- `frontend/src/panels/controller/chuckContextAssembler.js`
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`
- `frontend/src/panels/console-wizard/WizSidebar.jsx`
- `frontend/src/panels/console-wizard/wizContextAssembler.js`
- `frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx`
- `frontend/src/components/gunner/GunnerPanel.jsx`
- `frontend/src/panels/voice/VoicePanel.jsx`
- `backend/routers/engineering_bay.py`
- `backend/services/engineering_bay/ai.py`
- `backend/services/chuck/ai.py`
- `backend/services/wiz/ai.py`
- `prompts/doc.prompt`
- `prompts/controller_chuck.prompt`
- `prompts/controller_wizard.prompt`
- `prompts/blinky.prompt`
- `prompts/gunner.prompt`
- `prompts/vicky.prompt`

### Carry-Forward Rules

1. Treat shared frontend transport and shared backend service as separate questions. They are not the same thing in the current codebase.
2. Treat Chuck as already partially siloed when planning Phase B.
3. Preserve the evidence that the active frontend Engineering Bay UI is already provider-agnostic at the response-shape layer.
4. Preserve `EngineeringBaySidebar.jsx`, `useDiagnosisMode.js`, and `ExecutionCard.jsx` as major blast-radius files if full siloing is considered.
5. Before any action-path migration work, reconcile prompt-declared repair endpoints against real backend routes.

---

### Console Wizard — Accepted as Functional ✅

**What was done:**

- **Mic capture hardened**: `EngineeringBaySidebar` gained an optional `micHandlers` prop (`{ isRecording, onToggle }`). When provided, the sidebar's mic button delegates to the panel's own capture stack rather than the shared Web Speech path. Console Wizard injects its `isRecording` / `toggleMic` pair here, bypassing the Web Speech API that was dropping mic state immediately under Electron's permission model.
- **Capture path**: `getUserMedia` → `MediaRecorder` → `/ws/audio` WebSocket. The WebSocket now connects lazily on first mic press (not on panel mount), preventing early gateway rejection during dev startup.
- **Silence detection**: Web Audio API `AnalyserNode` RMS polling auto-stops recording after 1.5 s of silence (1.5 s lead-in). User presses mic once per utterance — no second press required.
- **Unified chat path**: Mic transcripts now route into `EngineeringBaySidebar`'s canonical `sendMessage` via a `wizSendRef` bridge (`onSendRef` prop). Typed and voice chat land in the same visible conversation.
- **DIAG greeting visible**: `useDiagnosisMode` `onGreeting` callback now posts the spoken DIAG greeting into the chat history so mode transitions are explicit in the UI.
- **Visible failures**: All mic / WS failure modes surface an explicit `⚠️` system message in chat rather than silently resetting state.
- **De-dupe guard**: `externalMicRecording` flag added to the sidebar's auto-listen effect so the Web Speech auto-listen path cannot overlap with an active external `MediaRecorder` session.

**Runtime verdict**: Diagnostic Mode felt excellent in live testing. Regular chat path is unified. Remaining Wizard work is polish (UI edge cases, transcript latency), not rescue.

**Files modified:**
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` — `micHandlers`, `onSendRef`, `externalMicRecording` de-dupe guard, `onGreeting` callback wiring
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` — lazy WS connect, `getUserMedia`-first mic, silence detection, `wizSendRef` bridge, DIAG greeting, cleanup on unmount

---

### Controller Chuck — Close, Not Finished

**What landed:**
- Status semantics corrected: "NO BOARD" / "NO SIGNAL" replace the misleading "OFFLINE" label
- SCAN now triggers a backend detection refresh before refetch
- Focused PlayerCard overflow substantially improved
- Canonical board lane hardened progressively:
  - XInput-spoofed arcade-encoder cases added to detection
  - Discovery widened with WMI / device-scanner supplementation
  - Existing Pacto-style grouped XInput topology logic wired into the canonical lane

**Remaining gap:**
- GUI truth vs AI truth are not yet fully reconciled around logical board identity
- Chuck needs one final pass to unify board identity across the visible GUI card, the AI response, and DIAG entry sequencing
- Prior detection logic was not wasted — the intelligence exists in the backend; it is not fully surfacing in the live panel

**Status: Truth-surface reconciliation pass is the next and final Chuck task.**

---

### Session Doctrine (Carry Forward)

1. One panel at a time
2. Codex pre-audit first → narrow implementation → runtime verification
3. Finish by panel promise and canonical path, not by random symptom chasing

---

### Tomorrow's First Move

1. Fresh thread
2. Focus only on Controller Chuck
3. Task: final truth-surface reconciliation pass
   - Logical board identity unified across visible GUI + AI response + DIAG sequencing
   - Focused-card tuning only if still needed once identity is resolved

---

## 2026-04-12 NIGHT (Antigravity Session — F9 / Dewey Summon Path Recovery)

**Net Progress**: Repaired the broken F9 summon path so that Dewey can be called from inside LaunchBox / Big Box. The fix was a narrow transport-layer correction in `frontend/electron/main.cjs` — specifically the WebSocket client that carries hotkey events from the Electron shell to the backend. The summon path now connects with correct device identity, receives hotkey events, and routes Dewey correctly. Game launch from the recovered summon flow was confirmed live by the user. No broad redesign was performed.

**What Was Repaired:**

- **Electron hotkey WebSocket client (`frontend/electron/main.cjs`)** — The client that connects `main.cjs` to the backend `/ws/hotkey` endpoint was broken. The fix corrected the WebSocket connection path and ensured the Electron process attaches with a proper device identity so the backend can identify the source of hotkey presses. Dewey overlay now receives F9 events reliably.
- **Dewey overlay connection** — After the transport fix, the Dewey overlay connected successfully. The backend hotkey manager received the F9 event and triggered the overlay summon as expected.

**Live Validation Completed:**

- F9 key pressed → backend hotkey WebSocket received the event → Dewey overlay summoned. ✅
- User told Dewey "controller wasn't working" → Dewey routed the user correctly to Controller Wizard. ✅
- User launched a game from the recovered summon flow → launch succeeded. ✅

**Scope of Change:**
This was a narrow transport/client fix, not an architectural change. No backend routes, no frontend panel logic, no persona prompts, and no LaunchBox plumbing were modified. The hotkey router and hotkey manager on the backend side were already correct; only the Electron-side WebSocket client was broken.

**Known Remaining Follow-ups (Not Fixed Tonight):**

| Item | Status |
|------|--------|
| Shift+F9 global shortcut registration | ⚠️ Still failing — OS-level shortcut registration conflict not resolved |
| Electron console window polish | 🔶 Deferred — customer-facing console window cleanup not done |
| PS3 backend multi-launch cascade | 🔶 Pending — separate fix, unrelated to tonight's work |
| LaunchBox-side duplicate PS3 record cleanup | 🔶 Separate task — LaunchBox data hygiene, not AA code |

**Key File:**
- `frontend/electron/main.cjs` — WebSocket hotkey client corrected (device identity + connection path)

---

## 2026-04-12 — RESET NOTE — Session Paused, GitHub Backup Withheld

> **⛔ DO NOT BACK THIS STATE UP TO GITHUB**
> **⛔ DO NOT TREAT CURRENT CODE AS APPROVED**
> **⛔ NEXT WORK MUST BEGIN FROM A RESET MINDSET**

### Why This Note Exists

The 2026-04-12 session sequence attempted a deep midline audit followed by a LED Blinky panel restoration. The audit was thorough and produced 5 campaign reports. The restoration work improved some code paths but introduced regressions and left the LED Blinky panel in a partially restored state that does not match the user's intended design. The codebase is not ready for GitHub backup or shipping.

### Session Play-by-Play

**Phase 1 — Read-Only Midline Audit (Campaigns 1–5)**
- Campaign 1: Frontend routing and gateway mediation — verified intact.
- Campaign 2: Identity flows — verified consistent.
- Campaign 3: WebSocket and real-time paths — verified working.
- Campaign 4: Backend router and service layer — verified stable.
- Campaign 5: Cross-panel integration — verified LED hooks, game bindings, and connection state machine are robust.
- **Conclusion**: Infrastructure and backend were determined to be solid. Frontend panel rendering was identified as the regression area.

**Phase 2 — LED Blinky Panel Regression Audit**
- Identified that the user's original ~5,400-line tabbed LED panel (`LEDBlinkyPanel.jsx`) had been replaced by a simplified, flattened component (`LEDBlinkyPanelNew.jsx`) during a prior stability pass.
- 6 tab components were orphaned on disk but disconnected from the render path: `GameProfilesTab`, `RealtimeControlTab`, `HardwareTab`, `LEDLayoutTab`, `CalibrationTab`, and an inline Design mode.
- Backend hooks (`useLEDPanelState`, `useLEDConnection`, `useLEDGameBindings`) were confirmed stable and untouched.

**Phase 3 — LED Blinky Panel Restoration Attempt**
- Rewrote `LEDBlinkyPanelNew.jsx` as a tab orchestrator to re-integrate orphaned tab components.
- Added ~25 bridge state variables and ~20 handler functions to map hook outputs to legacy tab prop signatures.
- Added tab bar CSS to `LEDBlinkyPanel.css`.
- Added `EngineeringBaySidebar` chat drawer (Blinky AI persona).
- The chat drawer was attempted 3 times with different CSS patterns (generic `eb-chat-*`, then `blinky-drawer` matching Chuck's pattern).

**Phase 4 — Session Paused by User**
- User reported the panel was only partially restored.
- The AI chat sidebar was visible but not interactive — the user could not find a way to start a conversation with Blinky.
- The tab bar and full tabbed layout were not confirmed working from the user's perspective.
- The restoration did not match the user's intended design.

### Specific Regressions — Must Be Restored

1. **LED Blinky panel is incomplete**
   - The designed LED panel was not truly restored.
   - It is partially restored at best.
   - The AI chat sidebar has no functional chat entry point — the user cannot engage Blinky.
   - The intended panel behavior, layout, and tab architecture are not back to the user's expectation.
   - Files touched: `LEDBlinkyPanelNew.jsx`, `LEDBlinkyPanel.css`.

2. **LaunchBox LoRa voice regression**
   - LoRa's voice is using a fallback/default voice instead of the intended ElevenLabs voice that was previously configured and working.
   - This voice regression predates the LED work but was surfaced during this session.
   - Must be investigated and restored.

3. **General process drift**
   - The work was not methodical enough panel-by-panel.
   - Some changes improved code paths while breaking intended panel behavior.
   - The purpose of a "finish pass" is defeated if the intended UX, personality, and layout are lost.

### What Is Solid (Do Not Re-Break)

- **Infrastructure (Campaigns 1–3)**: Gateway enclosure, identity standardization, path determinism — all verified intact on 2026-04-11 and re-confirmed on 2026-04-12.
- **Backend hooks**: `useLEDPanelState`, `useLEDConnection`, `useLEDGameBindings` — stable, untouched during the restoration.
- **All non-LED panels**: Gunner, Chuck, Doc, Dewey, Wiz, Voice, Scorekeeper — not touched during this session.
- **LoRa platform routing**: All platforms still launching correctly.

### Guardrails for Next Session

1. **Do not push to GitHub** until the user explicitly approves the state.
2. **Do not treat current code as approved** — it is work-in-progress with known regressions.
3. **Next work must begin from a reset mindset** — re-read the current file state, not assumptions from this session.
4. **Future workflow must be**: intention → Anti-Gravity plan → execution → panel-specific verification (user confirms in browser) → move on.
5. **One panel at a time** — do not batch panel work across multiple panels in a single pass.
6. **Verify before declaring done** — a panel is not "restored" until the user confirms it works in the GUI.

---

## 2026-04-11 (Antigravity Session — Infrastructure Stabilization: Campaigns 1–3)

**Net Progress**: Completed a 3-campaign infrastructure-stabilization sequence. Campaign 1 enclosed all frontend traffic through the Node Gateway, eliminating direct backend bypasses and direct Supabase browser-client usage. Campaign 2 centralized frontend device identity through `frontend/src/utils/identity.js`, eliminating synthetic fallback IDs and unsanctioned localStorage resolution. Campaign 3 aligned `.env` and `.aa/manifest.json` root paths, unified sanctioned-path bootstrap defaults, and replaced inline drive-root fallbacks with canonical helpers. Additionally hardened 5 mutation surfaces with preview/dry-run/audit-log support.

**Key Wins:**
- **Campaign 1 — Gateway Enclosure**: Removed direct frontend→backend `:8000` bypasses, removed direct Supabase browser-client (`@supabase/supabase-js`) from active runtime paths, reconciled backend port drift to canonical `:8000`, added missing `/api/local/hardware/ws/encoder-events` websocket endpoint, removed dead legacy Gunner panel code.
- **Campaign 2 — Identity Standardization**: Created `frontend/src/utils/identity.js` as single identity source, eliminated `CAB-0001`/`cabinet-001`/`demo_001`/`controller_chuck`/`unknown-device` fallbacks, removed `localStorage`-based device identity resolution, standardized `x-device-id`/`x-panel`/`x-scope` headers.
- **Campaign 3 — Path Determinism**: Aligned `.env` and `.aa/manifest.json` `AA_DRIVE_ROOT` values, created `backend/constants/sanctioned_paths.py` for shared path defaults, replaced inline `os.getenv("AA_DRIVE_ROOT")` fallbacks with `get_drive_root()` from `backend/constants/drive_root.py` across 40+ backend files, gateway uses `requireDriveRoot()`/`resolveDriveRoot()` from `gateway/utils/driveDetection.js`, removed hardcoded `A:\`/`W:\` runtime literals.
- **Safety Hardening**: 5 mutation surfaces (`/api/local/config/restore`, `/api/local/profile/primary`, `/api/local/controller/cascade/apply`, `/api/local/controller/mapping/set`, `/api/scores/reset/{rom_name}`) now support preview, dry-run, backup, and request-aware JSONL audit logging.

**Contracts Established:**
- **Golden Drive Contract**: All modules must use `backend.constants.drive_root` or `gateway.utils.driveDetection` helpers. Hardcoded drive literals prohibited.
- **Gateway Mediation**: All frontend→backend communication flows through the Node Gateway.
- **Identity Source**: Frontend identity strictly mediated through `frontend/src/utils/identity.js`.

**Files Created:**
- `backend/constants/sanctioned_paths.py` — NEW (shared sanctioned-path defaults)
- `backend/constants/drive_root.py` — NEW (canonical `get_drive_root()` helper)

**Files Modified (Campaign 3 — partial list, 40+ backend files updated):**
- `backend/services/wiz/ai.py`, `backend/services/engineering_bay/ai.py`, `backend/services/chuck/ai.py` — drive root import
- `backend/services/dewey/trivia_scheduler.py`, `backend/services/dewey/trivia_generator.py` — drive root import
- `backend/startup_manager.py`, `backend/policies/manifest_validator.py` — unified sanctioned paths
- `backend/routers/dewey.py`, `backend/routers/scorekeeper.py`, `backend/routers/marquee.py` — drive root import
- `README.md`, `ROLLING_LOG.md` — daily slice documentation

**Deferred:**
- 4 `process.cwd()` gateway adapter shims (Gateway Pass 2).
- LaunchBox LoRa GUI regression (light guns / American Laser Games titles reappearing) — deferred; direct LaunchBox access functional.

**State of Union — What's Next:**
1. ⚡ **Full system boot-test** — Verify deterministic path and gateway enclosure under real startup
2. ⚡ **Gateway Pass 2** — Replace 4 remaining `process.cwd()` shims in gateway adapters
3. 🔶 **Runtime regression handling** — Use boot-test regressions as anchor for next task

---

## 2026-04-10 (Antigravity Session — LoRa Platform Routing Complete ✅ MILESTONE)

**Net Progress**: Full LoRa validation pass. Every platform on the cabinet now launches correctly through its designated emulator. All critical routing bugs fixed across launchers.json, RetroArch, Dolphin, Cemu, and Supermodel. Bezel drift resolved permanently. CRT-Easymode shader applied globally. LoRa declared the **first completed panel in AA V1**.

**Platform Routing — Final Status:**

| Platform | Status | Emulator |
|----------|--------|----------|
| Arcade MAME | ✅ Working | MAME direct |
| Atari 2600 | ✅ Working | RetroArch (stella) |
| Sega Dreamcast | ✅ Working | Redream standalone |
| Sony PlayStation 2 | ✅ Working | PCSX2 (44 confirmed titles) |
| Sony PlayStation 3 | ✅ Working | RPCS3 standalone |
| Sega Model 2 | ✅ Working | Model 2 Emulator |
| Sega Model 3 | ✅ Working | Supermodel standalone |
| Sony PSP | ✅ Working | PPSSPP standalone |
| Nintendo GameCube / Wii | ✅ Working | Dolphin standalone |
| Nintendo Wii U | ✅ Working | Cemu standalone |
| Pinball FX2 / FX3 | ✅ Working | Direct app launch |
| Full RetroArch stack | ✅ Working | NES/SNES/Genesis/GBA/PS1/etc. |

Cut from LoRa by design (LaunchBox direct only): Daphne/laser disc, all gun platforms (~15), Nintendo Switch (legal), Nintendo DS, Dev2.

**Key Fixes Applied:**
- **launchers.json — Hardcoded A:\\ paths removed**: All emulator exe paths now use `${AA_DRIVE_ROOT}`. Unblocked PS3, Model 2, Wii U, and Hypseus which were silently failing on W drive.
- **RetroArch adapter — PSP routing fixed**: Removed Sony PSP and Sony PSP Minis from `INSTANCE_REGISTRY`. PPSSPP standalone adapter now handles PSP correctly.
- **Dolphin adapter — GameCube/Wii fixed**: Added dolphin block to `launchers.json` pointing to `LaunchBox\Emulators\dolphin-2412-x64\Dolphin-x64\Dolphin.exe`. Adapter reads manifest first.
- **Cemu adapter — Wii U fixed**: Updated to read exe from `launchers.json` directly, bypassing broken `emulator_paths.json` first-match logic.
- **emulator_paths.json — Stale A:\\ path cleared**: One remaining `A:\LaunchBox` reference replaced with correct W drive path.
- **Launcher Agent — Model 3 / no_pipe adapters**: Updated `arcade_launcher_agent.py` to launch processes fully detached (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`) with DEVNULL stdio. Fixed Supermodel's OpenGL startup environment.
- **Agent bypass for registered adapters**: `launcher.py` now computes `has_registered_adapter` before the adapter loop and passes `skip_agent=True`. Prevents port 9123 connection failures from blocking launches.
- **Bezel drift — Fixed permanently**: Root cause was `LaunchBox\Emulators\RetroArch\RetroArch-Controller\retroarch.cfg` with a GameCube overlay hardcoded at global level. All three RetroArch instances now have `input_overlay = ""`, `input_overlay_enable = "false"`, `config_save_on_exit = "false"`, `video_shader_preset_save_reference_enable = "false"`.
- **CRT shader — Applied globally**: `crt-easymode.slangp` applied to all three RetroArch instances (Standard, Gamepad, RetroArch-Controller). Clean scanlines on every retro platform.
- **retroarch_adapter.py — Runtime base config isolation**: Each RetroArch launch now generates a clean runtime base config with overlays stripped before applying platform override via `--appendconfig`. Prevents future bezel carryover between sessions.
- **Frontend — Gun games and dead platforms hidden**: `LORA_HIDDEN_PLATFORM_KEYS` updated to hide all gun game platforms, Nintendo Switch, Nintendo DS, Pinball (direct), Dev2.
- **PS2 library — Cleaned to 44 confirmed titles**: 44 unresolvable ROM paths removed from the GUI.

**⚠️ CRITICAL RULES FOR NEXT AGENT:**
- NEVER change `config_save_on_exit` in any RetroArch cfg — it's set to `"false"` intentionally
- Three RetroArch instances exist: Standard, Gamepad, and RetroArch-Controller (LaunchBox tree) — all three must stay in sync
- Launcher Agent runs on port 9123 — required for no_pipe adapter launches (Model 3, etc.)
- `AA_DRIVE_ROOT` must always point to `W:\Arcade Assistant Master Build`
- Launch AA ONLY from: `W:\Arcade Assistant Master Build\Arcade Assistant Local\start-aa.bat`

**Next Session Priority Order:**
1. ⚡ **Blinky Chat Interface** — 6 coherence disconnections from 04-07-2026 audit (missing LED repair route, two-API calibration problem, shared chat store, command executor, live LED context assembler, `blinky_knowledge.md` to create)
2. 🔶 **Chuck / Wizard Chat Interfaces** — `stash@{1}` exists with WIP modal work — audit before touching
3. 🔶 **Gunner** — audit first, status unknown
4. 🌱 **Doc** — untouched panel, needs knowledge pass
5. 🌱 **Sam** — 2-3 sessions, pipeline hooks confirmed wired

**PAT Warning**: "Antigravity Push v2" expires ~April 25, 2026 — rotate within 2 weeks.

---

## 2026-03-20 (README Import - Security Hardening + Consent/Profile + Backendization)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass. This entry captures README-only 2026-03-20 history that was not clearly present as a standalone ROLLING_LOG entry before README was slimmed.

- **Security hardening / pre-duplication validation**: DPAPI vault tooling was added through `secrets_loader.py` and `encrypt_secrets.py`; Tier 1 secrets moved toward encrypted `.aa/credentials.dat`; backend startup loaded the vault before router init; health reported vault status; `clean_for_clone.bat` gained a security scrub; `pywin32>=306` was added.
- **Pre-existing fixes**: duplicate Supabase dependency was cleaned up, duplicate Doc diagnostics import removed, and `dur_init_blinky` got a safe default.
- **Startup and gateway fixes**: `AA_UPDATES_ENABLED=0` was set, the gateway default AI provider was corrected to Gemini, and clone cleanup quoting was fixed.
- **AHK remediation**: 21 scripts were corrected from `D:\` to `A:\`, obsolete Sinden blocks were removed where appropriate, a broken Linux-named backup directory was removed, and all 302 reviewed AHK files ended with zero `D:\` and zero Sinden refs.
- **Identity reconciliation**: `.aa` state was reconciled across both drive roots, identity values converged on UUID `e9478fe3-bbba-48b2-9d2f-22d446b5a8bc`, and a repo-local `cabinet_manifest.json` was created.
- **Supabase validation**: project `zlkhsxacfyxsctqpvbsh` was confirmed healthy, Edge Functions/secrets were confirmed, MAC allowlist was approved, and RLS was hardened with anon writes blocked.
- **Consent/profile and Dewey backendization**: Vicky first-use consent and guest behavior were restored, profile broadcast wiring was checked across nine panels, Dewey chat moved to backend `POST /api/local/dewey/chat`, Dewey prompts/knowledge were added, and collection trivia began using LaunchBox library data.
- **Wizard/Chuck/marquee wiring**: Wiz config apply was gated through an execution-card path, Chuck visual wizard mapping was wired end-to-end, SINGE2/launcher loose ends were closed, and marquee content test stubs were replaced with real display calls while keeping `AA_MARQUEE_ENABLED=0`.

Validation preserved from README:

- `npm.cmd run build:frontend` passed after frontend tasks.
- Targeted Python compile checks passed for launcher, content manager, console router, profile/TTS routes, Dewey chat/trivia modules, and related backend edits where run.
- NotebookLM CLI remained unavailable, and several flows still required live cabinet validation.

## 2026-03-19 (Antigravity Session — Gun Platform Routing, AHK Bulk Fix, LoRa Hardening)

**Net Progress**: Fixed Pinball FX2/FX3 launch block. Built and verified the entire Gun Platform Routing system (16 platforms → Gun Build emulators). Bulk-fixed 213 AHK scripts (D:\→A:\, Sinden removal). Suppressed Sinden hardware warnings. Wired 4 Retro Shooter VID/PIDs. Removed 5 unstable platforms from LoRa GUI. Fixed PS3 AHK routing bypass bug.

**Key Wins:**
- **Pinball FX2/FX3 Unblocked**: `'pinball fx'` was incorrectly in `unsupportedKeywords` array in `LaunchBoxPanel.jsx` L416. Removed. Both platforms launch from LoRa.
- **GUN_PLATFORM_MAP (16 platforms)**: Added to `launcher.py` at L1160. Maps raw platform names (before `normalize_key()` strips "gun games") to Gun Build emulator paths via `EmulatorPaths` in `a_drive_paths.py`. Covers NES, SNES, Master System, Wii, PS2, PS3, PC, TeknoParrot, Naomi, Atomiswave, Dreamcast, Saturn, Model 2, Model 3, PCSX2.
- **AHK Wrapper Detection (dual-path)**: Two AHK intercept points in `launcher.py`:
  1. L1329 — when adapter resolves AND `gun_exe_override` fires, checks if `ApplicationPath` ends in `.ahk` → overrides to AutoHotkey
  2. L1498 — fallback block when no adapter resolves, same `.ahk` detection
  This fixed PS3 Gun Games routing `rpcs3.exe .ahk` → `AutoHotkeyU32.exe .ahk`.
- **NES Gun Core Hard-Wire**: NES Gun Games → nestopia_libretro.dll (with fceumm fallback). Mesen core not on disk.
- **Bulk AHK Fix (213 files)**: Python line-by-line parser replaced all `D:\Gun Build\` → `A:\Gun Build\` and removed Sinden Lightgun.exe startup/cleanup blocks from 210 scripts. SINGE2 scripts (13) intentionally untouched — they need Sinden. PowerShell regex approach hit catastrophic backtracking; switched to Python.
- **Sinden Suppression**: `gunner_hardware.py` — generic "No light gun devices detected" warning and USB enumeration error downgraded from `logger.warning`/`logger.error` to `logger.debug`. Sinden detection still runs, just fails silently.
- **Retro Shooter VID/PIDs**: 4 Retro Shooter entries added to `KNOWN_DEVICES` in `gunner_hardware.py` (L42-68) as PRIMARY gun type. Sinden/AimTrak/Gun4IR marked secondary.
- **LoRa GUI Exclusions**: Added `excludedPlatforms` exact-match array to `isSupportedPlatform()` in `LaunchBoxPanel.jsx`. Removed: Saturn Gun Games, Model 3 Gun Games, PS2 Gun Games, PCSX2 Gun Games, Flash Games.
- **Display Driver Forensics**: Full forensic sweep confirmed display driver failure was NOT caused by AA or emulators. Windows Event Logs and hardware state analyzed. Driver reinstall resolved the issue.

**Files Modified:**
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` — Pinball FX unblock + excludedPlatforms array
- `backend/services/launcher.py` — GUN_PLATFORM_MAP (L1160), gun_exe_override (L1325-1340), AHK detection (L1329+L1498), NES core hard-wire
- `backend/services/gunner_hardware.py` — Sinden suppression (L214/L223), 4 Retro Shooter VID/PIDs (L42-68)
- `A:\Gun Build\Roms\**\*.ahk` (213 files) — D:\→A:\ drive letter fix, Sinden block removal

**Verified Launches:**
| Platform | Game | Result |
|----------|------|--------|
| NES Gun Games | Duck Hunt | ✅ nestopia core |
| SNES Gun Games | Battle Clash | ✅ Snes9x via AHK |
| TeknoParrot Gun Games | Action Deka | ✅ AHK |
| PS3 Gun Games | Child of Eden | ✅ AHK (fixed from rpcs3.exe) |
| Master System Gun Games | — | ✅ routed |
| Atomiswave / Dreamcast / Naomi / Wii / Model 2 | — | ✅ routed |

**⚠️ GOTCHAS FOR NEXT AGENT:**
- SINGE2 scripts (13 files in `A:\Gun Build\Roms\SINGE2\`) still reference Sinden `Lightgun.exe` on A:\. If Retro Shooter replaces Sinden entirely, these need a separate pass.
- Air Twister (PC Gun Games) crashed in 2.2s — likely a game content issue, not routing.
- Gun platform routing requires `is_gun_platform` flag, which checks for "gun" AND "games" in raw platform name.

**State of Union — What's Next:**
1. ⚡ **SINGE2 AHK scripts** — 13 files still need Sinden cleanup if Retro Shooter replaces it
2. ⚡ **Air Twister debug** — PC Gun Games crash (2.2s exit)
3. 🔶 **Live hardware validation (H1–H9)** — Carried forward
4. 🌱 **Golden drive sanitization** — Carried forward

---

## 2026-03-18 (Antigravity Session — Self-Healing System Activation, Phases 0D–0H)

**Net Progress**: Fully activated the dormant AI-powered self-healing launch system (Phase 4). Five sub-phases completed: Gemini proxy creation, proxy rewiring, live verification, PID tracking fix, crash detection fix, and remediation visibility. The system now autonomously detects game crashes (<10s exit), queries Gemini for a fix, applies JIT CLI flags, and logs everything to `remediation.jsonl`.

**Key Wins:**
- **Phase 0D — Gemini Proxy Edge Function**: Created `gemini-proxy` Supabase edge function mirroring the `elevenlabs-proxy`/`anthropic-proxy` pattern. Rewired `launch_remediation.py` to call the proxy instead of hitting the Gemini API directly. `GEMINI_API_KEY` now lives only in Supabase secrets.
- **Phase 0E — Live Verification (failed → diagnosed)**: Attempted live test with Daphne game. Discovered the system was structurally sound but PID tracking silently failed.
- **Phase 0F — PID Tracking Fix (5-break chain)**: Found 5 sequential breaks in PID propagation:
  1. `launcher.py:_launch_direct()` discarded PID from `trap_result`
  2. `game.py:LaunchResponse` had no `pid` field
  3. `launcher.py:_try_launch_method()` didn't pass PID to response
  4. `launchbox.py` relied only on unreliable `_best_effort_find_pid()`
  5. `launchbox.py` `plugin_first` fallback path had **zero PID tracking** code
  All 5 fixed. Also added `PYTHONUNBUFFERED=1` to `start_backend.ps1` — solved hidden output buffering issue.
- **Phase 0G — Crash Detection Chain**: PID tracking confirmed working but `attempt_remediation()` never fired. Root cause: wrench emoji `🔧` in `logger.info()` threw `'charmap' codec can't encode character '\U0001f527'` on Windows. The exception was silently caught. Fixed by replacing emoji with ASCII `[FIX]`.
- **Phase 0H — Remediation Visibility**: Added 13 `[GEMINI]` print statements across all code paths in `launch_remediation.py`. Created `_log_remediation_result()` function writing persistent JSONL records to `A:\.aa\logs\remediation.jsonl`. Added confidence threshold print. All JSONL writes wrapped in try/except for safety.
- **Final Smoke Test — FULL SUCCESS**: Pac-Man launched, killed at 5s. Gemini responded with `{"fix_type": "cli_flag", "fix_value": "-verbose", "confidence": 0.6}`. Fix applied. `remediation.jsonl` created with full record.
- **Phase 0 Cleanup**: Removed all 11 `[0G]` temporary diagnostic prints from `game_lifecycle.py`. Added "Self-Healing Launch System (Phase 4)" section to `README.md`. All 5 Python files pass `py_compile`.

**Files Created:**
- `supabase/functions/gemini-proxy/index.ts` — NEW (Supabase edge function)

**Files Modified:**
- `backend/services/launch_remediation.py` — Proxy rewire, emoji fix, [GEMINI] prints, JSONL logging
- `backend/services/game_lifecycle.py` — Diagnostics added then removed (net: unchanged)
- `backend/services/launcher.py` — PID propagation in MAME + Hypseus paths
- `backend/models/game.py` — `pid: Optional[int]` field on `LaunchResponse`
- `backend/routers/launchbox.py` — PID tracking in all 3 launch code paths
- `start_backend.ps1` — `PYTHONUNBUFFERED=1`
- `README.md` — Self-Healing Launch System documentation

**⚠️ GOTCHAS FOR NEXT AGENT:**
- `logger.info()` in `launch_remediation.py` and `game_lifecycle.py` is **INVISIBLE** in `backend.log`. Only `print()` with `flush=True` works. This is a Windows charmap encoding + log handler issue.
- `remediation.jsonl` is written by the NEW `launch_remediation.py`, NOT the old `remediation.py`.
- The `plugin_first` fallback path in `launchbox.py` (~L3430) is the ACTUAL path used for MAME games via LoRa — not `direct_only` or `forced_method`.
- Emoji characters in `print()`/`logger` calls will crash on Windows (charmap codec). Use ASCII only.

**State of Union — What's Next:**
1. ⚡ **Test with genuinely broken game** — Daphne/Supermodel to see real remediation in action
2. ⚡ **`DISABLE_REMEDIATION=1` env var** — Wire this kill switch into `game_lifecycle.py`
3. 🔶 **Fix logger visibility** — Configure file handler with UTF-8 encoding for `launch_remediation` logger
4. 🔶 **Remediation relaunch** — After JIT fix is applied, the system should auto-relaunch the game
5. 🌱 **Fleet-wide remediation dashboard** — Surface `remediation.jsonl` data in the Doc panel

---

## 2026-03-17 (README Import - Launch Spine Reliability)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass. This entry captures README-only 2026-03-17 history that was not clearly present as a standalone ROLLING_LOG entry before README was slimmed.

- Hardened the shared backend launch spine so platform-specific launch behavior no longer fell through to generic LaunchBox fallback when a direct path was required.
- Added dedicated `SINGE2` direct-launch handling keyed from `ApplicationPath` containing `\SINGE2\`, with `SDL_VIDEODRIVER=windows`.
- Added a dedicated `SINGE-HYPSEUS` block so Daphne entries routed through `\SINGE-HYPSEUS\` no longer fell through to `LaunchBox.exe`.
- Added American Laser Games handling so Gun Build `.ahk` launchers resolve through AutoHotkey and `.cue` outliers fail clearly.
- Added `sdq` and `tq` Daphne aliases for `Super Don Quix-ote` and `Thayer's Quest`.
- Fixed gun-platform detection before `normalize_key()` strips `Gun Games`, added Gun Build RetroArch override support, and wired `NES Gun Games` to a Gun Build-safe core path.
- Fixed Sega Model 2 command construction and aligned Sega Model 3/Supermodel launch behavior around the working local runtime contract.
- Verification preserved from README: repeated `py_compile` checks passed for touched launcher/adapter files, live backend launch probes were run through `/api/launchbox/launch/...`, and representative titles including `Asterix - Mansion of the Gods`, `Dragon Trainer`, `Duck Hunt`, and `Baby Boomer` were confirmed through repaired paths.

## 2026-03-16 (README Import - Daphne/Hypseus Laserdisc Fix)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass.

- Fixed a four-layer Daphne/Hypseus launch cascade: DLL path, `-homedir`, absolute framefile paths, and SDL video driver inheritance.
- Added a LoRa direct launch block with `DAPHNE_GAME_MAP` covering 15 game entries and SDL video override behavior.
- Fixed the LaunchBox plugin port from `10099` to `9999`.
- Documented that HD Daphne titles are Additional Apps in LaunchBox and that SINGE2 games filed under Daphne use a separate emulator path.
- Files recorded in README: `A:\Roms\DAPHNE\*.ahk`, `A:\LaunchBox\Data\Emulators.xml`, `A:\LaunchBox\Plugins\ArcadeAssistant\config.json`, and `backend/services/launcher.py`.
- Validation preserved from README: Road Blaster launched from LoRa with video rendering, all 15 framefile paths existed, and all 15 `.ahk` stems matched `DAPHNE_GAME_MAP` keys.
- Follow-ups preserved: spot-check Astron Belt and Dragon's Lair HD, handle SINGE2 separately, and expose HD Additional App titles from LoRa if product scope requires it.

## 2026-03-16 (README Import - Persona Stabilization + Duplication Readiness)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass.

- Stabilized personas and cleaned duplication-readiness issues across the assistant roster.
- Dewey moved closer to backend/state architecture, preserving gateway-overlay behavior while removing frontend-only prompt assumptions.
- Vicky standardized cabinet identity behavior, profile flows, and voice/profile context boundaries.
- Controller Chuck, Gunner, LaunchBox LoRa, ScoreKeeper Sam, and LED Blinky were audited for dead routes, placeholder cabinet IDs, runtime-path issues, and shared sidebar behavior.
- Targeted backend syntax checks passed for scoped Python files touched during that session, and validation notes were preserved in README before being moved here.

## 2026-03-16 (README Import - Wiz + Doc Audits and Targeted Fixes)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass.

- Completed a deep truth audit of Console Wizard and System Health, then applied targeted fixes only where requested.
- Wiz audit confirmed active shared Engineering Bay chat/Gemini path, real hardware-backed detection, emulator health/config checks, and browser Gamepad API capture. Issues identified included sidebar icon encoding, fleet ID fallback leakage, RetroArch mapping payload handling, and modified-health visibility.
- Wiz fixes touched the active panel, gamepad overlay, context assembler, shared Engineering Bay sidebar, console router, and RetroArch config generator for guarded device ID fallback, modified-health attention, and custom mapping/deadzone propagation.
- Doc audit confirmed active `/api/local/health/*` telemetry, shared Engineering Bay sidebar chat, Gemini prompt loading, and auxiliary `/api/doc/*` diagnostics router.
- Doc fixes corrected process payload reading, Doc-only diagnosis-toggle suppression, guarded device ID fallback, Doc context fallback, and `llm_provider` reporting.
- Validation preserved from README: Doc frontend build passed with `npm.cmd run build:frontend`; Wiz and Doc paths were manually traced end-to-end. Python syntax checks were blocked by machine-level Python access errors.

## 2026-03-16 LATE (Antigravity Session — Dewey Chat & News Voice Fix)

**Net Progress**: Fixed Dewey's main chat (400/500 errors from calling anthropic-proxy directly) by migrating to Gemini. Fixed Gaming News chat echo (ref-based guard replaces slow state guard). Added TTS voice output to News Chat via `/api/voice/tts` with Dewey's voice ID. Changed News Chat mic from auto-send to push-to-talk (user reviews transcript before sending).

**Key Wins:**
- **Dewey → Gemini Migration** — Added `call_gemini()` to `SecureAIClient` on A: drive. Switched `dewey.py` chat endpoint + trivia generator from `_call_anthropic` to `_call_gemini`. Dewey now uses `gemini-proxy` edge function.
- **Anthropic Proxy Fix (Defensive)** — `anthropic-proxy` edge function v14 now extracts system messages from `messages[]` and promotes to top-level `system` param. Prevents 400s for any remaining consumers.
- **News Chat Echo Guard** — Replaced React `useState`-based `loading` check with `useRef`-based `sendingRef`. Ref guard is synchronous, so rapid-fire voice sends can't slip past.
- **News Chat TTS** — `useNewsChat.js` now fetches audio from `/api/voice/tts` after each Dewey response. Uses voice ID `t0A4EWIngExKpUqW6AWI`. Plays automatically with `isSpeaking`/`stopSpeaking` controls.
- **Push-to-Talk UX** — Removed `sendMessage(transcript)` auto-fire from mic `onresult`. Now: mic click → speech fills text box → user reviews → user clicks Send. Eliminates garbled partial speech problems.
- **Conversational Prompt** — System prompt updated to prioritize natural greetings over headline-only responses. Added "vary your language" instruction.

**⚠️ GOTCHAS FOR NEXT AGENT:**
- TTS route is mounted at `/api/voice` (NOT `/api/ai`). Full TTS path: `/api/voice/tts`. See `server.js` line 176.
- A: drive has its **own** `dewey.py` and `drive_a_ai_client.py` in `A:\Arcade Assistant Local\backend\`. These have the actual `/chat` endpoint. C: drive versions are different.

**Files Modified:**
- `A:\Arcade Assistant Local\backend\services\drive_a_ai_client.py` — `call_gemini()` method added
- `A:\Arcade Assistant Local\backend\routers\dewey.py` — Chat + trivia switched to Gemini
- `supabase/functions/anthropic-proxy/index.ts` — System message handling (v14)
- `frontend/src/panels/dewey/news/useNewsChat.js` — Echo guard, TTS, push-to-talk, prompt

**State of Union — What's Next:**
1. ⚡ **Full retest after restart** — User will restart Arcade Assistant tomorrow; verify News Chat voice + push-to-talk end-to-end
2. 🔶 **Live hardware validation (H1–H9)** — Carried forward
3. 🔶 **Device ID mismatch fix** — Carried forward
4. 🌱 **ElevenLabs key replacement** — Carried forward

---

## 2026-03-15 (README Import - V1 Closeout)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass.

- Completed V1 closeout work around marquee completion, ScoreKeeper Sam operational awareness, cabinet identity hardening, and final backend wiring.
- Marquee system was unified across backend router, content manager, and desktop renderer; generic game start/stop pushed marquee state; idle display honored configured idle media; preview state flowed through `scripts/marquee_display.py`; and a single-instance `.aa/marquee.lock` guard plus boot orchestration were added.
- ScoreKeeper Sam gained `prompts/sam_knowledge.md`, live top-score banner data, and `GET /api/local/scorekeeper/top-score` with Supabase-first lookup and local `scores.jsonl` fallback.
- Diagnostics and cabinet identity work added per-device latency support and idempotent first-boot `AA_DEVICE_ID` generation from `.aa/device_id.txt`.
- Engineering Bay and LED wiring moved Gunner scan to real backend results, kept Chuck on the shared sidebar, registered LED arbiter fire callbacks, and made Vicky voice acknowledgement trigger a brief VOICE-priority LED flash.
- Remote update and rollback pipeline work was completed behind `AA_UPDATES_ENABLED`.
- Validation preserved from README: frontend build passed, and targeted backend tests covered Doc diagnostics, cabinet identity provisioning, marquee/parser syntax, LED translator coverage, and update assistant pipeline.

## 2026-03-14 (README Import - Sprint 1/2 Production Consistency)

**Net Progress**: Preserved from the former README session-history section during the 2026-04-29 documentation hygiene pass.

- Sprint 1 completed Doc diagnostics router coverage for `GET /api/doc/bio`, `GET /api/doc/vitals`, `GET /api/doc/alerts`, and `WS /api/doc/ws/events`.
- `/vitals` returned the full contract with defensive null-on-failure handling and exported `broadcast_health_event()` support.
- Added `scripts/generate_device_id.py` for idempotent UUID4 generation and persistence.
- Gunner hardening replaced mock fallback cards with a real empty state, mapped backend device objects into `DeviceCard` display shape, and restricted `MockDetector` to `ENVIRONMENT=dev` plus `AA_USE_MOCK_GUNNER=true`.
- Sprint 2 confirmed Chuck still rendered the active `EngineeringBaySidebar` with Chat Mode and Diagnosis Mode intact.
- LEDBlinky genre-aware animation path was completed with an arbiter fire callback, production genre codes, and `idle_pulse`, `breathe`, and `knight_rider` support.
- `updates.py` Phase 0 TODO stubs were replaced with a staged update pipeline and `.aa/logs/updates.log` logging.
- Validation preserved from README: frontend build passed with `npm run build:frontend`, and Doc diagnostics backend tests passed.

## 2026-03-14 LATE (Antigravity Session — Doc Panel Chat & Telemetry)


**Key Wins:**
- **`docContextAssembler.js`** — NEW. Fetches live health data from `/api/local/health/*` and packages it for Doc's AI chat context. 3-tier architecture matching Chuck's pattern.
- **Diagnostic Mode Toggle** — Removed `diagPermanent: true` from `DOC_PERSONA` so Chat ↔ DIAG toggle renders properly.
- **TTS Cutoff on Drawer Close** — Panel-level `useEffect` with `prevChatOpenRef` calls `stopSpeaking()` when drawer closes. Avoids passing `isOpen`/`onClose` to sidebar (which caused CSS conflicts and double close buttons).
- **Telemetry Pipeline Verified** — `psutil 7.2.2` installed, gateway TTS endpoint confirmed (200 OK, 15KB audio), live CPU/memory readings confirmed accurate.

**Files Created:**
- `frontend/src/panels/system-health/docContextAssembler.js` — NEW
- `logs/2026-03-14.md` — NEW

**Files Modified:**
- `frontend/src/panels/system-health/SystemHealthPanel.jsx` — `DOC_PERSONA` fix, `contextAssembler` wired, TTS cutoff added

**State of Union — What's Next:**
1. ⚡ **Test Doc diagnostic mode end-to-end** — Hands-free voice interaction with live health context
2. 🔶 **Replace placeholder FPS/latency/display data** — Requires game-level hooks per emulator
3. 🔶 **Verify contextAssembler on other panels** — Ensure Gunner, Wiz, etc. also have proper context wired

---


## 2026-03-12 EVE (Antigravity Session — RAG Emulator Knowledge Pipeline)

**Net Progress**: First two emulator RAG knowledge files created and verified — Sega Model 2 and Redream (Dreamcast). RAGSlicer infrastructure built by Codex (220 lines, 7 tests, dual-directory lookup, UTF-8 BOM support). Established a repeatable cross-validation pipeline: scan codebase → receive Gem → cross-validate → synthesize tagged `.md` → verify via RAGSlicer. Pipeline proven: Model 2 took ~90min (first-of-kind, included infra build), Redream took ~4min (template reuse).

**Key Wins:**
- **RAGSlicer Infrastructure (Codex)**: `backend/services/rag_slicer.py` (220 lines) — resolves knowledge in order: `.aa/state/knowledge_base/` first, then repo `prompts/`. Exposes `get_section()` and `get_persona_slice()`. `backend/tests/test_rag_slicer.py` — 7 tests, all passing.
- **Sega Model 2 Knowledge File**: `prompts/sega_model_2.md` (130 lines, 6 tagged sections: CONTROLLER_CONFIG, GUN_CONFIG, LAUNCH_PROTOCOL, ROUTING_VOCAB, TROUBLESHOOTING, DIP_SWITCHES). Cross-validation found 4 nuances: dual exe names (EMULATOR.EXE vs emulator_multicpu.exe), gun build path separation, missing Gem details on JoyButton mapping rules, launchers.json vs emulator_paths.json inconsistency.
- **Redream Knowledge File**: `prompts/redream.md` (153 lines, 8 tagged sections: CONTROLLER_CONFIG, GUN_CONFIG, LAUNCH_PROTOCOL, ROUTING_VOCAB, SCORE_TRACKING, VOICE_VOCABULARY, LED_PROFILE, HEALTH_CHECK). Cross-validation found 5 nuances: missing Dreamcast Indies/Gun Games platforms, missing feature gates, save state hotkeys F5/F8, no pause toggle endpoint, Flycast routing boundary.
- **Pipeline Optimization**: For future emulators, Antigravity scans + validates, then hands synthesis off to Codex to preserve context window budget for more cross-validation cycles per session.

**Files Created/Modified:**
- `backend/services/rag_slicer.py` — NEW (Codex)
- `backend/tests/test_rag_slicer.py` — NEW (Codex)
- `prompts/sega_model_2.md` — NEW (Codex + Antigravity cross-validation)
- `prompts/redream.md` — NEW (Antigravity)
- `logs/2026-03-12-model2-rag.md` — NEW (local task summary)

**State of Union — What's Next (Priority Order):**
1. ⚡ **More emulator RAG files** — Pipeline proven; next candidates: MAME (highest ROI), Supermodel, PCSX2, TeknoParrot
2. ⚡ **Codex handoff optimization** — Future emulator writes delegated to Codex to keep Antigravity context lean
3. 🔶 **NotebookLM upload** — Deferred (MCP server unreliable this session). Knowledge files should be uploaded when available
4. 🔶 **Live hardware validation (H1–H9)** — Carried forward
5. 🌱 **Supabase Service Role Key + Device ID mismatch** — Carried forward

---

## 2026-03-12 PM (Antigravity Session — Emulator Audit + Dual-Build Pathing + RAG Context Map)

**Net Progress**: Full emulator registry audit (55 LaunchBox entries, 28 Gun Build folders, 13 duplicate families). Designed and tasked Codex with two foundational architectural changes: (1) Emulator Dual-Build deterministic pathing — `EmulatorPaths` class with 68 named accessors + `emulator_context.py` "Path IS the Signal" resolver, (2) RAG Context Map — `rag_slicer.py` per-emulator section slicer + Gun Wall enforcement in Chuck and Gunner prompts.

**Key Wins:**
- **Emulator Registry Audit**: Inventoried all 55 LaunchBox-registered emulators and all 28 Gun Build folders. Identified 13 duplicate families (RetroArch ×6, Dolphin ×6, MAME ×5, TeknoParrot ×4, PCSX2 ×3, Demul ×3). Flagged 3 issues: Demul/Demul Arcade identical paths, PCSX2/PCSX2-Controller same exe, "Ryujink" typo. Confirmed most duplicates are intentional (panel vs gamepad vs gun input configs).
- **Platform Mapping Analysis**: 267 total platform-to-emulator mappings analyzed. RetroArch dominates (73+56+55 platforms across 3 builds). Every classic console has 3 RetroArch builds mapped.
- **Codex Handoff #1 — Dual-Build Pathing**: `EmulatorPaths` class with `_PANEL_ROOT` and `_GUN_ROOT` trees, 40 panel/gamepad accessors + 28 gun accessors, `all_executables()` health check dict, `validate()` method. New `emulator_context.py` with `infer_input_context()` — `Gun Build\` → lightgun, `Gamepad|Joystick|Controller` → gamepad, else → arcade_panel.
- **Codex Handoff #2 — RAG Context Map**: `RAGSlicer` class for extracting persona-specific `## TAG` sections from per-emulator master markdown files. Routing table: chuck→CONTROLLER_CONFIG, gunner→GUN_CONFIG, dewey→ROUTING_VOCAB, etc. Gun Wall enforcement added to `controller_chuck.prompt` and `gunner.prompt` DIAGNOSIS sections — explicit cross-domain refusal language.
- **Protocol Clarification**: Codex does not have NotebookLM access — all future Codex handoffs omit NotebookLM steps.

**Codex Handoffs Dispatched (awaiting execution):**
1. `backend/constants/a_drive_paths.py` — Append `EmulatorPaths` class (68 accessors)
2. `backend/services/emulator_context.py` — NEW (path-based input context resolver)
3. `backend/services/rag_slicer.py` — NEW (RAG section slicer)
4. `prompts/controller_chuck.prompt` — MODIFY (Gun Wall insertion)
5. `prompts/gunner.prompt` — MODIFY (Controller Wall insertion)

**State of Union — What's Next (Priority Order):**
1. ⚡ **Codex executes Handoff #1 + #2** — 5 files, both under HITL threshold
2. ⚡ **RAG system innovation** — User has an innovative idea for the rack system architecture (next session)
3. 🔶 **Emulator knowledge files** — Build master `.md` per emulator with `## TAG` sections for the RAG slicer
4. 🔶 **Live hardware validation (H1–H9)** — Carried forward
5. 🌱 **Supabase Service Role Key + Device ID mismatch** — Carried forward

---

## 2026-03-12 (Antigravity Session — Codex Duplication-Readiness Audit)

**Net Progress**: Full Round 2 audit of Codex's duplication-readiness implementation. All 13 files verified line-by-line. 6/6 py_compile passed, 2/2 node --check passed. README updated with Duplication-Readiness Master Checklist — 18 code-complete items, 9 hardware-validation items, 4 separate-effort items. Closed 4 stale blockers in Known Issues table.

**Key Wins:**
- **13-File Audit — All Verified**: `cabinet_identity.py`, `startup_manager.py`, `system.py`, `bootstrap_local_cabinet.py`, `start-aa.bat`, `server.js`, `cabinetIdentity.js`, `prepare_golden_image.bat`, `clean_for_clone.bat`, `blinky/__init__.py`, `main.cjs`, `test_cabinet_provisioning.py`, `spa_shell.spec.js`.
- **Identity Chain Verified**: UUID generation on first boot → `.aa/device_id.txt` → `.aa/cabinet_manifest.json` → `os.environ` runtime sync. Resolution: file → manifest → env fallback, consistent across Python and Node.
- **Serve-Only Boot Verified**: `start-aa.bat` uses `%~d0` for drive auto-detect, runs `bootstrap_local_cabinet.py`, checks `frontend/dist/index.html`, no build step.
- **SPA Shell Cache-Busting Verified**: `sendSpaShell()` re-reads `index.html` per request, injects `window.AA_DEVICE_ID`, sets `no-store` + `X-AA-SPA-Build`, `express.static` uses `index: false`.
- **Golden Image Pipeline Verified**: `prepare_golden_image.bat` wipes old dist, runs clean build, extracts + verifies hash. `clean_for_clone.bat` preserves dist/node_modules/manifest, sanitizes `.env` labels.
- **Blinky Lazy Verified**: Pure `__getattr__` via `importlib.import_module` — zero hardware access at import.
- **README Duplication Master Checklist Added**: Comprehensive tracking of what's code-complete (18 items), what needs hardware validation (9 items: H1–H9), and what's separate effort (4 items: S1–S4).
- **4 Stale Blockers Closed**: Gateway stale `index.html`, blinky eager imports, Dewey News Chat, TTS echo on exit.

**Files Modified:**
- `A:\Arcade Assistant Local\README.md` — MODIFIED (header date, closed Known Issues, added Duplication-Readiness Master Checklist, appended session catalog)
- `A:\Arcade Assistant Local\ROLLING_LOG.md` — MODIFIED (new session entry)

**State of Union — What's Next (Priority Order):**
1. **H1: Clone Simulation** — Core smoke test: delete `.aa/device_id.txt` + `.aa/cabinet_manifest.json`, reboot, verify new UUID + current frontend
2. **H2–H9: Live Hardware Validation** — LoRa, Hypseus, Gamepad, F9 overlay, Wiz, Vicky, Sam, Chuck
3. **S1: Supabase Service Role Key** — Decide sanitization strategy for golden image
4. **S2: Device ID Mismatch** — Fix `.env` vs Supabase registration
5. **S3: ElevenLabs Key** — Replace placeholder

---

## 2026-03-11 (Antigravity Session — Multi-Agent Orchestration)

**Net Progress**: ScoreKeeper Sam pipeline hardened (6 fixes, 5 tests). Controller Wizard preference capture implemented (backend + frontend). Daphne/Hypseus AHK parser hardened (5 fixes, 5 tests). Minor UI cleanups (MAP CONTROLS button removal, 8BitDo Pro 2 asset replacement). Multi-agent workflow: Antigravity as Lead Architect, Claude Code for audits, Codex for implementation, GPT for pre-audit.

**Key Wins:**
- **ScoreKeeper Sam Pipeline (6 Fixes)**: AA launch tracking, crash-exit explicit `failed` outcomes, dual-exit dedup (PID + plugin can't both score), atomic file writes (temp+rename), startup cleanup for stale sessions >24h, Lua watcher fallback when hiscore fails. 5 tests pass.
- **Controller Wizard Preference Capture**: Added `GET/POST /api/local/console/gamepad/preferences` backend endpoints. Frontend auto-saves 16-button mappings + deadzone + calibration to `A:/.aa/state/controller/gamepad_preferences.json` on wizard complete. Loads saved preferences on mount for profile pre-selection. `RetroArchConfigRequest` model updated with `mappings` and `deadzone` fields.
- **Daphne/Hypseus Parser Hardening (5 Fixes)**: `.exe` fallback now works for both absolute and relative paths. Manifest + `shutil.which()` fallback for bare executable names. Comma-safe AHK `Run` command extraction. Structured parse-failure debug logging. Dead `daphne_adapter.py` stub replaced with documented re-export. 5 tests pass.
- **MAP CONTROLS Button Removed**: Removed from Controller Chuck's panel (import, state, button, overlay render — 4 clean cuts). Functionality now lives in Controller Wizard.
- **8BitDo Pro 2 Asset Replaced**: Generated correct compact rounded form factor matching real 8BitDo Ultimate shape (not Xbox-style).

**Files Created:**
- `backend/tests/test_daphne_hypseus.py` — NEW (5 test cases for AHK parser edge cases)

**Files Modified:**
- `backend/routers/console.py` — MODIFIED (+107 lines: gamepad preference save/load endpoints)
- `backend/services/adapters/direct_app_adapter.py` — MODIFIED (parser hardening: .exe fallback, manifest fallback, comma-safe extraction, structured logging)
- `backend/services/adapters/daphne_adapter.py` — MODIFIED (stub → documented re-export)
- `backend/routers/aa_launch.py` — MODIFIED (AA launch score tracking integration)
- `backend/services/game_lifecycle.py` — MODIFIED (crash-exit outcomes, Lua fallback)
- `backend/routers/game_lifecycle.py` — MODIFIED (dual-exit dedup)
- `backend/services/score_tracking.py` — MODIFIED (atomic writes, startup cleanup)
- `backend/tests/test_score_tracking.py` — MODIFIED (5 test cases)
- `frontend/src/panels/console-wizard/GamepadSetupOverlay.jsx` — MODIFIED (preference load/save wiring)
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` — MODIFIED (MAP CONTROLS removal)
- `frontend/public/assets/controllers/8bitdo_pro_2.png` — MODIFIED (replacement asset)

**Open Follow-ups:**
- Device ID mismatch fix (`.env` vs Supabase)
- Golden drive sanitization script
- SVG hotspot coordinate tuning
- Live cabinet testing: Sam pipeline, Daphne/Hypseus launchers, gamepad wizard, F9/Dewey overlay

## 2026-03-08/09 | Dewey Stabilization + LaunchBox LoRa Hardening + Hypseus Migration + Panel Extraction

**Net Progress**: Dewey voice/overlay behavior stabilized. LaunchBox LoRa panel received a full code audit (8,860 lines across 4 layers), followed by a 15-item punch list â€” all 15 resolved. Panel decomposed from 2,635 lines to 1,966 lines via hook/component extraction. Hypseus migration path implemented for Daphne launchers. Build verified clean throughout.

**Key Wins:**
- **Dewey Overlay Routing**: Overlay mode now routes directly to Dewey (`/assistants?agent=dewey&mode=overlay`) instead of Home. Singleton behavior in Electron prevents duplicate instances.
- **F9 Hotkey Hardening**: Debounce + dual trigger paths (Electron global shortcut + backend hotkey WebSocket fallback). Overlay-allowed process detection expanded to include `BigBox.exe` and `LaunchBox.exe`.
- **Dewey Voice Stability**: Resolved ElevenLabs loop/replay behavior. Microphone interruption now overrides long assistant playback. Responses tuned shorter.
- **Dewey Handoff UX**: Chip handoff flow supports compact-to-fullscreen transition. Overlay close/exit control flow hardened.
- **LaunchBox LoRa Full Audit** (conducted by AI-Hub agent): Audited all 4 layers â€” `LaunchBoxPanel.jsx` (2,635 lines), `launchbox.py` router (3,978 lines, 111 functions), `launcher.py` service (1,587 lines, 3-tier fallback), `launchbox_parser.py` (660 lines). Identified 15 improvement items.
- **15-Item Punch List â€” All Complete**:
  - #1: `LaunchBoxErrorBoundary.jsx` created (39 lines, `getDerivedStateFromError` + Reload button)
  - #2: Encoding artifacts (`dY"?`) replaced with proper emoji
  - #3: Dead `mockGames` array removed (~50 lines)
  - #9: Duplicate `sendMessage`/`sendMessageWithText` merged into single `sendChatMessage(text, {speakResponse})`
  - #10: `resolveAndLaunch` double-spacing cleaned
  - #11: `isSupportedPlatform` improved â€” now rejects `pinball fx` and `flash` platforms
  - #12: Sort options expanded from 2 to 5 (Title, Year, Platform, Last Played, Most Played)
  - #13: Visual LoRa state indicator added (status pill: Ready/Listening/Thinking/Launching + lock warning + processing hint)
  - #14: `displayName` added to `ChatMessage` and `GameCard` memo components
- **Structural Extraction Pass (Items #4â€“#8)**:
  - `hooks/useVoiceRecording.js` (380 lines) â€” Web Speech API, MediaRecorder, WebSocket, VAD
  - `hooks/useLaunchLock.js` (45 lines) â€” localStorage cross-tab lock
  - `hooks/usePluginHealth.js` (61 lines) â€” Plugin health check with 30s cache
  - `components/LoraChatDrawer.jsx` (110 lines) â€” Sliding chat panel
  - `components/ShaderPreviewModal.jsx` (57 lines) â€” Shader diff viewer dialog
- **Hypseus Migration**: For Daphne/Laserdisc `.ahk` wrappers that call `daphne.exe`, backend now routes to `hypseus.exe` directly. Singe-oriented wrappers remain on AHK path. Verified: BadLands â†’ Hypseus direct, Cliff Hanger HD â†’ AHK/Singe (as intended).
- **AHK Relaunch Guard**: Cooldown guard added to prevent duplicate-script instance popups on rapid repeat launch.

**Files Created:**
- `frontend/src/panels/launchbox/LaunchBoxErrorBoundary.jsx` â€” NEW
- `frontend/src/panels/launchbox/hooks/useVoiceRecording.js` â€” NEW
- `frontend/src/panels/launchbox/hooks/useLaunchLock.js` â€” NEW
- `frontend/src/panels/launchbox/hooks/usePluginHealth.js` â€” NEW
- `frontend/src/panels/launchbox/components/LoraChatDrawer.jsx` â€” NEW
- `frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx` â€” NEW

**Files Modified:**
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` â€” MODIFIED (2,635â†’1,966 lines, all extractions wired)
- `frontend/src/panels/launchbox/launchbox.css` â€” MODIFIED (status pill + input row styles)
- `frontend/src/panels/dewey/DeweyPanel.jsx` â€” MODIFIED (voice stability, overlay routing)
- `frontend/electron/main.cjs` â€” MODIFIED (F9 hardening, singleton overlay)
- `backend/routers/hotkey.py` â€” MODIFIED (WebSocket fallback)
- `backend/services/hotkey_manager.py` â€” MODIFIED (idempotent callbacks)
- `backend/services/activity_guard.py` â€” MODIFIED (overlay lifecycle)
- `backend/routers/launchbox.py` â€” MODIFIED (Hypseus routing, AHK guard)
- `backend/services/adapters/direct_app_adapter.py` â€” MODIFIED (Hypseus migration)

**LaunchBox Panel Final Structure:**
```
launchbox/
â”œâ”€â”€ components/
â”‚   â”œâ”€â”€ LoraChatDrawer.jsx          (110 lines)
â”‚   â””â”€â”€ ShaderPreviewModal.jsx      (57 lines)
â”œâ”€â”€ hooks/
â”‚   â”œâ”€â”€ useLaunchLock.js            (45 lines)
â”‚   â”œâ”€â”€ usePluginHealth.js          (61 lines)
â”‚   â””â”€â”€ useVoiceRecording.js        (380 lines)
â”œâ”€â”€ LaunchBoxPanel.jsx              (1,966 lines â€” orchestrator)
â”œâ”€â”€ LaunchBoxErrorBoundary.jsx      (39 lines)
â”œâ”€â”€ launchbox.css                   (2,087 lines)
â””â”€â”€ ContentDisplayManager.jsx
```

**State of Union â€” What's Next (Priority Order):**
1. âš¡ **Validate F9 overlay** â€” End-to-end test inside true Big Box fullscreen on basement hardware
2. âš¡ **Hypseus smoke test** â€” Confirm Daphne titles launch correctly via Hypseus on real hardware
3. ðŸ”¶ **LED Blinky depth pass** â€” Primary queued panel work
4. ðŸ”¶ **Gunner logic audit** â€” Pending after LED Blinky
5. ðŸ”¶ **Doc telemetry expansion** â€” System health panel enrichment
6. ðŸŒ± **LaunchBox LoRa visual polish** â€” Icon/readability consistency pass

---

## 2026-03-07 | Dewey Chat Sidebar + Gateway AI Fallback + Jules Integration

**Net Progress**: Integrated Jules's Dewey fixes (chat button removal + TTS echo cleanup). Discovered persistent browser caching issue that prevents new frontend builds from loading. Rebuilt a complete News Chat sidebar stack (Gemini-backed). Made gateway `/api/ai/chat` lenient for legacy clients and added auto-fallback from Claude to Gemini when provider fails at runtime.

**Key Wins:**
- **Jules Cherry-pick** (`6a93660` â†’ `817e8e7`): Merged Jules's "Remove Chat with Dewey button and fix TTS echo on exit" commit. Deleted 3 dead files (`NewsChatSidebar.jsx`, `.css`, `useNewsChat.js`), cleaned `DeweyPanel.jsx` and `GamingNews.css`. 894 lines removed.
- **News Chat Sidebar V2** (`6a303ec`): Rebuilt complete chat stack â€” `useNewsChat.js` (Gemini via `/api/ai/chat`, Web Speech API mic, auto-send), `NewsChatSidebar.jsx` (slide-in panel), `NewsChatSidebar.css` (dark theme + indigo accents). Wired into `GamingNews.jsx` with `chatOpen` state and `.chat-btn` CSS.
- **Gateway API Shim** (`a3a44f9`): Made `/api/ai/chat` in `gateway/routes/ai.js` lenient â€” `x-scope` header optional, accepts both `message` (string) and `messages[]` (array), picks up `systemPrompt` as fallback for `system`.
- **Auto-Fallback to Gemini** (`22e7f09`): Provider dispatch now wrapped in try-catch. If Claude/GPT fails at runtime (e.g., model 404), auto-retries with Gemini. This protects every panel's chat from provider outages.
- **Field Name Fix** (`5a97547`): News chat system prompt fixed from `.description` to `.summary` (matching actual headline object shape from RSS feeds).

**Struggles & Unresolved:**
- **ðŸ”´ Gateway Serves Stale `index.html`**: The #1 blocker. Despite deleting `dist/`, rebuilding with new content hashes, and restarting the gateway, the browser loads OLD JavaScript bundles. The disk has `index-528fec9f.js` â†’ `Assistants-81fd34ca.js` but the browser loads `index-77e85326.js` â†’ `Assistants-4d0f57a2.js`. Clearing browser cache, incognito, and different browsers did NOT fix it. Root cause is likely in how `express.static()` serves or caches `index.html` in `gateway/server.js`.
- **Cached Claude Request**: The old cached frontend sends `provider: "claude"` but `claude-3-5-haiku-20241022` returns 404. Gateway fallback to Gemini was added but could not be verified end-to-end due to the stale `index.html` issue above.

**Files Created:**
- `frontend/src/panels/dewey/news/useNewsChat.js` â€” NEW (Gemini chat hook + Web Speech mic)
- `frontend/src/panels/dewey/news/NewsChatSidebar.jsx` â€” NEW (slide-in chat panel)
- `frontend/src/panels/dewey/news/NewsChatSidebar.css` â€” NEW (dark theme styling)

**Files Modified:**
- `gateway/routes/ai.js` â€” MODIFIED (lenient params, auto-fallback to Gemini)
- `frontend/src/panels/dewey/news/GamingNews.jsx` â€” MODIFIED (chat button + sidebar wiring)
- `frontend/src/panels/dewey/news/GamingNews.css` â€” MODIFIED (`.chat-btn` styles)
- `frontend/src/panels/dewey/DeweyPanel.jsx` â€” MODIFIED (TTS cleanup on unmount via Jules)

**Commits**: `817e8e7` (Jules cherry-pick) â†’ `6a303ec` (news chat V2) â†’ `6171861` (API fix + mic) â†’ `5a97547` (.summary fix) â†’ `a3a44f9` (lenient API) â†’ `22e7f09` (Gemini fallback)

**State of Union â€” What's Next (Priority Order):**
1. ðŸ”´ **Gateway stale `index.html` investigation** â€” Inspect `express.static()` config in `gateway/server.js`. Determine why the gateway serves an old `index.html` after rebuild + restart. This blocks ALL frontend changes.
2. ðŸŸ¡ **Verify TTS echo fix** â€” Once browser loads new code, confirm `speechSynthesis.cancel()` fires on Dewey unmount.
3. ðŸŸ¡ **Verify News Chat works end-to-end** â€” Once new JS loads, confirm Gemini responds with headline context.
4. ðŸŸ¡ **Verify Gemini auto-fallback** â€” Test that old cached clients get real responses via the fallback path.

---

**Net Progress**: Built comprehensive Controller Chuck RAG knowledge base (`chuck_knowledge.md` â†’ 770+ lines, 16 sections). Integrated a "Gem Second Opinion" from a parallel AI model for deeper troubleshooting protocols. Closed three V1 blockers: B2 (HttpBridge outbound), B4 (Voice Hardware Unlock), B5 (Genre LED Logic). Built Console Wizard RAG knowledge base (`wiz_knowledge.md` â†’ 500+ lines, 16 sections) focused on customer-facing "wow" fix flows. Enhanced Wiz prompt with Rapid Fix Protocol and customer-first rules. Built **LED Priority Arbiter** â€” circuit breaker preventing LED state conflicts between game animations and Vicky voice commands.

**Key Wins:**
- **`chuck_knowledge.md`** (770+ lines, 16 sections): Full RAG knowledge base covering Sacred Numbering, emulator config paths, encoder boards (I-PAC/Brook/Xin-Mo/Zero Delay), input testing tools, recovery procedures, and the Golden Drive onboarding workflow.
- **Gem Integration â€” Cross-Emulator Translation Table**: Full Button 1-8 mapping across MAME (`P1_BUTTON1-8`), RetroArch (`B/A/Y/X/L1/R1/L2/R2`), and TeknoParrot (`<ButtonX>` XML tags).
- **Gem Integration â€” Puppeteer Protocol**: Complete spec: 4 commands (`QUIT_KEY`, `SAVE_STATE`, `LOAD_STATE`, `RUNAHEAD_TOGGLE`), safe shutdown sequence (`SAVE_STATE â†’ 100ms â†’ QUIT_KEY`), zombie recovery (force-kill PID + NVRAM restore from `.aa/backups/`).
- **Gem Integration â€” Field Failure Scenarios ("2 AM Calls")**: 5 real-world failure scenarios with step-by-step resolutions: buttons swapped, Vicky silent, scores not updating, lights stuck, black screen.
- **Gem Integration â€” Hardware Failure Modes**: LED HID pipe simultaneity, INI vs XML corruption, encoder mode shifting, Vulkan/GL shader cross-loading.
- **LED Priority Arbiter** (`led_priority_arbiter.py` â€” 250 lines): Circuit breaker pattern with priority stack (VOICE > GAME > ATTRACT > IDLE). Vicky always overrides game animations, resumes on release. Includes 300ms scroll throttle to prevent HID buffer overflow during rapid LaunchBox browsing. Wired into `game_lifecycle.py` (claim/release on game start/stop) and `voice/service.py` (claim/release around LED writes).
- **B2 Fix (`HttpBridge.cs`)**: Added `NotifyBackendGameStart()` â€” fire-and-forget POST to `localhost:8000/api/game/start` after `PlayGame()`. Bridge now talks outbound.
- **B4 Fix (`voice/service.py`)**: Codebase was 90% done already (real HID calls, DI wiring in `voice.py` router). Added `_sync_led_state()` â€” mirrors LED state to Supabase `led_states` table for fleet visibility.
- **B5 Fix (`game_lifecycle.py`)**: Added `GENRE_ANIMATION_MAP` â€” 8 distinct LEDBlinky animation codes per genre (Fighting=strobe, Racing=chase, Shooter=pulse, etc.) + `get_animation_for_game(tags)` function.

**Files Created/Modified:**
- `prompts/chuck_knowledge.md` â€” MODIFIED (770+ lines, 16 sections, Gem integration)
- `prompts/wiz_knowledge.md` â€” NEW (500+ lines, 16 sections, customer-facing wow flows)
- `prompts/controller_wizard.prompt` â€” MODIFIED (customer-first rules, Rapid Fix Protocol)
- `frontend/src/panels/console-wizard/wizContextAssembler.js` â€” MODIFIED (Chuck sync status, expanded actions)
- `frontend/src/panels/console-wizard/wizChips.js` â€” MODIFIED (6 chips: Fix My Buttons, Sync from Chuck, etc.)
- `plugin/src/Bridge/HttpBridge.cs` â€” MODIFIED (B2: outbound POST + HttpClient)
- `backend/services/game_lifecycle.py` â€” MODIFIED (B5: GENRE_ANIMATION_MAP)
- `backend/services/voice/service.py` â€” MODIFIED (B4: _sync_led_state to Supabase)

**Blocker Scorecard:**
- B2 (HttpBridge outbound POST) â†’ âœ… DONE
- B4 (Voice Hardware Unlock) â†’ âœ… DONE
- B5 (Genre LED Animation Map) â†’ âœ… DONE

**State of Union â€” What's Next (Priority Order):**
1. âš¡ **Console Wizard panel** â€” Next session target
2. âš¡ **LED Blinky news** â€” User has new info to share
3. ðŸ”¶ **B6/B7 Wake Word & TTS Dropping** â€” Voice panel fixes
4. ðŸ”¶ **Handoff Protocol URL standard** â€” Inter-panel communication
5. ðŸŒ± **F9 Overlay Z-Index** â€” Electron `setAlwaysOnTop`
6. ðŸŒ± **Genre differentiation codes** â€” Wire `GENRE_ANIMATION_MAP` into `game_lifecycle` pipeline

### ðŸ§  AGENT NOTES: Panel Chat Sidebar Blueprint (The Proven Recipe)

**This is the canonical pattern for adding a perfect chat window to ANY panel, including Diagnosis Mode. Follow this exactly â€” it is battle-tested on Chuck, Wiz, Vicky, Blinky, Gunner, and Doc.**

#### Step 1 â€” Persona Config Object (in the panel's JSX file)
```js
const PERSONA = {
  id: 'chuck',           // matches backend persona routing
  name: 'Controller Chuck',
  accent: '#FBBF24',     // CSS accent color (amber/green/purple/cyan/red/orange)
  glow: 'rgba(251,191,36,0.3)',
  icon: 'ðŸ•¹ï¸',
  voiceProfile: 'chuck', // maps to CHUCK_VOICE_ID in .env â†’ TTS router
};
```

#### Step 2 â€” Layout Wrapper (panel JSX)
Wrap the panel's main content + sidebar in a flex container:
```jsx
<div className="eb-layout">
  <div className="panel-main-content">...</div>
  <EngineeringBaySidebar persona={PERSONA} contextAssembler={assembler} />
</div>
```
CSS: `.eb-layout { display: flex; height: 100vh; }` â€” panel fills left, sidebar sticks right.

#### Step 3 â€” Context Assembler (new file: `{persona}ContextAssembler.js`)
Parallel-fetches real hardware data for the AI. Must stay **under 1500 tokens**. Three tiers:
- **Tier 1 (always)**: timestamp, hardware status, active session
- **Tier 2 (conditional)**: active profile, current mapping, error states
- **Tier 3 (static)**: domain rules, sacred laws, available tools

#### Step 4 â€” Suggestion Chips (new file: `{persona}Chips.js`)
Array of 4-6 pre-built prompts specific to the persona's domain. Each chip pre-fills and auto-sends.

#### Step 5 â€” Backend Prompt File (`prompts/{persona}.prompt`)
Split with `---DIAGNOSIS---` delimiter:
- **Top half** = Chat Mode (read-only, conversational, suggests escalation)
- **Bottom half** = Diagnosis Mode (config-writing, action blocks, scope-locked)
Exception: Doc is always in diagnosis mode (no delimiter needed).

#### Step 6 â€” Backend AI Service (`services/{persona}/ai.py` or shared `engineering_bay/ai.py`)
- `_resolve_prompt()` reads `isDiagnosisMode` from `extra_context`
- Splits prompt on `---DIAGNOSIS---`, caches both variants
- Uses Gemini 2.5 Flash via `gemini-proxy` edge function

#### Step 7 â€” Shared Components (already built in `panels/_kit/`)
These are **done** â€” just import them:
| Component | File | What it does |
|-----------|------|-------------|
| `EngineeringBaySidebar` | `_kit/EngineeringBaySidebar.jsx` | The entire sidebar: KITT scanner, chat, mic, chips, diagnosis toggle |
| `DiagnosisToggle` | `controller/DiagnosisToggle.jsx` | Amber pill toggle |
| `ContextChips` | `controller/ContextChips.jsx` | Horizontal scrollable chip bar |
| `MicButton` | `controller/MicButton.jsx` | Push-to-talk with Web Speech API |
| `ExecutionCard` | `controller/ExecutionCard.jsx` | `[EXECUTE] [CANCEL]` gate for config writes |
| `useDiagnosisMode` | `hooks/useDiagnosisMode.js` | Toggle lifecycle, TTS greeting, 5-min timeout, context refresh |

#### Persona Color Palette (locked)
| Persona | Accent | CSS var |
|---------|--------|---------|
| Chuck | `#FBBF24` (amber) | `--eb-accent` |
| Wiz | `#22C55E` (green) | `--eb-accent` |
| Vicky | `#A855F7` (purple) | `--eb-accent` |
| Blinky | `#06B6D4` (cyan) | `--eb-accent` |
| Gunner | `#EF4444` (red) | `--eb-accent` |
| Doc | `#F97316` (orange) | `--eb-accent` |

#### DI Wiring (already done in `routers/voice.py` â€” follow this pattern)
```python
def get_voice_service() -> VoiceService:
    from ..services.led_hardware import LEDHardwareService
    led_hw = LEDHardwareService()  # Singleton
    supabase = get_supabase_client()  # Optional
    return VoiceService(led_service=led_hw, supabase_client=supabase)
```

#### TL;DR â€” To add chat + diagnosis to a NEW panel:
1. Create `PERSONA` config object in the panel JSX
2. Wrap in `eb-layout` flex container
3. Import `<EngineeringBaySidebar persona={PERSONA} />`
4. Write `{persona}ContextAssembler.js` (1500 token budget)
5. Write `{persona}Chips.js` (4-6 domain prompts)
6. Write/split `prompts/{persona}.prompt` with `---DIAGNOSIS---`
7. Done. ~50 lines of new code per panel.

---

## 2026-03-04 | Prompt Fix + Voice IDs + TTS Streaming + Jules Workflow Launch

**Net Progress**: Found and fixed the root cause of all 9 personas giving generic responses (double path mismatch in prompt loading). Upgraded to Gemini 2.5 Flash. Configured distinct ElevenLabs voices for all 9 personas. Optimized TTS pipeline with streaming audio. Created V1 Master Execution Plan (10-day sprint). Launched Jules overnight workflow with dedicated repo `Arcade-Assistant-0304-2026`.

**Key Wins:**
- **Prompt Path Fix (Root Cause)**: `AA_DRIVE_ROOT=A:\` resolved to `A:\prompts\` instead of `A:\Arcade Assistant Local\prompts\`. Also `chuck` â†’ `chuck.prompt` but file is `controller_chuck.prompt`. Both fixed via project-relative path + filename mapping.
- **Gemini 2.5 Flash**: Upgraded from 2.0 Flash for better instruction following (configurable via `GEMINI_MODEL` env var).
- **Voice IDs**: Chuck=Bill, Vicky=Rachel, Gunner=Arnold, Doc=Adam, Sam=Callum â€” all in `.env` + TTS router.
- **TTS Streaming**: Backend `StreamingResponse` + frontend `oncanplay` â€” audio plays as data arrives.
- **Jules Repo**: `Arcade-Assistant-0304-2026` created as clean dev repo. Jules completed 7 overnight tasks:
  1. Solid sidebar backgrounds + per-persona accent colors
  2. Scrubbed mojibake from ScoreKeeperPanel
  3. Scrubbed mojibake from VickyVoicePanel + fixed player ordering
  4. Removed hardcoded mock data from Gunner
  5. Fixed Wiz sidebar drawer retraction
  6. Blinky identity: purple accent + solid bg
  7. Gunner theme: purple accent + solid bg

**Commits**: `827c99c` â†’ `d782ea7` â†’ `1d51a0f` â†’ `6904e70` â†’ `144f7c0` (us) | `6227ba4` (Jules)

**Next Session (Day 2)**: ScoreKeeper Sam backend â€” validation, async file watchers, Pydantic score models, WebSocket auto-commentary.

## 2026-03-03 | Sidebar Standardization + TTS Pipeline + Gemini Migration

**Net Progress**: Major multi-agent session with Gemini (architect) + Claude Code (executor). Standardized all chat sidebars to shared `EngineeringBaySidebar` component, fixed Controller Chuck layout, rewired Engineering Bay AI from Anthropic to Gemini, and built a brand-new TTS router bridging frontend to ElevenLabs via Supabase edge function.

**Key Wins:**
- **Sidebar Standardization (Tasks 01â€“05 via Claude Code)**:
  - Task 01: Click-toggle mic fix in `EngineeringBaySidebar.jsx` (replaced push-to-talk)
  - Task 02: Controller Chuck â€” replaced `ChuckSidebar.jsx` with `<EngineeringBaySidebar persona={CHUCK_PERSONA} />`
  - Task 03: Console Wizard â€” replaced custom sidebar with `<EngineeringBaySidebar persona={WIZ_PERSONA} />`
  - Task 04: Gunner â€” replaced custom sidebar with `<EngineeringBaySidebar persona={GUNNER_PERSONA} />`
  - Task 05: Vicky Voice â€” replaced inline sidebar JSX with `<EngineeringBaySidebar persona={VICKY_PERSONA} />`
  - Each persona config includes `voiceProfile` for correct TTS routing
- **Chuck Layout Fix**: Found root cause of off-center player cards â€” `chuck-layout.css` was only imported in orphaned `ChuckSidebar.jsx`, never in `ControllerChuckPanel.jsx`. Added missing import. Also removed 180px height caps on player cards and switched rows to `flex: 1` to fill viewport.
- **Gemini AI Migration**: Rewrote `backend/services/engineering_bay/ai.py` from Anthropic SDK to Gemini REST API via httpx. Uses `GOOGLE_API_KEY` env var, `gemini-2.0-flash` model, `system_instruction` for persona prompts. Added `chuck` and `wiz` to `VALID_PERSONAS` in both router and AI service.
- **TTS Router** (`backend/routers/tts.py` â€” **NEW**): Built the missing `/api/voice/tts` endpoint that the frontend `speak()` function calls. Maps voice profiles to ElevenLabs voice IDs (reads from `.env` vars: `DEWEY_VOICE_ID`, `BLINKY_VOICE_ID`, etc.). Routes through Supabase edge function `elevenlabs-proxy`. Uses `eleven_turbo_v2` model + `optimize_streaming_latency: 3` for faster response.
- **ElevenLabs Payment Fix**: Identified 401 `payment_issue` as root cause of robot voice fallback. User resolved payment; TTS now works.

**Files Created:**
- `backend/routers/tts.py` â€” NEW (TTS router, ElevenLabs via Supabase proxy)

**Files Modified:**
- `backend/services/engineering_bay/ai.py` â€” Rewritten (Anthropic â†’ Gemini REST API)
- `backend/routers/engineering_bay.py` â€” Added chuck, wiz to VALID_PERSONAS
- `backend/app.py` â€” Added tts_router import + registration
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` â€” Added missing `chuck-layout.css` import, CHUCK_PERSONA voiceProfile
- `frontend/src/panels/controller/controller-chuck.css` â€” Removed 180px card caps, flex:1 rows
- `frontend/src/panels/controller/chuck-layout.css` â€” Centering + padding adjustments  
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` â€” TTS voice_profile routing
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` â€” WIZ_PERSONA voiceProfile
- `frontend/src/components/gunner/GunnerPanel.jsx` â€” GUNNER_PERSONA voiceProfile
- `frontend/src/panels/voice/VoicePanel.jsx` â€” VICKY_PERSONA voiceProfile
- `frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx` â€” BLINKY_PERSONA voiceProfile

**Commits**: `32eab74` layout import fix | `d151af5` persona registration | `a35b76b` Gemini rewrite | `ca5d64b` TTS router | `8929df5` env voice IDs | `da6df1c` turbo model

**State of Union â€” What's Next (Priority Order):**
1. âš¡ **Chuck Voice ID** â€” Need to find/assign the correct ElevenLabs voice ID for Controller Chuck (currently using default Rachel voice). Add `CHUCK_VOICE_ID=<id>` to `.env`.
2. âš¡ **Remaining Voice IDs** â€” Vicky, Gunner, Doc, Sam all using default voice. Need custom voice IDs in `.env`.
3. ðŸ”¶ **Supabase Chat History** â€” Frontend warns `VITE_SUPABASE_URL` missing; `.env` has it but Vite needs it at build time.
4. ðŸŒ± **contextAssembler data feeds** â€” Wire real hardware data into each panel's EB sidebar.
5. ðŸŒ± **ElevenLabs payment monitoring** â€” Consider auto-renew or payment alert to prevent future TTS outages.

---

**Net Progress**: Built the full Engineering Bay sidebar system end-to-end. Generic `EngineeringBaySidebar` component created, unified Claude AI backend, 4 new persona prompts, sticky sidebar applied to all remaining panels (Vicky, Doc, Blinky, Gunner). Build: âœ… 2.94s, 254 modules, 0 errors.

**Key Wins:**
- **`EngineeringBaySidebar.jsx/.css`** (NEW in `panels/_kit/`): Generic sidebar component â€” one component serves all 4 remaining Engineering Bay panels. Colors driven by `--eb-accent` / `--eb-glow` CSS vars per persona. Always-on ambient KITT scanner, Diagnosis toggle, ExecutionCard, ContextChips, MicButton all wired in. Accepts `persona` config prop + optional `contextAssembler`.
- **`POST /api/local/engineering-bay/chat`** (NEW): Unified AI endpoint in `backend/routers/engineering_bay.py`. Accepts `persona` param â€” routes to correct prompt variant automatically. Registered in `backend/app.py`.
- **`backend/services/engineering_bay/ai.py`** (NEW): Unified AI service. Loads per-persona prompt files, splits on `---DIAGNOSIS---`, caches both variants. Doc is always-diagnosis (no delimiter needed).
- **4 Persona Prompts** (NEW): `prompts/vicky.prompt` (purple, TTS domain), `prompts/blinky.prompt` (cyan, LED domain), `prompts/gunner.prompt` (red, light gun domain), `prompts/doc.prompt` (orange, always-SYS, medical persona).
- **VoicePanel.jsx**: Vicky chat converted from hidden slide-out drawer â†’ permanent sticky sidebar via `eb-layout` flex wrapper. Purple `#A855F7` accent.
- **SystemHealthPanel.jsx**: Doc chat converted from hidden slide-out drawer â†’ permanent sticky sidebar. Orange `#F97316` accent. SYS pill always active.
- **LEDBlinkyPanelNew.jsx**: `eb-layout` wrapper added, `<EngineeringBaySidebar persona={BLINKY_PERSONA} />` inserted on the right. Cyan `#06B6D4` accent.
- **GunnerPanel.jsx**: `align-items: flex-start` + sticky inline styles applied to `gunner-content` and `GunnerChatSidebar`. Existing sidebar preserved.
- **WizSidebar.jsx/.css**: Ambient KITT scanner, sticky 100vh, `useDiagnosisMode` import fix.
- **chuck-sidebar.css**: Sticky 100vh applied (matches WIZ layout).

**Files Created:**
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` â€” NEW
- `frontend/src/panels/_kit/EngineeringBaySidebar.css` â€” NEW
- `backend/routers/engineering_bay.py` â€” NEW
- `backend/services/engineering_bay/ai.py` â€” NEW
- `backend/services/engineering_bay/__init__.py` â€” NEW
- `prompts/vicky.prompt` â€” NEW
- `prompts/blinky.prompt` â€” NEW
- `prompts/gunner.prompt` â€” NEW
- `prompts/doc.prompt` â€” NEW

**Files Modified:**
- `backend/app.py` â€” +engineering_bay import + include_router
- `frontend/src/panels/voice/VoicePanel.jsx` â€” sticky sidebar
- `frontend/src/panels/system-health/SystemHealthPanel.jsx` â€” sticky sidebar
- `frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx` â€” eb-layout + EB sidebar
- `frontend/src/components/gunner/GunnerPanel.jsx` â€” sticky inline
- `frontend/src/panels/console-wizard/WizSidebar.jsx/.css` â€” ambient scanner, bug fixes
- `frontend/src/panels/controller/chuck-sidebar.css` â€” sticky 100vh

**State of Union â€” What's Next (Priority Order):**
1. âš¡ **`contextAssembler` data feeds** â€” Wire real hardware data into each panel's EB sidebar so AI can see actual cabinet state. This is the highest-ROI move (Doc gets live CPU/temps, Blinky gets LED controller list, Gunner gets gun enumeration, Vicky gets audio devices).
2. âš¡ **Blinky chat consolidation** â€” Remove footer chat bar + drawer from `LEDBlinkyPanelNew.jsx`. Migrate Gemini native LED tool calls into EB sidebar's `contextAssembler` pipeline so the sidebar CAN execute LED commands.
3. ðŸŒ± **Vicky intent routing** â€” Vicky hears "set buttons red" â†’ routes to Blinky AI via `forwardTranscript` extension.
4. ðŸŒ± **Diagnosis Mode hardware snapshot** â€” Toggle diagnosis mode triggers a fresh hardware snapshot injected as context.
5. ðŸŒ± **ScoreKeeper Sam session loop** â€” Vicky â†’ game start â†’ Sam records.

---

## 2026-03-02 (PM2) | Console Wizard WIZ Sidebar V1 Complete

**Net Progress**: Built Console Wizard WIZ sidebar end-to-end â€” new backend AI service, chat endpoint, green KITT scanner, diagnosis mode with emulator context assembler. **All 6 Engineering Bay Stitch designs complete.** Chuck KITT scanner upgraded to match WIZ intensity. Build: âœ… 2.85s, 0 errors. Git: `981fc59`.

**Key Wins:**
- **`backend/services/wiz/ai.py`** (NEW): Full Wiz AI service, mirrors chuck/ai.py. Hot-swaps `controller_wizard.prompt` on `---DIAGNOSIS---` delimiter. Injects emulator health + controller context. Caches both variants.
- **`POST /api/local/console_wizard/chat`**: New endpoint in `console_wizard.py`. Passes `isDiagnosisMode` flag + runtime context to AI service.
- **`controller_wizard.prompt`**: Split with `---DIAGNOSIS---`. Diagnosis mode now covers all emulator configs (RetroArch, Dolphin, PCSX2, TeknoParrot) + action block format for config fixes.
- **`WizSidebar.jsx/.css`**: Green neon #22C55E chat panel, `SCANNING...` KITT orb, Diagnosis toggle, ExecutionCard wired, action block parser for emulator config fixes.
- **`wizContextAssembler.js`**: Parallel-fetches emulator health + controller list for AI context (< 1500 tokens).
- **`ConsoleWizardPanel.jsx`**: Wired in WizSidebar via `wiz-layout` flex wrapper.
- **Stitch Designs** (project `8940180023178032848`): All 6 Engineering Bay sidebars done â€” CHUCK (amber), WIZ (green), VICKY (purple), BLINKY (cyan), GUNNER (red), DOC (orange).

**Next Steps:**
1. Implement VICKY sidebar (purple #A855F7, voice/TTS domain)
2. Implement BLINKY sidebar (cyan #06B6D4, LED lighting domain)
3. Implement GUNNER sidebar (red #EF4444, light gun domain)
4. Implement DOC sidebar (orange #F97316, always-on SYS pill)

---

## 2026-03-02 (PM) | V1 Guardrails Constitution + Chuck Sidebar Polish Complete

**Net Progress**: Established the canonical **Diagnosis Mode Guardrails Constitution** for all 9 Arcade Assistant personas. Implemented all V1 safety rails for Controller Chuck (ExecutionCard, dual prompt, timeout auto-revert, KITT scanner). Designed Chuck sidebar GUI in Stitch. Build: âœ… 2.93s, 0 errors.

**Key Wins:**
- **Guardrails Constitution** (`diagnosis_mode_guardrails.md`): Canonical spec for Chat vs Diagnosis Mode across all 9 panels. Defines two-tier architecture (Front-of-House = Chat only; Engineering Bay = amber pill). Memory never wiped on toggle â€” only permissions + system prompt swap. UI Execution Card is law for all writes. 5-min idle â†’ full auto-revert (not soft-lock). Doc is System Overlord â€” only agent allowed to auto-trigger and cross panel boundaries.
- **Dual System Prompt** (`prompts/controller_chuck.prompt`): Split with `---DIAGNOSIS---` delimiter. Chat prompt gets read-only + escalation suggestion. Diagnosis prompt gets scope lock, 50/50 rule, action block format, Sacred Button Law reminder.
- **`useDiagnosisMode` Timeout Fix**: 5-min idle now fully exits Diagnosis Mode (no soft-lock). Fires `onTimeout` callback so ChuckSidebar appends a system message. `resumeFromSoftLock` removed entirely.
- **UI Execution Card** (`ExecutionCard.jsx + .css`): New V1 safety gate. Renders amber `[EXECUTE] [CANCEL]` card for every proposed write. Pulsing amber glow during commit. Error surfaces in-card. No write ever commits without a physical EXECUTE tap.
- **Action Block Parser** (`ChuckSidebar.jsx`): Detects ` ```action {...}``` ` blocks in AI replies. Strips code block, renders ExecutionCard. EXECUTE â†’ `POST /api/profiles/mapping-override` with `confirmed_by='user'`. CANCEL â†’ system message.
- **Backend Prompt Hot-Swap** (`services/chuck/ai.py`): `_resolve_prompt` reads `isDiagnosisMode` from `extra_context`. Splits prompt on `---DIAGNOSIS---` delimiter, caches both variants independently. Zero disk re-reads after first load.
- **KITT Scanner** (`chuck-sidebar.css`): Amber orb sweeps left-to-right across dark track â€” replaces generic dot-bounce as Chuck's signature loading animation. Amber bumped to `#FBBF24` (brighter, not murky). All color values unified to `--chuck-amber` CSS variable.
- **Stitch Design**: Created "Chuck AI Sidebar â€” Diagnosis Mode" project (ID: `8940180023178032848`). V1 design: header with DIAG pill + joystick icon, chat bubbles, ExecutionCard UI, context chips, KITT scanner bar, amber input row.
- **Persona Color System**: Defined 6-color palette for Engineering Bay: Chuck=Amber, Blinky=Cyan, Wiz=Green, Vicky=Purple, Gunner=Red, Doc=Orange. Single CSS variable swap per panel.

**Files Modified:**
- `prompts/controller_chuck.prompt` â€” MODIFIED (dual prompt)
- `frontend/src/hooks/useDiagnosisMode.js` â€” MODIFIED (timeout auto-revert, onTimeout)
- `frontend/src/panels/controller/ExecutionCard.jsx` â€” NEW
- `frontend/src/panels/controller/ExecutionCard.css` â€” NEW
- `frontend/src/panels/controller/ChuckSidebar.jsx` â€” MODIFIED (KITT scanner, joystick icon, execute/cancel, softLocked removed)
- `frontend/src/panels/controller/chuck-sidebar.css` â€” MODIFIED (brighter amber, KITT scanner, joystick icon, CSS var unification)
- `backend/services/chuck/ai.py` â€” MODIFIED (_resolve_prompt hot-swaps on isDiagnosisMode)

**Next**: Console Wizard GUI (Stitch first â†’ then implementation). All V1 patterns inherited from Chuck with `#22C55E` green accent.

---

## 2026-03-02 | Diagnosis Mode â€” Phase 1 Implementation Complete (Frontend + Backend)
**Net Progress**: Full Phase 1 implementation of **Diagnosis Mode** for Controller Chuck. 14 files written/modified across frontend and backend. Python syntax check: âœ… 0 errors. File presence check: 9/9 frontend files confirmed on disk.


**Key Wins:**
- **`useDiagnosisMode` Hook** (`hooks/useDiagnosisMode.js`): Shared state manager for toggle lifecycle, contextual greeting (from last 8 messages + hardware state), TTS entry/exit, periodic 30s context refresh, 5-min soft-lock inactivity timeout, and graceful cleanup on unmount. Any future specialist panel registers its own `contextAssembler` and gets Diagnosis Mode for ~50 lines.
- **Chuck Context Assembler** (`chuckContextAssembler.js`): 3-tier context payload fetched on entry and every 30s. Tier 1: always (timestamp, hardware status, session). Tier 2: conditional (active mapping summary, profile name). Tier 3: static (sacred button law, write targets, AI tool availability). Stays under 1500 tokens. Chuck's world only â€” no cross-panel bleed.
- **Chuck Chips** (`chuckChips.js`): 6 suggestion chips (What's my pin status?, Remap a button, Fix pin conflict, Check wiring, Test inputs, Run diagnostics) â€” each pre-fills and sends a prompt.
- **UI Components**: `DiagnosisToggle.jsx/.css` (amber pill with animated thumb + pulse), `ContextChips.jsx/.css` (horizontal scroll amber chip bar with edge fades), `MicButton.jsx/.css` (push-to-talk, Web Speech API, 0.7 confidence threshold, red hot-state + ripple rings).
- **ChuckSidebar** (`ChuckSidebar.jsx` + `chuck-sidebar.css` + `chuck-layout.css`): Full chat panel assembling all components. Amber left-border pulse in Diagnosis Mode. Context injected into every AI call. Soft-lock overlay. PTT auto-stops TTS to prevent feedback.
- **`ControllerBridge`** (`services/controller_bridge.py`): GPIO merge authority (Q4/Q7). `propose_override()` returns non-destructive diff. `commit_override()` is 5-step atomic (validate stale â†’ backup â†’ write â†’ metadata â†’ return). `rollback()` restores from timestamped backup. `validate_sacred_law()` hard-blocks sacred-number deviations. 4 conflict types: `pin_collision`, `player_boundary`, `sacred_law_deviation`, `orphaned_key`.
- **`POST /api/profiles/mapping-override`** (`routers/controller.py`): Two-phase flow â€” `confirmed_by='pending'` returns proposal+diff (no write); `confirmed_by='user'` commits atomically. Returns 409 on unresolvable conflicts.
- **`remediate_controller_config`** (`services/chuck/ai.py`): Q5 AI tool called by Gemini 2.0 Flash during Diagnosis Mode. `auto_commit=False` surfaces proposal for user confirmation; `True` commits unambiguous fixes directly.

**Files Created/Modified:**
- `frontend/src/hooks/useDiagnosisMode.js` â€” NEW
- `frontend/src/panels/controller/chuckContextAssembler.js` â€” NEW
- `frontend/src/panels/controller/chuckChips.js` â€” NEW
- `frontend/src/panels/controller/DiagnosisToggle.jsx + .css` â€” NEW
- `frontend/src/panels/controller/ContextChips.jsx + .css` â€” NEW
- `frontend/src/panels/controller/MicButton.jsx + .css` â€” NEW
- `frontend/src/panels/controller/ChuckSidebar.jsx` â€” NEW
- `frontend/src/panels/controller/chuck-sidebar.css + chuck-layout.css` â€” NEW
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` â€” MODIFIED (ChuckSidebar wired in)
- `backend/services/controller_bridge.py` â€” NEW
- `backend/routers/controller.py` â€” MODIFIED (MappingOverrideRequest + endpoint added)
- `backend/services/chuck/ai.py` â€” MODIFIED (remediate_controller_config tool added)

**Next**: Controller Chuck Diagnosis Mode sidebar GUI polish â†’ Console Wizard panel.

---

## 2026-03-01 | Controller Chuck UX Sprint â€” FLIP Animations, Focus Mode, Mapping Confirmation

**Net Progress**: Deep UX refinement session on `ControllerChuckPanel.jsx` and `controller-chuck.css`. Overhauled the entire interactive mapping experience from static layout to a cinematic, animation-driven system. All changes build-verified (234 modules, 0 errors). Commits: `586db64`, `a5fcd5e`, `bb3a81f`, `92039ff`, `64513cb`, `ac64c9c`.

**Key Wins:**
- **FLIP Focus Animation**: Click any player card â†’ it springs from its exact grid position to the dead center of the panel using React `getBoundingClientRect()` + CSS custom properties `--flip-x/y/w`. Direction-aware: P1 comes from bottom-left, P2 from bottom-right, P3 from top-left, P4 from top-right. Spring easing: `cubic-bezier(0.34, 1.56, 0.64, 1)`.
- **Premium Return Animation**: Card "breathes out" to scale(1.52) â†’ arcs back to its original grid corner with a blur+fade dissolve. Uses `returningPlayer` state machine so `position:absolute` is held during exit. `onAnimationEnd` clears state cleanly.
- **2P/4P Layout Unification**: Rooted the bug that made 2P mode look completely different from 4P â€” the `chuck-main` needed `justify-content: center; gap: 14px` (same as 4P). Matching compact card sizing (44px buttons, 66px joystick, `max-height: 180px`). Center logo hidden in 2P. Player row content-sized in both modes.
- **Mapping Confirmation Animation System**: Click a button/direction in the UI â†’ cyan pulse starts. Physical cabinet press fires `latestInput` from `useInputDetection`. `PlayerCard` `useEffect` catches it while waiting, fires `confirmedButton`/`confirmedDir` states, auto-clears after 1.8s. Confirmation: white flash â†’ scale(1.35) green ring burst on button; white â†’ green settled glow on arrow; `âœ“ GPIO XX` badge slides up and fades out.
- **Top Strip (SCAN + DETECT) both modes**: Confirmed visible in 2P and 4P via `justify-content: center` fix.
- **Container size fix during FLIP animation**: `width: var(--flip-w)` locks card dimensions during `position: static â†’ absolute` transition.
- **Directional arrows** (already done prior): flow-toward-center waiting animation, 12px triangle paths with `data-dir` attributes.

**Files Modified:**
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` â€” FLIP handler (`mainRef`, `handleFocus`, `focusOrigin`, `returningPlayer`), PlayerCard refactor (cardRef, confirmStates, useEffect listener), ArcadeButton + JoystickGraphic confirmed props, latestInput threading
- `frontend/src/panels/controller/controller-chuck.css` â€” `@keyframes flip-to-center`, `@keyframes return-to-grid`, `@keyframes btn-confirmed`, `@keyframes dir-confirmed`, `@keyframes badge-pop`, 2P layout unification blocks, `focus-returning` class

**Architecture Notes:**
- `returnPlayer` state machine: `activePlayer=null` triggers return â†’ card stays `position:absolute` via `.focus-returning` â†’ `onAnimationEnd` clears â†’ normal grid layout resumes. Critical for avoiding position snap.
- `latestInput` threading: lives in main component (from `useInputDetection`), passed as prop to each `PlayerCard`. Each card independently watches for it while in a waiting state. Avoids lifting mapping state to parent.
- 4P/2P CSS parity: All compact sizing in `chuck-main[data-mode]` selectors. The `chuck-shell[data-mode="4p"] .chuck-main { justify-content: center }` rule (line ~1545) is the canonical anchor â€” 2P now mirrors it.

**Commits**: `586db64` FLIP origin animation | `a5fcd5e` premium return animation | `bb3a81f` 2P layout unification | `92039ff` 2P vertical centering | `64513cb` 2P top strip fix (justify-content root cause) | `ac64c9c` mapping confirmation system
**Next**: Microphone support in Chuck's chat sidebar. Then cascade to Vicky Voice panel.

---

## 2026-03-01 | Diagnosis Mode Planning Sprint â€” All 11 Questions Answered & Approved
**Net Progress**: Complete planning session for **Diagnosis Mode** â€” a cross-panel feature that elevates each specialist AI from free conversation to a context-aware, config-writing co-pilot. User ran the 11 design questions across multiple LLMs simultaneously and submitted the best answer per question; all 11 resolved and approved. Full spec in `diagnosis_mode_plan.md`.

**Key Decisions:**
- **Q1**: Two write targets (profile vs cabinet). Chuck shows Decision Gate before writing. 4-layer resolution. Vicky is IdP via `runtime_state.py`.
- **Q2**: Confirmations-only TTS. "Aviation cockpit, not chatty assistant." Instant-interruptible. `chuck_tts.json` per cabinet.
- **Q3**: No wake word. Push-to-talk. Self-declaratory toggle â€” contextual AI greeting from last 8 messages + hardware state.
- **Q4**: GPIO layer + Semantic layer merged in `controller_bridge.py` only. Sacred numbering `1-2-3-7 / 4-5-6-8` = Rosetta Stone for 45+ emulators.
- **Q5**: Gemini 2.0 Flash via existing `gemini-proxy`. `remediate_controller_config` Pydantic tool. Ollama fallback = read-only.
- **Q6**: 3-tier context injection (<1500 tokens). Chuck's world only â€” no cross-panel bleed.
- **Q7**: Hardware truth always wins. 4 conflict types with defined behaviors. Sacred convention = hard commit block. Version history rollback.
- **Q8**: Optimistic per-input (React state) + 5-step atomic confirm-on-commit.
- **Q9**: One shared `useDiagnosisMode()` hook. ~50 lines per new panel after Chuck.
- **Q10**: Soft-lock timeout (5 min default). Diagnosis Mode never persists across cabinet reboot.
- **Q11**: Push-to-talk IS the gate. 4-layer audio pipeline. TTS mic auto-disable prevents feedback loops.

**Next Session**: Begin Phase 1 implementation â€” `useDiagnosisMode()` hook + `ControllerBridge` + Chuck wiring.



---



## 2026-02-28 | V1 Completion Sprint â€” Close All Audit Blockers
**Net Progress**: Closed 12+ audit-flagged blockers in a single session. Key wins:
- **LEDBlinky path fix**: Updated all backend references from `A:\Tools\LEDBlinky\` to `A:\LEDBlinky\` (actual install location).
- **HttpBridge IGameEventsPlugin**: Added `IGameEventsPlugin` to LaunchBox plugin â€” game start/stop events now POST to the Python backend with game_id, platform, title, and timestamps.
- **Voice LED injection**: Refactored `VoiceService` to accept real `LEDHardwareService` and `SupabaseClient` via dependency injection. Uncommented all hardware calls in `_apply_to_led_service()`.
- **Cinema genre themes**: Added `NitroRush` (racing: green/yellow/white) and `TargetLock` (lightgun: red/white) themes to `colors.json`. Updated `CINEMA_TAG_TO_THEME` mapping. Added `_apply_genre_theme()` and `_reset_leds_to_idle()` helpers.
- **Voice command TTS**: Added `tryLightingCommand()` in `VoicePanel.jsx` â€” lighting commands now fire via SSE and speak responses via `speakAsVicky()`.
- **HID fallback in `_call_ledblinky()`**: If LEDBlinky.exe fails for any reason, the function now falls back to `_apply_genre_theme()` via the Python HID stack.
- **blinky_patterns boot block**: Confirmed the import doesn't error â€” it silently hangs because `blinky.__init__` eagerly parses XML and enumerates HID. Cleaned up comments with root cause and fix path (lazy exports).
- **Supabase project ref**: Discovered all agent config files pointed to the *website* project (`hjxzbicsjzyzalwilmlj`). Fixed to correct Arcade Assistant ref (`zlkhsxacfyxsctqpvbsh`) across 10 files in both A: and C: workspaces.
- **JWT verification**: Toggled `verify_jwt` OFF for `elevenlabs-proxy` and `openai-proxy` in Supabase dashboard. Health check confirmed 200 OK.
- **Dead code removal**: Deleted two orphaned 241KB monolith files (`LEDBlinkyPanel.jsx`, `LEDBlinkyPanelNew.jsx`). The app uses the refactored 25KB version in `led-blinky/`.
- **doc_diagnostics upgrade**: Copied C: drive version (9KB, 262 lines) over A: drive version (4KB, 133 lines). Added VID/PID scanning, health alerts, WebSocket event stream.
- **Assistants.jsx persona names**: Updated all 9 persona entries to match canonical roster: Dewey, LaunchBox LoRa, ScoreKeeper Sam, Controller Chuck, LED Blinky, Gunner, Console Wizard, Vicky, Doc.

**Struggles & Lessons Learned**:
1. **Wrong Supabase project ref**: The CLI returned empty tables for functions and secrets because every agent config file pointed to the G&G Website project instead of Arcade Assistant. Root cause: the refs were copy-pasted incorrectly when the multi-project setup was created. Fix: visual confirmation via browser dashboard, then bulk update across all agent files.
2. **blinky_patterns import hang**: Not an error â€” a *silent freeze*. The `__init__.py` eagerly imports `PatternResolver` which reads LEDBlinky XML files and enumerates HID devices synchronously. Previous comments just said "blocking" without explaining why. Fixed by adding clear documentation and noting the fix path (convert to lazy `__getattr__` exports).
3. **git commit on external drive**: A: drive (USB) git commit hung for 5+ minutes during large file delta computation. The commit eventually completed but required patience.

**Commit**: `94e21d4` on `master` (A: drive, 19 files). `118577f` on `v1-persona-split` (C: drive, 4 files).
**Next**: End-to-end test of cinema genre themes during live gameplay. Verify VoicePanel lighting command flow. Consider converting `blinky.__init__` to lazy exports to re-enable `/api/blinky` endpoints.

## 2026-02-15 | Valentine's Day Session
**Net Progress**: Built complete 5-piece Playnite Restore Toolkit (Fix-ArcadePaths, Restore-ArcadeAssistant, Launch-Sanity-Check, Backup-Creator, run_all_remediation.bat). Fixed Score Pipeline (5 breaks). Completed A:\ drive anatomy for Infrastructure as Code. Diagnosed Playnite extension load failure (BadImageFormatException). All pushed to Valentine-s-Day repo commit `6f74194`.
**Next**: Source Golden Backup via Playnite Auto-scan, configure Game Scanners, run overnight metadata scrape.
- 2026-02-21: Fixed CI/CD sync, deployed new Blinky UI with TTS-enabled chat drawer and pulsing mic.

## 2026-02-22 | Gunner Panel Redesign (Phase 1)
**Net Progress**: Full Gunner codebase audit (~5,700 lines). Redesigned Gunner panel from monolithic 946-line `LightGunsPanel.jsx` into 11-file modular architecture in `components/gunner/`. Created: `GunnerPanel.css` (full cyber/neon design system with Orbitron font, scanlines, glitch animations), `GunnerPanel.jsx` (orchestrator), `GunnerHeader.jsx`, `GunnerNav.jsx`, `GunnerAlertBar.jsx`, `DevicesTab.jsx`, `DeviceCard.jsx`, `SensorGrid.jsx`, `ConnectionMatrix.jsx`, `GunnerChatSidebar.jsx`, `useGunnerChat.js` (AI chat hook with Gemini tool schemas). Swapped import in `Assistants.jsx`. Clean build verified (1.81s), `gunner-panel` class confirmed in dist bundle. Initial build served stale cache â€” fixed with dist wipe + clean rebuild.
**Status**: Awaiting visual confirmation after user machine restart.
**Next**: Visually verify panel renders correctly. Then build Phase 2: Calibration tab, Profiles tab, Retro Modes tab, voice controls integration, live `gunnerClient.js` API wiring.

## 2026-02-23 | Infrastructure & VUI Milestone + Dewey V2.5 Transplant
**Net Progress (AM)**: Fixed consent save 403 (added `.aa/`-prefixed sanctioned paths to manifest). Integrated `httpx` broadcast into `scorekeeper.py` REST endpoints (`apply_score_submit`, `game_autosubmit`) for instantaneous WebSocket leaderboard push. Built Vicky Voice phase indicator bridges (`isSpeaking` state, `currentPhase` badge: ðŸŽ¤â†’ðŸ§ â†’ðŸ”Šâ†’ðŸ’¤). Extracted `useGemSpeech` hook. 237 modules, 0 errors.
**Net Progress (PM)**: Transplanted Dewey Arcade Historian V2.5 design (1,100+ lines Tailwindâ†’vanilla CSS, JSX restructure). Fixed `speechSupported` undefined bug. Diagnosed stale build issue (C: vs A: drive split). Created `scripts/clean-start.ps1` for zombie port cleanup + rebuild + deploy. Implemented WS exponential backoff in `ProfileContext.jsx` and `hotkeyClient.js` (2sâ†’30s cap). Added `[App]` diagnostic banner to `App.jsx`. Root-caused "blue screen" to empty `personas = []` array in `Assistants.jsx` when `/assistants` has no query param.
**Status**: Dewey V2.5 renders correctly via `?chat=dewey`. WS console spam eliminated.
**Next**: Populate `personas[]` array in `Assistants.jsx` so `/assistants` shows agent selection grid. End-to-end consent UI flow test. Gunner Phase 2.




## 2025-03-09 — Codebase Easy Wins
- Gateway centralization: 24 files, `gateway.js` created
- ArcadeWizard port bug fixed
- getLiveScore stub added
- Swallowed exceptions logged (5 catch blocks)
- print->logger in 3 backend routers
- Console Wizard refactor plan written for next session
- Pushed: f5f0d3b


## 2026-03-11 — Antigravity Session (~4 hours)

**Net Progress:**
- Fixed 2 backend bugs blocking app launch (NameError in scorekeeper.py, ValueError in input_detector.py)
- Built complete Gamepad Controller Configuration interface (NEW feature)
  - 3 new files: ControllerSVG.jsx, GamepadSetupOverlay.jsx, gamepad-setup.css
  - 2 modified files: WizNavSidebar.jsx, ConsoleWizardPanel.jsx
  - 5 controller PNG assets generated + deployed to /assets/controllers/
  - PNG + SVG overlay hybrid "digital twin" system
  - 4-phase wizard: Detect → Map 16 buttons → Calibrate sticks → Complete
  - Profile selection works without hardware (preview mode)
- Frontend build clean, Controller tab verified in browser
- README updated with full session catalog

**Open:**
- Live-test with physical 8BitDo at cabinet
- Fine-tune hotspot overlay positions per controller
- ScoreKeeper Sam live validation (carried forward)
- Daphne/Hypseus live test (carried forward)

---

## 2026-04-11 | LoRa Stabilization + Launch Integrity Session

**Net Progress**: Focused almost entirely on LaunchBox LoRa. Tightened multi-turn conversation behavior, cleaned up launch phrasing, tested Gemini model upgrades, fixed false-positive launch reporting, investigated a backend drop around Naomi browsing, and added duplicate-launch mitigations. Frontend build passed and targeted backend validation passed.

**Key Wins:**
- **LoRa conversation state hardening** in `gateway/routes/launchboxAI.js`
  - Numeric replies like `1`, `2`, `3` stay attached to the active candidate set.
  - Refinements like `the NES version`, `the arcade version`, `Nintendo version`, `2600 version`, `original`, and year-only follow-ups are now applied against prior results instead of falling back to raw title search.
  - Single-candidate confirmations now create a real ready-to-launch state, so replies like `Yes let's do this` launch the selected title instead of being interpreted as a new search.
  - Added vernacular normalization for common ASR mistakes such as `verses of` -> `versions of`.
  - Tightened title anchoring to reduce franchise drift (for example, `Pac-Man` no longer wants to drift toward `Jr. Pac-Man` during refinement).

- **LoRa panel speech/presentation cleanup** in `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
  - Preserved numbered disambiguation lists in the rendered chat.
  - Launch announcements now derive friendly platform labels from `game.platform`, so speech can say `arcade version`, `NES version`, `PlayStation 2 version`, etc.

- **Gemini model trials completed**
  - Tested `gemini-2.5-flash-lite`.
  - Tested `gemini-3-flash-preview`.
  - `gemini-3-flash-preview` was not stable enough for this stack and triggered 500-level failures.
  - Final stable recommendation for front-facing LoRa/Dewey remains `gemini-2.5-flash`.
  - Updated model/default callers so deprecated `gemini-2.0-flash` is no longer the silent fallback target.

- **Launch truthfulness fix** in `backend/routers/launchbox.py`
  - Added short-window PID confirmation before panel callers are told a launch succeeded.
  - `launchbox_only` platforms no longer report a successful LoRa-panel launch.
  - If the backend issued a command but could not confirm the process, LoRa now reports that the launch could not be verified instead of pretending the game launched.

- **Backend tests added/updated** in `backend/tests/test_launchbox_router.py`
  - Verified downgrade behavior for unconfirmed direct launches.
  - Verified downgrade behavior for launchbox-only platforms.
  - Existing Type X path remained environment-sensitive, but no clean assertion regression was found.

- **Naomi/backend incident triage**
  - Confirmed backend had dropped during the reported Naomi issue.
  - Restarted backend and rechecked Naomi browse/detail/image endpoints successfully.
  - Naomi browse itself was healthy after restart.
  - Concrete backend-side exception found during startup: file-lock race in `backend/services/hiscore_watcher.py` while replacing `scores.jsonl`.
  - Separate Windows event log showed an earlier `redream.exe` crash, but not a clean Python crash tied directly to Naomi browsing.

- **Duplicate launch mitigation**
  - Investigated repeated GameCube launches and confirmed this was not just UI perception.
  - `gateway/lib/http.js`: retry helper now retries only idempotent methods and will not retry `POST` launch requests.
  - `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`: `launchGame()` now refuses to run when the launch lock is already active, instead of relying only on disabled buttons.
  - Remaining suspicion: GameCube routing can still fan across more than one backend launch path and needs a dedicated cleanup pass.

**Validation:**
- `node --check gateway/routes/launchboxAI.js` passed
- `node --check gateway/lib/http.js` passed
- `python -m py_compile backend/routers/launchbox.py` passed
- targeted pytest checks passed for launch downgrade behavior
- `npm.cmd run build:frontend` passed

**Current State:**
- LoRa panel is materially cleaner, more conversational, and less brittle than at session start.
- Launch reporting is more honest.
- Backend is currently back up and healthy.
- Remaining work is edge-case tightening, not major architecture rewrite.

**Next:**
1. Hard-fix GameCube routing so one request cannot fan across multiple launch paths.
2. Harden `backend/services/hiscore_watcher.py` around file replacement locking.
3. Continue transcript-driven LoRa polish, especially around rare customer phrasing and disambiguation edge cases.
## 2026-04-19 (Codex Session â€” LaunchBox LoRa Redesign Stabilization + Artwork Recovery)

**Net Progress**: LaunchBox LoRa was pulled back into a practical customer-facing state. The redesign was stabilized, artwork was restored, the chat drawer and sidebar layout issues were corrected, and several hard-to-support platform families were deliberately removed from the LoRa surface for expediency.

### What Changed

- **Redesign stabilization**: the LaunchBox LoRa panel was reworked so the shipped UI follows the intended cinematic layout more closely.
- **Search focus fix**: typing into the search field no longer loses focus because refetches do not swap the panel into a blocking loading state.
- **Library browsing fix**: the main game area now behaves like a real browser surface, with working scroll behavior and double-click launch from game tiles.
- **UI cleanup**:
## 2026-05-27/28 - Wiz Mode + Capability Registry

- Implemented the Wiz-specific mode inversion: regular Wiz chat is now the only preview/apply/restore action surface; Wiz Diagnostic Mode/voice is hands-free brainstorming and triage only.
- Expanded the deterministic Wiz capability registry beyond PCSX2 to the default Wizard-owned emulator set: RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, Yuzu, Xenia, and Vita3K.
- Kept the registry inference-driven and compact: entries carry tier, owner, route owner, target/path hint, syntax, safety status, and cabinet-specific truths instead of long emulator prose.
- Preserved v3 conversational discipline in backend/frontend constitution tests: required template situations, play-by-play suppression, voice 3-sentence cap, route-only/readable write rejection, and voice-mode action rejection.
- Updated Wiz chat/voice prompts, `wiz_knowledge.md`, and the human indexing standard to document that this inversion is scoped to Wiz and is not a global rewrite for every Gem.
- Frontend drawer behavior now blocks Wiz execution cards while Diagnostic Mode is active and preserves the same sidebar session/history across mode toggles.
- Verification:
  - `python -m pytest backend/tests/test_wiz_constitution.py backend/tests/test_pcsx2_controller_config_routes.py`
  - `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js frontend/src/panels/console-wizard/__tests__/pcsx2ControllerConfigLane.test.js frontend/src/panels/console-wizard/__tests__/dolphinGcpadNewLane.test.js frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js`
  - `npm run build:frontend`
  - Local Playwright smoke: opened `/controller-wizard`, toggled Standard -> Diagnosis -> Standard, and confirmed the chat drawer/session history remained present. Backend was offline during the browser smoke, so live backend data was not exercised there.
- Follow-up discipline fix from live transcript:
  - Added `all_emulators_check` deterministic template for broad/incomplete "make sure all emulators..." requests.
  - Removed the static context nudge to "Trigger sync-from-chuck".
  - Prompt/context now forbid claiming Chuck mappings recently changed unless `chuckSyncStatus.isOutOfSync` is true or the user explicitly says Chuck was changed.
  - Verification: `python -m pytest backend/tests/test_wiz_constitution.py`, `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js`, and `npm run build:frontend`.

---

  - removed placeholder nav items (`Store`, `Social`, `Cloud`)
  - removed the Collections block from the left sidebar
  - removed the old jump-to-collections rail affordance
  - kept the sidebar focused on actual platforms
- **Launcher direction change**: the old Pegasus action in this surface was replaced with Big Box launch behavior.
- **Platform-scope cleanup**: LoRa exclusions now include American Laser Games, Daphne, all gun-game platforms, TeknoParrot Arcade, and Taito Type X.

### Artwork Recovery - What Was Tried and What Actually Fixed It

This session is important because the artwork issue had multiple real bugs, but the final failure was not where it first appeared.

**Architecture verified as still correct:**
- LaunchBox XML remained the source of truth.
- `backend/services/launchbox_parser.py` still built the game library correctly.
- `ImageScanner` still owned media-path discovery.
- The LoRa panel still consumed artwork through `/api/launchbox/image/{game_id}`.

**Real fixes that were required:**
- `image_scanner.py`
  - added nested regional folder indexing (`North America`, `World`, `Europe`, etc.)
  - added conservative title-variant matching
  - bumped cache versioning so stale scanner results would not persist
- `gateway/routes/launchboxProxy.js`
  - fixed proxy forwarding so `variant=card` query params actually reached the backend
- `backend/routers/launchbox.py`
  - changed card-art priority so LoRa cards use `box_front` / `screenshot`, not `clear_logo`
  - set placeholder responses to `no-store`
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
  - added `cache_key` to image URLs to break cached placeholder responses

**Critical final root cause:**
- The card fallback layer was covering the image in CSS.
- Real artwork was loading, but the fallback sat on top of it.
- Final fix: corrected z-index ordering in `launchbox.css` so the fallback sits behind the image, while the overlay and title remain above it.

**Lesson to preserve:**
- If artwork breaks again, do not assume the backend resolver is the primary problem.
- Verify the live image URL first.
- Then inspect the rendered card layer stack in the frontend before rewriting artwork-selection logic.

### Layout / Interaction Follow-ups

- **Chat drawer**: changed from `absolute` to `fixed` positioning so it anchors to the viewport rather than the full scrolling panel height.
- **Platform list**: removed the hard `slice(0, 10)` cap so later systems like Dreamcast, Naomi, and Atomiswave appear in the sidebar.
- **Collections removal**: deleting the Collections block shortened the sidebar and reduced visual clutter.

### Verification Used

- repeated `npm run build:frontend`
- multiple full `stop-aa.bat` / `start-aa.bat` recycles
- direct gateway image URL checks
- headless Chrome screenshots against `http://127.0.0.1:8787/assistants?agent=launchbox`
- live API verification that excluded platforms no longer appeared in `/api/launchbox/platforms?exclude_lora_specialized=1`

### Carry-Forward Rules

1. Keep LoRa practical. Do not put difficult one-off launch ecosystems back into this panel unless there is a clear customer reason.
2. Preserve the current artwork architecture: LaunchBox XML -> parser -> `ImageScanner` -> `game_id` image route.
3. For future artwork regressions, verify live route output and frontend layer order before inventing a new media system.
4. If backend exclusions change, keep frontend `isLoRaExcludedPlatform()` in sync so UI behavior and data behavior do not drift apart.

# ROLLING LOG â€” Arcade Assistant

## 2026-04-30 - V1 Whisper STT Proxy Source Checkpoint

### Status

Implemented the repo-side V1 dedicated Whisper STT proxy path for Arcade Assistant voice input.

### Scope

- Added `supabase/functions/whisper-proxy` source and config as the dedicated STT relay for gateway-provided microphone audio.
- `gateway/ws/audio.js` now targets `whisper-proxy` instead of the missing `openai-proxy` for Supabase-mediated transcription.
- Direct STT fallback key selection now uses `WHISPER_API_KEY || OPENAI_API_KEY` and no longer treats the Supabase service key as an OpenAI key.
- Shared frontend STT error surfacing was improved for `NOT_CONFIGURED`, `NOT_AUTHORIZED`, and `STT_ERROR`.
- LaunchBox LoRa fallback STT copy now points operators toward STT proxy deployment/configuration instead of implying a panel-local key setting.
- `.env.example` and `.env.template` document the V1 STT proxy/default fallback variables.

### Runtime Impact

- No Supabase deployment was performed in this pass.
- No Supabase secrets were changed.
- No LaunchBox/emulator portability, backend emulator discovery, plugin, Sam, Gunner, or Doc behavior was changed.
- No `frontend/dist` rebuild was performed in this pass.
- Production STT still requires deploying/configuring `whisper-proxy` and its `OPENAI_API_KEY` secret.

---

## 2026-04-27 (ScoreKeeper Sam Live-Path Stabilization PASS)

**Net Progress**: Stabilized the live mounted ScoreKeeper Sam panel without redesigning Sam or touching the richer unused Supabase tournament service.

### Live Path Fixes

- Fixed the undefined `setProfileData` runtime path in `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx`.
- Preserved profile-context behavior and added local fallback profile state for legacy profile loading.
- Made by-game row clicks consume the backend `games/top_scores` response shape and expose it as the frontend `scores` contract.
- Added a compact selected-game summary so row-click results are visible instead of silently stored in unused state.
- Renamed the live helper to `submitScoreViaLaunchboxScoreProxy` and documented the route as a local ScoreKeeper compatibility proxy, not direct LaunchBox plugin persistence.

### Tests / Coverage Added

- Added a client contract regression for `getByGame`.
- Added static live-path guards for:
  - no `setProfileData` reference
  - Big Board branch preservation
  - `action=highscores` still routing to `CabinetHighScoresPanel`

### Scope Not Changed

- No advanced Supabase tournament routes were modified.
- No tournament archive work.
- No local JSON / Supabase tournament unification.
- No Fleet Console, panel config, Edge Functions, or persona AI routing changes.
- No broad Sam redesign.

### Remaining Next

- Add true mounted React smoke tests once frontend test transforms/dependencies are available.
- Handle tournament archive and advanced tournament service split in a separate, explicit block.

---

## 2026-04-23 Checkpoint (Current State)

**Net Progress**: Shared `/api/ai/chat` is no longer part of the live product path. Frontend callers are gone, the Playnite Dewey overlay no longer uses it, and live Chuck chat does not depend on it. The gateway legacy AI routes now sit behind `AA_LEGACY_AI_CHAT_ENABLED`; default behavior is `410 LEGACY_AI_CHAT_DISABLED`, and old compatibility behavior remains available only when that env flag is explicitly set to `true`.

### Checkpoint Facts

- Shared `/api/ai/chat` and `/api/ai/chat/stream` are now **env-gated legacy compatibility surfaces only**
- Playnite Dewey overlay was migrated off `/api/ai/chat` and now calls `/api/local/dewey/chat` with `x-scope: state`
- Chuck live chat remains on `/api/local/chuck/chat`; the old Chuck bridge to `/api/ai/chat` is dormant, not live
- `docs/api/ai.md` and `tests/gateway/ai.routes.spec.js` were updated to reflect the gate
- full local execution of the gateway AI route test file is still blocked by missing `supertest` dependency resolution in this workspace

### Production Architecture Reminder

- LaunchBox XML, media, and plugin bridge are the **production source of truth**
- Arcade Assistant library/cache state is **derived and rebuildable**

## 2026-05-28 - Controller Chuck V1 Package

**Session**: May 28 evening
**Package**: Controller Chuck - arcade cabinet persona, end-to-end

**Achieved**:
- `chuck_constitution.py` built with mode/audience normalization, routing triggers, templates, and write enforcement.
- `onCapabilityAction` wired into `ControllerChuckPanel.jsx`; shared sidebar now accepts `chuck_capability_action`.
- Chuck prompt hardened: voice is read-only, routing is explicit, and action blocks use the Chuck schema.
- Backend voice-write rejection added on mapping apply/reset, cascade apply, Chuck config apply, and Chuck config restore.
- V2 stubs annotated for PacToTech VID/PID, `known_encoders.json`, and the controller panel README board table.
- Truly unused `MicButton.jsx` and `MicButton.css` removed; `DiagnosisToggle` and `ContextChips` kept because the shared sidebar imports them.
- Evidence doc: `docs/CONTROLLER_CHUCK_V1_PACKAGE_EVIDENCE.md`

**V2 Stubs Left**: PacToTech real VIDs, encoder catalog expansion, mapping recovery drift detection, MAME XML split, golden-reset PIN, and per-person mappings.

---

## 2026-05-28 — Chuck V1.1 Voice-Write Guard (Claude Code Session)

**Session**: May 28 evening (Claude Code 4.8)
**Package**: Controller Chuck — voice-write safety, end-to-end

**Achieved**:
- Backend voice-write guard: reject_voice_write() in controller_shared.py
- 10 mutation routes guarded (mapping apply/reset/override, cascade apply, golden reset, MAME config apply/hot-swap apply/clear, config-apply/{emulator}, config-restore/{emulator})
- Frontend wiring: identity.js emits x-turn-mode header, apiHelpers.js forwards turnMode, ControllerChuckPanel threads mode through cascade/apply
- Architecture shift: backend is now the authoritative write boundary, not client-side checks
- Fail-open design: missing header defaults to chat (safe); browser always tags voice correctly
- 26 backend tests passing including test_chuck_voice_write_rejection.py (+46 lines)
- Line-ending normalization on 7 touched files (LF to match repo blobs)
- Confirmed DiagnosisToggle + ContextChips are live (imported by EngineeringBaySidebar), NOT orphans
- Zero emojis in source code — all plain ASCII, human-readable

**Commits**:
- 73a29e2: Chuck V1 (Codex) — constitution, onCapabilityAction, prompt, evidence
- 10265ce: Chuck V1.1 (Claude Code) — voice-write guard end-to-end

**V1 Audit Score**: 7/9 verified, 2 partial (evidence cells + orphan misidentification corrected)
**Scope Creep**: Zero — controls.json translator and .gitattributes hygiene correctly deferred

**Pipeline**: Codex executes → Claude Code audits + improves → Antigravity verifies
**Next**: Populate evidence proof matrix, then close Chuck and move to next panel

---

## 2026-05-28 — Chuck V1.2 + Evidence Proof Matrix (Claude Code Session)

**Session**: May 28 night (Claude Code 4.8) — continuation of V1.1
**Package**: Controller Chuck — proof matrix populated + golden-reset backup

**Achieved**:
- Evidence proof matrix populated in docs/CONTROLLER_CHUCK_V1_PACKAGE_EVIDENCE.md, every cell replaced with code-traced results (commit 4c98e29):
  - Arcade Control Surface split into 8 read/preview routes and 10 write routes; each write route traced for responds / voice-guard / backup-before-write with exact file:line citations
  - Persona Proof traced for template-exists and routing-trigger; confirmed route_for_text + handoff templates (Gunner; Wiz via the \bpcsx2\b pattern) are live-wired in chuck_service.py:164/177, not just unit-tested
  - Surfaced one honest gap the old blanket "Yes" had hidden: golden-reset performed its destructive wipe with NO backup
- V1.2 golden-reset backup fix (commit dd055c9): create_backup(mapping_file) at controller.py:1097, immediately before the factory-overwrite at :1101
  - Placed inside the existing try/except, so a backup failure ABORTS the wipe (existing mapping preserved instead of destroyed un-backed-up)
  - Guarded on mapping_file.exists(); records the backup path in the response
  - Matrix updated to reflect the fix (golden-reset backup now passes; Gap note -> Resolved in V1.2)

**Commits (pushed to origin/codex/2026-04-23-baseline)**:
- 4c98e29: Chuck V1.1 — populate evidence proof matrix (route guard/backup + persona traces)
- dd055c9: Chuck V1.2 — backup before golden-reset wipe

**Verification**: 26 backend tests pass; py_compile clean; golden-reset still returns 403 for voice (guard fires before the backup code); surgical +9/0 on controller.py with no line-ending churn; staged code + doc only, no dist artifacts.

**Still deferred (unchanged)**: golden-reset operator-PIN, controls.json -> per-emulator translator (the dead key_mapping_rules), Stage A press-to-UI singleton fix, real arcade-emulator cascade lanes, constitution enforce_capability_action gate, live placeholder board (usb_detector NinePanel 1234:5678), .gitattributes hygiene, PAT rotation.

**Next**: Chuck V1 line closed for this pass. Move to the next panel.

---

## 2026-05-28 - Controller Wizard Wiz Package V1

**Session**: May 28 afternoon
**Package**: Controller Wizard - Wiz persona only

**Achieved**:
- TeknoParrot permanently removed from cascade, UI state/handlers/tab, LoRa routing, launchers, and active prompts
- Stale TeknoParrot cascade data now skips with a clear unsupported message
- Customer-facing labels corrected: Detect Gamepads and Repair All Configs
- `mapping_recovery.py` annotated as a Chuck-owned V2 stub
- Stale `test_controller_ai_router.py` retired
- Emulator proof matrix built for 11 restore lanes and the active cascade lanes
- Evidence doc: `docs/CONTROLLER_WIZARD_WIZ_PACKAGE_EVIDENCE.md`

**Permanently Dropped**: TeknoParrot

**Deferred (V2 stubs left in place)**:
- Encoder detection, PacToTech VIDs, `known_encoders.json`
- `mapping_recovery.py` implementation, diagnostic mode, Console Wizard panel split

**Verification**:
- `python -m pytest backend/tests/test_controller_cascade.py -q` - 5 passed
- `npm test -- frontend/src/panels/console-wizard/__tests__` - 15 suites / 156 tests passed
- `npm run build:frontend` - passed with the existing `newsClient.js` Vite warning
- Browser smoke loaded WIZ at `/assistants?agent=controller-wizard` with FastAPI connected, showed "Detect Gamepads" and "Repair All Configs", and showed no TeknoParrot UI; cabinet mic transport was not verified
- Full `python -m pytest -q` remains blocked by existing joystick-dependent `test_gamepad.py`

**Score context**: 5.6/5.9 audit scores were partly deflated by V2 stubs counted as defects. Re-evaluate with the stub policy in mind.

---

## 2026-05-27 (Codex Session - Controller Wizard Phase Checkpoint)

**Net Progress**: Controller Wizard is considered substantially complete for the current appliance-stability phase, with PCSX2 deliberately deferred from Wizard ownership and AI prompt work postponed until PCSX2 gets its own focused pass.

### Controller Wizard State

- RetroArch, Dolphin, Cemu, and PPSSPP were exercised successfully in the current golden-drive build.
- Dolphin and Cemu are working through their guarded Wizard lanes.
- PPSSPP was confirmed working and pre-mapped in the emulator.
- Controller Wizard remains the emulator configuration interpreter; Controller Chuck remains the physical control truth source.
- AI prompt work should wait until the panel behavior is fully represented and PCSX2 has a clear Wizard status.

### PCSX2 Decision

- PCSX2 is not promoted into the normal Controller Wizard GUI in this checkpoint.
- The original deferral was valid: PCSX2 often uses user-profile config paths, and Wizard must not write to Documents, AppData, or guessed profile locations.
- The current build appears to use a deterministic portable path under the golden drive: `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini`.
- That path proof does not automatically make PCSX2 write-capable in Wizard.
- Future PCSX2 Wizard work must start as read-only / preview-only visibility, resolved from `AA_DRIVE_ROOT`, never from a hard-coded drive letter.

### PS2 Launch State

- PS2 launch routing is direct-only through PCSX2.
- The SSX Tricky launch failure was traced to PCSX2 missing a BIOS in its portable `bios` folder.
- The launch adapter now reports `MISSING-BIOS` instead of presenting a false successful launch when the portable BIOS folder is empty.
- The golden-drive runtime has PCSX2 pointed at its portable BIOS set.

### Next Session

PCSX2 should be handled in its own session before AI prompt work:

1. Add PCSX2 as a read-only / preview-only Wizard lane.
2. Resolve only from `AA_DRIVE_ROOT` and the known portable LaunchBox tree.
3. Prove the resolved path is inside the drive root and sanctioned.
4. Do not write PCSX2 configs, create configs, use generic writers, or add it to Auto-Configure All apply lanes.
5. Add tests proving PCSX2 remains blocked from user-profile paths and from batch writes.

### Carry-Forward Rule

For the golden drive, deterministic root-relative paths are acceptable. Hard-coded literal drive letters are not. Wizard should be boring, explicit, auditable, and conservative about write authority.

## 2026-04-19 (Codex Session - LaunchBox LoRa Redesign Stabilization + Artwork Recovery)

**Net Progress**: LaunchBox LoRa was pulled back into a practical customer-facing state. The redesign was stabilized, artwork was restored, the chat drawer and sidebar layout issues were corrected, and several hard-to-support platform families were deliberately removed from the LoRa surface for expediency.

### What Changed

- **Redesign stabilization**: the LaunchBox LoRa panel was reworked so the shipped UI follows the intended cinematic layout more closely.
- **Search focus fix**: typing into the search field no longer loses focus because refetches do not swap the panel into a blocking loading state.
- **Library browsing fix**: the main game area now behaves like a real browser surface, with working scroll behavior and double-click launch from game tiles.
- **UI cleanup**:
  - removed placeholder nav items (`Store`, `Social`, `Cloud`)
  - removed the Collections block from the left sidebar
  - removed the old jump-to-collections rail affordance
  - kept the sidebar focused on actual platforms
- **Launcher direction change**: the old Pegasus action in this surface was replaced with Big Box launch behavior.
- **Platform-scope cleanup**: LoRa exclusions now include American Laser Games, Daphne, all gun-game platforms, TeknoParrot Arcade, and Taito Type X.

### Artwork Recovery - What Was Tried and What Actually Fixed It

This session is important because the artwork issue had multiple real bugs, but the final failure was not where it first appeared.

**Architecture verified as still correct:**
- LaunchBox XML remained the source of truth.
- `backend/services/launchbox_parser.py` still built the game library correctly.
- `ImageScanner` still owned media-path discovery.
- The LoRa panel still consumed artwork through `/api/launchbox/image/{game_id}`.

**Real fixes that were required:**
- `image_scanner.py`
  - added nested regional folder indexing (`North America`, `World`, `Europe`, etc.)
  - added conservative title-variant matching
  - bumped cache versioning so stale scanner results would not persist
- `gateway/routes/launchboxProxy.js`
  - fixed proxy forwarding so `variant=card` query params actually reached the backend
- `backend/routers/launchbox.py`
  - changed card-art priority so LoRa cards use `box_front` / `screenshot`, not `clear_logo`
  - set placeholder responses to `no-store`
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
  - added `cache_key` to image URLs to break cached placeholder responses

**Critical final root cause:**
- The card fallback layer was covering the image in CSS.
- Real artwork was loading, but the fallback sat on top of it.
- Final fix: corrected z-index ordering in `launchbox.css` so the fallback sits behind the image, while the overlay and title remain above it.

**Lesson to preserve:**
- If artwork breaks again, do not assume the backend resolver is the primary problem.
- Verify the live image URL first.
- Then inspect the rendered card layer stack in the frontend before rewriting artwork-selection logic.

### Layout / Interaction Follow-ups

- **Chat drawer**: changed from `absolute` to `fixed` positioning so it anchors to the viewport rather than the full scrolling panel height.
- **Platform list**: removed the hard `slice(0, 10)` cap so later systems like Dreamcast, Naomi, and Atomiswave appear in the sidebar.
- **Collections removal**: deleting the Collections block shortened the sidebar and reduced visual clutter.

### Verification Used

- repeated `npm run build:frontend`
- multiple full `stop-aa.bat` / `start-aa.bat` recycles
- direct gateway image URL checks
- headless Chrome screenshots against `http://127.0.0.1:8787/assistants?agent=launchbox`
- live API verification that excluded platforms no longer appeared in `/api/launchbox/platforms?exclude_lora_specialized=1`

### Carry-Forward Rules

1. Keep LoRa practical. Do not put difficult one-off launch ecosystems back into this panel unless there is a clear customer reason.
2. Preserve the current artwork architecture: LaunchBox XML -> parser -> `ImageScanner` -> `game_id` image route.
3. For future artwork regressions, verify live route output and frontend layer order before inventing a new media system.
4. If backend exclusions change, keep frontend `isLoRaExcludedPlatform()` in sync so UI behavior and data behavior do not drift apart.

---

## 2026-04-21 (Codex Session - Blinky Silo + Blinky Chat Hotfix)

**Net Progress**: Blinky was moved off the shared Engineering Bay chat transport onto his own dedicated route, the dormant alternate Blinky chat stack was removed, and the first live regression after siloing was traced to a gateway route collision and fixed. The remaining live blocker after code fixes is a stale Blinky `panel_config` override row that still needs to be deleted.

### What Changed

- **Blinky silo completed**:
  - the active Blinky panel now sets `chatEndpoint: '/api/local/blinky/chat'`
  - added dedicated backend route `POST /api/local/blinky/chat`
  - added dedicated backend service routing Blinky through `SecureAIClient` with `panel='blinky'`
  - mounted the new router in `backend/app.py`
  - removed `blinky` from `backend/routers/engineering_bay.py` allowlist

- **Related allowlist cleanup completed**:
  - removed `doc` from the same shared allowlist while touching the file
  - this closes a silent fallback path for Doc if his dedicated endpoint wiring ever goes stale in a served bundle

- **Dormant Blinky chat stack removed**:
  - deleted `frontend/src/panels/led-blinky/ChatBox.jsx`
  - deleted `frontend/src/panels/led-blinky/useBlinkyChat.js`
  - left shared gateway `/api/ai/chat` infrastructure alone because other non-Blinky paths still use it

- **Prompt cleanup completed**:
  - defense-stripped `prompts/blinky.prompt`
  - removed the dead `/api/local/led/repair` reference from the action template
  - confirmed no matching backend route existed

### Dist Verification

- `npm run build:frontend` passed after the Blinky endpoint edit
- compiled bundle verification found:
  - `chatEndpoint:"/api/local/blinky/chat"` in `frontend/dist`
- an original grep for `BLINKY_PERSONA` in the minified production bundle was discovered to be invalid because Vite renames source identifiers

### Post-Silo Failure And Fix

After the silo landed, the first live Blinky chat attempt failed with `Error: Not Found`.

**Root cause**:
- `gateway/server.js` mounts `app.use('/api/local/blinky', blinkyRoutes);` before the generic `app.use('/api/local', localProxyRoutes);`
- `gateway/routes/blinky.js` rewrote all `/api/local/blinky/*` traffic into the legacy hardware bridge path under `/api/local/led/blinky/*`
- this hijacked the new chat route and sent `/api/local/blinky/chat` to a backend path that does not exist

**Fix**:
- added an explicit `/chat` bypass in `gateway/routes/blinky.js` so chat falls through to the normal FastAPI local proxy instead of the legacy Blinky hardware proxy

### Deeper AI Contract Fix

While validating the live Blinky route, another real contract bug surfaced:

- `backend/services/drive_a_ai_client.py` was resolving `panel_config` correctly, but it was not forwarding the resolved `model` to the Supabase provider proxy
- this meant panel-specific model selection could silently fail to reach the provider edge function

Fixes applied:

- forward `resolved["model"]` into the proxy request body when the value is canonical
- retry with `fallback_provider` / `fallback_model` on `429` and transient `5xx` failures
- omit non-canonical fallback labels such as `Haiku 3.5` instead of forwarding them as raw model IDs
- added focused tests for:
  - resolved model pass-through
  - fallback retry on rate limit
  - omission of non-canonical fallback labels

### Live Runtime State After Fixes

After restarting Arcade Assistant, health checks passed:

- `http://127.0.0.1:8787/api/health` -> 200
- `http://127.0.0.1:8000/health` -> 200

Direct gateway POST verification to `/api/local/blinky/chat` showed that FastAPI is reachable and the request reaches the new Blinky route. The remaining live error is upstream:

- `429 Too Many Requests` from `gemini-proxy`

Fallback was attempted, but it failed with:

- `PROVIDER_MISMATCH`

That mismatch occurs because the stale cabinet-specific Blinky override row still declares `provider='gemini'`, so the edge function rejects an Anthropic fallback call while that row remains in place.

### Required Operational Follow-Up

Delete the stale Blinky cabinet override row:

```sql
DELETE FROM panel_config
WHERE id = 'a289aa30-af5c-43d8-ae7c-952356558723'
  AND panel = 'blinky'
  AND cabinet_id = '43557889-e458-484e-879f-176f5e7df25b';
```

Once that row is removed, Blinky should resolve to the fleet-default row already present for:

- `provider='gemini'`
- `model='gemini-2.5-flash'`

### Validation Used

- Stage 1 raw audit of live Blinky transport and dormant-stack state
- `npm run build:frontend`
- `node --check gateway/routes/blinky.js`
- `python -m py_compile backend/services/drive_a_ai_client.py`
- `PYTHONPATH=... pytest backend/tests/test_drive_a_ai_client.py` -> `9 passed`
- direct route exercise through the gateway against `/api/local/blinky/chat`
- full `stop-aa.bat` / `start-aa.bat` recycle

### Commits

- `391d3ca` - `Silo Blinky chat transport`
- `4eb5243` - `Fix Blinky chat proxy and AI fallback`

### Carry-Forward Rules

1. Audit persona-specific gateway proxies for path collisions before declaring a silo complete.
2. Do not assume `{persona}_service.py` is free; Blinky already had execution-layer `backend/services/blinky_service.py`.
3. Dist-gate grep checks must use stable compiled literals, not source variable names that a production build will minify.
4. A stale `panel_config` override row can defeat an otherwise-correct silo and can also block provider fallback at the edge-function layer.
5. Keep transport-layer silo work separate from execution-layer Blinky issues such as LED service state, calibration, CSS tab visibility, or any missing repair endpoint.

---

## 2026-04-19 (Codex Session â€” LaunchBox LoRa Redesign Stabilization + Artwork Recovery)

**Net Progress**: LaunchBox LoRa was pulled back into a practical customer-facing state. The redesign was stabilized, artwork was restored, the chat drawer and sidebar layout issues were corrected, and several hard-to-support platform families were deliberately removed from the LoRa surface for expediency.

### What Changed

- **Redesign stabilization**: the LaunchBox LoRa panel was reworked so the shipped UI follows the intended cinematic layout more closely.
- **Search focus fix**: typing into the search field no longer loses focus because refetches do not swap the panel into a blocking loading state.
- **Library browsing fix**: the main game area now behaves like a real browser surface, with working scroll behavior and double-click launch from game tiles.
- **UI cleanup**:
  - removed placeholder nav items (`Store`, `Social`, `Cloud`)
  - removed the Collections block from the left sidebar
  - removed the old jump-to-collections rail affordance
  - kept the sidebar focused on actual platforms
- **Launcher direction change**: the old Pegasus action in this surface was replaced with Big Box launch behavior.
- **Platform-scope cleanup**: LoRa exclusions now include American Laser Games, Daphne, all gun-game platforms, TeknoParrot Arcade, and Taito Type X.

### Artwork Recovery - What Was Tried and What Actually Fixed It

This session is important because the artwork issue had multiple real bugs, but the final failure was not where it first appeared.

**Architecture verified as still correct:**
- LaunchBox XML remained the source of truth.
- `backend/services/launchbox_parser.py` still built the game library correctly.
- `ImageScanner` still owned media-path discovery.
- The LoRa panel still consumed artwork through `/api/launchbox/image/{game_id}`.

**Real fixes that were required:**
- `image_scanner.py`
  - added nested regional folder indexing (`North America`, `World`, `Europe`, etc.)
  - added conservative title-variant matching
  - bumped cache versioning so stale scanner results would not persist
- `gateway/routes/launchboxProxy.js`
  - fixed proxy forwarding so `variant=card` query params actually reached the backend
- `backend/routers/launchbox.py`
  - changed card-art priority so LoRa cards use `box_front` / `screenshot`, not `clear_logo`
  - set placeholder responses to `no-store`
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
  - added `cache_key` to image URLs to break cached placeholder responses

**Critical final root cause:**
- The card fallback layer was covering the image in CSS.
- Real artwork was loading, but the fallback sat on top of it.
- Final fix: corrected z-index ordering in `launchbox.css` so the fallback sits behind the image, while the overlay and title remain above it.

**Lesson to preserve:**
- If artwork breaks again, do not assume the backend resolver is the primary problem.
- Verify the live image URL first.
- Then inspect the rendered card layer stack in the frontend before rewriting artwork-selection logic.

### Layout / Interaction Follow-ups

- **Chat drawer**: changed from `absolute` to `fixed` positioning so it anchors to the viewport rather than the full scrolling panel height.
- **Platform list**: removed the hard `slice(0, 10)` cap so later systems like Dreamcast, Naomi, and Atomiswave appear in the sidebar.
- **Collections removal**: deleting the Collections block shortened the sidebar and reduced visual clutter.

### Verification Used

- repeated `npm run build:frontend`
- multiple full `stop-aa.bat` / `start-aa.bat` recycles
- direct gateway image URL checks
- headless Chrome screenshots against `http://127.0.0.1:8787/assistants?agent=launchbox`
- live API verification that excluded platforms no longer appeared in `/api/launchbox/platforms?exclude_lora_specialized=1`

### Carry-Forward Rules

1. Keep LoRa practical. Do not put difficult one-off launch ecosystems back into this panel unless there is a clear customer reason.
2. Preserve the current artwork architecture: LaunchBox XML -> parser -> `ImageScanner` -> `game_id` image route.
3. For future artwork regressions, verify live route output and frontend layer order before inventing a new media system.
4. If backend exclusions change, keep frontend `isLoRaExcludedPlatform()` in sync so UI behavior and data behavior do not drift apart.

---
# ROLLING LOG â€” Arcade Assistant

## 2026-04-23 (Codex Session - Final Cleanup Checkpoint)

**Net Progress**: Shared `/api/ai/chat` is no longer part of the live product path. Frontend callers are gone, the Playnite Dewey overlay no longer uses it, and live Chuck chat does not depend on it. The gateway legacy AI routes now sit behind `AA_LEGACY_AI_CHAT_ENABLED`; default behavior is `410 LEGACY_AI_CHAT_DISABLED`, and old compatibility behavior remains available only when that env flag is explicitly set to `true`.

### Checkpoint Facts

- Shared `/api/ai/chat` and `/api/ai/chat/stream` are now **env-gated legacy compatibility surfaces only**
- Playnite Dewey overlay was migrated off `/api/ai/chat` and now calls `/api/local/dewey/chat` with `x-scope: state`
- Chuck live chat remains on `/api/local/chuck/chat`; the old Chuck bridge to `/api/ai/chat` is dormant, not live
- `docs/api/ai.md` and `tests/gateway/ai.routes.spec.js` were updated to reflect the gate
- full local execution of the gateway AI route test file is still blocked by missing `supertest` dependency resolution in this workspace

### Production Architecture Reminder

- LaunchBox XML, media, and plugin bridge are the **production source of truth**
- Arcade Assistant library/cache state is **derived and rebuildable**

---
## 2026-05-31 (Claude Session — Panel Hardening Campaign Kickoff)

**Net Progress:** Began the end-of-15-month panel-by-panel hardening campaign. Diagnosed and fixed the empty-response (`SecureAIClient returned an empty response` → HTTP 422) bug on **Dewey, Doc, and Chuck**. Root cause: the `gemini-2.0-flash → 2.5-pro` upgrade (commit `03636f5`) put panels on a thinking model that exhausts its output-token budget on hidden reasoning. Fixed Chuck/Wiz voice single-source-of-truth (Chuck = "Paulie"; Wiz narration → `'wiz'` profile). Created **`CODE_STANDARD.md`** (binding: fail loud / don't lie / leave the why) + mandatory pointer in all agent files.

**Open systemic issues:** (1) **Latency** — 2.5-pro thinks 5-15s before replying (the "magic-killer"); measured pro 4.7-8.6s vs flash 1.1-2.3s. Likely fix: add `thinkingConfig.thinkingBudget` to the `gemini-proxy` edge function (currently sends none → unbounded thinking) — **Antigravity's domain**. (2) Empty-response landmine still live in **wiz / gunner / lora / vicky / sam**. (3) Console Wizard panel chats as **Chuck** (its sidebar is wired to `CHUCK_PERSONA`).

**Plan & full state-of-play:** see **`HANDOFF_2026-05-31.md`** (repo root) — detailed handoff for the next Claude session and for Antigravity (Supabase owner; the 2.5-pro change was his at the owner's request). Method agreed: **punch-list per panel** (~5 items; fix → verify → move on, no sprawl), bounded contexts / **siloed-domains-shared-spine**, definition-of-done per panel (owner blesses by ear). **Next panel: LaunchBox LoRa.**

**Note:** No commits this session — the git remote points at the stale `Arcade-Assistant-Basement-Build` repo (~114k-line wrong diff); all changes are in the working tree pending connection of the correct remote.

---
## 2026-06-02 (Codex Session - Console Wizard Controller Scan + One-Click Guardrails)

**Net Progress:** Console Wizard / Controller Wizard was hardened after the one-click mapping button failed and Scan no longer detected the 8BitDo controller. Added scan fallback behavior, PactoTech / encoder-board identity handling, and locked one-click apply to certified emulator lanes only.

### What Changed

- **Device scanning:**
  - Added Windows PnP fallback for gamepad detection when pygame / HID enumeration is empty or incomplete.
  - Recognizes the 8BitDo Ultimate VID/PID `2DC8:3106` as the `8bitdo_ultimate` profile.
  - If live OS scan returns no gamepads, Console Wizard now falls back to saved Wizard gamepad preferences with `connected: false` instead of reporting nothing.
- **PactoTech mitigation:**
  - Encoder detection now uses a PowerShell PnP fallback when Python WMI / COM modules are unavailable.
  - Generic Xbox 360 / XInput devices are marked as Chuck-owned arcade encoders when authoritative Pacto / encoder topology is present.
  - The UI warns when a Chuck / arcade encoder is detected and avoids masking it with stale saved gamepad fallback.
- **One-click configure:**
  - `Configure All Wizard Targets` now applies only certified batch lanes: RetroArch, Dolphin, PCSX2, and PPSSPP.
  - Cemu, DuckStation, Redream, RPCS3, and Yuzu remain visible as audit / preview targets but are parked as `preview_only` until native writers and readback validators are certified.
  - Removed the unsafe impression that generic writers successfully configured emulators whose config formats were not certified.
- **Frontend:**
  - Added encoder warning status.
  - Scan / one-click UI now preserves real detected encoder identity and uses saved profile fallback only when no live devices exist.

### Verification Used

- `python -m pytest backend/tests/test_device_scanner.py backend/tests/test_encoder_detector.py backend/tests/test_encoder_board_registry.py backend/tests/test_console_wizard.py backend/tests/test_console_wizard_domains.py backend/tests/test_wiz_constitution.py -q` -> `111 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__ --runInBand` -> `16 suites passed`, `159 tests passed`
- `npm run build:frontend` -> passed with the existing `newsClient.js` Vite chunk warning only
- Live gateway `GET /api/local/console_wizard/devices` returned the saved 8BitDo preferences fallback when OS enumeration was empty
- Live gateway `POST /api/local/console_wizard/auto-configure-all` returned `preview_ready`: Dolphin / PCSX2 / RetroArch ready, PPSSPP unchanged, and Cemu / DuckStation / Redream / RPCS3 / Yuzu preview-only

### Carry-Forward Rules

1. If an 8BitDo is physically connected but not listed by Windows PnP, wake / pair / reconnect it first; Wizard can use saved prefs, but that does not prove live OS presence.
2. Keep PactoTech and other cabinet encoder boards in Controller Chuck's domain; do not let Console Wizard present them as handheld gamepads.
3. Before promoting any Cemu / DuckStation / Redream / RPCS3 / Yuzu lane from preview-only to apply, add a native writer plus readback validation test for that emulator.
4. The lower domain inventory can still show generic lane capability labels; the one-click result strip is now the authoritative batch-apply truth.

---
## 2026-06-02 (Codex Session - Per-User Controller Wizard Memory)

**Net Progress:** Controller Wizard now remembers handheld/gamepad mappings per Arcade Assistant user through the existing tendency system, while preserving the legacy machine-wide gamepad preference file as a fallback. This makes one-click configuration usable when Windows does not expose a live controller, but the UI and API now label that state as saved/not-live instead of pretending hardware was detected.

### What Changed

- **Preference storage:**
  - Added `backend/services/gamepad_preferences.py` as the shared persistence service.
  - Reads preferences in order: active user tendency memory, global `.aa/state/controller/gamepad_preferences.json`, then none.
  - Saves explicit Wizard gamepad preferences to both `panels.console_wizard.gamepad_preferences` and the global compatibility file.
  - Records successful one-click runs in `panels.console_wizard.last_known_good` for diagnostics and restore hints.
- **API contracts:**
  - Console gamepad preference, canonical, RetroArch preview, device scan, and auto-configure-all routes now accept `user_profile_id`.
  - Preference responses include `source`, `user_profile_id`, `connected`, and saved/not-live warnings.
  - Reads do not seed tendency files from global fallback; user memory is only written after an explicit save/apply path.
- **PactoTech / Chuck boundary:**
  - PactoTech and other cabinet encoders remain Chuck-owned and are never promoted into Wizard handheld gamepad identity.
  - If only a cabinet encoder is live, Wizard can still use a saved handheld mapping but reports that it is saved and not live.
- **Frontend:**
  - Console Wizard now uses `ProfileContext` user identity instead of static `/profiles/{id}/tendencies.json` reads for Wizard memory.
  - Gamepad setup and one-click requests pass the active `user_profile_id`.
  - Status text distinguishes user tendency mapping, machine fallback mapping, no saved mapping, no live controller, and Chuck-owned encoder detection.

### Verification Used

- `python -m py_compile backend/services/gamepad_preferences.py backend/routers/console.py backend/services/console_wizard_manager.py backend/routers/console_wizard.py` -> passed
- `python -m pytest backend/tests/test_console_gamepad_preferences.py backend/tests/test_console_gamepad_canonical.py backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch -q` -> `46 passed`
- `python -m pytest backend/tests/test_device_scanner.py backend/tests/test_encoder_detector.py backend/tests/test_encoder_board_registry.py backend/tests/test_console_gamepad_preferences.py backend/tests/test_console_gamepad_canonical.py backend/tests/test_console_wizard.py backend/tests/test_console_wizard_domains.py backend/tests/test_wiz_constitution.py -q` -> `135 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__ --runInBand` -> `16 suites passed`, `159 tests passed`
- `npm run build:frontend` -> passed with the existing `newsClient.js` Vite chunk warning only
- Live gateway `GET /api/local/console/gamepad/preferences?user_profile_id=dad` returned `source: global_fallback`, `connected: false`, and a saved/not-live warning.
- Live gateway `GET /api/local/console_wizard/devices?user_profile_id=dad` returned a saved 8BitDo preference fallback when OS enumeration was empty.
- Live gateway `POST /api/local/console_wizard/auto-configure-all` with `dry_run: true` and `user_profile_id: dad` returned `preview_ready`, `safe_to_apply: true`, with ready lanes for Dolphin, PCSX2, and RetroArch and preview-only parked lanes for Cemu, DuckStation, Redream, RPCS3, and Yuzu.
- In-app browser smoke on `http://127.0.0.1:8787/console-wizard` reloaded without panel error; clicking `CONFIGURE ALL WIZARD TARGETS` showed `Preview ready`, `No live controller detected`, and the machine fallback mapping label.

### Carry-Forward Rules

1. Saved mappings are allowed without live detection, but every API and UI path must keep them labeled as saved/not-live.
2. Do not auto-switch from a saved user preference to a different live controller identity without an explicit user save.
3. Last-known-good records are diagnostics and restore hints only; do not silently apply emulator writes at boot.
4. Cemu, DuckStation, Redream, RPCS3, and Yuzu remain parked from one-click apply until native writers and readback validators are certified.

---
## 2026-06-02 (Codex Session - Console Wizard Final Readiness Recheck)

**Net Progress:** Re-checked the Controller Wizard / Console Wizard panel after the per-user memory work. The backend contracts, frontend suite, production bundle, live gateway read endpoints, and live browser button flow all match the intended saved/not-live behavior.

### Verification Used

- `python -m py_compile backend/services/gamepad_preferences.py backend/routers/console.py backend/routers/console_wizard.py backend/services/console_wizard_manager.py` -> passed
- `python -m pytest backend/tests/test_console_gamepad_preferences.py backend/tests/test_console_gamepad_canonical.py backend/tests/test_console_wizard.py::TestAutoConfigureAllBatch -q` -> `46 passed`
- `python -m pytest backend/tests/test_device_scanner.py backend/tests/test_encoder_detector.py backend/tests/test_encoder_board_registry.py backend/tests/test_console_gamepad_preferences.py backend/tests/test_console_gamepad_canonical.py backend/tests/test_console_wizard.py backend/tests/test_console_wizard_domains.py backend/tests/test_wiz_constitution.py -q` -> `135 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__ --runInBand` -> `16 suites passed`, `159 tests passed`
- `npm run build:frontend` -> passed with the existing `newsClient.js` Vite chunk warning only
- Live gateway confirmed:
  - `GET /api/local/console/gamepad/preferences?user_profile_id=dad` -> `source: global_fallback`, `connected: false`
  - `GET /api/local/console_wizard/devices?user_profile_id=dad` -> saved 8BitDo fallback, `connected: false`
  - `GET /api/local/console/gamepad/canonical?user_profile_id=dad` -> canonical mapping available from global fallback, `connected: false`
  - `POST /api/local/console_wizard/auto-configure-all` dry run -> `preview_ready`, `safe_to_apply: true`, ready lanes for Dolphin, PCSX2, and RetroArch; PPSSPP unchanged; Cemu, DuckStation, Redream, RPCS3, and Yuzu preview-only
- In-app browser on `http://127.0.0.1:8787/console-wizard` confirmed no panel error, enabled `CONFIGURE ALL WIZARD TARGETS` button, visible `No live controller detected` warning, visible machine fallback label, and correct ready/unchanged lane chips after click.

### Final Readiness Note

The panel is ready for the intended preview path. I did not click `APPLY READY LANES` against live emulator configs during this recheck; apply behavior remains covered by guarded backend/frontend tests and the dry-run fingerprint path.

---
## 2026-06-02 (Codex Session - Controller Chuck Appliance Mapping V1)

**Net Progress:** Implemented the V1 Controller Chuck appliance path. Chuck can now preview and apply all Chuck-owned arcade emulator targets from `config/mappings/controls.json`, and it has a structured per-profile/per-game override path for AI requests like "swap these buttons for this game" without mutating the base cabinet map.

### What Changed

- **Chuck appliance renderer:**
  - Added `backend/services/chuck_appliance_mapping.py`.
  - Base source of truth remains `config/mappings/controls.json`.
  - V1 lanes are deterministic and Chuck-owned only: `mame`, `mame_gamepad`, `model2`, `supermodel`, `demul`, and `flycast_arcade`.
  - Preview reports ready / changed / missing / not installed / failed per lane instead of guessing.
  - Apply requires preview confirmation, sanctioned paths, backup before write, atomic replace, readback validation, and audit logging.
- **MAME path consistency:**
  - Chuck/controller MAME preview, apply, validate, and regeneration now agree on `Emulators/MAME/cfg/default.cfg`.
  - Regeneration backs up an existing MAME `default.cfg` before replacing it.
- **Per-user/per-game overrides:**
  - Added Chuck-owned override preview/apply/delete routes.
  - Overrides are saved under the active user's tendency file at `panels.controller_chuck.overrides`.
  - Override records are logical remaps with profile, game, enabled flag, reason/source, timestamps, and last apply summary.
  - Override apply renders emulator configs from the effective mapping but leaves `controls.json` unchanged.
  - Missing/stale game context returns `needs_game`; it does not silently save a game-specific override.
- **API routes:**
  - Added `POST /api/local/chuck/configure-all/preview`.
  - Added `POST /api/local/chuck/configure-all/apply`.
  - Added `POST /api/local/chuck/overrides/preview`.
  - Added `POST /api/local/chuck/overrides/apply`.
  - Added `DELETE /api/local/chuck/overrides/{override_id}`.
  - Config writes still reject voice mode at the backend boundary.
- **Frontend:**
  - Controller Chuck now passes the active `ProfileContext` user id into Chuck appliance requests.
  - Added `PREVIEW ALL` and `APPLY ALL` controls for Chuck targets.
  - Added a compact appliance status strip showing profile, game context, mapping source, override id, and target summary.
  - Added a separate override review card so profile/game overrides do not get confused with base `controls.json` edits.
  - Updated Chuck AI capability handling for `controls.configure_all` and `controls.profile_game_override`.
- **AI contract:**
  - Updated `prompts/controller_chuck.prompt` and `backend/services/chuck_constitution.py`.
  - Chuck now has structured action blocks for configure-all preview/apply, profile/game override preview/apply, and override removal.
  - Prompt explicitly forbids free-form emulator file edits and requires backend-validated structured remap intent.

### Verification Used

- `python -m py_compile backend/services/chuck_appliance_mapping.py backend/routers/chuck.py backend/routers/controller.py backend/services/chuck_constitution.py` -> passed
- `python -m pytest backend/tests/test_chuck_appliance_mapping.py -q` -> `4 passed`
- `python -m pytest backend/tests/test_chuck_appliance_mapping.py backend/tests/test_chuck_voice_write_rejection.py backend/tests/test_chuck_constitution.py -q` -> `28 passed`
- `node --test frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js` -> `51 passed`
- `esbuild` parse check for `ControllerChuckPanel.jsx`, `chuckContextAssembler.js`, and `chuckConfigPreviewLanes.test.js` -> passed
- Vite smoke check on `http://127.0.0.1:5173/assistants?agent=controller-chuck` confirmed the panel rendered with `PREVIEW ALL`, `APPLY ALL`, and the appliance status strip. Gateway `127.0.0.1:8787` was not running, so API/status calls showed expected proxy failures during this UI-only smoke.

### Carry-Forward Rules

1. Do not promote any new Chuck lane until it has a native renderer plus readback validation.
2. Do not mutate `controls.json` for profile/game overrides; render from the effective mapping only.
3. Voice can diagnose and stage previews, but backend write routes must continue rejecting voice apply/delete.
4. Missing emulator folders must stay honest as `not_installed` or `missing`; do not invent paths.
5. The Vite dev server is running at `http://127.0.0.1:5173`; the gateway/backend still need to be started separately for live API validation.

---
## 2026-06-02 (Codex Session - Controller Chuck Diagnostic Mode V1)

**Net Progress:** Implemented Chuck-only Diagnostic Mode V1 as a read-only cabinet input test flow. Chuck can now start a guided input listener from voice or the visible diagnostic UI, confirm the physical input it sees, report wrong-source input, and time out with wiring/USB guidance without writing emulator configs or mutating `config/mappings/controls.json`.

### What Changed

- **Chuck diagnostic state machine:**
  - Added local diagnostic input-test state: `idle`, `listening`, `detected`, `missed`, and `complete`.
  - `useInputDetection` is enabled only while normal Input Learn is active or while a diagnostic input test is listening.
  - Ordinary input detection does not speak; diagnostic speech only happens inside an active test.
  - Detection dedupes by event timestamp and uses a short speech cooldown.
- **Voice and UI trigger path:**
  - Added the read-only `controls.input_test` Chuck capability.
  - Voice requests like `test P1 button 1` now get a deterministic structured action block before model fallback.
  - Added `TEST NEXT INPUT` in Chuck Diagnosis Mode for “press anything and tell me what you see.”
  - Added visible diagnostic status copy for listening, detected input, wrong input, wrong source, first timeout, and second timeout.
- **Sidebar safety plumbing:**
  - Added optional `autoExecuteCapabilityAction(action, context)` to `EngineeringBaySidebar`.
  - Chuck opts in only for `controls.input_test` start/cancel while in voice/Diagnosis Mode.
  - All write-capable actions still use the existing queued execution and backend confirmation path.
  - Auto-executed local diagnostic actions suppress duplicate sidebar speech so Chuck does not double-talk.
- **AI contract:**
  - Updated `prompts/controller_chuck.prompt` and `backend/services/chuck_constitution.py`.
  - `controls.input_test` is registered as readable, voice-allowed, and non-writing.
  - Voice write rejection for Chuck apply/delete/write routes remains unchanged.

### Verification Used

- `python -m py_compile backend/services/chuck_constitution.py` -> passed
- `python -m pytest backend/tests/test_chuck_constitution.py backend/tests/test_chuck_service_constitution.py -q` -> `18 passed`
- `python -m pytest backend/tests/test_chuck_appliance_mapping.py backend/tests/test_chuck_voice_write_rejection.py -q` -> `15 passed`
- `node --test frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js` -> `53 passed`
- `npx esbuild frontend/src/panels/controller/ControllerChuckPanel.jsx --bundle --format=esm --outfile=$env:TEMP/chuck-panel-check.js --log-level=error` -> passed
- `npx esbuild frontend/src/panels/_kit/EngineeringBaySidebar.jsx --bundle --format=esm --outfile=$env:TEMP/sidebar-check.js --log-level=error` -> passed
- Browser smoke on fresh Vite server `http://127.0.0.1:5174/assistants?agent=controller-chuck` confirmed the source-built Chuck panel renders without panel error and shows the current `PREVIEW ALL`, `APPLY ALL`, Input Learn, and appliance status UI. The browser automation saw the Diagnosis Mode toggle but timed out clicking it, so the mode-only `TEST NEXT INPUT` visibility is covered by the static frontend wiring test.

### Carry-Forward Rules

1. Diagnostic Mode V1 is test-only and read-only; it must not write configs, apply mappings, or mutate `controls.json`.
2. Keep Wizard Diagnostic Mode separate; this pass intentionally changed Chuck only.
3. Keep `controls.input_test` as the only Chuck capability allowed to auto-execute from voice.
4. Voice may diagnose and start/cancel input tests, but apply/restore/delete/write requests must still be routed to chat confirmation and backend write guards.
5. A clean Vite dev server for this smoke is running at `http://127.0.0.1:5174`; gateway `127.0.0.1:8787` is also responding but was serving an older built frontend bundle during the smoke.

---
## 2026-06-02 (Codex Session - Controller Wizard Diagnostic Mode V1)

**Net Progress:** Implemented Wizard Diagnostic Mode V1 using the same safety standard as Chuck, but kept it Wizard-owned and handheld/gamepad-only. Wizard can now start a read-only guided gamepad input test from voice or the Diagnostic Mode UI, confirm the expected button it sees, report a different input, warn when a Chuck/cabinet device is detected, and time out with controller connection guidance. No emulator configs are written and no saved mappings are mutated.

### What Changed

- **Wizard diagnostic state machine:**
  - Added local input-test state: `idle`, `listening`, `detected`, `missed`, and `complete`.
  - Uses the browser Gamepad API only while a guided Wizard diagnostic test is active.
  - Detection covers common handheld/gamepad buttons, D-pad inputs, triggers, shoulder buttons, and stick axes.
  - Repeated held inputs are deduped, and Wizard speech uses a short cooldown to avoid chatter.
- **Voice and UI trigger path:**
  - Added read-only `gamepad.input_test` to the Wizard capability registry.
  - Voice requests like `test A button` now produce a deterministic `wizard_capability_action` before model fallback.
  - Added `TEST NEXT GAMEPAD INPUT` while Wizard Diagnosis Mode is active.
  - Added a visible Wizard diagnostic status strip showing live controller label, saved mapping label, ignored cabinet-device count, and the current test result.
- **Sidebar safety plumbing:**
  - Wizard now opts into `EngineeringBaySidebar.autoExecuteCapabilityAction` only for `gamepad.input_test` start/cancel in voice or active Diagnosis Mode.
  - Preview/apply/restore remain chat-only and still use existing guarded execution paths.
  - Auto-executed local input tests suppress duplicate sidebar speech.
- **AI contract:**
  - Updated `prompts/controller_wizard.prompt` and `backend/services/wiz_constitution.py`.
  - `gamepad.input_test` is registered as readable, voice-allowed, and non-writing.
  - Voice write rejection for Wizard preview/apply/restore routes remains unchanged.

### Verification Used

- `python -m py_compile backend/services/wiz_constitution.py` -> passed
- `python -m pytest backend/tests/test_wiz_constitution.py -q` -> `18 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizCapabilityConstitution.test.js frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js frontend/src/panels/console-wizard/__tests__/autoConfigurePrimaryFlow.test.js` -> `3 suites passed`, `17 tests passed`
- `npx esbuild frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx --bundle --format=esm --outfile=$env:TEMP/wiz-panel-check.js --log-level=error` -> passed
- `npx esbuild frontend/src/panels/_kit/EngineeringBaySidebar.jsx --bundle --format=esm --outfile=$env:TEMP/sidebar-check.js --log-level=error` -> passed
- `npm run build:frontend` -> passed with the existing `newsClient.js` Vite chunk warning
- Chuck regression:
  - `python -m pytest backend/tests/test_chuck_constitution.py backend/tests/test_chuck_appliance_mapping.py -q` -> `20 passed`
  - `node --test frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js` -> `53 passed`
- Browser smoke on `http://127.0.0.1:5174/console-wizard` confirmed the source-built Wizard panel renders with Console Wizard and configure-all UI. The dev frontend reported the backend offline, so live API status and the Diagnosis toggle click were not treated as valid backend/UI-flow verification in this pass; compiled/static tests cover the mode wiring.

### Carry-Forward Rules

1. Wizard Diagnostic Mode V1 is test-only and read-only; it must not write emulator configs or save mappings.
2. Keep Wizard and Chuck diagnostic input tests siloed: Wizard owns handheld/gamepad checks, Chuck owns cabinet/control-panel checks.
3. Keep `gamepad.input_test` as the only Wizard capability allowed to auto-execute from voice.
4. Voice may diagnose and start/cancel input tests, but Wizard preview/apply/restore requests must still route to chat confirmation and backend write guards.
5. Browser Gamepad API cannot reliably distinguish a spoofed Pacto/Paxco board from a real Xbox controller if the OS exposes the exact same identity; the user-facing Wizard ignore dropdown remains the correct ambiguity control.

---
## 2026-06-03 (Codex Session - LED Blinky Appliance, Device Doctor, AI, and Diagnostic Proof V1)

**Net Progress:** Advanced LED Blinky from a feature panel toward an appliance-grade cabinet panel. The work established a strict No-Chuck boundary, made logical-to-physical LED orientation UI-only and output-first, added LED-Wiz Device Doctor repair/readiness flows, aligned Blinky's AI action contract, and implemented Diagnostic Proof Mode as a hands-free real-cabinet troubleshooting workflow.

### What Changed

- **No-Chuck LED boundary:**
  - LED Blinky no longer treats cabinet input detection, encoder reads, `controls.json`, or Controller Chuck as part of LED orientation or LED diagnosis.
  - Blinky prompt and knowledge now route button/input/encoder issues outside LED Blinky instead of coupling LED outputs to control wiring.
  - The legacy learn-wizard path was quarantined into a UI-only LED output wizard: blink output, user clicks the matching logical LED in the screen map, then Arcade Assistant saves LED channel mapping.

- **LED orientation and export hardening:**
  - `configs/ledblinky/led_channels.json` remains the Arcade Assistant source of truth for learned LED output mapping.
  - Orientation finish now applies the readable JSON channel map, runs LEDBlinky export translation, validates the generated XML, and reports the exact files touched.
  - Current user-facing language was moved from "press the blinking button" to output-first "click what is blinking on the screen map."

- **LED-Wiz Device Doctor V1:**
  - Added Device Doctor status and repair service for the failure case where Windows sees `VID_FAFA&PID_00F0` / `GGG LED-Wiz` but commercial `LEDBlinky.exe` reports `No LED Controllers Detected`.
  - Added status layers for Windows/HID LED-Wiz presence, Arcade Assistant direct detection, shim/runtime facts including `ledwiz_daemon.exe`, and commercial LEDBlinky process/settings/log state.
  - Added read-only `GET /api/local/led/device-doctor/status` and guarded `POST /api/local/led/device-doctor/repair`.
  - Repair backs up `LEDBlinky/Settings.ini`, sets `LEDControllersOverride=LW`, ensures `NoLEDs=0`, refuses unsafe/active-game states, and validates through LEDBlinky after repair.

- **Blinky appliance AI action model:**
  - Aligned `blinky.prompt`, `prompts/blinky_knowledge.md`, and `backend/services/blinky_constitution.py` on the `blinky_capability_action` schema.
  - Replaced stale `/api/led/...` hints with mounted `/api/local/led/...` routes.
  - Added AI-visible actions for appliance readiness, Roll Call, LEDBlinky export status/sync, Device Doctor repair, game-profile read, and diagnostic proof history/start/record.
  - Added two-step voice confirmation for persistent writes and repair-like actions. Read-only and temporary actions can run by voice; profile/channel/export/repair writes require a pending action plus a confirmation phrase.
  - Added `GET /api/local/led/appliance-readiness` so Blinky can summarize LED-Wiz presence, Device Doctor, shim daemon, commercial LEDBlinky, channel JSON, XML validation, active-game safety, and next action.

- **Diagnostic Proof Mode V1:**
  - Added `backend/services/led_diagnostic_proof_service.py`.
  - Added proof endpoints:
    - `POST /api/local/led/diagnostics/proof/pulse`
    - `POST /api/local/led/diagnostics/proof/result`
    - `GET /api/local/led/diagnostics/proof/history`
  - Proof flow resolves spoken/logical labels like `P2 Button 4` against `configs/ledblinky/led_channels.json`, pulses the mapped LED output, asks the operator what happened, and records the evidence.
  - Proof evidence is written as one readable JSON object per line under `.aa/diagnostics/ledblinky/led_proof_log.jsonl`.
  - Evidence fields include timestamp, proof id, logical button, expected label, device id, channel, command success, observed result, observed label, spoken phrase, likely cause, and note.
  - Diagnostic voice answers now route directly into proof result recording for `yes`, `no`, `wrong button`, `dim`, `flickering`, and `not sure`.
  - Blinky now states the hardware truth honestly: LED-Wiz cannot directly prove loose wires or continuity. Diagnostic Proof Mode combines a command result with operator visual confirmation.

### Verification Used

- `python -m py_compile backend/services/led_diagnostic_proof_service.py backend/routers/led.py backend/services/blinky_constitution.py backend/services/blinky_chat_service.py` -> passed
- `python -m pytest backend/tests/test_led_diagnostic_proof_service.py backend/tests/test_blinky_constitution.py -q` -> `39 passed`
- `python -m pytest backend/tests/test_led_diagnostic_proof_service.py backend/tests/test_led_mapping_service.py backend/tests/test_led_device_doctor_service.py backend/tests/test_blinky_constitution.py backend/tests/test_led_blinky_translator.py backend/tests/test_led_engine_diagnostics.py backend/tests/test_blinky.py backend/tests/test_blinky_chat_service.py backend/tests/test_blinky_game_stop_lifecycle.py -q` -> `108 passed`
- `node --test frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js` -> `8 passed`
- `npm run build` from `frontend/` -> passed with the existing `newsClient.js` Vite dynamic/static import warning only
- `git diff --check` on the LED proof, Blinky prompt/constitution, panel dispatcher, sidebar voice, context assembler, client, and tests -> passed with line-ending warnings only

### Live Acceptance Still Needed

- Run Device Doctor against the physical LED-Wiz board and confirm it reports Windows/AA board presence and the commercial LEDBlinky mismatch correctly.
- Run the one-click repair only after confirming no active game lighting is in progress.
- Run live voice proof: "Blinky, test P2 Button 4", then answer "no" or "wrong button" and verify `.aa/diagnostics/ledblinky/led_proof_log.jsonl` records the expected result.
- Confirm a real LEDBlinky port pulse is visible on the cabinet after mapping/export is complete.

### Carry-Forward Rules

1. Controller Chuck, encoder boards, physical button input, and `controls.json` remain out of LED Blinky scope.
2. LEDBlinky.exe remains the gameplay lighting authority; Arcade Assistant learns, audits, previews, repairs setup, exports, and runs temporary diagnostics.
3. Diagnostic Proof Mode is evidence logging only. It must not edit mappings, profiles, exports, LEDBlinky settings, or emulator configs.
4. Never claim LED-Wiz detected a loose wire, current flow, continuity, or per-output load telemetry. Say Blinky commanded the output and the operator visually confirmed the result.
5. Persistent writes and repair-like LED actions must keep two-step confirmation. Voice proof-result logging is allowed because it records observations only.

---
## 2026-06-03 (Codex Session - Doc Pre-Audit and Next-Session Marker)

**Net Progress:** Completed a planning pre-audit for Doc / System Health after finishing the LED Blinky appliance pass. No Doc implementation changes were made in this pass. Created the empty next-session marker file `CODEX_ORDER_DOC_PREAUDIT_NEXT_SESSION.md` so the next Codex session can be started by referencing that file and moving into Plan mode for Doc Appliance-Grade V1.

### Findings

- **Doc is the right next panel.**
  - It is the second-smallest major panel surface after Vicky by rough file/line footprint.
  - Unlike Vicky, Doc is central to the whole cabinet because it should explain whether the cabinet is ready, degraded, blocked, or needs operator attention.
  - Doc has useful raw telemetry, but it is under-productized compared with Blinky, Chuck, Wizard, Sam, and LoRa.

- **Current useful Doc surface exists:**
  - Frontend panel: `frontend/src/panels/system-health/SystemHealthPanel.jsx`.
  - AI context assembler: `frontend/src/panels/system-health/docContextAssembler.js`.
  - Health API client: `frontend/src/services/systemHealthApi.js`.
  - General health routes: `backend/routers/health.py`.
  - Doc diagnostics routes: `backend/routers/doc_diagnostics.py`.
  - Chat route/service: `backend/routers/doc.py`, `backend/services/doc_service.py`.
  - Safety/capability registry: `backend/services/doc_constitution.py`.
  - Prompt: `prompts/doc.prompt`.

- **Main product gap: no canonical appliance-readiness verdict.**
  - Doc has `/api/local/health/summary`, `/performance`, `/hardware`, `/alerts/*`, and `/diagnose`, but no single source that says: cabinet status, blockers, warnings, evidence, and one next action.
  - The current panel builds a local "quick diagnosis" in frontend code, but that logic should be backed by a backend service if Doc is going to be the cabinet truth teller.

- **`/api/local/health/diagnose` needs modernization.**
  - It still checks older paths such as `config/led/led_config.json`, `config/emulators`, and `config/launchers.json`.
  - Those checks do not reflect newer panel contracts, including LED Blinky Device Doctor, LED channel/export readiness, Wizard saved/not-live gamepad state, Chuck appliance mapping, or LoRa's newer LaunchBox/plugin truth.

- **Prompt and constitution are out of sync.**
  - `backend/services/doc_constitution.py` already defines a real Doc capability registry with readable, writable, and route-only tiers.
  - `prompts/doc.prompt` still says Doc should not emit action blocks and that Doc has no verified production repair endpoint.
  - That conservative prompt is safe, but it prevents Doc from behaving like the more mature panels that use structured capability actions.

- **No `doc_capability_action` dispatch yet.**
  - `SystemHealthPanel.jsx` explicitly documents that `onCapabilityAction` is intentionally not wired for Doc.
  - The shared sidebar can parse generic `*_capability_action` blocks, but Doc does not yet have the client dispatcher that Blinky/Chuck/Wizard use for GUI-equivalent actions.

- **Diagnostic Mode needs a clearer difference.**
  - Current Doc is always diagnostic-flavored.
  - Useful V1 distinction:
    - Regular mode: explain health, answer questions, summarize active state.
    - Diagnostic mode: hands-free triage, one issue at a time, evidence first, next action only.

### Recommended Next Plan

1. Build a backend `DocReadinessService`.
2. Add `GET /api/local/health/appliance-readiness`.
3. Make the readiness payload combine gateway/backend status, drive root, manifest, LaunchBox/plugin bridge, emulator/ROM/BIOS paths, CPU/RAM/disk, hardware, active alerts, and cross-panel blockers.
4. Update `docContextAssembler.js` so Doc sees appliance readiness first, then raw telemetry.
5. Align `doc.prompt` and `doc_constitution.py` around `doc_capability_action`.
6. Add read-only Doc actions first: readiness, summary, diagnose, performance, processes, hardware, active alerts, alert history.
7. Keep writes conservative: alert dismiss and optimize remain chat-confirmed only; no fake repair endpoints.
8. Add frontend nonvisual dispatcher support in `SystemHealthPanel.jsx` and `systemHealthApi.js`.
9. Add tests proving voice can read Doc diagnostics but cannot dismiss alerts or queue optimization.

### Carry-Forward Rules

1. Do not start Doc with a GUI redesign. Start with backend truth, AI self-awareness, and capability wiring.
2. Do not invent repair behavior. Doc may diagnose and route, but only real guarded endpoints can be actioned.
3. Doc should be the cabinet-level truth teller, not the owner of other panels' configs.
4. For cross-panel faults, Doc should cite the evidence and route to the owning panel rather than editing that panel directly.
5. The empty marker file for next session is `CODEX_ORDER_DOC_PREAUDIT_NEXT_SESSION.md`.

---
## 2026-06-03 (Codex Session - Doc Appliance-Grade V1 Implementation)

**Net Progress:** Implemented Doc Appliance-Grade V1 as the cabinet-level truth teller. Doc now reports whether the cabinet is ready, degraded, or blocked; cites evidence; names the owner panel; offers one safe next action; and keeps V1 read-only for diagnostic/voice flows except for existing chat/UI-confirmed alert dismiss and optimization request paths.

### What Changed

- **Backend readiness truth:**
  - Added `backend/services/doc_readiness_service.py`.
  - Added `GET /health/appliance-readiness`.
  - Readiness payload includes `status`, `summary`, `blockers`, `warnings`, `evidence`, `issues`, `next_action`, `owner_panel`, and `timestamp`.
  - Readiness combines current health summary, gateway/backend state, configured root, manifest/policy state, LaunchBox/plugin readiness, emulator/ROM/BIOS paths, CPU/RAM/disk, hardware, alerts, and cross-panel signals.
  - Added deterministic owner routing for Doc, Chuck, Wiz, LoRa, Blinky, Gunner, Vicky, Sam, and Dewey.

- **Diagnosis modernization:**
  - Modernized `/health/diagnose` so it delegates to `DocReadinessService` instead of stale checks like `config/led/led_config.json`, `config/emulators`, and `config/launchers.json`.
  - Preserved a legacy-compatible diagnosis response shape while adding the appliance readiness object.
  - Exposed gateway routes:
    - `GET /api/local/health/appliance-readiness`
    - `GET /api/local/health/diagnose`

- **Doc AI awareness and safety contract:**
  - Updated `backend/services/doc_constitution.py` with `doc.appliance_readiness`.
  - Injected `docConstitution` into Doc's system prompt context.
  - Injected live appliance readiness into Doc chat context from `backend/routers/doc.py`.
  - Aligned `prompts/doc.prompt` with the constitution:
    - Reads are allowed.
    - Voice cannot write.
    - Alert dismiss and optimization request remain chat/UI-confirmed only.
    - Real repairs belong to the owning panel, not Doc.

- **Read-only Doc actions:**
  - Added first-pass `doc_capability_action` support in the System Health panel.
  - Supported read actions: readiness, summary, diagnose, performance, processes, hardware, active alerts, and alert history.
  - Non-read/write Doc actions are blocked by the panel dispatcher in V1.

- **Diagnostic Mode hybrid workflow:**
  - Added visible Appliance Readiness card to Doc/System Health.
  - Added `What's Wrong?` CTA and readiness refresh.
  - Diagnostic Mode now runs readiness plus diagnosis, activates the visible `DIAG ACTIVE` state, shows evidence, names the owner panel, and shows one next safe action.
  - Closing the chat drawer exits the panel-level Diagnostic Mode state and returns Doc to passive monitoring.
  - `EngineeringBaySidebar` now exposes optional diagnostic controls to parent panels without changing existing panel behavior.

### Verification Used

- `python -m py_compile backend/services/doc_readiness_service.py backend/routers/health.py backend/routers/doc.py backend/services/doc_service.py backend/services/doc_constitution.py` -> passed
- `python -m pytest backend/tests/test_doc_readiness_service.py backend/tests/test_doc_health_routes.py backend/tests/test_doc_constitution.py backend/tests/test_doc_diagnostics.py -q` -> `49 passed`
- `npm test -- gateway/tests/healthProxy.spec.js frontend/src/services/__tests__/systemHealthApi.test.js --runInBand` -> `2 suites passed`, `4 tests passed`
- `npx esbuild frontend/src/panels/system-health/SystemHealthPanel.jsx --bundle --format=esm --outfile=$env:TEMP/doc-panel-check.js --log-level=error` -> passed
- `node --check gateway/routes/healthProxy.js` -> passed
- `npm run build:frontend` -> passed with the existing Dewey `newsClient.js` Vite mixed static/dynamic import warning
- Browser smoke at `http://127.0.0.1:5173/assistants?agent=doc` confirmed Appliance Readiness renders, `What's Wrong?` enters `DIAG ACTIVE`, owner/next action are visible, and no panel error occurs.
- Live gateway checks confirmed:
  - `GET http://127.0.0.1:8787/api/local/health/appliance-readiness` -> `200`
  - `GET http://127.0.0.1:8787/api/local/health/diagnose` -> `200`

### Live Result Observed

- Doc currently reports `Cabinet Degraded`.
- Main issue: `29/63 configured emulator paths validated.`
- Owner panel: `Wiz`.
- Next action: open Wiz to review emulator executable paths.

### Carry-Forward Rules

1. Doc is not a repair bot in V1. It diagnoses, explains, cites evidence, and routes to the owner panel.
2. Diagnostic Mode remains hands-free/read-only by default. Voice cannot dismiss alerts, optimize, repair configs, restart services, or mutate other panels.
3. Alert dismiss and optimization request remain existing chat/UI-confirmed mutations with existing guards.
4. Add new Doc actions only when they map to real guarded capabilities; do not invent repair endpoints.
5. Keep Doc's canonical truth backend-owned through `DocReadinessService`, not a frontend-only quick diagnosis.

---
## 2026-06-03 (Codex Session - Dewey Latest News Appliance-Grade V1)

**Net Progress:** Implemented the Dewey Latest News appliance pass. The news panel now has stable article identity, source health, guarded refresh, article-aware Dewey chat, inline source/citation cards, and Retro Shooter-aligned light-gun recommendation policy.

### What Changed

- **News backend reliability:**
  - Added `backend/services/gaming_news_service.py` for RSS fetching, cache state, article IDs, summary sanitization, filtering, source health, and cache metadata.
  - Reworked `backend/routers/gaming_news.py` into a thin route layer over the service.
  - RSS feeds now fetch in parallel and report per-source `ok`, `empty`, `error`, or `not_fetched` status.
  - `POST /api/local/news/refresh` now requires `x-scope: state`.

- **Dewey News Chat grounding:**
  - Added `POST /api/local/dewey/news/chat` SSE route.
  - News chat now receives structured article context instead of hiding headlines inside `preference_summary`.
  - Final SSE events can include `cited_articles` for frontend source cards.
  - Dewey is instructed to use supplied RSS context for current-news claims and to say when the cache is stale, empty, or partial.

- **Latest News panel workflow:**
  - Added article actions: `Ask Dewey`, `Summarize`, `Why it matters`, `Arcade connection`, and `Open source`.
  - Added cache/source status and guarded refresh UI.
  - Updated `NewsChatSidebar` to preserve the selected story, show quick actions, render cited source cards inline, and expose stop-audio.
  - Replaced the generic Dewey chat hook path with the dedicated news chat endpoint.
  - Removed the stale by-source UI path and fixed the prior `newsClient.js` mixed static/dynamic import warning.

- **Recommendation policy:**
  - Updated `prompts/dewey.prompt` and `prompts/dewey_knowledge.md` so Dewey defaults light-gun recommendations to Retro Shooter.
  - Sinden/Gun4IR are no longer recommended unless the user explicitly asks for comparison or historical context.

### Verification Used

- `python -m py_compile backend/services/gaming_news_service.py backend/routers/gaming_news.py backend/routers/dewey_chat.py` -> passed
- `python -m pytest backend/tests/test_gaming_news_service.py backend/tests/test_gaming_news_router.py backend/tests/test_dewey_news_chat.py backend/tests/test_dewey_media_intent.py -q` -> `26 passed`
- `npm test -- frontend/src/services/__tests__/newsClient.test.js tests/frontend/newsChatUtils.test.js tests/frontend/deweyMediaUtils.test.js --runInBand` -> `3 suites passed`, `18 tests passed`
- `npx esbuild frontend/src/panels/dewey/news/GamingNews.jsx --bundle --format=esm --outfile=$env:TEMP/gaming-news-check.js --log-level=error` -> passed
- `npx esbuild frontend/src/panels/dewey/news/NewsChatSidebar.jsx --bundle --format=esm --outfile=$env:TEMP/news-chat-sidebar-check.js --log-level=error` -> passed
- `npm run build:frontend` -> passed; the previous Dewey news mixed import warning is gone.

### Carry-Forward Rules

1. Do not disturb Dewey's chip system when continuing media/news work.
2. Latest News chat should remain grounded in RSS context first; no free web browsing in this V1 path.
3. Story media and source cards should appear where the user asked the question, preserving conversation place.
4. Light-gun recommendations should default to Retro Shooter unless the user asks for a comparison.

---
## 2026-06-03 (Codex Session - Dewey Voice, Video Snaps, and Fast Media Handoff)

**Net Progress:** Implemented the first Dewey Voice + Video Snap A1 pass, corrected the Dewey voice profile back away from Adam, and began the next Fast Media pass. The fast-media work is intentionally paused mid-implementation at the user's request; complete the remaining route/frontend/test work before treating it as ready for cabinet testing.

### Completed: Dewey Voice + Video Snap A1

- **Gameplay/video intent:**
  - Updated the deterministic LaunchBox resolver so plain gameplay requests prefer local LaunchBox video snaps.
  - Explicit still wording such as screenshot, picture, image, photo, or still continues to prefer gameplay screenshots.
  - Missing local video snaps fall back to gameplay screenshots instead of failing the turn.

- **Dewey media objects and inline rendering:**
  - Extended Dewey media normalization to preserve `kind: "video"`, `videoUrl`, `poster`, and `mediaFolder`.
  - Updated inline archive cards to render click-to-play `<video controls playsInline preload="metadata">`.
  - Kept autoplay off.
  - Kept the top carousel secondary; the inline chat answer remains the primary response surface.

- **Voice capture and TTS plumbing:**
  - Tuned Dewey voice capture to the Blinky-like thresholds:
    - `silenceDurationMs: 1500`
    - `minSpeechMs: 500`
    - `chunkIntervalMs: 250`
  - Centralized Dewey speech through gateway `voice_profile: "dewey"` while retaining filler trimming in `speakAsDewey()`.
  - Added gateway support for the Dewey voice profile on `/api/voice/tts`.

### Completed: Dewey Voice ID Correction

- Restored local `DEWEY_VOICE_ID` away from the Adam/default voice and back to the prior Dewey-specific voice value.
- Updated the FastAPI TTS router fallback to match the gateway Dewey fallback.
- Added regression coverage so future TTS profile refactors do not silently return Dewey to Adam.

### Verification Used For Completed Voice/Video Work

- `npm test -- gateway/tests/dewey_media_resolver.spec.js gateway/tests/tts.dewey_profile.spec.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js frontend/src/services/__tests__/ttsClient.test.js --runInBand` -> passed
- `npm test -- gateway/tests/tts.dewey_profile.spec.js frontend/src/services/__tests__/ttsClient.test.js --runInBand` -> passed after voice ID correction
- `python -m pytest backend/tests/test_tts_voice_profiles.py` -> passed
- `python -m py_compile backend/routers/tts.py` -> passed
- `node --check gateway/routes/tts.js` -> passed
- `node --check gateway/services/launchboxIndex.js` -> passed before the later fast-media edits
- Frontend production preview loaded Dewey at `http://127.0.0.1:4174/assistants?agent=dewey&mode=overlay` with no current-page console errors.

### In Progress: Dewey Fast Media + Video Snap Pass

- **Plan accepted:** Broaden Dewey media intent, build a LaunchBox video snap manifest, add faster title matching, render local media before the LLM finishes, keep timing diagnostics logs-only, and add a browser-playable `/api/launchbox/video/*` route.
- **User-locked product choices:**
  - Render fast media in the same assistant turn, then update that same turn with Dewey's fuller text.
  - Keep diagnostics in logs only.
  - Do not treat bare `play Pac-Man` as a Dewey media or launch request; only video-cued phrases like play video, video snap, clip, footage, playing, or show it moving trigger media.

- **Partially applied code changes before pause:**
  - Broadened gateway media intent wording in `gateway/services/launchboxIndex.js`.
  - Added `ApplicationPath` / `ROMPath` extraction and compact/ROM-style title aliases in `gateway/services/launchboxIndex.js`.
  - Began an in-memory LaunchBox video manifest in `gateway/services/launchboxIndex.js`.
  - Replaced `findVideoFile()` with manifest-backed lookup in `gateway/services/launchboxIndex.js`.
  - Added conservative trigram fallback scaffolding in `gateway/services/launchboxIndex.js`.
  - Started passing `diagnostics`, `manifestHit`, `selectedVideoFilename`, and `matchStrategy` through `gateway/routes/deweyResolve.js`.
  - Broadened frontend Dewey media intent helper wording in `frontend/src/panels/dewey/deweyMediaUtils.js`.
  - Broadened legacy Dewey chat media detector wording in `backend/routers/dewey_chat.py`.

### Not Yet Complete / Next Required Steps

1. Finish and syntax-check `gateway/services/launchboxIndex.js`; the richer `extractSubjectMatch()` return shape was being adjusted when work paused.
2. Add the real gateway `GET /api/launchbox/video/*` route before the generic LaunchBox proxy, with safe path resolution, MIME types, and byte-range support.
3. Finish same-turn early media rendering in `frontend/src/panels/dewey/DeweyPanel.jsx` using the existing `updateMessageById()` helper.
4. Add/update tests for broadened intent, still-image override precedence, manifest lookup, title alias/fuzzy matching, video route range delivery, and same-turn frontend media update.
5. Run focused verification after completion:
   - `node --check gateway/services/launchboxIndex.js gateway/routes/deweyResolve.js gateway/server.js`
   - `python -m py_compile backend/routers/dewey_chat.py`
   - `npm test -- gateway/tests/dewey_media_resolver.spec.js tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js --runInBand`
   - Add and run the new video-route gateway test once implemented.

### Carry-Forward Rules

1. Do not disturb Dewey's chip system.
2. Video snaps should come from local LaunchBox media first; no YouTube/internet video search in this pass.
3. Inline chat media is the primary answer surface; carousel remains secondary.
4. Bare launch/play game requests remain outside Dewey's read-only historian role.
5. Treat the current Fast Media code as in-progress until the remaining route/frontend/tests are completed and verified.

---
## 2026-06-04 (Codex Session - ScoreKeeper SAM Appliance-Grade V1 Implementation)

**Net Progress:** Implemented the backend-first ScoreKeeper SAM appliance-grade V1 pass. SAM now has deterministic local truth for active player context, tournament history, event evidence, MAME readiness, and AI capability awareness. The pass kept the existing tournament/player string contract intact and added richer records beside it rather than replacing old files.

### What Changed

- **SAM-owned write safety:**
  - Replaced ScoreKeeper's shared Chuck helper import with a local SAM route guard that delegates to `backend/services/sam_constitution.py`.
  - Voice-mode write requests now reject through SAM's own constitution for score submit, tournament create/report/archive, review, undo, restore, initials, hidden scores, household management, and manual MAME sync.
  - Session start/end remain voice-allowed by SAM's constitution, but now require `x-scope: state`.

- **Player context truth:**
  - Added `backend/services/sam_player_context.py`.
  - Resolves active Vicky/ScoreKeeper session first, then primary profile, then profile user file, then Guest.
  - Produces readable records shaped as display name, user ID, initials, source, seat, and consent.
  - Tournament roster records are generated in bracket order while keeping `players` as the old string list.

- **Tournament records and event ledger:**
  - Added `backend/services/sam_tournament_history.py`.
  - New tournament files keep old fields:
    - `players`
    - match `player1`, `player2`, `winner`
  - New additive fields include:
    - `player_records`
    - match `player1_record`, `player2_record`, `winner_record`
    - `reported_at`, `reported_by`, `source`, optional `score_text`
    - `champion_record`, `completed_at`, `archived_by`
  - Added append-only local ledger:
    - `.aa/state/scorekeeper/tournament_events.jsonl`
  - Ledger events include tournament created, match reported, champion declared, and tournament archived.

- **Read-only tournament history API:**
  - Added `GET /api/local/scorekeeper/tournaments/history`.
  - Filters supported:
    - `query`
    - `game`
    - `player`
    - `date_from`
    - `date_to`
    - `limit`
  - History lookup normalizes both new enriched tournament files and old plain-name files.
  - SAM can now answer local-record questions like who won a tournament, who won finals/semifinals, and who beat whom without treating it as AI memory.

- **MAME readiness payload:**
  - Added `backend/services/sam_mame_readiness.py`.
  - Added `GET /api/local/scorekeeper/mame/readiness`.
  - Payload consolidates watcher status, watched dirs, hi2txt path/existence, supported-game matrix proof, synced ROM/score counts, requested ROM proof, warnings/blockers, and manual fallback.
  - This gives SAM one appliance-readable MAME truth payload instead of piecing together scattered route details.

- **SAM chat context:**
  - Updated `backend/routers/sam.py` to inject:
    - `samCapabilities`
    - active player context
    - MAME readiness
    - local tournament history evidence when the latest user message asks about tournament outcomes.
  - The model still returns text only; deterministic local context is assembled before the AI response.

- **Scope guards on adjacent SAM write surfaces:**
  - Updated `backend/routers/hiscore.py` so refresh, vision game-exit, screenshot capture, and manual vision score entry require `x-scope: state` and reject voice-mode writes.
  - Updated `backend/routers/tournament_router.py` so MAME/plugin match set/clear and watcher start/stop require `x-scope: state` and reject voice-mode writes.
  - Updated `gateway/routes/launchboxScores.js` to forward `x-turn-mode` and default ScoreKeeper proxy writes to `x-scope: state`.

- **Prompt/knowledge alignment:**
  - Updated `prompts/sam_knowledge.md` so SAM knows:
    - MAME/local is V1 automatic high-score truth.
    - RetroArch high-score automation is future work.
    - Tournament history comes from local files and the JSONL event ledger.
    - Voice cannot submit scores, create/report/archive tournaments, review attempts, edit initials, hide scores, or manage households.

### Verification Used

- `python -m py_compile backend/services/sam_player_context.py backend/services/sam_tournament_history.py backend/services/sam_mame_readiness.py backend/routers/scorekeeper.py backend/routers/hiscore.py backend/routers/tournament_router.py backend/routers/sam.py` -> passed
- `python -m pytest backend/tests/test_sam_player_context.py backend/tests/test_sam_tournament_history.py backend/tests/test_sam_plugin_write_guards.py backend/tests/test_sam_s3_safety.py backend/tests/test_sam_knowledge_matrix_authority.py backend/tests/test_scorekeeper_mame_status.py backend/tests/test_scorekeeper_endpoints.py -q` -> `64 passed`
- Existing warnings only:
  - Pydantic v1-style validator deprecations in existing ScoreKeeper models.
  - Supabase client deprecation warnings in existing autosubmit test path.
- `ruff` is not installed in this environment, so lint was not run.

### Carry-Forward Rules

1. SAM tournament history is local cabinet truth, not AI memory.
2. Keep `players` and match string fields backward-compatible; add richer records only as additive fields.
3. Voice may read and start/end sessions, but may not write score/tournament truth.
4. V1 automatic high-score proof remains MAME/local-first; RetroArch automation remains future work.
5. No new tournament-history UI exists yet; chat/API truth is the completed surface for this pass.

---
## 2026-06-04 (Codex Session Closeout - Appliance-Grade Panel Sweep, Git Discipline, and RC Validation)

**Net Progress:** Completed a broad appliance-grade hardening session across the remaining Arcade Assistant panel work, then moved the repository into a disciplined commit/preflight rhythm. The build is not being called physically verified yet. It is now explicitly positioned as release-candidate hardening with software verification, dry-run readiness, and cloned-cabinet physical validation marked unknown until the W drive is duplicated and tested on target cabinets.

### Major Implementation Work Completed

- **Doc / cabinet truth:**
  - Added cabinet-level validation status language to the Doc-owned overview path.
  - `CabinetOverviewService` now reports `validation_summary` with `software_verified`, `dry_run_verified`, `physical_validation_unknown`, and `physical_verified` buckets.
  - Wired Chuck readiness into the cabinet overview instead of leaving Chuck as `not_wired`.
  - Updated the Doc panel cabinet status strip to show that physical validation still requires cloned-cabinet proof.

- **Controller Chuck:**
  - Added Chuck readiness and diagnosis foundations in the previous commit:
    - `GET /api/local/chuck/readiness`
    - `POST /api/local/chuck/diagnose`
  - Added Chuck-owned write safety using `chuck_constitution`.
  - Added encoder catalog validation for appliance-grade VID/PID handling.
  - Established the rule that unknown encoder proof is better than guessed recognition.

- **Release-candidate validation workflow:**
  - Added `scripts/release_candidate_check.py`.
  - Added `npm run release:rc`.
  - The RC report separates software status, dry-run acceptance, and physical validation unknowns.
  - Generated final RC report:
    - `docs/release-candidate/2026-06-04/arcade-assistant-rc-202751.md`
  - RC verdict was `NEEDS ATTENTION`, not `BLOCKED`.
  - Reasons:
    - Known public/read-only `.env.production` Supabase-style config warning.
    - Physical validation remains intentionally unknown.
    - Working tree had an unrelated local `register_cabinet.py` key update.

- **Appliance preflight:**
  - Added `scripts/preflight_appliance.py` earlier in the session.
  - Added `npm run preflight:appliance`.
  - Extended the preflight suite to include:
    - cabinet overview tests
    - preflight runner tests
    - release-candidate runner tests
  - Final generated preflight report:
    - `docs/preflight/2026-06-04/appliance-preflight-202658.md`
  - Final preflight verdict was `NEEDS ATTENTION`, not `BLOCKED`.
  - All required lanes passed:
    - Git whitespace check
    - staged whitespace check
    - backend appliance safety tests
    - gateway appliance safety tests
    - frontend appliance contract tests
    - Node TAP source contract tests
    - frontend production build

- **Frontend build artifacts:**
  - Refreshed `frontend/dist` after the Doc cabinet overview validation UI change.
  - Committed the refreshed hashed build output as expected appliance commit material.

- **Repository discipline:**
  - Sanitized the repo earlier in the session:
    - removed tracked Supabase temp metadata
    - ignored Supabase temp files
    - removed tracked stale/local artifacts
    - committed appliance preflight work in coherent checkpoints
  - Continued the new discipline by committing the RC validation pass:
    - `bd9e33d Release: add RC validation reporting`

### Current Git State At Closeout

- Current branch:
  - `codex/git-discipline-2026-06-04`
- Latest committed work:
  - `bd9e33d Release: add RC validation reporting`
- Known uncommitted item intentionally left alone:
  - `register_cabinet.py`
  - This file contains the user/operator Supabase key update and was not staged or committed by Codex.

### Verification Used In Final Pass

- `python -m pytest tests/test_release_candidate_check.py tests/test_preflight_appliance.py backend/tests/test_cabinet_overview_service.py -q` -> `22 passed`
- `npm test -- tests/frontend/cabinetOverviewContracts.test.js --runInBand` -> passed
- `npm run preflight:appliance` -> required checks passed; verdict `NEEDS ATTENTION` due only to the known public/read-only Supabase-style `.env.production` warning
- `npm run release:rc` -> generated RC report; verdict `NEEDS ATTENTION`, no blockers
- `git diff --cached --check` before commit -> passed

### Product Assessment At Closeout

- The codebase is meaningfully closer to appliance grade than it was at session start.
- The nine-panel architecture is now much more consistent:
  - Doc reports cabinet truth.
  - Vicky owns active actor, voice entry, consent, and profile broadcast.
  - LoRa launches and supplies launch context.
  - SAM owns score and tournament truth.
  - Chuck owns cabinet controls and encoder proof.
  - Wiz owns emulator/controller configuration.
  - Blinky owns LED behavior.
  - Dewey owns arcade history/media answers.
  - Gunner owns Retro Shooter/light-gun readiness.
- The strongest improvement from this session is not one feature; it is the repeatable safety loop:
  - focused deterministic panel readiness
  - persona-owned write guards
  - clear voice-write boundaries
  - preflight before commits
  - release-candidate reporting that does not pretend physical hardware has been proven

### Carry-Forward For Next Thread

1. Keep physical validation marked `physical_validation_unknown` until the cloned W drive is actually tested on target cabinets.
2. Run office dry-runs before duplication where possible:
   - SAM/LoRa MAME launch and tournament evidence
   - Chuck/Wiz controller config previews and mapping checks
   - Dewey media lookup/playback
   - Vicky active actor and voice transcript flow
3. Do not mix Controller Wizard voice casting into core RC validation.
4. Later light pass:
   - choose a better `WIZ_VOICE_ID`
   - update env/config only
   - verify TTS behavior
5. Continue committing at the end of each focused prompt/session.

---

## 2026-06-05 (Codex Session - Security Review, Cleanup Freeze, and Dewey Voice Recovery)

**Net Progress:** Completed a practical security-review handoff with Jules/Antigravity context, then moved into recovery after the development-only cleanup pass created uncertainty around startup and voice behavior. The important outcome is that `start-aa.bat` boots the app again, Dewey can transcribe and answer through `/api/local/dewey/chat`, and Dewey TTS returns audio again. The build is improved from the failure state, but Dewey should still get a fresh live-by-ear pass in the next thread before any more cleanup resumes.

### Session Context

- A cloud/Jules security review was requested as advisory only: no code changes from Jules should be accepted without Codex/human review first.
- Jules reported practical findings around Supabase service-role risk, path safety, voice-write enforcement, CORS/header handling, and clone cleanup.
- The active clean RC repo discussed was:
  - `ggarcade/Arcade-Assistant-Golden-Drive-RC`
- The user/operator updated Supabase/key material locally during the session.
  - Do not print or commit secrets.
  - `.env` is ignored and may have local operator changes.
- A separate Antigravity cleanup also ran in the same workspace and removed many docs/log/prototype files.
  - Antigravity stated runtime folders were not touched.
  - Recovery work therefore used evidence, not a broad revert.

### Inside-Baseball Cleanup Status

- A conservative cleanup/archive plan was approved for moving development-only material into a separate private archive repo.
- After the app showed startup/voice trouble, cleanup was frozen.
- Recovery rule now in force:
  - Do not delete or restore broad folders.
  - Do not continue archive cleanup until app boot, Dewey chat, Dewey STT, and Dewey TTS are stable in live use.
  - Restore only files with proven runtime references.
- Deleted-file audit from `e216667..HEAD` did not identify a proven runtime source reference that needed broad restoration.
- `start-aa.bat` remains the canonical launcher.
  - Do not recreate or depend on old launchers during recovery unless a real runtime reference proves they are still needed.

### Supabase Voice/STT/TTS Findings

- Verified remote Supabase functions on project `zlkhsxacfyxsctqpvbsh`:
  - `whisper-proxy` is active.
  - `elevenlabs-proxy` is active.
- The current Supabase secret format is an opaque `sb_secret_*` value.
- Opaque Supabase service keys are not JWTs and must not be sent as:
  - `Authorization: Bearer sb_secret_...`
- Working Edge Function auth shape is:
  - `apikey: <opaque service key>`
  - `Authorization: Bearer <SUPABASE_ANON_KEY JWT>`
- Legacy JWT-shaped service-role keys are still supported as bearer tokens.
- Placeholder OpenAI keys such as `placeholder-boot-only` are now treated as unavailable, not as a real direct STT fallback.

### Commits Created During Recovery

- `4cd821e Fix: handle Supabase STT key auth for Dewey voice`
  - Updated gateway STT auth for `whisper-proxy`.
  - Kept opaque service key in `apikey`.
  - Used anon JWT for `Authorization`.
  - Ignored placeholder OpenAI keys for direct fallback.

- `cfdef7c Fix: repair legacy startup launcher`
  - Repaired launcher compatibility encountered during recovery.
  - Current recovery stance still uses `start-aa.bat` as the canonical launcher.

- `3e97422 Fix: recover Supabase voice auth`
  - Updated gateway TTS proxy auth for `elevenlabs-proxy`.
  - Added Dewey TTS profile regression coverage.

- `5f703af Fix Dewey AI proxy Supabase auth`
  - Updated backend `SecureAIClient` in `backend/services/drive_a_ai_client.py`.
  - Fixed persona AI proxy calls such as Dewey -> `gemini-proxy`.
  - New behavior:
    - JWT-shaped service key: bearer plus `apikey`.
    - Opaque `sb_secret_*` key: `apikey` plus anon bearer.
  - Updated backend TTS helper in the same client to use the shared proxy headers.
  - Added tests in `backend/tests/test_drive_a_ai_client.py`.

### Dewey Recovery Details

- User reported Dewey UI errors:
  - `Voice input is not ready: Invalid JWT`
  - `Voice transcription is not authorized. Ask an operator to check the Supabase or OpenAI voice key.`
  - Later, after STT started working, Dewey transcribed `Hello?` but replied:
    - `I'm having trouble connecting right now. Dewey is having trouble right now - please try again.`
- The last error was not a deleted prompt file.
- Screenshot/backend traceback proved the exact live failure:
  - `requests.exceptions.HTTPError: 401 Client Error: Unauthorized`
  - URL:
    - `https://zlkhsxacfyxsctqpvbsh.supabase.co/functions/v1/gemini-proxy`
  - Call path:
    - `backend/routers/dewey_chat.py`
    - `backend/services/drive_a_ai_client.py`
- Root cause:
  - Backend `SecureAIClient` was still sending the new opaque Supabase service key as a bearer token.
- Fix:
  - Centralized proxy header handling in `SecureAIClient._proxy_headers()`.
  - Preserved old JWT service-role behavior.
  - Required anon JWT when the service key is opaque.

### Live Verification Completed

- Restarted with:
  - `cmd /c stop-aa.bat`
  - `cmd /c start-aa.bat`
- Verified app routes:
  - `http://127.0.0.1:8787/assistants` -> `200`
  - `http://127.0.0.1:8787/api/health` -> gateway OK, FastAPI connected, STT configured, TTS provider `supabase-elevenlabs-proxy`, LLM provider `gemini`
- Verified Dewey chat through gateway:
  - `POST http://127.0.0.1:8787/api/local/dewey/chat`
  - Headers included `x-scope: state`, `x-turn-mode: chat`, `x-panel: dewey`.
  - Response streamed normal Dewey text:
    - `Well hello there! Dewey, at your service. What piece of arcade history can I pull up for you?`
- Verified Dewey TTS through gateway using Node fetch:
  - `POST http://127.0.0.1:8787/api/voice/tts`
  - Payload included `voice_profile: "dewey"`.
  - Response:
    - status `200`
    - content type `audio/mpeg`
    - non-empty audio body
- Direct Supabase `elevenlabs-proxy` check also returned `200 audio/mpeg` with the corrected auth header shape.

### Tests Run

- `python -m pytest backend/tests/test_drive_a_ai_client.py`
  - `14 passed`
- `npm test -- gateway/tests/sttAdapter.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
  - `8 passed`
  - Existing Jest open-handle warning remains after completion.
- `git diff --check`
  - passed

### Current Git State At This Log Update

- Branch:
  - `codex/git-discipline-2026-06-04`
- Latest committed recovery work:
  - `5f703af Fix Dewey AI proxy Supabase auth`
- Known local uncommitted file intentionally left alone:
  - `register_cabinet.py`
  - This is operator/key-related local work and was not touched, staged, or committed by Codex.

### Known Warnings / Carry Forward

1. Dewey is operational again but should be tested by ear in a fresh, quiet thread.
   - User described him as "fixed, kind of" and better than the immediate failure state, not fully back to the desired experience.
2. Cleanup remains frozen until recovery is proven stable.
3. Do not touch `register_cabinet.py` unless the user explicitly asks.
4. Backend logs still show a cabinet-row warning:
   - legacy cabinet row has dependent rows and cannot be promoted automatically.
   - This did not block Dewey chat/TTS recovery, but it is worth tracking separately from voice auth.
5. Gateway AI adapter files outside the recovered backend persona path may still have older bearer-service-key assumptions.
   - The live Dewey persona path is fixed through backend `SecureAIClient`.
   - Future work should audit gateway `anthropic`, `gemini`, `openai`, and LaunchBox AI proxy auth before declaring all AI proxy lanes fully modernized.
6. Next session should start with:
   - `git status --short`
   - verify `start-aa.bat`
   - test Dewey live voice by ear
   - then decide whether to continue Dewey polish or resume cleanup/archive.

## 2026-06-06 Late Session - LoRa Routing and RetroArch Bezel Recovery

### Outcome

- Application recovered enough to boot reliably through the gateway on port `8787`.
- LaunchBox LoRa routing was repaired earlier in the session so broad arcade intent, platform follow-up, and safe voice launch paths are back on the intended deterministic route.
- RetroArch bezels were restored for the LoRa/backend direct path and the LaunchBox/BigBox direct path.

### Bezel Fix Details

- Updated `backend/services/adapters/retroarch_adapter.py`.
  - Overlay lookup is now split into readable helper functions.
  - Mapped-but-missing overlay cfg files are logged instead of silently generating a disabling config.
  - Backend direct RetroArch launches append a platform cfg only when a real overlay cfg exists.
- Regenerated Wiz canonical RetroArch overlay configs under `.aa/state/wiz/canonical_configs/`.
  - Restored `input_overlay_enable = "true"` and absolute overlay cfg paths for the tracked Wiz canonical configs.
  - Generated additional ignored local cfg fragments for mapped platforms whose overlay files exist.
- Updated the live LaunchBox XML on disk:
  - `W:\Arcade Assistant Master Build\LaunchBox\Data\Emulators.xml`
  - Added `--appendconfig` to 22 `Retroarch-Controller` platform command lines.
  - This file lives outside the app repo and is not covered by the app-repo commit.

### Verification Completed

- `python -m py_compile backend\services\adapters\retroarch_adapter.py`
- `python -m pytest backend\tests\test_retroarch_adapter.py -q`
  - `16 passed`
- Confirmed all LaunchBox `--appendconfig` rows point to existing cfg files.
- Confirmed all non-empty generated canonical cfg overlay paths point to existing overlay cfg files.
- Confirmed backend direct NES resolution includes `--appendconfig` and an overlay-enabled cfg.

### Carry Forward

1. Manual game smoke is still needed:
   - Atari 2600 from LaunchBox/BigBox.
   - NES from LoRa.
   - SNES from LoRa or LaunchBox.
2. LaunchBox/BigBox may need a restart to reread `Emulators.xml`.
3. The app repo remains dirty with unrelated recovery work and frontend build churn from earlier phases; do not stage those files accidentally.
4. The live LaunchBox XML change is important but currently outside the app repo's versioned boundary.

---

## 2026-06-06 (LoRa Search Engine + Startup Resilience)

**Session:** June 6, 12:00 PM - 2:10 PM
**Net Progress:** 10 engineering tasks. BM25 inverted index on both search paths. Platform normalizer 13->78. Startup race condition solved. Plugin noise suppressed. Zero regressions.

---

## 2026-06-06 Evening Session - F9, Encoder Registry, Mapping Recovery, and Console Wizard

**Session:** June 6, through 6:34 PM EDT
**Scope:** This entry supplements the earlier June 6 LoRa/startup and RetroArch bezel entries. The work below was implemented after those closeouts and remains in the app repo working tree.

### Outcome

- Hardened the F9 hotkey WebSocket path on both backend and frontend.
- Expanded the known arcade encoder registry into a compatible superset schema and added validation coverage.
- Completed Mapping Recovery drift orchestration with dry-run and write-capable auto-heal support.
- Added unified Console Wizard controller detection so the dashboard and Wiz context can see both console gamepads and arcade encoder boards.

### F9 Hotkey Backend

- Updated `backend/routers/hotkey.py`.
  - Switched router logging to `structlog` structured events.
  - Pruned dead WebSocket connections during hotkey broadcasts.
  - Made WebSocket disconnect cleanup idempotent when a socket was already pruned.
  - Added `GET /api/hotkey/prune` as a lightweight diagnostic ping/prune endpoint.
  - Preserved `/api/hotkey/ws`, `/health`, `/trigger`, `/bootstrap-overlay`, and the existing startup gate behavior.
- Added `backend/tests/test_hotkey_router.py`.
  - Covered health payload, manual trigger payload, zero-client emit behavior, dead socket pruning, prune endpoint counts, and default activity-guard behavior.

### F9 Frontend WebSocket

- Updated `frontend/src/services/hotkeyClient.js`.
  - Added a 25-second heartbeat ping interval.
  - Added plain-text `pong` handling before JSON parsing to avoid parse-warning noise.
  - Added `_clearPing()`, `isConnected`, and `disconnect()` with JSDoc comments.
  - Kept the singleton listener API, `/ws/hotkey` gateway URL, and existing exponential backoff reconnect logic.
- Updated `frontend/src/components/HotkeyOverlay.jsx`.
  - Added live WebSocket connected/disconnected state tracking.
  - Added a small inline green/red connection dot next to the Pause Menu title.
  - Kept singleton cleanup behavior limited to listener removal.

### Known Encoder Registry

- Updated `backend/data/known_encoders.json`.
  - Preserved all existing Chuck/USB catalog fields.
  - Added `family` and `spoof_xinput` to every entry for encoder hints.
  - Normalized all VID/PID strings to lowercase `0x0000` form.
  - Avoided duplicate VID/PID entries.
  - Expanded the registry to 26 compatible entries, using verified identities where available and lower-confidence compatibility hints where physical VID/PID verification is still needed.
- Added `backend/tests/test_encoder_registry.py`.
  - Covered JSON shape, required catalog and hint fields, VID/PID formatting, duplicate prevention, family formatting, confidence range, minimum entry count, expected known identities, and `_load_hint_table()` coverage.

### Mapping Recovery

- Updated `backend/services/mapping_recovery.py`.
  - Added `structlog` logger setup.
  - Added `check_drift()` using current teach events and `controls.json`.
  - Treated no teach events as clean/no-drift instead of a failure condition.
  - Added `generate_drift_report()` with drift summary, mismatch lists, unmapped logical controls, new physical controls, and UTC check time.
  - Added `auto_heal(dry_run=True)` with `no_drift`, `preview`, and `healed` actions.
  - Converted the existing apply tuple into a testable dict report with `changes_count` and `preview`.
- Added `backend/tests/test_mapping_recovery.py`.
  - Covered no-event drift checks, matching pins, mismatched pins, unmapped controls, drift report summaries, dry-run preview, real file apply, and unsanctioned path refusal.

### Console Wizard Unified Controller Detection

- Updated `backend/routers/console_wizard.py`.
  - Added `GET /api/local/console_wizard/controllers/all`.
  - Merged `gamepad_detector.detect_controllers()` with `device_scanner.scan_devices()` plus encoder hints.
  - Tagged rows as `console_gamepad`, `arcade_encoder`, or `unknown`.
  - Deduped by normalized VID/PID while preserving gamepad rows when both scanners saw the same hardware.
  - Gracefully degraded if either scanner failed and returned partial results plus errors.
- Added `backend/tests/test_console_wizard_routing.py`.
  - Covered gamepad-only rows, known encoder rows, VID/PID dedupe, gamepad scanner failure, device scanner failure, and empty no-controller hints.
- Updated frontend Console Wizard source.
  - `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` now uses `/api/local/console_wizard/controllers/all`.
  - `frontend/src/panels/console-wizard/DashboardTab.jsx` now says `Detect Controllers` and shows type labels for gamepads versus arcade encoders.
  - `frontend/src/panels/console-wizard/wizContextAssembler.js` now feeds unified controller rows into Wiz context.
  - Updated existing Console Wizard source tests for the new endpoint and copy.

### Verification Completed

- `python -m py_compile backend/routers/hotkey.py`
- `python -m pytest backend/tests/test_hotkey_router.py -q`
  - `6 passed`
- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors
- `python -m pytest backend/tests/test_encoder_registry.py -q`
  - `6 passed`
- `python -m pytest backend/tests/test_chuck_encoder_catalog.py backend/tests/test_encoder_detector.py -q`
  - `8 passed`
- `python -m py_compile backend/services/mapping_recovery.py`
- `python -m pytest backend/tests/test_mapping_recovery.py -q`
  - `10 passed`
- `python -m py_compile backend/routers/console_wizard.py`
- `python -m pytest backend/tests/test_console_wizard_routing.py -q`
  - `6 passed`
- `git diff --check` was run against the Console Wizard touched files and passed, with only expected CRLF warnings.

### Notes / Carry Forward

1. The repo remains intentionally dirty from multiple active implementation tasks. Do not stage broad changes accidentally.
2. The Dewey backend hardening plan was explicitly canceled by the user in this thread and was not implemented in this pass.
3. The direct Node run of `frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js` was not a valid standalone harness check; it failed on missing globals such as `beforeEach`, not on the new endpoint assertions. The Vite production build passed.
4. A physical or live-browser smoke pass is still worthwhile for:
   - F9 overlay connection dot behavior during backend restart.
   - Console Wizard dashboard detection with an actual gamepad and an arcade encoder connected.
   - Mapping Recovery auto-heal only when operator-reviewed mappings are ready for write mode.

---

## 2026-06-07 Session - LoRa Live Chat and MAME Duplicate Launch Fixes

**Session:** June 7 afternoon EDT
**Scope:** Follow-up live LoRa hardening after cabinet smoke use.

### Outcome

- Fixed LoRa free-form chat failures after successful deterministic launch/search turns.
- Traced a Ridge Racer double-launch report to an ambiguous Launcher Agent timeout followed by direct MAME fallback.
- Replaced the cold-start LaunchBox LoRa library failure screen with an automatic warmup countdown.
- Restarted the live backend after the launcher fix and verified backend/gateway health.

### LoRa Free-Form Chat

- Updated `gateway/routes/launchboxAI.js`.
  - Routed LoRa Gemini/Anthropic Supabase proxy calls through `gateway/lib/supabaseProxyAuth.js`.
  - Opaque `sb_secret_*` Supabase service keys now send `apikey` plus anon JWT bearer auth instead of the service key as bearer auth.
  - `/api/launchbox/ai/health` now uses the shared Supabase proxy auth configuration check.
- Updated `gateway/tests/launchbox_ai.compat.spec.js`.
  - Added endpoint coverage proving LoRa Gemini turns use `apikey` plus anon bearer auth with opaque Supabase keys.
  - Isolated panel config cache/env state between tests.
- Live replay after gateway restart returned HTTP 200 for `That was awesome` with a normal friendly LoRa response.

### Ridge Racer Duplicate MAME Spawn

- Updated `backend/services/launcher.py`.
  - `_launch_via_agent()` now tags socket response timeouts as `timeout: true`.
  - MAME direct launch now treats Launcher Agent response timeouts as a submitted-but-unconfirmed handoff.
  - The direct detached fallback is suppressed for that timeout case to avoid launching the same MAME ROM twice.
  - Clear non-timeout agent failures keep the existing fallback behavior.
- Updated `backend/tests/test_no_pipe_agent_routing.py`.
  - Added coverage proving an agent timeout does not call `subprocess.Popen` fallback.

### LoRa Cold-Start Countdown

- Updated `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`.
  - Added warmup-state detection using `/api/launchbox/ai/health`.
  - Added a 30-second startup countdown and automatic library refetch while backend warmup is active.
  - Replaced the scary `Failed to load game library` title with a softer library-not-ready message.
  - Capped the proactive warmup probe so normal ready-state library loading is not delayed by optional health checks.
- Updated `frontend/src/panels/launchbox/launchbox.css`.
  - Styled the countdown badge, progress strip, and warmup phase text.

### Verification Completed

- `node --check gateway/routes/launchboxAI.js`
- `npm test -- gateway/tests/launchbox_ai.compat.spec.js --runInBand`
  - `59 passed`
- `node --test gateway/tests/test_panel_config_resolver.js`
  - `10 passed`
- `python -m py_compile backend/services/launcher.py`
- `python -m pytest backend/tests/test_no_pipe_agent_routing.py -q`
  - `5 passed`
- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors after the cold-start countdown change
- Live backend health: `GET http://127.0.0.1:8000/health`
  - `status: ok`, `ready: true`
- Live LoRa AI health: `GET http://127.0.0.1:8787/api/launchbox/ai/health`
  - `success: true`, `warming_up: false`, backend ready.

### Notes / Carry Forward

1. The Ridge Racer trace showed one backend launch route request, followed by Launcher Agent timeout and then direct detached fallback. The fix prevents that duplicate spawn class without testing by launching a real game.
2. Plugin bridge remains offline by design when LaunchBox is closed; LoRa direct fallback routes remain available.
3. Supabase telemetry still logs an RLS warning for `cabinet_telemetry`, but it does not block LoRa chat.

---

## 2026-06-07 Session - Dewey Local Gameplay Media Fix

**Session:** June 7 afternoon EDT
**Scope:** Dewey media grounding for local LaunchBox gameplay requests.

### Outcome

- Fixed Dewey gameplay requests so local LaunchBox video snaps can actually render in the panel.
- Tuned Dewey's deterministic LaunchBox title resolver so generic `Pac-Man` gameplay requests prefer the original arcade `Pac Man` entry instead of the `Pac-Man: 25th Anniversary Edition` compilation.

### Changes

- Updated `gateway/server.js`.
  - Added static serving for `LaunchBox/Videos` at `/api/launchbox/video`.
  - This keeps Dewey's existing local media URLs from falling through to the FastAPI LaunchBox proxy and returning 404.
- Updated `gateway/utils/driveDetection.js`.
  - Added `launchboxVideos` to runtime path discovery.
- Updated `gateway/services/launchboxIndex.js`.
  - Added exact-title and compact-title scoring for subject candidates.
  - Added a generic expanded-variant penalty for anniversary, collection, compilation, multigame, anthology, and similar title/genre matches unless the user asks for the full variant title.
- Updated `gateway/tests/dewey_media_resolver.spec.js`.
  - Added fixture coverage proving generic Pac-Man gameplay resolves to the original `Pac Man`.
  - Added coverage proving explicit `Pac-Man: 25th Anniversary Edition` requests still resolve to that variant.

### Verification Completed

- `node --check gateway/services/launchboxIndex.js`
- `node --check gateway/server.js`
- `npm test -- gateway/tests/dewey_media_resolver.spec.js --runInBand`
  - `5 passed`
- Restarted the live gateway.
- `POST http://127.0.0.1:8787/api/dewey/resolve` with `{"message":"gameplay of Pac-Man"}` now returns:
  - `game.title: "Pac Man"`
  - `primaryMedia.kind: "video"`
  - `selectedVideoFilename: "Pac Man-01.mp4"`
- `HEAD http://127.0.0.1:8787/api/launchbox/video/Arcade%20MAME/Pac%20Man-01.mp4`
  - `200`, `video/mp4`

---

## 2026-06-07 Session - LoRa Library Boot Hardening

**Session:** June 7 afternoon EDT
**Scope:** LaunchBox LoRa cold-start and first-load library UX.

### Outcome

- Reduced the chance that LoRa shows a blocking library failure screen during the short cold-start window where the gateway/backend are reachable but the library request path is still settling.
- Added a small stale-while-revalidate cache for the current LaunchBox library page so a previously loaded page can appear immediately while the panel refreshes in the background.

### Changes

- Updated `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`.
  - Added a bounded per-page localStorage cache keyed by page, search, filters, and sort.
  - Hydrates the first visible library page from that cache before the fresh `/api/launchbox/games` request completes.
  - Writes successful game-page responses back to the boot cache and prunes it to the newest eight entries.
  - Converts first-load non-warmup library errors into the existing warmup/countdown retry path instead of immediately showing the retry wall.
  - Prevents later background refresh errors from replacing an already usable library screen.

### Verification Completed

- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors.

- Restarted the live FastAPI backend on port `8000`.
- Live `POST http://127.0.0.1:8000/api/local/wiz/chat` with `message: "Hello."` and artificial `chuckSyncStatus.isOutOfSync: true`
  - returned `Hello. I can help with handheld controllers, gamepads, and console emulator configuration when you're ready.`
- Live gateway smoke:
  - `GET http://127.0.0.1:8787/api/launchbox/games?page=1&limit=50&sort_by=title&sort_order=asc&exclude_lora_specialized=1`
  - `200`, `50` games, `total: 9260`, about `102 ms`.
- In-app browser smoke:
  - `http://127.0.0.1:8787/assistants?agent=launchbox`
  - LoRa rendered the library with `9260` games.
  - The old `Failed to load game library` title was not present.
  - The retry-wall title was not present after the live load.

---

## 2026-06-07 Session - Dewey Stale Asset Recovery

**Session:** June 7 afternoon EDT
**Scope:** Gateway/frontend recovery after Vite rebuilds while the browser holds an older lazy-loaded chunk map.

### Outcome

- Fixed the Dewey load failure where the browser requested an old `DeweyPanel-*.js` chunk and the gateway returned `index.html` as `text/html`.
- Added a one-time frontend recovery reload for stale dynamic-import failures so users do not get stuck on a broken assistant panel after a rebuild.

### Changes

- Updated `gateway/server.js`.
  - Added an explicit `/assets/*` missing-asset handler after static serving.
  - Missing hashed chunks now return `404 text/plain` with no-store cache headers instead of the SPA shell.
- Updated `frontend/src/main.jsx`.
  - Added `vite:preloadError`, `unhandledrejection`, and `error` listeners for stale frontend asset failures.
  - Reloads once per build/path when a stale lazy-loaded module is detected.
- Updated `gateway/tests/spa_shell.spec.js`.
  - Added coverage asserting missing asset chunks do not return the SPA shell.

### Verification Completed

- `node --check gateway/server.js`
- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors.
- Restarted the live gateway.
- Live gateway shell:
  - `GET http://127.0.0.1:8787/index.html`
  - `200`, `X-AA-SPA-Build: 44425f5b`, no-store cache headers.
- Live missing old Dewey chunk:
  - `GET http://127.0.0.1:8787/assets/DeweyPanel-f05223f1.js`
  - `404`, `text/plain`, no-store cache headers.
- Live current Dewey chunk:
  - `GET http://127.0.0.1:8787/assets/DeweyPanel-47714400.js`
  - `200`, `application/javascript`.
- In-app browser smoke:
  - `http://127.0.0.1:8787/assistants?agent=dewey`
  - Dewey rendered the historian panel and no dynamic-import failure was present.

### Verification Note

- `npm test -- gateway/tests/spa_shell.spec.js --runInBand` and rerun with `--forceExit` both timed out before returning Jest assertion output. The live route behavior was verified directly; the test harness likely blocks in gateway setup/background handles in this local session.

---

## 2026-06-07 Session - ScoreKeeper Sam Local Source Recovery

**Session:** June 7 afternoon EDT
**Scope:** ScoreKeeper Sam high-score panel data source and false-empty loading state.

### Outcome

- Fixed Sam’s high-score panel so it reads the file-backed local ScoreKeeper source directly instead of relying on the LaunchBox score compatibility bridge.
- Removed a false “local score source unavailable” condition caused by optional per-game summary failures.
- Replaced the first-render false empty state with a real loading row until the local leaderboard request completes.

### Changes

- Updated `frontend/src/services/scorekeeperClient.js`.
  - `getLeaderboard()` now calls `/api/local/scorekeeper/leaderboard`.
  - `getByGame()` now calls `/api/local/scorekeeper/by-game`.
  - Both calls use `x-panel: scorekeeper`.
- Updated `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx`.
  - Added `leaderboardLoading` state.
  - Shows `Loading local scores...` while the first leaderboard read is in flight.
  - Does not mark the whole score source unavailable when only optional per-game summary lookup fails.
- Updated `tests/frontend/scorekeeperClient.spec.js`.
  - Added/updated coverage proving Sam uses the local ScoreKeeper route for leaderboard and by-game reads.

### Verification Completed

- `npm test -- tests/frontend/scorekeeperClient.spec.js --runInBand`
  - `10 passed`
- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors.
- Live local scorekeeper endpoint:
  - `GET http://127.0.0.1:8787/api/local/scorekeeper/leaderboard?limit=10`
  - `200`, first score `TSH / Darius / 600000`.
- Restarted the live gateway.
- In-app browser smoke:
  - `http://127.0.0.1:8787/assistants?agent=scorekeeper`
  - Sam rendered the Darius leaderboard, no unavailable banner, no false empty message, and populated coverage (`2` auto, `191` review, `197` attempts).

---

## 2026-06-07 Session - Controller Chuck Detection and Directional Mapping Audit

**Session:** June 7 evening EDT
**Scope:** Confirm Controller Chuck can deliver the GUI promises for board detection and up/down/left/right input learning.

### Outcome

- Confirmed the active Chuck panel uses the canonical arcade-board scan lane plus the controller device lane.
- Confirmed Pacto/PactoTech 2-player and 4-player support is implemented through registry-backed XInput topology detection:
  - 2 XInput interfaces promote to `Pacto_2000T`.
  - 4 or more XInput interfaces promote to `Pacto_4000T`.
  - Generic Xbox/XInput controllers are not promoted to cabinet encoders without topology or descriptor evidence.
- Confirmed the GUI's up/down/left/right wizard controls are wired through the input learn path.
- Confirmed pygame and native Windows XInput polling emit axis, D-pad, and XInput direction events.
- Fixed a misleading status edge case where a saved/user override could be reported as `connected` despite no live USB confirmation.

### Changes

- Updated `backend/routers/chuck_hardware.py`.
  - A manual/saved board override with no live detection now returns `status: "not_detected"` instead of `connected`.
  - The configured board name, VID/PID, and user override source are still shown so the saved cabinet identity remains visible.
- Updated `backend/tests/test_controller_board_routes.py`.
  - Added a regression proving user overrides do not masquerade as live connected boards.

### Verification Completed

- `python -m py_compile backend/routers/chuck_hardware.py backend/routers/controller.py backend/routers/hardware.py backend/services/encoder_detector.py backend/services/encoder_board_registry.py backend/services/pacto_identity.py backend/services/device_scanner.py backend/services/usb_detector.py backend/services/chuck/input_detector.py backend/services/controller_shared.py`
- `python -m pytest backend/tests/test_controller_board_routes.py backend/tests/test_encoder_detector.py backend/tests/test_encoder_board_registry.py backend/tests/test_device_scanner.py backend/tests/test_chuck_input_detector_raw.py backend/tests/test_encoder_registry.py backend/tests/test_chuck_encoder_catalog.py backend/tests/test_wizard_mapping_gamepad.py -q`
  - `40 passed`
- Restarted the live FastAPI backend on port `8000`.
- Live `GET http://127.0.0.1:8000/health`
  - `status: ok`, `ready: true`.
- Live `GET http://127.0.0.1:8000/api/local/controller/status`
  - `connected_board.status: not_detected`
  - `connected_board.name: PacDrive 2000T`
  - `connected_board.summary: User-defined hardware profile override: PacDrive 2000T. No live USB confirmation.`
- Live `GET http://127.0.0.1:8000/api/local/hardware/arcade/boards`
  - returned no attached boards in this current runtime, which is expected when no encoder is physically visible.

---

## 2026-06-07 Session - Wiz Greeting Context Hardening

**Session:** June 7 late afternoon EDT
**Scope:** Stop Wiz from turning a simple greeting into a Chuck sync / PCSX2 health-check response.

### Outcome

- Fixed the observed behavior where `Hello.` could fall through to the AI model with stale diagnostic context and produce an unsolicited response about Chuck mappings being out of sync.
- Simple greetings are now deterministic and stay conversational.
- Chuck sync drift remains available as context, but it is no longer framed as a proactive action for greetings or casual acknowledgements.

### Changes

- Updated `backend/services/wiz_constitution.py`.
  - Added deterministic `greeting` templates for chat and voice.
  - Added exact simple-greeting detection for `hi`, `hello`, `hey`, and `... Wiz` variants before any AI call.
- Updated `frontend/src/panels/console-wizard/wizContextAssembler.js`.
  - Added a `greetingAndSmallTalk` behavior rule telling Wiz not to mention Chuck sync, health checks, PCSX2, previews, or writes unless the user asks for status/config work.
  - Changed out-of-sync Chuck context from "offer sync" language to request-gated status language.
- Updated focused backend and frontend tests.

### Verification Completed

- `python -m py_compile backend/services/wiz_constitution.py backend/services/wiz_service.py`
- `python -m pytest backend/tests/test_wiz_constitution.py -q`
  - `20 passed`
- `npm test -- frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js`
  - `12 passed`
- `cd frontend && npx vite build 2>&1 | Select-String -Pattern "error"`
  - completed with no matched errors.

---

## 2026-06-07 End-of-Day Rollup

**Session:** June 7 full working session EDT
**Scope:** Stabilize the assistant panels while moving down the cabinet QA list: LoRa, Dewey, ScoreKeeper Sam, Controller Chuck, and Wiz.

### Completed Today

- LoRa:
  - Fixed live chat/session behavior around the first warmup request and follow-up turns.
  - Fixed MAME duplicate-launch behavior so a single resolved title does not launch twice.
  - Hardened cold-start library loading with warmup/countdown behavior and stale-while-revalidate cache support so the panel avoids a false failure wall during backend/library startup.
- Dewey:
  - Fixed local gameplay media resolution so generic requests like `gameplay of Pac-Man` resolve to the correct local LaunchBox video instead of a missing anniversary-edition asset.
  - Fixed stale Vite chunk recovery so Dewey can reload cleanly after a rebuild instead of getting stuck on an old `DeweyPanel-*.js` dynamic import.
- ScoreKeeper Sam:
  - Repointed high-score reads to the file-backed local ScoreKeeper endpoints.
  - Removed the false unavailable/empty state and verified real Darius scores render in the panel.
- Controller Chuck:
  - Audited board detection and input-learning coverage for the GUI promises.
  - Confirmed Pacto/PactoTech 2-player and 4-player topology detection is implemented.
  - Confirmed up/down/left/right wizard input paths are backed by the input detector.
  - Fixed the saved-override edge case so a configured board is no longer reported as live `connected` without USB confirmation.
- Wiz / Console Wizard:
  - Added deterministic greeting handling so `Hello.` no longer falls through to AI and turns into an unsolicited Chuck sync / PCSX2 health-check response.
  - Gated Chuck out-of-sync context so Wiz only raises it when the user asks for status, sync, preview, apply, or emulator config alignment.

### Verification Highlights

- Backend Wiz constitution tests: `20 passed`.
- Frontend Wiz context tests: `12 passed`.
- Controller Chuck focused backend tests: `40 passed`.
- ScoreKeeper client tests: `10 passed`.
- Dewey media resolver tests: `5 passed`.
- Repeated Vite build error checks completed with no matched errors.
- Live route checks confirmed:
  - LoRa library endpoint returned `9260` games.
  - Dewey Pac-Man media resolved to `Pac Man-01.mp4` with a `200 video/mp4` response.
  - ScoreKeeper local leaderboard returned the Darius score row.
  - Controller status now reports saved override as `not_detected` when no live USB board is visible.
  - Wiz `POST /api/local/wiz/chat` with `Hello.` returns the deterministic greeting even when drift context is attached.

### Tomorrow's Starting Point

- Continue with Wiz / Console Wizard paced testing.
- Watch for any remaining places where backend health or cabinet sync context appears too eagerly in casual chat.
- If the UI still has an old bundle cached after rebuilds, refresh the browser once; the gateway now returns missing hashed chunks as `404 text/plain`, letting the frontend recovery path reload cleanly.

---

## 2026-06-08 Session - 10/10 Appliance Readiness Implementation Batch

**Session:** June 8 EDT
**Scope:** Implement the first production-grade readiness lanes from the revised 10/10 appliance plan.

### Completed

- Branch reconciliation:
  - Added `docs/release-readiness/2026-06-08-branch-reconciliation.md`.
  - Recorded that this checkout is `codex/git-discipline-2026-06-04`, not Antigravity's reported `feat/key-migration-auth` branch.
  - Recorded pre-batch changed-file counts: 48 modified, 23 deleted, 37 untracked.
- Security/config blockers:
  - Rewrote `register_cabinet.py` to load Supabase URL/key and cabinet identity from environment/local `.env`.
  - Removed hardcoded Supabase URL/key, fixed cabinet UUID, fixed cabinet name, fixed MAC address, and mojibake output strings from the tracked script.
  - Added Supabase opaque key detection to appliance preflight.
  - Expanded `.env.example` with production backend URL, identity roots, Fleet/update flags, marquee flag, edge auth settings, cabinet metadata, and all persona voice IDs.
- Supabase Edge Functions:
  - Added shared edge auth/CORS helper in `supabase/functions/_shared/auth.ts`.
  - Restricted edge CORS to the cabinet origin default `http://127.0.0.1:8787`.
  - Wired auth into Gemini, Anthropic, ElevenLabs, and signed URL functions.
  - Replaced wildcard CORS in disabled legacy edge functions.
  - Added gateway/backend proxy header identity propagation via `x-device-id`.
- Fleet Manager split gate:
  - Canonicalized command queue status writes to `pending`, `processing`, `done`, `failed`.
  - Added `PING`, `RUN_PREFLIGHT`, and `RESTART_BACKEND` command handling to `UpdateAssistant`.
  - Added pending command fetch/dispatch path for cabinet command receive.
  - Heartbeat now reports real cabinet IP when available, build ID in payload, and best-effort panel summary.
- Startup/readiness:
  - Gateway startup now fails loud on missing/invalid `AA_DRIVE_ROOT` unless `AA_ALLOW_DEMO_MODE=1` is explicit.
  - Legacy project-root drive fallback now also requires `AA_ALLOW_DEMO_MODE=1`.
  - Doc/System Health now has conservative read-only readiness adapters for LoRa, Dewey, and Wiz instead of reporting those as adapter-missing.

### Verification Completed

- `python -m py_compile register_cabinet.py scripts/preflight_appliance.py backend/services/supabase_proxy_auth.py backend/routers/tts.py backend/services/drive_a_ai_client.py`
- `python -m py_compile backend/services/update_assistant.py backend/services/supabase_client.py backend/services/heartbeat.py backend/services/cabinet_registration.py backend/services/network_identity.py`
- `python -m py_compile backend/services/cabinet_overview_service.py`
- `python -m pytest tests/test_preflight_appliance.py backend/tests/test_supabase_proxy_auth.py backend/tests/test_drive_a_ai_client.py -q`
  - `32 passed`
- `python -m pytest backend/tests/test_update_assistant.py backend/tests/test_supabase_client_commands.py backend/tests/test_cabinet_registration.py -q`
  - `11 passed`
- `python -m pytest backend/tests/test_cabinet_overview_service.py -q`
  - `5 passed`
- `npm test -- gateway/tests/startup_manager.spec.js gateway/tests/supabaseProxyAuth.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand`
  - `3 suites passed`, `8 tests passed`
  - Jest still emitted its existing open-handle warning after completion.
- Static checks:
  - No wildcard `Access-Control-Allow-Origin: *` remains under `supabase/functions`.
  - No production-file hits for the tracked Supabase publishable key, old hardcoded Supabase URL, fixed cabinet UUID, fixed cabinet name, or fixed MAC address.

### Remaining 10/10 Gates

- Run full `npm run build:frontend`, `npm run preflight:appliance`, and `npm run release:rc`.
- Start with `start-aa.bat` and prove backend, gateway, launcher agent, UI shell, LaunchBox library, Doc readiness, and Fleet heartbeat live.
- Wire or promote a long-running Fleet Manager command poll loop if the split-gate requires unattended receive rather than on-demand processing.
- Complete physical proof lanes: LoRa launch matrix, Sam score capture, Chuck/Wiz config write/rollback, Gunner Retro Shooter calibration, LEDBlinky real output, Vicky mic/STT/TTS, and Doc readiness truth.
- Remote update apply/rollback remains fast-follow unless explicitly promoted back to a hard gate.

### Same-Session Follow-Up

- Added `scripts/check_launcher_agent.py` and wired `start-aa.bat` to verify the Launcher Agent TCP ping protocol, not just a Python process listening on port 9123.
- Normalized Doc cabinet overview to the required status vocabulary: `ready`, `degraded`, or `blocked`.
  - `needs_setup` remains visible as `raw_status` from specialist panels but is exposed as `degraded` in the cabinet overview contract.
  - Missing overview adapters now become `blocked` with `source: adapter_missing`.
- Updated the Doc frontend overview title/status mapping to remove the stale `Cabinet Needs Setup` state.
- Added `docs/release-readiness/2026-06-08-log-noise-classification.md`.
- Updated branch reconciliation with safe branch-hygiene results:
  - `git fetch --prune --all` was attempted.
  - All configured remotes returned `Repository not found`.
  - No remote branch deletion was attempted.
  - 34 remote-tracking refs remain locally.

### Final Software Gate Results

- `python -m pytest backend/tests/test_cabinet_overview_service.py tests/test_launcher_agent_check.py tests/test_preflight_appliance.py -q`
  - `25 passed`
- `npm test -- tests/frontend/scorekeeperClient.spec.js frontend/src/services/__tests__/systemHealthApi.test.js --runInBand`
  - `2 suites passed`, `13 tests passed`
- `npm run preflight:appliance`
  - Verdict: `READY TO COMMIT`
  - Blockers: `0`
  - Warnings: `0`
  - Report: `docs/preflight/2026-06-08/appliance-preflight-112137.md`
- `npm run release:rc`
  - Verdict: `NEEDS ATTENTION`
  - Blockers: `0`
  - Warnings: `1`
  - Report: `docs/release-candidate/2026-06-08/arcade-assistant-rc-112330.md`
  - Physical validation: `physical_validation_unknown`
  - Warning: uncommitted worktree.
- `cmd /c start-aa.bat`
  - Exited `0` after the Launcher Agent protocol gate was added.

### Final Live Runtime Probes

- Launcher Agent:
  - `python scripts/check_launcher_agent.py --timeout 2`
  - Result: `[OK] launcher-agent protocol ready on 127.0.0.1:9123`
- Listening ports:
  - `127.0.0.1:9123` Launcher Agent
  - `127.0.0.1:8787` Gateway
  - `0.0.0.0:8000` FastAPI backend
- Gateway health:
  - `status: ok`
  - FastAPI connected: `true`
  - Drive mode: `production`
  - FastAPI `ready: true`
- UI shell:
  - `GET http://127.0.0.1:8787/assistants`
  - `200 OK`
  - SPA build: `01df518e`
- LaunchBox:
  - `GET /api/launchbox/platforms?exclude_lora_specialized=1`
  - Platform count: `28`
- Doc appliance readiness:
  - `status: degraded`
  - blockers: `0`
  - warnings: `1`
  - owner panel: `Wiz`
  - next action: review emulator executable paths.
- Doc cabinet overview:
  - `status: blocked`
  - owner panel: `Gunner`
  - adapter-missing warnings: `0`
  - panel statuses:
    - Doc: `degraded`
    - Chuck: `degraded`
    - Wiz: `degraded`
    - LoRa: `ready`
    - Blinky: `degraded`
    - Dewey: `ready`
    - SAM: `ready`
    - Vicky: `degraded`
    - Gunner: `blocked`
  - Blocking reason: no Retro Shooter gun/receiver detected.
  - Physical validation unknown: Chuck, Wiz, LoRa, Blinky, Dewey, SAM, Vicky, Gunner.

### Final Readiness Judgment

The software gates now show zero blockers, but this is not a 10/10 appliance
claim yet. The current baseline is a software-ready, physically-unproven RC
candidate with explicit warnings. The remaining hard gates are physical cabinet
proof for Gunner, Blinky, Chuck, Wiz, LoRa/Sam launch-score loop, Vicky audio,
and any Fleet Manager unattended command polling requirement beyond the
implemented command receive/status handler.

### Post-Commit Branch Snapshot

- Created new branch: `codex/appliance-readiness-2026-06-08`.
- Branch points at commit: `8dda55e2a05fa0a242d9225aa3cf96f5d602f241`.
- Commit message: `Production readiness: appliance snapshot and RC evidence`.
- Source branch still also points at this commit: `codex/git-discipline-2026-06-04`.
- Worktree state when branch was created: clean.
- Push status: not pushed; configured remotes previously returned `Repository not found`.

## 2026-06-09 - Demo Readiness Recovery And Nine-Panel Pass

### Branch And Backup State

- Active branch: `codex/appliance-readiness-2026-06-08`.
- Recovery baseline commit: `61a5c3a Demo readiness recovery hardening`.
- Follow-up commit: `9caa81d Harden Chuck and Blinky provider fallback`.
- Branch pushed to private RC repo:
  - `https://github.com/ggarcade/Arcade-Assistant-Golden-Drive-RC`
  - Branch: `codex/appliance-readiness-2026-06-08`
  - PR URL: `https://github.com/ggarcade/Arcade-Assistant-Golden-Drive-RC/pull/new/codex/appliance-readiness-2026-06-08`
- Old configured remotes `origin` and `jules` still return `Repository not found`; do not rely on them for backup.

### What Changed Today

- Unified the panel TTS contract around `voice_profile` and added diagnostics/circuit-breaker visibility.
- Removed Dewey News' hardcoded TTS voice path so it uses the shared Dewey TTS client.
- Tightened LaunchBox LoRa's Pac-Man arcade inference so "Pac-Man arcade" resolves to the original arcade candidate instead of falling into needless numbered clarification.
- Added AI provider resilience:
  - Gemini is currently failing with prepaid-credit exhaustion.
  - Anthropic fallback can rate-limit under large prompt load.
  - Gunner, Vicky, Chuck, and Blinky now fail soft to truthful local readiness instead of returning 500s.
- Regenerated and committed the tracked `frontend/dist` build as part of the recovery baseline.

### Nine-Panel Demo Pass Result

- Browser routes loaded for all nine panels:
  - LaunchBox LoRa
  - Dewey
  - ScoreKeeper Sam
  - Doc / System Health
  - Controller Wizard / Wiz
  - Controller Chuck
  - Gunner
  - LEDBlinky / Blinky
  - Vicky
- All nine chat/API paths answered after the Chuck/Blinky provider-fallback fix.
- All nine TTS profiles returned `200 audio/mpeg` with non-empty MP3 output:
  - `lora`, `dewey`, `sam`, `doc`, `wiz`, `chuck`, `gunner`, `blinky`, `vicky`
- Gateway health: `status: ok`.
- FastAPI backend health: `status: ok`, gateway connected.
- Focused tests after final fix:
  - `python -m pytest backend/tests/test_chuck_blinky_provider_fallback.py backend/tests/test_gunner_vicky_provider_fallback.py backend/tests/test_tts_voice_profiles.py -q`
  - Result: `7 passed`.

### Current Honest Readiness

- Software demo-readiness looks good for the June 9 morning walkthrough.
- Doc readiness remains `degraded` because emulator path coverage is partial: `29/63 configured emulator paths validated`.
- Chuck remains `needs_setup` until the real cabinet encoder is physically detected/proven.
- Gunner remains `blocked` without Retro Shooter gun/receiver hardware.
- Blinky remains warning/degraded until LED channel map/XML/native LEDBlinky/LED-Wiz physical proof is recorded.
- Vicky readiness is currently `ready` from local voice/TTS/active-actor evidence.
- ScoreKeeper Sam MAME readiness is currently `ready` for proven ROM score capture with manual fallback.

### Tomorrow Morning Validation Plan

- Start ArcadeAI / Arcade Assistant normally and verify gateway/backend health first.
- Walk the nine panels in this order:
  - LoRa, Dewey, Sam, Doc, Wiz, Chuck, Gunner, Blinky, Vicky.
- Use the office hardware available:
  - Handheld controller for Wiz detection/config confidence.
  - Arcade stick/Brook-style board for Chuck detection honesty, but do not treat it as final cabinet encoder proof unless it matches the cabinet declaration.
  - LEDBlinky/LED-Wiz encoder board for Blinky detection confidence.
- Keep final clone readiness blocked until cabinet-only physical proof is done:
  - real cabinet encoder detection
  - real control learn/apply/rollback
  - real LED output/roll-call/channel mapping
  - LoRa launch matrix
  - Sam score capture from real launched games
  - Retro Shooter calibration if hardware is present
  - final Doc readiness with only explicit waivers

## 2026-06-09 - Red-To-Green Clone Closure Pass

- Clone policy locked: no final golden cabinet clone until downstairs physical validation passes.
- Current branch: `codex/appliance-readiness-2026-06-08`.
- Backed up the current appliance recovery work in commit:
  - `0913a6756e5562af183e2da42fb902edaf49b20c`
  - Message: `Back up appliance readiness recovery work`
- Added clone closure manifest:
  - `docs/release-readiness/2026-06-09-red-to-green-clone-closure.md`
- Live readiness after backup:
  - Doc appliance readiness: `degraded`
  - Owner panel: `Wiz`
  - Main warning: `29/63 configured emulator paths validated.`
  - Cabinet overview: `blocked`
  - Owner panel: `Gunner`
  - Main blocker: `No Retro Shooter light gun is detected.`
- Non-repo clone-critical asset evidence:
  - `LaunchBox\Data\Emulators.xml` exists and is hash-recorded in the closure manifest.
  - `configs\ledblinky\led_channels.json` is still missing.
  - `LEDBlinky\LEDBlinkyInputMap.xml` is still missing.
  - `LEDBlinky\LEDBlinky.exe` exists and is hash-recorded in the closure manifest.
- Wiz path policy locked: install/restore missing emulator executables rather than waiving the `29/63` warning.
- Golden clone remains blocked by:
  - Gunner Retro Shooter hardware proof
  - LEDBlinky channel map/XML/export/roll-call/voice-lighting proof
  - Chuck real cabinet encoder detection/input learn/apply/rollback proof
  - Wiz complete emulator path validation plus controller apply/restore proof
  - LoRa/Sam real launch-score loop
  - Dewey/Vicky/Doc live cabinet voice/media/readiness proof

### Final Closure Verification

- Gateway was restarted to load the committed code and current frontend build.
- Gateway listener after restart:
  - `http://127.0.0.1:8787`
  - SPA build: `ea13cd14`
- Live health:
  - `/api/health`: `200`, `status: ok`
  - `/api/local/health/appliance-readiness`: `degraded`, owner `Wiz`
  - `/api/local/health/cabinet-overview`: `blocked`, owner `Gunner`
- Live Blinky TTS probe:
  - `/api/voice/tts` with `voice_profile: blinky`
  - Result: `200 audio/mpeg`, non-empty MP3 response
- Correct LED/Blinky read-only gateway header contract:
  - Include `x-scope: state` for status/readiness routes.
  - Without `x-scope`, the gateway correctly returns `400` instead of silently serving state.
- Software gates completed:
  - backend focused suite: `145 passed`
  - Wizard frontend Jest gate: `6 passed`
  - LoRa parser gate: `3 passed`
  - LoRa gateway compatibility gate: `65 passed`
  - Blinky Node appliance gate: `9 passed`
  - Gateway Blinky verification: passed
  - Frontend production build: passed
  - Appliance preflight: `READY TO COMMIT`
- Committed closure report before this verification note:
  - `d901fa3 Add post-closure release candidate report`
  - This final verification note is committed separately after the live gateway/TTS checks.


---

## 2026-06-09/10 Overnight Session - Golden-Prep Phases 0-2 (Advisor/Executor Workflow)

**Session:** June 9 evening through June 10 ~12:30 AM EDT
**Scope:** Fresh-eyes optimization assessment, golden-drive execution plan, and Phase 0-2 work-order execution under a new advisor/executor workflow.

### Workflow Used

- Claude (Claude Code) acted as ADVISOR: wrote the assessment, the execution plan, and every work order; reviewed every executor report; made no production code changes itself.
- Codex acted as EXECUTOR: ran one advisor-authorized work order (or small batch) at a time on branch `chore/golden-prep-2026-06`, reported verbatim verification, stopped between batches.
- Process docs: `docs/optimization-assessment-2026-06-09.md` (findings, IDs SEC/Q/C/P/S/G) and `docs/golden-drive-execution-plan-2026-06-09.md` (work orders, decisions, tracker). The plan document on disk is the source of truth for order text and decisions (standing rule 8, added after a stale pasted authorization caused one rework).

### Completed Work Orders (all reviewed and approved)

- WO-01: deleted untracked secret-bearing `.env.bak-*` / `register_cabinet.py.bak-*` files; drive sweep clean (no commit - files were untracked).
- WO-02 `5a3fb47`: score outbox no longer deletes spooled scores on failed upload; per-row logging; new `backend/tests/test_supabase_outbox.py` (4 passed).
- WO-03 `4ce4aca`: autostart installer now registers `start-aa.bat` (canonical) instead of the dev 8787 launcher.
- WO-04 `cc62462`: `clean_for_clone.bat` now deletes root backup files, checks SERVICE_ROLE/SERVICE keys, and exits 1 `[BLOCKED]` on live secrets instead of printing `[OK]`.
- WO-05 `1b1eb08`: backend global exception handler logs stack trace + method/path (was silent); new focused test.
- WO-06 `a4472a7`: unknown `/api/*` paths return JSON 404 from the gateway instead of the SPA shell with 200.
- WO-07 `2b09009`: `tts.py` uses the DEFAULT_VOICE constant; Chuck docstring voice ID corrected.
- WO-08 `33d2c90` + WO-08R `3607450`: canonical clone runbook `docs/clone-procedure.md`; first pass was written against a stale full-disk D1 and was reworked same night to the real pipeline (file-level Arcade Drive Manager clone; cabinets run their own Windows). Stale `deploy-to-golden.bat` deleted. The six `golden-drive\` planning docs are declared superseded by the runbook.
- WO-09 `0d9c9fe`: `scripts/preflight_clone.py` clone preflight gate scans the whole Master Build tree (skips ~3TB content dirs), blocks on secrets/backups/identity-at-both-levels/dev-leftovers/missing must-ship assets at repo AND drive level; `npm run preflight:clone`; 6 tests passed; dev drive correctly reports BLOCKED (359 blockers).
- WO-10 `4e333f0`: `backend/requirements.lock.txt` generated from the validated venv; `install-cabinet.bat` installs from the lock with loud fallback.
- WO-25 `1df9201`: scrub removes internal docs at clone time; runtime-reference pre-check KEPT `prompts\` (panel prompt loading) and `docs\` (manifest validators) - WO-29 tracks narrowing docs\.
- WO-28 `f6c0401`: read-only drive-level inventory for decision D5 (`docs/release-readiness/2026-06-10-drive-level-inventory.md`).
- WO-27 `bfda317`: scrub now covers drive-level `..\.aa` identity (guarded by LaunchBox\Data + .aa presence), removes the dead drive-level `.git` only when HEAD is absent, and fixes the pre-existing unquoted-path bug in the :DeleteFile/:CleanFolderContents/:RemoveTree helpers (latent clone-time failure on paths with spaces).

### Decisions Recorded (Greg)

- D1: clone method = FILE-LEVEL via the Arcade Drive Manager app (`C:\Users\Dad's PC\Desktop\Arcade Drive Manager`, robocopy /MIR /MT:16). Cabinets run their own Windows; the clone is the data drive. DPAPI vault does NOT travel - per-cabinet `encrypt_secrets.py` required at provisioning.
- D2: cabinets go to customers eventually - WO-26 (no service-role key on shipped drives) is a hard gate before any cabinet leaves Greg's control.
- D3: fix channel = re-clone until the Fleet Manager remote update apply/rollback lane is built and proven.
- D4: nothing internal ships; known gap - `docs\` and `prompts\` ship whole for now due to runtime references (WO-29).
- D5: drive-level dirs - config\/configs\ ship as-is; state\/logs\/Arcade Assistant\profiles\/prompts\ keep dirs but reset contents at clone time; backend\/frontend\/templates\/fleet-console\/golden-drive\/launchbox-plugin\/.vscode\ scrub (WO-31 implements B+C); the 137 GB headless drive-level `.git` is being archived off the clone tree.

### Notable Discoveries

- TWO live `.aa` identity roots exist (drive level and repo level) because `drive_root.py` falls back to AA_DRIVE_ROOT while `run-backend.bat`/`run-gateway.bat` set AA_IDENTITY_ROOT to the repo. WO-30 (stub) tracks unifying this.
- The drive-level `.git` (objects-only, no HEAD, ~137 GB) was being actively RE-FILLED during the session by five ORPHANED agent-harness `git add -A` processes (parents already exited) while Antigravity's `2026-06-09-deduplication-prep` robocopy /MOVE drained it to `W:\Arcade-Assistant-Inside-Baseball\archives\`. With Greg's authorization the five zombies were stopped at ~00:10; the drain continued (132.4 GB remaining at 00:15). Standing caution: agent sessions must not run git snapshots with cwd at the drive root.
- WO-28 verdicts: drive-level `config\`, `configs\`, `state\`, `logs\`, and `Arcade Assistant\` are LIVE (current code references them); `backend\` at drive level is an empty directory tree (the 2026-05-28 timestamp was its creation, not content).

### Open Items For Next Session

- WO-31 (Batch 6, solo, hazard-class): implement D5 groups B+C in the scrub + extend ScoreKeeper-preservation detection to drive-level score state. Order text is written in the plan doc.
- WO-26 lane: remove service-role key from shipped drives (advisor drafts orders when opened). WO-29: narrow docs\ shipping. WO-30: unify identity root.
- EXT-1: commit + smoke-test the Arcade Drive Manager (Antigravity/human lane) before clone #1.
- EXT-2: verify the drive-level `.git` drain completed and nothing recreates it.
- HUMAN: Supabase dashboard check that the OLD service-role key from the deleted .env.bak files is revoked.
- The plan doc and this log entry are uncommitted on `chore/golden-prep-2026-06`; commit as a docs commit next session.

### Tomorrow's Panel-Quality Focus (Greg's priorities, 2026-06-10)

1. LaunchBox LoRa: speech-intent parsing reliability (struggles to nail human speech with intention despite substantial existing work).
2. Dewey: inconsistent lookups against his own local picture/video library.
3. ScoreKeeper Sam: live MAME score tracking must work at all times.
4. Controller Wizard (Wiz) + Controller Chuck: "the same thing wearing different clothes" - consolidation/dedup of the two controller panels (aligns with assessment findings C1-C3).
5. LEDBlinky: nail the panels down so the driver can be confidently duplicated.


---

## 2026-06-10 Day Session - Panel Diagnoses, LoRa Wave, Two-Executor Operations

**Session:** June 10, ~9 AM through ~5:30 PM EDT
**Scope:** Four panel diagnoses, the complete LoRa quality wave, second executor calibrated, one incident, and the LORA-5 rebuild authorized for tonight's 8:30 session.

### Workflow

- Advisor: Claude (orders, reviews, no production code). Executors: Codex AND Antigravity - both calibrated (Antigravity passed via WIZ-3). Standing rule 9 added: every report begins "Executor: <name>"; a commit is not complete until its report reaches the advisor.
- All order texts and decisions live in docs/golden-drive-execution-plan-2026-06-09.md (rule 8). Persona Constitution DRAFT at docs/persona-constitution-2026-06-10-DRAFT.md (five rungs; awaiting Greg's ratification).

### Morning Diagnoses (read-only advisor agents; full reports in agent transcripts)

- LoRa: no single intent decision point - a ~21-gate regex corridor runs before the AI; browse phrasings unrecognized; the Pac-Man fix was a hardcoded band-aid; no undo existed anywhere.
- Sam: CANNOT capture MAME scores today - the launched MAME has hiscore OFF (285/285 logged launches); the live Lua plugin is uninstalled and carried old-drive-letter fossil paths; the backend watcher watches the wrong file; hi2txt parse failures are silent.
- Wiz: the autoconfig "regression" is deliberate narrowing (June 2 scope-down + June 4 certified gate: one-click = retroarch/dolphin/pcsx2/ppsspp; cemu and four others parked preview-only). The 29/63 warning counts LaunchBox Emulators.xml inventory vs executables on disk - a curation problem, not a Wiz problem.
- Dewey: four uncoordinated lookup systems, drifted regex copies, normalizers that disagree on "Pac-Man", an April-8 index shadowing the live filesystem, a web fallback that preempts local files, and all failures silent.

### Executed And Advisor-Reviewed Today (chronological)

- WIZ-3 `1e8894f` (Antigravity, calibration PASSED): Doc's emulator next-action tells the truth.
- LORA-1 `f3f9059` (Codex): single browse-word constant; dead numbered-menu code removed.
- LORA-2 `40b2730` (Codex): spoken undo after auto-launch (~60s window).
- Bezel incident (direct assignment): `32b1249` - guarded -view "Bezel Artwork" launcher flag + repair script; cause: MAME persisted a screen-only view to galaga.cfg during the morning Galaga session; root cause formally "not determined" with mtime evidence.
- SAM-2 `bc83f00` (Antigravity): live-score plugin/installer old-drive-letter fossils replaced with install-time path derivation from the canonical drive root; placeholder-token guard so substitution can never silently no-op.
- LORA-3 `ed16e84` (Codex): general act-with-confidence rule; Pac-Man is now a 3-line data wrapper over resolveTitleOnPlatform; last-offered trust amplifier; "or number" copy fixed.
- LORA-6 `ab6f5d0` (Codex): supersession across ALL pending contexts; possession questions ("don't you have X") answered properly; the no-op narrowing message is now impossible. Both of Greg's live transcripts are encoded as tests.
- LORA-4 `41c150b` (Codex): three intent policies verbatim in system_prompt.js + persona-worded in prompts/lora.prompt.
- LORA-8 `26e25fd` (Codex, direct): live-failure fix (STT "Technoble" for Tecmo Bowl + session lost across the 4:07 PM gateway restart) - shared gateway/services/titleAliasResolver.js + HUMAN-EDITABLE configs/title_aliases.json, rich session persistence with legacy hydration, cold-context fallback. Spec change purely additive (137 insertions, 0 deletions).
- Gateway suite grew 69 -> 88 tests across the day; the advisor re-ran it independently at every review.

### External Lanes (Antigravity)

- EXT-1: Drive Manager overhaul COMMITTED (`15bae39`, its own repo). Proof clone STOOD DOWN - the advisor's inventory hard gate found Greg's Xbox (~1.77TB) + Xbox 360 (~1.71TB) libraries on the designated I: target; mirror-mode would have deleted them. New finding EXT-3: the Drive Manager needs subfolder targeting. D6 DECIDED: the Drive Manager stays canonical; the proof rides the first blank drive.
- EXT-2 CLOSED: the drive-root git remnant is fully drained (the advisor resumed the move with Greg's authorization; the final 67GB transferred in 28 minutes with zero failures; the drive root is verified clean). The archive holds ~492GB including zombie-fight duplicates - Antigravity's own dedup is pending.

### OUTSTANDING - read this before tonight's work

- **WO-24 (scorekeeper test repair, 15 pre-existing failures) WAS NEVER EXECUTED** - it was Batch 7's second half; the bezel incident interrupted it. Still authorized; order text is in the plan doc. Note: Batch 10's SAM-4 touches adjacent test territory.
- Batch 10 (SAM-3 + SAM-4, Antigravity): authorized; REPORT NOT YET RECEIVED at the time of this entry.
- LORA-5 REBUILD (R1-R4) authorized for tonight 8:30: one sitting, commit per phase, the 88 tests are immutable, stopping on a rung = success. Full order in the plan doc. Base commit: 26e25fd.
- Greg open items: SAM-1 (the one-line hiscore enable, which doubles as the bezel-fix acceptance test), the Supabase old-key revocation check, Persona Constitution ratification, and the arcade-wins-ties policy knob.

### Strategy Ruling (Greg, end of day)

The LORA-5 front-door pattern (normalize -> classify once -> explicit state machine -> handlers, one shared resolver) becomes the TEMPLATE for the three consumer-facing conversational panels: LoRa first (tonight), then Dewey and ScoreKeeper Sam. The other six panels are deterministic-first; conversation is not their driver. RESOLVER-1 (one library brain) is the shared substrate under all three.



---

## 2026-06-10 Night Session - THE LORA-5 REBUILD (R1-R4 complete)

**Session:** June 10, 8:30 PM - ~10:15 PM EDT
**Scope:** The conversational-engine rebuild authorized at end of day: one front door, one state machine, one resolver. Executor: Codex, single sitting on fresh quota. Advisor reviewed per-rung.

### Result: ALL FOUR RUNGS, one night

- R1 `cde4874`: titleResolution.js (unified resolver), intent_classifier.js, state_machine.js built BESIDE the corridor; three new unit spec files. 102 tests green.
- R2 `288455f`: read-only intents (greeting/reset/count/browse/possession) dispatched via classifier + machine; emptied corridor branches deleted; classifier fix (cached platform metadata no longer turns "Super Mario Bros" into "Mario Bros"). 104 green.
- FIRST SITTING STOPPED HERE per law L4 - the classifier lacked launch-intent parity with the corridor ("I would like to launch Galaga arcade version", gratitude-prefixed requests). Correct bail; advisor revised R3 to parity-first the same hour.
- R3a `ed45c13`: table-driven launch-parity spec (corridor-pinned launch phrasings classify launch; pinned browse/possession phrasings classify NOT-launch); classifier extended to parity. 130 green. No route changes.
- R3b `3dbc7d0`: launch vs pending refinement, browse follow-up, undo, and chat fallback gating moved under state_machine.js; LLM launch-tool exposure now reads the classifier/machine verdict. 135 green.
- R4 `3ce184b`: orphaned route helpers deleted; launchboxAI.js header rewritten to describe the real architecture (normalize -> classify once -> state machine -> handlers/tool loop); football browse/count unified through one index-first helper (closes LORA-7). 135 green.

### Advisor verification

- Independent run: 5 suites, 135/135. Route 4,239 -> 3,941 lines. The original 88 compat tests remained immutable all night (the hard law).
- Honest scope note: no four-digit line reduction - remaining corridor code is pinned behavior now living in handler bodies; extractable opportunistically with zero topology risk.

### What this means

- The "dumb gate catches smart input" disease class is structurally dead: intent is decided once, with the full resolver available, before any handler runs; supersession is a state-machine law, not five hand-built escape hatches.
- The act-with-confidence thresholds + voice rules + Greg's open arcade-wins-ties knob live in ONE policy object in state_machine.js.
- This front-door pattern is the ratified TEMPLATE for Dewey and ScoreKeeper Sam (Greg's strategy ruling, recorded in the day entry).

### Pending at entry close

- ACCEPTANCE PLAY (Greg, after gateway restart): the seven-step script - football browse stays browse; "10-Year fight arcade" launches with undo; mid-session pivot to Pac-Man; "Don't you have Super Mario Bros" -> possession answer; "Uh Mario Bros" -> the one good tie question; "wrong game" undo; Tecmo Bowl however pronounced.
- Batch 10 (SAM-3/4, Antigravity): report STILL not received. WO-24 still orphaned (no file overlap with Batch 10; safe to assign).
- Greg: SAM-1 one-liner, Supabase old-key check, Persona Constitution ratification.



---

## ADVISOR HANDOFF â€” READ FIRST IN ANY NEW CLAUDE SESSION (written 2026-06-10 ~11 PM)

This section exists so a fresh advisor session starts at full velocity. Read this, then the
Phase P tracker in docs/golden-drive-execution-plan-2026-06-09.md, then `git log --oneline -15`.
Those three together ARE the context. Greg's standing instruction: he is time-limited; the
advisor's job is to keep him able to walk away while work continues safely.

### THE OPERATING MODEL (do not reinvent)

- Claude = ADVISOR. Writes work orders, reviews every result, NEVER writes production code.
  Maintains: the plan doc, this rolling log, the Persona Constitution, persistent memory.
- Codex + Antigravity = EXECUTORS, both calibrated. Greg is the courier: he pastes
  advisor-authored blocks to executors and pastes their reports back.
- THE PLAN DOC IS LAW (standing rule 8): docs/golden-drive-execution-plan-2026-06-09.md
  holds the STANDING RULES block, every order text, all decisions D1-D6, and the trackers.
  A pasted block that contradicts the doc loses; executors STOP on conflict.
- Rule 9: reports begin "Executor: <name>"; a commit is incomplete until its report
  reaches the advisor. When reports go missing, the advisor reviews raw committed diffs
  (this happened repeatedly and works fine - run the suites yourself, read the diff).

### THE PROMPTING STYLE GREG WANTS PRESERVED (this is why he can walk away)

Every work order follows this shape - keep doing it:
1. One-paragraph WHY citing the diagnosis/finding and date.
2. "Re-read first; STOP on mismatch" with file:line anchors (line numbers drift - anchor
   by function names too).
3. Numbered REQUIRED CHANGES, each scoped tight, with explicit SCOPE FENCES naming what
   NOT to touch ("do not merge with X - that is order Y later").
4. Required WHY comments at non-obvious lines, citing the finding ID.
5. Tests REQUIRED per change, named conventions/locations.
6. "Verify (paste verbatim):" - exact commands; the advisor RE-RUNS key suites personally
   at review and reads key diffs.
7. Exact commit message. One commit per order.
8. Batches of 2-3 max; hazard-class LAST and capped at 2; sequential within batch;
   STOP-on-mismatch halts the batch; "stopping on a rung is SUCCESS" for phased work.
- Go-blocks are short authorization wrappers Greg pastes WITH the standing rules + order
  text from the plan doc. The reviews are non-negotiable: verify independently before
  approving; existing tests are IMMUTABLE LAW (a fix that needs to change a pinned test
  = advisor sign-off first, never silent).

### STATE AT HANDOFF (verify with git log before trusting)

- Branch: chore/golden-prep-2026-06. HEAD at handoff: b856d50. Worktree dirty only with
  advisor docs (ROLLING_LOG.md, the plan doc, untracked persona-constitution draft) -
  next session: have an executor do the docs housekeeping commit.
- TONIGHT'S HEADLINE: THE LORA-5 REBUILD COMPLETED, all four rungs, one sitting:
  R1 cde4874 (intent_classifier.js + state_machine.js + titleResolution.js built beside
  the corridor), R2 288455f (read-only intents via classifier), R3a ed45c13 (table-driven
  launch-parity spec - the recovery after a correct L4 bail at R2), R3b 3dbc7d0 (launch/
  refinement/undo under the machine; LLM tool exposure verdict-driven), R4 3ce184b
  (demolition + football count unified = LORA-7 closed). Advisor verified 135/135 across
  5 suites. Route: 4,239 -> 3,941 lines; remaining corridor code = pinned handler bodies,
  extractable opportunistically, zero topology risk.
- WO-24 closed (b856d50): scorekeeper service suite repaired test-only, 34/34 (16 real
  failures: 13 TournamentData bracket_size, 2 fairness expectations, 1 import).
- LoRa wave earlier today: LORA-1 f3f9059, LORA-2 40b2730, LORA-3 ed16e84, LORA-4 41c150b,
  LORA-6 ab6f5d0, LORA-8 26e25fd (shared title aliases - configs/title_aliases.json is
  HUMAN-EDITABLE; teach Greg's STT garbles there). Gateway suite grew 69 -> 135 today;
  most tests are transcribed from sessions GREG PERSONALLY PLAYED - that is the QA loop:
  his transcripts become law.
- IN FLIGHT AT HANDOFF: Batch 12 (DEWEY-3+4) and Batch 13 (DEWEY-2+5) authorized for
  tonight's final passes - order texts in the plan doc. If their reports arrived and were
  reviewed, the tracker reflects it; otherwise review the committed diffs cold (the
  established pattern). DEWEY-2 also closes finding Q12 (untracks the 57MB index).

### OPEN ITEMS (the whole list - check tracker for current state)

- ANTIGRAVITY BATCH 10 (SAM-3 + SAM-4): authorized 2026-06-10 afternoon, NO REPORT, NO
  COMMITS all evening. Check status with Greg before re-issuing; orders are in the plan
  doc; no file overlap with the Dewey lane. SAM-3 = live watcher watches
  mame_live_score.json + cross-language filename pin; SAM-4 = loud hi2txt failures +
  truthful /supported + honest Sam readiness.
- GREG'S EVERGREEN THREE: (1) SAM-1 - one line, hiscore 0->1 in
  Emulators\MAME\plugin.ini (drive level, HIS hands; doubles as bezel-fix acceptance:
  launch Galaga, artwork should show, score should capture); (2) Supabase dashboard check
  that the OLD service-role key from the deleted .env.bak files is REVOKED; (3) ratify
  docs/persona-constitution-2026-06-10-DRAFT.md (five rungs; all panel orders cite it).
- SEVEN-STEP LORA ACCEPTANCE PLAY (Greg, after gateway restart): football browse stays
  browse; "10-Year fight arcade" launches with undo; gratitude-prefixed pivot to Pac-Man;
  "Don't you have Super Mario Bros" -> possession answer; "Uh Mario Bros" -> the
  Mario Bros./Super Mario Bros. tie question; "wrong game" undo; Tecmo Bowl any
  pronunciation. His verdict goes in this log.
- ARCADE-WINS-TIES KNOB: Greg undecided; one line in state_machine.js's policy object
  when he rules ("I'll want to play Galaga" with no platform: ask vs auto-pick arcade).
- CLONE GATE remainder: WO-26 (service-role key off the drive - HARD GATE before customer
  clones; orders to be drafted), WO-29 (narrow docs\ shipping), WO-30 (unify identity
  root), WIZ-6 (bios breadcrumb truth-fix), EXT-1 proof (Drive Manager, needs first blank
  drive - D6 says it stays canonical), EXT-3 (subfolder targeting feature), Antigravity's
  own archive dedup (~492GB). Physical validation downstairs gates the golden clone.
- STRATEGY (Greg's ruling): the LORA-5 front-door pattern (normalize -> classify once ->
  state machine -> handlers; one resolver) is the TEMPLATE for the conversational trio:
  LoRa (done) -> Dewey -> Sam. RESOLVER-1 (one shared library brain for LoRa launch /
  Dewey media / Sam attribution) comes AFTER the per-panel waves stabilize under tests.
  The other six panels are deterministic-first - finish their checklists, protect them.
- WIZ lane parked: WIZ-1 (LaunchBox inventory curation, Greg-guided, makes 29/63 honest),
  WIZ-2 (certify Cemu into the one-click batch), WIZ-4/5 later.
- PHASE 3 golden-prep stubs (Q5/Q6/Q10-13, P-series, WO-25..31 all DONE except noted)
  remain in the plan doc for after physical validation.

### HOW TO START THE NEXT SESSION (literal checklist)

1. Read memory (auto-loaded) -> this handoff -> plan-doc trackers -> git log -15.
2. Reconcile: any commits without reviewed reports? Review their diffs, run their suites,
   update the tracker.
3. Ask Greg only what the tracker cannot tell you (e.g., Batch 10 status, acceptance
   verdict). Do not re-ask decided questions - D1-D6 are settled in the plan doc.
4. Housekeeping commit for advisor docs via an executor.
5. Then continue the lane Greg names - likely Dewey wave completion or Sam (Batch 10
   resolution), then the Sam front-door templating, then RESOLVER-1.


### EXECUTOR POLICY CHANGE (Greg, 2026-06-10 ~11 PM)

Codex is the ONLY executor going forward (fresh context + reset limits). Antigravity is for EMERGENCIES ONLY. Antigravity's unreported Batch 10 (SAM-3 + SAM-4) produced no commits and is REASSIGNED to Codex as Batch 14 (after the Dewey batches 12-13). Antigravity's external lanes (EXT-1 proof when a blank drive exists, EXT-3 subfolder feature, archive dedup) are parked; Greg decides their executor when they wake.

### RECORD CORRECTION + BATCH 10 RESOLUTION (2026-06-10 ~12:45 AM, advisor)

Antigravity's Batch 10 WAS executed: SAM-3 committed e8bd8ba at 15:33 and SAM-4 committed 025cc06 at 15:37 - silently, with no report (the exact failure mode standing rule 9 exists for). The advisor's evening claims that Batch 10 'never produced commits' were WRONG - based on shallow git-log views that never looked deep enough. Discovered at 12:36 AM when Codex's Batch 14 found both commits already ancestors of HEAD and correctly created nothing. Advisor reviewed both diffs post-hoc and APPROVED (cross-language pinning test is exemplary; /supported now matrix-backed; 26 SAM tests green on independent run; WO-24 regression 34 green).

NEW ADVISOR PRACTICE (added to the operating model): claims of absence require deep verification - git log --all --grep before asserting work does not exist. The executor-side lesson stands too: a commit without a report is invisible work, and invisible work nearly got re-executed.

With this, the ENTIRE Sam plumbing lane has been complete since 3:37 PM: SAM-2/3/4 (Antigravity) + WO-24 (Codex). The only thing between Sam and live MAME score capture is SAM-1 - Greg's one-line hiscore flag flip.

### SECOND CORRECTION - ANTIGRAVITY EXONERATED (2026-06-10 ~12:50 AM, per Greg)

Antigravity DID report Batch 10 complete - to Greg. The report was never pasted forward to the advisor (courier hop dropped, Greg's own accounting). So: Antigravity executed AND reported correctly; the loop's single human relay simply dropped one packet during a sixteen-hour, three-AI day. The executor-side lesson is withdrawn; the advisor-side lesson (verify absence deeply before asserting it) stands and is the real safety net for dropped relay packets. The session-start reconcile step in the handoff checklist (any commits without reviewed reports -> review from diffs) is the systematic catch for this failure mode, and it worked tonight.


---

## 2026-06-11 Early-Morning Session - Dewey Wave, Batch 13, Batch 14 Verification

**Session:** June 10 night into June 11 early AM EDT
**Executor:** Codex only, per the new executor policy.
**Scope:** Finish Dewey's media honesty/index wave, verify the reassigned Sam batch, and stop cleanly. No advisor docs/persona draft code-path changes were folded into the product commits.

### What landed

- Batch 12 had already closed and was advisor-approved: DEWEY-3 `712de62` and DEWEY-4 `30c1727`.
  - DEWEY-3: Dewey media lookup outages no longer masquerade as "not found"; clients now distinguish OK/MISS/UNAVAILABLE.
  - DEWEY-4: the live LaunchBox image probe learned LaunchBox's filename dialect (colon/apostrophe sanitization and region suffix preference) without touching LoRa's resolver.
  - Advisor verification: 123/123 across five suites; `.jsx` coverage note accepted.
- Batch 13 completed in one Codex pass:
  - DEWEY-2 `915c01f`: dual-tree Dewey image index, manifest object shape, shared LaunchBox-normalized keys, Cache/temp exclusions, SWR-style stale rebuild on backend startup, lazy mtime reload in backend and gateway readers, stale-index shadow fallthrough, and Q12 closed by `git rm --cached backend/data/dewey_image_index.json` while leaving the physical index on disk.
  - DEWEY-5 `d9da7cd`: local library now outranks web fallback; web only runs when a matched game has no local media at all; missing requested media type returns local alternates with `localAlternateUsed`; web fallback failures are loud and status-bearing; web cards render a visible `from the web` tag and sort behind local media in the frontend.
- Batch 14 executed as a verification/reconciliation rung, not a new code rung:
  - SAM-3 `e8bd8ba` and SAM-4 `025cc06` were already ancestors of HEAD.
  - Codex correctly created no duplicate commits.
  - Verified SAM-3: live watcher watches `mame_live_score.json`, the filename is pinned cross-language against the Lua plugin source, and the watcher handles the live file's single-game JSON object shape.
  - Verified SAM-4: hi2txt parse failures log loudly and count in watcher status, `/api/local/hiscore/supported` is matrix-backed, and Sam readiness reports proven/partial/unproven truth from the capability map.

### Verification Ledger

- DEWEY-2:
  - `python -m py_compile` on touched Python files passed.
  - `pytest tests/backend/test_dewey_image_index_builder.py backend/tests/test_dewey_media_intent.py -q`: 23 passed.
  - `npm test -- gateway/tests/dewey_media_resolver.spec.js --runInBand`: 10 passed.
  - `git ls-files backend/data` confirmed `dewey_image_index.json` is no longer tracked.
- DEWEY-5:
  - `node --check` on touched JS/test files passed.
  - Focused DEWEY-5 specs: 23 passed.
  - Existing Dewey resolver spec: 10 passed.
  - LoRa compat fence: `gateway/tests/launchbox_ai.compat.spec.js`: 89 passed.
  - Backend touched pytest: 23 passed.
  - `cd frontend && npx vite build 2>&1 | findstr /i "error"` produced no error matches; generated `frontend/dist` churn was restored/cleaned before commit.
- Batch 14 / Sam:
  - SAM-3 compile + pytest set: 18 passed.
  - SAM-4 compile + pytest set: 18 passed.
  - WO-24 regression: `backend/tests/test_scorekeeper_service.py`: 34 passed.

### Important Corrections And Lessons

- The earlier "Batch 10 produced no commits" record was corrected twice:
  1. SAM-3/SAM-4 commits existed and were already in ancestry.
  2. Antigravity had reported them to Greg; the missing hop was the report not being pasted to the advisor.
- The new reconcile practice is validated: before re-issuing any "missing" work, run deep git verification (`git log --all --grep`, ancestry checks, file history) and review any unreported diffs cold.
- The Sam plumbing lane is now complete in code: SAM-2/3/4 plus WO-24. Live MAME score capture still awaits SAM-1, Greg's physical one-line hiscore flag flip.

### State At Stand-Down

- HEAD: `d9da7cd` (`DEWEY-5: local library outranks web fallback; web results labeled`).
- Relevant complete commits since the prior handoff:
  - `712de62` DEWEY-3
  - `30c1727` DEWEY-4
  - `915c01f` DEWEY-2
  - `d9da7cd` DEWEY-5
  - `e8bd8ba` SAM-3 (pre-existing ancestor, verified)
  - `025cc06` SAM-4 (pre-existing ancestor, verified)
- Final worktree before this log edit was dirty only with advisor/log artifacts:
  - `ROLLING_LOG.md`
  - `docs/golden-drive-execution-plan-2026-06-09.md`
  - `docs/persona-constitution-2026-06-10-DRAFT.md`

### Open For Tomorrow

- Greg physical actions: SAM-1 hiscore flag flip, Supabase old service-role key revocation check, Persona Constitution ratification.
- Advisor/doc housekeeping: commit the rolling log + plan doc/persona draft updates deliberately, not mixed with product code.
- Next product lane is Greg/advisor choice: Sam front-door templating, remaining clone-gate hard items, or RESOLVER-1 once the per-panel waves are stable.

---

## 2026-06-11 Day Session - Reconcile, DOCS-1, SAM-6 Front-Door Wave

**Advisor:** Claude (fresh session, started from the handoff per Greg's instruction).
**Executor:** Codex only, PLAN MODE by default (new standing protocol below).

### Protocol additions (Greg, this morning)
- Meaty phased orders that keep Codex productive in one sitting; exploit its context.
- Every order states explicitly: a human being will read this code and must
  understand what was done and why (human-auditable emphasis in the order text).
- Codex runs in PLAN MODE by default; the advisor marks trivial verbatim orders
  "RUN DIRECT". Recorded in advisor persistent memory.

### Session-start reconcile
- HEAD was d9da7cd (DEWEY-5); no commits after stand-down; every commit had a
  reviewed report; worktree dirty only with the three advisor doc files. Clean.
- Tracker fixes: LORA-8 stale "pending commit" note cleared (26e25fd verified in
  ancestry); duplicate LORA-4 and LORA-7 stub rows removed.

### DOCS-1 (run direct) - CLOSED
- Commit 0829ffb: exactly ROLLING_LOG.md, the plan doc, and the persona-
  constitution draft. Advisor verified the stat and the clean worktree.

### SAM-6 - Sam front-door wave R1-R4 - CLOSED, advisor approved
- Advisor diagnosis (before ordering): (1) Sam's constitution front-door
  (route_for_text ~:751, detect_direct_template ~:806, 21 green tests) was NEVER
  CALLED by the live chat path - Chuck and Blinky wire theirs; Sam was the
  outlier. (2) Named-game score questions loaded NO score data into context -
  hallucination/deflection risk on Sam's core duty. (3) No backend consumption
  of the LORA-8 alias file for STT garbles.
- Plan-mode rulings were codified into the doc BEFORE execution: route_handoff
  is a first-class verdict wrapping ROUTING_TRIGGERS (no pattern copy); the R1
  baseline names pre-existing suites only. Codex executed a correct rule-8 STOP
  while the doc briefly contradicted the chat answer - the doc was amended
  first, then re-issued. The loop worked exactly as designed.
- Four rungs, one commit each: R1 5ee79b5 (classifier beside the flow, parity
  with all three existing detectors pinned), R2 9f1df32 (front-door wired;
  deterministic replies short-circuit before context cost; optional
  turnMode/sessionAudience fields match Chuck/Blinky exactly;
  response_model_exclude_none keeps old clients' response shape), R3 35c76df
  (named-game score context ok/miss/unavailable per the DEWEY-3 shape;
  sam_title_resolution.py with read-only alias consumption + cross-language pin
  test; _normalize_game_name extracted to ONE normalizer), R4 b2c14e8 (classify
  once; the ad-hoc tournament gate absorbed; the query function retained).
- Advisor verification (independent): 165/165 across 8 suites re-run personally;
  wave footprint exactly 6 files; fences held (nothing under gateway/ or
  frontend/; configs/title_aliases.json untouched; scorekeeper.py limited to
  the normalizer import swap, zero re. usages left behind).
- Review observations -> SAM-7 stub in the plan doc: (a) the Python alias
  normalizer misses the typographic-apostrophe strip the gateway contract has;
  (b) the tournament-history detector mirrors rather than delegates to the
  original gate (parity-pinned, still a drift seed); (c) the current-game
  context reuse synthesizes a fake request + asyncio.run to respect the
  scorekeeper fence - functional and WHY-documented; extract properly when
  that fence next opens.

### Live-effect note
- The running FastAPI backend must RESTART to serve the new Sam behavior (same
  as LORA-1/2 needed the gateway restart).
- Sam acceptance utterances for Greg's next downstairs trip (after restart):
  "What can you do?" -> deterministic registry reply; "Is the score live?" ->
  truth template; "What's the high score on Galaga?" -> grounded answer or an
  honest miss naming the game; a deliberately garbled title from the alias file
  -> resolves; a Dewey-flavored question -> handoff shape.

### Open at this entry
- Greg's evergreen three: SAM-1 hiscore flip (still the only thing between Sam
  and live capture; doubles as bezel acceptance), Supabase old-key revocation
  check, persona-constitution ratification.
- Seven-step LoRa acceptance play (after gateway restart) + arcade-wins-ties ruling.
- Advisor docs dirty again (this entry + plan doc) - next housekeeping commit.
- Next lane: Greg's call - Dewey front-door templating, clone-gate hard items
  (WO-26 first), or RESOLVER-1 once the trio stabilizes.

### Afternoon addendum - panel promise audits, D7, Chuck descope (2026-06-11 PM)

- Greg protocol correction (recorded in advisor memory as gui-is-the-spec):
  "the GUI must fulfill its own promise" = BUILD missing GUI-advertised
  features; do NOT relabel the GUI to match the code. Waivers/honesty
  labeling reserved for hardware absent on the dev PC and interim states.
- Chuck GUI-first audit: wiring layer 100% real (every call the 2,184-line
  live panel makes has a live route). Quality gap found: demul/flycast
  configure-all wrote generic keys no emulator grammar backs -> CHUCK-1.
- CHUCK-1: R0 a2185a9 captured the REAL drive grammar as fixtures + launch
  evidence: LaunchBox runs Naomi/Atomiswave via RetroArch flycast_libretro
  with Wiz-owned canonical appendconfigs; Demul + standalone Flycast exist
  ONLY in Gun Build; LaunchBox's three Demul entries point at absent paths.
  R3 79e64cd fixed the chuck-redesign alias (rendered the LEGACY panel).
  R1/R2 superseded by D7 before execution. Mid-flight plan-mode rulings:
  honor the stop rule but carry ruling evidence; R3 ran as independent rider.
- DECISION D7 (Greg): "Gunner is in charge of all the light gun games -
  lessen Controller Chuck's scope." Chuck -> four native lanes (mame,
  mame_gamepad, model2, supermodel); Demul/standalone-Flycast = Gunner
  territory (fixtures retained as Gunner groundwork); non-gun
  Naomi/Atomiswave input stays with Wiz's working RetroArch machinery;
  Gun Build out of Chuck scope; dead Demul launcher entries fold into WIZ-1.
- CHUCK-2 (executes D7) - CLOSED, advisor approved: R1 dde48c3 backend
  descope, R2 9051069 Gunner handoff widened (incl. an approved native-ask
  guard so "configure mame gamepad" stays with Chuck instead of matching
  Wiz's generic gamepad trigger), R3 eec09db GUI presents exactly four lanes
  (two lane components deleted). Advisor re-ran 89/89 backend + 40/40
  frontend personally; 15 files, +119/-405; fences held. CONDUCT NOTE
  recorded: one off-authorization test stub edit (readiness mock 6->4),
  substantively correct but unflagged in the report.
- Persona constitution draft grew two sections: the domain-ownership map
  (D7 is its first written ruling; ownership-line crossings are GREG
  decisions) and the nine launcher-card promises VERBATIM from Greg's
  screenshot. Vicky identified: Voice Assistant (hands-free control, speech
  input, TTS). Greg offers targeted panel screenshots on request.
- Card promises now banked as per-panel audit seeds (advisor memory:
  launcher-panel-promises): LoRa playlists/import-sources; Dewey
  manuals/repair help; Sam run-history archive + View High Scores button;
  Chuck overlays/quick actions (audit tail); Gunner Sinden/Gun4IR/
  auto-calibration/CRT profiles; Doc real-time claim.
- Standing reminders: restart BOTH gateway (LoRa) and backend (Sam) tonight;
  SAM-1 flip + seven-step LoRa acceptance + Supabase key check +
  constitution ratification (now incl. the ownership map + Vicky row).
- Next: Wiz audit (advisor, in progress; Wiz panel screenshot requested),
  then Gunner audit (moved up - he inherited the light-gun world), Blinky.

### Late-afternoon addendum - Dewey pivot, DEWEY-6 wave (2026-06-11 ~3-4 PM)

- Greg pivot + sequencing ruling: finish Dewey 100% FIRST (front-door
  conversational engine "or a more sophisticated version"), THEN directly to
  Controller Wizard (one session expected: slight regressions + a couple of
  emulators stuck on preview mode = WIZ-2/WIZ-4 certifications). Vicky and
  the engineering bay after. Advisor's Dewey diagnosis inputs: Greg's three
  panel screenshots (main/news/trivia), the 2026-05-28 panel audit
  (docs/audits/panels/dewey.md), and fresh corridor reads.
- Dewey diagnosis highlights: dewey_chat.py was a 2,096-line corridor (nine
  scattered detectors; LLM speaks first then templates overwrite its reply -
  the "stilted" root cause; duck-hunt band-aid; private normalizers).
  THE CHIP DECISION WAS UNGOVERNED: target_gem regex-extracted from an
  LLM-emitted [ROUTE:] tag, validated against nothing, untested. F9 LIAISON
  DOOR CONFIRMED STILL QUARANTINED (HotkeyOverlay.jsx unmounted since
  2026-04-13; backend hotkey stream waits with no consumer) - Greg's
  downstairs F9 answer pending; decides DEWEY-9's shape.
- Greg asks recorded: video snaps as first-class media answers (drive has
  10,821 LaunchBox videos; resolver already half-speaks video) = DEWEY-7;
  trivia auto-refresh (engine + 24h scheduler confirmed REAL) = DEWEY-8;
  chip hardening + F9 restoration = DEWEY-9. "Manuals" per Greg = the
  LaunchBox knowledge base (already wired); "step-by-step repair help"
  still needs his definition.
- DEWEY-6 CLOSED, advisor approved: R1 b9f45e4 (classifier beside the flow,
  parity pinned, reuses sam_title_resolution - no third normalizer),
  R2 e5f2d49 (deterministic chip routing; LLM tag demoted to validated
  fallback; specialist registry matches TODAY's PANEL_TARGET_MAP - doc now
  mapped, SAM the one missing chip), R3a 0cd40ca (media grounded BEFORE the
  model; persona speaks over it), R3b af0bb2c (verdict-keyed context;
  duck-hunt retired to data), R4 15618a0 (prompt rewrite: LLM routing map +
  entire [MEDIA:] protocol deleted; never-reference-images rule REVERSED;
  intent policies + persona voice guidance in; stale V1 routing bans on
  Sam/Doc lifted). Advisor re-ran 99/99 across 9 suites personally.
- Review notes: DEVIATION (recorded, non-blocking) - R3a's filler
  magic-string overwrites survived narrowed (~:2378-2382), behaviorally
  inert per pins, unflagged in the report; removal rides DEWEY-9.
  Post-hoc approved: historian-prompt test repointing (legitimate
  prompt-pin class). Advisor template lesson saved to memory: pre-authorize
  content-pin tests for files the order rewrites + require off-list flags.
- Index summary regenerated by the DEWEY-2 SWR rebuild during tests (v2,
  built 2026-06-11T18:35Z) - tracked-file churn rides next housekeeping.
- RESTART NOTE extended: tonight's restart now covers gateway (LoRa) +
  backend (Sam AND Dewey).

### Evening addendum - Wiz pivot, WIZ-2 Cemu certification (2026-06-11 ~4-5 PM)

- Greg steered the refinement tour to Console Wizard with four arrowed panel
  screenshots ("get Cemu fixed"). Advisor diagnosis: the five [PREVIEW]
  lanes (cemu/duckstation/redream/rpcs3/yuzu) are parked SOLELY by
  AUTO_CONFIGURE_BATCH_CERTIFIED (manager ~:114, honest preview_only branch
  ~:2577); ALL FIVE are installed under LaunchBox\Emulators\; Cemu's guarded
  single-lane constellation was already fully built (+13 test files); the
  deep panel's "PROFILE DISCOVERED: no" was idle pre-refresh state, not a
  failure. Arrow-1 identity warning likely per-user design working (saved
  mapping belongs to fergdaddy; GUEST -> machine fallback) - tone check
  queued; amber "Chuck sync signature is stale" = real session item queued.
  WIZ-1 curation gains LaunchBox's dead first Cemu entry
  (..\Emulators\Cemu\Cemu.exe - dir absent; cemu_1.26.2 entry is live).
- WIZ-2 R0 STOP (correct): baseline red - CHUCK-2's D7 note rewrite in
  console_wizard_domains.py broke wizard-side WORDING pins
  (test_console_wizard.py ~:2028 + same class ~:2148). ADVISOR OWNS THE
  MISS: CHUCK-2's verify list never included the wizard suite though the
  order touched a wizard file. Lesson recorded in advisor memory: verify
  lists must cover every suite asserting against every touched file,
  cross-panel. Codex also self-corrected a PowerShell glob literalism in
  the baseline command - good conduct.
- WIZ-2 CLOSED, advisor approved: step-0 85dfbb2 (wording pins re-anchored
  to "CHUCK-2/D7", behavioral assertions untouched), R1 0ed41e1 (batch
  adapter REUSES existing cemu services), R2 b0e349d (cemu certified with
  WHY citing the R0 proof hash; a still-parked lane pinned so WIZ-4 truth
  holds), R3 5ffe4c8 (domain evidence cites proof). R0 environmental proof
  ran READ-ONLY on the live drive: proof_collected,
  hash 8ced76d8...3810b78, safety flags all clean, controller0.xml found.
  Advisor re-ran 554/554 (wizard + 17 cemu files + the new 401-line adapter
  suite) personally; adapter chain verified backup-first.
- Restart list final for tonight: gateway (LoRa) + backend (Sam, Dewey,
  and now Wiz/Cemu). Greg GUI acceptance after restart: Console Wizard
  shows [READY] cemu; configure-all carries Cemu through
  backup -> apply -> readback; the Cemu deep panel's Refresh Preview now
  discovers the profile.
- Remaining Wiz session items: WIZ-4 (duckstation/redream/rpcs3/yuzu
  writers + validators), sync-signature staleness fix, identity-warning
  tone, WIZ-1 curation. Dewey queue unchanged: DEWEY-7 video snaps,
  DEWEY-8 trivia cadence, DEWEY-9 F9 liaison restoration (Greg's
  downstairs F9 answer still pending).

### Night addendum - WIZ-4 wave (2026-06-11 ~5:30-7 PM)

- WIZ-4 R0 d9270ed: real grammar fixtures for all four lanes. THE BIG
  VERDICT: all four generic cascade writers would have written grammar
  their emulators ignore (demul-class trap caught 4x pre-ship). Found
  FOSSILS of past generic writes on the live drive: stale flat p1.* keys
  in DuckStation settings.ini and a stale wizard-shaped rpcs3_preview/pad0
  block in rpcs3 config.yml - Greg's "slight regressions," materialized.
  Also: rpcs3's TRUE input target is the active-profile chain
  (active_profiles.yml -> input_configs/global/Default.yml), not
  config.yml; the domain registry had been overclaiming "Certified Wizard
  lane" on all four entries - trued up rung by rung.
- R1 4debb05: DuckStation certified - native [InputSources]/[Pad1] grammar,
  readback-validated, stale-flat-key detection
  (_is_stale_duckstation_generic_key). Advisor verified 84/84.
- R2 (redream) PARKED on a correct STOP: live redream.cfg has blank
  profile0=/input0= slots - no serialization evidence to copy; guessing
  forbidden; the allowed redream.io/help check documents nothing. UNPARK =
  Greg binds any controller in Redream once and exits (his hands;
  executors never launch emulators), then a short R2 re-run captures the
  fixture. Advisor ruled R3/R4 independent and re-issued with amendments.
- R3 54a9679: rpcs3 certified - structure-preserving patching of the
  ACTIVE profile chain, stale config.yml block detect-and-remove
  (duckstation precedent), domain hints re-targeted.
- R4 052c67f: yuzu certified - native Qt [Controls] player_0_* grammar
  with SDL value templates + companion \default flags; membership pin =
  EIGHT certified + redream honestly parked.
- Advisor verification: final superset 100/100 (wizard + four adapter
  suites) re-run personally; Codex ran grep-derived cross-suites to 806
  green per the new cross-suite coverage rule - the rule born from this
  afternoon's CHUCK-2 break, already earning its keep.
- CERTIFIED SET: retroarch, dolphin, pcsx2, ppsspp, cemu, duckstation,
  rpcs3, yuzu - EIGHT OF NINE. Redream completes on Greg's one-minute
  evidence step.
- Day tally at this entry: 27 reviewed commits across five panels + docs.
  Restart list for tonight: gateway (LoRa) + backend (Sam, Dewey, all
  wizard lanes). Acceptance plays standing: LoRa seven-step, Sam
  utterances, Galaga/SAM-1, Cemu/DuckStation/RPCS3/Yuzu [READY] checks,
  F9 answer.

### Day close - WIZ-7 finishers + STAND-DOWN HANDOFF (2026-06-11 ~7:30 PM)

- WIZ-7 CLOSED through R3, advisor approved (71/71 re-run personally;
  Codex cross-suites 446 green): R1 8f23832 signature stamps on full
  renders (the amber "Chuck sync stale" banner now appears only when
  Chuck's controls.json truly moved past the last full render/sync);
  R2 51027d8 fallback/identity messages read as expected states - the
  GUEST machine-fallback line now names the profile and the action that
  changes it, facts intact; R3 4b4bd8a bios breadcrumb names the true
  path (LaunchBox\Emulators\bios) and check - WIZ-6 CLOSED. Review note:
  the breadcrumb still says "Open Wiz" and Wiz's bios surface is thin -
  future panel item only if Greg arrows it. R4 redream gate correctly
  CLOSED (profile0=/input0= still blank).
- WIZ SESSION VERDICT: Greg's arrows are all answered. Eight of nine
  lanes certified; the staleness banner truthful; identity messages
  calm; bios breadcrumb honest. Outstanding for Wiz 100%: Greg's
  one-minute Redream binding -> re-run WIZ-7 R4 (or WIZ-4 R2 directly);
  WIZ-1 Emulators.xml curation (Greg-guided, daytime - carries the dead
  Demul entries + the dead first Cemu entry); WIZ-5 dead-code sweep
  (parked by design).
- FINAL DAY TALLY: 30 reviewed commits across five panels + docs
  (DOCS-1, SAM-6 x5, CHUCK-1 x2, CHUCK-2 x3 + follow-up pin repair,
  DEWEY-6 x5, WIZ-2 x4, WIZ-4 x4, WIZ-7 x3). Two decisions ruled (D7,
  route-intent). Domain-ownership map + launcher-card promises written
  into the constitution draft. Five correct executor STOPs, each catching
  something real. Two live-drive regression fossils neutralized
  (duckstation stale keys, rpcs3 stale block).

TOMORROW'S OPENING CHECKLIST (advisor + Greg):
1. DOCS-2 housekeeping commit FIRST (run direct): the four dirty files
   (ROLLING_LOG.md, plan doc, persona draft, dewey_image_index_summary.md
   - the last one is legitimate SWR-rebuild churn, commit it as data).
2. Greg: RESTART gateway + backend, then the acceptance round - LoRa
   seven-step play, Sam utterances ("What can you do?", "Is the score
   live?", "What's the high score on Galaga?", a garbled title, a Dewey
   handoff ask), Galaga artwork + SAM-1 hiscore flip, wizard banner
   [READY] checks, Dewey chat feel (de-stilted?), and the F9 ANSWER
   (does anything appear downstairs?).
3. Greg's standing trio: SAM-1 flip (if not in the acceptance round),
   Supabase old-key revocation check, persona-constitution ratification
   (now incl. the ownership map + Vicky row + launcher-card promises).
4. Greg's one-minute Redream binding -> WIZ-7 R4 re-run closes Wiz 9/9.
5. Advisor: DEWEY-7 diagnosis (panel gallery video rendering, resolver
   video-field feed) -> draft DEWEY-7; then DEWEY-8; DEWEY-9 shaped by
   the F9 answer. Then Dewey acceptance -> Dewey 100%.
6. Queue after Dewey: Gunner audit (owns light guns + gun-build emulators
   per D7; fixtures banked), Vicky, Blinky hardware session, engineering
   bay. RESOLVER-1 design session when Greg calls it (fuzzy architecture
   pre-ratified: trigram index + shortlist Levenshtein + phonetic
   re-rank; alias file outranks all - advisor memory).

---

## 2026-06-11 Night Session - Dewey End-to-End: Video, Subject Continuity, Voice Pacing, Trivia Cadence

**Advisor:** Claude (same-evening re-engage from the day-close handoff; Greg returned ~8 PM "to finish out tonight strong").
**Executor:** Codex only; plan mode for product orders, three run-direct artifacts (DOCS-2, BUILD-1, BUILD-2).

### Strategy rulings (both in advisor persistent memory)
- ~TEN DAYS of this advisor tier remain (to ~2026-06-21, Greg stated frankly).
  Ruling: produce ALL NINE panel plans first, then plan-by-plan punch lists;
  every order written for a WEAKER post-transition reviewer (verbatim
  verifies, explicit STOPs, pins over judgment).
- Mid-evening supersession (Greg): FINISH DEWEY END-TO-END FIRST - no mode
  switching on the mature codebase. The nine-plan pass resumes after Dewey
  closes.

### Session-start reconcile
- Clean. HEAD 4b4bd8a; deep all-branch check since 18:30 showed only the
  three logged WIZ-7 rungs; worktree dirty with exactly the four DOCS-2
  files. Zero unreported work.

### What landed (17 commits, every one advisor-reviewed)
- DOCS-2 0c47e7d (Greg ran the session-start block at 8:27 PM; the night
  batch still carried DOCS-2 with its stale four-file precondition and Codex
  executed a CORRECT STOP - sixth correct STOP in two days; advisor amended
  and resumed at DEWEY-7).
- DEWEY-7 video snaps through the chat door, R1-R4: 03d055d / bc69dfb /
  7e62937 / ccad9a3. Advisor census: 10,821 snaps, 100% .mp4, 114 GB, 58
  platform folders (all systems, incl. the whole Gun Games family).
  Diagnosis upgrade: gateway serving (/api/launchbox/video, Range-capable),
  gateway video manifest, and panel <video> rendering ALREADY existed - only
  the chat door was fenced (the deliberate DEWEY-6 placeholder). Now: index
  grows a video tree (SWR watches Videos root), chat resolves (title,
  "video") with ok/miss/unavailable, gallery_media rides beside
  gallery_images (exclude_none), backend URLs pinned BYTE-IDENTICAL to
  gateway buildVideoUrl (so the two doors' cards dedupe), prompt speaks
  motion truthfully (dead fence line pinned ABSENT).
- DEWEY-10 subject continuity + junk-title firewall + provenance, R1-R4:
  74c9de7 / 2f55a4e / 3a8d82a / ca22fa3 - from Greg's LIVE 8:31 PM
  transcript: "packmate cabinet" attached nothing; "gameplay of that" sent
  the gateway's no-match branch to the web on a PRONOUN and shipped a
  Wikimedia screenshot of Eckersdorf, Bavaria as found:true/'web' with
  contradictory provenance and a junk chip. Fixes: the panel now tracks and
  SENDS the active subject (the classifier's ~:405 fallback finally gets
  fed; backend derives from history as fallback); TITLELESS_PRONOUN firewall
  + the fabricator inferRequestedTitleFromMessage DELETED outright; the
  DEWEY-5 matched-game web contract enforced at the no-match branch; one
  provenance story per card; "packmate" -> Pac-Man taught to the alias
  ledger (exactly one line) + honest ask-back ("Which game should I pull
  from the archive?").
- DEWEY-11 pipelined TTS, R1-R3: 2b6eb95 / 881b4be / 626e4fd (Greg live
  report: voice lagged far behind the streamed text). Was: speak only at
  stream end + full ElevenLabs MP3 buffered. Now: createSpeechStream
  pipelined queue (depth 1) beside the untouched one-shot speak(); Dewey
  speaks from the FIRST completed sentence; one cancel token; speaking-light
  ON-once/OFF-once; mid-queue provider failure continues in browser voice;
  6-sentence/700-char cap budgeted across the queue; queue diagnostics +
  first-audio latency in __AA_TTS_DIAGNOSTICS__.
- DEWEY-8 trivia cadence, R1-R3: 4e9ed8a / 61b0b7f / 3dd0dad. Root cause
  found: start_trivia_scheduler() deliberately COMMENTED OUT at startup -
  recorded reason "PAUSED: ... disabled until first customer"; Greg's
  cadence ask overrides knowingly (cost ~ one generation/day). Non-fatal
  start in BOTH startup paths, env-disable respected, freshness line in
  TriviaExperience (honest never-run/disabled), NEW
  backend/services/dewey/collection_trivia.py consolidates both collection
  routes (-225 duplicated lines) with convergence + 30-day-expiry pins.
- BUILD-1 8ccf34f + BUILD-2 d907fc3: dist rebuilt and committed. SETTLED:
  the gateway serves the SPA from TRACKED frontend/dist (server.js
  ~:288-337) - frontend work is invisible until a BUILD lands. Advisor
  grep-verified the new bundle (DeweyPanel-927a7b4c.js) carries
  gallery_media AND the trivia-freshness strings.

### Advisor verification ledger (independent, personal re-runs)
- Backend: 37 (media intent + index builder), 116 dewey sweep, 22
  trivia/collection. Gateway: 109/109 incl. the LoRa compat fence.
  Frontend: 19 (media utils) + 32 (speech stream + chunker + utils) + 6
  (trivia freshness).
- Diffs read line-by-line: the deweyResolve firewall (incl. the fabricator
  deletion), prompts/dewey.prompt, the inverted historian pin, the one-line
  alias diff, app.py scheduler wiring, deweySpeechChunker.js (all 223
  lines), the DeweyPanel wiring. Drive census run personally.

### Conduct notes (recorded in tracker rows)
- test_dewey_historian_prompt.py edit: authorized class, UNENUMERATED in
  the report - third occurrence of this class; keep requiring enumeration.
- collection_trivia.py shipped with NO module docstring or DEWEY-8 citation
  - clean code, but the convergence WHY is invisible to the six-months
  reader. Docstring-only rider QUEUED FOR THE DEWEY-9 BATCH.

### Field findings
- THE TWO-DOOR SPLIT, observed live: pre-restart, the gateway fast path
  resolved and played the CORRECT snap (Pac Man-01.mp4, exact-stem manifest
  hit) in the top carousel while the chat text disclaimed video. The model
  only ever knows what the BACKEND door resolved. DEWEY-7's byte-identical
  URLs make the doors dedupe when they agree; divergence remains DEWEY-1's
  job (single media authority - field evidence recorded on its row).
- Greg's "just google it?" question: answered and accepted - local lookup
  is an in-memory map (the felt lag is LLM + TTS, not file search); web
  fetch would be slower and junk-prone (Eckersdorf is the proof); EmuMovies
  FILLS the local library instead -> DEWEY-12 stub.
- Greg's six-point anxiety map -> tracker rows: Dewey-first ruling;
  BENCH-1 (office-bench proof day - encoder board, LED board, arcade
  stick, controller are IN THE OFFICE; cabinet-only residue stays a NAMED
  short list); VICKY-1 (secretary spec: physical presence + announcing
  profiles to the other nine - constitution material); DOC-1 (refinement
  pass); PIXEL-1 (the deferred TENTH persona: v1 buys Pixelcade,
  assessment-only row); SAM worry covered by BENCH-1's capture station.

### State at stand-down (~midnight)
- HEAD d907fc3 on chore/golden-prep-2026-06. Day tally: 47 reviewed
  commits. Dirty: ROLLING_LOG.md (this entry) + the plan doc -> DOCS-3
  (Greg running it via Codex at close).
- NOTHING FROM TONIGHT IS USER-VERIFIED YET. Restarts not performed;
  acceptance pending; F9 STILL UNANSWERED (the only input DEWEY-9 needs).

TOMORROW'S OPENING CHECKLIST (advisor + Greg):
1. Reconcile: expect DOCS-3 at HEAD (rolling log + plan doc; verify the
   report); then plan-doc trackers, then git log -15.
2. Greg: RESTART gateway + backend, hard-reload the panel (Ctrl+F5), then
   THE DEWEY ACCEPTANCE SCRIPT: "what does a packmate cabinet look like?"
   -> cabinet art attaches + the voice starts on the FIRST sentence;
   "can you show me gameplay of that?" -> the Pac-Man snap PLAYS and Dewey
   references the motion; fresh session, cold "show me gameplay of that"
   -> honest ask-back, no card, no chips; a known snapless title -> honest
   miss naming the game; Trivia tab -> the freshness line tells the truth.
   AND THE F9 PRESS (ten seconds: does anything appear?).
3. Advisor: draft DEWEY-9 from the F9 answer - liaison restoration + chip
   hardening + riders (collection_trivia docstring; filler overwrites
   dewey_chat.py ~:2378-2382; Sam chip + registry flag; file-drop /handoff
   endpoint hardening - path traversal risk; headline prompt-injection
   sanitization; Dewey voice-ID pin) -> batch -> BUILD-3 if frontend
   touched -> Dewey FINAL acceptance -> DEWEY DONE FOR THIS PASS.
4. Then resume the nine-plan pass per the panel-rulings memory: Gunner
   audit next unless Greg re-prioritizes toward Vicky/Doc; BENCH-1 when
   Greg schedules the bench day.
5. Standing trio unchanged: SAM-1 hiscore flip (rides bench/acceptance),
   Supabase old-key revocation check, persona-constitution ratification
   (now incl. the Vicky secretary row + ownership map + launcher promises).
6. Wiz 9/9 still waits only on Greg's one-minute Redream binding; the LoRa
   seven-step play and Sam utterances go live with the same restarts.

---
## 2026-06-12 Morning Session - Acceptance Passed, F9 Diagnosis Revision, DEWEY-9/LORA-9 Batch

**Advisor:** Claude. **Executor:** Codex (morning batch authorized below).

### Session-start reconcile
- Clean. DOCS-3 ae94b40 at HEAD atop d907fc3 exactly as the night checklist
  predicted; commit verified docs-only (2 files, +763/-4); worktree clean;
  zero unreported work. All 47 night-3 commits accounted for.

### Acceptance (Greg, ~8:55 AM, blanket yes + two screenshots)
- ALL FIVE Dewey checks PASSED: packmate art + first-sentence voice;
  gameplay-of-that plays and is referenced; cold-pronoun ask-back; snapless
  honest miss; trivia freshness line. F9 PASSED: overlay appears and
  "works well" (identity FERGDADDY, historian session, voice ACTIVE in the
  screenshot). The night-3 wave (DEWEY-7/8/10/11 + BUILD-1/2) is now
  USER-VERIFIED.

### Field findings (advisor code-read, both lag reports diagnosed)
- THE F9 DOOR IS ALIVE - the DEWEY-9 "restoration" premise was wrong: an
  Electron HUD sidecar (frontend/electron/main.cjs) loads the SPA in
  overlay mode, registers global F9, AND consumes /ws/hotkey with
  cross-source echo dedup. HotkeyOverlay.jsx is its dead predecessor (zero
  imports). DEWEY-9 re-scoped to polish/seed/harden; tracker row revised.
- F9 reveal lag causes found in main.cjs: Electron backgroundThrottling
  (default ON) throttles the hidden renderer; the expanded-toggle path
  reloads the full SPA; first reveal races hydration. Greg asked for a
  countdown/expectation frame -> DEWEY-9 R1 boot frame.
- "Extreme lag" launching Big Box from LoRa: our route returns in
  milliseconds (detached Popen, launchbox.py:927); the wait is BigBox cold
  boot (~9.3k games). The real defect: the launch announcement went ONLY
  into the CLOSED chat drawer - launchPegasus skips the panel's existing
  showToast machinery that game launches already use. -> LORA-9.
- BOOT-1 design row added (Greg): power-button boots AA + BigBox; cold vs
  warm expectations must "make sense consistently." Reality: start-aa.bat
  boots services headless, opens a BROWSER TAB as the UI surface (:163),
  the Electron HUD launches separately, BigBox is absent from the script.
  Headline design question: could the Electron sidecar BE the appliance
  surface (kiosk shell)? Discussion AFTER Dewey closes (Dewey-first).

### Authorized batch (order texts in the plan doc)
- DEWEY-9 R1-R4 (plan mode) -> LORA-9 (plan mode) -> BUILD-3 (run direct).
  Sequential; STOP-on-mismatch halts the batch; stopping on a rung is
  SUCCESS. DOCS-4 rides at day close.
- After the batch + Greg's final F9/toast acceptance: DEWEY IS DONE FOR
  THIS PASS -> resume the nine-plan march (Gunner next unless Greg
  re-prioritizes; BENCH-1 when Greg schedules the bench day).

### Batch review (~10:30 AM) - DEWEY-9 APPROVED; LORA-9 correct STOP at the commit gate
- DEWEY-9 landed as four commits: R1 4f5e820, R2 675a948, R3 59ab71a,
  R4 009916f. Advisor verified independently: backend dewey 129 +
  launchbox 96, frontend 15/15 (3 suites incl. both new test files),
  gateway 15/15 (2 suites) re-run personally; node --check main.cjs OK;
  R1/R2/R3-security/R4 diffs read line-by-line. Highlights approved:
  handoff door now scope-guarded with registry-derived target validation
  (traversal dead; small documented alias map for live panel route IDs);
  headlines arrive JSON-quoted as labeled data; seeding helper refuses to
  seed without in_game + title and reuses the DEWEY-10 setter; expanded
  reloads moved to hide time; HotkeyOverlay retired (-420 lines).
  test_dewey_front_door.py edit = the pre-authorized registry-pin class
  (Sam rows flip to renderable) - within authorization.
- LORA-9: Codex executed a CORRECT STOP (the seventh in three days) - the
  order's verbatim esbuild verify fails on PRE-EXISTING launchbox.css
  .woff2 font URLs (no loader configured). ADVISOR VERIFY-COMMAND FLAW,
  not a code defect. Codex proved the code path green with
  --loader:.woff2=file; advisor re-ran the loader-variant command (exit 0)
  and the suites personally, read the full worktree diff (guard fail-open
  with WHY, basenames restricted to the route's own candidates, additive
  response/toast params, every failure path toasts). CONTENT APPROVED.
  Verify line amended in place (SS LORA-9); commit authorized.
- BUILD-3 order amended PRE-ISSUE: its "only dist dirty" precondition
  would have false-STOPped on the advisor's own dirty docs (the DOCS-2
  lesson, fixed at the source this time) - known-dirty carry list named
  explicitly (two advisor docs + dewey_image_index_summary.md churn).
- Lesson recorded for the order template: verbatim verify commands must be
  RUN BY THE ADVISOR against the real tree BEFORE issue when they involve
  bundlers/toolchains (the esbuild pattern was copied from a panel whose
  CSS carries no font URLs).

### Batch landed (~10:31 AM) - morning batch COMPLETE, awaiting Greg's final acceptance
- LORA-9 4fd3783: exactly the five authorized files (+228/-3), no
  off-list test edits, amended verifies green (Codex + advisor re-runs).
  Codex flagged one pre-existing throttle-test timeout that passed on
  rerun + full file - known flake class, recorded, no action.
- BUILD-3 af16ab0: PURE dist (advisor verified all 27 files under
  frontend/dist); both feature markers grep-confirmed independently
  (DeweyPanel-a14820be.js = boot frame; LaunchBoxPanel-ee3935a5.js =
  Big Box toast). Worktree after = exactly the three known-dirty carry
  files; the amended precondition worked (no false STOP).
- Day tally so far: 6 reviewed commits (DEWEY-9 x4, LORA-9, BUILD-3).

### Acceptance field test (~10:47 AM) - F9-knows-the-game: honest miss, upstream gap diagnosed
- Greg's test: NES game (HAL America 1988) launched FROM INSIDE BigBox;
  F9 revealed the overlay cleanly OVER the running emulator (pass); asked
  "What game am I playing?" -> Dewey deflected honestly ("can't see the
  screen from in here").
- ROOT CAUSE CHAIN (advisor diagnosis, evidence in hand):
  1. The LIVE runtime state (drive-level .aa\state\runtime_state.json,
     stamped 10:42 AM by the LORA-9 LB press) said mode="browse" - the
     BigBox-direct NES launch NEVER reached the backend. The R2 seeding
     helper CORRECTLY refused to seed (no in_game). The honest deflection
     is the pinned no-fake-subjects behavior WORKING.
  2. The plugin lane EXISTS: plugin/src/Plugin.cs posts /api/game/start
     (:149) and /api/game/stop (:187) on LaunchBox lifecycle events, and
     backend game_lifecycle.py receives them (feeds Blinky lighting +
     score tracking) - BUT the handler NEVER stamps update_runtime_state.
     That is the precise gap: game truth arrives at the backend and stops
     one line short of the state file.
  3. Whether Greg's INSTALLED plugin DLL is current/firing is unproven -
     backend went down (his restart) before /api/game/lifecycle-proof/
     status could be read. ONE-LAUNCH PROOF: launch any game from inside
     BigBox, then GET /api/game/lifecycle-proof/status -> start_count
     increments = plugin confirmed live.
  4. TRAP FOUND AND DODGED: a SECOND, ORPHANED runtime_state.json exists
     at the REPO-LOCAL .aa (stale since April 4, mode="in_game",
     "Magical Beat"). If the reader had resolved paths differently, F9
     would have confidently claimed a two-month-old game. Also: the
     writer service's None-fallback path is a THIRD scheme
     (get_drive_root()/"Arcade Assistant") - path-scheme debt; note
     folded into WO-30 (unify identity root).
  5. Two riders needed even after the stamp lands: (a) FRESHNESS GATE in
     the seeding helper (scorekeeper already has the convention; my R2
     order omitted it - advisor miss, recorded); (b) Dewey CHAT grounding
     - the seeded subject feeds media resolution, but "what am I playing"
     is a prompt-context question; inject fresh in_game truth with honest
     provenance, keep the deflection for absent/stale.
- PROPOSED: RUNTIME-1 (one order, Dewey-acceptance tail, still in-lane):
  stamp on start, clear on stop (also fixes the never-resets-on-exit
  hole), freshness-gate the seeder, ground Dewey's chat answer. Awaiting
  Greg's go + the one-launch plugin proof.

### INCIDENT (~11:02-11:14 AM) - 12-minute silent backend startup grind; LoRa library dark
- Greg's restart at 11:02 produced a backend that burned ~750 CPU-seconds
  / 1.4GB / 96 threads BEFORE serving its first request (~12 minutes).
  Every LoRa library call timed out during the window -> "LoRa is having
  a hard time loading her library." At ~11:09 the grind finished;
  /health 200 in 6.5s; advisor verified the panel's own endpoints:
  platforms 200, games total 9,845. RESOLUTION: wait + refresh; no code
  or process was killed; no defect in today's commits implicated.
- Likely (unproven) trigger: full Dewey media-index rebuild (the
  10,821-video tree + image trees on W:) - possibly invalidated by the
  morning's advisor/Codex test runs (the dewey_image_index_summary.md
  worktree churn is the fingerprint). The exact startup line lives in
  Greg's backend console window scrollback if wanted.
- FALSE ALARMS CLEARED EN ROUTE (recorded so the next reader does not
  re-chase them): (a) the "system python" uvicorn child is NORMAL
  Windows venv behavior - .venv\Scripts\python.exe is a launcher shim
  whose child runs the BASE interpreter with venv packages; (b) no
  launcher misuse (the canonical chain ran); (c) nothing in the repo
  spawns rogue backends.
- BOOT-1 FIELD EVIDENCE: a power-button cabinet cannot present a
  12-minute silent backend grind. The BOOT-1 design session gains two
  agenda items: (1) startup-work deferral - index rebuilds must run as
  BACKGROUND SWR after the API starts serving, never before; (2) boot
  progress surfaced to the panels ("archive indexing, library arrives
  in a few minutes") instead of dead timeouts.

### Midday (~11:15-11:30 AM) - RUNTIME-1 proof PASSED unprompted; Greg's pause-over-vision ruling; PAUSE-1 diagnosed
- THE PLUGIN PROOF LANDED WITHOUT BEING ASKED FOR: Greg's Dolphin run
  fired both lifecycle events - start_count=2, last_start "F-Zero GX" /
  Nintendo GameCube / game_id at 15:14:27Z, clean exit 15:15:35Z - while
  runtime state sat at "browse". The installed plugin DLL is LIVE on
  BigBox-direct launches. RUNTIME-1's precondition is satisfied; the gap
  is exactly one missing stamp (+ freshness gate + chat grounding).
- Greg asked Dewey "what game am I playing" twice more (Cemu Mario Kart,
  32X Acclaim title): two DIFFERENT honest, in-persona deflections
  ("my optics aren't wired up to the main screen") - persona honesty
  working as designed; recorded as the permanent fallback voice.
- RULING (Greg): literal screen-vision = LET GO for this pass (non-goal,
  recorded on the RUNTIME-1 row). RULING (Greg): PAUSE capability
  OUTRANKS vision - game audio garbles mic capture when talking to
  Dewey (the STT case).
- PAUSE-1 DIAGNOSED from live configs: RetroArch's "pause" on F9 is a
  HAPPY ACCIDENT (input_audio_mute="f9" :185 + pause_nonactive="true"
  :3045 in RetroArch-Controller\retroarch.cfg); Dolphin HAS the flag,
  OFF (dolphin-emu Dolphin.ini:22 PauseOnFocusLost = False). Lane:
  audit all certified emulators' native focus-loss-pause settings (Wiz
  machinery owns the writes) + overlay focus-on-reveal rung (main.cjs
  no-focus choice inverts: taking focus IS the pause trigger) + named
  gaps + a ruling on the accidental RetroArch F9-mute collision. Row
  PAUSE-1 in the tracker. Sequencing: RUNTIME-1 first (closes Dewey),
  then Greg rules PAUSE-1 vs Gunner.
- Backend recovered fast on the post-incident restart (serving 11:18,
  library 9,845) - warm index after the 11:02 cold rebuild; further
  confirms the BOOT-1 cold/warm dynamic.

### ~11:40 AM - THE DEWEY LIVE-PLAY STACK ratified (Greg: "let's do it right... a game changer, for real")
- Greg reversed the vision let-go within the hour after learning the
  pipeline already exists (vision_score_service.py = mss capture ->
  Gemini Vision, live today for Sam's scores) and RAISED: Dewey as a
  COACH in certain games. Ruling set: vision planned properly; PAUSE
  capability GO for the whole library; coaching discussed/planned;
  everything coherent, not piecemeal.
- Advisor wrote the four-rung design plan into the plan doc (§ THE
  DEWEY LIVE-PLAY STACK): Rung 1 AWARE (RUNTIME-1, order-ready) ->
  Rung 2 QUIET (PAUSE-1, GO, Wiz machinery + overlay focus rung) ->
  Rung 3 EYES (DEWEY-13, reuse Sam's pipe, on-ask-only, crop the HUD
  from the shot) -> Rung 4 COACH (COACH-1, v1 = PAUSED-FRAME coaching
  over the frozen frame; curated coach-certified starter set per the
  Wiz idiom; teachable coach-notes ledger; live commentary explicitly
  v2+). Each rung independently shippable; each improves the next
  (paused frame = stable screenshot + clean mic).
- Five-point DISCUSSION AGENDA for Greg in the plan section (trigger
  etiquette, F9-mute collision, starter-set curation, capture scope,
  sequencing confirmation). The stack jumps the Gunner plan pass per
  Greg's priority; the nine-plan march resumes after.
- BENCH-1 note: the entire stack is office-desk provable.

### ~12:00 PM - Midday batch authorized: RUNTIME-1 + PAUSE-1-AUDIT
- Greg asked for ALL FOUR rungs in one Codex run. Advisor counter-ruled
  (recorded with reasons): the pause WAVE cannot be written blind (the
  WIZ-4 fixture-first grammar lesson - all four of its generic writers
  mismatched when written without evidence); COACH carries open Greg
  rulings (etiquette, starter set) and rule 8 requires rulings codified
  before orders; today produced three mid-run diagnosis revisions -
  short reconnaissance loops win in this codebase. Greg gets one meaty
  paste regardless: BATCH = RUNTIME-1 (full, R1-R4 incl. its own dist
  rebuild rung) -> PAUSE-1-AUDIT (READ-ONLY evidence sweep across both
  emulator roots + Emulators.xml mapping + overlay-focus notes + Wiz
  adapter-coverage map; deliverable docs/audits/pause-1-audit-2026-06-12/
  EVIDENCE.md + proposed flip list; zero writes outside the folder).
  Both PLAN MODE. Order texts SS RUNTIME-1 / SS PAUSE-1-AUDIT in the
  plan doc beside the LIVE-PLAY STACK design.
- Next after this batch: advisor reviews audit evidence -> drafts the
  PAUSE write-wave order; EYES (DEWEY-13) order drafts after the wave;
  COACH-1 after Greg's five-point agenda answers. Greg's remaining
  morning acceptance verdicts (F9 feel, toast, already-open, Sam chip)
  still ride whenever natural.

### ~1:30 PM - Midday batch LANDED and advisor-verified (5 commits; day tally 11)
- RUNTIME-1 R1-R4 (54a5ee8/af73fa5/ffcf47b/252728b) + PAUSE-1-AUDIT
  (1d49ea2). Advisor re-ran all suites personally - every count matched
  Codex's report (lifecycle 28, dewey 132, scorekeeper 99, helper 7,
  frontend 15/15); R1/R2/R3 diffs read line-by-line; dist marker
  grep-confirmed; adjustment fully honored incl. the started_at drop
  (Codex's contradiction note = rule discipline working) and a BONUS
  beyond the letter: R2 removed the legacy platform-field fallback.
- AUDIT findings -> wave inputs (full detail in the PAUSE-1 row): five
  strong native flips through existing Wiz lanes; the THREE-DOLPHINS
  finding (mapped "Dolphin" entry = dead exe; live 2412 lane LACKS the
  key - fixture-gated add); eight named no-native-key gaps; SECOND F9
  collision (Supermodel music volume); the WIZ SANCTION QUESTION (pause
  keys are UI-class - whitelist must be extended explicitly); six dead
  LaunchBox entries -> WIZ-1.
- AWAITING GREG: (1) RUNTIME-1 live acceptance - backend restart +
  overlay relaunch -> BigBox-direct launch -> F9 -> "what game am I
  playing?" -> Dewey NAMES IT (the magic-moment test; F-Zero GX is the
  proven candidate); (2) the Dolphin-2412 fixture ruling (one-minute GUI
  toggle, Redream precedent, vs writer section-add from sibling
  grammar); (3) default-confirm: keep RetroArch F9-mute for v1;
  Supermodel F9 collision = named gap. Wave order drafts on his word.

### ~2:00-2:45 PM - ACCEPTANCE FAILED THREE TIMES -> ROOT CAUSE FOUND AND LIVE-REPRODUCED: the plugin's start post has 422'd FOREVER
- Greg's typed retests (no STT variable) still deflected. Diagnosis chain,
  each step evidence-backed:
  1. Code path cleared: panel chat -> /api/local/dewey/chat ->
     dewey_chat:2488 -> the R3-patched assembly (:2562-2568). One
     injection site, correct flow. Other assemblies = media normalizer
     (:1858), search (:2175), news (:2438) - not the ask path.
  2. dewey.prompt carries NO "can't see the screen" limitation - the
     deflections were the model's honest inference from an EMPTY block.
  3. THE SMOKING GUN (live, ~2:34 PM): proof counters showed start_count=1
     "F-Zero GX" received 18:32:22Z while the STATE FILE sat at browse,
     last written 18:31:26Z - the event ARRIVED but the stamp NEVER RAN.
  4. Plugin.cs read: TWO posts per event (proof + legacy); legacy START
     payload sends the game as `title` (Plugin.cs:143) but GameStartRequest
     REQUIRES `game_name` -> FastAPI 422 BEFORE the handler body. The stop
     post has no payload model -> always succeeds -> exits clear.
  5. LIVE REPRODUCTION: advisor replayed the EXACT raw payload from the
     proof capture against /api/game/start -> HTTP 422. Case closed.
- BLAST RADIUS: /api/game/start predates today - EVERY plugin-reported
  start has 422'd since the plugin shipped: LED bridging, score-tracking
  bridge, marquee push, and (today) the runtime stamp never ran from the
  plugin path. Blinky/Sam live behavior evidently rides other paths
  (LEDBlinky native, MAME watchers) - which is why nobody noticed.
- ADVISOR CORRECTION (recorded): the earlier "stamp machinery field-proven
  BOTH directions" claim was WRONG - only the STOP side was ever proven
  live; the in_game stamp was inferred from a final browse state. Lesson:
  a final state proves the last write, not the sequence; claims of
  A-then-B need A observed.
- ALSO RECORDED: the AA plugin is installed TWICE (LaunchBox\Plugins\ and
  LaunchBox\Core\Plugins\, DLLs dated 4/27) - drift risk, queued as a
  note; payload shape of the installed DLL matches current source (the
  proof raw_payload proves it).
- FIX = RUNTIME-1b (SS order below): backend accepts the plugin's real
  dialect (title alias for game_name, at-least-one validator) + THE PIN
  TEST that was always missing (post the verbatim plugin payload -> 200 +
  stamped) + the truth-block usage-guidance rider. No DLL rebuild needed.

### ~3:05 PM - RUNTIME-1b LANDED and advisor-verified (day tally 13 reviewed commits)
- R1 720d837 + R2 2a79b67, plan-mode with a 3-point advisor adjustment
  (v2-validator condition, response-field assert, empty-game_name
  negative) - ALL honored; report documented the style decision
  (pydantic 2.12.3 runtime, sibling-model v2 precedent). Advisor re-ran
  lifecycle 31 / dewey 132 / touched-files 28 personally, all matching;
  both diffs read line-by-line (validator: copy-don't-mutate,
  whitespace-aware, non-dict passthrough; guidance line inside the
  block). Zero off-list edits.
- NEXT: Greg restarts the backend -> FOURTH-TIME ACCEPTANCE: BigBox ->
  F-Zero GX -> F9 -> typed "what game am I playing?" -> expect the name.
  Then exit-and-ask -> expect honest not-knowing. PASS closes Rung 1
  LIVE and re-opens the PAUSE-1-WAVE drafting (still awaiting Greg:
  Dolphin-2412 fixture ruling + keep-F9-mute + Supermodel named-gap
  defaults).

### ~3:33 PM - THE START DOOR OPENED LIVE (Greg's console proof) + THIRD F9 COLLISION FOUND
- Greg's backend console at 15:32:42: "[GameStart] F-Zero GX |
  platform=Nintendo GameCube" + "[LEDBlinky] Calling ... Success:
  animation=1" - THE FIRST EVER plugin-path execution of game_start
  (the 422 era is over); the runtime stamp fired in the same handler.
  RUNTIME-1b live-proven in the field.
- NEW FINDING (Greg live): Dolphin's DEFAULT screenshot hotkey is F9 -
  every Dewey summon during a Dolphin game snaps a screenshot (PNG
  accrual + OSD flash). Third F9 collision (RetroArch audio_mute=f9,
  Supermodel music-volume-down, Dolphin TakeScreenshot). PAUSE-1-WAVE's
  Dolphin lane gains a second fixture-gated write: unbind/move
  TakeScreenshot in the Dolphin hotkey config. The wave's per-emulator
  F9-keymap sweep is now demonstrably mandatory.
- Dewey's ANSWER verdict still unreported (the screenshot fight
  interrupted the ask) - awaiting Greg's typed-question result.

### ~3:40 PM - F9 "not coming up": THE SIDECAR IS DEAD + the launcher lives OUTSIDE the repo
- Greg: Dewey stopped appearing on F9 entirely. Advisor verified: NO
  Electron overlay process running (killed in one of today's
  close-everything rounds, never relaunched). The backend's [Hotkey]
  lines prove the keyboard listener is fine - F9 simply has no consumer.
  Side nuance: with the sidecar dead, nothing consumes F9 system-wide,
  which is exactly when Dolphin's native F9-screenshot fires freely.
- GOLDEN-DRIVE FINDING: electron is NOT in the repo's node_modules, NOT
  in package.json, and NO tracked script launches main.cjs - the F9
  front door's launcher lives entirely outside the tree (Greg's
  shortcut/global install). A clone would not have a working overlay.
  -> BOOT-1 agenda item (h): the sidecar needs a TRACKED, vendored
  launcher (electron as a dependency + a launch script + eventually
  start-aa integration).
- PRIOR ART FOUND: scripts/start_pause_overlay.bat + aa_pause_overlay.ahk
  - a LEGACY AutoHotkey F1 pause-menu service from the A:-drive era.
  PAUSE-1-WAVE audit should glance at the .ahk for prior art (it may
  send pause keys per emulator); confirm it is not running anywhere.
- AWAITING GREG: how he launches the overlay (so it becomes a tracked
  script), the relaunch, then the typed-question verdict.

### ~4:00 PM - SUMMON-1: Greg's better question -> the keyspace audit
- Greg reframed the key choice exactly right: enumerate EVERY emulator's
  occupied shortcuts, then choose from the free space. Advisor delivered
  the interim map (live-audited rows + stock-default rows flagged
  honestly): the F-row is a minefield - F9 alone collides in >=5 lanes
  (RetroArch mute, Dolphin screenshot, Supermodel volume, MAME frameskip
  [stock-verify], PCSX2 renderer toggle [stock-verify]); bare letters
  are game inputs. The reliably free space = MODIFIER COMBOS; nothing in
  the fleet binds Ctrl+F9 or Ctrl+Alt+D. Single-key candidate for
  encoder simplicity: Scroll Lock.
- SS SUMMON-1-AUDIT written (read-only, PAUSE-1-AUDIT pattern): clears
  the three candidates per lane in the LIVE configs, completes the full
  F-row + pause/menu/quit inventory Greg asked for (replacing advisor
  stock-default assumptions), checks OUR OWN actors too (backend hotkey
  listener, sidecar accelerators, legacy AHK F1), notes encoder
  macro-capability evidence.
- SEQUENCING UPDATE: SUMMON-1-AUDIT -> Greg's key ruling -> THEN the
  PAUSE-1-WAVE order is drafted (the wave SHRINKS if the summon leaves
  F9: Dolphin screenshot unbind becomes optional hygiene, the RetroArch
  mute collision goes moot - only the pause flips + focus rung remain
  core). Rung-1 acceptance (typed question) still pending the sidecar
  relaunch.
- ~4:10 PM RULING REFINEMENT (Greg): combos rejected (one-hand rule;
  cabinets ship with full keyboards); proposed bare "D for Dewey".
  Advisor counter: a GLOBAL summon key is CONSUMED system-wide - bare
  letters break all typing incl. Dewey's own chat box (his own typed
  tests would have fired it). Reconciliation accepted into the audit:
  D-for-Dewey = the PHYSICAL BUTTON LABEL; the keycode = a never-typed
  key. Candidates re-ranked: Scroll Lock (primary), Insert (backup),
  Ctrl+F9 (fallback). SS SUMMON-1-AUDIT candidate list amended in place.

### ~4:20-4:50 PM - THE SUMMON RULING: BACKSLASH. SUMMON-2 written
- The candidate gauntlet, each rejected on the ratified filter with
  Greg concurring: Alt+Space (MAME/encoder map: LAlt+Space = P1 B2+B3 -
  two-button gameplay presses summon Dewey mid-combo; also the Windows
  system-menu chord), Shift+Z (LShift+Z = P1 B4+B5, same trap; eats
  capital Z), Spacebar/Alt alone (game inputs + typing). KEY EVIDENCE
  RATIFIED ALONG THE WAY: the MAME/encoder default player map is
  OCCUPIED TERRITORY (Ctrl/Alt/Space/Shift/Z/X/arrows/1/2/5/6); the
  K400 Plus (ships with every cabinet) constrains candidates to its
  dedicated keys; VOICE-FIRST re-weighting (Greg: customers summon and
  TALK) made typed-character costs operator-side only.
- RULED (Greg, ~4:45 PM): THE SUMMON KEY IS BACKSLASH (\). "A definite
  decision... does not interfere with any other emulators... seldom
  used." Known accepted cost: dev-box path typing summons Dewey
  (Greg's knowing call). WINDFALL: F9 returns to the emulators - the
  RetroArch-mute/Dolphin-screenshot unbinds DROP OUT of the pause wave
  (wave = pause flips + focus rung + arm integration only).
- DESIGN ADDITION ratified: THE SUMMON ARMS THE MIC - press -> quiet
  (wave) -> overlay appears LISTENING -> speak. Rides SUMMON-2 R4.
- SS SUMMON-2 written (R0 clearing sweep with STOP-on-any-binding ->
  R1 sidecar -> R2 backend listener -> R3 advertised-string sweep ->
  R4 arm-on-summon -> R5 dist); SUMMON-1-AUDIT superseded/folded into
  R0. Acceptance joins Rung-1's: press \ mid-game -> Dewey appears
  listening -> SPEAK the question -> he names the game.

### ~5:15 PM - SUMMON-2 R0 CORRECT STOP (the ninth): Hypseus owns backslash
- Codex's grammar-aware sweep (real key bindings vs path separators -
  its own good catch) found ONE owner fleet-wide: Hypseus
  hypinput.ini:23 KEY_CONSOLE = SDLK_BACKSLASH. Poetic: the Dragon's
  Lair engine - the very game Dewey lectured about at 1:52 - is the
  lone squatter on his summon key. Codex also correctly flagged
  advisor doc-drift (SS SUMMON-2 still said Shift+\ quit after the
  chat adjustment ruled Ctrl+\) - rule-8 class, advisor's miss.
- DISPOSITION: KEY_CONSOLE is a SERVICE/DEBUG toggle, not gameplay;
  hypinput.ini is remappable. The backslash ruling STANDS; new R0.5
  evicts the squatter (backup -> rebind to documented-none or SDLK_END
  -> readback; drive-level write under Greg's resume authorization;
  bezel-incident precedent). SS SUMMON-2 amended in place: R0
  disposition + R0.5 + the FOUR chat-adjustment items codified (Ctrl+\
  quit [Shift+\ IS the pipe - operator PowerShell foot-gun],
  isRegistered self-check + degradation logging, aa:overlay-hidden +
  disarm-on-hide, gateway-bridge pre-auth) + R0 commit message updated.
- Awaiting Greg's resume go (authorizes the one-line drive-level
  Hypseus rebind).

### ~5:50 PM - SUMMON-2 LANDED (reports dropped at the courier hop; advisor reconciled from diffs) + INCIDENT-2 direct fix. DAY TALLY: 21 REVIEWED COMMITS
- Greg resumed Codex; the WHOLE batch ran: R0 657d92c (evidence) +
  R0.5 (drive-level Hypseus eviction - ADVISOR-VERIFIED LIVE:
  KEY_CONSOLE = SDLK_END, columns intact) + R1 529ca23 + R2 b6ba132 +
  R3 055a0f8 + R5 c1458d0. No reports were relayed - the advisor ran
  the full reconcile-from-diffs pattern: every diff read, hotkey 10 +
  frontend 22/22 (4 suites incl. the new voiceArm + filter-freshness
  files) re-run personally, both dist commits verified pure (24 files
  each).
- Review highlights: R1 named accelerator constants + isRegistered
  verdict logging + aa:overlay-hidden dispatch; R2 preserved the
  HOTKEY_OVERLAY env knob (history note: its docstring said "A key"
  while the default was F9 - drift predates us) and revealed BONUS
  INTEL: hotkey.py carries a best-effort SIDECAR BOOTSTRAP
  (AA_HOTKEY_BOOT_DEWEY_OVERLAY, default true) - likely Greg's mystery
  launcher; BOOT-1 reads its mechanics next. R3's living-doc edits
  (constitution draft + Dewey plan) judged in-scope post-hoc; true
  records untouched. R4's pure predicates cover all eligibility +
  disarm states.
- INCIDENT-2 (Greg-assigned direct fix, self-reported - the courier
  discipline working): LoRa platform-filter stale results, a303c83 +
  dist 81710dd. Real bug, honest fix (stale results now blank + show
  the loading state instead of lying), Codex added a test unprompted.
  Advisor approved post-hoc; no collision with LORA-9.
- THE GRAND ACCEPTANCE is now one gesture away: backend restart +
  sidecar relaunch -> launch a game from BigBox -> press \ -> the
  overlay appears LISTENING (boot frame -> mic armed) -> SPEAK "what
  game am I playing?" -> Dewey names it. That single breath proves
  RUNTIME-1/1b (Rung 1), SUMMON-2, DEWEY-9 R1's frame, and the
  arm-on-summon design all at once.
- DOCS-5 will carry today's full record at close (DOCS-4's message
  text predates the summon saga; advisor will reissue).
- FINAL DEWEY ACCEPTANCE (Greg, pending): (1) restart gateway + backend;
  (2) Shift+F9 to QUIT the Electron overlay and relaunch it - the R1
  main.cjs changes live in the sidecar process, NOT the dist; (3) hard
  reload the browser tab; then: F9 feels instant w/ archive boot frame;
  F9 mid-game -> Dewey already knows the title (launch via LoRa for the
  clean test; BigBox-direct depends on the plugin lane updating runtime
  state - a known boundary, not a DEWEY-9 failure); LB button with chat
  CLOSED -> boot toast, second press -> "Big Box is already open"; ask
  Dewey a high-score question -> a Sam chip renders. PASS = DEWEY DONE
  FOR THIS PASS -> Gunner plan audit next; DOCS-4 rides at day close.

### ~7:55 PM - Dewey Streaming TTS Recovery
- Dewey voice was still silent after FastAPI came back because `/api/local/dewey/chat`
  failed before SSE startup. Root cause was the subject-lifecycle patch using
  standard `logger.info(...)` with structlog-style keyword fields, throwing
  `TypeError: Logger._log() got an unexpected keyword argument 'explicit_title_provided'`.
- Patched that call to `context_logger.info(...)`, preserving the Grok subject-lifecycle
  behavior. Also patched `gateway/routes/localProxy.js` so `text/event-stream`
  responses pipe through `Readable.fromWeb(response.body)` instead of buffering via
  `response.text()`.
- Added backend coverage for INFO-level subject-lifecycle logging and gateway coverage
  proving SSE responses are not buffered. Verification passed: `py_compile`,
  `backend/tests/test_dewey_router.py -v`, and `gateway/tests/turn_mode_proxy.spec.js`.
- Restarted FastAPI and gateway from repo scripts. Live smoke now returns
  `200 text/event-stream` with SSE `data:` lines through both port 8000 and port 8787.

### ~8:35 PM - Dewey Displayed-Media Truth Contract
- Fixed the disconnect where Dewey could say a game/media item was not in the
  library while the UI displayed a valid archive card. The frontend now sends
  compact `media_evidence` from the deterministic media resolver into
  `/api/local/dewey/chat`; the backend adds a `DISPLAYED MEDIA TRUTH` prompt block,
  passes the same evidence into knowledge retrieval, and includes it in the SSE
  done payload for auditability.
- Knowledge retrieval now pins exact displayed-media title/platform/year hints ahead
  of generic BM25 and suppresses Wikipedia fallback when local displayed media exists.
  If LaunchBox media exists but the Dewey knowledge catalog cannot match metadata
  cleanly, the prompt says that explicitly instead of claiming a local miss.
- Added a deterministic contradiction guard: if local displayed-media evidence exists
  and the model still claims the local library/catalog/archive lacks the item, Dewey
  replaces that answer with a short local archive-grounded reply and logs the guard.
- Normalized "arcade panel" as control-panel intent across backend classifier,
  frontend Dewey media intent, and gateway LaunchBox media resolver while preserving
  side-panel/cabinet behavior.
- Verification passed: `py_compile` for touched Python modules;
  `pytest backend/tests/test_dewey_router.py backend/tests/test_dewey_wikipedia_service.py backend/tests/test_dewey_subject_lifecycle.py -v`;
  `node --check` for touched gateway modules; `npm test -- gateway/tests/dewey_media_resolver.spec.js tests/frontend/deweyPanelA1Contracts.test.js`;
  `npm test -- gateway/tests/dewey_resolve_route.spec.js`; and focused `git diff --check`.

### ~8:55 PM - Dewey Star Wars Original-Arcade Resolver Fix
- Follow-up transcript showed the displayed-media truth contract working, but the
  gateway truth source still chose Sega's 1993 `Star Wars Arcade` record for
  "the first Star Wars arcade cabinet" because title matching scans longest
  titles first. Added a deterministic original-arcade hint for `first`,
  `original`, `vector`, `Atari`, and `1983` Star Wars arcade/cabinet wording.
- Live resolver smoke now resolves:
  `Awesome. Show me the first Star Wars arcade cabinet.` -> `Star Wars`
  (Arcade MAME, 1983, Arcade - Cabinet);
  `I need to see the Vector Star Wars arcade` -> `Star Wars` (Arcade MAME,
  1983, Arcade - Cabinet); plain `Show me a Star Wars arcade cabinet.` still
  resolves to `Star Wars Arcade` (Arcade MAME, 1993).
- Added `need to see` to Dewey visual/media intent gates in frontend, backend,
  and gateway media inference so natural visual asks call the archive resolver
  before chat streaming.
- Verification passed: `python -m py_compile backend\services\dewey_intent_classifier.py`;
  `python -m pytest backend\tests\test_dewey_subject_lifecycle.py -v`;
  `node --check gateway\services\launchboxIndex.js`;
  `npm test -- gateway/tests/dewey_media_resolver.spec.js tests/frontend/deweyPanelA1Contracts.test.js`;
  live Node resolver smoke against the real LaunchBox index; focused `git diff --check`
  with CRLF warnings only. A broader run of `backend\tests\test_dewey_media_intent.py`
  still has six pre-existing/adjacent media-reply expectation failures unrelated
  to this Star Wars resolver patch.

### ~9:10 PM - Dewey Offered-Media Follow-Up Fix
- Fixed the follow-up state bug where Dewey could offer NES box art, then a
  "yes/I do" affirmation reused the prior displayed Donkey Kong arcade card.
  `pendingArchiveMediaFollowUpRef` now outranks the older archive subject, and
  pending offers are only stored from the current displayed resolver result or
  a clean resolver match on Dewey's latest reply.
- Removed the blind fallback that built pending media offers from the previous
  active/archive subject. If Dewey's latest offer cannot be resolved cleanly,
  the next affirmation will not silently show stale media.
- Fixed gateway platform-title precedence by tracking exact title entries vs.
  generated aliases. NES `Super Mario Bros` now resolves to the base 1985 NES
  record instead of sequel metadata, while explicit `Super Mario Bros 2` stays
  on the sequel.
- Verification passed: `node --check gateway\services\launchboxIndex.js`;
  `npm test -- gateway/tests/dewey_media_resolver.spec.js tests/frontend/deweyPanelA1Contracts.test.js`;
  live Node resolver smoke for `show me NES Super Mario Bros box art`,
  `show me NES Super Mario Bros 2 box art`, and Dewey-style "Super Mario Bros
  from 1985... Want to see the box art?" wording; focused `git diff --check`
  with CRLF warnings only. No frontend dist rebuild, commit, or push.

### ~10:35 PM - Dewey Dynamic Artwork Archive Source
- Promoted `Dewey Images Artwork for Arcade Assistant General Questions` from
  passive image fallback to the preferred local media source for console and
  archive artwork. The gateway resolver now ranks `dewey_artwork` ahead of
  `launchbox_images`, keeps `launchbox_videos` provenance, and exposes
  nonbreaking `sourceTree` / `mediaSourceTree` / `mediaOnlyArchiveMatch` fields
  so Dewey can describe what is actually displayed.
- Expanded console media vocabulary for natural and folder-style asks:
  box/front/back/spine/full covers, cartridge/cart front/back/3D, disc, logo,
  title screen, gameplay screenshot, fanart box/cart/disc, and `Video - Snap`,
  while preserving arcade cabinet/control-panel/marquee/flyer behavior.
- Added Dewey artwork media-only subject fallback for cases where LaunchBox XML
  has no playable metadata but the local artwork archive has media. Those
  responses are marked as local archive evidence, not playable LaunchBox game
  ownership. Bare cross-platform artwork asks such as Donkey Kong now ask for
  platform clarification instead of guessing.
- Rebuilt `backend/data/dewey_image_index.json` with index version 4 semantics;
  the tracked summary now reports 473,973 media entries across Dewey artwork,
  LaunchBox images, and LaunchBox videos. The JSON cache itself remains
  unchanged in Git status because it is treated as generated/local state.
- Verification passed: `node --check gateway\services\launchboxIndex.js`;
  `node --check gateway\routes\deweyResolve.js`; `python -m py_compile
  tools\build_dewey_image_index.py`; `npm test --
  gateway/tests/dewey_media_resolver.spec.js gateway/tests/dewey_resolve_route.spec.js
  tests/frontend/deweyPanelA1Contracts.test.js`; `python
  tools\build_dewey_image_index.py`; and live resolver smoke for NES Super
  Mario Bros box art, Metroid cartridge art, Zelda NES back cover, Final
  Fantasy VII PlayStation disc art, Donkey Kong platform clarification, and
  Star Wars 1983/1993 arcade cabinet/control-panel cases. Focused
  `git diff --check` reported only existing CRLF warnings.

---

## 2026-06-18 (Grok Session — Dewey Platform Manifest & Close-Match Candidates)

**Net Progress:** Completed the approved next slice: dewey_platforms.json lightweight manifest emission from builder + close-match candidates support in fuzzy lookup for obscure titles. Builder run and three smoke tests verified successfully with real data. Stayed strictly disciplined within 3 files total this pass (tools/build_dewey_image_index.py, backend/routers/dewey_chat.py + generated dewey_platforms.json). Platform manifest summary surfaced to context. No further files touched per instruction. Stood down.

### What Changed (this pass)

1. **tools/build_dewey_image_index.py**
   - Updated to emit `backend/data/dewey_platforms.json` as second output (alongside registry/index).
   - Structure: `{ "platforms": { "Nintendo Entertainment System": { "aliases": ["nes", "famicom"], "game_count": 17558, "media_types": ["..."] }, ... } }`
   - Canonical names from actual walked Dewey artwork folder names.
   - Aliases inverted/attached from existing seeds (mirroring _PLATFORM_HINT_ALIASES).

2. **backend/data/dewey_platforms.json** (generated)
   - Lightweight data-driven manifest for platform aliases, counts, and media types. Now the source of truth (no longer hardcoded in code).

3. **backend/routers/dewey_chat.py**
   - Load `dewey_platforms.json` at startup (via _load_dewey_platforms + _load_platform_aliases) instead of static _PLATFORM_HINT_ALIASES dict.
   - Fuzzy matching now detects near-misses (score >60% but <90%) and returns top 3 candidates in result dict so Gemini can offer "Closest I have is X, Y, or Z".
   - Platform manifest summary injected into player/context block for Gemini to know available consoles upfront.

### Verification (per instruction)

- Builder executed successfully.
- Smoke test 1: "Show me Super Mario Bros on the NES" → paths filtered exclusively to Nintendo Entertainment System folder (e.g. `Nintendo Entertainment System/Box - Front/Super Mario Bros...`).
- Smoke test 2: "Show me the Donkey Kong arcade cabinet" → returned Arcade paths correctly (no regression).
- Smoke test 3: Obscure console title (e.g. fuzzy "rainbow bobble 2" for "Rainbow Islands Bubble Bobble 2" on NES) → matched via fuzzy, returned correct NES path + candidates.
- All used real post-build data from custom Dewey artwork folder.

**Net:** Lookup primitive, facts propagation, platform filtering, manifest, and close-match candidates now solid. Core for obscure titles in 3 files.

### Carry-Forward / Lessons

- Precompute in builder + data-driven manifest = simple, efficient lookup for Gemini.
- Fuzzy + candidates enables graceful handling of obscure/variant titles.
- Context injection gives LLM immediate visibility into archive.
- Discipline maintained: exactly 3 files, no extras, no build until instructed, no other features.

Stand down as directed. All further work paused.

---

## 2026-06-21 (Codex Session - Dewey Reference Photo, Verification, and Artwork Reliability)

**Net Progress:** Large Dewey reliability pass completed. Dewey now has backend support for user-provided reference photos, Gemini-based artwork candidate verification, frontend photo upload into `/api/local/dewey/chat`, stricter text-artwork grounding, and a hard gate that prevents fuzzy/noisy/incomplete requests from attaching wrong media. The most recent focused verification is green: backend Dewey suite 123 passed, frontend Dewey contract suite 51 passed, `py_compile` passed, and `git diff --check` passed with CRLF warnings only. No commit or push was performed.

### What Changed Today

1. **Reference-photo intake and verification**
   - Added optional `reference_image_base64` handling to Dewey vision/chat flow without changing the live screen-capture path.
   - Reference photo path identifies likely title/platform/media type, retrieves local candidates, verifies them with Gemini multimodal, and treats the verified result as authoritative grounding.
   - Frontend Dewey panel now has a simple photo attachment path that sends `reference_image_base64` through the existing chat endpoint.

2. **Grounded media truth and visual verification**
   - Text artwork requests now route through candidate lookup plus verifier when the request is fuzzy, alias-derived, noisy, or otherwise unsafe.
   - Verified media feeds the existing `gallery_images`, `gallery_media`, `media_evidence`, `DISPLAYED MEDIA TRUTH`, and `llm_media_request` audit path.
   - `show_game_media` signature was not changed.

3. **Artwork lookup reliability repair**
   - Added game-title-over-platform behavior so titles like `Ready 2 Rumble Dreamcast` resolve as game title + Dreamcast platform, not Dreamcast hardware.
   - Split platform library/list intent from artwork intent. `Show me Sega Genesis games` now asks whether the user wants a browse list or artwork for a specific title instead of attaching a console card.
   - Added recent platform inheritance for short follow-ups like `Sonic 1` after a Sega Genesis context.
   - Fixed platform hardware requests so `Sega Genesis console`, NES, SNES, and similar hardware asks remain `Console Photo`.

4. **Fuzzy artwork hard gate**
   - Added media request safety metadata: `title_resolution_source`, `verification_required`, and `quarantine_reason`.
   - `twinkle tail` now normalizes to `Twinkle Tale`, but requires verification before any card.
   - Low-confidence speech/noisy titles such as `tinkletink` and `tinkle tale` are quarantined: Dewey says `Double-checking my archive...` and attaches no media.
   - Incomplete platform phrases such as `Ready to Rumble from` ask which platform instead of attaching video/artwork.
   - Bare `Sonic 1` without explicit or recent Genesis context asks for platform instead of guessing.
   - Frontend pre-chat resolver now skips unsafe text-artwork turns so the UI cannot render a wrong archive card before backend verification/quarantine.

5. **Prompt/behavior alignment**
   - Updated Dewey behavior so verified local media outranks guesses and generic media knowledge.
   - Reinforced the rule that low confidence or mismatch means clarification, not a wrong card.
   - Preserved existing live capture and reference-photo behavior while sharing the verification grounding path.

6. **Launch/startup investigation**
   - Investigated concern that port `8787` had moved or failed. Finding: `8787` was occupied because the backend/application was already running, not because the app moved ports.
   - No BAT file edits were made for that investigation.
   - Carry-forward: add a startup readiness gate so users cannot enter Dewey before backend/gateway/media index are healthy.

### Verification Run Today

- `python -m py_compile backend\services\dewey_intent_classifier.py backend\routers\dewey_chat.py backend\services\dewey_vision_service.py`
- `python -m pytest backend\tests\test_dewey_router.py backend\tests\test_dewey_media_intent.py backend\tests\test_dewey_vision_service.py -q`
  - Result: 123 passed, 23 existing Pydantic deprecation warnings.
- `npm test -- tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js`
  - Result: 51 passed.
- `git diff --check`
  - Result: passed; CRLF normalization warnings only.

### Current Concerns

- **Console hardware baseline is incomplete.** GameCube and Wii fell back to clear logos instead of console photos; TurboGrafx-16 returned wrong/partial media; Atari Jaguar had no verified match. NES, SNES, and Sega Genesis looked acceptable.
- **Wrong media remains worse than no media.** The hard gate now favors clarification, so Dewey may ask more questions. That is intentional until the archive baseline is stronger.
- **Startup readiness needs product work.** If the backend, gateway, or media index is not fully ready when the UI opens, Dewey can produce false misses. A fixed longer delay is less reliable than a real health/readiness screen.
- **Worktree was already dirty.** `CODE_STANDARD.md` is deleted in the current worktree; frontend `dist` assets and several backend/frontend files were already modified before this pass. Nothing was committed or pushed.
- **Internet image fallback should be controlled.** Runtime scraping/downloading would create source, licensing, and correctness risks. Better: use web only as labeled fallback or as an acquisition/review pipeline into local archive truth.

### Recommended Next Work

1. **Startup readiness gate**
   - Add an app-level warmup screen until backend, gateway, Dewey chat, and media index endpoints report healthy.
   - Avoid letting users ask Dewey while the archive/media services are still booting.

2. **Console hardware baseline audit**
   - Generate/check a manifest of supported console/system hardware.
   - For every platform, verify `Console Photo` exists and is actually a console photo, not a logo/box/clear-logo substitute.
   - Immediate targets from today: Nintendo GameCube, Nintendo Wii, TurboGrafx-16, Atari Jaguar.

3. **Strict console media-type enforcement**
   - `Show me a GameCube`, `Show me a Wii`, `Show me TurboGrafx-16`, etc. must request `Console Photo`.
   - If no console photo exists, Dewey should say the local archive image is missing and attach nothing.
   - Clear logos should only be used when the user asks for a logo.

4. **Controlled web fallback**
   - Add optional behavior: if local console photo is missing, Dewey can offer a web link or web-sourced preview clearly marked as non-local.
   - Do not silently download random web images into the runtime archive.
   - Preferred workflow: web candidate -> review/ingest queue -> curated local asset -> indexed archive truth.

5. **Regression pack from real transcripts**
   - Keep adding tests directly from failed phrases/screenshots.
   - High-value phrases for next pass: GameCube console, Wii console, TurboGrafx-16 console, Atari Jaguar console, GameCube logo-vs-console, Wii logo-vs-console, and backend-not-ready startup behavior.

### ~7:30 PM - Dewey Fallback Truth and Backend Readiness
- Fixed the live transcript failure where `Hello, Dewey` fell through to the
  generic "need more arcade context" fallback when live chat was unavailable.
  DeweyPanel now has a local greeting response that still uses fallback TTS.
- Fixed local archive fallback truth for exact media misses. If the resolver
  reports `requestedMediaFound: false` and uses a local alternate, Dewey now
  says the requested cabinet/marquee/etc. asset was missing instead of implying
  the exact requested media was found.
- Reworded degraded local archive replies so the outage is visible as a
  diagnostic: live Dewey chat unavailable means the reply used local LaunchBox
  evidence only.
- Added a chat-unavailable fallback for non-media turns so Dewey does not ask
  for more context when the real problem is the live chat service.
- Runtime finding: gateway `8787` is healthy; FastAPI `8000` was down and was
  started with `npm run dev:backend`; `/health` now returns 200. Dewey chat
  still returns 500 because the Gemini provider reports exhausted credits and
  the emergency Anthropic model is not found. Dewey TTS route returns 200 audio.
- Verification passed: `npm test -- tests/frontend/deweyPanelA1Contracts.test.js
  tests/frontend/deweyMediaClients.test.js tests/frontend/deweyMediaUtils.test.js`
  (65 passed), `npm run build:frontend`, and focused `git diff --check` with
  CRLF warnings only.

### ~8:00 PM - Dewey Discussion Subject Fallback
- Fixed the transcript failure where `We're having a discussion about RoboCharm`
  fell through to the generic live-chat-unavailable fallback. Discussion wording
  now extracts the named subject before generic title scanning and carries a
  concrete archive miss when the local LaunchBox archive has no match.
- Removed the duplicate discussion extraction block in
  `gateway/services/launchboxIndex.js` so the early, stricter discussion path is
  authoritative.
- Frontend fallback copy now receives `requestedTitleText` and can say the
  named subject was not found locally instead of asking for a game/artwork type.
- Live resolver replay after gateway restart returned
  `requestedTitle: robocharm`, `requestedTitleText: RoboCharm`, and
  `matchStrategy: discussion_subject_miss` for the RoboCharm discussion phrase.
- Verification passed: focused Dewey resolver/frontend suites (129 tests),
  `npm run build:frontend`, `npm run smoke:gateway:no-start`, and focused
  `git diff --check` with CRLF warnings only.
- Remaining runtime issue: live Dewey chat still returns 500 because the primary
  AI provider reports exhausted credits and the emergency fallback model is not
  available. The local resolver fallback now handles this case honestly while
  that provider issue remains.

### ~9:30 PM - Dewey Ms. Packman Alias Fix
- Fixed the transcript failure where `Show me a Ms. Packman arcade cabinet`
  received the quarantine reply instead of resolving to `Ms. Pac-Man`.
- Added narrow Pac-Man family spelling/STT aliases to the shared
  `configs/title_aliases.json` ledger, including `packman`, `ms packman`, and
  `miss packman`.
- Updated the Gateway LaunchBox index to consume the shared title alias ledger
  when building canonical title aliases, so backend classifier and Gateway
  resolver agree on common title variants.
- Live replay after Gateway restart:
  - `/api/dewey/resolve` now returns `found: true`,
    `requestedTitle: ms packman`, `resolvedTitle: Ms. Pac-Man`.
  - `/api/local/dewey/chat` now returns a local Dewey artwork cabinet gallery
    for `Ms. Pac-Man` with no quarantine reply.
- Verification passed: backend Dewey focused tests (103 passed), Gateway title
  and resolver tests (71 passed), `npm run smoke:gateway:no-start`, and focused
  `git diff --check` with CRLF warnings only.

### ~10:05 PM - Dewey Cabinet Art Source Unification
- Verified the live Gemini-backed Dewey chat path is healthy again; the provider
  streamed a normal Ms. Pac-Man cabinet answer with exact `dewey_artwork`
  gallery media.
- Fixed the older `/api/dewey/resolve` path that still returned LaunchBox box
  art and `requestedMediaFound: false` for exact cabinet requests.
- Root cause: playable LaunchBox records use platform `Arcade MAME`, while the
  exact Dewey cabinet artwork is indexed under the equivalent platform `Arcade`.
- Updated `gateway/services/launchboxIndex.js` so indexed Dewey artwork lookup
  checks equivalent-platform title/media matches before falling back to
  LaunchBox alternates.
- Added replay coverage for Pac-Man and Ms. Pac-Man cabinet requests where
  exact cabinet art must win over box-art fallback.
- Live replay after Gateway restart:
  - `Show me a Pac-Man arcade cabinet.` -> `Arcade - Cabinet`,
    `sourceTree: dewey_artwork`, `requestedMediaFound: true`.
  - `Show me a Ms. Packman arcade cabinet.` -> alias resolves to `Ms. Pac-Man`,
    `Arcade - Cabinet`, `sourceTree: dewey_artwork`.
  - `Show me a Donkey Kong arcade cabinet.` -> `Arcade - Cabinet`,
    `sourceTree: dewey_artwork`.
- Verification passed: focused Gateway resolver/route tests (67 passed),
  frontend Dewey contract/client/media tests (66 passed),
  `npm run smoke:gateway:no-start` GREEN, and focused `git diff --check` with
  CRLF warnings only.

### ~11:00 PM - Dewey Wii Platform Routing Fix
- Fixed the transcript regression where `Show me Super Mario Bros. from the Wii.`
  returned the NES archive card.
- Added `Nintendo Wii` and `Nintendo Wii U` preferred-platform aliases to the
  Gateway resolver.
- Replaced substring platform matching with explicit alias-set matching so
  `Nintendo Wii U` cannot match plain `Nintendo Wii`.
- Updated frontend Dewey media/list helpers so Wii/Wii U platform-list phrasing
  is recognized as list/chat intent instead of leaking into pre-chat artwork
  resolution.
- Rebuilt `frontend/dist` and restarted Gateway.
- Live resolver replay after restart:
  - `Show me Super Mario Bros. from the Wii.` -> `Nintendo Wii`,
    `sourceTree: dewey_artwork`.
  - `Show me Super Mario Bros. from the Wii U.` -> `platform_mismatch`.
  - `Show me Super Mario Bros. from GameCube.` -> `platform_mismatch`.
- Verification passed: focused Gateway/frontend tests (99 passed),
  `npm run build:frontend`, `npm run smoke:gateway:no-start` GREEN, and focused
  `git diff --check` with CRLF warnings only.
- Remaining issue: live Dewey chat still returns backend HTTP 500 even for
  `Hello, Dewey.`; broad list questions still need live-chat repair or a
  dedicated local platform-list fallback.

### ~12:18 AM - Dewey Ready 2 Rumble Local Fact Fallback
- Fixed the replay where `What year did Ready to Rumble come out the console
  game?` and `Ready to rumble, Sega.` fell through to visual-match or generic
  live-chat-unavailable copy.
- Ground truth replay showed `/api/dewey/resolve` already returns `Ready 2
  Rumble Boxing`, platform `Sega Dreamcast`, year `1999`; the bug was frontend
  fallback routing, not Gateway title resolution.
- Added a Dewey archive metadata intent path so year/platform/developer/publisher
  questions can answer from local resolver facts before visual-media fallback.
- Added bare `Sega` platform-title shorthand only when a concrete title remains,
  while keeping bare `Sega`, `Sega Genesis`, and `Sega Dreamcast` out of title
  requests.
- Live resolver replay after the fix:
  - `What year did Ready to Rumble come out the console game?` -> `Ready 2
    Rumble Boxing`, `Sega Dreamcast`, `1999`.
  - `Ready to rumble Sega` and `Ready to rumble, Sega.` -> `Ready 2 Rumble
    Boxing`, `Sega Dreamcast`, `1999`.
  - `Uh, ready to rumble arcade, uh,` -> `platform_mismatch`, no cross-platform
    arcade guess.
- Verification passed: focused frontend tests (59 passed), `npm run
  build:frontend`, and `npm run smoke:gateway:no-start` GREEN.
- Remaining issue: `/api/local/dewey/chat` still returns backend HTTP 500 with
  `Dewey is having trouble right now - please try again.` Direct
  `SecureAIClient.call_ai(panel="dewey")` replay shows the deployed Gemini proxy
  itself returns HTTP 500 with `Expected property name or '}' in JSON at
  position 1`; the emergency Anthropic proxy fallback then returns 404 for
  `claude-sonnet-4-20250514`. Next pass should repair/redeploy the Gemini proxy
  and correct the emergency Anthropic fallback model.

### ~12:55 AM - Dewey Operational Refresh and Voice/Visual Arbitration Repair
- Refreshed the already-patched Dewey UI so the live application stopped serving
  the stale `frontend/dist` bundle. Pre-check confirmed
  `frontend/src/panels/dewey/DeweyPanel.jsx` contained `DEWEY-LLM-MEDIA-01`
  while the previously served dist bundle did not.
- Ran `npm run build:frontend`; Vite rebuilt `frontend/dist/index.html` and
  hashed assets, including the Dewey panel bundle. Expected result: old hashed
  dist files are deleted and new hashed dist files are untracked until someone
  intentionally stages them.
- Restarted only the Node gateway process listening on `localhost:8787`, then
  started the local backend on port `8000` because the refreshed UI was blocked
  at the startup gate waiting for FastAPI. Gateway health later reported
  FastAPI connected and ready.
- Gateway restart logs confirmed LaunchBox/Dewey image indexes loaded and the
  new SPA build was served from W:. Refresh logs are in `.aa/cache/` as
  `gateway-refresh.*.log` and `backend-refresh.*.log`.
- Verified `configs/title_aliases.json` parses cleanly.
- Verified frontend Dewey A1 contract tests before the voice repair:
  `npm test -- tests/frontend/deweyPanelA1Contracts.test.js` passed 32/32.
- Live `/api/dewey/resolve` replay after rebuild/restart:
  - `Can you show me a Teenage Mutant Ninja Turtle cabinet?` -> local
    `Arcade - Cabinet`, `Teenage Mutant Ninja Turtles`.
  - `A T M N T R K cabinet.` -> local `Arcade - Cabinet`,
    `Teenage Mutant Ninja Turtles`.
  - `A TMNT arcade cabinet.` -> local `Arcade - Cabinet`,
    `Teenage Mutant Ninja Turtles`.
  - `A Tron Arcade Cabinet.` -> local `Arcade - Cabinet`, `Tron`.
  - `Show me a Tron arcade cabinet.` -> local `Arcade - Cabinet`, `Tron`.
  - `I don't see the control panel.` with active `Mortal Kombat 3` context ->
    local `Arcade - Control Panel`.
- UI smoke after the refresh passed for TMNT and Tron: Dewey rendered archive
  cards instead of the old `Double-checking my archive...` clarification
  fallback.
- Follow-up bug found by live use: Tron rendered a correct cabinet card while
  Dewey's voice could still say artwork was unavailable. Root cause was a race:
  streamed LLM TTS could enqueue provisional speech before final local resolver
  arbitration replaced the displayed response with the verified archive card.
- Patched `frontend/src/panels/dewey/DeweyPanel.jsx` so resolver-verified local
  archive media turns defer streamed TTS. For those turns, Dewey now speaks the
  final corrected response that matches the card on screen.
- Updated `tests/frontend/deweyPanelA1Contracts.test.js` with a focused
  contract proving resolver-verified local media turns skip provisional streamed
  speech.
- Verification after the voice repair:
  - `npm test -- tests/frontend/deweyPanelA1Contracts.test.js` passed 33/33.
  - `npm run build:frontend` passed and produced
    `frontend/dist/assets/DeweyPanel-f08d1612.js`.
  - Browser-level TTS capture for `Show me a Tron arcade cabinet.` showed the
    only spoken text requested was `I found this piece in the archive.`
  - No unavailable-artwork wording was displayed or sent to TTS in that probe.
  - Focused `git diff --check` passed with CRLF warnings only.
- Not done by design: no C: edits, Supabase changes, package changes, source
  policy changes, commits, pushes, or deployments.
- Next-session notes:
  - Review/stage the rebuilt `frontend/dist` hashed asset churn intentionally;
    it is expected after the production build.
  - Broader manufacturer/family queries such as `Taito arcade cabinet` remain
    out of scope for the exact-title local artwork resolver.
  - The earlier Gemini proxy/emergency Anthropic fallback issue remains a
    separate backend/provider task; this session focused on local UI refresh and
    visual/voice consistency.

### 2026-06-24 - Dewey Phase 3A Related Arcade Cabinet Cross-References
- Implemented the Phase 3A "Related Cabinets" path so Dewey can append verified
  local cabinet galleries for arcade titles mentioned in his final narration.
- Added `scanTextForArcadeTitles(text, excludeTitle, limit)` in the LaunchBox
  index service. It scans only arcade-platform records, excludes the primary
  cabinet, prefers longer overlapping titles such as `Ms. Pac-Man`, caps results
  at two, and avoids false positives such as `Asteroids-style`.
- Extended the existing `/api/local/dewey/search` route with
  `mode: "related_arcade_titles"` instead of adding a new endpoint. The scan
  path is local-only and bypasses hardware, arcade-media resolution, Wright,
  Gemini, and archive fallback. LaunchBox warm-up/index failures return a visible
  unavailable response.
- Added a frontend search-client helper and DeweyPanel post-render worker. After
  the primary verified arcade gallery and final text are already rendered, Dewey
  scans the narration, resolves each related title through the existing verified
  gallery search, and appends cards labeled `Related: <Title>` to the same Dewey
  message. This does not change streamed TTS timing.
- Verification passed:
  - `npm test -- gateway/tests/dewey_media_resolver.spec.js` - 46 passed.
  - `npm test -- gateway/tests/dewey_search_v2.spec.js` - 43 passed.
  - `npm test -- tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/deweyMediaUtils.test.js` - 64 passed.
  - `npm test -- tests/frontend/deweyMediaClients.test.js` - 8 passed.
  - `npm run build:frontend` - passed, regenerated `frontend/dist` hashed assets including `DeweyPanel-397da37d.js`.
  - `npm run smoke:gateway:no-start` - GREEN against the already-running gateway on port 8787.
  - `git diff --check` - passed with existing LF/CRLF warnings only.
- Tooling limitations remained:
  - `nlm notebook list` still fails with `RPC Error 16: Authentication expired`,
    followed by a Windows console UnicodeEncodeError, so NotebookLM write-back was
    unavailable.
  - `repomix` is not installed on PATH, so code context bundling could not run.
  - `CODE_STANDARD.md` is still deleted in the working tree; the active standard
    was read from `HEAD` with `git show HEAD:CODE_STANDARD.md`.
- Git/worktree status:
  - No staging, commit, push, Supabase change, migration, or deployment was done.
  - The working tree was already dirty with many unrelated edits and untracked
    files, including `gateway/tests/dewey_search_v2.spec.js` being untracked
    before this pass. Those unrelated changes were left untouched.
  - `npm run build:frontend` created expected `frontend/dist` hash churn that
    should be reviewed/staged separately if a sync is requested.
- Suggested next-session checks:
  - Live UI replay with a narration that mentions another indexed cabinet, e.g.
    `Run and Gun` mentioning `NBA Jam`, and `Galaga` mentioning `Galaxian` if the
    model naturally produces that comparison.
  - Review/stage the Phase 3A source/test files separately from generated
    `frontend/dist` assets.
  - Re-authenticate NotebookLM before the next major architecture pass if the
    Second Brain workflow is still required.

### 2026-06-26 - Dewey Knowledge Source Of Truth Decision
- User clarified that Dewey's knowledge-base expansion must draw from
  `W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions`.
- This archive is the most complete Dewey knowledge set available and should be
  treated as the primary corpus for system-by-system knowledge coverage.
- LaunchBox is intentionally incomplete because the installed ROM set is not a
  complete historical set. LaunchBox remains the source for playable/runtime
  truth, but it must not define Dewey's total knowledge coverage.
- Added `docs/DEWEY_KNOWLEDGE_SOURCE_OF_TRUTH.md` to preserve the rule:
  Dewey archive = knowledge coverage; LaunchBox = installed/playable runtime
  coverage.
- NotebookLM write-back is still blocked until `nlm` authentication is refreshed,
  so this local repo note is the active handoff record for later today.

### 2026-06-26 - Dewey Console Media Audit Sweep
- Ran the existing Dewey console media audit queue against the Dewey archive /
  LaunchBox runtime split. Audited PS2, PS3, PS1, Dreamcast, GameCube,
  TurboGrafx-16, NES, SNES, Genesis, GBA, Game Boy, Atari 2600, Atari 7800,
  and Atari Lynx.
- PS2 is resolver-clean: 88/88 box fronts found, 88/88 gameplay videos found,
  zero resolver mismatches. Manual gaps are real missing assets, not code
  failures.
- PS3 matches yesterday's expected state: box fronts resolve cleanly, with two
  gameplay-video asset gaps and no PS3 manual PDFs in the current archive.
- All scripted platforms now have zero resolver mismatches after fixing the audit
  helper. The helper had treated bare trailing sequel numbers as media counters,
  so `Jumping Flash! 2.pdf` and `The Bugs Bunny Crazy Castle 2.pdf` could be
  counted as false manual hits for earlier titles.
- Patched `scripts/audit-nes-media.js` so only counter separators like `-01`,
  `_01`, or `.01` are stripped. Bare space-number suffixes are preserved as real
  title text.
- Remaining gaps from the sweep are archive-asset availability, mostly manuals
  and a few edge-case box/video files. No Dewey resolver production patch was
  needed for PS2.

### 2026-06-28 - Dewey Knowledge Base Handoff
- Added `docs/DEWEY_KNOWLEDGE_BASE_HANDOFF_2026-06-28.md` as the next-session
  handoff for the multi-day Dewey knowledge-base wiring effort. A local
  ignored copy also exists at `logs/2026-06-28-dewey-knowledge-base-handoff.md`.
- The handoff captures the Dewey artwork source-of-truth rule, completed
  archive-only platform families, the final 26-platform ready batch, the shared
  implementation pattern, verification commands that passed, and the remaining
  work split by type.
- Current state: the clean archive-only platform lane is effectively complete.
  Remaining work is no longer the same template; it is mostly playable/XML-aware
  hardening (`Sony PSP`, `Nintendo Wii U`, `Sony Playstation Minis`), messy
  runtime buckets (`Future Pinball`, `GOG.com`, `teknoparrot`, `PC GAMES`,
  `DOS Box`, `Windows`, `ScummVM`, `OpenBOR`, `Big Fish Games`), playlist/filter
  buckets (`MAME 4 Players`, `MAME Kids`, `HBMAME`, `Arcade Shmups`), arcade
  hardware shelves, and very thin low-priority folders.
- No staging, commit, push, deployment, Supabase change, or generated knowledge
  index rebuild was done as part of this handoff entry.

### 2026-06-29 - Dewey PSP/Wii U and Runtime Bucket Wiring Checkpoint
- Reviewed the rolling log and Dewey handoff notes, then continued the platform
  wiring queue from the PSP/Wii U hardening lane into the messy runtime-bucket
  lane. `CODE_STANDARD.md` remained deleted in the working tree, so the active
  standard was read from `HEAD` before implementation work.
- NotebookLM / `nlm` remained unavailable throughout this pass. `nlm notebook
  list` still fails with `RPC Error 16: Authentication expired`, followed by a
  Windows console UnicodeEncodeError. All decisions in this pass were therefore
  based on repo state, local LaunchBox XML truth, Dewey artwork shelves, and
  focused verification.
- PSP / Minis wiring was completed and checkpointed locally. `Sony PSP`, `PSP`,
  and `PlayStation Portable` now lock to playable/runtime `Sony PSP`; `Sony PSP
  Minis`, `PSP Minis`, and PlayStation Minis wording lock to `Sony PSP Minis`.
  The archive artwork bridge keeps `Sony Playstation Minis` as the artwork
  folder while runtime/playable truth stays `Sony PSP Minis`.
- Fixed the red Gateway smoke/runtime blocker that followed the PSP work.
  Backend/gateway health and LaunchBox pagination now pass through the Gateway:
  `/api/local/health` is GREEN and
  `/api/launchbox/games?page=1&limit=10` returns paginated results.
- PSP / Minis knowledge-path cleanup was verified so playable PSP/Minis records
  carry knowledge metadata where available, while archive-only media remains
  labeled as local archive media instead of invented playable metadata.
- Nintendo Wii U family wiring was completed and checkpointed. `Nintendo Wii U`
  / `Wii U` / `WiiU` lock to playable `Nintendo Wii U`; `Wii U Ware` locks to
  archive-only `Nintendo Wii U Ware`; `Wii U VC` / `Wii U Virtual Console` locks
  to archive-only `Nintendo Wii U VC`. Base Wii no longer absorbs Wii U, Wii U
  Ware, Wii U VC, or WiiWare wording.
- Local commit `8834b0f` (`Dewey platform knowledge wiring checkpoint`) captured
  the verified PSP/Wii U/knowledge wiring source and tests without generated
  `frontend/dist` hash churn.
- Runtime/archive bucket wiring was then completed as a sequence of small local
  commits, each with explicit platform contracts, active-context break rules,
  archive-only truth flags, audit script coverage, focused Gateway/Search V2
  tests, focused frontend Dewey tests, `npm run build:frontend`, Gateway smoke,
  and diff hygiene:
  - `b8adf31` - `Future Pinball` / `FuturePinball`, archive-only.
  - `2c33a3e` - `GOG.com` / `GOG` / `Good Old Games`, archive-only.
  - `ce21639` - `TeknoParrot` / `Tekno Parrot` / TeknoParrot playlists,
    archive-only, with lowercase local shelf bridge.
  - `ce0e746` - `PC GAMES`, archive-only runtime bucket.
  - `dcc0119` - `DOS Box` / `DOSBox`, archive-only, separate from MS-DOS,
    Windows, GOG, PC GAMES, ScummVM, OpenBOR, and arcade wording.
  - `d28ccd6` - broad `Windows` archive bucket, separate from Windows 3.x,
    DOS/MS-DOS, PC GAMES, GOG, ScummVM, OpenBOR, and arcade wording.
  - `3bc7d9d` - `ScummVM`, archive-only, without claiming bare SCUMM,
    adventure genre, DOS, Windows, GOG, OpenBOR, or arcade wording.
  - `6b9a69e` - `OpenBOR` / `Open BOR`, archive-only, without claiming bare
    BOR, Beats of Rage, beat-em-up/brawler genre, launcher, DOS, Windows,
    GOG, ScummVM, Big Fish, or arcade wording.
  - `f47bf6e` - `Big Fish Games` / `BigFish Games` / `BigFishGames`,
    archive-only logo shelf, without claiming bare fish/fishing, hidden-object
    genre, casual games, launcher/store, or adjacent runtime buckets.
- Big Fish Games final verification passed: focused Jest coverage passed
  5 suites / 1,303 tests; `npm run audit:big-fish-media` found 285 clear-logo
  archive files with zero resolver mismatches; `npm run build:frontend` passed;
  `npm run smoke:gateway:no-start` was GREEN; `git diff --check` and staged
  diff checks passed.
- Because `.gitignore` explicitly says production `frontend/dist` must travel
  with the golden drive, the generated frontend build artifacts were committed
  separately after the platform source/test commits. Local commit `fc767ca`
  (`Refresh frontend dist build artifacts`) contains only the regenerated
  `frontend/dist` hash rotation. `npm run smoke:gateway:no-start` was GREEN
  after that commit.
- Current remaining cleanup recommendations, not yet executed:
  1. Restore the deleted standard docs:
     `CODE_STANDARD.md` and `CODEBASE_HUMAN_INDEXING_STANDARD.md`.
  2. Classify unrelated backend/Dewey/voice/runtime source changes before
     staging or reverting anything.
  3. Decide whether new `frontend/public` assets and `frontend/src/fonts.css`
     are intentional UI asset work or generated noise.
  4. Decide what to do with generated/untracked Dewey indexes, `gateway/data/`,
     and new index-building scripts.
  5. Restore NotebookLM auth and write the State of the Union / Master Project
     Log back to the Second Brain.
- Current worktree remains intentionally dirty outside the completed commits:
  deleted standard docs, modified backend/Dewey/voice/runtime files, generated
  Dewey/library data, temp/tool/audit folders, public/font/icon additions, and
  local log changes. No push, deployment, Supabase change, migration, production
  sync, or generated Dewey index rebuild was performed in this pass.

### 2026-06-29 - Correction Briefing Reconciliation
- Received and reviewed Antigravity's June 28 correction briefing. It corrected
  the prior housekeeping framing: many dirty files are completed, verified
  Dewey/gallery/voice/tooling work from earlier June sessions, not stale or
  experimental changes.
- Verified the current remote truth locally: `origin` points to
  `https://github.com/ggarcade/Arcade-Assistant-Basement-Build.git`. Legacy
  `ggarcadeV4` remotes still exist under other remote names, but `origin` is the
  current Arcade Assistant Basement Build remote.
- Verified current branch is still `chore/golden-prep-2026-06`, not `master`.
  The PSP/runtime/dist checkpoint commits are currently on that branch. Any
  master sync remains a separate branch/merge/push decision.
- Re-ran `nlm notebook list`; NotebookLM auth is still failing now with
  `RPC Error 16: Authentication expired`, followed by a Windows console
  UnicodeEncodeError. The briefing's note that auth was fixed on June 24 is not
  true for the current local session state.
- Updated cleanup stance:
  - Do not restore `CODE_STANDARD.md` or
    `CODEBASE_HUMAN_INDEXING_STANDARD.md` without owner confirmation.
  - Treat the listed backend Dewey/gallery files, gateway wiring, speech files,
    production assets, and tooling as intentional work pending organized commits.
  - Keep session artifacts out of commits.
- Important GitHub-size constraint found during reconciliation: the untracked
  generated indexes include `gateway/data/dewey_art_index.json` at about
  145 MB and `backend/data/dewey_library_index_v1.json` at about 585 MB. Normal
  GitHub pushes reject files over 100 MB unless Git LFS or another artifact
  strategy is used. Do not blindly commit those JSON artifacts to normal Git.

### 2026-06-29 - Correction Briefing Follow-Through
- Reconciled the correction briefing against the live worktree and fixed the
  stale validation state before committing. The briefing's "all green" claim was
  not true in the current checkout at first: focused backend media intent tests
  and frontend layout/drawer contract tests were failing.
- Fixed the backend Dewey intent classifier so media-only follow-ups such as
  "I would like to see the cabinet" inherit the active subject when the current
  turn contains only generic media wording.
- Fixed the Dewey gallery CSS contract so the lightbox sizes to each asset with
  contained image/video media, and removed the Vicky floating chat FAB while
  keeping the drawer body height bounded below the readiness card.
- Re-ran focused verification after the fixes:
  - `python -m pytest backend/tests/test_dewey_historian_prompt.py
    backend/tests/test_dewey_media_intent.py backend/tests/test_dewey_router.py
    backend/tests/test_dewey_subject_lifecycle.py
    backend/tests/test_dewey_vision_service.py` passed: 148 tests.
  - `npm test -- --runInBand --silent gateway/tests/title_resolution.spec.js
    gateway/tests/audio_ws.spec.js
    tests/frontend/deweyImagePreviewLayoutContracts.test.js
    tests/frontend/sharedVoiceTimeoutContracts.test.js
    tests/frontend/vickyChatDrawerContracts.test.js` passed: 5 suites / 16
    tests.
- Created local checkpoint commits on `chore/golden-prep-2026-06`:
  - `7c49594` - `Checkpoint Dewey gallery hybrid search wiring`.
  - `a60ebad` - `Checkpoint speech Electron migration`.
  - `d509172` - `Add production frontend assets`.
  - `4c1f44e` - `Add Dewey tooling scripts`.
- Removed only the session-artifact paths named in the correction briefing after
  verifying each resolved path stayed inside the workspace: `%TEMP%`,
  `.playwright-mcp`, `CLAUDE_CODE_DEWEY_PREAUDIT.md`,
  `CLAUDE_CODE_STARTUP_GATE_FIX.md`, `DEWEY_SUBJECT_FIX_PLAN.md`,
  `GROK_HANDOFF_2026-06-18.md`, `LAUNCHBOX_DATA_ACCESS_RESEARCH.md`, and
  `mcps`.
- Left generated JSON indexes uncommitted because two exceed GitHub's normal
  100 MB file limit (`gateway/data/dewey_art_index.json` and
  `backend/data/dewey_library_index_v1.json`). Those need a Git LFS or artifact
  storage decision before they can be synced safely.
- Left deleted `CODE_STANDARD.md` and `CODEBASE_HUMAN_INDEXING_STANDARD.md`
  unstaged per the correction briefing's owner-confirmation warning. `CODE_STANDARD.md`
  was still read from `HEAD` before code changes.
- No push, deployment, Supabase change, migration, production sync, NotebookLM
  write-back, generated index rebuild, or branch switch was performed.

### 2026-06-29 - DoIT Completion Hygiene Start
- Began the final DoIT completion hygiene pass from the approved plan. NotebookLM
  write-back was explicitly skipped for this pass and left for later auth repair.
- Restored `CODE_STANDARD.md` and `CODEBASE_HUMAN_INDEXING_STANDARD.md` from
  `HEAD`; the restoration resolved the pending deletions without producing a
  source diff because the files now match the branch copy exactly.
- Cleaned the malformed NUL-interleaved `.gitignore` entry for
  `gateway/data/dewey_art_index.json` and replaced it with readable generated
  Dewey index rules.
- Confirmed generated index sizes before choosing the local/generated policy:
  `gateway/data/dewey_art_index.json` is about 152 MB,
  `backend/data/dewey_library_index_v1.json` is about 613 MB, and
  `backend/data/dewey_library_index_nes_v1.json` is about 49 MB. The first two
  exceed GitHub's normal 100 MB blob limit, so the generated JSON indexes remain
  local artifacts unless Git LFS or another artifact-storage policy is approved.

### 2026-07-04 - Doc Clone Readiness Task 0
- Completed the Doc-only clone-readiness hardening pass. Backed up the touched
  Doc files first at `logs/doc-task0-backup-20260704-164354`.
- `backend/services/doc_service.py` now loads the repo Doc prompt without
  requiring `AA_DRIVE_ROOT` at import time, then adds the drive-root prompt
  candidate only when configured.
- `backend/routers/health.py` now uses runtime-relative labels for Doc
  dependency-check paths when a drive root is available. The two Doc write
  routes remain guarded by `_require_mutation_headers` and `reject_voice_write`.
- `backend/tests/test_doc_constitution.py` gained clone-readiness regressions
  for prompt loading without `AA_DRIVE_ROOT` and relative dependency paths.
- Evidence note updated in `docs/audits/panels/doc-v1-evidence.md`. No prompt
  duplicate was added because the requested VOICE SAFETY block already existed.
- Verification passed: `python -m py_compile backend/services/doc_service.py
  backend/routers/health.py backend/tests/test_doc_constitution.py` and
  `python -m pytest backend/tests/test_doc_constitution.py -v` (36 passed, 23
  existing Pydantic deprecation warnings).
- Session handoff: Doc Task 0 is limited to clone-safe prompt loading and
  clone-safe health dependency path labels. No other panel code, frontend UI,
  package files, `.env`, `clean_for_clone.bat`, `drive_root.py`, Supabase
  schema, migrations, commits, pushes, or deployments were touched.

### 2026-07-16 - Controller Chuck to MAME Gamepad Sync Repair
- Investigated a cabinet-side mismatch where Controller Chuck and the learn
  wizard could save `controls.json` and regenerate `Emulators\MAME\cfg\default.cfg`,
  but LaunchBox arcade flow was using `Emulators\MAME Gamepad`, leaving the
  cabinet-facing `default.cfg` stale.
- Confirmed live root cause on `W:\`: both legacy Chuck save lanes
  (`backend/routers/controller.py` and `backend/routers/wizard_mapping.py`)
  hard-coded only `Emulators\MAME\cfg\default.cfg`, while LaunchBox emulator
  metadata still points arcade play to `..\Emulators\MAME Gamepad\mame.exe`.
- Added `backend/services/mame_config_targets.py` so Chuck's MAME sync writes
  every installed MAME lane in lockstep. Updated:
  `backend/routers/controller.py`,
  `backend/routers/wizard_mapping.py`,
  `backend/tests/test_controller_mapping_reset_identity.py`, and
  `backend/tests/test_wizard_mapping_gamepad.py`.
- Verified focused regression coverage:
  `.\.venv\Scripts\python.exe -m pytest backend\tests\test_controller_mapping_reset_identity.py backend\tests\test_wizard_mapping_gamepad.py`
  passed on July 16, 2026 with 15 tests green.
- Live cabinet persistence fix applied:
  `W:\Emulators\MAME\mame.ini` and
  `W:\Emulators\MAME Gamepad\mame.ini`
  now both have `writeconfig               1`, so manual in-MAME input changes
  can persist instead of being discarded.
- Live cabinet configs were regenerated from current `W:\config\mappings\controls.json`
  into both:
  `W:\Emulators\MAME\cfg\default.cfg` and
  `W:\Emulators\MAME Gamepad\cfg\default.cfg`.
  Verified after sync that both files hash-identical on July 16, 2026.
- Operational note for the next handoff: the repo code is fixed for future
  Chuck saves, but the currently running backend process will not use the new
  dual-write helper until the next backend restart.

## 2026-07-20 - Natural Fit, LEDBlinky Round 2, Voice Recovery, Chuck/Wizard Repairs, and Factory Seal

**Net Progress:** This was a major cabinet-readiness day. The team completed
the first two major LEDBlinky product rounds, restored the scoped gateway
authentication needed by persona chat/STT/TTS, repaired Controller Chuck's AI
provider and physical encoder awareness, restored the Console Wizard device
scan contract, and reconstructed the factory seal plus scoped cabinet
provisioning system. The branch ended clean at `5075fad0`; all work was
committed locally on `v2-clean`, nothing was pushed, and no factory seal was run
against the live `W:` golden source.

### Work Completed Today

#### 1. LEDBlinky cabinet truth and Natural Fit

- Updated the LEDBlinky panel to initialize from the cabinet's actual two-player
  channel map instead of presenting an incomplete one-player assumption
  (`dd84fdb0`). The wired channel map remains the source of physical layout
  truth.
- Authored and refined the Natural Fit product rules: explicit operator intent
  outranks inferred plans, no uncontrolled cascades are allowed, lighting and
  controller concerns remain separated, and physical confirmation remains the
  final authority.
- Implemented Natural Fit across the LED router, cabinet bindings, controller
  baseline/cascade services, the LEDBlinky UI, and focused backend/frontend
  tests (`cef13e1c`, 39 files, 2,125 insertions). Claude independently reviewed
  that implementation before committing it.
- Added the first deterministic RetroArch-Arcade lane for Controller Chuck,
  including stable gamepad pinning and focused adapter/lane coverage
  (`e72b6458`).

#### 2. LEDBlinky Round 2 - conversational control and permanence

- Completed profile-scoped per-game lighting so Bobby, Sarah, or another active
  profile can retain an independent arrangement for the same ROM.
- Added the design-permanence bridge that publishes confirmed per-button designs
  into managed LEDBlinky vendor control groups while preserving commercial
  LEDBlinky as the physical-output authority.
- Added the MAME and OTHER vendor lanes, ownership refusal, exact managed
  snapshots, backup/readback/rollback behavior, and strict transactional audit
  support.
- Added console platform schemes using managed per-ROM groups under OTHER rather
  than one global default. Per-game profile arrangements outrank platform
  schemes, which outrank Natural Fit.
- Added game/profile/Natural Fit/player-count context to Blinky chat, suggestion
  chips, descriptive result banners, and the composite technician playbook.
- Preserved preview-then-confirm and voice-origin fail-closed rules for every
  persistent mutation.
- The reviewed Round 2 implementation was committed as `a18e8ff7` (20 files,
  2,494 insertions, 212 deletions), followed by the production frontend rebuild
  `2e6d214b`.
- Physical LED color correctness, real LEDBlinky schema acceptance, and visible
  stop behavior remain operator validation items; software tests cannot claim
  those physical outcomes.

#### 3. Persona voice and gateway scoped-auth recovery

- Isolated the persona voice failure to the gateway authentication lanes rather
  than TTS synthesis or the persona brains: typed backend chat and direct audio
  synthesis were healthy, while `/ws/audio` and `/api/ai/chat` were rejecting
  requests before they reached the AI.
- Removed the old runtime dependency on a customer-side Supabase service-role
  key from the gateway chat/STT/TTS path. Restored scoped publishable-key plus
  device-token authentication through the machine-bound vault wrapper.
- Updated the Anthropic, Gemini, OpenAI, STT, AI health, LaunchBox AI, panel
  resolver, startup, and gateway launch paths without creating a general gateway
  redesign.
- Claude independently reviewed and committed the scoped-auth restoration as
  `d74c44ca` (14 files, 114 insertions, 167 deletions). This is the shared
  foundation for microphone and spoken-response testing across all nine
  personas.

#### 4. Controller Chuck provider and physical topology recovery

- Restored Chuck's provider resolution and live-board awareness so he can
  describe the installed PactoTech board rather than claim that no controller
  hardware is known (`758a403d`, 10 files, 660 insertions).
- Made the canonical encoder detector separate same-VID/PID XInput devices by
  physical USB container. A spare gamepad can no longer be merged into the
  cabinet encoder record (`0b43f4b7`). The captured basement fixture is locked
  as one authoritative PactoTech 2000T.
- Generalized the Sonnet 5 temperature compatibility rule to the dated model
  family while leaving other Anthropic models unchanged (`21be3adf`).
- Replaced Chuck's duplicate Pacto topology logic with a compatibility twin that
  delegates to the canonical detector (`fa324450`). Focused tests cover a Pacto
  board plus a separate same-VID/PID gamepad, two standalone pads, the basement
  fixture, and exact equality with canonical output.

#### 5. Console Wizard route repair

- Restored the current Console Wizard device-scan route and its response contract
  (`c2b02c86`, 2 files, 328 insertions). This removed the observed frontend 404
  without changing shared gateway architecture or unrelated Wizard behavior.

#### 6. Factory Seal Phase 1 - safe clone sealing and offline runtime

- Replaced the destructive clone-cleanup batch logic with a testable Python seal
  engine while retaining `clean_for_clone.bat` as the operator wrapper.
- Added refusal rules for the live source, equal/nested/unresolved roots,
  missing or mismatched source markers, and report paths inside the target.
- Made all credential and runtime blockers execute before mutation. Service-role
  material, credential backups, unreadable vaults, and missing required assets
  now abort the seal before deletion.
- Added the exact `DELETE SCOREKEEPER` confirmation gate. Missing confirmation
  aborts the entire seal without partially cleaning the target.
- Added identity, cabinet, hardware, proof, mapping, handoff, log, cache, audit,
  controller, MAME, Wizard, Git, and internal-document cleanup according to the
  clone protocol.
- Added donor LaunchBox and LEDBlinky license removal while preserving vendor
  binaries, configuration, and generic license/EULA files.
- Added the hash-backed preservation manifest for the prebuilt frontend,
  Electron, complete frontend dependencies, root gateway dependencies, future
  gateway dependencies, drive manifest, encoder catalogs, Dewey indexes,
  prompts, and warm LaunchBox cache.
- Removed the nonportable cloned virtual environment and added an exact offline
  Python wheelhouse workflow. Backend startup now installs with `--no-index`
  only and writes its real log to `<drive>\.aa\logs\backend.log`.
- Added `sealed` and `provisioned` preflight stages plus failure/rollback
  evidence and operator-selected reports outside the target.
- Committed Phase 1 as `aad1b980` (`fix(clone): reconstruct factory seal and
  offline runtime`; 10 files, 1,814 insertions, 712 deletions).

#### 7. Factory Seal Phase 2 - scoped factory-bench provisioning

- Replaced customer-side service-role provisioning with two explicit roles:
  factory-station credential issuance and final-cabinet installation/verification.
- Added UUIDv4 plus cryptographically random device-token issuance. Only the
  SHA-256 token hash is stored remotely; the plaintext token is displayed once
  for secure transfer and is never written to reports.
- Added the Supabase factory issuance migration. The function is security
  invoker, revokes execution from PUBLIC/anon/authenticated, grants only
  service_role, upserts the cabinet, revokes the previous credential, inserts
  the new scoped hash, and returns identifiers/scopes only.
- Added target-side non-echoing installation. The same UUID is written
  atomically to `.env`, drive-root `.aa/device_id.txt`, and the cabinet manifest.
  The token, Supabase URL, and publishable key are stored in a machine-bound
  DPAPI vault; legacy `AA_SERVICE_TOKEN` stays absent.
- Corrected vault helpers to derive the real `AA_DRIVE_ROOT` instead of assuming
  `A:`. Normal startup now requires a bench-provisioned, internally consistent
  identity; direct development bootstrap retains its explicit generation mode.
- Removed backend admin upsert/heartbeat behavior. Registration, status, and
  heartbeat now use the scoped cabinet API.
- Repaired the shared Edge Function auth contract so device tokens are hashed,
  checked for revocation/expiry/scope, and never fall back to device-ID-only
  authentication after a scoped credential failure.
- Generated and hash-recorded 71 offline Python artifacts (about 22.84 MB), then
  proved a clean offline installation with networking disabled.
- Committed Phase 2 as `5075fad0` (`fix(provisioning): replace service-role flow
  with scoped bench provisioning`; 97 files, 1,534 text insertions, 1,041 text
  deletions, 71 binary runtime artifacts).

### Verification Completed

- Focused factory seal, preflight, cabinet identity, registration, startup, and
  auth Python suites: 43 passed.
- Clone safety and gateway scoped-auth Jest suites: 6 passed across 2 suites.
- Natural Fit, LEDBlinky Round 2, Chuck topology/provider, and Wizard route work
  received focused regression coverage in their respective reviewed commits.
- Offline Python runtime verification: passed.
- Clean offline Python installation from the wheelhouse with no network
  fallback: passed.
- Vite production build: passed, 230 modules transformed.
- PowerShell parser checks, Python compilation, `git diff --check`, protected
  file checks, and final secret scan: passed.
- The secret scanner found only the deliberate `AA_SERVICE_TOKEN=old` fixture
  used to prove legacy-token removal; no real privileged credential was staged.
- End-of-session Git state before this log entry: clean `v2-clean` at
  `5075fad0`; no push, deployment, Supabase mutation, final-cabinet provisioning,
  or destructive operation against `W:` occurred.

### Plan for 2026-07-21 - Close Every Deferred Gate

The order below is intentional: physical evidence first, then privileged cloud
setup, then a disposable clone rehearsal, and only afterward lower-risk release
riders.

#### Priority 1 - Greg's live cabinet validation

1. Restart the complete current stack and confirm the production launcher reaches
   `/assistants` without the prior white-screen/startup refusal.
2. Exercise microphone -> STT -> persona chat -> streamed response -> TTS/audio
   for all nine personas. Record the exact failing request/log if any persona does
   not complete the full loop; silent success is not acceptable.
3. Validate LEDBlinky on real hardware:
   - correct two-player channel map;
   - correct game-specific colors from LaunchBox and LoRa-launched games;
   - confirmed Remember Game permanence under MAME and OTHER;
   - profile isolation and one console platform scheme;
   - Natural Fit precedence and explicit-arrangement precedence;
   - stop-effects/idempotent stop;
   - no LEDBlinky modal/schema rejection and a clean vendor log.
4. Validate Chuck on the basement hardware:
   - provider resolves;
   - PactoTech 2000T is identified authoritatively;
   - a separate same-VID/PID gamepad stays separate;
   - readiness, proof, preview/confirm/apply, backup/readback/audit, and
     RetroArch-Arcade pinning complete end to end.
5. Validate Console Wizard device scan, controller list, typed chat, microphone,
   and its current configuration flows.
6. Run the Dewey handoff proof through navigation and target consumption, with
   the destination visibly surfacing the exact summary and structured context.

#### Priority 2 - Supabase factory-function verification

1. Install or make available the Supabase CLI and Deno on the secured factory
   station, not on a customer cabinet.
2. Compile/lint the new migration and shared Edge auth code.
3. Apply the factory issuance migration through the approved Supabase workflow.
4. Prove PUBLIC, anon, and authenticated cannot execute the function and only
   service_role can execute it.
5. Issue one test cabinet UUID/token, prove only a 64-character SHA-256 hash was
   stored, and prove the plaintext token exists only at the one-time transfer
   boundary.
6. Verify incorrect, revoked, expired, mismatched, and insufficient-scope
   credentials all fail loudly.

#### Priority 3 - Blank-target Phase 3 rehearsal

1. Obtain Claude's independent review of `aad1b980` and `5075fad0` before using
   them for a factory rehearsal.
2. Create a disposable blank target clone; never use the live `W:` source as the
   seal target.
3. Create and verify its source marker, select an external report directory,
   run the seal, and pass the `sealed` preflight.
4. Install the sealed clone on the intended final cabinet PC and use the
   non-echoing bench-provisioning prompt with the issued UUID/token.
5. Prove `.env`, `.aa/device_id.txt`, and the cabinet manifest contain the same
   UUID; prove the DPAPI vault is readable only on the provisioned machine.
6. Prove scoped cabinet API status and heartbeat succeed, while revoked or
   mismatched credentials fail.
7. Activate newly purchased LaunchBox and LEDBlinky seats. Prove both license
   artifacts exist and their hashes differ from the donor licenses removed by
   the seal.
8. Pass `provisioned` preflight and perform two complete zero-download boots of
   backend, vault-wrapped gateway, Electron, and the prebuilt frontend.
9. Preserve the external seal/provisioning reports and all removed/preserved
   hash evidence for the release-candidate record.

#### Priority 4 - Remaining release riders and regression debt

1. Repair and verify the deferred `/api/local/profile/active-actor` contract.
2. Align the hotkey ping with the required JSON response contract.
3. Correct StartupGate timing/error classification using evidence from the two
   zero-download boots.
4. Consolidate the remaining model fallback behavior without disturbing the
   now-working provider paths.
5. Investigate the known unrelated `test_preflight_appliance.py` baseline
   failures (last observation: 9 failed, 12 passed) and repair only convicted
   current contracts.
6. Revisit the previously deferred unused cabinet-exclusions 404 only if the
   current Wizard UI actually calls it and produces an operator-visible failure.
7. Run the full release regression matrix, Vite build, final secret scan, clean
   worktree check, and generate a new release-candidate report.

#### Priority 5 - Final physical acceptance

- Complete Greg's release pass for lighting, controls, voice, launching, media
  capture, calibration, handoff visibility, and Doc readiness.
- Record physical evidence honestly. Software checks may prove contracts and
  transactions, but they must not be used to claim that real LEDs illuminated,
  real controls moved the intended game actions, or cabinet audio was audible.
- Push or distribution remains a separate explicit owner decision after the
  reviewed rehearsal and physical acceptance are complete.

## 2026-07-22 - Controller Wizard Cemu Recovery and Physical-Test Handoff

### Session Outcome

Controller Wizard's Cemu lane is now software-complete enough for a real-cabinet
acceptance pass. The key cabinet-specific defect was proven read-only before any
live configuration was touched: the PactoTech board owns XInput slot 0, while
the separate Controller Wizard gamepad is the live XInput device in slot 1.
Cemu's existing `controller0.xml` still targeted UUID 0, so the GUI could not
truthfully promise that its saved 8BitDo arrangement controlled the device Cemu
would actually load.

The repair remains deliberately uncommitted for review and physical acceptance.
No live Cemu configuration was applied during this software pass.

### Implementation Completed

- Replaced the Cemu drawer's browser-side XML scraping and inferred button
  numbers with backend-owned intent derived from the active Arcade Assistant
  user profile and its saved 8BitDo Ultimate mapping.
- Made the live device scan authoritative for Cemu's physical binding. The
  cabinet proof resolves the Wizard-owned gamepad as XInput UUID `1`, slot 1,
  display name `Controller 2`; PactoTech remains Chuck-owned and non-selectable.
- Corrected the native Cemu 1.26.2 control contract using the installed
  vendor-generated `controller1.xml` as evidence:
  - mapping IDs 1-10 and 12-25;
  - mapping ID 11 reserved for Home/Guide and not claimed by Wizard;
  - all 24 face, shoulder, trigger, D-pad, stick, and stick-click controls;
  - Cemu-native XInput button/axis identifiers instead of browser indices.
- Added a deterministic migration for the old contiguous 1-24 profile shape:
  the obsolete ID-11 entry becomes the required ID-25 RightStickRight entry,
  preserving the XML structure while producing the vendor-correct schema.
- Made preview fail closed when the controller is disconnected, outside XInput
  slots 0-3, backed only by saved preferences, incomplete, non-XInput, stale, or
  bound differently from the reviewed fingerprint.
- Added detection and visible reporting for per-game Cemu controller overrides
  that can supersede the global `controller0.xml` profile.
- Shortened Cemu backup and metadata artifact names so ordinary Windows
  `MAX_PATH` limits cannot create partial/orphan backup pairs.
- Made backup creation all-or-nothing and made Apply/Restore transactional:
  backup -> sibling temp -> atomic replace -> byte/hash/parse readback -> strict
  audit, with original-byte rollback after replace, readback, or audit failure.
- Added a first-Apply migration for the exact stale Wizard bookkeeping nodes in
  Cemu `settings.xml`. It preserves unrelated bytes and XML layout, creates a
  separate migration backup outside the selectable controller-backup inventory,
  and rolls both `settings.xml` and `controller0.xml` back if any transaction
  stage fails.
- Updated the Cemu UI to show the active Wizard profile, physical controller,
  resolved XInput slot, 24-control coverage, fail-loud blockers, and per-game
  override warnings. Apply remains preview/preflight/arm/confirm gated.

### Verification Evidence

- Full Cemu backend sweep: 504 passed. After adding the final settings-cleanup
  route assertion, the complete Apply route file passed 59/59.
- Non-Cemu shared Controller Wizard backend regression: 89 passed.
- Controller Wizard frontend regression: 174 passed across 18 suites.
- Vite production build: passed; 230 modules transformed.
- `git diff --check`: passed. Reported messages were existing Windows LF/CRLF
  conversion warnings, not whitespace errors.
- Live read-only cabinet proof:
  - PactoTech XInput slot 0: Chuck-owned;
  - separate gamepad XInput slot 1: Wizard-owned;
  - active saved profile: `fergdaddy` / `8bitdo_ultimate`;
  - generated binding: UUID 1 / Controller 2;
  - native mapping coverage: 24/24;
  - generated XML parse validation: passed;
  - per-game controller overrides: none found;
  - renderer warnings: none.
- The live proposal contains the correct IDs 1-10 and 12-25 and requires 27
  changes from the stale profile, including device binding and schema repair.
- `Cemu.exe` was not running at handoff. Production files were read only:
  `controller0.xml` retained its 2026-07-05 timestamp and `settings.xml`
  retained its 2026-07-06 timestamp.

### Physical Acceptance Checklist - Greg's Next Basement Pass

1. Start Arcade Assistant through the normal production launcher and open
   Controller Wizard without a visible error or new browser/backend exception.
2. Confirm the panel identifies PactoTech as Chuck-owned and the separate
   gamepad as Wizard-owned.
3. Open the Cemu lane and verify it visibly reports:
   - active 8BitDo Ultimate profile;
   - connected physical controller;
   - XInput slot 1 / Controller 2;
   - native controls verified 24/24;
   - no unexplained per-game override.
4. Run Preview -> Prepare rollback backup -> Generate proposed diff -> Run
   preflight. Confirm every step is read-only until the arm/Apply action.
5. Close Cemu, arm Apply, and confirm the transaction. Preserve the displayed
   backup and audit references.
6. Launch Cemu and inspect Input Settings. Test every face button, shoulder,
   trigger, D-pad direction, stick direction, stick-click, Start, and Select.
7. Launch one Wii U game and prove those controls work in actual gameplay.
8. Exit Cemu and verify it did not rewrite the profile unexpectedly or display
   a modal/profile error.
9. Exercise Restore and prove the selected original backup is restored with a
   retained pre-restore backup and successful audit evidence.
10. Record the exact request, response, browser error, and backend log lines if
    any step fails. Do not accept a success banner without physical behavior.

### Tomorrow's Ordered Continuation

1. Close the Cemu physical acceptance checklist above. If it passes, Controller
   Wizard can be treated as release-candidate quality for the Cemu lane.
2. Recheck Atari 2600/RetroArch and then sample every other emulator lane Wizard
   promises to configure. Each sample must prove preview, apply, real gameplay,
   backup/readback/audit, and restore--not merely a 200 response.
3. Complete the nine-persona microphone -> STT -> streamed AI -> TTS/audio pass,
   capturing any exact failure instead of treating silent output as success.
4. Complete LEDBlinky physical color, Remember Game, Natural Fit precedence,
   platform-scheme, LaunchBox/LoRa lifecycle, and stop-effects validation.
5. Complete Chuck's basement PactoTech readiness/proof/configuration pass while
   keeping the separate gamepad in Wizard ownership.
6. Repeat the Dewey write -> 2xx -> navigate -> exact handoff summary/context
   surface proof for Wizard and at least one additional target.
7. Resume the factory-seal/scoped-provisioning rehearsal only after the current
   golden cabinet passes the panel-level physical checks. The disposable clone
   must prove canonical `.aa` identity, per-cabinet licenses, and two complete
   zero-download boots before duplication is called ready.
8. Finish the deferred release riders from the prior entry: active-actor route,
   JSON hotkey ping, StartupGate classification, model-fallback consolidation,
   current preflight debt, full release regression, secret scan, and a fresh
   release-candidate report.

### State at Handoff

- Branch: `v2-clean`.
- Cemu recovery and the broader in-progress Wizard work remain uncommitted.
- The existing user-owned rolling-log and earlier Wizard/RetroArch changes were
  preserved; no unrelated file was reverted or committed.
- No production Cemu file, game profile, emulator process, cloud resource, or
  cabinet credential was mutated by this final software verification pass.
- The immediate decision point is physical evidence from Greg's basement test,
  not additional speculative Cemu code changes.

## 2026-07-24 - Reliable Blinky Preview Cards

- Replaced prose-parsed Blinky mutation proposals with validated structured
  preview actions and visible structured error cards.
- Added the pinned, persistent preview lifecycle with transcript copies,
  expiration/refresh, accessible announcements, normalized failures, and
  cross-window active-preview synchronization.
- Bound profile/channel Apply to ten-minute, single-use server preview tokens
  and the exact reviewed content; stale, replayed, expired, and restart-invalid
  tokens return 409.
- Made Apply explicitly non-dry-run, captured Remember Game preview inputs, and
  retained a visible blocked result for Neo Geo/MAME bulk platform requests.
- Verification: 81 focused backend tests, 27 frontend tests, 14 relevant gateway
  tests, Python compile, diff check, and production frontend build passed.
- No cabinet/config write or physical LED action was run. Preview-only cabinet
  visibility testing remains the next acceptance step.
- Work remains uncommitted on `v2-clean`; no sync to divergent `master` was
  attempted. NotebookLM/Scout/repomix were unavailable.

## 2026-07-24 - Truthful Neo Geo 4/5/6/8 Mapping Repair

- Added and deployed the server-owned
  `led.natural_fit.collection.apply` / `neo_geo_mvs_4568` preview lane.
- Live replay now deterministically returns the Natural Fit preview contract,
  never the old platform scheme, a roll call, direct Apply, or a success claim.
- The catalog resolves 138 eligible two-player Neo Geo MVS games and previews
  MAME buttons 1/2/3/4 -> physical buttons 4/5/6/8 with
  Red/Yellow/Green/Blue LED groups.
- The live preview is safely blocked on missing `cabinet_bindings.json`, reports
  zero target files, and keeps Apply disabled. No production mapping or physical
  LED action was executed.
- Preview/apply now revalidates cabinet, catalog, source, controller, LED,
  Natural Fit state, commercial controls XML, and all managed per-ROM targets;
  existing backup/readback/rollback/audit gates remain mandatory.
- Gateway speaking effects now require a fresh commercial LEDBlinky 2xx for
  every start/clear. The retired shim is not used and failures are visible.
- Contract-version blocking, pinned/persistent cards, refresh/expiry, transcript
  mirrors, normalized failures, and strict preview-token Apply are deployed in
  the rebuilt Electron app.
- Verification: 88 backend tests, 7 frontend lifecycle/persistence tests, 2
  gateway speaking tests, 230-module production build, compile/diff check, and
  Security Judge approval.
- Backend, gateway, and Electron were restarted successfully. Automated visual
  capture of the card was blocked by Windows Graphics Capture error 0x80004002;
  manual observation after the marry pass remains open.
- Branch remains `v2-clean` with preserved uncommitted work; no commit/push to
  divergent `master` was attempted. NotebookLM/Scout/repomix remained
  unavailable.

## 2026-07-24 - Truthful Blinky Status and Recovery Repair

- Neo Geo status/history and affirmative configuration requests now bypass
  Gemini: history reads authoritative Natural Fit state, while affirmative
  wording returns the exact server-owned `neo_geo_mvs_4568` preview.
- Status truth uses `neo_geo_enabled`, separates transactional and physical
  verification, and never creates an action card when status cannot be read.
- Empty Natural Fit preview payloads normalize safely; ROM injection, extra
  fields, wrong presets, and direct Apply remain blocked.
- Stable `cabinet_binding_missing` / `cabinet_binding_not_ready` codes drive an
  `OPEN NATURAL FIT` recovery button that navigates without starting marry or
  clearing the pinned preview.
- The Natural Fit tab now reports the 138-game preset and clearly orders marry
  proof, Chuck reconciliation, and Blinky Refresh Preview.
- Verification passed: 94 backend tests, 23 frontend tests, production build,
  compilation, diff check, and Security Judge approval.
- Backend and Electron were restarted; gateway remained healthy and unchanged.
  Live preview-only replay confirmed contract version 1, 138 matches, blocked
  missing evidence, zero targets/writes, `neo_geo_enabled: false`,
  `applied_count: 0`, and marry `not_started`.
- No Apply, marry-start, configuration write, or physical LED action occurred.
  Branch remains dirty `v2-clean`; no commit/push was attempted. NotebookLM and
  repomix remain unavailable.

## 2026-07-25 - LEDBlinky Shared Legend + Missile Command Physical Gate

- Repaired the real LEDBlinky/Chuck join instead of adding persona behavior:
  15 of 16 P1/P2 JOYCODE entries in `LEDBlinkyInputMap.xml` now agree with the
  active Chuck MAME profile, and `Settings.ini:MameControllerFile` points to
  that resolved profile. The transaction was backed up, audited, read back, and
  followed by an exact-path commercial LEDBlinky restart.
- Greg's physical Command 15 checkpoint now shows classic Missile Command
  buttons 1/2/3 plus a white trackball. The trackball white flickers slightly;
  this is unresolved and is not marked fully verified.
- Implemented binding version-2 readiness, semantic InputMap provenance, the
  server-owned `missile_command_568` Natural Fit preset, both-player logical
  1/2/3 -> physical 5/6/8 plans, stock action/color lookup, trackball
  preservation, full drift binding, deterministic LEDBlinky restart, guarded
  Restore Classic, and the operator-driven Natural Fit UI.
- Live state is fail-closed: shared legend ready, zero semantic mismatches, one
  installed Missile match, but `cabinet_bindings.json` is absent. Therefore the
  Missile preset reports `cabinet_binding_missing`, Apply is disabled, and no
  5/6/8 comfort file/group has been written. Neo Geo's 138-game preset remains
  unapplied behind the same physical-evidence gate.
- Verification passed: 57 focused backend tests, 27 frontend tests, production
  build, live HTTP status, and diff check.
- Resume with: output-first calibration proof (including observation of the
  trackball flicker), no-skip P1/P2 marry, Chuck reconciliation, refreshed
  Missile preview, explicit Apply, both-player launch/relaunch proof, Restore
  Classic proof, then final reapply.
- Branch remains dirty `v2-clean` with a mixed preserved working tree. No
  blanket commit or push to divergent `master` was attempted.

## 2026-07-26 - Arcade Assistant Startup Stabilization

- Paused LED Blinky work and repaired the cabinet boot path first.
- Proved the LED-first symptom was a stale Electron singleton preserving its
  last URL, not the React default. Fresh and duplicate launches now converge on
  the nine-persona `/assistants` Home.
- Re-established deterministic startup order and readiness proof for the
  launcher agent, backend, gateway, Electron renderer, full backend readiness,
  and optional Dewey resolver warmup.
- Repeat launches now preserve healthy repo-owned services, reset the visible
  Electron route to Home, and produce a fresh ready marker.
- Reuse is fail-closed: exact listener/runner ancestry is required, and the
  gateway build header must match the hash in local `frontend/dist/index.html`.
- Fixed the Electron/gateway heartbeat contract and made logon waits safe in a
  non-interactive session.
- The administrator-owned scheduled task remains an inaccessible stale `A:`
  entry; a verified per-user startup fallback now invokes the current
  `W:\Arcade Assistant Local\start-aa.bat`.
- Cold start, repeat launch, quiet-running health, 7 Electron contracts, 6
  appliance contracts, syntax/parser checks, and diff validation passed.
- No LED Blinky code or hardware state was changed. The dirty `v2-clean`
  worktree remains preserved; no commit or push was attempted.

## 2026-07-26 - Stability-First Cross-Panel Recovery

- Preserved a verified source/dist recovery baseline before touching the mixed
  worktree: `W:\Arcade Assistant Recovery\source-baselines\20260726T164604Z`.
- Made ordinary TTS hardware-free by default; guarded both basic and advanced
  voice-lighting routes before hardware/parser initialization.
- Restored live System Health readiness/overview/diagnosis and profile
  current/primary/active-actor truth, including the legacy gateway paths.
- Repaired Gunner graceful device fallback and write guards, Dewey profile
  safety and voice/coach UI contracts, ScoreKeeper/Sam write safety, Vicky
  readiness, and LaunchBox header defaults.
- Kept Blinky to hygiene only: retired the old numeric-layout capability,
  corrected shared-legend routing, and preserved the one-surface design-first
  proposal lifecycle.
- Rebuilt and deployed local SPA build `99466174`; Electron now opens the
  nine-persona chooser. All eight primary panels cold-load without crashing.
- Live Blinky proof: painted P1 Button 1, captured it, scoped it to Metal Slug,
  saw `PROPOSED — NOT SAVED`, then cancelled back to Design. No speaking-light,
  LED run/clear, hardware timeout, page error, or durable write occurred.
- Critical tests are green (backend 112, gateway 22 plus final proxy 13,
  Blinky frontend 51, Dewey UI 41). Security Judge reports no blocker.
- Truthful residual state: LaunchBox's plugin bridge is offline, Gunner has no
  detected compatible light gun, and legacy test-contract drift remains.
  Product panels are stable enough for controlled work; missing hardware is
  not misreported as healthy.
- No commit, push, branch change, remote sync, Controller Check write, Chuck
  write, or new Blinky feature was performed.

## 2026-07-26 - LED Blinky Integrated Design Recovery

- Removed the late-night workbench/sidecar presentation from the active Blinky
  experience and restored one full-width cabinet visualizer with its palette
  directly below it.
- Preserved the existing cabinet-grounded paint -> Use with Blinky -> scope ->
  `PROPOSED — NOT SAVED` -> confirm/cancel lifecycle.
- Proposal review now locks every design and hardware-capable control; advanced
  and hardware-validation surfaces are unmounted by default.
- Fixed design-draft context freshness so chat always receives the latest
  captured paint state.
- Rebuilt and served SPA build `a627be7f`.
- Focused tests passed 46/46; production builds and diff validation passed.
- Live four-player acceptance fit in a 1080px viewport without page scrolling.
  Paint, proposal, cancel restoration, confirm, and reload persistence passed
  with zero related console or speaking-light errors.
- Full handoff: `logs/2026-07-26-led-blinky-integrated-design-recovery.md`.
- The dirty `v2-clean` tree and recovery baseline were preserved; no commit,
  push, branch change, remote sync, Chuck write, or Controller Check write was
  performed.

## 2026-07-27 - LED Blinky Durability, Effects, and Awareness

- Added installed commercial LEDBlinky effects to the one-surface design flow,
  including whole-design and grounded row/player/utility groups.
- Added safe on-screen Try plus reviewed, token-bound commercial publication
  for exact game/family scopes and the cabinet default.
- Commercial writes are cabinet-bound, source-hash checked, lock-protected,
  journaled, transactional, and re-grounded against LaunchBox and the cabinet
  legend before apply.
- Blinky now receives and accurately describes live PREVIEW, PROPOSED, and
  SAVED visualizer state, visible colors, 2P/4P layout, and effect assignments.
- Fixed a 4P-to-2P stale effect-group render crash, a late preview-restore race,
  cross-renderer preview replacement, and missing reviewed-preview gateway
  header forwarding.
- Live 1280x720 acceptance passed for paint -> effects -> Try -> Cancel, exact
  Metal Slug save/reload, cabinet-default save/reload, and persona awareness.
- Focused verification passed: 243 backend, 60 frontend, and 8 gateway tests
  (311 total), OS-temporary production build, and diff hygiene.
- SPA build `e9d92b2d` is live. Acceptance commercial artifacts were removed,
  and the original commercial XML/INI hashes were restored byte-for-byte.
- Four-player commercial publication remains intentionally fail-closed until
  real P3/P4 RGB channel bindings exist; physical Try remains on-screen only
  until rollback can be proven safe.
- Full handoff:
  `logs/2026-07-27-led-blinky-durability-effects-awareness.md`.
- The dirty `v2-clean` tree remains preserved; no commit, push, remote sync,
  Chuck write, Controller Check write, or other-panel feature change occurred.

## 2026-07-27 - LED Blinky Commercial Publication Recovery

- Preserved the pre-change source/live-bundle baseline at
  `C:\Users\Street Tekken Cade\AppData\Local\Temp\aa-led-phase2-baseline-20260727-104603`.
- Retired and explicitly cleared the blocked legacy
  `led.design.preference.apply` preview from Electron storage.
- Removed browser-local commercial Confirm; `SAVED` now requires a successful
  commercial publication result.
- Corrected canonical process truth and surfaced two non-running alternate
  installations while keeping `W:\LEDBlinky` authoritative.
- Added durable PID-bound activation receipts, per-application serialization,
  retry no-op/resume behavior, and post-publication Command 15 activation.
- Deployed SPA build `cfb0e184`, restarted the verified backend/Electron
  process trees, and confirmed the live manager reports commercial LEDBlinky
  installed but not running.
- Verification passed: 228 focused backend tests, 61 frontend tests, Vite
  production build, diff hygiene, and an approved Security Judge release audit.
- Full handoff:
  `logs/2026-07-27-led-commercial-phase2-recovery.md`.
- No commercial hardware command, test preference, commit, push, branch change,
  remote sync, Chuck write, Controller Check write, or other-panel change was
  performed.

## 2026-07-28 - LEDBlinky Physical Try

- Added a distinct **Try on cabinet — 15s** workflow without changing the
  existing screen-only Try or publishing a preference.
- Added exact source/PID/asset validation, fixed-duration SingleLoop playback,
  intent-equivalent neutral DEFAULT restore, cross-process command/write
  exclusion, separate restore exclusion, and native-tool lifetime leases.
- Production frontend rebuilt and the local Arcade Assistant stack restarted;
  LEDBlinky PID 25580 remained untouched.
- Security Judge approved. Verification passed: 135 backend tests, 65 frontend
  tests, production Vite build, Python compilation, live health/status, and
  diff hygiene.
- Full handoff:
  `logs/2026-07-28-ledblinky-physical-try.md`.
- No commit, push, branch switch, blanket staging, or authoritative channel-map
  write was performed.

## 2026-07-28 - LEDBlinky Design Try Load Repair

- Corrected the managed-animation CLI path boundary that made LEDBlinky resolve
  physical Try assets beneath a duplicated `lwa\LWA` directory.
- Bound the exact managed asset and SHA-256 under the mutation lease and added
  fail-closed verification of fresh, asset-specific vendor-log load errors.
- Prevented exit-code-0 vendor load failures from becoming a false running
  state or TTL; the existing neutral-DEFAULT cleanup remains in force.
- Completed capability-driven Trackball design inclusion and recoverable,
  try-ID-owned frontend editing locks while retaining screen-only Try.
- Verification passed: 148 relevant backend tests, 59 focused frontend tests,
  Python compilation, production Vite build, live API checks, and diff hygiene.
- Backend PID 26872 is HTTP-ready; LEDBlinky PID 25580 remained untouched.
  Commercial preferences are still revision 8 neutral with no effects, and the
  authoritative wizard legend timestamp/hash are unchanged.
- No physical animation was fired. Owner-observed three-region controller
  addressing and actual photon colors remain the final hardware acceptance.
- Full handoff:
  `logs/2026-07-28-ledblinky-design-try-repair.md`.

## 2026-07-28 - LED Blinky Session 1 / 2P-4P Marry Checkpoint

- Replaced the fixed 28-control marry assumption with a proven live-topology
  contract: PactoTech 2000T selects 2P/28 and PactoTech 4000T selects 4P/48.
- Preserved the proven 2P order and added only canonical P3/P4 controls. The
  session freezes topology and fails closed on proof drift, multiple encoders,
  non-pollable XInput slots, incomplete Chuck pins, incomplete wizard RGB, or
  physical endpoint aliases anywhere in the legend.
- Version-2 cabinet bindings now persist and validate player topology and
  geometry while remaining backward-compatible with existing 2P records.
- Corrected the live Windows enumeration boundary: Pacto detection remains on
  the backend request thread where the OS exposes it reliably.
- Verification is green: 43 focused, 503 broad backend, 68 frontend, Vite
  production build, Python compilation, live API checks, and independent
  architecture review.
- Local checkpoint commit:
  `0ef613f71cd79a8ea66dd324c9115ba5e322a31f`; no push.
- Live handoff: LEDBlinky PID 25580 unchanged; backend PIDs 24068/19444;
  preferences revision 8 neutral with zero effects; authoritative wizard legend
  unchanged at SHA-256
  `CEE9EA0E6571E9139F08931A5C94E48D45178B99E3D23837670515A302E4B094`.
- The listener remains armed at 2P, 0/28, `p1.button1`, cue visible, no error.
  Next: complete/Finish the 28-control pass, clear `cabinet_binding_missing`,
  and obtain the post-Try owner photon confirmation. Physical 4P validation
  waits for an actual 4000T clone.

## 2026-07-29 - Controller Chuck / LED Blinky Cabinet Coordination Layer

- Implemented the neutral coordination layer above the two independent board
  calibrations. Controller Chuck remains the encoder/input authority, Wizard
  `led_channels` remains LED endpoint authority, and version-3 cabinet bindings
  are evidence only. No reconciliation path can rewrite `controls.json`.
- Added portable `cabinet_layout_intent.v1` game layouts with logical controls
  only, Lighting Only and Gameplay + Lighting modes, one-through-four-player
  bounds, MAME metadata player validation, and P3/P4 Button 1-4/Start/Coin
  limits. Hardware codes, device IDs, and LED channels are rejected.
- Added a neutral `/api/local/cabinet-coordination` status/preview/apply/revert
  API with owner-separated previews, exact existence-aware transactions,
  backups, readback, audit, activation rollback, receipt-backed revert,
  idempotency, and interrupted-transaction recovery.
- Targeted binding repair now permits only isolated attestation drift while
  preserving untouched evidence. Topology, full-proof, or multi-control drift
  still requires a complete physical marry.
- Updated the Blinky UI with an always-reachable Cabinet Coordination surface,
  readable `aria-live` and audible feedback, shared-legend proof, full or
  targeted marry, designer-to-lighting intent, confirmed apply, and receipt
  revert. The chat drawer no longer intercepts cabinet controls.
- Updated factory seal so portable intents survive cloning while cabinet UUID,
  binding evidence, active LED channel maps, transaction state, receipts, and
  exact receipt-owned commercial groups are removed or fail closed on drift.
- Emulator capability is explicit: MAME is the proven end-to-end per-ROM lane;
  MAME Gamepad and Supermodel coordination adapters are deferred; Model 2 is
  blocked on hardware proof of native binary `CFG/*.input`.
- Verification passed in the pinned repository runtime: 87 focused
  backend/translator/factory tests, 68 Blinky frontend tests, a 226-module Vite
  production build, browser proof that Cabinet Coordination remains clickable
  with chat open, route-registration proof, Python compilation, and diff
  validation. The first global-Python test attempt exposed only the machine's
  unrelated FastAPI/Starlette mismatch; the repository `.venv` is green.
- No physical command, marry capture, calibration write, backend restart,
  LEDBlinky restart, commit, push, branch switch, or blanket staging occurred.
  The live old-process marry handoff remains 2P, armed at 0/28 on
  `p1.button1`, cue visible, no reported error.
- Session 1 remains OPEN. Next physical session: controlled load of the new
  build, fresh no-skip 28-control marry, shared-legend verification, one
  deliberately visible 2P MAME apply, owner photon confirmation, and neutral
  DEFAULT restoration proof including P2 Buttons 6/8, trackball, and both
  Start/Coin controls. A real 4000T cabinet still needs an independent
  48-control P3/P4 acceptance pass.

## 2026-07-29 - LED Calibration, Restore, Legend Diagnosis, and Indexer Handoff

- Repaired the LED calibration interaction so each output waits for an explicit
  matching on-screen control or an intentional Skip. The wizard no longer
  auto-skips after 15 seconds, no longer asks the owner to press the physical
  control, pulses the selected output ON/OFF, polls live status, clears every
  session board, and fails visibly instead of advancing after hardware errors.
- The owner-observed pass was excellent through outputs 1-95. Output 96 showed
  `Failed to skip output: No active calibration session` because the backend
  had already completed while the final client request was still arriving.
  Final-output completion is now idempotent, so that harmless race returns the
  completed session instead of displaying a false failure.
- Calibration finished with 75 mapped and 21 explicitly skipped outputs.
  `W:\configs\ledblinky\led_channels.json` was validated as unchanged at
  SHA-256
  `CEE9EA0E6571E9139F08931A5C94E48D45178B99E3D23837670515A302E4B094`;
  the regenerated `W:\LEDBlinky\LEDBlinkyInputMap.xml` is SHA-256
  `A0F46498487A6EC48BD47BDFF6F9BF4F96155904E4B4F7964B2ACD2E017CAB66`.
  The audit recorded `led_channel_mapping_apply` as `no_changes` and the XML
  export as successful.
- Controller Chuck's completed encoder calibration and the LED wizard output
  map remain separate authorities that the coordination layer joins by logical
  control identity. The evidence is compatible, but this does not replace the
  still-open physical 28-control marry proof.
- Implemented an atomic neutral-DEFAULT restore path for real game exit and
  game-selection clearing. It attempts every cleanup step, preserves the
  canonical LEDBlinky process, restores the authoritative 25-control/75-RGB
  neutral overlay, propagates exact launcher PIDs, and reports readable,
  audible, sticky restore errors until recovery. Focused restore/launcher tests
  and an independent security review passed.
- The owner confirmed that Galaga gameplay and its active gameplay button
  worked correctly. The post-game physical DEFAULT was not correct: P1 Buttons
  1/3 appeared blue and the trackball was dark. The new restore path still
  needs one owner-observed photon pass covering those controls, P2 Buttons 6/8,
  trackball, and both players' Start/Coin controls.
- The later Galaga color discrepancy was traced to the old per-ROM vendor
  legend, not to calibration or crossed RGB values. The unchanged 2007
  `[galaga]` record in `W:\LEDBlinky\Colors.ini` explicitly assigns Orange to
  P1/P2 Coin and Start and Red to Button 1; other ROM records differ, explaining
  why only some games look wrong. `Colors.ini` and `Color-RGB.ini` were not
  modified today.
- The scalable legend repair remains pending: default Start/Select/Coin to
  white for P1-P4, preserve vendor gameplay-button colors, and let an explicit
  owner per-game design win. Do not repair this by hand-editing every game or
  globally replacing Orange.
- Scorekeeper Sam successfully captured the Galaga high score in one menu but
  not another. Record this as a positive integration result with a separate
  menu-parity follow-up, not as an LED calibration failure.
- Architectural research approved one Shared Catalog Core with persona-owned
  projections for LED Blinky, Scorekeeper Sam, Dewey, LaunchBox Laura,
  Controller Chuck/Controller Wizard, and Gunner. It will preserve each
  persona's writer and action authority while layering portable golden-catalog,
  tenant, and cabinet-local facts. Local paths, wiring, HID evidence, secrets,
  private scores, and hardware actions remain local and fail closed.
- The repository already contains a useful LaunchBox in-memory index and cache,
  but several personas still duplicate XML parsing and persisted views can
  drift. No indexer code was written today. LED legend work is deliberately
  paused until the shared catalog proves parity, scoped access, fast
  deterministic lookup, atomic snapshots, offline last-known-good behavior,
  and golden-drive portability.
- No new commit was created on 2026-07-29. Branch `v2-clean` remains at
  `90c561cb9af8b55516f2ddff7bdfec1e0803c660`
  (`docs: record LED Blinky 2P/4P session checkpoint`); today's coordination,
  calibration, restore, tests, and documentation remain uncommitted in the
  existing mixed worktree. Nothing was staged or pushed.
- Session 1 remains OPEN. The exact next fresh session is Indexer Foundation
  Session 1: capture cold/warm lookup and launch baselines, freeze the shared
  identity/security/provenance contracts, and inventory existing indexes and
  duplicate parsers before implementation. After the index parity/performance
  gates, resume the LED legend repair and the owner-observed physical gates:
  fresh no-skip 28-control marry, shared-legend proof, visible 2P MAME apply,
  correct neutral DEFAULT photons, and later a separate 4000T 48-control
  P3/P4 acceptance pass.

## 2026-08-01 - LED Blinky Pre-Indexing Recovery and Calibration Stabilization

- The restart, not a proven Catalog import, activated unfinished July 28–29 LED
  work. Targeted isolation searches still find no live shadow-catalog/SQLite
  coupling in LED, calibration, lifecycle, Natural Fit, coordination, frontend,
  or voice paths. Catalog artifacts remain untouched and separate.
- Recovered Design interaction and full-control color preview behavior. Stale
  calibration errors no longer disable Design outside calibration, sparse
  mapping-form data is not used as display authority, and missing controls do
  not become synthetic white or fuchsia/gold. The owner confirmed Design works;
  the later red palette was intentional.
- Hardened Physical Try admission/dispatch cleanup and recovered one commercial
  lifecycle owner. Game start/stop goes through `BlinkyProcessManager`, duplicate
  PID launches/exits are suppressed, and endpoint-reachable direct-HID fallback
  washes were removed while legacy helpers remain for rollback.
- Recovered Blinky narration scheduling and Electron playback controls, added
  persistent Replay/Mute/Stop UI, and redacted narration/provider bodies from
  gateway logs. A 226-module production frontend build was activated after an
  exact backup and controlled restart. The owner heard Blinky during calibration,
  proving the end-to-end path, but voice later stopped.
- Added fixed-height calibration feedback, visible Cancel, replay-safe Back One
  Output, Review Ready, and atomic fail-closed Finish & Save in source. Backend
  87/87, frontend 75/75, and the temporary 226-module build passed; this newest
  source was not installed into the running cabinet.
- The owner-observed run then exposed three separable issues: stale renderer
  layout shift, intermittent Supabase Edge `elevenlabs-proxy` v39 HTTP 401s plus
  client circuit-breaker accounting, and cross-task mutation self-contention at
  output 10/96. Nine unsaved mappings were cancelled through the normal gateway;
  the wizard is inactive at output 1 and no authority file changed.
- The approved three-file backend stability slice made child cancellation
  command-free, left the parent as the sole all-board clear owner, boundedly
  retried only canonical transient busy responses, and rejected speaking-light
  pattern output during calibration with HTTP 409 and zero dispatch. Python
  compilation, 36 focused tests, 159 combined tests, diff hygiene, and an
  independent security/compatibility audit all passed.
- Authority state remains locked: `led_channels.json`
  `CEE9EA0E6571E9139F08931A5C94E48D45178B99E3D23837670515A302E4B094`,
  `LEDBlinkyInputMap.xml`
  `2E7AC568DF1D1049492C4876BA48699A7EF44E13D792A2570E03A58B6A8F0247`,
  `Settings.ini`
  `32202A08683185577AE5675CA2D207C8DD133D810656F7AB85B01E7D9269D200`,
  and `LightPlayerStartCoin=1` exactly once.
- Honest status: close in source, not fully restored or appliance-grade. Open
  gates are privacy-safe voice 401 classification, client breaker recovery on
  valid audio, controlled build/install/restart, one complete stationary
  96-output calibration, one bounded Design Try, and one known-game launch/exit
  with exactly one accepted neutral restore. Cabinet Coordination marry and the
  disabled Neo Geo bundle remain later, separate work.
- The exact next approval is `Clear for Voice Reliability Slice 1.` No commit,
  push, branch switch, deployment, new cabinet output, or Catalog continuation
  was performed during the session handoff.
- Full dated handoff: `logs/2026-08-01.md`. A focused manual fallback context
  pack is at `logs/context-pack.md`; Scout was unavailable because Ollama was
  stopped, and Repomix was unavailable without installing a package.

## 2026-08-06 - Controller Wizard Native Identity and RPCS3 Handoff

- Replaced unreliable long-lived SDL hot-plug identity with bracketed Windows
  PnP ContainerID plus native XInput-slot deltas. SDL remains inventory-only;
  all pygame work uses a single owner thread.
- Preserved vendor-neutral P1/P2 assignment and exact Pacto/Controller Chuck
  exclusion. Duplicate PnP source observations are canonicalized without
  merging identical controllers that have distinct physical identities.
- Added exact proofed native-XInput roster support to the RPCS3 compiler only;
  all other emulator lanes retain their existing evidence gates. Configure All
  remains locked.
- Verification passed: 304 focused PS3 backend tests, 40 scanner tests, 195
  independent adversarial tests, prior 310/310 frontend evidence, production
  build, and two clear security audits.
- Live cabinet evidence proved the two-endpoint Pacto baseline, a successful
  P1 on/off/on proof, and the correct four-endpoint/three-identity state with
  both handhelds awake. A P2 attempt failed closed because an out-of-band API
  capture overlapped GUI polling; no identity was misassigned.
- The Windows restart cleared all volatile capture/proof state. The three RPCS3
  managed files remain byte-identical to their pre-state; no Preview, Apply,
  Undo, reapply, or SoulCalibur IV acceptance was completed.
- Final blocker: the new RPCS3 card is not wired to Wiz's existing
  `speechCoordinator`, so its guided instructions are silent and its off-state
  wording is confusing. Patch and test that three-file frontend slice first,
  then perform a GUI-owned capture and finish the RPCS3 physical transaction.
- Full handoff: `logs/2026-08-06.md` and the current section at the top of
  `README.md`.
- No staging, commit, push, branch switch, Supabase write, emulator write, or
  blanket dirty-worktree operation occurred.
- Clean recovery worktree created at
  `W:\Arcade Assistant PS3 Controller Wizard Backup 2026-08-06` on branch
  `codex/ps3-controller-wizard-backup-20260806`, based on the exact source
  HEAD `4158fdf137e435634434049ca8c1712fb32fea2a`. This branch is the isolated
  PS3/Controller Wizard continuation checkpoint; `origin/master` remains the
  later reviewed integration target, and the original `v2-clean` worktree
  remains intentionally dirty and must not be reset or blanket-staged.
- Recovery-checkout validation passed Python compilation, `322/322` direct
  PS3/identity backend tests, `56/56` isolated Controller Wizard frontend
  tests, diff hygiene, and a production Vite build outside the worktree. A
  deliberately broader cross-lane run passed `408/422`; its 14 failures were
  confined to the already-parked Redream and legacy Cemu/Yuzu Configure-All
  expectations and are not to be relabeled as PS3 completion evidence.
- The isolated recovery payload is committed at
  `13511f03786d9dd5da26866fe6330c70b8a115bf`. A push to the mandated `origin`
  was attempted and failed with `Repository not found` because GitHub CLI is
  logged out after the reboot; the malformed user SSH configuration also
  prevents SSH fallback. No credentials, SSH configuration, remote URL, or
  alternate repository was changed. The verified standalone recovery archive
  is `W:\Arcade Assistant PS3 Controller Wizard Backup 2026-08-06.bundle`.

## 2026-08-12 - LED Blinky Pause, Controller Chuck Recovery, Persona Fleet Recovery, and Doc Handoff

- This entry deliberately records the order of events in detail. The work did
  not drift casually away from LED Blinky. It paused at a safe software
  checkpoint when Controller Chuck exposed an experience-critical problem, and
  that investigation then uncovered two independent cloud failures affecting
  the persona fleet. Those failures were repaired immediately so they would
  not be buried beneath later cabinet work.

- The session inherited the coherent, unpushed 2026-08-10 LED / Natural Fit /
  cabinet-coordination freeze on branch
  `fleet-command-agent-ping-2026-08-09`. Relevant checkpoint commits remain
  local: `24d30eef` (panel visualizer), `c135b1b9` (LED engine/translator),
  `7f946060` (version-3 marry/binding gate), and `e23c6061` (cabinet
  coordination). The worktree was already large and mixed; it was preserved
  without blanket staging, reset, or cleanup.

- The governing LED truths remained unchanged throughout: commercial
  `W:\LEDBlinky\LEDBlinky.exe` is the only photon path; the in-house LED engine
  remains simulation-only; live runtime authority is under `W:\`; and the repo
  `configs/ledblinky` copy is not runtime authority. No physical LED command,
  process start/stop, `Settings.ini` mutation, proof acceptance, cabinet marry,
  or Natural Fit apply was performed during the software and persona work
  summarized below.

- First, Phase 0 closed the live channel map's dual-address-space defect. The
  20 unsuffixed `device_id:"1"` scalar rows were physical-alias fossils and
  were removed only after explicit human approval. Every one of the 75
  RGB-qualified rows under `ledwiz_0`, `ledwiz_1`, and `ledwiz_2` was preserved.
  The authoritative live map now contains exactly 25 complete, non-aliasing
  RGB triplets and zero scalar fossils:
  `W:\configs\ledblinky\led_channels.json`, SHA-256
  `034BA224E91D331C39CCD26054F308EAB025F81DD3CB234839322DE0C46C03A7`.
  This is a closed foundation and the scalar fossils must never be
  reintroduced.

- Next, the roll-call and per-LED diagnostic proof paths became board-aware.
  Roll-call now enumerates mapped commercial controller IDs `[1, 2, 3]` rather
  than sending every port to the default board. Per-component diagnostics
  resolve and pass the exact `(controller_id, port)`. Proof/result structures
  distinguish attempted endpoints from successfully exercised endpoints; a
  failed command or cleanup cannot be reported as complete or exercised. The
  tests used mocked command boundaries only. No cabinet LED was pulsed and no
  physical proof was accepted.

- Natural Fit was then made strict at its MAME joycode boundary. Unsupported
  captured input such as `MYSTERY_INPUT` can no longer be converted into a
  plausible but invented `JOYCODE_1_BUTTON8`. Natural Fit calls the existing
  converter with `strict=True`, translates `MAMEConfigError` into a handled
  `NaturalFitError`, and blocks the preview before a MAME cfg target can be
  staged. The proven Neo Geo 4/5/6/8, Missile Command 5/6/8, and sparse-layout
  paths retained their exact established joycodes. No Natural Fit plan was
  applied to the cabinet.

- Phase 1 then repaired the identity foundation feeding LEDBlinky Command 15.
  ID-bearing selection requests already failed closed instead of guessing by
  title. The success-path cache was upgraded to a signed LaunchBox parser cache
  version `1.1`: unsigned, legacy, unavailable-signature, mismatched-signature,
  and backstop-expired caches are rejected; XML is parsed into local
  collections; the complete games/platforms/genres/timestamp/XML-count snapshot
  is published atomically under an `RLock`; manual revalidation no longer
  clears last-good state first; and a failed rebuild retains the last-good
  in-memory snapshot. No title alias, clone substitution, or parent guessing
  was introduced. Lookup remains pure LaunchBox source identity.

- The authorized live LaunchBox rebuild produced one clean pass over 47 XML
  files and 9,889 unique game IDs. The signed cache is version `1.1`, carries
  source signature `4b656fa4b38569488d6953a7d32795aeca39570c`, reports
  `xml_files_parsed=47`, and has SHA-256
  `D203AE0F34E0DDCBE63119B42D6ED4EDF8AB570E58EA753ACAB2B0BCC4895DFF`.
  A complete source/cache comparison found zero missing IDs, zero extra IDs,
  and zero changed identity tuples. Representative identities remained exact:
  `puckman/MAME`, `sf2/MAME`, `10yard/MAME`,
  `10-Yard Fight (USA, Europe)/OTHER`, and `Adventure (USA)/OTHER`.

- The Layer 1 color comparison then used the owner's concrete good/bad pair:
  `openice` (2 On 2 Open Ice Challenge, described by the owner as Ice Hockey)
  displayed authentic colors, while `88games` displayed the correct control
  count/layout but the AA purple/fuchsia buttons and amber/gold Start/Coin
  palette. Both identities reached commercial LEDBlinky correctly. The live
  vendor `Colors.ini` contains an exact `[openice]` record but no `[88games]`
  record; `Controls.ini` contains controls for both. Natural/Comfort Fit had no
  live store or per-ROM group and therefore was not the active cause. The
  visible failing palette came from the AA-published MAME DEFAULT fallback,
  which made the vendor's missing `88games` color coverage obvious.

- The approved two-file commercial-preference slice is preview-only. It stages
  retirement of the exactly owned AA `MAME::default` publication, restores an
  exact recorded base when one exists, fails closed on ownership/XML/base
  mismatch, preserves OTHER DEFAULT, and preserves authentic per-ROM sources
  such as `openice`. The staged runtime registry resolves `88games/MAME` to no
  AA global preference while retaining exact per-ROM `openice` ownership. It
  does not invent an `88games` palette. Crucially, this reviewed preview has
  **not** been applied to live `LEDBlinkyControls.xml` or
  `commercial_preferences.json`; `Colors.ini` and `Controls.ini` were not
  edited. Physical Try remains deliberately fail-closed for the resulting
  OTHER-only baseline until a separately reviewed physical contract exists.

- At that safe LED checkpoint, the owner reported that Controller Chuck was
  not launching/loading correctly and that Arcade Assistant itself was having
  a difficult boot. This justified the first deliberate deviation from the LED
  plan. Chuck is a primary operating surface; attempting physical LED work
  while the controller persona and its status path were unreliable would have
  reduced both safety and diagnostic truth.

- The read-only Chuck audit separated several issues. Opening the panel could
  generate a serialized hardware-scan pile-up: multiple status/readiness/device
  requests performed blocking Windows enumeration from `async def` handlers,
  the device scanner serialized PowerShell/PnP work under a global lock, and
  the frontend issued overlapping refresh waves without bounded fetch timeouts.
  The hardware WebSocket also had a CONNECTING-state close race and no genuine
  retry after a later feed drop. Separately, the generated frontend build graph
  was internally complete on disk but wholly uncommitted as one hashed artifact
  set; partial deployment would omit required Chuck chunks. The stale
  `scripts/clean-start.ps1` still targeted a nonexistent `A:\` tree and was
  explicitly identified as unsafe to use.

- The bounded first Chuck repair addressed event-loop starvation only. The
  blocking `/controller/status`, `/controller/devices`, `/controller/refresh`,
  `/chuck/readiness`, and `/chuck/diagnose` handlers were changed to ordinary
  synchronous FastAPI handlers so Starlette executes their unchanged hardware
  work in the worker thread pool. A regression deliberately blocks the real
  readiness builder and proves an unrelated async route still responds. Route
  paths, response shapes, cache invalidation, errors, and hardware semantics
  were preserved. Automatic mount refresh reduction, shared snapshot caching,
  WebSocket reconnect/CONNECTING cleanup, and atomic frontend build deployment
  remain separate follow-ups; they were not falsely claimed as completed.

- After Arcade Assistant was restarted and eventually loaded, the owner paused
  button-click testing and simply asked Chuck how he was doing. Chuck answered
  that the AI provider was unavailable. Gateway evidence proved this was not an
  STT or TTS failure: Whisper transcription succeeded and ElevenLabs returned
  HTTP 200, while Chuck spoke the exact 221-character local-readiness fallback.
  That branch is reached only after the cloud AI call raises an HTTP/transport
  request exception. This exposed a second, independent problem beyond the
  Chuck hardware-status performance work.

- The first cloud root cause was deployed authentication drift. The cabinet had
  moved to scoped `cabinet_credentials`, while the affected Anthropic/Gemini
  bundles still carried obsolete credential assumptions. The shared auth was
  repaired to require the exact publishable key, cabinet ID plus SHA-256 token,
  active/unexpired/unrevoked credential, and `ai` scope. Two security bypasses
  found during review were also closed: arbitrary strings beginning with
  `sb_publishable_` are not accepted, and an unsigned bearer payload claiming
  `service_role` is not trusted. User bearer authentication now reaches
  `auth.getUser(token)`. The reviewed auth source SHA-256 is
  `122C3AE3A4297B500A4D664E069EA5760497D9D7D632C39B8FC1E3FD1687FBF6`.

- That corrected auth was deployed to Supabase project
  `zlkhsxacfyxsctqpvbsh` as Anthropic proxy version 45 and initially Gemini
  proxy version 51. `verify_jwt=false` remains intentional because the custom,
  fail-closed cabinet/user authentication executes inside each function before
  provider access. Missing, fake, wrong, revoked/expired, unscoped, and forged
  credentials remained rejected. Chuck then passed a safe Anthropic chat
  canary, and Control-a-Wizard passed as the other Anthropic-backed core
  persona.

- The owner correctly asked that every persona be checked before returning to
  cabinet repairs, describing the personas as the backbone of the experience
  and the GUI as their customer-facing cockpit. The audit therefore expanded
  in a controlled way to all nine customer-facing personas. Neutral prompts
  explicitly prohibited running, previewing, launching, scanning, testing,
  calibrating, applying, saving, or changing anything. LoRa's real GUI route
  `/api/launchbox/chat` was not invoked because its tool loop can launch games;
  only its safe provider-only `/api/local/lora/chat` path was tested.

- The first fleet pass proved that the Chuck auth repair was necessary but not
  sufficient. Chuck and Control-a-Wizard passed on Anthropic, and LoRa passed
  on Grok. All six Gemini-backed lanes were still broken: Vicky, Doc, Gunner,
  and ScoreKeeper Sam returned backend failures rooted in upstream 404s; Dewey
  returned its sanitized provider failure; and Blinky returned its local
  degraded message stating that its AI provider was unavailable. The earlier
  Chuck-only validation was therefore too narrow, and that limitation was
  explicitly owned rather than hidden.

- The second cloud root cause was model/location drift. Six panel configs had
  been upgraded on 2026-07-01 from Gemini 2.5 Pro to
  `gemini-3.5-flash`, but Gemini proxy v51 still sent Vertex requests to
  `us-central1`. Vertex returned an exact 404 MODEL_NOT_FOUND for
  `projects/gandg-arcade-reborn/locations/us-central1/publishers/google/models/gemini-3.5-flash`.
  The supported route is the canonical Vertex host with the resource location
  `global`. Restarting Arcade Assistant did not create this mismatch; it merely
  exposed the already deployed configuration drift.

- Configured fallback providers did not rescue those calls. `SecureAIClient`
  retries only `429`, `500`, `502`, `503`, and `504`; the model/location error
  was `404`. The fallback-on-404 policy remains a separately identified
  hardening item. It was not silently expanded into the endpoint repair.

- The approved Gemini repair touched exactly two files. In
  `supabase/functions/gemini-proxy/index.ts`, the emergency default became the
  already deployed `gemini-3.6-flash`, the resource location became `global`,
  and the Vertex target became
  `https://aiplatform.googleapis.com/v1/projects/${projectId}/locations/${location}/publishers/google/models/${model}:generateContent`.
  The proxy did not invent a `global-aiplatform.googleapis.com` host. Existing
  model selection from panel config, auth, CORS, request/response shape, tool
  calling, search grounding, telemetry, error translation, and AI Studio
  fallback behavior were preserved. The only new test belonging to this slice
  was the focused global-endpoint guard in
  `tests/test_preflight_appliance.py`; that already-dirty test file's unrelated
  prior changes were preserved.

- Local verification passed: the focused endpoint selection produced 4 passes
  with 24 deselected; the combined preflight, `SecureAIClient`, and Supabase
  proxy-auth suites passed 45 tests in 2.47 seconds; the independent Security
  Judge ran the complete preflight file with 28 passes; and `git diff --check`
  found no error beyond existing LF/CRLF advisories. Local SHA-256 values are:
  Gemini proxy source
  `1A54F2F25B72BADD681CE591C77CC5C482375550D0D03EF90B962D4997E00ADC`;
  preflight test
  `CD7C36E8C276544D1757435FEE310327DCF4F90D48E9EC75CC7FF0BD291CC3A1`.

- Before deployment, the exact live Gemini v51 bundle was captured for
  rollback. Only `gemini-proxy` was deployed. Version 52 is ACTIVE with bundle
  SHA-256
  `E0F94CA9624A04336F71F88EA3D53E8B32A1225B44F9360060D08052D6E6FACE`.
  Post-deploy inspection confirmed the global host/location and 3.6 default,
  preserved the reviewed `cabinet_credentials` auth, and found neither the
  permissive publishable-prefix path nor unsigned service-role shortcut.
  Rollback is the exact captured v51 bundle; shared auth must not be rolled
  back.

- The v52 admission matrix remained fail-closed: missing credentials returned
  401; a fake publishable key returned 401; a wrong scoped cabinet token
  returned 401; a forged unsigned service-role bearer returned 401; and a
  valid scoped cabinet credential reached body validation, where intentionally
  empty messages correctly returned 400. A direct Gemini 3.5 probe with only
  64 output tokens returned no visible text because the small budget was
  consumed; the bounded 512-token canary returned HTTP 200, provider `gemini`,
  model `gemini-3.5-flash`, and visible text `GEMINI READY`.

- Post-deployment provider availability is 9/9. Chuck responded through
  Anthropic with the correct controller/mapping identity and boundaries;
  Control-a-Wizard responded through Anthropic with the correct console and
  emulator specialty; LoRa responded through Grok 4.3 on the provider-only
  lane with the correct LaunchBox identity; Vicky responded through Gemini
  with the correct voice/TTS identity; Gunner responded through Gemini with the
  correct light-gun identity; ScoreKeeper Sam responded through Gemini with the
  correct score/tournament identity; Blinky responded through Gemini with the
  correct LED identity and no local-unavailable fallback or action request;
  and Dewey responded through Gemini/SSE with the correct arcade-historian
  identity.

- Doc is the one honest exception to full persona-quality acceptance. Doc is
  authenticated, online, and reaches Gemini with HTTP 200, but its prose is
  reproducibly truncated. The first identity canary ended at
  `I am Doc, the System Health Monitor for`; an even tighter one-sentence retry
  ended at `I am Doc, Arcade Assistant's`. Gunner completed the equivalent
  one-sentence control canary. Therefore the final status is provider
  availability 9/9 but persona-quality acceptance 8/9.

- The highest-confidence Doc cause is its bounded 220-token ceiling in
  `backend/services/doc_service.py`, compared with Gunner's 1,024 tokens.
  Gemini reasoning can consume that output allowance. The proxy already maps
  Vertex `MAX_TOKENS` to `stop_reason="max_tokens"`, but Doc discards the stop
  reason and usage metadata and presents partial text as a successful HTTP 200
  response. This is a truthfulness defect because health severity, next action,
  or the requested prognosis can disappear while the route claims success.
  It is not evidence that the global endpoint repair failed, and v52 must not
  be rolled back for it.

- Tomorrow's first narrow slice is Doc, before returning to LED Blinky:
  (1) reconfirm Gemini v52 and take a read-only Doc/Gunner baseline;
  (2) freeze a no-more-than-two-file plan for Doc service plus focused tests;
  (3) raise Doc's bounded allowance from 220 to 1,024, not unlimited;
  (4) inspect and handle `stop_reason="max_tokens"` so partial guidance cannot
  masquerade as success;
  (5) cover complete, max-token, empty, and provider-error results with mocks
  and assert the exact bounded request;
  (6) run the focused Doc, SecureAIClient, and persona-contract regressions plus
  independent security review; and
  (7) only after explicit human approval, perform any backend activation needed
  and run exactly one safe Doc canary plus one Gunner control canary.

- Do not mix the Doc slice with the separate fallback-policy/configuration
  follow-ups. `SecureAIClient` still does not fall back on a provider 404, and
  Blinky's configured Anthropic fallback label `Haiku 3.5` remains unverified.
  These are latent resilience risks, not current outages, because the repaired
  Gemini primary is healthy. They require their own evidence and approval.

- After Doc acceptance, resume LED Blinky from the exact paused checkpoint:
  review the MAME DEFAULT retirement preview; do not treat it as live; preserve
  `openice`; do not invent `88games` colors; authorize any commercial-file
  activation separately; then return to Layer 1 physical acceptance. Other
  deferred work remains separate: Chuck mount-scan deduplication/shared cache,
  Chuck WebSocket retry and CONNECTING cleanup, atomic `frontend/dist`
  deployment/build-graph coverage, Command 15 terminal-result truthfulness,
  and pending-selection cleanup.

- No physical LED or controller command, cabinet mapping write, `Settings.ini`
  change, persona panel-config/database-config mutation, frontend activation,
  or cabinet process start/stop was performed in the persona repair. Safe
  canaries produced normal provider usage and credential last-used telemetry.
  The only cloud production mutation after approval was the narrowly reviewed
  proxy deployment sequence described above. No Git stage, commit, push,
  branch switch, or blanket worktree operation was performed.

- NotebookLM read/write was attempted for the required Second Brain handoff but
  local authentication had expired. Scout/Ollama also failed or stalled and
  was stopped without saving a report. Therefore this detailed Rolling Log is
  the durable overnight handoff. Re-authenticate NotebookLM before claiming a
  Master Project Log upload; no upload succeeded during this session.

- The August 12 continuation completed Doc's narrow truncation slice before
  any return to LED Blinky. A fresh inert baseline reproduced Doc ending at
  `I am Doc, the System Health Monitor for`, while Gunner completed the same
  one-sentence identity control through Gemini 3.5 Flash. Supabase inspection
  reconfirmed `gemini-proxy` v52 ACTIVE with the recorded bundle SHA-256
  `E0F94CA9624A04336F71F88EA3D53E8B32A1225B44F9360060D08052D6E6FACE`.

- The approved implementation remained exactly two code/test files. Doc now
  requests a bounded 1,024 output tokens, matching the accepted Gunner control,
  and inspects normalized top-level `stop_reason` before extracting prose. A
  `max_tokens` result discards every byte of partial model prose and returns
  the fixed truthful message `I couldn't complete that response within the
  safe length limit. Please retry with a narrower question.` Provider/model,
  validated nonnegative token counts, stop reason, and the ceiling are logged;
  prompts, user messages, partial replies, and fallback prose are not logged.
  Completed replies, empty-response failure, request shape, panel selection,
  provider exceptions, auth, proxy, prompt, and fallback policy remain intact.

- Focused verification passed 4/4 new Doc service tests. The repository virtual
  environment then passed 114/114 combined Doc service/constitution/
  diagnostics/health/readiness, SecureAIClient, Gunner constitution, cabinet
  security, and fleet-membership tests. Python compilation and diff hygiene
  passed. The independent Security Judge approved the exact two-file slice
  with no High, Medium, or Low findings and no auth/RLS change, fail-open path,
  exception swallowing, partial-output leak, sensitive logging, or unbounded
  cost path. The pre-existing Doc clone-readiness prompt-path hunk was preserved.

- After the explicit human signal `Clear for dock back end activation`, the
  existing elevated backend could not be stopped from the non-elevated agent
  process (`Access is denied`). The owner restarted Arcade Assistant manually
  after reporting it had been locked. The old backend and gateway exited
  cleanly. The replacement backend became healthy on PID 25588 with zero
  startup errors and `All systems operational`; the gateway later served
  `/assistants` with HTTP 200 on PID 31676 and SPA build `227735dc`.

- Exactly one inert post-activation Doc canary and one Gunner control were run.
  Doc returned one complete sentence identifying himself as Arcade Assistant's
  System Health Monitor, specializing in cabinet diagnostics, with the correct
  observe/evaluate-only and never-repair boundary. It did not return the
  truncation fallback. Gunner returned one complete light-gun calibration
  sentence with the correct cannot-directly-scan/test/modify boundary through
  Gemini 3.5 Flash. Neither response requested or performed an action.
  Persona status is therefore 9/9 provider availability and 9/9 persona-quality
  acceptance, combining last night's eight accepted lanes with today's Doc
  acceptance.

- The restart also exposed a separate cold-start bottleneck: before binding
  port 8787, the gateway synchronously loaded the approximately 241 MB Dewey
  image index and 90 MB knowledge index. The process remained responsive and
  eventually completed; this was observed, not modified, and belongs in a
  separate startup-performance slice rather than the accepted Doc repair.

- No Supabase deployment, database or panel-config mutation, frontend build,
  LED/controller command, cabinet mapping write, `Settings.ini` change, Git
  stage/commit/push/branch switch, or blanket worktree operation occurred.
  NotebookLM remained unavailable because local authentication was expired,
  and Scout remained unavailable because Ollama was not listening. The next
  product checkpoint is the paused LED Blinky MAME DEFAULT retirement review:
  preserve `openice`, invent no `88games` palette, and treat the existing
  retirement result as preview-only until separately authorized for activation.
