# CONTROLLER CHUCK V2 — P0 Fixes (Batch 1: Security + Detection)

You are implementing the first batch of P0 production-readiness fixes for the
Controller Chuck panel of the Arcade Assistant. The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READ FIRST

Before writing any code, read these files in order:

1. `docs/audits/panels/controller-chuck-v2-audit.md` — the 551-line production
   audit that generated these findings. Every file:line reference was verified
   against the live W: drive code. This is your source of truth.

2. `backend/routers/chuck_hardware.py` — contains F-04 (the security fix)

3. `backend/services/usb_detector.py` — contains KNOWN_BOARDS (the hardcoded
   detection catalog) and the detection engine

4. `backend/data/known_encoders.json` — the dead encoder database that needs
   to become the live catalog

5. `backend/services/chuck/detection.py` — the detection orchestrator that
   raises BoardNotFoundError for unknown boards

6. `config/mappings/controls.json` — the configured board (d209:1601) that the
   detector cannot currently match

7. `backend/services/chuck/pactotech.py` — placeholder VIDs (1234:5678)

## SCOPE CONSTRAINT

This batch covers ONLY these 4 findings from the audit:

- **F-04** (P0 Security): Lock down the `apply_config` arbitrary file write
- **F-02** (P0 Detection): Make `known_encoders.json` the live catalog
- **F-01** (P0 Detection): Add fallback for unrecognized boards
- **F-05** (P1 Detection): Reconcile board identity so this drive detects
  its own configured board

DO NOT fix any other findings. DO NOT refactor unrelated code. DO NOT touch
the multi-emulator generation pipeline (F-03), the MAME path divergence (F-07),
or any P1/P2 items not listed above.

---

## FIX 1: F-04 — Lock Down apply_config (SECURITY — DO THIS FIRST)

**Location**: `backend/routers/chuck_hardware.py:1644-1682`

**Problem**: The `apply_config` endpoint takes `target_path` and `content`
from the request body and writes them verbatim to disk with ZERO guards.
No require_scope, no reject_voice_write, no sanctioned-path validation.
The docstring calls it a "Safety Pipeline" — it is an overwrite-anywhere
primitive that can clobber any file the backend process can write.

**Fix requirements (all mandatory)**:

1. Add `require_scope(request, "config")` as the first guard
2. Add `reject_voice_write(request, "chuck.apply_config")` after scope check
3. Add `_ensure_writes_allowed(request)` after voice check
4. Add sanctioned-path validation: the target_path MUST resolve under the
   drive root (`request.app.state.drive_root`). Reject any path that resolves
   outside the drive root after normalization (prevent `../../` traversal).
   Use `Path.resolve()` and check `.is_relative_to()` or equivalent.
5. Add file extension allowlist: only allow writing to known config file
   extensions (.cfg, .ini, .json, .xml, .yaml, .yml, .toml, .txt).
   Reject .py, .exe, .bat, .ps1, .sh, .dll, etc.
6. Update the docstring to accurately describe the guards.
7. Add a `dry_run` parameter (default True) so callers must explicitly
   opt into real writes.

**Import**: You will need `reject_voice_write` from `controller_shared` and
`require_scope` from wherever the existing endpoints import it. Check the
existing imports at the top of chuck_hardware.py for the pattern.

**Test**: After the fix, verify that:
- A request without `x-scope: config` header returns 403
- A request with `x-turn-mode: voice` returns 403
- A request with `target_path: ../../backend/main.py` returns 403
- A request with `target_path: something.exe` returns 403
- A request with a valid path and `dry_run: true` returns success without writing

---

## FIX 2: F-02 — Make known_encoders.json the Live Catalog

**Location**: `backend/services/usb_detector.py` (KNOWN_BOARDS dict at lines
50-160) and `backend/data/known_encoders.json`

**Problem**: `known_encoders.json` is never loaded by any detection code.
The real catalog is the hardcoded `KNOWN_BOARDS` dict in usb_detector.py.
This means adding a new encoder board requires editing Python source code
instead of updating a JSON file.

**Fix requirements**:

1. Convert the hardcoded `KNOWN_BOARDS` dict into JSON entries in
   `known_encoders.json`. Each entry must have at minimum:
   - `vid` (string, e.g. "0x0C12")
   - `pid` (string, e.g. "0x0EF8")
   - `vendor` (string)
   - `product_name` (string)
   - `board_type` (string matching the existing type enum/constants)
   - `category` (string: "arcade_encoder", "gamepad", "led_controller", etc.)
   - `confidence` (float 0-1)
   - `notes` (string, optional)

2. Remove the first-element `_todo` stub object (F-24) from the JSON file.

