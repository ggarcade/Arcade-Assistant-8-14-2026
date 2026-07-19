# GUNNER V1 — Codex Verification Pass

You are performing a **cold-eyes verification audit** of the Gunner V1 safety package that was just implemented by Claude Code. Your job is to confirm everything was done correctly, catch anything that was missed, and flag any regressions. You are NOT implementing — you are verifying.

## Context

The Gunner V1 package adds voice-write safety infrastructure to the Gunner (Light Guns) panel. It spans two backend routers and one frontend panel. The work was done on `W:\Arcade Assistant Master Build\Arcade Assistant Local`.

## Files Changed by Claude Code

**New files:**
- `backend/services/gunner_constitution.py` — 3-tier capability registry (20 capabilities)
- `backend/tests/test_gunner_constitution.py` — 30 unit tests
- `docs/audits/panels/gunner-v1-evidence.md` — evidence pack (243 lines)

**Modified files:**
- `backend/routers/gunner.py` — 6 `reject_voice_write()` guards added
- `backend/routers/lightguns.py` — 4 `reject_voice_write()` guards added + import
- `frontend/src/components/gunner/GunnerPanel.jsx` — onCapabilityAction N/A comment added
- `prompts/gunner.prompt` — VOICE SAFETY line appended

## Verification Checklist

### 1. Voice-Write Guard Completeness
Verify that EVERY persistent-write endpoint has `reject_voice_write()` and no write endpoint was missed:

**gunner.py — expect 6 guards:**
- [ ] POST /calibrate/point → `reject_voice_write(raw_request, "gunner.calibrate.point")`
- [ ] POST /profile/apply (legacy) → `reject_voice_write(request, "gunner.profile.apply_legacy")`
- [ ] POST /profile/save → `reject_voice_write(raw_request, "gunner.profile.save")`
- [ ] POST /calibrate → `reject_voice_write(raw_request, "gunner.calibrate")`
- [ ] POST /calibrate/stream → `reject_voice_write(raw_request, "gunner.calibrate.stream")`
- [ ] POST /tendencies/apply → `reject_voice_write(request, "gunner.tendencies.apply")`

**gunner.py — expect NOT guarded (verify these are still open):**
- [ ] GET /devices — read only
- [ ] GET /profiles — read only
- [ ] GET /registry — read only
- [ ] GET /modes — read only
- [ ] GET /advice — read only
- [ ] POST /profile/load — read (loads profile, no write)
- [ ] POST /tendencies/preview — preview, no write
- [ ] POST /test — readiness probe, persists nothing (should have a comment explaining why)

**lightguns.py — expect 4 guards:**
- [ ] POST /calibrate/apply → `reject_voice_write(request, "lightguns.calibrate.apply")`
- [ ] POST /profile/apply → `reject_voice_write(request, "lightguns.profile.apply")`
- [ ] POST /profile/restore → `reject_voice_write(request, "lightguns.profile.restore")`
- [ ] POST /test/apply → `reject_voice_write(request, "lightguns.test.apply")`

**lightguns.py — expect NOT guarded:**
- [ ] GET /devices — read only
- [ ] POST /calibrate/preview — preview, no write
- [ ] POST /profile/preview — preview, no write
- [ ] POST /test/preview — preview, no write

### 2. Constitution Integrity
Read `backend/services/gunner_constitution.py` and verify:
- [ ] File is flat in `backend/services/`, not inside `backend/services/gunner/`
- [ ] 3 tiers: readable, writable, route_only (NO ephemeral tier)
- [ ] Readable capabilities (6): devices, profiles_read, registry, modes, advice, readiness
- [ ] Writable capabilities (5): calibration, profile, tendencies, profile_restore, test_run
- [ ] Route-only (9): calibration_ws + 8 cross-persona handoff lanes
- [ ] `reject_voice_write()` function exists and raises on voice mode
- [ ] `enforce_capability_action()` function exists and validates mode/action combos
- [ ] `capability_registry_for_prompt()` returns JSON-serializable dict
- [ ] `CAPABILITY_REGISTRY` alias exists (matches LoRa verification contract)

### 3. Test Suite
- [ ] Run `python -m pytest backend/tests/test_gunner_constitution.py -v` — expect 30 pass
- [ ] Run `python -m py_compile backend/services/gunner_constitution.py` — expect clean
- [ ] Run `python -m py_compile backend/routers/gunner.py` — expect clean
- [ ] Run `python -m py_compile backend/routers/lightguns.py` — expect clean

### 4. Prompt Changes (Additive Only)
Read `prompts/gunner.prompt` and verify:
- [ ] Original content is UNCHANGED (domain, rules, diagnosis mode, Controller Wall, action blocks)
- [ ] Only addition is the VOICE SAFETY line after the CAPABILITIES section
- [ ] The line reads: "VOICE SAFETY: Voice commands can scan devices and list profiles but CANNOT calibrate, save profiles, or modify tendencies. These require panel UI interaction."

### 5. Frontend (Minimal Touch)
Read `frontend/src/components/gunner/GunnerPanel.jsx` and verify:
- [ ] EngineeringBaySidebar still mounted with GUNNER_PERSONA config
- [ ] No `onCapabilityAction` prop passed (this is intentional — documented as N/A)
- [ ] A comment explains WHY onCapabilityAction is N/A (action blocks go through validateActionEndpoint)
- [ ] No other functional changes to the component

### 6. No Regressions
- [ ] No files outside the scope were modified
- [ ] Existing imports in gunner.py and lightguns.py are preserved
- [ ] All existing docstrings and comments are intact
- [ ] No emojis in code or comments

### 7. Evidence Pack
Read `docs/audits/panels/gunner-v1-evidence.md` and verify:
- [ ] Endpoint inventory matches actual routes in both routers
- [ ] Guard matrix matches the actual guards you verified in step 1
- [ ] Spec deviations section documents the flat path and /test decisions
- [ ] Panel determination correctly identifies GunnerPanel.jsx as active

## Output

Write a verification report with:
1. Each checklist item marked PASS or FAIL
2. Any findings or concerns
3. Final verdict: APPROVED or NEEDS FIXES

If everything passes, update the ROLLING_LOG.md with a Codex verification entry.

## RULES
- Do NOT modify any code. You are verifying only.
- If you find a problem, document it but do NOT fix it. Report back.
- Read every file yourself — do not trust the evidence pack alone.

## CODE QUALITY STANDARDS (Mandatory — verify these were followed)
- **No emojis** in code, comments, docstrings, log messages, or variable names. Zero tolerance.
- **Human-readable**: All code must be readable and understandable by a human auditor without needing the AI context. Variable names, function names, and comments must be self-documenting.
- **Human-auditable**: Every change must be traceable. No magic numbers, no unexplained logic, no dead code left behind without a documented reason.
- **Coding fundamentals and best practices**: Proper error handling, consistent formatting, meaningful docstrings, DRY principles, separation of concerns. Follow the existing codebase conventions exactly.
