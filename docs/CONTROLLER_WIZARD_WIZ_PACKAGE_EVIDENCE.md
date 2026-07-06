# Controller Wizard (Wiz) - Package Evidence Pack

Date: 2026-05-28
Package: Controller Wizard - Wiz persona only
Proof method: static code trace plus focused dry-run/unit checks

## Product Decisions Captured

- TeknoParrot is permanently dropped from Arcade Assistant. It is not V2 and not deferred.
- MAME remains deferred to the future Chuck package because it is arcade/cabinet control territory.
- PCSX2 keeps the dedicated portable `PCSX2.ini` lane. Generic cascade writes remain disabled.
- V2 Chuck stubs remain in place unless explicitly listed in this package.

## System A: Cascade Engine

The cascade engine writes new config from detected mappings. After this pass, TeknoParrot has no cascade runner and stale baseline references are skipped before the generic runner can touch them.

| Emulator | Runner | Writes Config? | Format | Status | Proof |
|----------|--------|:--------------:|--------|--------|-------|
| RetroArch | `_generic_emulator_runner` | Yes | CFG | Active | `RUNNER_REGISTRY`; `DEFAULT_CONFIG_PATHS["retroarch"]` |
| Dolphin | `_generic_emulator_runner` | Yes | INI | Active | `RUNNER_REGISTRY`; `DEFAULT_CONFIG_PATHS["dolphin"]` |
| PCSX2 | `_generic_emulator_runner` | No in cascade | INI | Dedicated lane | `GENERIC_CASCADE_WRITE_DISABLED_EMULATORS = {"pcsx2"}`; dedicated Console Wizard PCSX2 route owns writes |
| MAME | `_mame_runner` | Yes | XML/INI | Deferred to Chuck | Runner remains for arcade/cabinet package; excluded from Wiz proof scope |
| TeknoParrot | Removed | No | None | Permanently dropped | No `RUNNER_REGISTRY` entry; stale component guard returns `skipped` |

## System B: Restore Manager

`ConsoleWizardManager.restore_emulator()` restores from `configs/console_wizard/defaults/<emulator>/mapping.json` to `configs/console_wizard/current/<emulator>/mapping.json`. It creates a backup only when the current snapshot exists and differs from the default. `health()` validates snapshot drift by comparing current and default text.

| Emulator | Restore | Backup | Validation | Proof Method |
|----------|:-------:|:------:|:----------:|--------------|
| PCSX2 | Yes, snapshot restore; dedicated live restore is separate | On changed current snapshot | Snapshot diff health; dedicated PCSX2 lane validates native INI | Static trace: `restore_emulator`, `health`, PCSX2 domain policy |
| Dolphin | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Dolphin domain policy |
| Cemu | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Cemu domain policy |
| RetroArch | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, RetroArch domain policy |
| RPCS3 | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, RPCS3 domain policy |
| Redream | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Redream domain policy |
| DuckStation | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, DuckStation domain policy |
| PPSSPP | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, PPSSPP domain policy |
| Yuzu | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Yuzu domain policy |
| Xenia | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Xenia domain policy |
| Vita3K | Yes | On changed current snapshot | Snapshot diff health; live apply has read-back validation | Static trace: `restore_emulator`, `health`, Vita3K domain policy |

## Removed Scope

| Platform | Status | Reason |
|----------|--------|--------|
| TeknoParrot | Permanently dropped | Infrastructure cost too high for the customer payoff |
| MAME | Deferred to Chuck package | Arcade/cabinet controls belong to Chuck |

## Proven

- [x] TeknoParrot removed from cascade runner registry and default cascade paths.
- [x] Stale TeknoParrot cascade components are skipped with a clear unsupported message.
- [x] TeknoParrot removed from Console Wizard state, handlers, and tab file.
- [x] TeknoParrot removed from LaunchBox/LoRa platform synonym routing and launcher config.
- [x] Active Sam/Wiz prompt guidance no longer describes TeknoParrot as supported.
- [x] "Detect Gamepads" label is present on the Wiz dashboard.
- [x] "Repair All Configs" label is present on the Wiz dashboard.
- [x] `mapping_recovery.py` is annotated as Chuck-owned V2 work.
- [x] Stale `test_controller_ai_router.py` is retired.
- [x] Emulator proof matrix is populated from code paths.
- [x] Wiz identity at `/assistants?agent=controller-wizard` was browser-verified.
- [ ] Cabinet mic/voice transport was not manually verified in this pass.

## Permanently Dropped

TeknoParrot is removed from active customer paths:

- Cascade `DEFAULT_CONFIG_PATHS`
- Cascade `RUNNER_REGISTRY`
- Console Wizard active state and handlers
- Console Wizard dedicated tab file
- LaunchBox platform synonyms
- LoRa platform aliases
- `config/launchers.json`
- Active Sam/Wiz prompt guidance

Backend adapter/router/profile files are intentionally left on disk as unreachable dead code for a future cleanup pass.

## Deferred To Chuck Package

- Encoder-board detection and real PacToTech VID/PID lookup
- `known_encoders.json` expansion
- `mapping_recovery.py` completion
- Natural-language Chuck diagnostic mode
- Arcade panel `MappingOverlay`
- Diagnosis Mode `ExecutionCard` safety gate
- `apiHelpers.js` telemetry branding
- `ConsoleWizardPanel.jsx` structural split
- `onCapabilityAction` for `ControllerChuckPanel`

## Voice Transport Clarification

The cabinet mic test proves Wiz voice transport only. It does not prove Chuck diagnostic mode. "Tell Chuck my P2 button is broken" has no implementation path in this package.

## Verification Results

- Static active-path scan: only the intentional unsupported cascade message mentions TeknoParrot in active package paths.
- `config/launchers.json` parses as valid JSON after removing TeknoParrot.
- `python -m pytest backend/tests/test_controller_cascade.py -q`: 5 passed.
- `npm test -- frontend/src/panels/console-wizard/__tests__`: 15 suites passed, 156 tests passed.
- `npm run build:frontend`: passed. Vite reported the existing `newsClient.js` mixed dynamic/static import warning.
- Browser smoke at `http://127.0.0.1:8787/assistants?agent=controller-wizard`: page loaded as WIZ and showed "Detect Gamepads" plus "Repair All Configs"; no TeknoParrot UI was visible.
- Full `python -m pytest -q`: blocked by existing top-level `test_gamepad.py`, which exits when no joystick is attached.
- Gateway health: gateway online on port 8787; FastAPI backend connected after restart. Cabinet mic transport was not manually verified.
