# Controller Wizard (Wiz / Chuck) — Panel Audit

**Date**: 2026-05-28
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`
**Completion (per prompt)**: ~95%
**Actual completion (this audit)**: ~85% — the "one-button apply" is real, drift detection is scaffolded but unfinished, AI explanation layer is aspirational

---

## Intent Alignment

The Controller Wizard's two-line promise: **(1) one button writes all emulator configs simultaneously**, and **(2) Chuck AI detects controller-config drift and self-heals in plain English.** Reality check:

- **Promise 1 — Substantially delivered.** A single `POST /api/local/controller/mapping/apply` call atomically writes `controls.json`, regenerates `MAME default.cfg` inline, and (when `cascade_preference="auto"`) enqueues a background `controller_cascade.run_cascade_job` that fans out to RetroArch, Dolphin, TeknoParrot, MAME per-game, and PCSX2. The cascade has a real `RUNNER_REGISTRY` with priority ordering, backup-before-write per emulator, and per-component status tracking. This is not theater — it works for MAME, RetroArch, Dolphin (generic), and TeknoParrot. PCSX2 is **intentionally disabled** at [controller_cascade.py:1091](backend/services/controller_cascade.py:1091) pending portable backup/restore verification — flagged in source, not a bug.

- **Promise 2 — Half-built.** `mapping_recovery.py` has the *infrastructure* (teach-event JSONL log, `compare_to_dictionary()`, `MappingRecoveryResult` dataclass, `apply_mapping()` with backup+verify) — but the file literally ends with the comment `    # rest????` at [mapping_recovery.py:431](backend/services/mapping_recovery.py:431). There is **no LLM call** that turns a `MappingRecoveryResult` into Chuck's "here's what went wrong, here's the fix" narrative. The Chuck `/chat` endpoint exists and is wired to Anthropic via `chuck_service.chat_with_chuck()`, but it is a generic chat surface — not an autonomous drift-detector. The user must still ask Chuck what's wrong; Chuck never proactively flags drift.

- **Stale file references in the audit prompt.** `backend/routers/controller_ai.py` and `frontend/src/services/controllerAI.js` — both listed in the audit prompt — **do not exist**. They've been refactored into `chuck.py`, `wiz.py`, and `wiz_service.py`. However, `backend/tests/test_controller_ai_router.py` still does `import backend.routers.controller_ai` (a deleted module). That test is broken.

**Gap to "done":** finish `mapping_recovery.py` (real listening session, real diff narrative), wire the recovery result into `chuck.py` as a tool call, and either delete or repair the broken AI-router tests.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 7/10 | Clean tier boundaries; `apply` orchestration leaks into the router; cascade module is a 1,485-line monolith |
| Readability | 7/10 | Cascade orchestration explicit; canonical schemas data-driven; `# rest????` comment is a smell |
| Duplication Viability | 8/10 | Paths data-driven, no hardcoded `A:\` in these files (cabinet-portable) |
| Dead Code | 6/10 | No TODO sprawl, but: empty `services/wiz/` package, `# rest????` unfinished, broken `test_controller_ai_router.py`, stale prompt file refs |
| Consistency | 7/10 | Excellent endpoint kebab-case naming; all generators follow input → validate → backup → write; TeknoParrot defers to Console Wizard (documented exception) |
| Testability | 5/10 | 40+ test files exist, but the apply path itself relies on disk I/O; no E2E dry-run; broken AI-router test |
| Security | 6/10 | No path traversal, scoped writes — but `/admin/golden-reset` only requires `confirm=True`; one read endpoint is unscoped |
| Documentation | 5/10 | README.md exists in `frontend/src/components/wizard/`; cascade architecture not documented in code; drift detection promise undocumented anywhere |
| **PANEL AVERAGE** | **6.4/10** | Strong skeleton, half-built AI layer, one destructive endpoint under-protected |

---

## File Inventory

### Frontend

