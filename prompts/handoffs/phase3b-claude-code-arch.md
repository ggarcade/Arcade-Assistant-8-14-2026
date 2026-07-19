# PHASE 3B -- Architectural Fixes (Claude Code)

You are performing multi-file architectural fixes for the Arcade Assistant
Controller Chuck panel. These are NOT simple find-and-replace fixes -- they
require understanding dependency chains and reasoning about how components
interact.

The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## CONTEXT

Three phases of surgical cleanup have already been completed (Phases 1-3A).
All P0 findings except F-03 are resolved. This batch covers the remaining
architectural P1 findings from the V2 production audit.

The audit document is at:

    docs/audits/panels/controller-chuck-v2-audit.md

## SCOPE

This batch covers these 5 findings:

1. **F-10** (P1): Voice guard cannot fire on most Chuck writes (frontend)
2. **F-12** (P1): Sacred Button Law only partially enforced (backend)
3. **F-11** (P1): ipac_service.py is orphaned (backend)
4. **F-14** (P1): I-PAC capability profiles unreachable (backend)
5. **F-03** (P0): Multi-emulator config generation dead code (backend)

DO NOT touch unrelated files. DO NOT refactor code outside the scope of
these 5 findings.

---

## FIX 1: F-10 -- Voice Guard Cannot Fire on Most Chuck Writes

### Problem

The frontend `ControllerChuckPanel.jsx` defines a header factory at line 133:

```javascript
const chuckHeaders = (scope = 'state', json = false, turnMode = 'chat') => buildStandardHeaders({...
```

The default `turnMode = 'chat'` means every call to `chuckHeaders('config')`
without an explicit turnMode will send `x-turn-mode: chat`, even during a
voice turn. This defeats the backend `reject_voice_write` guard.

The ONLY caller that currently threads the real turn mode is
`handleCascadeApply` (via `apiHelpers.js:requestCascade`). All other
write calls use the default 'chat'.

### Affected Write Calls (verify these line numbers against live code)

1. `handleApplyConfigPatch` (~line 811): `chuckHeaders('config')` -- no turnMode
2. `handleRestoreConfig` (~line 839): `chuckHeaders('config')` -- no turnMode
3. `handleSaveMapping` (find the `mapping/apply` fetch) -- no turnMode
4. `handleFactoryReset` (find the `mapping/reset` fetch) -- no turnMode
5. `EngineeringBaySidebar` write path -- omits turnMode entirely

### Fix Strategy

The panel needs access to the current turn mode. The `EngineeringBaySidebar`
component already manages the `mode` state ('chat' | 'voice'). The fix is to:

1. **Lift the turn mode** so `ControllerChuckPanel` has access to the current
   mode from the sidebar.
2. **Thread it into every write call** via `chuckHeaders(scope, json, turnMode)`.

Approach:

a. In `ControllerChuckPanel.jsx`, add a `turnMode` state:
   ```javascript
   const [turnMode, setTurnMode] = useState('chat');
   ```

b. Pass `onModeChange={setTurnMode}` as a prop to `EngineeringBaySidebar`
   so the sidebar notifies the panel when mode changes.

c. Update `chuckHeaders` to be a function that reads the current mode:
   ```javascript
   const getChuckHeaders = useCallback(
     (scope = 'state', json = false) => buildStandardHeaders({
       panel: 'controller-chuck',
       scope,
       turnMode,
       extraHeaders: json ? { 'Content-Type': 'application/json' } : {},
     }),
     [turnMode]
   );
   ```

d. Update all write calls to use `getChuckHeaders('config', true)` instead
   of `chuckHeaders('config')`.

**IMPORTANT**: Check whether `EngineeringBaySidebar` already accepts an
`onModeChange` prop. If not, you will need to add it. Look at the sidebar's
source to understand its mode state management before making changes.

**IMPORTANT**: The `requestCascade` function in `apiHelpers.js` already
accepts `turnMode` as a parameter. The `handleCascadeApply` callback
already passes `mode` to it (line 1319). This is correct and should not
change. Just make sure the `mode` variable it reads is the same `turnMode`
state you're lifting.

---

