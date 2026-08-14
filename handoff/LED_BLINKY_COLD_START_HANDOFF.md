# LED Blinky — Cold-Start Handoff

**Generated:** 2026-07-28 · **Branch:** `v2-clean` · **Repo root:** `W:\Arcade Assistant Local` (all paths relative to it unless drive-absolute like `W:\LEDBlinky\...`).

**Purpose.** This document brings a fresh LLM up to speed on the LED Blinky subsystem, its place in the panel system, and the Golden-Drive seal work — with no dependency on prior conversation. Every claim is anchored to a current file path (and, where it matters, a line number). It was assembled from a four-agent read-only sweep of the live tree.

**Confidence legend (used throughout):**
- **PROVEN** — read directly in current code/config at HEAD.
- **INFERRED** — deduced from convergent evidence or from decision notes; flagged so you re-verify before acting.
- **NOT PRESENT / NOT IMPLEMENTED** — searched for and genuinely does not exist.

---

## ⚠️ Read this first: there are TWO "blinky" subsystems. Do not conflate them.

| Thing | What it is | Owns physical LEDs? |
|---|---|---|
| `backend/services/blinky_service.py` → `BlinkyProcessManager` | Thin wrapper that shells out to the **commercial `LEDBlinky.exe` CLI** (`W:\LEDBlinky\LEDBlinky.exe`) | **YES** — authoritative physical LED-Wiz output |
| `backend/services/blinky/` package (`service.py`, `resolver.py`, `models.py`, `sequencer.py`) | A **separate Python HID pattern engine** (parses LaunchBox XML + MAME controls.dat, writes RGB via `led_hardware.write_port`) | No — preview/visualization/tutor only |
| `backend/services/led_engine/` | AA "custom" output shim | No — **deliberately simulation-only**; `led_engine/ledwiz_discovery.py:88` logs "custom output stays in simulation because LEDBlinky owns physical output" |
| `backend/routers/lightguns.py` | **Gunner / AimTrak lightgun** territory (imports `gunner_safety`, `CalibrationPoint`) | N/A — not LED Blinky at all |

**One-line mental model:** commercial `LEDBlinky.exe` is the physical authority for game lighting; everything AA-native around it (arbiter, HID engine, custom shim) is a coordination/preview overlay that is disabled or simulation-only by default.

