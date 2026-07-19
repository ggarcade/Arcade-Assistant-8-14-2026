# PHASE 2 — Chuck V2 Batch 2: MAME Path + P1 Quick Fixes

You are performing the second batch of production-readiness fixes for the
Controller Chuck panel. The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READ FIRST

Before writing any code, read these files in order:

1. `backend/services/mame_config_generator.py` — F-07 MAME path (line 671)
   and emoji in logger (lines 215, 219)
2. `backend/routers/controller.py` — F-13 emoji debug logs (lines 1495-1496)
   and F-09 duplicate function (see scope)
3. `docs/audits/panels/controller-chuck-v2-audit.md` — the source of truth
   for all finding IDs referenced below

## SCOPE CONSTRAINT

This batch covers ONLY these findings:

- **F-07** (P0): MAME path divergence — "MAME Gamepad" vs "MAME"
- **F-13** (P1): Emoji characters in production log strings
- **F-15** (P1): Missing `_ensure_writes_allowed` on apply endpoint

DO NOT touch detection, AI chat, multi-emulator config generation (F-03),
voice guard threading (F-10), or any other findings not listed above.
DO NOT refactor unrelated code. Your diff should be minimal.

---

## FIX 1: F-07 — MAME Path Divergence (P0)

**Location**: `backend/services/mame_config_generator.py:671`

**Problem**: The `MameConfigWriter` class has a default MAME config path of:

    Emulators / "MAME Gamepad" / cfg / default.cfg

But the controller router at `controller.py:1549` writes to:

    Emulators / "MAME" / cfg / default.cfg

The `_regenerate_mame_default_config` helper also uses `Emulators / MAME / cfg`.
The launchbox router at `launchbox.py:1856` also uses `Emulators / MAME / cfg`.

So `MameConfigWriter.DEFAULT_MAME_CFG` is the ONLY place that says "MAME Gamepad".
This means MameConfigWriter writes to a different location than every other
code path, silently creating a second MAME config file that MAME never reads.

**Fix**:

```python
# BEFORE (line 671):
    DEFAULT_MAME_CFG = get_drive_root(context="mame_config_generator cfg") / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"

# AFTER:
    DEFAULT_MAME_CFG = get_drive_root(context="mame_config_generator cfg") / "Emulators" / "MAME" / "cfg" / "default.cfg"
```

This is a 1-word change: `"MAME Gamepad"` to `"MAME"`. No other lines should
change.

---

## FIX 2: F-13 — Emoji Characters in Production Log Strings (P1)

Three files have emoji characters embedded in logger calls. These violate the
zero-emoji policy and can corrupt log output on non-UTF-8 consoles.

### File 1: `backend/routers/controller.py`

**Lines 1495-1496** (inside `preview_mame_config`):
```python
# BEFORE:
        # DEBUG: Log P2 mappings
        logger.info(f"🔍 P2.up mapping: {mapping_data['mappings'].get('p2.up', 'MISSING')}")
        logger.info(f"🔍 P2.button1 mapping: {mapping_data['mappings'].get('p2.button1', 'MISSING')}")

# AFTER:
        # DEBUG: Log P2 mappings
        logger.debug("P2.up mapping: %s", mapping_data['mappings'].get('p2.up', 'MISSING'))
        logger.debug("P2.button1 mapping: %s", mapping_data['mappings'].get('p2.button1', 'MISSING'))
```

Changes:
1. Remove the magnifying glass emoji from both lines
2. Downgrade from `logger.info` to `logger.debug` (these are debug diagnostics,
   not production-relevant info messages)
3. Remove the `# DEBUG:` comment (the logger level already communicates intent)
4. Switch from f-string to %-style formatting (match surrounding logger calls
   in this file which use `logger.info("... %s", var)` style)

### File 2: `backend/services/mame_config_generator.py`

**Line 215** (inside `_get_joycode_for_control`):
```python
# BEFORE:
        logger.debug(f"✅ Found mapping: {control_key} → {joycode}")

# AFTER:
        logger.debug("Found mapping: %s -> %s", control_key, joycode)
```

**Line 219** (inside `_get_joycode_for_control`):
```python
# BEFORE:
    logger.warning(f"⚠️ No XINPUT_BUTTON_MAP entry for '{control_key}', using fallback logic")

# AFTER:
    logger.warning("No XINPUT_BUTTON_MAP entry for '%s', using fallback logic", control_key)
```

Changes for both:
1. Remove emoji characters (checkmark, arrow, warning sign)
2. Replace Unicode arrow `→` with ASCII `->`
3. Switch from f-string to %-style formatting for consistency

---

## FIX 3: F-15 — Missing `_ensure_writes_allowed` on Apply Endpoint (P1)

**Location**: `backend/routers/controller.py` — the `apply_mame_config`
endpoint (line 1530-1626, the `@router.post("/mame-config/apply")` handler)

**Problem**: The `apply_mame_config` endpoint has `require_scope` and
`reject_voice_write` guards but is MISSING the `_ensure_writes_allowed(request)`
call. Every other write endpoint in `controller.py` calls all three guards
in sequence:

```python
require_scope(request, "config")
reject_voice_write(request, "...")
_ensure_writes_allowed(request)          # <-- MISSING from apply_mame_config
```

**Verify**: Check these existing write endpoints which correctly use all 3 guards:
- `save_mapping` (line ~490)
- `apply_mapping` (line ~775)
- `factory_reset_mappings` (line ~976)
- `golden_drive_reset` (line ~1064)
- `preview_controller_cascade` (line ~1293)
- `apply_controller_cascade` (line ~1340)

**Fix**: Add `_ensure_writes_allowed(request)` after the `reject_voice_write`
call in `apply_mame_config`:

```python
# BEFORE (lines 1541-1543):
        # Validate scope header
        require_scope(request, "config")
        reject_voice_write(request, "MAME config apply")

# AFTER:
        # Validate scope header
        require_scope(request, "config")
        reject_voice_write(request, "MAME config apply")
        _ensure_writes_allowed(request)
```

`_ensure_writes_allowed` is already defined at the top of `controller.py`
(line 102) and is already imported/used by the other endpoints. No new
imports are needed.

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

1. `python -m py_compile backend/services/mame_config_generator.py`
2. `python -m py_compile backend/routers/controller.py`
3. Grep for "MAME Gamepad" in `backend/` — should return ZERO matches
4. Grep for emoji characters in changed files — should return ZERO matches.
   Search for these specific strings to verify removal:
   - The magnifying glass (search for the bytes if needed)
   - The checkmark
   - The warning sign
   - The Unicode arrow character
5. Verify `_ensure_writes_allowed` is present in `apply_mame_config`
6. Update `ROLLING_LOG.md` with a session entry

## AFTER COMPLETION

Report back with:
- Files changed (with line counts)
- Verification results for each check
- Any spec deviations or decisions you made
