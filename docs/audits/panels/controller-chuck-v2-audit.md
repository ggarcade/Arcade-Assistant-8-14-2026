# Controller Chuck V2 - Production Readiness Audit

- Date: 2026-05-30
- Branch audited: codex/2026-04-23-baseline (live W: tree)
- Scope: detection, config generation, physical input, AI-driven config editing,
  drive-duplication readiness, dead code, write-endpoint security.
- Method: every file:line reference below was read against the live W: drive
  code. The handed-in prompt was treated as a hypothesis only. Where live code
  contradicts the prompt, the finding is marked STALE PROMPT CLAIM with evidence.
- Constraint: this is an audit. No code was changed. No fixes were applied.

## Auditor's note on the prompt's accuracy

The prompt's "Known Issues" list and "Files To Read" list are materially stale
against the live branch. Of the 12 numbered claims, only 3 are fully accurate,
4 are partially accurate (right idea, wrong location or wrong consequence), and
5 are false on the live code. Two files the prompt told me to read
(`backend/routers/controller_ai.py`, `backend/tests/test_controller_ai_router.py`)
do not exist anywhere on W:, and the cited V1 evidence pack
(`docs/audits/panels/controller-chuck-v1-verification.md`) does not exist either
(the panels folder contains `controller-wizard.md`, not a controller-chuck doc).
The full claim-by-claim verdict is in the table titled "Prompt claim verification"
below. This does not weaken the audit; it is the reason the audit was done
against live code rather than the prompt.

---

## Summary table - all findings ranked by priority

