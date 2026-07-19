# PHASE 1 — Quick Infrastructure Wins (Model Upgrade + Dead Code + Cleanup)

You are performing quick infrastructure cleanup on the Arcade Assistant codebase.
The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READ FIRST

Before writing any code, read these files in order:

1. `backend/services/score_announcer.py` — hardcoded gemini-2.0-flash at line 43
2. `backend/services/vision_score_service.py` — hardcoded gemini-2.0-flash-exp at line 66
3. `backend/services/remediation.py` — hardcoded gemini-2.0-flash at line 150
4. `backend/services/chuck/ai.py` — mojibake at line 59 (em-dash encoded as "a]"")
5. `backend/services/chuck/input_detector.py` — ~20 debug print() statements throughout

Then verify these dead code targets exist before deleting:

6. `backend/services/wiz/` — orphan package directory (only __init__.py + stale .pyc)
7. `frontend/src/panels/controller/README.md` — stale doc describing prior code state
8. `frontend/src/panels/controller/PERFORMANCE_AUDIT.md` — stale doc referencing
   non-existent components (PinMappingGrid, ControllerChuckPanel-Optimized.jsx)
9. `frontend/src/panels/lightguns/GunnerVoiceControls.jsx` — legacy residue,
   zero importers, already has TODO(panel-v2) marker for deletion

## SCOPE CONSTRAINT

This batch covers ONLY these 3 categories:

- **Batch A**: Model version upgrade (3 hardcoded model strings)
- **Batch B**: Dead code deletion (4 targets)
- **Batch C**: Code hygiene cleanup (1 mojibake line + ~20 debug print statements)

DO NOT refactor unrelated code. DO NOT touch detection, config generation,
security guards, or any Chuck V2 audit findings. DO NOT modify the .env file
(the env var GEMINI_MODEL is already set to gemini-2.5-flash and does not need
to change).

---

## BATCH A: Model Version Upgrade (3 Files)

Three backend services have hardcoded model strings that bypass the GEMINI_MODEL
env var. These are 2-3 generations behind. Update them to match the env var
value (gemini-2.5-flash).

### File 1: `backend/services/score_announcer.py`

**Line 43**:
```python
# BEFORE:
        self.gemini_model = "gemini-2.0-flash"

# AFTER:
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
```

Note: `os` is already imported at line 14. The endpoint URL at line 44
(`self.gemini_endpoint`) is built from `self.gemini_model`, so it will
automatically pick up the new value. No other lines need to change.

### File 2: `backend/services/vision_score_service.py`

**Line 66**:
```python
# BEFORE:
        self.gemini_model = "gemini-2.0-flash-exp"  # Fast vision model

# AFTER:
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
```

Note: `os` is already imported at line 17. The endpoint URL at line 67
is built from `self.gemini_model`. No other lines need to change.

### File 3: `backend/services/remediation.py`

**Line 150** (inside the `request_body` dict in `_call_gemini_proxy`):
```python
# BEFORE:
        "model": "gemini-2.0-flash",

# AFTER:
        "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
```

Note: `os` is already imported at line 15. This is inside a dict literal
within the `_call_gemini_proxy` function. No other lines need to change.

---

## BATCH B: Dead Code Deletion (4 Targets)

Delete these files/directories. Verify each exists before deleting. If any
target does not exist, note it and move on — do not error.

### Target 1: `backend/services/wiz/` (entire directory)

**Why**: The source file `wiz/ai.py` was deleted in a prior session. Only
`__init__.py` (contains "# wiz package") and `__pycache__/ai.cpython-310.pyc`
(orphan bytecode for the deleted source) remain. Live Wiz chat is handled by
`wiz_service.chat_with_wiz` in `wiz_service.py` (a separate, flat file).
This was finding F-20 in the V2 audit.

**Verify first**: Confirm no file under `backend/services/wiz/` has any
non-trivial content. The only files should be:
- `__init__.py` (1-2 lines, just a package comment)
- `__pycache__/ai.cpython-310.pyc`

If there is a real source file with substantive code, DO NOT delete — report
the deviation.

### Target 2: `frontend/src/panels/controller/README.md`

**Why**: This 14KB README claims "Board Detection: Complete" and lists 7
specific VIDs that do not exist anywhere in the codebase. It references
endpoints (`/api/config/preview|apply`, `/api/ai/chat`,
`/api/hardware/arcade/boards/supported`) that do not exist. It is actively
misleading. This was finding F-21 in the V2 audit.

### Target 3: `frontend/src/panels/controller/PERFORMANCE_AUDIT.md`

**Why**: References `PinMappingGrid` and `ControllerChuckPanel-Optimized.jsx`,
neither of which exist in the current codebase. Line numbers and state shapes
cited do not match current code. This was finding F-21 in the V2 audit.

### Target 4: `frontend/src/panels/lightguns/GunnerVoiceControls.jsx`

**Why**: Last file in the retired `panels/lightguns/` directory. Zero importers
(verified by grep in the Gunner V1 evidence pack). The canonical panel is
`components/gunner/GunnerPanel.jsx`. Already marked with TODO(panel-v2) for
deletion. This was documented in the Gunner V1 evidence pack.

**After deleting**: If `frontend/src/panels/lightguns/` is now empty, delete
the empty directory as well.

---

## BATCH C: Code Hygiene Cleanup (2 Items)

### Item 1: Mojibake Fix — `backend/services/chuck/ai.py`

**Line 59** (inside the `DEFAULT_PROMPTS` dict, the `controller-wizard` entry):
```python
# BEFORE:
    "controller-wizard": """You are Wiz, the Console Wizard\xe2\x80\x94an ancient guide who helps apprentices configure handheld controllers.

# AFTER:
    "controller-wizard": """You are Wiz, the Console Wizard -- an ancient guide who helps apprentices configure handheld controllers.
```

The `\xe2\x80\x94` (or visible as "a]"") is a UTF-8 em-dash that was corrupted
by a CP-1252 encoding pass. Replace the corrupted 3-character sequence with
a plain ASCII double-dash ` -- `. Do NOT change any other text in this
string or anywhere else in ai.py.

**Also check line 578**: The same file has a comment with the same mojibake:
```python
# BEFORE:
                # No delimiter a]" same prompt for both modes (safe fallback)

# AFTER:
                # No delimiter -- same prompt for both modes (safe fallback)
```

### Item 2: Debug print() to logger — `backend/services/chuck/input_detector.py`

This file has approximately 20 bare `print()` statements that should be
`logger.debug()` or `logger.info()` calls. The `logger` is already defined
at line 105: `logger = logging.getLogger(__name__)`

**Rules**:
1. Convert ALL `print()` calls to the appropriate logger level:
   - Startup/lifecycle messages (listener started/stopped/ready) -> `logger.info()`
   - Runtime capture details (button pressed, axis moved) -> `logger.debug()`
   - Error/timeout messages -> `logger.warning()`
   - Dependency-missing messages (pynput/pygame not installed) -> `logger.warning()`
2. Remove `flush=True` arguments (logging handles its own flushing)
3. Remove the `f"=" * 60` decoration lines (the logger timestamp provides
   sufficient visual separation)
4. Keep the message text intact — just change the output mechanism
5. Do NOT change any other logic in the file

**Known print() locations** (verify these against live code):
- Lines 465-469: Keyboard listener started (5 prints including decoration)
- Line 472: Keyboard listener already running
- Line 474: pynput not installed
- Line 493: Gamepad listener ready
- Line 496: Gamepad initialization timed out
- Line 499: pygame not installed
- Line 1062: Gamepad listener thread started
- Line 1072: Initialized joystick
- Line 1074: Failed to init joystick
- Line 1090: Gamepad initialization complete
- Line 1120: Gamepad button captured
- Line 1146: Gamepad trigger captured
- Line 1153: Gamepad axis captured
- Line 1179: Gamepad HAT/D-pad captured
- Line 1194: Gamepad listener thread stopped
- Line 1201: Learn mode captured gamepad

---

## CODE QUALITY STANDARDS (Mandatory)

These standards are non-negotiable:

- **No emojis.** Zero tolerance. Not in code, comments, docstrings, log
  messages, variable names, or string literals.
- **Human-readable.** All code must be readable by a human auditor who has
  never seen the AI context that produced it.
- **Preserve existing code.** Do not modify, reformat, or delete existing
  code that is unrelated to your changes. Your diff should be minimal.
- **Match the existing style.** Look at how neighboring code is written and
  follow the same patterns.

---

## VERIFICATION

After all changes:

1. `python -m py_compile backend/services/score_announcer.py`
2. `python -m py_compile backend/services/vision_score_service.py`
3. `python -m py_compile backend/services/remediation.py`
4. `python -m py_compile backend/services/chuck/ai.py`
5. `python -m py_compile backend/services/chuck/input_detector.py`
6. Verify deleted targets no longer exist:
   - `backend/services/wiz/` directory
   - `frontend/src/panels/controller/README.md`
   - `frontend/src/panels/controller/PERFORMANCE_AUDIT.md`
   - `frontend/src/panels/lightguns/GunnerVoiceControls.jsx`
7. Grep for any remaining `print(` in `backend/services/chuck/input_detector.py`
   — there should be ZERO matches
8. Grep for "gemini-2.0" across the backend — only test files should match
   (`tests/test_drive_a_ai_client.py`), not production code
9. Update `ROLLING_LOG.md` with a session entry

## AFTER COMPLETION

Report back with:
- Files changed (with line counts)
- Files deleted
- Number of print() statements converted to logger calls
- Verification results for each check
- Any spec deviations or decisions you made
