# PHASE 3A -- P1 Quick Fixes (Codex Batch)

You are performing a batch of P1 production-readiness fixes for the Arcade
Assistant Controller Chuck panel. The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READ FIRST

Before writing any code, read these files in order:

1. `backend/services/chuck/pactotech.py` -- F-06 placeholder VID/PID (lines 27-32)
2. `backend/routers/emulator_mame.py` -- F-08 missing voice guard (line 40-46)
3. `backend/routers/launchbox.py` -- F-09 broken import (line 1853)
4. `backend/services/chuck/ai.py` -- F-16 hardcoded gateway URL (line 164)

## SCOPE CONSTRAINT

This batch covers ONLY these 4 findings:

- **F-06** (P1): Pacto VID/PID placeholders (1234:5678)
- **F-08** (P1): emulator_mame.py missing voice guard
- **F-09** (P1): launchbox.py importing non-existent function name
- **F-16** (P1): Hardcoded gateway URL in chuck/ai.py

DO NOT touch detection, AI chat logic, multi-emulator generation, MAME config
XML generation, or any other findings. Your diff should be minimal.

---

## FIX 1: F-06 -- Pacto VID/PID Placeholders

**Location**: `backend/services/chuck/pactotech.py:24-33`

**Problem**: The `PactoTechBoard` class has placeholder VID/PID values
`0x1234` / `0x5678` that match no real hardware. The TODO comment at line 27
explicitly says to replace them. This drive's actual board is VID `0xD209` /
PID `0x1601` (a PacDrive 2000T / Ultimarc AimTrak), which is already in
`known_encoders.json`.

However, PactoTechBoard is NOT meant to represent THIS specific board --
it's a helper for the "Pacto Tech" brand of encoders. The `matches()` method
already has a name-based fallback (`"pacto" in name.lower()`), so the VID/PID
only matters if the name doesn't match.