### Master file map (verified present)
- `backend/routers/led.py` (~202 KB) — mega-router, mounted at `/api/local/led` (`backend/app.py:971`). All `/blinky/*`, `/profile/*`, `/channels/*`, `/game-profile/*` routes.
- `backend/services/blinky_service.py` (~93 KB) — `BlinkyProcessManager`, the `LEDBlinky.exe` CLI authority.
- `backend/services/led_blinky_translator.py` (~61 KB) — `LEDBlinkyTranslator`, InputMap generator + Chuck "shared legend" join.
- `backend/services/led_device_doctor_service.py` — hardware detection + the "No LED Controllers Detected" logic.
- `backend/services/led_priority_arbiter.py` — VOICE > GAME > ATTRACT > IDLE arbiter.
- `backend/services/led_transaction.py` — backup/readback/audit/rollback primitive for persistent writes.
- `backend/services/cabinet_bindings.py` — the input↔LED "marry pass" join record.
- `backend/services/blinky_constitution.py` (1012 lines) — the persona capability registry + templates + voice-write guard.
- `backend/routers/game_lifecycle.py` (`/api/game`) + `backend/services/game_lifecycle.py` — Playnite/LaunchBox "nervous system" + PID tracking.
- `frontend/src/components/led-blinky/LEDBlinkyPanelWrapper.jsx` → `LEDBlinkyPanelNew.jsx` (~161 KB) — the live panel.
- `configs/ledblinky/led_channels.json` — LED output authority (2-player default). **Operational law:** the runtime truth is `W:\configs\ledblinky\led_channels.json`; a smaller repo stub exists and must never be trusted (see Q17 rank 9).
- `W:\LEDBlinky\` — vendor install: `LEDBlinky.exe`, `GenLEDBlinkyInputMap.exe`, `LEDBlinkyInputMap.xml` (AA-generated), `LEDBlinkyControls.xml`, `Settings.ini`, `LEDBlinky.log`.

---

## Q1. Single-panel approach vs. the full 9-panel system

**Finding (INFERRED from convergent evidence):** There is **NO written definition** of a "single-panel approach" that scopes the sealed Golden Drive image to LED Blinky alone. **The Golden Drive ships all nine panels.** "Single-panel" exists only as a development-cadence discipline ("one panel at a time") plus the fact that LED Blinky is the reference/flagship and the furthest-along panel.

**The seal scopes by data class, not by panel.** `docs/CLONE_PROTOCOL.md` ("Arcade Assistant Factory Seal Contract"):
- L7: "Every cabinet-, person-, or session-specific byte must be removed by the factory seal... Commercial/vendor data and runtime artifacts explicitly listed below must remain byte-identical."
- The "Remove or reset" table (L13–24) is entirely *data* (`.env`, profiles, ScoreKeeper history, controller state, hardware fingerprints, `controls.json`, MAME per-game `.cfg`, LEDBlinky registration `.dat`). **No panel code is excluded.**

`docs/GOLDEN_DRIVE_CLONE_READINESS.md` L7–9 ("Safe To Clone") explicitly lists "Application source, frontend assets, backend routers, gateway routes, prompts, **panel constitutions**, and tests." `docs/FACTORY_SEAL_MASTER_PLAN_CODEX_PROMPT.md` L140–143 defines day-one capability as **all personas** (LED Blinky, Chuck, Wizard, Gunner, Dewey, Doc, plus mic→STT→AI→TTS "for all personas").

**What "single-panel" actually is** — a workflow rule appearing verbatim as doctrine: `README.md:152` "One panel at a time"; `ROLLING_LOG.md:4354` "**One panel at a time** — do not batch panel work across multiple panels in a single pass"; `ROLLING_LOG.md:507` "one panel converged onto a single source of truth" (LED Blinky is the only converged panel). Per-round task scoping to Blinky is real (`docs/LED_BLINKY_ROUND2_CODEX_PROMPT.md:12` "Scope — four features, LED Blinky only") but that is *task* scope, not *image* scope.

**Panel maturity** — `CLAUDE.md` §8: LED Blinky = "Reference"; Controller Chuck = "Needs fix"; Console Wizard / Gunner / Dewey = "Needs alignment"; Voice/Vicky = "Needs fix (Anthropic)"; LaunchBox LoRa / ScoreKeeper / System Health = "TBD".

**Bottom line:** if asked "is the Golden Drive LED-Blinky-only?" → **No.** All 9 panels ship. "Single-panel focus" is a cadence and a statement about which panel is finished.

---

## Q2. Ownership of the game-lighting lifecycle (select / launch / stop)

**Commercial `LEDBlinky.exe` still owns all three phases.** No AA custom engine has taken over physical output (the `led_engine` custom shim is simulation-only — `led_device_doctor_service.py:754` reports "Custom shim output is disabled; commercial LEDBlinky owns physical output").

CLI reference documented verbatim at `blinky_service.py:13-21`:
```
Command 1: FE Start        -> LEDBlinky.exe 1
Command 2: FE Quit         -> LEDBlinky.exe 2
Command 4: Game Stop       -> LEDBlinky.exe 4
Command 5: Screensaver/All Off -> LEDBlinky.exe 5
Command 14: Set Port       -> LEDBlinky.exe 14 port,intensity
Command 15: Set Game (light controls only) -> LEDBlinky.exe 15 rom [emulator]
Game Start:                   LEDBlinky.exe <rom> [emulator]
Animation:                    LEDBlinky.exe animation.lwax
```
All commands funnel through `_run_cli` → `_run_cli_locked` (`blinky_service.py:1182`) which spawns `asyncio.create_subprocess_exec([exe_path, *args], ...)` (`:1213-1224`); `exe_path` = `Paths.Tools.LEDBlinky.executable()` = `W:\LEDBlinky\LEDBlinky.exe`.

**Lifecycle command sources (PROVEN):**

| Event | Route (under `/api/local/led`) | Handler | Manager method | CLI sent |
|---|---|---|---|---|
| System start | `POST /blinky/system-start` (`led.py:4854`) | `blinky_system_start` | `system_start`→`_system_start_locked` (`blinky_service.py:1370`) | `LEDBlinky.exe 1` (`:1420`) |
| **Game selected** (hover/scroll, 250 ms debounce) | `POST /blinky/game-selected` (`led.py:4876`) | `blinky_game_selected` | `game_selected`→`_debounced_game_select` (`blinky_service.py:1841`) | `LEDBlinky.exe 15 <rom> <emu>` (`:1908`) |
| **Game launched** (immediate) | `POST /blinky/game-launch` (`led.py:4895`) | `blinky_game_launch` | `game_launch` (`blinky_service.py:1973`) | bare `LEDBlinky.exe <rom> <emu>` (`:2000`) |
| **Game stopped** | `POST /blinky/game-stop` (`led.py:4919`) | `blinky_game_stop` | `game_stop` (`blinky_service.py:1653`) | `LEDBlinky.exe 4` (`:1690`) |
| System quit | `POST /blinky/system-quit` (`led.py:4865`) | `blinky_system_quit` | `system_quit` (`blinky_service.py:1462`) | `LEDBlinky.exe 2` (`:1489`) |

**Second, parallel entry point** — the Playnite/LaunchBox nervous-system router `backend/routers/game_lifecycle.py` (prefix `/api/game`): `POST /api/game/start` (`:547-621`) → `_call_ledblinky(...)` → `manager.run_guarded_lifecycle_command(...)` (`:200`), with a Python-HID genre-theme fallback (`_apply_genre_theme`, `:125-147`) if the subprocess fails; `POST /api/game/stop` (`:624-652`) fires `_call_ledblinky("2")` + `_reset_leds_to_idle()`. The PID-based `GameLifecycleService` (`backend/services/game_lifecycle.py`) also fires `blinky.game_launch(...)` (`:199-200`) and claims the LED arbiter at GAME priority (`:182-189`); its native-RGB fire callback (`fire_animation`, `:221-249`) is a **no-op by default** because `AA_DISABLE_NATIVE_LED` defaults to `"1"` (`:223`).

**Net:** LEDBlinky.exe is the physical authority for select/launch/stop; the Python HID/arbiter layer is a cosmetic/coordination overlay disabled (mock) by default.

---

## Q3. Hardware detection status ("No LED Controllers Detected")

**Live detection service:** `backend/services/led_device_doctor_service.py` (LED-output-only by design). `detect_boards` → `_detect_board_sources` runs three detectors concurrently (`:136-149`): `_detect_hid_boards` (`:212-235`) via `discover_devices()` in `led_engine/ledwiz_discovery.py`; `_detect_direct_boards` (Windows); `_detect_pnp_boards` (Windows PnP).

HID core (`ledwiz_discovery.py:47-72`): enumerates `hid.enumerate()`, keeps only `(vendor_id, product_id)` in `LEDWizDriver.SUPPORTED_IDS`. **If the `hid` python module is absent it returns `[]`** (`:49-51`). LED-Wiz identity: VID `0xFAFA`, PID `0x00F0`–`0x00FF` (`led_device_doctor_service.py:22-24`).

**Origin of the string (single source of truth):** constant at `led_device_doctor_service.py:26`:
```
LEDBLINKY_NO_CONTROLLER_TEXT = "No LED Controllers Detected"
```
It is **not AA-emitted** — it is matched against **LEDBlinky.exe's own log** `W:\LEDBlinky\LEDBlinky.log`. `_commercial_snapshot` tails the last 12 lines (`:325-340`):
```
log_lines = self._tail_lines(self._log_path(), limit=12)
no_controller = any(LEDBLINKY_NO_CONTROLLER_TEXT.lower() in line.lower() for line in log_lines)
```
Frontend never hardcodes it — it reads the flag: `frontend/src/components/led-blinky/blinkyContextAssembler.js:273` (`deviceDoctor?.commercial_ledblinky?.recent_log_no_controller`), rendered at `:368-370`.

**Exact failure mode on a sealed 2-player reference cabinet (PROVEN mechanism):** detection reports zero controllers when `Settings.ini` state suppresses enumeration. `_settings_snapshot` (`:342-361`) flags `needs_repair`:
```
"needs_repair": (led_override or "").strip() != LEDWIZ_CONTROLLER_OVERRIDE or (no_leds or "").strip() != "0",
```
with `LEDWIZ_CONTROLLER_OVERRIDE = ""` (`:25`). So a **non-blank `LEDControllersOverride` (wrong/invalid HardwareId) or `NoLEDs != 0` in `W:\LEDBlinky\Settings.ini`** makes LEDBlinky.exe enumerate no controllers and log the phrase — even while Windows/HID still see the boards. Repair path `repair()` (`:151-206`) backs up Settings.ini, blanks the override / restores `NoLEDs=0`, restarts LEDBlinky, and re-validates the log. (INFERRED cabinet specifics from project memory: reference cabinet runs three FAFA LED-Wiz boards; the recurring real trigger is the override/NoLEDs mis-set, not physically absent boards.)

---

## Q4. InputMap.xml and channel mapping

**Location:** `W:\LEDBlinky\LEDBlinkyInputMap.xml` (verified present, ~8.5 KB, plus timestamped `.bak` siblings). Resolved by `LEDBlinkyTranslator.xml_path()` = `get_ledblinky_root(drive_root)/"LEDBlinkyInputMap.xml"` (`led_blinky_translator.py:446-448`).

**The live file was generated by the AA translator, not the native tool** (PROVEN from header):
```
<LEDBlinkyInputMap generatedBy="ArcadeAssistant" generatedAt="2026-07-19T23:45:19..."
                   source="configs/ledblinky/led_channels.json" format="vendor-compatible">