3. Add a loader function in `usb_detector.py` that reads `known_encoders.json`
   at module load time and populates a `KNOWN_BOARDS` dict from it. The loader
   must:
   - Use `pathlib.Path(__file__).parent.parent / "data" / "known_encoders.json"`
     for the path (relative to usb_detector.py's location)
   - Handle missing file gracefully (log warning, fall back to empty dict)
   - Parse VID/PID strings to integers for matching
   - Be called once at import time, not on every detection call

4. Remove the hardcoded `KNOWN_BOARDS` dict entirely and replace with the
   loaded version. All existing callers of `KNOWN_BOARDS`, `get_board_by_vid_pid`,
   etc. must continue to work unchanged.

5. Preserve EVERY existing board entry from the hardcoded dict. Do not lose
   any boards during the migration. The JSON file should have the same set of
   boards as the current Python dict, minus the placeholder 1234:5678 entries.

**DO NOT** change the detection logic itself. Only change WHERE the board
data comes from (JSON file instead of Python dict).

---

## FIX 3: F-01 — Add Generic Fallback for Unknown Boards

**Location**: `backend/services/chuck/detection.py:320-331` (BoardNotFoundError)

**Problem**: If a connected USB device's VID/PID is not in the catalog and its
name doesn't match any known substring, detection raises `BoardNotFoundError`.
A genuinely different encoder board is invisible to Chuck.

**Fix requirements**:

1. When no catalog match is found, instead of raising `BoardNotFoundError`,
   create a generic `BoardInfo` (or equivalent) with:
   - `board_type`: "unknown_hid_encoder"
   - `vendor`: from USB device descriptor (if available) or "Unknown"
   - `product_name`: from USB device descriptor (if available) or "Unrecognized Encoder"
   - `vid`/`pid`: the actual device values
   - `confidence`: 0.3 (low, because we're guessing)
   - `detected_by`: "fallback"
   - A flag or field indicating this is an unverified/generic detection

2. Only apply this fallback for devices that enumerate as HID (Human Interface
   Device) class. Do not promote random USB devices (printers, storage, audio)
   to encoder status.

3. Log a clear INFO-level message when the fallback fires:
   `"Unknown HID device detected: VID={vid} PID={pid} Name={name}. Using generic encoder profile."`

4. The generic board must still be usable by the rest of the pipeline — it
   should be returned in device scans, shown in the UI, and available for
   mapping. The user can then manually confirm or override the board type.

5. Do NOT suppress the detection of known boards. The fallback only fires
   when no catalog match exists.

---

## FIX 4: F-05 — Reconcile Board Identity

**Location**: `config/mappings/controls.json`, `backend/data/known_encoders.json`

**Problem**: This drive's `controls.json` records board VID `0xD209` / PID
`0x1601` with name "PacDrive 2000T". But the detection catalog has `d209:1500`
("Ultimarc PacDrive"), not `d209:1601`. The cabinet cannot detect its own
configured board.

**Fix requirements**:

1. Add an entry to `known_encoders.json` for `d209:1601` "PacDrive 2000T"
   (or whatever the correct product name is for that PID). Set it as category
   "arcade_encoder" with appropriate fields.

2. Verify that the VID/PID in `controls.json` matches the new entry. If the
   controls.json board block references additional fields, ensure they align.

3. If the real device name differs from "PacDrive 2000T", use the correct name
   but add a `notes` field explaining the correction.

4. After this fix, Chuck should be able to detect the board that is ALREADY
   configured on this drive. This is the minimum bar for "the cabinet knows
   its own hardware."

---

## CODE QUALITY STANDARDS (Mandatory)

These standards are non-negotiable:

- **No emojis.** Zero tolerance. Not in code, comments, docstrings, log
  messages, variable names, or string literals.
- **Human-readable.** All code must be readable by a human auditor who has
  never seen the AI context that produced it.
- **Human-auditable.** Every change must be traceable. No magic numbers
  without comments. No unexplained logic.
- **Best practices.** Proper error handling with specific exception types.
  Consistent formatting matching the existing codebase. Meaningful docstrings.
  DRY principles. Type hints on function signatures. Import ordering.
- **Preserve existing code.** Do not modify, reformat, or delete existing
  code that is unrelated to your changes. Your diff should be minimal.
- **Match the existing style.** Look at how neighboring code is written and
  follow the same patterns.

---

## VERIFICATION

After all 4 fixes:

1. `python -m py_compile` on all changed Python files
2. Run existing tests: `python -m pytest backend/tests/test_chuck_detection.py -v`
3. Run existing tests: `python -m pytest backend/tests/test_board_sanity.py -v`
4. Verify `known_encoders.json` is valid JSON and contains all boards from
   the old hardcoded dict
5. Verify the apply_config endpoint rejects path traversal attempts
6. Update `ROLLING_LOG.md` with a session entry

## AFTER COMPLETION

Report back with:
- Files changed (with line counts)
- Number of boards migrated to known_encoders.json
- Verification results for each test
- Any spec deviations or decisions you made
