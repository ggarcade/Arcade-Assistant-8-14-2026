# Claude Code Prompt: Fix Device Detection & Auto-Configure Misclassification

## Context

You are working on the **Arcade Assistant** project at:
```
W:\Arcade Assistant Master Build\Arcade Assistant Local\
```
**Branch:** `codex/2026-04-23-baseline`
**Supabase Ref:** `zlkhsxacfyxsctqpvbsh` (DO NOT touch G&G Arcade Website resources)

The device detection pipeline has **3 connected bugs** that cause:
1. Chuck's AI says "PactoTech" when a Brook or 8BitDo is connected
2. Controller Wizard's configurator registers as Xbox 360 instead of the actual device
3. Auto-configure-all fails because config patches are generated for the wrong button layout

**Root cause:** Every XInput-mode device (8BitDo, Brook, PactoTech, real Xbox controller) presents as VID `045E` / PID `028E`. The detection code assumes **any** device with that VID/PID is a PactoTech encoder board.

### Live Evidence (tested 2026-05-25)

The user was holding an **8BitDo Ultimate Wireless Controller** (11 buttons, 4 axes, 1 hat). Two different parts of the UI report conflicting identities:

| UI Location | What It Shows | Source | Correct? |
|---|---|---|---|
| **Device pill** (AutoConfigureSection.jsx) | `🎮 Ultimate Wireless Controller · 11 btns · 4 axes · 1 hat · XInput` | `device_scanner.py` → `pygame.joystick.get_name()` | ✅ YES |
| **Configurator card** (below pill) | `Xbox 360 Controller · Microsoft · 11 buttons · Profile` | Chuck's `controls.json` → `encoder_detector.py` PnP topology | ❌ WRONG |
| **Chuck AI chat** | "You have a PactoTech connected" | `encoder_detector.py` → `_build_topology_boards_from_nodes()` | ❌ WRONG |
| **Auto-configure result** | Failed — wrong button mapping | `input_profile_generator.py` → static `ARCADE_STICK_CANONICAL` | ❌ WRONG |

**The pill is correct because it reads `pygame.joystick.get_name()` directly.** Everything else is wrong because it flows through `encoder_detector.py` which blindly labels VID `045E` as PactoTech.

The fix must make the Configurator card, Chuck AI, and auto-configure all use the actual device name (`"Ultimate Wireless Controller"` / `"8BitDo"`) instead of the fabricated PactoTech/Xbox 360 identity.

---

## Bug 1: `encoder_detector.py` defaults to PactoTech for ALL XInput devices

**File:** `backend/services/encoder_detector.py`

**Lines 135-146** — `_build_topology_boards_from_nodes()`:
```python
if interface_count == 2:
    board_name = "PactoTech 2000T"
    board_type = "Pacto_2000T"
    players = 2
elif interface_count >= 4:
    board_name = "PactoTech 4000T"
    board_type = "Pacto_4000T"
    players = 4
else:
    board_name = "Standalone XInput Controller"
    board_type = "Standalone_XInput"
    players = max(interface_count, 1)
```

**Problem:** This assigns "PactoTech" identity based solely on interface count. An 8BitDo in XInput mode with 2 interfaces gets labeled "PactoTech 2000T". A Brook UFB with 4 interfaces gets labeled "PactoTech 4000T".

**Line 197** — hardcoded vendor:
```python
"vendor": "PactoTech",
"manufacturer": "PactoTech",
```

**Fix required:**
1. Before assigning PactoTech identity, check the `descriptor_name` (line 149-151) for actual PactoTech keywords ("pacto", "pactec", "pactotech")
2. Only assign PactoTech board_name/board_type when the descriptor matches
3. For non-PactoTech devices, use: `board_name = descriptor_name or "XInput Controller"`, `board_type = "Generic_XInput"`, `vendor = descriptor_manufacturer or "Unknown"`
4. The `board_candidates = match_encoder_board_candidates(...)` call at line 175 should still run — if the registry recognizes the device, use that identity. The fallback should NOT be PactoTech.

---

## Bug 2: `device_scanner.py` labels everything with Xbox VID/PID as arcade encoder

**File:** `backend/services/device_scanner.py`

**Lines 138-144** — `_xinput_enumeration()`:
```python
is_pactotech = "pactotech" in name.lower() or "pactec" in name.lower()
is_xbox = "xbox" in name.lower() or "controller" in name.lower()

vid = "0x045e" if is_xbox or is_pactotech else None
pid = "0x028e" if is_xbox or is_pactotech else None
```

**Problem:** The word "controller" matches ANY device name containing "controller" (e.g., "8BitDo SN30 Pro Controller"), forcing the Xbox VID/PID onto non-Xbox devices. 

**Lines 198-201** — Windows hints section:
```python
if vid == "0x045e" and pid in {"0x028e", "0x02ea"}:
    device["xinput"] = True
    device["suggested_role"] = "arcade_encoder"
```

**Problem:** Every device with Xbox VID/PID gets `suggested_role = "arcade_encoder"`, including real gamepads.

**Fix required:**
1. In `_xinput_enumeration()`: Do NOT fabricate VID/PID from the name. Set `vid = None` and `pid = None` — pygame doesn't provide real VID/PID. Instead, preserve the `product` name from `js.get_name()` as the primary identifier.
2. Add device-name-based classification:
   - If name contains "8bitdo" → `suggested_role = "gamepad"`, `manufacturer = "8BitDo"`
   - If name contains "brook" → `suggested_role = "arcade_encoder"`, `manufacturer = "Brook"`  
   - If name contains "pacto" → `suggested_role = "arcade_encoder"`, `manufacturer = "PactoTech"`
   - If name contains "xbox" or is generic "Controller" → `suggested_role = "gamepad"` (default safe)