**Fix**: Since there is no known real PactoTech VID/PID available (hardware
enumeration hasn't been done), the safest fix is to make the placeholder
obviously invalid so it never accidentally matches real hardware, and update
the comment to explain why:

```python
# BEFORE (lines 24-33):
class PactoTechBoard:
    """Utility wrapper for Pacto Tech encoder boards."""

    # TODO(chuck-v2): Replace 0x1234/0x5678 with real PacToTech
    # vendor/product IDs. Real values require hardware-level USB enumeration
    # against physical PacToTech boards.
    # See: docs/audits/panels/controller-wizard.md section 4.
    VID = "0x1234"
    PID = "0x5678"
    BOARD_TYPE = "pactotech"

# AFTER:
class PactoTechBoard:
    """Utility wrapper for Pacto Tech encoder boards."""

    # Placeholder VID/PID -- set to 0x0000/0x0000 (USB-IF reserved, never
    # matches real hardware). Replace with actual PactoTech VID/PID once
    # hardware-level USB enumeration has been performed against a physical
    # PactoTech board. Until then, detection relies on the name-based
    # fallback in matches() ("pacto" substring match).
    VID = "0x0000"
    PID = "0x0000"
    BOARD_TYPE = "pactotech"
```

The key change: `0x1234:0x5678` could theoretically match a real USB device
(VID 0x1234 is actually assigned to "Brain Boxes Ltd" per USB-IF). VID/PID
`0x0000:0x0000` is reserved by USB-IF and guaranteed to never appear on a
real device.

---

## FIX 2: F-08 -- emulator_mame.py Missing Voice Guard + Write Guard

**Location**: `backend/routers/emulator_mame.py:40-46`

**Problem**: The `apply_mame_config` endpoint at line 40 calls `require_scope`
but has NO `reject_voice_write` call and NO `_ensure_writes_allowed` check.
This means Vicky's voice turns can mutate MAME config files, violating the
V1 Safety Constitution. Every other write endpoint in the codebase has the
full triple guard pattern.

**Fix**: Add the voice guard import and both guard calls. The existing import
line at line 11 already imports from `policies`. Add the voice guard import
separately.

```python
# BEFORE (lines 9-11):
from ..services.backup import create_backup
from ..services.diffs import compute_diff, has_changes
from ..services.policies import require_scope, is_allowed_file, filter_allowed_keys, validate_file_extension

# AFTER (lines 9-12):
from ..services.backup import create_backup
from ..services.controller_shared import reject_voice_write
from ..services.diffs import compute_diff, has_changes
from ..services.policies import require_scope, is_allowed_file, filter_allowed_keys, validate_file_extension
```

Then add both guards after `require_scope`:

```python
# BEFORE (lines 44-46):
    try:
        # Validate scope header
        require_scope(request, "config")

# AFTER:
    try:
        # Validate scope and voice/write guards
        require_scope(request, "config")
        reject_voice_write(request, "mame config apply")
```

Note: `_ensure_writes_allowed` is defined in `controller.py`, not in
`emulator_mame.py`. Since `emulator_mame.py` is a separate router, it does
not have access to `_ensure_writes_allowed`. Adding just `reject_voice_write`
is sufficient here -- it is the critical safety guard. The `_ensure_writes_allowed`
guard is a controller-specific kill switch that doesn't apply to the MAME
router's independent write path.

---

## FIX 3: F-09 -- launchbox.py Importing Non-Existent Function

**Location**: `backend/routers/launchbox.py:1853`

**Problem**: Line 1853 imports `generate_mame_config_xml` from
`mame_config_generator`, but that function does not exist. The actual
function is named `generate_mame_config`. This import will raise an
`ImportError` at runtime when a MAME-platform game is launched.

Line 1863 then calls `generate_mame_config_xml(mappings)`, which also needs
to be updated.

**Fix**:

```python
# BEFORE (line 1853):
                from ..services.mame_config_generator import generate_mame_config_xml

# AFTER:
                from ..services.mame_config_generator import generate_mame_config
```

```python
# BEFORE (line 1863):
                xml_content = generate_mame_config_xml(mappings)

# AFTER:
                xml_content = generate_mame_config(mappings)
```

**IMPORTANT**: `generate_mame_config` takes a full mapping dict (with
`mappings` key), not just the `mappings` sub-dict. Check what `mappings`
contains at line 1848:

```python
        mappings = controls_data.get("mappings", {})
```

This extracts just the mappings sub-dict. But `generate_mame_config` at
line 322 of `mame_config_generator.py` expects:

```python
def generate_mame_config(mapping_dict: Dict[str, Any]) -> str:
    if "mappings" not in mapping_dict:
        raise MAMEConfigError("Missing 'mappings' key in mapping dictionary")
    mappings = mapping_dict["mappings"]
```

So the caller needs to pass the FULL `controls_data`, not the extracted
`mappings`. Fix line 1863 accordingly:

```python
# CORRECT FIX (line 1863):
                xml_content = generate_mame_config(controls_data)
```

This passes the full controls dict which has the `mappings` key that
`generate_mame_config` expects.

---

## FIX 4: F-16 -- Hardcoded Gateway URL in chuck/ai.py

**Location**: `backend/services/chuck/ai.py:164`

**Problem**: The `_create_gateway_claude_client` function has a hardcoded
`GATEWAY_URL = "http://127.0.0.1:8787/api/ai/chat"`. If the gateway runs
on a different port or host (e.g., during testing, in containers, or on a
network peer), this silently fails.

Other files in the codebase already use `os.getenv("GATEWAY_URL", "http://127.0.0.1:8787")`
(see `score_announcer.py:22`, `remediation.py:22`). This is the established
pattern.

**Fix**:

```python
# BEFORE (line 164):
    GATEWAY_URL = "http://127.0.0.1:8787/api/ai/chat"

# AFTER:
    GATEWAY_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1:8787") + "/api/ai/chat"
```

`os` is already imported at line 11 of `ai.py`. No new imports needed.

Also update the log message at line 230:

```python
# BEFORE (line 230):
    logger.info("Using Gateway AI client (http://127.0.0.1:8787)")

# AFTER:
    logger.info("Using Gateway AI client (%s)", GATEWAY_URL.rsplit("/api/", 1)[0])
```

This logs the actual resolved URL instead of a hardcoded string that might
not match reality.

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

1. `python -m py_compile backend/services/chuck/pactotech.py`
2. `python -m py_compile backend/routers/emulator_mame.py`
3. `python -m py_compile backend/routers/launchbox.py`
4. `python -m py_compile backend/services/chuck/ai.py`
5. Grep for `0x1234` in `backend/services/chuck/pactotech.py` -- ZERO matches
6. Grep for `reject_voice_write` in `backend/routers/emulator_mame.py` -- at least 1 match
7. Grep for `generate_mame_config_xml` in `backend/` -- ZERO matches (the
   wrong function name should be completely gone)
8. Grep for hardcoded `"http://127.0.0.1:8787` (as a string literal, NOT
   as an env var default) in `backend/services/chuck/ai.py` -- ZERO matches
9. Update `ROLLING_LOG.md` with a session entry

## AFTER COMPLETION

Report back with:
- Files changed (with line counts)
- Verification results for each check
- Any spec deviations or decisions you made