| Path | Lines | Purpose |
|------|------:|---------|
| [frontend/src/components/ControllerWizardPanel.jsx](frontend/src/components/ControllerWizardPanel.jsx) | 642 | Step-by-step wizard UI (Detect → Map → Test → Export); calls `/wizard/apply` |
| [frontend/src/panels/controller/ControllerChuckPanel.jsx](frontend/src/panels/controller/ControllerChuckPanel.jsx) | 1,653 | Arcade-button layout, mapping UI, Chuck sidebar, config preview lanes for 6 emulators |
| [frontend/src/components/wizard/ArcadeWizard.jsx](frontend/src/components/wizard/ArcadeWizard.jsx) | ~400 | Legacy WebSocket-based wizard (MODULE B) |
| [frontend/src/components/wizard/README.md](frontend/src/components/wizard/README.md) | — | Wizard architecture doc (16 KB) |
| [frontend/src/panels/controller/apiHelpers.js](frontend/src/panels/controller/apiHelpers.js) | 111 | Cascade/baseline fetch helpers; `resolveUrl()` with localhost fallback |
| [frontend/src/panels/controller/chuckContextAssembler.js](frontend/src/panels/controller/chuckContextAssembler.js) | — | Assembles context payload for Chuck `/chat` calls |
| [frontend/src/panels/controller/chuckChips.js](frontend/src/panels/controller/chuckChips.js) | — | Quick-action chip definitions (Scan board, Fix mapping, Not detected) |
| [frontend/src/panels/controller/MameControllerConfigLane.jsx](frontend/src/panels/controller/MameControllerConfigLane.jsx) | — | Per-emulator preview lane component |
| Other 5 config lanes (MameGamepad, Model2, Supermodel, Demul, FlycastArcade) | — | Same pattern, one per emulator |
| [frontend/src/hooks/useInputDetection.js](frontend/src/hooks/useInputDetection.js) | 88 | Live input polling (`/api/local/controller/input/latest`, 1s interval) |
| `frontend/src/services/controllerAI.js` | — | **DOES NOT EXIST** (prompt referenced a deleted file) |
| `frontend/src/services/deviceClient.js` | 195 | Wizard API wrapper |

### Backend Routers

| Path | Lines | Purpose |
|------|------:|---------|
| [backend/routers/controller.py](backend/routers/controller.py) | 1,758 | Mapping CRUD, cascade endpoints, MAME config, `/admin/golden-reset`, baseline reads |
| [backend/routers/wizard_mapping.py](backend/routers/wizard_mapping.py) | 1,850 | Learn-wizard, wiring-wizard, click-to-map endpoints |
| [backend/routers/chuck.py](backend/routers/chuck.py) | 165 | Chuck chat endpoint (Anthropic), per-emulator targeted patch apply |
| [backend/routers/chuck_hardware.py](backend/routers/chuck_hardware.py) | 1,711 | USB board sanity/repair, input detection start/stop |
| [backend/routers/wizard_router.py](backend/routers/wizard_router.py) | 335 | WebSocket `/listen` for real-time input |
| [backend/routers/wiz.py](backend/routers/wiz.py) | 97 | Wiz chat endpoint (separate persona from Chuck) |
| [backend/routers/autoconfig.py](backend/routers/autoconfig.py) | 247 | Device autodetect + profile mirror |
| `backend/routers/controller_ai.py` | — | **DOES NOT EXIST** (prompt referenced a deleted file) |

### Backend Services