## FIX 2: F-12 -- Sacred Button Law Only Partially Enforced

### Problem

`validate_sacred_law` in `controller_bridge.py:132-175` enforces the Sacred
Button numbering doctrine (P1/P2: buttons 1-8, P3/P4: buttons 1-4). But
it's only called inside `detect_conflicts` (line 225), which runs ONLY on
the single-control `/profiles/mapping-override` bridge path.

The **bulk write paths** bypass it entirely:
- `POST /mapping/apply` (controller.py ~line 775)
- `POST /mapping/reset` (controller.py ~line 975)
- `POST /admin/golden-reset` (controller.py ~line 1047)

These routes validate via `validate_mapping_structure` (controller.py ~line
248-318), which checks pin conflicts and required keys but NEVER calls
`validate_sacred_law`.

### Fix Strategy

Add Sacred Law validation to `validate_mapping_structure` so every write
path enforces it.

1. Find `validate_mapping_structure` in `controller.py` (around line 248).
2. Read its current logic -- it validates the mapping dict structure.
3. Import or access `validate_sacred_law` from `controller_bridge.py`.
   Since `ControllerBridge` is a class, the cleanest approach is to make
   `validate_sacred_law` a module-level function (or a `@staticmethod`).
   It already has no `self` dependencies except the constants.
4. Call it for each button mapping inside `validate_mapping_structure`.
5. Return any violations as validation errors (warnings, not hard blocks --
   match the existing warning pattern in the function).

**IMPORTANT**: The `force=true` flag on the bridge path should NOT bypass
the Sacred Law on bulk writes. The `force` parameter is specific to the
bridge's single-control override path. Bulk writes should always warn.

**IMPORTANT**: `validate_sacred_law` is currently an instance method on
`ControllerBridge`. To use it from `validate_mapping_structure`, either:
- Make it a standalone function (preferred -- it has no instance state)
- Or instantiate a temporary bridge just for validation

---

## FIX 3: F-11 -- ipac_service.py Is Orphaned

### Problem

`IPACManagerService` in `backend/services/chuck/ipac_service.py` is a fully
implemented service that shells out to WinIPAC.exe to switch I-PAC encoder
boards between modes. It has a singleton factory `get_ipac_service()`.
But NO router imports or calls it -- it's dead wiring.

### Fix Strategy

Expose a guarded endpoint in `backend/routers/chuck_hardware.py` (which
already imports `PactoTechBoard` from the chuck package and handles
hardware operations).

1. Add an endpoint: `POST /api/local/hardware/ipac/mode-switch`
2. Request body: `{ "target_mode": "xinput|keyboard|...", "config_file_path": "..." }`
3. Guards: `require_scope(request, "config")`, `reject_voice_write(request, ...)`
4. Call `get_ipac_service().apply_hardware_mode(request_body)`
5. Return the `IPACSwitchResponse` from the service.

**IMPORTANT**: Check the schema imports. `IPACMode`, `IPACSwitchRequest`,
and `IPACSwitchResponse` are defined in `backend/schemas/encoder_schemas.py`.
Verify they exist before importing.