```

**Production (re)generation path = the AA translator:**
- `LEDBlinkyTranslator` (`led_blinky_translator.py:429`); `SOURCE_RELATIVE_PATH = configs/ledblinky/led_channels.json` (`:432`).
- `translate(cls, drive_root)` (`:836-982`): loads `led_channels.json` → normalizes → builds `<LEDBlinkyInputMap>` → resolves per-control `inputCodes` via the shared legend (Q6) → writes via `transactional_write_text` (backup + readback + audit) at `:949-960`.
- **Triggered by:** `POST /api/local/led/blinky/translate` → `blinky_translate_mapping` (`led.py:4984-5009`), wrapped in `_exclusive_ledblinky_mutation(...)`. Docstring: "Call this after completing the calibration wizard to sync our mapping with LEDBlinky's expected format."

**Present but NOT the production path:** the native vendor tool `GenLEDBlinkyInputMap.exe` is launchable via `POST /api/local/led/blinky/tools/input-map` → `blinky_launch_input_map` (`led.py:5145-5189`), a manual fallback. There is **no separate "Learn Mode" InputMap generator** — the translator is the single XML writer. The Orientation/Calibration wizard produces the *source* `led_channels.json`; it does not write the XML.

**Source channel map** (`configs/ledblinky/led_channels.json`): default 2-player sequential wiring — `p1.button1..8`, `p1.start/coin`, `p2.button1..8`, `p2.start/coin`, `trackball.red/green/blue`, all `device_id:1`, channels 1–23. Siblings exist: `led_channels_2player_standard.json`, `led_channels_4player_standard.json`, `led_channels_ultimarc_{2,4}player.json`.

---

## Q5. Game context intake (LoRa / LaunchBox → Blinky)

**Two intake shapes.**

**(A) Panel/plugin scroll+launch** — model `GameSelectionPayload` (`led.py:2908-2946`), used by `/blinky/game-selected` and `/blinky/game-launch`:
```
model_config = ConfigDict(extra="allow", populate_by_name=True)   # extra keys allowed, no 400
rom:        AliasChoices("rom","rom_name","romName","game_rom")
emulator:   Optional[str]
emulatorId: AliasChoices("emulatorId","emulator_id")
platform:   Optional[str]
gameId:     AliasChoices("gameId","game_id","id","launchbox_game_id")
title:      Optional[str]
# require_game_identifier: needs at least one of rom / gameId
```
Normalization by `_resolve_blinky_game_payload(payload, drive_root)` (`led.py:3625-3686`): ROM alias extraction (`_rom_alias_from_value`/`_rom_alias_from_game`, `:2968/:2979`); if a LaunchBox GUID/`gameId` is present it looks up the game and resolves the emulator via `LaunchBoxEmulatorResolver(drive_root).resolve(...)` (`:3642-3646`), 422 if unresolvable. Returns `{rom, emulator, source, game_id, title, platform, emulator_id}`.

**Emulator-name coercion to MAME/OTHER** happens in the manager via `_coerce_emulator` (`blinky_service.py:325-352`), called first by every lifecycle method:
```
requested = str(emulator or "").strip() or "MAME"
vocab = self._ledblinky_emulator_vocabulary()   # coerced from LEDBlinkyControls.xml
# exact case-insensitive match wins; else fall back to the "OTHER" vocab entry
```
Rationale (`:326-334`): LaunchBox cores like "Nestopia"/"Stella" aren't LEDBlinky-configured → they fall to `OTHER` (else every non-MAME game landed in `UnknownGames.dat` with zero lighting). This is the "{MAME, OTHER}" contract.

**ROM casing:** **INFERRED correction** — no `.upper()` is applied to the ROM name in the intake path; the alias passes through verbatim from LaunchBox metadata. (The uppercase vendor labels `P1_BUTTON7`/`START1`/`COIN1` live on the *translator/InputMap* side, not the runtime ROM.) If a note claims runtime ROM uppercasing, treat it as unverified.

**(B) Playnite/LaunchBox nervous-system path** — model `GameStartRequest` (`game_lifecycle.py:43-54`): `game_name`, `game_id`, `tags[]` (incl. `LED:*` Cinema tags), `rom_name`, `platform`, `emulator`, `pid`, `source` (default `"launchbox_plugin"`), `launch_method`, `player`. Cinema tag via `_extract_cinema_tag` (`:76-81`); genre via `resolve_genre_key`. **LoRa session bridge:** on start, `_bridge_update_session` POSTs `{game_name, rom_name, platform}` to `http://localhost:8787/api/lora/session/update-context` (`:468-486`); on stop, `_bridge_clear_session` (`:488-500`). This is how active-game context reaches the LoRa/Sam session store.

---

## Q6. Cascade / Controller Chuck contract

**Blinky consumes Chuck's *logical control identifiers*, NOT raw device events.** The coupling is at **InputMap generation time** (translator), via the "shared legend" join.

- `LOGICAL_TO_CONTROL` (`led_blinky_translator.py:134-147`) maps AA logical ids → vendor control names (`"p1.button7":"P1_BUTTON7"`, `"p2.button6":"P2_BUTTON6"`, …).
- `resolve_shared_input_codes(drive_root)` (`:645-682`) resolves each control's MAME input-code string from **either**:
  1. **`config/mappings/cabinet_bindings.json`** (version ≥ 2) — Chuck's authored/accepted binding record (`_load_binding_sequences`, `:587-643`); captured keycodes → MAME joycodes via `mame_config_generator`. Source label `"cabinet_binding"`.
  2. **The active MAME controller profile `.cfg`** — `resolve_active_mame_controller_profile` (`:462-534`) reads the `ctrlr` line from `Emulators/MAME/mame.ini`, then `_load_controller_sequences` (`:536-585`) parses `<port type="P1_BUTTON1"><newseq...>JOYCODE_...` into `{control: code}`. Source label `"active_chuck_controller_profile"`.
- **Reconciliation is fail-closed** — when both exist they must agree or generation raises:
```
if missing or conflicts:
    raise SharedLegendError(
        "Accepted cabinet binding does not agree with the active Chuck controller "
        f"profile; missing={missing}, conflicts={conflicts}")
```
The resolved codes become the `inputCodes` attribute of the InputMap (`translate`, `:907-927`). At runtime, LEDBlinky.exe lights a port when it sees Chuck's authored MAME input code fire; Blinky does **not** subscribe to Chuck's live event stream. The Chuck dependency is entirely in the generated legend.

---

## Q7. First-run "Controller Check" JSON / shared source of truth

**Finding:** There is **NO single "first-run Controller Check JSON" artifact, and `led_channels.json` is not it.** "Controller Check" appears in the tree only as an audit/guardrail phrase in `ROLLING_LOG.md` (e.g. "no Controller Check write was performed"), never as a written file. The architecture uses an explicit input/output split (`backend/services/cabinet_bindings.py` module docstring L1–7): "The LED calibration file remains the output authority and Controller Chuck's `controls.json` remains the input authority. This service records the operator-observed join between them."

| File (relative to drive root) | Role | Anchor |
|---|---|---|
| `config/mappings/controls.json` | **Chuck INPUT authority** (button→keycode; SSOT for bindings) | `cabinet_bindings.py:27` |
| `configs/ledblinky/led_channels.json` | **LED OUTPUT authority** (static default RGB channel map) | `cabinet_bindings.py:28` |
| `config/mappings/cabinet_bindings.json` | **The "marry pass" join record** (`"version":2`) | `cabinet_bindings.py:26` |
| `.aa/state/ledblinky/calibration_proof.json` | Operator-confirmed LED calibration proof (fingerprint-gated) | `cabinet_bindings.py:29` |
| `LEDBlinky/LEDBlinkyInputMap.xml` | Shared legend that must agree with the Chuck MAME profile | `cabinet_bindings.py:30` |

**How the durable truth forms:** on first boot `ensure_controls_json()` (`backend/services/cabinet_identity.py:359-368`) writes a **skeleton** `controls.json` via `build_controls_skeleton()` (`:267-281`): `"board":{"name":"Unprovisioned Cabinet","detected":false}`, empty `"mappings":{}` ("Populate via Controller Chuck or Console Wizard."). Chuck/Wizard/the marry pass populate it. `CabinetBindingStore.build_document()` (`:111-193`) fuses the three files into `cabinet_bindings.json` v2, hashing `controls.json` and `led_channels.json` at capture (`controls_sha256_at_capture`, `led_channels_sha256`) to detect drift. `apply_reconciliation()` (`:445-464`) writes captured inputs back into `controls.json`, closing the loop.

**The single record both lanes reconcile *through* is `config/mappings/cabinet_bindings.json`** (produced by the operator marry pass) — **and it does not yet exist on the reference cabinet** (see Q15). Until it does, `status()` returns `cabinet_binding_missing` and Apply is disabled (fail-closed).

---

## Q8. Frontend panel structure

**Entry point is BOTH — a wrapper around the core.** `Assistants.jsx` imports `LEDBlinkyPanelWrapper.jsx` (error boundary + calibration TTS): `LEDBlinkyPanelWrapper.jsx:8` `import LEDBlinkyPanelCore from './LEDBlinkyPanelNew'`; `:49-55` exports `LEDBlinkyPanel()` = `<LEDBlinkyErrorBoundary><LEDBlinkyPanelCore/></LEDBlinkyErrorBoundary>`. Core orchestrator: `LEDBlinkyPanelNew.jsx:787` `export default function LEDBlinkyPanel()`.