| Path | Lines | Purpose |
|------|------:|---------|
| [backend/services/controller_cascade.py](backend/services/controller_cascade.py) | 1,485 | **Cascade orchestrator** — RUNNER_REGISTRY, per-emulator runners, format writers |
| [backend/services/teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py) | 1,358 | TP XML, 4 canonical schemas (RACING/LIGHTGUN/FIGHTING/GENERIC), 20+ arcade panel layouts |
| [backend/services/gamepad_detector.py](backend/services/gamepad_detector.py) | 807 | USB VID/PID detection, XInput fallback, profile match |
| [backend/services/mame_config_generator.py](backend/services/mame_config_generator.py) | 871 | MAME `default.cfg` XML, XInput + KEYCODE paths |
| [backend/services/retroarch_config_generator.py](backend/services/retroarch_config_generator.py) | 627 | RetroArch CFG, player1→playerN substitution |
| [backend/services/mame_pergame_generator.py](backend/services/mame_pergame_generator.py) | 566 | Per-game arcade cabinet layouts |
| [backend/services/controller_baseline.py](backend/services/controller_baseline.py) | 505 | Canonical baseline snapshot, 30-day pruning, migration path |
| [backend/services/mapping_recovery.py](backend/services/mapping_recovery.py) | 431 | Drift detection (stub) + apply; **ends with `# rest????`** |
| [backend/services/game_input_router.py](backend/services/game_input_router.py) | 423 | Encoder vs gamepad routing decision tree |
| [backend/services/controller_bridge.py](backend/services/controller_bridge.py) | 385 | Conflict detection (pin/player/sacred-law), 5-step atomic commit |
| [backend/services/controller_shared.py](backend/services/controller_shared.py) | 211 | Event serialization, teach-event logger |
| [backend/services/mame_hot_swap.py](backend/services/mame_hot_swap.py) | 196 | Ephemeral session config writer |
| [backend/services/controller_mapping.py](backend/services/controller_mapping.py) | 166 | Fallback persistence + Supabase dual-write |
| [backend/services/mapping_dictionary.py](backend/services/mapping_dictionary.py) | 104 | Preview/apply helper with diff |
| [backend/services/wiz/](backend/services/wiz/) | 1 | **Effectively empty** — just `__init__.py` (15 bytes) |
| [backend/services/wiz_service.py](backend/services/wiz_service.py) | — | The actual Wiz chat service (NOT in `wiz/` package) |

### Gateway

No controller-specific routes found in `gateway/routes/`. The frontend talks directly to FastAPI at `/api/local/controller/*`.

---

## Intent Gaps

What the panel is *supposed* to do vs. what the code *actually* does:

1. **"Chuck detects drift and explains it in plain English"** — *aspirational.*
   `mapping_recovery.py` has `start_listening_session()` ([line 88](backend/services/mapping_recovery.py:88)) that returns `{"samples": 0}` — it's a stub. `detect_active_pins()` and `compare_to_dictionary()` work on logged teach events, but those events come from manual wizard sessions, not autonomous polling. No LLM call exists that turns the diff into a narrative. **Chuck's `/chat` is a generic conversational interface that can be *asked* what's wrong — it does not detect on its own.**

2. **"All supported emulators receive correct configs from a single apply action"** — *delivered with caveats.*
   PCSX2 is disabled ([controller_cascade.py:1091](backend/services/controller_cascade.py:1091)). Dolphin is generic-INI handling, not a dedicated generator. TeknoParrot writes to baseline only; Console Wizard performs the actual XML write ([controller_cascade.py:1299](backend/services/controller_cascade.py:1299)). The "one apply" is real but the "every emulator" is 4-of-5 plus one passthrough.

3. **"Profiles are saveable and reloadable"** — *delivered.* `controller_baseline.json` is the snapshot; `controller_mapping.py` adds Supabase dual-write for cloud portability.

4. **"Works with the hardware actually in the cabinet (arcade encoders, 8BitDo gamepads)"** — *partially.* `gamepad_detector.py` handles 8BitDo and console gamepads via USB VID/PID + XInput fallback. Arcade encoder boards are detected via `chuck_hardware.py`'s `usb_detector` + `detect_arcade_boards()`. Coverage is good but encoder detection is centralized in a separate service from gamepad detection — two parallel pipelines that don't fully share code.

