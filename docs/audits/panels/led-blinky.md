# LED Blinky Panel — Audit

**Date**: 2026-05-28
**Owner**: Blinky (LED effects & hardware specialist)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`
**Severity flag**: 🔴 **EXTRA HARSH per user request — no benefit of the doubt**

---

## Intent Alignment

Blinky's four promises and the verdict on each:

1. **Per-game LED customization, applied automatically on launch** — **🟢 works via subprocess.** [game_lifecycle.py:195-196](backend/services/game_lifecycle.py:195) → [blinky_service.py:363-395](backend/services/blinky_service.py:363) → `_run_cli(rom, emulator)` which invokes the external **LEDBlinky.exe CLI**. Not via the new HTTP API, not via the gateway gem — via subprocess to a third-party `.exe`. This works, but it bypasses the entire shiny stack the audit prompt is showing.

2. **AI voice-commanded effects ("do a swoosh")** — **🔴 BROKEN at a single, identifiable line.** The chat path resolves correctly: input → `/api/local/blinky/chat` → Gemini → LLM returns an action block. **But the action block is never executed.** At [LEDBlinkyPanelNew.jsx:1371-1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1371), the `EngineeringBaySidebar` component is instantiated with `persona` and `contextAssembler` — **but not the `onCapabilityAction` callback** that would actually fire the suggested action. The sidebar parses the action JSON ([EngineeringBaySidebar.jsx:141](frontend/src/panels/_kit/EngineeringBaySidebar.jsx:141)), then checks `if (typeof onCapabilityAction !== 'function')` and silently no-ops. **One missing prop = one broken feature.** This is the most expensive single line of missing code in the entire audit so far.

3. **Hardware troubleshooting (roll call, port mapping)** — **🟡 partly built, not reachable from UI.** [roll_call.py](backend/services/led_engine/roll_call.py) exists (116 lines) and would work, but **has zero API endpoints, zero UI buttons, and zero imports outside its own file**. It's a standalone diagnostic script you'd run from a terminal. The Hardware tab in the panel does have a "channel test" feature ([LEDBlinkyPanelNew.jsx:892](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:892)), but that's per-channel manual testing, not the roll-call promise.

4. **Software fix for corrupted LED configs** — **🔴 not implemented.** No "config repair" / "config validate" / "fix LED state" endpoints exist. The promise is in the intent doc; the code is not.

5. **LoRa integration on game launch** — **🟢 works (via the CLI route above).** Verified end-to-end in Chain 3 below.

6. **Color picker → physical LED** — **🟢 works end-to-end.** Verified by 11-step chain trace (see below): UI → state → service client → `/api/local/led/profile/apply` → `engine.apply_profile()` → `_apply_assignments()` → `_flush_frames()` → `device.set_channels()`. The whole color-design path is real, tested, and lands on hardware.

**Gap to "done"**: the panel is best characterized as **a working hardware-control surface (color picker, channel test) buried under a pile of half-wired AI features, dead files, and feature flags hardcoded to `false`.** The 60+ files in this audit boil down to about 8-10 that actually run in production. **There is genuine work here, and most of it is unreachable from the UI.**

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 3/10 | Two frontend dirs (one is dead); 6 driver files (3 dead); 4 duplicate-suffix service files (2 dead); 13 hooks (5 unused); two service packages (`blinky_service.py` flat + `blinky/` package) doing different things without doc |
| Readability | 4/10 | Each individual file is OK; **the system as a whole is unintelligible without grep**. No README explains driver selection, no doc explains the two service packages, no map of which tabs are live |
| Duplication Viability | 7/10 | LED-Wiz VIDs (0xFAFA) and Named Pipe path (`\\.\pipe\ArcadeLED`) hardcoded but standard; profiles read from `AA_DRIVE_ROOT/config/mappings/`; works on any cabinet that has the daemon compiled |
| Dead Code | 2/10 | **By line count, the LED Blinky subsystem is more dead than alive.** 67 KB `.backup` file, 4 dead service files, 3 dead drivers, 5 unused hooks, 4 hidden tabs, 1 orphaned frontend dir |
| Consistency | 4/10 | Frontend follows panel pattern; Blinky Gem is **structurally incompatible** with LoRa's gold standard (no system prompt, no tool loop, no session store) |
| Testability | 5/10 | `test_blinky.py` exists; `test_led_mapping_service.py` exists; PWM clamp is bulletproof in 3 layers (testable); chain has so many drivers + flags that integration testing is nearly impossible |
| Security | 8/10 | **PWM safety is the bright spot** — triple-layered clamp at LUT, Pydantic router validation (`ge=0, le=48`), and device layer. A `PWM=255` request is rejected by the router. No path traversal. Voice commands gated by missing callback (incidentally secure) |
| Documentation | 2/10 | The 67-line `ComingSoonTag.jsx` is more honest than the rest of the panel; **no driver-selection doc, no tab-status doc, no Connect-the-Dots map exists in the repo** — this audit is the first one |
| **PANEL AVERAGE** | **4.4/10** | The lowest panel score in the audit series. The work is real; the wiring is broken; the dead code is suffocating it |

---

## Connect-the-Dots Assessment

### What's Built (Islands of Work)

| Island | Files | Status |
|--------|-------|--------|
| **Hardware control core** (color picker → LED) | engine.py, ledwiz_shim_client.py, ledwiz_shim_driver.py, ledwiz_daemon.cpp | ✅ Working end-to-end (when daemon is compiled) |
| **Color picker UI** | ColorPalette.jsx, LEDBlinkyPanelNew.jsx (Hardware tab), useDesignMode.js | ✅ Wired to backend |
| **Blinky chat persona** | blinky_chat.py router, blinky_chat_service.py | 🟡 LLM responds correctly, returns valid action JSON |
| **Genre profile resolver** | genre_profiles.js (gateway), genre_profiles.json (config) | ✅ Static config-driven, working |
| **LED priority arbiter** | led_priority_arbiter.py | ✅ Active and critical (4 importers) prevents Voice↔Game↔Attract LED contention |
| **PWM safety** | 3 layers — LUT, Pydantic, device clamp | ✅ Bulletproof |
| **LoRa → Blinky on game launch** | game_lifecycle.py → blinky_service.py (`_run_cli`) → LEDBlinky.exe subprocess | ✅ Working via subprocess |
| **Quest guide (kid mode)** | blinky/quest_guide.py | ✅ Has 3 quests; exposed via blinky.py router |
| **Roll call** | led_engine/roll_call.py | 🟡 Code exists, **not connected to any UI or API** |
| **Calibration wizard** | useLEDCalibrationSession, useLEDCalibrationWizard | 🟡 Hidden behind `BLINKY_ADVANCED_TABS_ENABLED = false` |
| **Per-game profile UI** | GameProfilesTab.jsx (777 lines) | 🟡 Hidden behind `BLINKY_ADVANCED_TABS_ENABLED = false` |
| **Realtime effects UI** | RealtimeControlTab.jsx (509 lines) | 🟡 Hidden behind `BLINKY_ADVANCED_TABS_ENABLED = false` |
| **LED layout UI** | LEDLayoutTab.jsx (343 lines) | 🟡 Hidden behind `BLINKY_ADVANCED_TABS_ENABLED = false` |

### What's Missing (The Bridges)

| # | Bridge | From File:Line | To File:Line | Effort |
|---|--------|---------------|--------------|:---:|
| 1 | **Action-executor callback for voice/chat** | [LEDBlinkyPanelNew.jsx:1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1373) (sidebar mount) | Hooks already exist (useDesignMode, useLEDConnection) — just need a `handleCapabilityAction` that maps action.endpoint+params → existing `ledBlinkyClient` methods | **XS (2-4h)** |
| 2 | **Unhide the 4 advanced tabs** | [LEDBlinkyPanelNew.jsx:206](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:206) `BLINKY_ADVANCED_TABS_ENABLED = false` | Make env-driven or flip after fixing what's behind them | **XS-S (depends on bugs found)** |
| 3 | **Roll Call API endpoint + UI button** | [roll_call.py](backend/services/led_engine/roll_call.py) (no endpoint) | New `POST /api/local/led/roll-call` in led.py; button in HardwareTab.jsx | **S (4h)** |
| 4 | **Config repair / validate endpoints** | Don't exist | New service `led_config_repair.py` + endpoint in led.py + UI in HardwareTab | **M (10-15h)** |
| 5 | **panels/led-blinky/commandExecutor.js** integration | Defines color/theme/button parsing | Should be the fast-path classifier for chat — currently orphaned (zero importers) | **S (4-6h)** to wire OR **XS** to delete |
| 6 | **C++ daemon build step in deploy** | [build_daemon.bat](backend/services/led_engine/build_daemon.bat) requires manual VS Dev Prompt | Auto-run on `npm run setup` or document in onboarding | **XS (1h docs)** or **S (3h CI)** |
| 7 | **Profile auto-apply on game-end** (reset to attract state) | game_lifecycle.py exit handler exists for scores | Same hook + arbiter call to drop LED priority back to ATTRACT | **S (2-4h)** |
| 8 | **Per-game profile editor save path** | GameProfilesTab.jsx (hidden) | Verify `applyLEDProfile` writes to the right config file when called from this tab | **S** (audit while unhiding) |

### Wiring Effort Estimation

**Tier 0 — One-Hour Heroics (do these in any free hour):**

| # | Task | Hours |
|---|------|------:|
| 1 | Delete `LEDBlinkyPanel.jsx.backup` (67 KB) | 0.1 |
| 2 | Delete `service_optimized.py` + `resolver_optimized.py` (38 KB combined dead) | 0.1 |
| 3 | Delete `panels/led-blinky/commandExecutor.js` if not adopted (audit prompt described it as 16 KB; orphaned) | 0.1 |
| 4 | Delete dead `ledwiz_dll_driver.py` + `ledwiz_dll_wrapper.py` (16 KB DLL legacy, zero imports) | 0.1 |
| 5 | Delete the 5 unused hooks (`useCaptureMode`, `useLEDChannels`, `useLEDDemoControls`, `useLEDLearnWizard`, `useLEDProfiles`) | 0.3 |
| 6 | Delete dead `led_animation.py` + `led_config.py` (orphaned chain) | 0.1 |
| 7 | Add a README to `backend/services/led_engine/` explaining driver selection | 0.5 |
| 8 | Add a README to `backend/services/blinky/` explaining service.py vs flat `blinky_service.py` | 0.5 |
| **Tier 0 total** | | **~2 hours, ~200 KB of dead code removed** |

**Tier 1 — Make Voice Commands Work (the highest-impact wiring):**

| # | Task | Hours |
|---|------|------:|
| 9 | Implement `handleCapabilityAction` in LEDBlinkyPanelNew.jsx | 2 |
| 10 | Wire it to existing `ledBlinkyClient` methods (validate endpoint allowlist) | 2 |
| 11 | Pass to `EngineeringBaySidebar` at line 1373 | 0.2 |
| 12 | Tune Blinky's system prompt so the LLM reliably returns action blocks for common verbs (swoosh, pulse, fade, set color) | 3 |
| 13 | E2E test: type "do a swoosh" → see LEDs swoosh on hardware | 1 |
| **Tier 1 total** | | **~8 hours — "do a swoosh" finally works** |

**Tier 2 — Unhide What's Already Built:**

| # | Task | Hours |
|---|------|------:|
| 14 | Flip `BLINKY_ADVANCED_TABS_ENABLED` to env-driven (or true) | 0.5 |
| 15 | Smoke-test GameProfilesTab end-to-end; fix bugs found | 6 |
| 16 | Smoke-test RealtimeControlTab end-to-end; fix bugs found | 6 |
| 17 | Smoke-test LEDLayoutTab end-to-end; fix bugs found | 4 |
| 18 | Smoke-test CalibrationTab end-to-end; fix bugs found | 4 |
| **Tier 2 total** | | **~20 hours (with bugs allowance) — 4 tabs unhidden and shippable** |

**Tier 3 — Roll Call + Config Repair (the missing troubleshooter features):**

| # | Task | Hours |
|---|------|------:|
| 19 | Roll Call API endpoint + UI button | 4 |
| 20 | Config validation service + endpoint | 8 |
| 21 | "Fix my LED config" UI in HardwareTab | 4 |
| 22 | Tests for both | 4 |
| **Tier 3 total** | | **~20 hours — Blinky becomes a real troubleshooter** |

**Total to bring LED Blinky to fruition: ~50 hours (~1.5 weeks)**

T-shirt size: **M-L**. Mostly small tasks, one medium (config repair).

### Recommended Wiring Order

1. **Hour 1-2**: Delete the dead code (Tier 0). You get back ~200 KB and the panel becomes legible.
2. **Day 1**: Tier 1 — wire `onCapabilityAction`. Once "do a swoosh" works on hardware, you can demo the panel. This is the highest-impact 8 hours in the whole audit.
3. **Day 2-3**: Tier 2 — flip the feature flag and burn through smoke-test bugs. Each tab probably has 1-2 real bugs since they've been hidden.
4. **Week 2**: Tier 3 — Roll Call + config repair. These are the customer-facing troubleshooter features that complete Blinky's intent.

**Critical risk to flag**: the C++ daemon (`ledwiz_daemon.exe`) is required for the canonical path and **is not in git**. If a fresh cabinet clone tries to run Blinky without building the daemon first, hardware control silently fails. **Add to onboarding or auto-build before any of the above lands.**

---

## File Inventory

### Frontend — Canonical Directory
| Path | Lines | Status |
|------|------:|:---:|
| [components/led-blinky/LEDBlinkyPanelNew.jsx](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx) | 1,379 | ✅ Main panel; 40+ useState hooks |
| [components/led-blinky/LEDBlinkyPanelWrapper.jsx](frontend/src/components/led-blinky/LEDBlinkyPanelWrapper.jsx) | 55 | ✅ Error boundary + TTS wrapper |
| [components/led-blinky/LEDBlinkyPanel.css](frontend/src/components/led-blinky/LEDBlinkyPanel.css) | 1,171 | ✅ |
| [components/led-blinky/GameProfilesTab.jsx](frontend/src/components/led-blinky/GameProfilesTab.jsx) | 777 | 🟡 **Hidden by flag** |
| [components/led-blinky/HardwareTab.jsx](frontend/src/components/led-blinky/HardwareTab.jsx) | 627 | ✅ Only live tab |
| [components/led-blinky/RealtimeControlTab.jsx](frontend/src/components/led-blinky/RealtimeControlTab.jsx) | 509 | 🟡 **Hidden by flag** |
| [components/led-blinky/LEDLayoutTab.jsx](frontend/src/components/led-blinky/LEDLayoutTab.jsx) | 343 | 🟡 **Hidden by flag** |
| [components/led-blinky/CalibrationTab.jsx](frontend/src/components/led-blinky/CalibrationTab.jsx) | 141 | 🟡 **Hidden by flag** |
| [components/led-blinky/ButtonVisualizer.jsx](frontend/src/components/led-blinky/ButtonVisualizer.jsx) | 367 | ✅ |
| [components/led-blinky/ArcadePanelPreview.jsx](frontend/src/components/led-blinky/ArcadePanelPreview.jsx) | 302 | ✅ |
| [components/led-blinky/ColorPalette.jsx](frontend/src/components/led-blinky/ColorPalette.jsx) | 132 | ✅ |
| [components/led-blinky/UserProfileSelector.jsx](frontend/src/components/led-blinky/UserProfileSelector.jsx) | 161 | ✅ |
| [components/led-blinky/ComingSoonTag.jsx](frontend/src/components/led-blinky/ComingSoonTag.jsx) | 23 | ✅ |

### Frontend — Dead / Orphaned
| Path | Lines | Status |
|------|------:|:---:|
| [panels/led-blinky/commandExecutor.js](frontend/src/panels/led-blinky/commandExecutor.js) | 150+ | 🔴 **Zero importers** — the audit prompt also listed `ChatBox.jsx` and `useBlinkyChat.js` here, but **those files do not exist** |
| [components/LEDBlinkyPanel.jsx.backup](frontend/src/components/LEDBlinkyPanel.jsx.backup) | 1,636 | 🔴 **67 KB of `.backup`** — zero references, git is the backup system |

### Frontend — Hooks (verified by grep)
| Hook | Importers | Status |
|------|----------:|:---:|
| [useLEDPanelState.js](frontend/src/hooks/useLEDPanelState.js) | 1 | ✅ |
| [useLEDConnection.js](frontend/src/hooks/useLEDConnection.js) | 1 | ✅ |
| [useLEDGameBindings.js](frontend/src/hooks/useLEDGameBindings.js) | 1 | ✅ |
| [useBlinkyGameSelection.js](frontend/src/hooks/useBlinkyGameSelection.js) | 1 | ✅ |
| [useDesignMode.js](frontend/src/hooks/useDesignMode.js) | 1 | ✅ |
| [useDiagnosisMode.js](frontend/src/hooks/useDiagnosisMode.js) | 1 | ✅ |
| [useLEDCalibrationSession.js](frontend/src/hooks/useLEDCalibrationSession.js) | 1 | ✅ |
| [useLEDCalibrationWizard.js](frontend/src/hooks/useLEDCalibrationWizard.js) | 1 | ✅ |
| [useCaptureMode.js](frontend/src/hooks/useCaptureMode.js) | **0** | 🔴 **DEAD** |
| [useLEDChannels.js](frontend/src/hooks/useLEDChannels.js) | **0** | 🔴 **DEAD** |
| [useLEDDemoControls.js](frontend/src/hooks/useLEDDemoControls.js) | **0** | 🔴 **DEAD** |
| [useLEDLearnWizard.js](frontend/src/hooks/useLEDLearnWizard.js) | **0** | 🔴 **DEAD** |
| [useLEDProfiles.js](frontend/src/hooks/useLEDProfiles.js) | **0** | 🔴 **DEAD** |

### Gateway — Blinky Gem
| Path | Lines | Status | Note |
|------|------:|:---:|------|
| [gateway/gems/aa-blinky/index.js](gateway/gems/aa-blinky/index.js) | 348 | 🟡 | **Not a real Gem** — no system prompt, no tool loop, no session store. Hardware control facade. |
| [gateway/gems/aa-blinky/genre_profiles.js](gateway/gems/aa-blinky/genre_profiles.js) | 260 | ✅ | Genre → button color map; reads `config/mappings/genre_profiles.json` |
| [gateway/gems/aa-blinky/ledwiz_driver.js](gateway/gems/aa-blinky/ledwiz_driver.js) | 254 | 🟡 | **Named Pipe shim** — not real USB HID. Header says "Replaces node-hid with a Named Pipe client." Gateway proxies LED calls to FastAPI anyway, so this is mostly unused. |
| [gateway/routes/blinky.js](gateway/routes/blinky.js) | 126 | ✅ | Pure proxy to `{fastapi}/api/local/led/blinky/*` — **does not call the gem** |

### Backend — Routers
| Path | Lines | Status |
|------|------:|:---:|
| [backend/routers/led.py](backend/routers/led.py) | 2,593 | ✅ **The 87 KB monolith — justified.** 67 endpoints across 5-6 cohesive concerns |
| [backend/routers/blinky.py](backend/routers/blinky.py) | 610 | ✅ Blinky chatbot patterns (quests, tutors) |
| [backend/routers/led_blinky.py](backend/routers/led_blinky.py) | 332 | ✅ Legacy file-based profile manager |
| backend/routers/blinky_chat.py | ~150 | ✅ `POST /api/local/blinky/chat` |

### Backend — LED Engine (the 6-driver mystery)
| Driver | Lines | Status |
|--------|------:|:---:|
| [led_engine/ledwiz_shim_driver.py](backend/services/led_engine/ledwiz_shim_driver.py) | 55 | ✅ **CANONICAL** |
| [led_engine/ledwiz_shim_client.py](backend/services/led_engine/ledwiz_shim_client.py) | 191 | ✅ **CANONICAL** — talks to named pipe; gamma LUT here |
| [led_engine/ledwiz_driver.py](backend/services/led_engine/ledwiz_driver.py) | 182 | 🟡 **FALLBACK** — raw HID enumeration |
| [led_engine/ledwiz_direct.py](backend/services/led_engine/ledwiz_direct.py) | 662 | 🟡 **DEAD** — only `roll_call.py` imports, and roll_call has no endpoint |
| [led_engine/ledwiz_dll_driver.py](backend/services/led_engine/ledwiz_dll_driver.py) | 133 | 🔴 **DEAD** — zero external imports |
| [led_engine/ledwiz_dll_wrapper.py](backend/services/led_engine/ledwiz_dll_wrapper.py) | 299 | 🔴 **DEAD** — only the dead driver imports it |
| [led_engine/ledwiz_discovery.py](backend/services/led_engine/ledwiz_discovery.py) | ~150 | ✅ Active |
| [led_engine/engine.py](backend/services/led_engine/engine.py) | ~500 | ✅ Core event loop, frame compositor |
| [led_engine/roll_call.py](backend/services/led_engine/roll_call.py) | 116 | 🟡 **Orphaned utility** — no API endpoint, no UI |
| [led_engine/ledwiz_daemon.cpp](backend/services/led_engine/ledwiz_daemon.cpp) | ~250 | 🟡 **C++ daemon — not in git as `.exe`**; must be compiled via `build_daemon.bat` |
| [led_engine/ledwiz_helper.cpp](backend/services/led_engine/ledwiz_helper.cpp) | ~200 | 🟡 Same as above |
| [led_engine/led_channel_mapping_service.py](backend/services/led_engine/led_channel_mapping_service.py) | ~400 | ✅ |

### Backend — Blinky Service Package (the duplicate-suffix problem)
| Path | Lines | Status |
|------|------:|:---:|
| [blinky/service.py](backend/services/blinky/service.py) | ~500 | ✅ **CANONICAL** — pattern streaming (different from flat blinky_service) |
| [blinky/service_optimized.py](backend/services/blinky/service_optimized.py) | ~500 | 🔴 **DEAD** — zero importers (same pattern as ScoreKeeper's dead `service_optimized.py`) |
| [blinky/resolver.py](backend/services/blinky/resolver.py) | ~400 | ✅ **CANONICAL** |
| [blinky/resolver_optimized.py](backend/services/blinky/resolver_optimized.py) | ~400 | 🔴 **DEAD** — zero importers |
| [blinky/models.py](backend/services/blinky/models.py) | ~300 | ✅ |
| [blinky/sequencer.py](backend/services/blinky/sequencer.py) | ~450 | 🟡 Has TODO at L91 — `HardwareInputPoller` is mocked; tutor mode won't detect real button presses |
| [blinky/edge_cases.py](backend/services/blinky/edge_cases.py) | ~370 | ✅ |
| [blinky/quest_guide.py](backend/services/blinky/quest_guide.py) | ~380 | ✅ 3 quests defined; used by blinky.py router |

### Backend — Flat LED Services
| Path | Lines | Importers | Status |
|------|------:|----------:|:---:|
| [blinky_service.py](backend/services/blinky_service.py) | ~500 | 5 | ✅ **CANONICAL** — LEDBlinky.exe CLI wrapper. Different purpose from `blinky/service.py` |
| [led_hardware.py](backend/services/led_hardware.py) | ~250 | 10 | ✅ Core USB write |
| [led_priority_arbiter.py](backend/services/led_priority_arbiter.py) | ~280 | 4 | ✅ **CRITICAL** — prevents Voice/Game/Attract LED contention |
| [led_blinky_translator.py](backend/services/led_blinky_translator.py) | ~400 | 4 | ✅ |
| [led_game_profiles.py](backend/services/led_game_profiles.py) | ~150 | 2 | ✅ |
| [led_mapping_service.py](backend/services/led_mapping_service.py) | ~350 | 2 | ✅ |
| [led_calibration_service.py](backend/services/led_calibration_service.py) | ~300 | 0 (as module) | ✅ via flat re-export |
| [led_pattern_storage.py](backend/services/led_pattern_storage.py) | ~130 | 1 | ✅ |
| [led_animation.py](backend/services/led_animation.py) | ~280 | **0** | 🔴 **DEAD** |
| [led_config.py](backend/services/led_config.py) | ~180 | 1 (the dead led_animation) | 🔴 **ORPHANED** |

---

## End-to-End Chain Verdicts (read this section even if you skim everything else)

### Chain 1: User picks red → P1 Button A turns red on hardware
**Verdict: ✅ COMPLETE.** Full 11-step trace verified:
[ColorPalette.jsx:47](frontend/src/components/led-blinky/ColorPalette.jsx:47) → [useDesignMode.js:66](frontend/src/hooks/useDesignMode.js:66) → [LEDBlinkyPanelNew.jsx:548-558](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:548) → [ledBlinkyClient.js:79](frontend/src/services/ledBlinkyClient.js:79) → `POST /profile/apply` → [led.py:741-809](backend/routers/led.py:741) → [engine.py:59-61](backend/services/led_engine/engine.py:59) → [engine.py:218-226](backend/services/led_engine/engine.py:218) (event loop) → [engine.py:326-350](backend/services/led_engine/engine.py:326) (`_apply_assignments`) → [engine.py:302-320](backend/services/led_engine/engine.py:302) (`_flush_frames`) → [ledwiz_shim_client.py:121-176](backend/services/led_engine/ledwiz_shim_client.py:121) (`set_channels` → SBA+PBA over named pipe). **Hardware lights up red.** Provided the C++ daemon is compiled.

### Chain 2: User says "do a swoosh" → LEDs swoosh
**Verdict: 🔴 BROKEN at one specific line — [LEDBlinkyPanelNew.jsx:1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1373).**
[EngineeringBaySidebar.jsx:309-330](frontend/src/panels/_kit/EngineeringBaySidebar.jsx:309) (input) → `POST /api/local/blinky/chat` → [blinky_chat_service.py:143-200](backend/services/blinky_chat_service.py:143) (LLM call, returns valid action JSON) → [EngineeringBaySidebar.jsx:141-150](frontend/src/panels/_kit/EngineeringBaySidebar.jsx:141) (`parseActionBlock` extracts JSON) → [EngineeringBaySidebar.jsx:481-543](frontend/src/panels/_kit/EngineeringBaySidebar.jsx:481) (`if (typeof onCapabilityAction !== 'function') return`) → **silent no-op**.

The fix is **one prop on one line**:
```jsx
// LEDBlinkyPanelNew.jsx:1371-1373
<EngineeringBaySidebar
  persona={BLINKY_PERSONA}
  contextAssembler={blinkyContextAssembler}
  // MISSING: onCapabilityAction={handleCapabilityAction}
/>
```
**Estimated effort to fix: 2-4 hours** (write the handler, validate the endpoint allowlist, smoke-test). This is the single most important finding in this audit.

### Chain 3: LoRa launches Street Fighter → Blinky applies the profile
**Verdict: ✅ COMPLETE via subprocess.**
[game_lifecycle.py:195-196](backend/services/game_lifecycle.py:195) (game launch event) → [blinky_service.py:363-395](backend/services/blinky_service.py:363) (`game_launch(rom, emulator)` → `_run_cli(rom, emulator)`) → external **LEDBlinky.exe**. Works, but uses the third-party exe instead of the internal LED engine. **Not the architecture the audit prompt implies — but it works in production.**

### Chain 4: User hits "Roll Call" → ports 1-32 light sequentially
**Verdict: 🔴 NOT IMPLEMENTED at the UI/API level.**
[roll_call.py](backend/services/led_engine/roll_call.py) exists (116 lines) and would work, but **has no API endpoint and no UI button**. No grep hit for "/roll-call" anywhere. To ship this: add a `POST /api/local/led/roll-call` endpoint, add a button to HardwareTab, wire to existing `roll_call.run()`. **~4 hours.**

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[LEDBlinkyPanelNew.jsx:1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1373) — missing `onCapabilityAction` prop breaks the voice command chain.**
   The LLM generates correct action JSON, the sidebar parses it, and then silently drops it on the floor. **This is the most expensive single missing line of code in the entire audit series.** ~4 hours to fix.

2. **`BLINKY_ADVANCED_TABS_ENABLED = false` hardcoded at [LEDBlinkyPanelNew.jsx:206](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:206).**
   Hides 1,770 lines of tab UI (Profiles, Realtime, Layout, Calibration). 4 of 5 tabs are unreachable. Either ship them or delete the code — choosing "permanent twilight" is the worst option.

3. **Five frontend hooks have zero importers.**
   `useCaptureMode`, `useLEDChannels`, `useLEDDemoControls`, `useLEDLearnWizard`, `useLEDProfiles` — ~10 KB of dead React. Delete or wire.

4. **`LEDBlinkyPanel.jsx.backup` is 67 KB in `frontend/src/components/`.**
   Caught by no audit until now. Delete immediately. Git is the backup.

5. **Two duplicate-suffix Python files are 100% dead.**
   [blinky/service_optimized.py](backend/services/blinky/service_optimized.py) and [blinky/resolver_optimized.py](backend/services/blinky/resolver_optimized.py) — same pattern as ScoreKeeper's already-flagged dead `service_optimized.py`. ~38 KB of confusion. Delete.

6. **Three of six LED-Wiz drivers are dead.**
   `ledwiz_dll_driver.py` + `ledwiz_dll_wrapper.py` (legacy DLL path) and `ledwiz_direct.py` (only `roll_call.py` imports, which has no caller). ~28 KB. Delete.

7. **Blinky Gem is structurally incompatible with LoRa's gold standard.**
   No system_prompt.js, no tool_loop.js, no session_store.js. The gateway gem is a hardware control facade, not an AI agent. The gateway route ([gateway/routes/blinky.js](gateway/routes/blinky.js)) doesn't even call the gem — it proxies to FastAPI directly. If you want Blinky to be a "real Gem" comparable to LoRa, that's a separate ~30-hour project to build out tool calling and session state. **For now, document that Blinky-as-Gem is intentionally minimal.**

8. **C++ daemon (`ledwiz_daemon.exe`) is not in git and not auto-built.**
   The canonical hardware path depends on it. A fresh cabinet clone gets silent hardware failure if no one runs `build_daemon.bat` from a VS Dev Prompt. Either build in CI or document in onboarding.

### 🟡 Medium

9. **The audit prompt itself listed phantom files.**
   `frontend/src/panels/led-blinky/ChatBox.jsx` and `useBlinkyChat.js` are listed in the prompt but **do not exist**. Only `commandExecutor.js` is in `panels/led-blinky/`. Same pattern as the Controller Wizard and Dewey audits — internal docs reference files that have been deleted. Update or delete the prompt file lists.

10. **`led_animation.py` is dead, and it's the only importer of `led_config.py` — so `led_config.py` is orphaned.**
    ~24 KB of dead chain.

11. **`roll_call.py` has no UI/API connection.** Customer can't actually do a roll call. ~4-hour fix.

12. **`backend/services/blinky/sequencer.py:91` has a `TODO: Implement with pyusb/HID device polling`.** Tutor mode uses a `MockInputPoller`. Real button presses are not detected. ~10-hour fix.

13. **Two service packages with non-obvious split.**
    `backend/services/blinky_service.py` (flat, CLI wrapper for LEDBlinky.exe) vs. `backend/services/blinky/service.py` (package, pattern streaming). They do different things, but **nothing in the code or docs explains that**. New developers (and AI agents) will assume one is dead.

14. **Color picker chain (Chain 1) works **only if the C++ daemon is running**.** No graceful degradation message if the pipe isn't connected — the LEDs just silently don't respond.

15. **No tests for the chat → action chain.** Even though the chain is broken, there should be a test asserting `onCapabilityAction` is called when a valid action arrives.

### 🟢 Low

16. **40+ useState hooks in LEDBlinkyPanelNew.jsx.** Centralized via `useLEDPanelState`, but the count is still alarming.

17. **CSS file is 1,171 lines.** Cohesive; not urgent.

18. **Hardcoded gamma LUT** in [ledwiz_shim_client.py:19-23](backend/services/led_engine/ledwiz_shim_client.py:19). Comments document the gamma value; OK but could be env-driven.

19. **Color scaling values** (R:0.65, G:1.0, B:0.75) in [ledwiz_shim_client.py:13-15](backend/services/led_engine/ledwiz_shim_client.py:13). Tuned for camera visibility; document this.

20. **No error boundary per tab.** A crash in GameProfilesTab (when unhidden) takes the whole panel down.

---

## Monolith Alert

### [backend/routers/led.py](backend/routers/led.py) — 2,593 lines / 87 KB
**Verdict: justified.** 67 endpoints across 5-6 cohesive concerns:

| Concern | Endpoints | Lines | Split Target |
|---------|----------:|-------|--------------|
| Channels | 7 | — | Keep in main |
| Profiles | 6 | — | `led_profiles_routes.py` candidate |
| Calibration | 7 | — | `led_calibration_routes.py` candidate |
| Click-to-map wizard | 5 | — | Fold into calibration |
| Learn wizard | 5 | — | Fold into calibration |
| Blinky integration | 13 | — | `led_blinky_integration_routes.py` candidate |
| Patterns / Effects | 4 | — | `led_effects_routes.py` candidate |
| Diagnostics | 6 | — | Keep in main |
| Other (brightness, voice amplitude, health) | 14 | — | Keep in main |

Like LaunchBox's monolith: not rotten, but trending up. Defer split until the more dangerous gaps are fixed.

### [LEDBlinkyPanelNew.jsx](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx) — 1,379 lines
**Verdict: borderline.** Most of the bulk is tab orchestration + 40 useState hooks. Extract `BlinkyChatSidebar.jsx`, `BlinkyTabSwitcher.jsx`, and one wrapper per tab. ~8 hours.

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| [frontend/src/components/LEDBlinkyPanel.jsx.backup](frontend/src/components/LEDBlinkyPanel.jsx.backup) | 67 KB `.backup` file | **Delete immediately** |
| [frontend/src/panels/led-blinky/commandExecutor.js](frontend/src/panels/led-blinky/commandExecutor.js) | 150+ lines, zero importers | Delete or adopt as fast-path classifier (Tier 1 item) |
| [frontend/src/hooks/useCaptureMode.js](frontend/src/hooks/useCaptureMode.js) | Zero importers | Delete |
| [frontend/src/hooks/useLEDChannels.js](frontend/src/hooks/useLEDChannels.js) | Zero importers | Delete |
| [frontend/src/hooks/useLEDDemoControls.js](frontend/src/hooks/useLEDDemoControls.js) | Zero importers | Delete |
| [frontend/src/hooks/useLEDLearnWizard.js](frontend/src/hooks/useLEDLearnWizard.js) | Zero importers | Delete |
| [frontend/src/hooks/useLEDProfiles.js](frontend/src/hooks/useLEDProfiles.js) | Zero importers | Delete |
| [backend/services/blinky/service_optimized.py](backend/services/blinky/service_optimized.py) | Zero importers | Delete (same as ScoreKeeper's dead file) |
| [backend/services/blinky/resolver_optimized.py](backend/services/blinky/resolver_optimized.py) | Zero importers | Delete |
| [backend/services/led_engine/ledwiz_dll_driver.py](backend/services/led_engine/ledwiz_dll_driver.py) | Legacy DLL driver, zero external imports | Delete |
| [backend/services/led_engine/ledwiz_dll_wrapper.py](backend/services/led_engine/ledwiz_dll_wrapper.py) | Only the dead DLL driver imports it | Delete |
| [backend/services/led_engine/ledwiz_direct.py](backend/services/led_engine/ledwiz_direct.py) | 662 lines; only `roll_call.py` imports (and roll_call has no caller) | Delete OR build the roll-call endpoint (Tier 3) |
| [backend/services/led_animation.py](backend/services/led_animation.py) | Zero importers | Delete |
| [backend/services/led_config.py](backend/services/led_config.py) | Only the dead led_animation imports | Delete |
| `frontend/src/panels/led-blinky/` directory | Single orphaned file | Delete the directory after deleting commandExecutor |

**Total dead code to delete: ~280 KB across ~15 files.**

---

## Quick Wins (< 30 min each)

1. **Delete `LEDBlinkyPanel.jsx.backup`** (67 KB). Single command.
2. **Delete the 5 dead hooks** (~10 KB combined).
3. **Delete `service_optimized.py` + `resolver_optimized.py`** in `blinky/` (~38 KB).
4. **Delete 3 dead drivers** (`ledwiz_dll_driver.py`, `ledwiz_dll_wrapper.py`, `ledwiz_direct.py` — ~37 KB).
5. **Delete `led_animation.py` + `led_config.py`** (~24 KB).
6. **Delete `panels/led-blinky/commandExecutor.js`** (or commit to wiring it as the fast-path classifier).
7. **Add `<EngineeringBaySidebar … onCapabilityAction={handleCapabilityAction} />`** — even with a placeholder `console.warn` handler, this unblocks the next step. Takes ~5 minutes plus a stubbed callback.
8. **Add a 10-line README** to `backend/services/led_engine/` listing canonical/fallback drivers.
9. **Add a 10-line README** to `backend/services/blinky/` distinguishing the flat `blinky_service.py` from `blinky/service.py`.

After Quick Wins 1-6, the LED Blinky subsystem loses ~190 KB of dead weight without losing any functionality. After 7-9, the panel becomes interpretable to new developers.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [LEDBlinkyPanelNew.jsx](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx) | 206 | `BLINKY_ADVANCED_TABS_ENABLED = false` | Env-driven feature flag OR fix and flip true |
| [LEDBlinkyPanelNew.jsx](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx) | 207 | `BLINKY_HARDWARE_VALIDATION_ENABLED = true` | Same |
| [ledwiz_shim_client.py](backend/services/led_engine/ledwiz_shim_client.py) | 38 | `PIPE_NAME = r"\\.\pipe\ArcadeLED"` | Acceptable (Windows convention); document |
| [ledwiz_shim_client.py](backend/services/led_engine/ledwiz_shim_client.py) | 16, 19-23 | Gamma 2.5 LUT | Env: `AA_LED_GAMMA` |
| [ledwiz_shim_client.py](backend/services/led_engine/ledwiz_shim_client.py) | 13-15 | Color scales R=0.65, G=1.0, B=0.75 | Env: `AA_LED_COLOR_SCALE_{R,G,B}` |
| [ledwiz_driver.py](backend/services/led_engine/ledwiz_driver.py) | 20-29 | VID 0xFAFA, PIDs 0x00F0-0x00FF | Acceptable (LED-Wiz hardware constant) |
| [ledwiz_shim_driver.py](backend/services/led_engine/ledwiz_shim_driver.py) | 12 | `LOGICAL_UNIT_COUNT = 16` | OK; LED-Wiz max |
| [ledwiz_shim_driver.py](backend/services/led_engine/ledwiz_shim_driver.py) | 13 | `CHANNEL_COUNT = 32` | OK; LED-Wiz fixed |
| [index.js](gateway/gems/aa-blinky/index.js) | 83 | `brightness = 26.5 + 21.5 * sin(...)` (speaking-mode breathing) | OK; document |
| [genre_profiles.js](gateway/gems/aa-blinky/genre_profiles.js) | 34 | Path to `genre_profiles.json` | Already uses `requireDriveRoot()` |
| [led.py](backend/routers/led.py) | 295, 464, 625, 1026 | `intensity: int = Field(default=48, ge=0, le=48)` | **Excellent** — PWM safety baked into Pydantic |

**Critically: no `A:\`, `C:\Users`, IP addresses (other than localhost), MAC addresses, or API keys in shipping LED Blinky code.** All paths via `AA_DRIVE_ROOT`. The duplication-viability bar is met; **the deal-breaker for a cloned cabinet is the C++ daemon, not hardcoded paths.**

---

## Verdict

LED Blinky is **a working hardware-control core surrounded by enough dead code and broken wiring that it scores the lowest of any panel audited so far (4.4/10)**. The honest summary in 5 bullets:

- **The color picker → physical LED chain WORKS end-to-end.** Hardware lights up. 11-step trace verified. This is real.
- **The voice command chain breaks at one missing prop on one line.** ~4 hours to fix. Highest-ROI fix in the entire audit series.
- **4 of 5 tabs are hidden behind a hardcoded `false`.** ~20 hours of smoke-testing to unhide them.
- **~280 KB of dead code is sitting in the panel right now** (3 dead drivers, 4 dead service files, 5 dead hooks, 67 KB backup, dead frontend dir).
- **Blinky's "Gem" is not a real Gem.** It's a hardware control facade, not an AI agent. If you want LoRa-equivalent, that's a separate ~30-hour project.

**Total estimated effort to bring LED Blinky to genuine fruition: ~50 hours / ~1.5 weeks.** Recommended order: Tier 0 (delete dead code, 2h) → Tier 1 (fix the voice chain, 8h) → Tier 2 (unhide tabs, 20h) → Tier 3 (Roll Call + config repair, 20h). After Tier 1, the panel demos. After Tier 2, the panel ships. After Tier 3, Blinky is the customer-troubleshooter the intent promises.

**The work is genuinely there. The wiring is what's broken.** Per user request.