**Live component tree:**
```
Assistants.jsx
 └─ LEDBlinkyPanelWrapper (error boundary + speakAsBlinky)
     └─ LEDBlinkyPanelNew  (default view; NO advanced tabs mounted)
         ├─ header + status badge                       (L3300–3309)
         ├─ UserProfileSelector (hardcoded profiles)     (L3308)   ← see Q16
         ├─ hardware-summary ops-banner                  (L3318–3320)
         ├─ controls row (Layout/Design/Calibrate/Per-Game/Vendor Input Map/
         │   Effect/Solid Color/Run/Brightness/Stop)     (L3322–3462)
         ├─ ButtonVisualizer (ALWAYS visible)            (L3489–3510)
         ├─ ColorPalette (design mode only)              (L3512–3558)
         ├─ tab-bar → renders ONLY a Chat toggle         (L3560–3569)
         ├─ legacy tab content (GATED OFF)               (L3572+)
         └─ chat drawer → EngineeringBaySidebar(persona=BLINKY_PERSONA) (L3772–3787)
```

**Feature flags — all three OFF** (`LEDBlinkyPanelNew.jsx:700-702`):
```
const BLINKY_ADVANCED_TABS_ENABLED = false
const BLINKY_HARDWARE_VALIDATION_ENABLED = false
const BLINKY_LEGACY_TABS_MOUNTED = false
```
The `TABS` array (`:704-711`: `natural-fit`, `profiles`, `realtime`, `hardware`, `layout`, `calibration`) is defined but every body is gated behind `BLINKY_LEGACY_TABS_MOUNTED` (`:3572`) plus per-tab flags, so with the flags `false` the whole advanced block is unmounted; `activeTab` initializes to `null`. This is deliberate (`logs/2026-07-26-led-blinky-integrated-design-recovery.md:30-33`: "not mounted in the normal cabinet build").

**"Game Lighting Status" card: NOT PRESENT as a card.** Grep for "Game Lighting Status"/`GameLightingStatus` = zero matches. The *data* is live-wired but surfaced only as inline banner prose: `commercialStatus.game_lighting_active` → `classifyCommercialInstallState(...)` (`:593`); `commercialStatus.current_game` → one banner sentence (`:619`, rendered `:3318-3320`). Treat a standalone status card as not-yet-existing UI.

---

## Q9. Persona / constitution status

**A full Wiz-style Blinky constitution EXISTS and is substantially complete.** `backend/services/blinky_constitution.py` (1012 lines), the deterministic-rules sibling of `backend/services/wiz_constitution.py`, live authority for `/api/local/blinky/chat`.

Implemented (all PROVEN):
1. **Capability registry** `BLINKY_CAPABILITY_REGISTRY` (`:186-514`) — ~30 capabilities across four tiers (readable / ephemeral-voice-allowed / writable-preview→confirm / route_only-handoff). Each has `capabilityId`, `ownerGem:"Blinky"`, `routeOwner`, `targetHint` (REST route), `safetyStatus`. Handoff route_only entries (`:517-533`) point at Controls/Wiz/Gunner/LoRa/Vicky/Doc.
2. **Mode/audience templates** `BLINKY_TEMPLATE_LIBRARY` (`:536-697`) keyed `[situation][mode][audience]`, `mode ∈ {chat, voice}`, `audience ∈ {master_prep, customer}`. Resolver `resolve_template()` (`:783-791`).
3. **Voice-write rejection (fail-closed):** `enforce_capability_action()` (`:907-963`) raises `BlinkyCapabilityFault(code="voice_mode_write_rejected")` when `mode=="voice" and is_write and not confirmed` (`:938-946`); `reject_voice_write()` (`:966-978`) hard-guards persistent-write endpoints. Ephemeral effects remain voice-allowed by design.
4. **Routing triggers** `ROUTING_TRIGGERS` (`:700-780`) + `route_for_text()` (`:794-824`) — regex handoff, with a carve-out keeping explicit Neo Geo collection presets Blinky-owned.

Tests: `backend/tests/test_blinky_constitution.py`.

**Live gotcha — two chat personas exist:**
- **LIVE** = "BLINKY" via `EngineeringBaySidebar`. `LEDBlinkyPanelNew.jsx:97-118` `BLINKY_PERSONA` (`chatEndpoint:'/api/local/blinky/chat'`, `voiceProfile:'blinky'`). Backend: `blinky_chat.py` → `blinky_chat_service.py` → `blinky_constitution.py`.
- **LEGACY/ORPHANED** = "Elodie Blink". `frontend/src/panels/led-blinky/useBlinkyChat.js:72` calls Gemini directly with hardcoded tools; imported only by `frontend/src/panels/led-blinky/ChatBox.jsx`, which the live panel does **not** mount. Treat `useBlinkyChat.js` + `ChatBox.jsx` + `commandExecutor.js` as **dead legacy** superseded by the constitution-backed sidebar.

**Completeness vs Wizard:** peer implementation, not a stub. Wiz adds machinery Blinky lacks (`CAPABILITY_STATE_TTL_SECONDS`, `requiresPreviewState`, `requiresOperatorArm`, structured-route patch actions — `wiz_constitution.py:17,26-78`); Blinky's write-confirmation is a simpler single confirmed-flag gate but complete for its set. Nothing in the Blinky constitution is `TODO`/stubbed.

---

## Q10. start-aa.bat and identity provisioning

**Production path does NOT force `AA_REQUIRE_PROVISIONED_IDENTITY=1`. It sets it to `0`** so a sealed clone mints its own offline identity on first boot (`start-aa.bat:48-52`):
```
rem WHY(FIRST-BOOT-MINT): 0 lets a sealed clone mint its own offline identity
rem via ensure_local_identity instead of hard-failing. Bench/fleet flows that
rem demand a pre-provisioned cabinet set AA_REQUIRE_PROVISIONED_IDENTITY=1 ...
set "AA_REQUIRE_PROVISIONED_IDENTITY=0"
```
(Commit `c5f9084c`.) Bootstrap (`start-aa.bat:149-163`) runs `scripts/bootstrap_local_cabinet.py --drive-root "%DRIVE%\"` **without** `--require-provisioned`, so `bootstrap_local_cabinet.py:53-56` calls **`ensure_local_identity(drive_root)`** (not the strict variant), then aborts (`exit /b 1`) only if `%DRIVE%\.aa\device_id.txt` still doesn't exist afterward.

**Missing `device_id.txt` trace** (`backend/services/cabinet_identity.py:371-435`): `ensure_local_identity` → `provision_device_id(root)` (`:387`) → reads empty `device_id.txt`; `is_placeholder_device_id("")` is `True` (`:170`) → generates `str(uuid.uuid4())` (`:250`), writes `device_id.txt` (`:257`) + updates `.env` `AA_DEVICE_ID=` (`:258`); manifest rewritten (`:408-427`); `controls.json` skeleton + KB dir ensured (`:429-430`). The `.env` sentinel `generate-a-uuid-on-first-boot` (`UNPROVISIONED_DEVICE_ID`, `:22`) is also treated as placeholder → triggers the mint.

**Strict paths untouched** (used only when the env var is truthy): `backend/app.py:154-169,232-235`; `backend/startup_manager.py:164-165,232-235`; `backend/services/cabinet_registration.py:28-33`. `require_local_identity` (`cabinet_identity.py:192-238`) refuses to generate/repair and hard-fails on any missing/placeholder/disagreeing identity value. `backend/app.py:44-54` (secrets_loader): in production the DPAPI scoped-credential vault being unreadable *raises*; in dev it warns.

---

## Q11. Local LLM / STT / TTS status for Blinky (offline capability)