**IMPORTANT**: The WinIPAC path is hardcoded to
`C:\Program Files\WinIPACV2\WinIPAC.exe`. This is fine for the current
cabinet but should be logged clearly. Add a startup log that warns if the
WinIPAC exe is not found (don't crash -- just warn).

---

## FIX 4: F-14 -- I-PAC Capability Profiles Unreachable

### Problem

`backend/services/chuck/mapping.py` defines board-specific capability
profiles (ipac2, ipac4, zerog) with real pin counts. The factory function
`from_board_type` selects the right profile. But it's only called from tests.

In production, `MappingService` is always constructed with the generic
`BoardCapabilities()` default (max_pins=0, max_players=4). When detection
finds an I-PAC board, the profile is never loaded, so the system doesn't
know the board's actual pin count or button capacity.

### Fix Strategy

Wire the detection result into profile selection:

1. Find where `MappingService` is instantiated in production code
   (likely in `chuck_hardware.py` or `controller.py`).
2. After board detection succeeds, call `from_board_type(board.board_type)`
   to get the matching `BoardCapabilities`.
3. Pass those capabilities to `MappingService`.

**IMPORTANT**: Read `mapping.py` first to understand the existing
`from_board_type` function and what profiles it defines. Then trace where
`MappingService` is actually constructed in non-test code.

---

## FIX 5: F-03 -- Multi-Emulator Config Generation (Dead Code)

### Problem

`emulator_registry.py` defines `key_mapping_rules` for 20+ emulators (MAME,
RetroArch, Dolphin, PCSX2, RPCS3, Cemu, PPSSPP, DuckStation, Xenia,
TeknoParrot, Model2, Supermodel, Demul, Flycast, Redream, Vita3K, etc.).
Each pattern has rules for translating control keys to emulator-specific
config format.

But these rules are NEVER consumed by the config generation pipeline. The
ONLY caller is `launchbox.py:1858`:
```python
mame_pattern = default_registry.get_pattern("mame")
key_rules = mame_pattern.key_mapping_rules if mame_pattern else {}
```
And even that line fetches the rules but doesn't pass them to
`generate_mame_config`.

The fix scope here is limited: DO NOT build a full multi-emulator config
writer. Instead, ensure the rules are at least REACHABLE from the generation
pipeline so a future writer can consume them.

### Fix Strategy

1. Read `emulator_registry.py` to understand the `EmulatorPattern` dataclass
   and `key_mapping_rules` field.
2. Add a utility function to `emulator_registry.py`:
   ```python
   def get_key_mapping_rules(emulator_name: str) -> Dict[str, str]:
       """Return the key_mapping_rules for a named emulator, or empty dict."""
       pattern = default_registry.get_pattern(emulator_name)
       return pattern.key_mapping_rules if pattern else {}
   ```
3. In `launchbox.py:1858-1863`, update the MAME generation call to pass
   `key_rules` to the generator (even if the generator doesn't use them
   yet -- this wires the plumbing):
   ```python
   key_rules = get_key_mapping_rules("mame")
   xml_content = generate_mame_config(controls_data)
   # key_rules is now available for future multi-emulator writers
   ```

**IMPORTANT**: This is a plumbing fix, not a full feature build. DO NOT
write config generators for all 20 emulators. Just make the rules accessible
and document the pattern for future use.

---

## CODE QUALITY STANDARDS (Mandatory)

- **No emojis.** Zero tolerance in code, comments, logs, or strings.
- **Human-readable.** Code must be readable without AI context.
- **Preserve existing code.** Do not modify unrelated code. Minimal diffs.
- **Match existing style.** Follow patterns in neighboring code.
- **Comment non-obvious decisions.** If your change has a "why", explain it.

---

## VERIFICATION

After all changes:

### Backend
1. `python -m py_compile backend/services/controller_bridge.py`
2. `python -m py_compile backend/routers/controller.py`
3. `python -m py_compile backend/routers/chuck_hardware.py`
4. `python -m py_compile backend/services/chuck/ipac_service.py`
5. `python -m py_compile backend/services/emulator_registry.py`
6. `python -m py_compile backend/routers/launchbox.py`

### Frontend
7. Verify no syntax errors in `ControllerChuckPanel.jsx` (check with
   a quick `node -e "require('...')"` or equivalent)

### Grep Checks
8. `rg -n "turnMode = 'chat'" frontend/src/panels/controller/` -- should
   only appear in the `chuckHeaders` DEFAULT or `apiHelpers.js` default,
   NOT in individual write calls
9. `rg -n "validate_sacred_law" backend/` -- should appear in both
   `controller_bridge.py` AND `controller.py`
10. `rg -n "get_ipac_service\|IPACManagerService" backend/routers/` -- should
    have at least 1 match in `chuck_hardware.py`
11. `rg -n "get_key_mapping_rules" backend/` -- should have matches in
    both `emulator_registry.py` and `launchbox.py`

### Update
12. Update `ROLLING_LOG.md` with a session entry

## AFTER COMPLETION

Report back with:
- Files changed (with line counts)
- Verification results for each check
- Any spec deviations or decisions you made
- Open questions or follow-up items discovered during implementation