Priority key: P0 blocks the production test, P1 degrades production, P2 cleanup.
The production test (builder's own words): duplicate the A: drive to a new
cabinet with a different encoder board, power on, and Chuck auto-detects the
board and generates all config files without manual intervention.

| ID | Priority | Finding | Primary evidence | Section |
|----|----------|---------|------------------|---------|
| F-01 | P0 | Detection only recognizes a hardcoded VID/PID list plus 3 name substrings; a genuinely different encoder board raises BoardNotFoundError | usb_detector.py:50-160, 966-967; chuck/detection.py:320-331 | 1 |
| F-02 | P0 | `known_encoders.json` is never loaded by any detection code; the documented "encoder database" extension path is dead | known_encoders.json (whole file); no loader anywhere in usb_detector.py / chuck/detection.py / device_scanner.py | 1 |
| F-03 | P0 | Only MAME is wired controls.json -> emulator config; FlyCast/Model2/Supermodel/Demul have no writer; the `key_mapping_rules` translator is written-never-read | controller_cascade.py:1090-1121, 1229-1245; emulator_registry.py:23,309-554; launchbox.py:1860 | 2 |
| F-04 | P0 | `apply_config` is an unauthenticated arbitrary-file-write: `target_path` + `content` taken from the request body, written verbatim, no scope/voice/sanctioned-path guard | chuck_hardware.py:1644-1682 | 7 |
| F-05 | P1 | Board identity is inconsistent across three sources; the board recorded in controls.json (d209:1601) is not in the detection catalog at all | controls.json board block; usb_detector.py:50-82; known_encoders.json | 1, 5 |
| F-06 | P1 | Placeholder Pacto VID/PID `1234:5678` is live in production code in two places; real Pacto boards can never match by VID/PID | pactotech.py:31-32; usb_detector.py:109-115 | 1, 5 |
| F-07 | P1 | MAME apply writes `Emulators/MAME/cfg/default.cfg` but reports and validates `config/mame/cfg/default.cfg`; validate-after-apply never sees the written file | controller.py:1549,1608,1641 | 2, 4 |
| F-08 | P1 | `emulator_mame.py POST /config/apply` performs a real file write with no `reject_voice_write` (scope-only) and defaults to non-dry-run | emulator_mame.py:40-46, model field dry_run default False | 7 |
| F-09 | P1 | `launchbox.py` imports/calls `generate_mame_config_xml`, which does not exist; the per-game MAME lane silently no-ops via swallowed ImportError | launchbox.py:1853,1863,1879 | 2, 6 |
| F-10 | P1 | All Chuck writes except cascade/apply hardcode `x-turn-mode: chat`; the voice-write guard can never reject those routes even on a voice turn | ControllerChuckPanel.jsx:133-138,1181-1185,1222-1225; apiHelpers.js:73-82 | 7 |
| F-11 | P1 | `ipac_service.py` (the real I-PAC hardware mode-switch tool) is orphaned - no router or import wires it; mode switching cannot happen out of the box | ipac_service.py:22-99; no caller in backend/routers | 3, 6 |
| F-12 | P1 | Sacred Button Law is enforced only on `/profiles/mapping-override` and is bypassable via client `force=true`; the bulk write paths never call it | controller_bridge.py:132-175,225; controller.py:248-318,530 | 4 |
| F-13 | P1 | MAME write target is inconsistent: `MameConfigWriter` default is `Emulators/MAME Gamepad/cfg` while every live caller writes `Emulators/MAME/cfg` | mame_config_generator.py:671; controller.py:1549; controller_cascade.py:66 | 2, 5 |
| F-14 | P1 | I-PAC capability profiles (ipac2/ipac4/zerog) are defined but unreachable from detection; only tests call `from_board_type` | mapping.py:133-154; grep from_board_type -> only mapping.py + tests | 3 |
| F-15 | P1 | Three `mame-config` mutation routes skip `_ensure_writes_allowed`, so they write even when the drive-write kill switch is off | controller.py:1542-1543,1695-1696,1742-1743 | 7 |
| F-16 | P1 | Hardcoded host assumptions break on a duplicated drive: Xbox360 VID/PID anchor and a `C:\Program Files\WinIPACV2` exe path | chuck/mame_config.py:48; ipac_service.py:18 | 5 |
| F-17 | P2 | `require_scope` is a header-equality check, not authentication; any local curl with `x-scope: config` passes every guarded write | policies.py:92-121 | 7 |
| F-18 | P2 | `emulator_registry.key_mapping_rules` populated for 26 emulators, consumed nowhere (written-never-read) | emulator_registry.py:23,309-554; only read site is dead launchbox path | 2, 6 |
| F-19 | P2 | `chuck/diagnostics.py` health-check registry and event log are never populated outside tests; report always HEALTHY over zero checks | diagnostics.py:148-191; no production register_health_check caller | 6 |
| F-20 | P2 | Empty `wiz/` package shell with orphan `ai.cpython-310.pyc` bytecode for a deleted source | backend/services/wiz/ (init only) + __pycache__/ai.cpython-310.pyc | 6 |
| F-21 | P2 | `README.md` and `PERFORMANCE_AUDIT.md` describe a prior component (wrong endpoints, non-existent files/state) | README.md:88,98-104,299; PERFORMANCE_AUDIT.md:8-9,165 | 6 |
| F-22 | P2 | `remediate_controller_config(auto_commit=True)` can commit a mapping write in-process, bypassing the HTTP scope/voice guards | chuck/ai.py:930-936 | 4 |
| F-23 | P2 | Committed mojibake in the Wiz default prompt and debug `print()` statements left in the input capture loops | chuck/ai.py:59; chuck/input_detector.py:1120,1146,1153,1179 | 6 |
| F-24 | P2 | `known_encoders.json` first array element is a `_todo` string-stub object, not a board record; any naive loader must skip index 0 | known_encoders.json:2-4 | 1 |

---

## Prompt claim verification

Each numbered claim from the prompt's "Known Issues" list, checked against live code.

| # | Prompt claim | Verdict | Evidence |
|---|--------------|---------|----------|
| 1 | PactoTech VID/PID placeholders at pactotech.py:27-28 (0x1234/0x5678) | PARTIAL | Placeholders are real but at pactotech.py:31-32 (27-29 is the TODO comment). Same placeholder is also live in usb_detector.py:109-115. |
| 2 | known_encoders.json has only 1 entry (Brook UFB) | TRUE | 1 real board (Brook 0c12:0ef8) plus a `_todo` stub object. known_encoders.json:5-14. But see F-02: the file is not even consumed. |
| 3 | I-PAC profiles in mapping.py:134-153 unreachable from detection | PARTIAL | Substance TRUE (no production caller of from_board_type); dict is at mapping.py:133-154, I-PAC entries 134-145. |
| 4 | Voice-write guard fails open (x-turn-mode not sent by frontend) | FALSE | Frontend always sends x-turn-mode via buildStandardHeaders (identity.js:25-35). Guard does fail open for header-less non-browser callers by design (controller_shared.py:47-52). Real issue is F-10, not a missing header. |
| 5 | golden-reset and mame-config/apply not guarded | FALSE (for controller.py) | controller.py golden-reset (1062-1064) and mame-config/apply (1542-1543) both carry require_scope + reject_voice_write. The genuinely under-guarded writes are emulator_mame.py /config/apply (F-08) and chuck_hardware.py apply-config (F-04). |
| 6 | mapping_recovery.py ends with `# rest????` at line 431 | FALSE | File is 436 lines, compiles clean, ends with a structured `# TODO(chuck):` block. No `# rest` string in source. |
| 7 | Dual AI backends: chuck/ai.py vs services/wiz/ai.py | PARTIAL | chuck/ai.py is a real 978-line module (ALIVE). services/wiz/ai.py source is deleted (only orphan .pyc). Live wiz chat is wiz_service.chat_with_wiz, not wiz/ai.py. |
| 8 | Three orphan components: MicButton, DiagnosisToggle, ContextChips | FALSE | MicButton.jsx does not exist. ContextChips.jsx and DiagnosisToggle.jsx are imported and rendered by EngineeringBaySidebar.jsx:11-12,737-738,808 - not orphans. |
| 9 | controller_ai.py exists (146 LoC) despite prior audits | FALSE | Does not exist anywhere on W:. No test_controller_ai_router.py either. |
| 10 | README.md and PERFORMANCE_AUDIT.md are stale | TRUE | Both describe a prior component. See F-21. |
| 11 | InputDetectionService singleton mismatch (wizard vs chuck_hardware) | FALSE (as stated) | wizard_mapping.py imports chuck_hardware.get_input_detection_service (shared singleton). Genuinely separate instances exist instead in wizard_router.py:91 and led.py:1646. |
| 12 | controls.json -> per-emulator translator exists in dead code (key_mapping_rules) | TRUE | key_mapping_rules is populated for all 26 emulators and never read. See F-18. |

---

## Section 1: Encoder Board Detection Pipeline

### Runtime path (wire to wire)

`chuck/detection.py` is the orchestration entry point (cache TTL, hot-plug
polling, events). It holds no board list; it delegates to `usb_detector`
(`chuck/detection.py:24-31`, `DefaultUSBBackend` at 127-138). The real matching
engine is the hardcoded `KNOWN_BOARDS` dict in `usb_detector.py:50-160`, reached
via `get_board_by_vid_pid` / `detect_usb_devices`. `device_scanner.py` is a
subordinate evidence source; `usb_detector` lazily imports it and promotes only
entries already tagged `suggested_role == "arcade_encoder"`
(`usb_detector.py:428-445`).

### What Chuck can actually detect today (not what docs claim)

- By VID/PID (hardcoded `KNOWN_BOARDS`, usb_detector.py:50-160): Ultimarc
  I-PAC2/I-PAC4/PacDrive/PAC-LED64/J-PAC (d209:0501/0502/1500/1401/0511), three
  "Paxco Tech" boards (0d62:*), the fake "Pacto Tech NinePanel" (1234:5678),
  Logitech F310, two Xbox/XInput IDs (045e:028e/02ea), Sony DS4, Switch Pro,
  Brook UFB (0c12:0ef8).
- By name substring (device_scanner.py:146-164, 224-244): "8bitdo", "brook",
  "pacto"/"pactec", "xbox"/"controller", plus Ultimarc trackball d209:15a1 and
  LED-Wiz 0xfafa.
- Not detectable at all: anything whose VID/PID is not a `KNOWN_BOARDS` key and
  whose name contains none of those substrings (Xin-Mo, generic Zero Delay, an
  I-PAC variant not in the list, and - critically - the board recorded in this
  drive's own controls.json).

### F-01 (P0) - Unknown boards fall through to BoardNotFoundError
- State: BROKEN for the production test. libusb path drops non-known boards
  unless `include_unknown=True` (usb_detector.py:814-816); `detect_arcade_boards`
  calls with False (880) and filters to KEYBOARD_ENCODER/LED_CONTROLLER
  (882-888); `get_board_by_vid_pid` short-circuits on non-membership
  (usb_detector.py:966-967), and `chuck/detection.py:320-331` raises
  BoardNotFoundError. A different encoder board is invisible.
- Fix: drive detection from a data catalog plus a generic "HID keyboard-encoder"
  fallback class so an unrecognized board is still surfaced as a usable encoder.
- Priority: P0.

### F-02 (P0) - known_encoders.json is dead
- State: DEAD. No file in the detection pipeline loads known_encoders.json
  (no json.load / open against it in usb_detector.py, chuck/detection.py, or
  device_scanner.py). The canonical catalog is the hardcoded `KNOWN_BOARDS`
  dict. The Brook entry exists in both places independently (drift risk).
- Fix: make `KNOWN_BOARDS` load from known_encoders.json at startup so the JSON
  becomes the real single source of truth.
- Priority: P0.

### F-05 (P1) - Three-way board identity mismatch
- State: BROKEN/inconsistent. This drive's controls.json records board
  vid 0xD209 / pid 0x1601 "PacDrive 2000T". That pid (1601) is NOT in
  `KNOWN_BOARDS` (which has d209:1500 "Ultimarc PacDrive", not 1601).
  known_encoders.json lists only Brook (0c12:0ef8). So the configured board, the
  JSON catalog, and the hardcoded catalog name three different devices, and the
  configured board is not VID/PID-detectable.
- Fix: reconcile the configured board, the JSON catalog, and KNOWN_BOARDS to a
  single identity; add d209:1601 if that is the real cabinet board.
- Priority: P1.

### F-06 (P1) - Placeholder Pacto VID/PID live in production
- State: BROKEN. pactotech.py:31-32 (VID 0x1234 / PID 0x5678) and the mirrored
  "Pacto Tech NinePanel" entry usb_detector.py:109-115 are test/fake IDs. Real
  Pacto boards can only be caught by the name-substring path, never by VID/PID.
  Note also the vendor-spelling split: KNOWN_BOARDS uses "Paxco Tech" (0d62:*)
  AND "Pacto Tech" (1234), but device_scanner only matches "pacto"/"pactec",
  never "paxco".
- Fix: replace placeholders with real enumerated Pacto IDs (requires physical
  hardware) and unify the vendor spelling.
- Priority: P1.

### Is the detected board served to the UI?
The in-memory `BoardInfo` from `chuck/detection.py` is never persisted
(`encoder_state.py` stores only mode/drift baseline at `encoder_state.json`, not
board identity). `/status` and `/devices` re-derive board candidates live each
call. So the board identity is served only as long as the process and the USB
match hold; nothing durably records "this cabinet has board X".

---

## Section 2: Config File Generation Pipeline

### Can Chuck generate a MAME default.cfg today? Yes, end to end.
`MameConfigWriter.read_controls()` (mame_config_generator.py:687-693) reads
controls.json; `generate_mame_config()` (322) builds the XML
(`mameconfig version="10"` / `<input>` / `<port>` / `<newseq>`); `write()` (761)
writes it. Three live MAME write sites exist: cascade
(controller_cascade.py:785,797-798), router (controller.py:168,174), wizard
(wizard_router.py:276). The controls.json -> MAME link is real and works.

### Everything else
- RetroArch: real, via the generic `.cfg` key=value writer
  (controller_cascade.py:668-681, CONFIG_WRITERS["cfg"] at 1239) and a second
  translator in input_profile_generator.py. ALIVE.
- FlyCast, Supermodel, Model2, Demul: registry metadata only
  (emulator_registry.py:437-480). No config writer, no runner, not in
  DEFAULT_CONFIG_PATHS or RUNNER_REGISTRY. MISSING.
- TeknoParrot: split-brain. Disabled in the cascade
  (controller_cascade.py:80-82 UNSUPPORTED_EMULATORS) but a real dedicated
  writer exists at wizard_mapping.py:1020 / console.py:1350. ALIVE only via the
  TP-profile route, DEAD via the cascade.

### F-03 (P0) - No controls.json translator for non-MAME emulators
- State: BROKEN/missing. The generic runner `_run_emulator_step` does not read
  controls.json; it reads a per-emulator baseline mapping
  (controller_cascade.py:1090) and skips if empty (1109-1121), then writes raw
  keys with no translation from `p1.button1` to each emulator's native key name.
  The translation data that would bridge this (`key_mapping_rules`) is dead
  (F-18). So "one mapping -> EVERY emulator configured" is false; only MAME is
  truly wired from controls.json.
- Fix: wire `key_mapping_rules` (or input_profile_generator translators) into a
  controls.json -> per-emulator writer dispatched from the cascade.
- Priority: P0.

### controller_cascade.py registries
- RUNNER_REGISTRY (1229-1235): led, mame (dedicated XML), retroarch/dolphin/pcsx2
  (generic). Everything else falls to the default generic runner (1248-1249).
- CONFIG_WRITERS (1237-1245): format-keyed (ini/cfg/yaml/yml/xml/toml/json), not
  emulator-keyed. They patch existing files generically; they do not translate
  control keys.

### F-07 (P1) - MAME apply/validate path divergence
- State: BROKEN (verified by direct read). controller.py:1549 writes
  `Emulators/MAME/cfg/default.cfg`, but the response advertises
  `config/mame/cfg/default.cfg` (1608) and `/mame-config/validate` reads
  `config/mame/cfg/default.cfg` (1641). Validate after apply cannot find the file
  apply wrote, and the apply response reports a path it did not write to.
- Fix: use one canonical MAME cfg path constant across apply/validate/response.
- Priority: P1.

### F-09 (P1) - LaunchBox per-game MAME lane is dead
- State: BROKEN. launchbox.py:1853 imports `generate_mame_config_xml` and calls
  it at 1863, but no such function is defined (the real name is
  `generate_mame_config`). The ImportError is swallowed by the broad except at
  1879, so the lane silently no-ops.
- Fix: correct the import/call name and let the error surface.
- Priority: P1.

### F-13 (P1) - MAME write target inconsistency
- State: inconsistent. `MameConfigWriter.DEFAULT_MAME_CFG`
  (mame_config_generator.py:671) targets `Emulators/MAME Gamepad/cfg`, but every
  live caller writes `Emulators/MAME/cfg` (controller.py:1549,
  controller_cascade.py:66). A duplicated drive may end up with configs in the
  wrong folder depending on which path is invoked.
- Fix: single shared constant for the MAME cfg directory.
- Priority: P1.

### chuck/mame_config.py vs services/mame_config_generator.py
Not duplicates. `mame_config_generator.py` writes control bindings (the real
default.cfg). `chuck/mame_config.py` writes only a device-anchor `ctrlr/pacto.cfg`
and edits mame.ini; its `generate_mame_anchor` (mame_config.py:90) has no caller
in the scanned tree (orphaned) and hardcodes an Xbox360 VID/PID (see F-16).

---

## Section 3: Physical Input Detection

### Press to UI (wire to wire)
`input_detector.py` runs up to three daemon listeners: pynput keyboard
(461-464), pygame joystick polling (1057-1194), native Windows XInput via ctypes
(999-1055). A press routes through `on_input_detected` (613-670) to
`_emit_event` (1222-1227), which calls registered handlers. The chuck_hardware
router registers a `_capture` handler that stores the event in the module global
`_latest_input_event` (chuck_hardware.py:392-405). The UI polls it via
`GET /controller/input/latest` (useInputDetection.js:32, 1000 ms interval) and
`GET /controller/diagnostics/next-event` (diagnostics.py:12).

### Can Chuck detect a press right now?
- Encoder board enumerating as keyboard: Yes (pynput, 461-464).
- XInput / USB gamepad: Yes (pygame loop 1113-1121 and native XInput loop
  1022-1048). The end-to-end input-learn path is functional.

### F-11 (P1) - ipac_service.py is orphaned
- State: DEAD wiring. `IPACManagerService.apply_hardware_mode` (ipac_service.py
  :22-88) shells out to WinIPAC.exe to switch an I-PAC into the correct mode.
  Real implementation, but no router or import constructs it
  (no IPACManagerService/get_ipac_service reference under backend/routers). For
  "works out of the box" on a board that ships in the wrong mode, this matters.
- Fix: expose a guarded endpoint that calls get_ipac_service().apply_hardware_mode.
- Priority: P1.

### F-14 (P1) - I-PAC capability profiles unreachable
- State: DEAD path. mapping.py:133-154 defines ipac2/ipac4/zerog profiles, but
  the only entry point `from_board_type` is called only by tests
  (test_chuck_mapping.py:100,334). MappingService is always built with the
  generic default BoardCapabilities (mapping.py:171,551,570). A detected I-PAC
  never gets its real pin count/profile.
- Fix: have detection select the matching profile via from_board_type.
- Priority: P1.

### Singleton state (prompt claim 11 corrected)
There is one shared InputDetectionService singleton across chuck_hardware and
wizard_mapping (wizard_mapping.py:25 imports chuck_hardware's factory). Genuinely
separate instances exist instead at wizard_router.py:91 and led.py:1646; a press
captured by those listeners lands in a different handler set than the shared
`_latest_input_event`. This is a narrower fragmentation than the prompt claimed.

---

## Section 4: Config File Editing by AI

### Can the AI propose a mapping change today? Yes.
There is no free-text "action block" parser in chuck/ (no tool_call/action_block
matches). The mechanism is the directly-callable `remediate_controller_config`
(chuck/ai.py:862-969), which calls `ControllerBridge.propose_override` (897-905)
and returns a structured proposal (916-927: phase, control_key, pin, conflicts,
reasoning). The HTTP contract is `MappingOverrideRequest` (controller.py:229-241).

### Does ExecutionCard -> apply work end to end? Yes.
ExecutionCard.jsx:29-39 calls `onExecute(proposal.payload)` only after a physical
EXECUTE tap; the card itself makes no backend call. For Chuck the action is a
`chuck_capability_action` routed to `handleCapabilityAction`
(ControllerChuckPanel.jsx:1299-1357). Mapping capability -> preview only;
`cascade.trigger` with apply -> `handleCascadeApply` -> real
`POST /cascade/apply` (apiHelpers.js:73); config_lane -> preview only. The
guarded `/profiles/mapping-override` commit (controller.py:526-530) is the
real write path. End to end is complete and gated by a user tap.

### F-12 (P1) - Sacred Button Law only partially enforced
- State: BROKEN as a global invariant. `validate_sacred_law`
  (controller_bridge.py:132-175) is called only inside `detect_conflicts`
  (225), which runs only on the `/profiles/mapping-override` bridge path, and is
  bypassable with client `force=true` (controller.py:530). The bulk write paths
  `/mapping/apply`, `/mapping/reset`, `/admin/golden-reset` write controls.json
  via `validate_mapping_structure` (controller.py:248-318), which checks pin
  conflicts and required keys but never calls the Sacred Law validator.
- Fix: run validate_sacred_law inside validate_mapping_structure so every write
  path enforces it; gate `force` behind an explicit override scope.
- Priority: P1.

### F-22 (P2) - In-process auto-commit bypass
- State: latent. `remediate_controller_config(auto_commit=True)`
  (chuck/ai.py:930-936) calls `bridge.commit_override` directly, bypassing the
  HTTP require_scope / reject_voice_write that protect the endpoint. Only a risk
  if the AI layer is allowed to call it with auto_commit; the HTTP path is safe.
- Fix: route all commits through the guarded endpoint, or replicate the guards
  in the in-process tool.
- Priority: P2.

### Capability registry is not enforced on the controller write path
`chuck_constitution.py` defines a tiered capability registry
(writable/readable/route_only) and `enforce_capability_action` (456-510), but
controller.py does not import it; it only shapes the AI prompt (chuck_service.py
:97) and is enforced in the separate console_wizard router. The controller write
guards are the simpler require_scope + reject_voice_write pair.

---

## Section 5: Drive Duplication Readiness

What happens if you copy this drive to a new cabinet with a different encoder
board and power on:

1. Auto-detect the new hardware? Only if the new board's VID/PID is in the
   hardcoded `KNOWN_BOARDS` list or its product name contains brook/pacto/
   pactec/8bitdo. A genuinely different board (F-01) is not detected and raises
   BoardNotFoundError. known_encoders.json cannot help because it is not loaded
   (F-02). This is the central reason the production test fails today.
2. Re-generate configs for the new hardware? MAME yes (if controls.json has a
   mapping); FlyCast/Model2/Supermodel/Demul have no writer; other emulators
   need a per-emulator baseline that nothing generates from controls.json (F-03).
3. Board identity is already inconsistent on this very drive (F-05): controls.json
   names a board (d209:1601) that the detector cannot match.

### F-16 (P1) - Host-specific hardcoded assumptions
- State: BROKEN on a different host. `chuck/mame_config.py:48` hardcodes
  `VID_045E&PID_028E` (Xbox360) as the device anchor for every board;
  `ipac_service.py:18` hardcodes `C:\Program Files\WinIPACV2\WinIPAC.exe`. Note
  also `drive_root.py` contains an A:\ remap shim (329-338) - the one place the
  legacy A: assumption is still encoded.
- Fix: derive the anchor from the detected device and make the WinIPAC path
  configurable.
- Priority: P1.

### Portability that is correct
controller.py and the generators derive all write paths from
`request.app.state.drive_root` (resolved from `AA_DRIVE_ROOT` via
`backend/constants/drive_root.py`); there are no hardcoded drive letters in the
mutation routes. This part is duplication-safe.

Verdict: the drive-duplication production test FAILS today for a different
encoder board. The config-write paths are portable, but detection and
multi-emulator generation are not production-ready for unknown hardware.

---

## Section 6: Dead Code and Regression Map

| Item | Classification | Evidence |
|------|----------------|----------|
| mapping_recovery.py | ALIVE / complete (436 lines, compiles, ends with TODO block) | 3 call sites in chuck_hardware.py:596,654,712. STALE PROMPT CLAIM: no `# rest????`. start_listening_session (88) is an honest documented stub. |
| controller_ai.py (router) | DOES NOT EXIST | glob `**/controller_ai.py` -> none. STALE PROMPT CLAIM. |
| test_controller_ai_router.py | DOES NOT EXIST | glob -> none. STALE PROMPT CLAIM. |
| emulator_registry.key_mapping_rules | DEAD (written-never-read) | F-18: only read site is the dead launchbox path (1860), value discarded. |
| services/wiz/ai.py | DEAD (orphan .pyc only) | F-20: source deleted; wiz chat is wiz_service.chat_with_wiz (wiz_service.py:150). |
| ContextChips.jsx / DiagnosisToggle.jsx | ALIVE (not orphans) | EngineeringBaySidebar.jsx:11-12,737-738,808. STALE PROMPT CLAIM. |
| MicButton.jsx | DOES NOT EXIST | no matches under frontend/src. |
| ipac_service.py | BROKEN (orphan, real code, no caller) | F-11. |
| chuck/mame_config.py generate_mame_anchor | BROKEN (orphan, no caller) | mame_config.py:90; hardcoded Xbox360 anchor (F-16). |
| chuck/diagnostics.py registry | BROKEN (never populated in prod) | F-19. |
| input_profile_generator.py | PARTIAL: Dolphin/Cemu wired to console_wizard; 9 generic-patch generators orphaned | console_wizard.py:3130,3189,3196; no TODO/stub strings in file. |
| README.md / PERFORMANCE_AUDIT.md | STALE docs | F-21. |

### F-18 (P2) - key_mapping_rules written-never-read
- State: DEAD. Field declared at emulator_registry.py:23, assigned for all 26
  emulators (309-554), never consumed (only read site is the broken launchbox
  line 1860, which discards it). This is exactly the translator data F-03 needs.
- Fix: either wire it into the config pipeline (preferred) or delete it.
- Priority: P2 (becomes the enabler for F-03).

### F-19 (P2) - diagnostics registry never populated
- State: DEAD in production. register_health_check / log_event have no
  production caller (diagnostics.py:148-191); generate_report returns HEALTHY
  over zero checks; ai.py:833-845 surfaces empty arrays.
- Fix: register real checks (USB backend, drive-root, MAME cfg presence).
- Priority: P2.

### F-20 (P2) - empty wiz package + orphan bytecode
- State: DEAD. backend/services/wiz/ has only `__init__.py` ("# wiz package")
  plus `__pycache__/ai.cpython-310.pyc` for a deleted source.
- Fix: delete the wiz/ package directory.
- Priority: P2.

### F-21 (P2) - stale docs
- State: STALE. README.md references endpoints that do not exist
  (`/api/config/preview|apply` :98-104, `/api/ai/chat` :299,
  `/api/hardware/arcade/boards/supported` :88) and a state shape the live panel
  no longer has. PERFORMANCE_AUDIT.md audits a non-existent
  `ControllerChuckPanel-Optimized.jsx` (:165) and `PinMappingGrid/PlayerSection`
  (:8-9) structure.
- Fix: rewrite or delete both.
- Priority: P2.

---

## Section 7: Security Gaps for Write Endpoints

### Guard mechanics (verified)
- `require_scope` (policies.py:92-121): checks that the `x-scope` header equals
  config/state/backup. Header-equality only - NOT authentication. Any local curl
  supplying `x-scope: config` passes (F-17).
- `reject_voice_write` (controller_shared.py:42-57 -> chuck_constitution.py
  :513-518): rejects only when `x-turn-mode` normalizes to "voice". Absent header
  resolves to "chat" and is allowed - documented fail-open
  (controller_shared.py:47-52).
- `confirmed_by`: only `/profiles/mapping-override` uses it, and it is
  client-supplied (controller.py:240 default "user"), never server-derived.

### Full mutation inventory and guard state

controller.py (8 mutations, all carry require_scope("config") + reject_voice_write):
- POST /profiles/mapping-override (470): + _ensure_writes_allowed. confirmed_by
  client-supplied; force=true bypasses Sacred Law (F-12).
- POST /mapping/apply (761), /mapping/reset (965), /admin/golden-reset (1047),
  /cascade/apply (1331): + _ensure_writes_allowed.
- POST /mame-config/apply (1530), POST + DELETE /mame-config/hot-swap (1684/1735):
  MISSING _ensure_writes_allowed (F-15). /admin/golden-reset is destructive
  (shutil.rmtree of profiles at 1131) gated by client `confirm=true` + the
  config scope + voice guard.

chuck.py (2 mutations, correctly guarded): POST /controller-config-apply (143)
and /controller-config-restore (165) both have require_scope("config") +
reject_voice_write.

chuck_hardware.py:
- /board/repair (436), /board/firmware/apply (520): require_scope("config") +
  ensure_writes_allowed, NO reject_voice_write.
- /board/mapping/apply (698): require_scope("config"), NO ensure_writes_allowed,
  NO reject_voice_write. Writes controls.json.
- /refresh (1496), /input/start (925), /input/stop (956): require_scope("state")
  only.
- POST /api/local/hardware/apply-config (1644): NO guards of any kind (F-04).

emulator_mame.py:
- POST /config/apply (40): require_scope("config") only, NO reject_voice_write,
  dry_run defaults False (F-08). It does apply real path/extension/key safety
  (is_allowed_file 74-78, validate_file_extension 81, filter_allowed_keys 84).

### F-04 (P0) - apply_config arbitrary file write
- State: BROKEN / critical (verified by direct read of chuck_hardware.py
  :1644-1682). `target_path` and `content` come straight from the request body;
  the only check is `target.parent.exists()` (1666); then
  `target.write_text(content)` (1682). No scope, no voice guard, no
  ensure_writes_allowed, no sanctioned-path/is_allowed_file check. The docstring
  calls it a "Safety Pipeline"; it is an overwrite-anywhere primitive (path
  traversal, can clobber any file the backend process can write).
- Fix: add require_scope + reject_voice_write + is_allowed_file sanctioned-path
  validation, or remove the endpoint.
- Priority: P0.

### F-08 (P1) - emulator_mame /config/apply missing voice guard
- State: degraded. Real write, scope-only, defaults to non-dry-run.
- Fix: add reject_voice_write and default dry_run to True.
- Priority: P1.

### F-10 (P1) - voice guard cannot fire on most Chuck writes
- State: degraded. The frontend always sends x-turn-mode (good), but only
  cascade/apply propagates the real turn mode (apiHelpers.js:73-82); all other
  Chuck writes hardcode "chat" via chuckHeaders defaults
  (ControllerChuckPanel.jsx:133-138). The generic sidebar write
  (EngineeringBaySidebar.jsx:523-529) omits turnMode entirely. So a voice turn
  can never be rejected on mapping/apply, mapping/reset, config-apply/restore.
  Also: the hardware-override write to /api/wizard/save
  (CabinetControlStatus.jsx:62) is a config mutation sent with x-scope: state.
- Fix: thread the real turn mode into every write; use config scope for the
  hardware-override write.
- Priority: P1.

### F-15 (P1) - mame-config routes skip the write kill switch
- State: degraded. /mame-config/apply and both hot-swap routes omit
  _ensure_writes_allowed (controller.py:1542-1543,1695-1696,1742-1743); they
  write even when startup disabled writes (invalid drive root).
- Fix: add _ensure_writes_allowed to those three routes.
- Priority: P1.

### F-17 (P2) - scope is not authentication
- State: by-design but worth recording. On a single-user localhost cabinet the
  threat is low, but any local process can drive every guarded write with a known
  header. The serious exposure is F-04 (no guard at all), not the scope echo.
- Fix: if multi-process exposure is a concern, add a per-session token.
- Priority: P2.

---

## Top 5 P0 blockers in fix order

1. F-02 then F-01 - Detection catalog. Make `KNOWN_BOARDS` load from
   known_encoders.json (F-02), then add a generic keyboard-encoder fallback so an
   unrecognized board is still usable (F-01). Nothing else in the production test
   works until a new board is detected. (Section 1)
2. F-05 - Reconcile board identity. Align controls.json (d209:1601), the JSON
   catalog, and KNOWN_BOARDS to one identity, and add the real cabinet board so
   this drive detects its own hardware. (Sections 1, 5)
3. F-03 (enabled by F-18) - Multi-emulator generation. Wire the dead
   key_mapping_rules into a controls.json -> per-emulator writer so the builder's
   "every emulator configured automatically" claim becomes true beyond MAME.
   (Section 2)
4. F-04 - Lock down apply_config. Add scope + voice + sanctioned-path guards to
   the unauthenticated arbitrary-file-write, or delete the endpoint. (Section 7)
5. F-07 - Fix the MAME apply/validate path divergence so a generated default.cfg
   is actually validated and reported at the path it was written to. (Section 2)

---

## Files verified for this audit (live W: tree)

Backend routers: chuck_hardware.py (1712), controller.py (1776), chuck.py (183),
wiz.py (98), diagnostics.py (16), emulator_mame.py (249).
Backend services/chuck: __init__.py (77), ai.py (978), detection.py (594),
diagnostics.py (512), encoder_state.py (224), input_detector.py (1464),
mapping.py (572), pactotech.py (199), ipac_service.py (100), mame_config.py (119).
Backend services: device_scanner.py (251), usb_detector.py (1147),
mapping_recovery.py (436), emulator_registry.py (608),
mame_config_generator.py (871), mame_pergame_generator.py (566),
controller_cascade.py (1400), controller_bridge.py (386),
input_profile_generator.py (485), chuck_constitution.py (541),
policies.py, controller_shared.py.
Backend data: known_encoders.json. Config: config/mappings/controls.json (262).
Frontend: ControllerChuckPanel.jsx (1743), apiHelpers.js (114),
chuckContextAssembler.js (179), chuckChips.js (44), ExecutionCard.jsx (78),
CabinetControlStatus.jsx (398), ContextChips.jsx (31), DiagnosisToggle.jsx (33),
hooks/useInputDetection.js (88), utils/identity.js, README.md (382),
PERFORMANCE_AUDIT.md (173).
Tests: test_chuck_ai.py, test_chuck_detection.py, test_chuck_diagnostics.py,
test_chuck_mapping.py, test_chuck_input_detector_raw.py, test_chuck_constitution.py,
test_chuck_service_constitution.py, test_chuck_voice_write_rejection.py,
test_board_sanity.py.