**Bottom line: NO offline LLM/STT/TTS is wired into the live Blinky runtime.** Chat, voice-in, and voice-out all hard-depend on `AA_DEVICE_TOKEN` + Supabase Edge proxies + internet. A local Ollama/Whisper/Piper stack exists but lives on a **separate developer drive `I:\LocalAI\`** and is unreachable from shipped cabinet code.

- **Chat (cloud-only, PROVEN):** `LEDBlinkyPanelNew.jsx:106` `chatEndpoint:'/api/local/blinky/chat'` → `blinky_chat.py:87` → `blinky_chat_service.py` `chat_with_blinky()` (L2650). AI call `client.call_ai(panel="blinky", …)` (`:2910`, retry `:2958`) where `client=SecureAIClient()` (`:2829`). `SecureAIClient.call_ai` POSTs `{SUPABASE_URL}/functions/v1/{provider}-proxy` (`drive_a_ai_client.py:268`) with headers from `build_supabase_proxy_headers` (`supabase_proxy_auth.py:20`), which **raises `RuntimeError` unless publishable/anon key AND `AA_DEVICE_ID` AND `AA_DEVICE_TOKEN` are all set** (`:24-27`). On HTTP failure the only "local" behavior is a canned string (`blinky_chat_service.py:2919-2939`) — no local model. If credentials are entirely absent, the `SecureAIClient()` ctor raises `ValueError` (`drive_a_ai_client.py:96-100`) → HTTP 500, **before** the deterministic constitution replies run (`:2831/:2853`) — so even no-network template replies are gated behind a successful cloud-client construction (INFERRED runtime consequence; verify on a credential-less image).
- **Ollama fallback exists but the live path never reaches it:** `gateway/adapters/ollama.js` (real local fallback, `OFFLINE_PANELS={'controller','console_wizard','led-blinky'}` `:24`, signed `.activated` token, `127.0.0.1:11434`) is wired only into gateway `POST /api/ai/chat` (`gateway/routes/ai.js:6,124,131`) — which the live panel doesn't call. The orphaned `ChatBox.jsx`→`useBlinkyChat.js` path *does* hit `/api/ai/chat` but passes panel only in `metadata` (`useBlinkyChat.js:146`), so `ai.js:18` resolves panel to `'ai'` → `OFFLINE_PANELS.has('ai')` false → online-only decline (INFERRED).
- **TTS cloud-only (PROVEN):** `backend/routers/tts.py:95` → `{SUPABASE_URL}/functions/v1/elevenlabs-proxy`; 501 if `SUPABASE_URL` unset (`:74-79`); scoped headers required (`:116`). Gateway twin `gateway/routes/tts.js:203`. No Piper/Coqui/eSpeak/pyttsx in runtime. **Blinky is mute without ElevenLabs-via-proxy.**
- **STT cloud-only (PROVEN):** `gateway/lib/sttAdapter.js` only implements OpenAI, via `{SUPABASE_URL}/functions/v1/whisper-proxy` (or direct `api.openai.com`); non-openai → `NOT_CONFIGURED` 501 (`:85-90`). `WHISPER_LOCAL` is only a status label (`backend/routers/health.py:504-569`), no code behind it. `docs/config/operational_sequence_manifest.yaml:50` claims a "Whisper local fallback" — **not implemented** (see Q17).
- **The real local stack is off-runtime:** `LOCAL_AI_ROADMAP.md` documents Ollama (14 models, ~82.7 GB), faster-whisper, Piper — all under `I:\LocalAI\`, a developer toolchain never referenced by shipped `backend/`/`gateway/` for Blinky. **NOT PRESENT as a cabinet-runtime capability.**

---

## Q12. Residual direct Supabase clients (broken under RLS on a sealed image)

The cabinet-bound target is scoped-only access (Edge `cabinet-api`/`*-proxy` authenticated by `AA_DEVICE_TOKEN` + publishable key). These direct clients remain and bypass that:

| # | Location | Auth | Live? | Effect | Replacement |
|---|---|---|---|---|---|
| 1 | `gateway/routes/prospects.js:7-25` | **service-role key** direct to `/rest/v1/prospects`, `/rest/v1/prospect_emails` | **LIVE** (mounted `/api/prospects`, `gateway/server.js:58,197`) | CRM read/insert/update | Must not exist on a sealed image (violates no-service-role gate). Sealed → `Bearer undefined` → 401 (dead). |
| 2 | `gateway/services/supabase_client.js:40` | anon key `createClient` | **LIVE** (imported by `gateway/routes/ai.js:7` `sendTelemetry`) | direct `cabinet`, `cabinet_telemetry`, `command_queue`, `cabinet_game_score`, `user_tendencies` | Scoped `cabinet-api`. Anon writes blocked under strict RLS. |
| 3 | `backend/services/supabase_client.py:182-205,241-276` | anon **or** service key `create_client` | **LIVE** (`backend/routers/voice.py:41-42`, `voice_advanced.py`, telemetry in `drive_a_ai_client.py:27-33`) | direct `cabinet_telemetry`, `cabinet_heartbeat`, `cabinet`, `command_queue`, `cabinet_game_score` | Scoped `cabinet_api_client.post_cabinet_action` (already used by `heartbeat.py:16`). |
| 4 | `backend/services/drive_a_ai_client.py:84-118` | service-role/anon `create_client`; deprecated `call_gemini`(`:449`)/`call_elevenlabs`(`:520`) send `Bearer {service_key}` | partially live (`call_gemini` referenced by `dewey.py:193`, appears broken at `:462`) | AI proxy | Ctor requiring anon/service means a publishable-only sealed image breaks Blinky's own client (INFERRED). Remove deprecated service-key methods. |
| 5 | `cabinet_smoke_test.py:53`, `check_db.py:43-45` | anon/service `create_client` | dev/test only | ad-hoc | Not shipped; ignore on sealed image. |
| 6 | `supabase/functions/_shared/auth.ts:58-63`, `supabase/functions/sign_url/index.ts:55` | service role `createClient` | **correct** — runs server-side in Supabase | — | No change (Edge Function source, not drive-side). |

Backend heartbeat/registration are already migrated to the scoped model (reference pattern for retiring #2/#3).

---

## Q13. Commercial path distinction (access_tier / MAC approval / IP auto-revoke)

- **`access_tier` "lifetime_hardware" vs "saas": NOT PRESENT / NOT IMPLEMENTED.** Whole-repo search for `lifetime_hardware`, `\bsaas\b`, `access_tier`, `license_tier` returns only unrelated hits (`test_vicky_constitution.py:18` capability tiers; `ARCADE_ASSISTANT_WEBSITE_PLAN.md:80` marketing; `infrastructure/gemini-config/COLD_START.md:65,69` a keep-separate note). No tier field, no enum, no branching.
- **What IS implemented — hashed, revocable, scoped cabinet credentials (PROVEN):**
  - DB `supabase/migrations/20260716184739_cabinet_device_credentials.sql:1-19`: `public.cabinet_credentials` with `token_hash text unique check ~ '^[0-9a-f]{64}$'`, `scopes text[] default {ai,heartbeat,telemetry}`, `expires_at`, `revoked_at`, `last_used_at`; RLS on; rights only to `service_role`. Sibling `cabinet_enrollment_tokens`.
  - Factory issuance `supabase/migrations/20260720210904_factory_issue_cabinet_credential.sql:1-79`: `factory_issue_cabinet_credential(...)` — execute granted only to `service_role`; upserts cabinet (`status='provisioned'`), **atomically rotates** the prior active credential (`:60-63`), inserts new granting `{ai,heartbeat,telemetry,scores}`, never accepts/returns plaintext.
  - Edge auth `supabase/functions/_shared/auth.ts:84-120` `authenticateDevice`: SHA-256 the `x-device-token`, look up by `cabinet_id + token_hash`, **reject if `revoked_at` set or `expires_at` past** (`:104`). Device-id-only auth retired (`:266-268`). This is the revocation enforcement point; revocation is **manual** (`revoked_at`), not automatic.
- **MAC-approval flow: NOT PRESENT.** MAC is telemetry only — `cabinet_identity.py:68-77` (`_detect_mac_address` via `uuid.getnode()`), sent in heartbeat (`heartbeat.py:87`). No allow-list/approval gate. (`backend/services/mac_detector.py` is a detector, not a gate.)
- **Instant auto-revoke on IP change: NOT PRESENT.** IP is telemetry only (`heartbeat.py:83,89,96`); nothing compares IPs or revokes on change.
- **Open operator decision:** licensing seats unresolved — `docs/FACTORY_SEAL_MASTER_PLAN_CODEX_PROMPT.md:116-119` (Checkpoint 2): "LEDBlinky full license and LaunchBox license — ship licensed on every clone, or strip-and-reactivate per customer? ... today it does neither on purpose."

---

## Q14. Residue inventory on the Golden Drive (seal scanner)

All targets are enumerated in `scripts/factory_seal.py`. The `.aa` store is emptied except two files; everything else is staged for removal then hard-gated post-seal.

- **`.aa` store** (`_collect_removals`, `:633-635`): every child of `<drive>/.aa` and `<repo>/.aa` **except** `manifest.json` and `factory-seal-target.json`; the marker removed last (`:774-778`). Only drive `.aa/manifest.json` is preserved.
- **Agent scratch dirs — `AGENT_SCRATCH_DIR_NAMES` (`:38-60`), swept from BOTH roots:** `.agent, .claude, .codex, .kiro, .playwright-mcp, .vscode, AA_DRIVE_ROOT_NOT_SET, agent-tools, agents, bench, claude, cloud_code, codex-tasks, patent, plan, projects, pt, scratch, tasks, tmp, __screenshots`. (`patent` = Greg's actual provisional filings — must never ride a clone; `pt`/`tmp` = pytest basetemp litter.)
- **Drive-root residue — `DRIVE_RESIDUE_DIR_NAMES` (`:37`):** `backups, handoff, AA-Recovery-Backups, basement-overlays-backup` (+ `repo/handoff`, `:673`). *(Note: this `handoff/` directory — where this very file lives — is wiped at seal, which is correct for a transient handoff.)*
- **Legacy `.aa` — `LEGACY_AA_GLOB` (`:61`):** `.aa.legacy*` on both roots.
- **Prompt trail — `PROMPT_TRAIL_DIR_NAMES` (`:62`):** `prompts/handoffs` removed (`:529-534`); dated-override lines in `prompts/*_knowledge.md` fence-aware sanitized (`:535-540`).
- **Stray-log classes — `_iter_stray_log_paths` (`:544-564`):** any `*.log`, any `changes.jsonl`, or any file inside a `logs/` dir (case-insensitive), walked from `<drive>/.aa` and repo (pruning node_modules/dist/.git/.venv/quarantine). **This single scanner feeds BOTH `_collect_removals` (`:686`) and the post-seal gate `_find_residual_logs` (`:567-568`) so they can't drift** (fix from commit `9800b5df` after 8 stray logs rolled back the first live seal).
- **Other removals (`:637-691`):** `state, logs, prompts, .git, backend, frontend, templates, fleet-console, golden-drive, launchbox-plugin` (drive root); repo `.venv/.pytest_cache/.hypothesis/.mypy_cache/.ruff_cache/.uv-cache/frontend/coverage/logs/backups/preflight/state/*`; **all repo-root `*.md` (`:679`) and all `docs/**/*.md` (`:681-683`)**; `frontend/dist-backup*`; py caches; donor license files (`_license_paths`, `:349-354`: `LaunchBox/License.xml`, `LEDBlinky/reg.dat`, personal `*-*@*_N.dat`); per-game MAME `*.cfg` except `default.cfg`.
- **Post-seal hard gate — `_surviving_residue` (`:571-579`, enforced `:799-801`):** re-checks the residue dir names, `logs/state/prompts`, `repo/handoff`, every scratch dir on both roots, and `.aa.legacy*`; seal FAILS if any survive.
- **Sizes (no single authoritative `.aa` size recorded):** full faithful clone was **6.2 GB** (`C:\aa-seal-verify`, `9800b5df`); gitignored `logs/context-pack.md` was **69 MB** (backed up + deleted, `a273009b`); preserved Dewey indexes that MUST survive are ~152 MB (`gateway/data/dewey_art_index.json`) and ~613 MB (`backend/data/dewey_library_index_v1.json`).

---

## Q15. Clone Protocol SEAL-01–04 — remaining gaps & progress

**"SEAL-0x" is a task-label scheme, not a single spec table.** Only two are named in the tree:
- **SEAL-01 = Controller Chuck golden-drive residue/boundary closure** — `handoff/SEAL-01_chuck_lane.md` (2026-07-04): added `clean_for_clone.bat` STEP 3.5 Chuck-only reset; removes `<drive>\.aa\state\chuck` + `<drive>\.aa\backups\controller_chuck`; resets `controls.json` from `factory-default.json`; regenerates Chuck MAME `default.cfg`. **Status: applied** (tests 39 passed), untracked/not committed.
- **SEAL-04 = whole-drive residue scan/report** — named only by reference (`handoff/SEAL-01_chuck_lane.md:74`); realized inside `factory_seal.py` (`_collect_removals` + `_surviving_residue`, Q14).
- **SEAL-02, SEAL-03: NOT PRESENT** (no definitions anywhere). SEAL-05 referenced once (`docs/DRIVE_DECLUTTER_PLAN.md:3`), never defined.

The actually-landed staged plan is the 5-phase `docs/FACTORY_SEAL_MASTER_PLAN_CODEX_PROMPT.md` (Phase 1 seal reconstruction → Phase 2 scoped bench provisioning → Phase 3 blank-drive rehearsal → Phase 4 hardware acceptance → Phase 5 observability). Landed: Phase 1+2 (`aad1b980`), then hardening `645320a2`→`09f01cfd`→`dd60b4fb`→`a273009b`→`9800b5df`→`c5f9084c`→`d8b7c2af`. Phase 3 first live sandbox seal RAN on the 6.2 GB clone and rolled back at the gate on 8 stray logs, then fixed (`9800b5df`) — so the seal runs idempotently on a faithful clone, but a **clean full-drive rehearsal pass is still the open frontier.** Two operator decisions still open (Checkpoint 1 enrollment path; Checkpoint 2 licensing seats).

**Remaining gaps on the 2-player reference cabinet** (latest, `ROLLING_LOG.md` 2026-07-25 "LEDBlinky Shared Legend + Missile Command Physical Gate", L10240-10267):
1. **`cabinet_bindings.json` is absent → the whole marry-pass join is fail-closed** (L10255-10258): shared legend ready with zero semantic mismatches + one installed Missile Command match, but with no bindings record the `missile_command_568` Natural Fit preset reports `cabinet_binding_missing`, **Apply disabled**, no 5/6/8 comfort file written. (This is the Q7 gap — the durable join record does not yet exist.)
2. **Neo Geo 138-game preset unapplied** behind the same physical-evidence gate.
3. **Trackball white LED flicker unresolved** — explicitly "not marked fully verified" (L10248-10249).
4. **One of the 16 P1/P2 JOYCODE entries** in `LEDBlinkyInputMap.xml` still unreconciled (15/16 agreement, L10243).

Documented resume path (L10262-10265): output-first calibration proof (observe trackball flicker) → no-skip P1/P2 marry → Chuck reconciliation → refreshed Missile preview → explicit Apply → both-player launch/relaunch proof → Restore Classic proof → final reapply. No progress on items 1–4 in entries after 2026-07-25 (subsequent sessions pivoted to startup stabilization, cross-panel recovery, and commercial-effects/physical-Try work); each closes with "no Chuck write, Controller Check write" — so the marry-pass gate remains open as of 2026-07-28.

---

## Q16. Cross-panel contracts Blinky still requires (even under single-panel focus)

| Claimed dependency | Status | Primary evidence |
|---|---|---|
| **LoRa game events** | **REAL (load-bearing)** | `game_lifecycle.py:26,191` drives `BlinkyProcessManager`; game identity read from LaunchBox catalog `blinky_service.py:1493-1504` (`_load_launchbox_catalog`) |
| **Chuck logical mapping (Natural Fit)** | **REAL (shared service)** | `blinky_chat.py:24-25` imports `NaturalFitService`/`LEDMappingService`; `blinkyContextAssembler.js:152` fetches `/api/local/controller/natural-fit/status`; constitution `led.natural_fit.collection.apply` → `routeOwner:"controller_router"` (`:504-513`) |
| **Vicky voice (TTS)** | **REAL** | `LEDBlinkyPanelWrapper.jsx:9` `speakAsBlinky`; `BLINKY_PERSONA.voiceProfile:'blinky'` (`:105`) |
| **Vicky profile broadcast** | **STUB** | `UserProfileSelector.jsx:4-15` hardcodes `bobby/guest/mom/dad/sarah`; comment "will eventually wire to Vicky Voice broadcast (R-15)"; constitution treats `voice_identity.vicky` as route_only (`:522`) |
| **Doc / System Health** | **NOT PRESENT (handoff routing only)** | no `/doc/`/`/health/` fetch in `blinkyContextAssembler.js:142-153`; `system_health.doc` is route_only (`:523`) + `handoff_doc` templates (`:687-696`) |

**Implication:** even sealed with Blinky "finished," per-game lighting cannot run without the LaunchBox catalog + game-lifecycle event path (LoRa), and Natural Fit cannot serve without Chuck's `controller_router`. Those two are hard runtime couplings; Vicky-profile and Doc are soft/aspirational.

---

## Q17. Live blockers vs the locked "Cabinet-Bound Licensing" target

The literal phrase **"Cabinet-Bound Licensing" is NOT PRESENT** in the repo. The equivalent locked direction is the per-cabinet scoped-credential model: machine-bound DPAPI-encrypted `AA_DEVICE_TOKEN`, **no service-role key on the drive**, all AI/telemetry via scoped Edge proxies — `docs/CLONE_PROTOCOL.md:61`, `docs/clone-procedure.md:37,64`, and the still-open hard gate **`WO-26 "Remove service-role key from image (G5) — hard gate before customer clones"`** at `docs/golden-drive-execution-plan-2026-06-09.md:53` (☐). Enforced by `scripts/factory_seal.py:65` (`SERVICE_KEY_NAMES`), `:274-282,318-341`.

**Live defects contradicting that direction:**
1. **Service-role direct client still shipped & mounted** — `gateway/routes/prospects.js:8` bearer, wired `gateway/server.js:197`. Directly contradicts WO-26. (Q12 #1.)
2. **Legacy direct-table Supabase clients coexist with scoped path** — `gateway/services/supabase_client.js:40` (anon), `backend/services/supabase_client.py:198-205` (anon/service). Non-functional under strict RLS. (Q12 #2/#3.)
3. **Checked-in docs still promote "service_role on device"** — `.env.template:10,18`, `docs/SUPABASE_SETUP.md:3-18`.
4. **Documented capability code doesn't implement** — `docs/config/operational_sequence_manifest.yaml:50` promises offline Whisper fallback; `gateway/lib/sttAdapter.js:85-90` returns `NOT_CONFIGURED`. No offline STT.
5. **Blinky LED defects** (authoritative closure `logs/2026-07-27-led-blinky-audit-closure.md` §6, ranked):
   - `LightPlayerStartCoin=0` → start/coin LEDs dark by engine design — `W:\LEDBlinky\Settings.ini` L16 (rank 1). *(Owner must flip to `1`, then restart LEDBlinky — Claude is permission-blocked from writing outside the repo.)*
   - Physical outcome after the 21:58 re-light **unverified** — proven on disk only (rank 2; owner-eyes gate).
   - **Flash API lacks board id** → port test/calibration can miss boards 2–3 — `backend/routers/led.py:2809-2822` (`set_port` omits `controller_id`) (rank 3).
   - Input-code dual membership (mouse ↔ P1 B1/B3) → write-order-dependent color (rank 4).
   - **Stock `DEFAULT_INPUT_CODES` fallback still coded** → a missing InputMap label silently reintroduces wrong MAME codes — `backend/services/led_vendor_control_groups.py:178` (rank 6).
   - Trackball wired (board 3 ch 13–15) but excluded from design DEFAULT (rank 7).
   - Gateway log truncated every `start-aa.bat` launch → forensics lost — `start-aa.bat:279` (rank 8).
   - **Repo vs drive `led_channels.json` divergence** → agents reading the ~1585-byte repo stub get the wrong map; law is `W:\configs\ledblinky\led_channels.json` (rank 9).
6. **Advanced tabs still dark** — `BLINKY_ADVANCED_TABS_ENABLED=false` (`LEDBlinkyPanelNew.jsx:700`).
7. **Open Blinky TODOs** — `backend/services/blinky/sequencer.py:91,446` (`HardwareInputPoller` mocked → tutor mode can't detect real presses); `backend/services/voice/command_buffer.py:121` ("Call LED Blinky service here").

**Correction to the stale May-2026 audit:** its #1 finding (missing `onCapabilityAction` prop) is **FIXED at HEAD** — `handleCapabilityAction` exists (`LEDBlinkyPanelNew.jsx:2215`) and is passed to the sidebar (`:3792`). Do not re-chase it.

---

## Q18. Temporary verbal effects path

Two distinct "temporary effect" concepts:

**(A) Named-effect allow-list** (design/preview palette, `backend/services/led_commercial_preferences.py:37-44`) — fixed semantic allowlist over installed `.lwax` templates:
```
EFFECT_FILES = {
    "knight_rider": "3backsweep.lwax",
    "forward_sweep": "3forsweep.lwax",
    "slow_fade": "slowfadeupdown.lwax",
    "dissolve": "dissolveinout.lwax",
    "curtain": "curtainclose.lwax",
    "zippy": "zippy.lwax",
}
```
Targets (`whole_design`, `top_row`, `player_1`…) at `:46-57`; any override must be a subset of `EFFECT_FILES` (`:312-322`). Read-only via `GET /blinky/effects/catalog` (`led.py:3717-3723`). Applied through the physical-try / design-publication flow with its own restore (`restore_physical_try`, `blinky_service.py:643-710`), restored on `game_stop` preemption (`:1658-1671`).

**(B) The verbal/voice priority arbiter** — `backend/services/led_priority_arbiter.py`:
- Priority **VOICE(30) > GAME(20) > ATTRACT(10) > IDLE(0)** (`LEDPriority`, `:36-41`).
- `claim(priority, animation_code, label, rom_name)` (`:96-143`): fires only if `priority >= current`; **lower-priority active animations are stacked, not destroyed**.
- `release(priority)` (`:145-184`): pops the level and **auto-resumes the next-highest stacked animation** (`_fire`, `:162-178`), or goes IDLE if the stack is empty.
- `throttled_claim` (`:186-217`): 300 ms scroll throttle (`SCROLL_THROTTLE_MS`, `:65`).
- Fire callback: `app.py:631` (`set_fire_callback(led_write_port)`) re-registered via `GameLifecycleService._ensure_led_callback_registered` → `fire_animation` (`services/game_lifecycle.py:221-249`); **native fire is a no-op unless `AA_DISABLE_NATIVE_LED != "1"`** (default `"1"`).
- Voice claims VOICE in two places: `voice_advanced.py` `_flash_voice_acknowledged()` (`:27-45`) claims (animation "129"), sleeps 1.5 s (`_VOICE_ACK_SECONDS`), releases in a **`finally`** (`:40-45`); `backend/services/voice/service.py:92-109` claims (animation "9") → apply → release (best-effort try/except, **not** `finally`).

**Timeout:** voice ack is a fixed 1.5 s hold then release; **no watchdog auto-timeout on a stuck claim** — release is caller-driven.

**Can a verbal/temporary effect permanently overwrite active game lighting? NO (by design).** The arbiter stacks the GAME animation and restores it on VOICE release; the ack path's `finally` guarantees release. Residual risk: the `voice/service.py` path's release isn't in a `finally`, so an exception there could leave VOICE latched until the next claim/release — but even then it *suppresses*, it does not *overwrite/persist* game state. Physical-try design effects are separately restored on preemption/`game_stop`.

---

## Q19. Preview / apply / backup / log envelope for persistent LED writes

**The full preview → apply → backup → readback → audit envelope is enforced and tested.**

Transaction primitive — `backend/services/led_transaction.py`:
- `transactional_write_text(drive_root, target_path, text, audit_entry)` (`:61-112`): backs up existing file to `<drive_root>/.aa/backups/led/<UTC-stamp>_<flattened-name>` (`_create_backup`, `:52-58`); atomic temp+`os.replace`+fsync (`:40-49`); **reads back and compares bytes** (`:77-79`); writes a **strict audit entry** (`audit_log.append_strict`, `:83-92`) with `readback_verified:True, transactional:True`; **rolls back to original bytes on any failure** (`:98-112`). Returns `{backup_path, readback_verified, audit_log_written}`.
- `transactional_write_set(...)` (`:115+`): multi-file atomic — all previews validated before the first mutation, full-set rollback on any failure.

Apply routes (all enforce preview_id match + dry-run + backup + log):
- `POST /profile/preview` (`led.py:1283-1301`) / `POST /profile/apply` (`:1304-1381`): `_require_matching_preview` (`:1315-1319`) rejects stale previews (422 on `missing_buttons`); resolves `dry_run` (default `app.state.dry_run_default`) + `backup_on_write`; logs `led_profile_apply` with `backup_path` (`:1341-1350`); returns `{status, dry_run, target_file, backup_path, preview}`.
- `POST /channels/apply` (`:1056-1086`): same envelope.
- `POST /game-profile/apply` (`:1991-2013`): **hard-requires** `preview_id` (409 "Preview this game lighting before confirming it").
- Translator `translate()` also writes through `transactional_write_text` (`led_blinky_translator.py:949-960`).
- All write routes gate on `require_scope(request,"config")` + `_reject_blinky_voice_write(...)` — voice cannot trigger persistent writes.

Tests: `backend/tests/test_led_transaction.py` (`test_transaction_rolls_back_when_strict_audit_fails`, `test_game_profile_store_writes_readback_and_strict_audit`, `test_write_set_rolls_back_every_target_when_strict_audit_fails`, `test_write_set_rejects_stale_preview_before_any_mutation`); `backend/tests/test_led_panel_route_contracts.py::test_every_led_blinky_panel_api_contract_is_mounted` asserts every preview/apply pair is mounted. Supporting: `test_led_mapping_service.py`, `test_led_blinky_translator.py`, `test_led_commercial_preferences.py`, `test_led_commercial_routes.py`, `test_led_mutation_lock.py`, `test_blinky_design_preference.py`, `test_blinky_physical_try_guard.py`, `test_blinky_voice_write_rejection.py`.

**Backup canonical location:** `<drive_root>\.aa\backups\led\<UTC>_<flattened target>`. *(Note: `W:\LEDBlinky\LEDBlinkyInputMap.xml` also has vendor-side `.bak` snapshots from earlier tooling; the AA-owned durable backups are under `.aa/backups/led/`.)*

---

## Q20. Immediate next-action checklist for finishing LED Blinky

The exact requested sequence (detection proof → status card → lifecycle consistency → persona constitution → clean seal) is **NOT PRESENT verbatim** as a single in-repo checklist. Two real checklists exist and are the closest authoritative sources.

**(A) `logs/2026-07-27-led-blinky-audit-closure.md` §7 "Recommended next actions" (verbatim, condensed) — treat this file as SSOT per its own header ("the only document to operate from going forward"):**
1. Owner: look at the panel; report colors of the 16 player buttons (esp. P2 back row), A1/A2, mouse buttons, start/coin.
2. Owner: flip `LightPlayerStartCoin` `0`→`1` in `W:\LEDBlinky\Settings.ini`, save; restart LEDBlinky.
3. Owner: confirm whether the photo's four lit P2 buttons are the ones you call 1–4.
4. Architect: one-line policy each — (a) Try stays screen-only vs physical-with-restore; (b) trackball in design yes/no.
5. Later chips: multi-board `controller_id` on flash; gateway log rotate-not-truncate; optional fail-closed when InputMap label missing.
6. Operational law: always `W:\configs\ledblinky\led_channels.json`; never the repo stub.

The most recent sessions (`logs/2026-07-28.md`, `logs/2026-07-24-truthful-blinky-status-recovery.md:38-42`) reduce the remaining gate to: **the owner-observed three-region photon test is the final hardware acceptance gate.**

**(B) Clean-seal checklist `docs/golden-drive-execution-plan-2026-06-09.md`:** open items `WO-26` (remove service-role key — **hard gate**, `:53`), `WO-30` (unify identity root, `:51`), `WO-29` (narrow docs shipped, `:54`), `WO-23` (clone #1 proof checklist, `:63`). Enforced by `scripts/factory_seal.py`.

**Requested sequence mapped to cited evidence (INFERRED assembly):**
- **Detection proof** → owner three-region photon test + `LightPlayerStartCoin=1` flip are the open hardware gates (closure §7 items 1–3; `logs/2026-07-28.md`). No automated optical proof exists.
- **Status card** → largely delivered: deterministic blocked/status card with `cabinet_binding_missing` and no auto-Apply (`logs/2026-07-24-truthful-blinky-status-recovery.md`); residual is producing real cabinet-binding evidence. (A dedicated "Game Lighting Status" *card* is still NOT PRESENT — Q8.)
- **Lifecycle consistency** → PID-tracked game-stop path exists + tested (`backend/services/game_lifecycle.py`, `backend/tests/test_blinky_game_stop_lifecycle.py`). Residual risk: flash API missing board id (item 5 above) and `sequencer.py:91` mocked poller.
- **Persona constitution** → built + tested (`backend/services/blinky_constitution.py`, `prompts/blinky.prompt`, `backend/tests/test_blinky_constitution.py`). No open constitution defect.
- **Clean seal** → gated on WO-26 (service-role key removal — still ☐) plus retiring the residual direct Supabase clients (Q12: `prospects.js`, `supabase_client.js`, `supabase_client.py`) so a sealed RLS-only token-scoped image actually functions.

---

## Appendix — Stale documents a cold reader must NOT trust

Several in-repo docs are out of date and will actively mislead. Trust code at HEAD and the closure log over these:
- **`docs/audits/panels/led-blinky.md`** (dated 2026-05-28): cites the feature flags at lines 206/207 with `BLINKY_HARDWARE_VALIDATION_ENABLED=true` (actual: `LEDBlinkyPanelNew.jsx:700-702`, all `false`); scores the panel "4.4/10"; claims `useBlinkyChat.js`/`ChatBox.jsx` "do not exist" (they do, as dead legacy). Its #1 finding (missing `onCapabilityAction`) is already fixed.
- **`docs/config/operational_sequence_manifest.yaml:50`** promises an offline Whisper fallback that is **not implemented**.
- **`.env.template:10,18` and `docs/SUPABASE_SETUP.md:3-18`** still promote putting a `service_role`/secret key on the device — contradicts the cabinet-bound scoped-credential direction (WO-26).
- **`led_channels.json` repo stub** (~1585 bytes) vs the drive law `W:\configs\ledblinky\led_channels.json` — always read the drive file.

**Single sources of truth to prefer:** `logs/2026-07-27-led-blinky-audit-closure.md` (LED Blinky state), `docs/CLONE_PROTOCOL.md` + `scripts/factory_seal.py` (seal), `backend/services/cabinet_bindings.py` (input↔LED authority split), and the code at HEAD over any dated audit.