5. **Wiz persona scaffolding** — *orphaned.* `backend/services/wiz/` is an empty package (only `__init__.py` at 15 bytes). The real Wiz logic lives in [wiz_service.py](backend/services/wiz_service.py) and [routers/wiz.py](backend/routers/wiz.py). The empty package is a refactor artifact — either delete it or fill it.

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[mapping_recovery.py:431](backend/services/mapping_recovery.py:431) — file ends with `    # rest????`**
   The drift-detection module is unfinished. The function `_load_teach_events` is the final defined method; there's no `propose_recovery()` or `explain_drift()` follow-up. This is the load-bearing gap blocking the "Chuck self-heals" promise.

2. **[test_controller_ai_router.py:14](backend/tests/test_controller_ai_router.py:14) — imports a deleted module**
   `import backend.routers.controller_ai as controller_ai_module` — that module no longer exists. The test suite is currently in a broken state for this file (and likely `test_controller_ai_service.py`). Either fix the import to point at `chuck.py`/`wiz.py` or delete the tests.

3. **[controller.py:1044-1162](backend/routers/controller.py:1044) — `/admin/golden-reset` is destructive but under-protected**
   Wipes `controls.json`, player profiles, optional MAME hi-scores. Authorization is `require_scope(request, "config")` (default scope for any config write) plus `payload.confirm=True`. A leaked `x-device-id` header is enough to nuke the cabinet. Should require operator PIN or signed token.

4. **[controller.py:760-961](backend/routers/controller.py:760) — `apply_controller_mapping` is a 201-line monolith inside the router**
   Validation, backup, write, MAME inline regenerate, cascade decision — all inline in one HTTP handler. Should delegate to a dedicated `apply_orchestrator` service so the router stays thin and the orchestration is unit-testable in isolation.

5. **[controller_cascade.py](backend/services/controller_cascade.py) — 1,485-line orchestration monolith**
   Mixes path resolution (lines 92-122), format writers (437-648), per-emulator runners (934-1313), and status tracking (1327-1447). The file works but is increasingly dense. Suggested split: `cascade_writers.py` (INI/YAML/JSON/XML/TOML writers), `cascade_runners.py` (per-emulator orchestrators), keep `controller_cascade.py` for the registry + `run_cascade_job` entry point.

### 🟡 Medium

6. **[apiHelpers.js:13](frontend/src/panels/controller/apiHelpers.js:13) — `http://localhost` fallback**
   If `window.location.origin` is unavailable, the frontend silently falls back to `http://localhost`. In Electron's `file://` context this could surprise; consider erroring loudly instead.

7. **GET `/api/local/controller/mapping` is unscoped** ([controller.py:671](backend/services/controller.py))
   The endpoint is read-only, but the mapping reveals all configured pins / button layouts. Consider read-only scope (`audit` or `read-config`) for parity with other panels.

8. **Two parallel persona scaffolds (`wiz/` empty package + `wiz_service.py` flat module)**
   Pick one structure. Either move `wiz_service.py` into `wiz/` and grow the package, or delete the empty `wiz/` directory.

9. **No E2E dry-run mode for the cascade**
   Individual emulators support preview (`preview_tp_config`, MAME `generate()`), but there's no single "show me everything that would change" endpoint. Users must trust the cascade.

10. **RetroArch has no pre-write validation in the generator**
    `validate_retroarch_config()` exists ([line 352](backend/services/retroarch_config_generator.py:352)) but isn't called from the apply path — only the cascade backup catches mistakes.

### 🟢 Low

11. **Console gamepad detection has 3 hardcoded VIDs** (Xbox `0x045e`, etc.). Legitimate, but `gamepad_detector.py` could move them into the JSON profile data instead of constants.

12. **No tests for `mapping_recovery.py`** — fitting, since the module is unfinished, but worth noting.

13. **`frontend/src/components/ControllerWizardPanel.jsx` (642 lines) and `ControllerChuckPanel.jsx` (1,653 lines) are large but cohesive.** Not a refactor priority yet, but ChuckPanel is the larger risk if features keep accruing.