3. In the Windows hints section (line 198-201): Only assign `suggested_role = "arcade_encoder"` if the device also has XInput flag AND the name suggests an encoder board. Default for Xbox VID/PID should be `"gamepad"`.

---

## Bug 3: `input_profile_generator.py` uses static button indices

**File:** `backend/services/input_profile_generator.py`

**Lines 33-51** — `ARCADE_STICK_CANONICAL`:
```python
ARCADE_STICK_CANONICAL = {
    "south": "0",       # A
    "east": "1",        # B
    "west": "2",        # X
    "north": "3",       # Y
    ...
    "dpad_up": "h0up",
    "dpad_down": "h0down",
    ...
}
```

**Problem:** This assumes standard XInput button order. 8BitDo controllers in different modes (XInput vs DirectInput vs Switch mode) may use different button indices. The D-pad encoding also varies — some use hat switch (`h0up`), others use axes or buttons.

**Fix required:**
1. Add an `8BITDO_CANONICAL` map with 8BitDo-specific button indices
2. Add a `BROOK_UFB_CANONICAL` map (Brook UFB VID `0c12`, PID `0ef8` — already in KNOWN_BOARDS)
3. Update `classify_device()` (line ~240) to check `device_info.get("product")` name:
   - "8bitdo" → use `8BITDO_CANONICAL`
   - "brook" → use `BROOK_UFB_CANONICAL`  
   - Default → use `ARCADE_STICK_CANONICAL` (XInput standard)
4. Update `generate_all_emulator_patches()` to pass the correct canonical map based on classification

---

## Bug 4: Auto-configure-all endpoint doesn't pass device info to generator

**File:** `backend/routers/console_wizard.py`

**Around line 2835-2845** (the `auto_configure_all` endpoint):
```python
patches = generate_all_emulator_patches(target_device)
```

The `target_device` dict from `scan_devices()` has the pygame-detected button count, but `generate_all_emulator_patches()` ignores it and always uses `ARCADE_STICK_CANONICAL`. 

**Fix required:**
1. `generate_all_emulator_patches()` should examine `target_device["product"]` to select the right canonical map
2. If no product name match, fall back to button-count heuristics (already partially in `classify_device()`)

---

## Files to Modify (4 files)

1. `backend/services/encoder_detector.py` — Stop defaulting to PactoTech
2. `backend/services/device_scanner.py` — Name-based classification, stop fabricating VID/PID
3. `backend/services/input_profile_generator.py` — Multi-device canonical maps
4. `backend/routers/console_wizard.py` — Pass device product name through to generator

## Files to READ for context (do NOT modify)

- `backend/services/encoder_board_registry.py` — KNOWN_BOARDS dict with VID/PIDs
- `backend/services/pacto_identity.py` — PactoTech firmware string parser
- `backend/services/usb_detector.py` — USB/libusb detection (upstream of scanner)
- `backend/services/wizard_config_writer.py` — Config write logic (downstream of generator)

## Known Device VID/PIDs for Reference

| Device | VID | PID | Interface |
|---|---|---|---|
| Xbox 360 Controller | 045E | 028E | XInput |
| Xbox One Controller | 045E | 02EA | XInput |
| Brook UFB | 0C12 | 0EF8 | HID/XInput |
| 8BitDo SN30 Pro (XInput) | 045E | 028E | XInput (spoofed) |
| 8BitDo SN30 Pro (native) | 2DC8 | 2100 | HID |
| PactoTech 2000T (XInput) | 045E | 028E | XInput (spoofed) |
| PactoTech Encoda | TBD | TBD | XInput (spoofed) |
| LED-Wiz (NOT an encoder) | FAFA | various | HID |
| Ultimarc I-PAC | D209 | various | HID |

## Testing

After fixing, verify:
1. `python -c "import ast; ast.parse(open('backend/services/encoder_detector.py').read()); print('OK')"` 
2. `python -c "import ast; ast.parse(open('backend/services/device_scanner.py').read()); print('OK')"`
3. `python -c "import ast; ast.parse(open('backend/services/input_profile_generator.py').read()); print('OK')"`
4. `cd frontend && npx vite build` — must be clean
5. Run existing tests: `python -m pytest backend/tests/ -x -q`

## Constraints

- **NO EMOJIS IN CODE.** All Python, JSX, and CSS must be plain ASCII. Emojis in source code interfere with other agents working in the codebase and hurt performance. Use plain text labels instead (e.g., `"[OK]"` not `"✅"`, `"[FAIL]"` not `"❌"`, `"[SCAN]"` not `"🔍"`). This applies to strings, comments, log messages, and UI text rendered in JSX.
- **Human-readable, human-auditable code.** Variable names, function names, comments, and log messages must be clear enough for a human to read and understand without context. Write code that another developer (or another AI agent) can pick up cold.
- Do NOT touch `wizard_config_writer.py` — it's correct, the problem is upstream
- Do NOT disable or bypass the `encoder_board_registry` matching — it's correct when fed good data
- Do NOT change the Auto-Configure UI component (`AutoConfigureSection.jsx`) — the buttons/endpoints are fine
- Keep ALL existing comments and docstrings intact
- Commit each file separately with clear commit messages
- Push to branch `codex/2026-04-23-baseline`