---

## Monolith Alert

| File | Size | Why | Recommended Split |
|------|-----:|-----|-------------------|
| [backend/services/controller_cascade.py](backend/services/controller_cascade.py) | 1,485 LoC | Path resolution + 5 format writers + per-emulator runners + status tracking all in one module | `cascade_writers.py` (INI/YAML/JSON/XML/TOML), `cascade_runners.py` (per-emulator), keep cascade.py for `RUNNER_REGISTRY` + `run_cascade_job` |
| [backend/services/teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py) | 1,358 LoC | 4 canonical schemas + 20+ arcade panel layouts + preview + apply + backup all here | `teknoparrot/schemas.py` (RACING/LIGHTGUN/FIGHTING/GENERIC), `teknoparrot/panel_layouts.py` (per-game), keep main file for `preview/apply` |
| [backend/routers/chuck_hardware.py](backend/routers/chuck_hardware.py) | 1,711 LoC | USB + board sanity + repair + input detection in one router | Split `input_detection` to its own router or service |
| [backend/routers/wizard_mapping.py](backend/routers/wizard_mapping.py) | 1,850 LoC | Learn-wizard + wiring-wizard + click-to-map | Three routers, one per flow |
| [backend/routers/controller.py](backend/routers/controller.py) | 1,758 LoC | Mapping + cascade + MAME-config + golden-reset | Extract `cascade_routes.py` and `mame_config_routes.py` |
| [frontend/src/panels/controller/ControllerChuckPanel.jsx](frontend/src/panels/controller/ControllerChuckPanel.jsx) | 1,653 lines | 30+ useState hooks, arcade layout, sidebar, 6 lane components, all in one component | Extract sidebar + per-lane wrapping into separate components |

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| [backend/services/wiz/](backend/services/wiz/) | Empty Python package (only `__init__.py`, 15 bytes) | Delete the directory; Wiz lives in `wiz_service.py` |
| [backend/services/mapping_recovery.py:431](backend/services/mapping_recovery.py:431) | File ends with `# rest????` mid-implementation | Finish drift narrative + tests OR remove unused stubs |
| [backend/tests/test_controller_ai_router.py](backend/tests/test_controller_ai_router.py) | Imports non-existent `backend.routers.controller_ai` | Re-target tests to `chuck.py`/`wiz.py` or delete |
| [backend/tests/test_controller_ai_service.py](backend/tests/test_controller_ai_service.py) | Likely same broken import (verify) | Same |
| Audit-prompt file list | `controllerAI.js` and `controller_ai.py` referenced but don't exist | Update internal panel documentation to remove stale paths |
| PCSX2 cascade branch ([controller_cascade.py:1091](backend/services/controller_cascade.py:1091)) | Intentionally disabled with comment | Keep — appropriately documented |
| [frontend/src/components/wizard/ArcadeWizard.jsx](frontend/src/components/wizard/ArcadeWizard.jsx) | "Legacy WebSocket wizard (MODULE B)" | Verify if still mounted; if not, archive |

---

## Quick Wins (< 30 min each)

1. **Delete the empty `backend/services/wiz/` directory.** It's a refactor artifact; Wiz lives in `wiz_service.py` at the services root.

2. **Fix or delete the broken AI-router tests.** [test_controller_ai_router.py](backend/tests/test_controller_ai_router.py) imports a module that doesn't exist; the rest of the test suite is fine, but this one is currently a fail-on-import.

3. **Replace `apiHelpers.js:13` `http://localhost` fallback with a thrown error.** Silent fallback to localhost in Electron is a footgun.

4. **Add a `confirm_token` requirement to `/admin/golden-reset`.** Server-issued, 60-second TTL, posted alongside `confirm=True`. Stops accidental wipes from leaked headers.

5. **Add a one-line comment at the bottom of `mapping_recovery.py`** that says what's *intended* to come after `# rest????` — even a `# TODO(chuck): propose_recovery() + explain_drift_with_llm()` is better than the current opaque marker.

6. **Update the audit prompt / panel docs** to remove references to `controllerAI.js` and `controller_ai.py` since both have been refactored away.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [apiHelpers.js](frontend/src/panels/controller/apiHelpers.js) | 13 | `'http://localhost' + path` (silent fallback) | Throw, or read from a `VITE_API_BASE` env var |
| [gamepad_detector.py](backend/services/gamepad_detector.py) | 578 | Microsoft Xbox fallback VID `0x045e:0x028e` | Acceptable (vendor ID is standard) but could be in JSON profile |
| [chuck_hardware.py](backend/routers/chuck_hardware.py) | 129 | `"CANONICAL_BOARD\\{board_key}"` display string | Acceptable (UI-only) |
| [game_input_router.py](backend/services/game_input_router.py) | 55-112 | 40+ platform names hardcoded in sets | Acceptable but consider moving to a `data/platforms.json` for non-code edits |

**Critically: no hardcoded `A:\`, `C:\Users`, machine-specific paths, IP addresses, MAC addresses, or secrets in any of the audited files.** The Controller Wizard subsystem passes the duplication-viability test cleanly — unlike `backend/scripts/install_mame_plugin.py` (flagged in the master audit), the wizard core is fully drive-root-portable.

---

## Endpoint Summary

| Router | Endpoint | Method | Notes |
|--------|----------|--------|-------|
| controller.py | `/mapping/apply` | POST | **The one-button entrypoint** |
| controller.py | `/cascade/apply` | POST | Fan-out to all emulators |
| controller.py | `/cascade/status` | GET | Async job polling |
| controller.py | `/baseline` | GET | Current snapshot |
| controller.py | `/mame-config/preview` | GET | Dry-run MAME XML |
| controller.py | `/mame-config/hot-swap` | POST | Ephemeral session config |
| controller.py | `/admin/golden-reset` | POST | **Destructive — under-protected** |
| controller.py | `/profiles/mapping-override` | POST | ControllerBridge conflict resolution |
| wizard_mapping.py | `/learn-wizard/{start,confirm,save}` | POST | Learn mode |
| wizard_mapping.py | `/wizard/{start,capture,apply,cancel}` | POST | Wiring wizard |
| wizard_mapping.py | `/mapping/set` | POST | Click-to-map single control |
| chuck.py | `/chat` | POST | Anthropic-backed chat |
| chuck.py | `/controller-config-apply/{emulator}` | POST | Targeted per-emulator patch |
| chuck_hardware.py | `/board/{sanity,repair}` | GET/POST | Hardware probing |
| chuck_hardware.py | `/input/{start,stop}` | GET | Input detection lifecycle |
| chuck_hardware.py | `/devices` | GET | USB scan |
| wizard_router.py | `/listen` | WebSocket | Real-time input stream |
| wiz.py | `/chat` | POST | Wiz persona chat (separate from Chuck) |
| autoconfig.py | `/{detect,mirror}` | POST | Device profile mirror |

**Naming consistency: excellent.** All routers use `/resource/{action}` kebab-case. No drift from the convention.

---

## Verdict

The Controller Wizard panel is **closer to 85% than 95%**, and that's a generous reading. The cascade is real, the per-emulator generators are real, the baseline + conflict-detection layer is real — but the "Chuck self-heals" headline feature is currently a `# rest????` comment in [mapping_recovery.py:431](backend/services/mapping_recovery.py:431). Until that gap is closed (LLM-narrated drift + autonomous detection trigger), the wizard is an excellent *one-button-apply* tool that happens to ship next to a chat surface, not an AI mechanic.

Recommended next sprint: finish `mapping_recovery.py`, wire its `MappingRecoveryResult` into a Chuck tool call, delete the empty `wiz/` package and the broken tests, and add an operator-PIN guard to `/admin/golden-reset`.
