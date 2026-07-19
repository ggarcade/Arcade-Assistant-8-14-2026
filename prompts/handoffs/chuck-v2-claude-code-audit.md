# CONTROLLER CHUCK V2 — Production Readiness Audit

You are performing a DEEP production-readiness audit of the Controller Chuck
panel. This is NOT a safety sweep (V1 is done — constitution, voice-write
guards, and evidence packs are all in place). This is about making Chuck
WORK — detecting encoder boards, generating config files, and mapping controls
so a drive duplication to a new cabinet works out of the box.

## Your Role

You are the AUDITOR. You will read every file, map every connection, and produce
a surgical report of:
1. What already works end-to-end (wire to wire)
2. What is built but unwired (code exists, connections are broken)
3. What is missing entirely
4. The exact wiring fixes needed to make each feature production-ready

Do NOT write code. Do NOT fix anything. Produce the audit report only.

## Critical Context

The builder's one-sentence intention for Chuck:
"One control panel mapping → EVERY arcade emulator configured automatically."

The production test: duplicate the A: drive to a new cabinet with different
hardware (different encoder board), power it on, and Chuck auto-detects the
board and generates all config files without manual intervention.

### What V1 Already Delivered (DO NOT re-audit these)
- `backend/services/chuck_constitution.py` — capability registry (done)
- Voice-write guards on write endpoints (done, but see below for gaps)
- `onCapabilityAction` wired in ControllerChuckPanel.jsx (done by Codex)
- Prompt hardening in `controller_chuck.prompt` (done)
- Evidence pack at `docs/audits/panels/controller-chuck-v1-verification.md`

### Known Issues From Prior Audits (VERIFY current state on W: drive)

These were documented in `controller-chuck.md` (514 lines) and
`controller-chuck-v1-verification.md` (139 lines). Verify whether each is
still true on the LIVE code on the W: drive:

1. PactoTech VID/PID placeholders at `pactotech.py:27-28` (0x1234/0x5678)
2. `known_encoders.json` has only 1 entry (Brook UFB)
3. I-PAC capability profiles in `mapping.py:134-153` unreachable from detection
4. Voice-write guard fails open (x-turn-mode header not sent by frontend)
5. `golden-reset` and `mame-config/apply` not guarded
6. `mapping_recovery.py` ends with `# rest????` at line 431
7. Dual AI backends: `chuck/ai.py` vs `services/wiz/ai.py`
8. Three orphan components: MicButton.jsx, DiagnosisToggle.jsx, ContextChips.jsx
9. `controller_ai.py` exists (146 LoC) despite prior audits calling it deleted
10. README.md and PERFORMANCE_AUDIT.md are stale
11. InputDetectionService singleton mismatch (wizard vs chuck_hardware)
12. `controls.json` -> per-emulator translator exists in dead code (emulator_registry.py key_mapping_rules)

## FILES TO READ (on W: drive)

### Backend Routers
- `backend/routers/chuck_hardware.py` — 863 lines, 13 endpoints
- `backend/routers/controller.py` — ~1604 lines (THE BIG ONE — mutation routes)
- `backend/routers/controller_ai.py` — 146 lines (chat + SSE events + health)
- `backend/routers/diagnostics.py` — 15 lines (proxy endpoint)
- `backend/routers/emulator_mame.py` — MAME-specific endpoints

### Backend Services (chuck/ package)
- `backend/services/chuck/__init__.py` — 77 lines, package surface
- `backend/services/chuck/ai.py` — 789 lines (dual-persona AI service)
- `backend/services/chuck/detection.py` — 593 lines (async board detection)
- `backend/services/chuck/diagnostics.py` — 511 lines (health check framework)
- `backend/services/chuck/encoder_state.py` — 223 lines
- `backend/services/chuck/input_detector.py` — 578 lines (physical input events)
- `backend/services/chuck/mapping.py` — 571 lines (button mapping + I-PAC profiles)
- `backend/services/chuck/pactotech.py` — 194 lines (placeholder VIDs)

### Backend Services (shared)
- `backend/services/device_scanner.py` — the REAL detection path (name-string match)
- `backend/services/usb_detector.py` — USB enumeration + known boards
- `backend/services/mapping_recovery.py` — half-finished (ends `# rest????`)
- `backend/services/emulator_registry.py` — has dead key_mapping_rules for every emulator
- `backend/services/mame_config_generator.py` — 868 lines (MAME config writer)
- `backend/services/mame_pergame_generator.py` — 565 lines (per-game layouts)
- `backend/services/controller_cascade.py` — CASCADE runners + CONFIG_WRITERS
- `backend/services/controller_bridge.py` — Sacred Button Law validator
- `backend/services/input_profile_generator.py` — input profiles

### Backend Data
- `backend/data/known_encoders.json` — encoder board database (currently 1 row)
- `backend/data/controls.json` or wherever the canonical mapping lives

### Frontend
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` — 914 lines
- `frontend/src/panels/controller/chuckContextAssembler.js` — 131 lines
- `frontend/src/panels/controller/apiHelpers.js` — API wrappers
- `frontend/src/hooks/useInputDetection.js` — live input polling hook
- Any `*ControllerConfigLane.jsx` files (Flycast, Model2, Supermodel, Demul)
- `frontend/src/panels/controller/README.md` — stale documentation
- `frontend/src/panels/controller/PERFORMANCE_AUDIT.md` — stale documentation

### Config + Prompts
- `prompts/controller_chuck.prompt` — Chuck persona prompt
- `prompts/chuck_knowledge.md` — Chuck knowledge base
- Any `controls.json` file on the A: or W: drive

### Tests
- `backend/tests/test_chuck_*.py` — all 5 Chuck test files
- `backend/tests/test_controller_ai_router.py`
- `backend/tests/test_board_sanity.py`

## AUDIT SECTIONS

### Section 1: Encoder Board Detection Pipeline
Trace the COMPLETE path from "USB device plugged in" to "Chuck knows what board
it is" and answer:
- What boards can Chuck actually detect today? (not what docs claim)
- What is the detection mechanism for each? (VID/PID vs name-string vs other)
- Where does detection break for non-PactoTech boards?
- What would it take to detect an I-PAC, an Ultimarc, a Zero Delay, a Brook?
- Is the encoder board you detected on W: drive currently served to the UI?

### Section 2: Config File Generation Pipeline
Trace the path from "board detected + controls mapped" to "emulator config file
written" and answer:
- Can Chuck generate a MAME default.cfg today? End-to-end?
- What about FlyCast, Supermodel, Model2, Demul, TeknoParrot?
- Where are the dead `key_mapping_rules` in emulator_registry.py?
- What connects `controls.json` to per-emulator config output?
- What is the `controller_cascade.py` RUNNER_REGISTRY and what does it cover?

### Section 3: Physical Input Detection
Trace the path from "user presses arcade button" to "UI shows which button was
pressed" and answer:
- Does the InputDetectionService singleton work end-to-end?
- Is there still a mismatch between wizard_mapping and chuck_hardware singletons?
- Can Chuck detect a physical button press from an encoder board right now?
- What about from a standard USB gamepad?

### Section 4: Config File Editing by AI
Trace the path from "Chuck's AI decides to remap a button" to "config file is
written to disk" and answer:
- Can the AI propose a mapping change via action blocks today?
- Does the ExecutionCard -> apply path work end-to-end?
- What about the Sacred Button Law validator — is it enforced?
- Can the AI edit controls.json? MAME config? Other emulator configs?

### Section 5: Drive Duplication Readiness
Answer the production question:
- If I copy the A: drive to a new machine with a different encoder board,
  what happens when Chuck starts?
- Does Chuck auto-detect the new hardware?
- Does Chuck re-generate configs for the new hardware?
- What hardcoded paths, VIDs, or assumptions would break?

### Section 6: Dead Code and Regression Map
For each of the following, determine: ALIVE, DEAD, or BROKEN (exists but unwired):
- `mapping_recovery.py` (the `# rest????` file)
- `controller_ai.py` (the "deleted" router that exists)
- `emulator_registry.py` key_mapping_rules
- `services/wiz/ai.py` (parallel AI implementation)
- The three orphan frontend components
- `PERFORMANCE_AUDIT.md` and `README.md`
- `input_profile_generator.py` placeholder references

### Section 7: Security Gaps for Write Endpoints
List EVERY mutation endpoint across all Chuck routers (controller.py,
chuck_hardware.py, controller_ai.py) and for each:
- Is reject_voice_write applied?
- Is require_scope applied?
- Is confirmed_by derived server-side or accepted from client?
- Can a curl command bypass the frontend safety checks?

## OUTPUT FORMAT

Produce the audit as a markdown document at:
`docs/audits/panels/controller-chuck-v2-audit.md`

Structure it with the 7 sections above. For each finding, include:
- File path and line number (verified against the live W: drive code)
- Current state (works / broken / dead / missing)
- What would fix it (one-line description, no implementation)
- Priority (P0 = blocks production, P1 = degrades production, P2 = cleanup)

Include a summary table at the top ranking all findings by priority.

## CODE QUALITY STANDARDS (Mandatory)

These standards apply to your audit output and any future implementation work:

- **No emojis.** Zero tolerance. Not in code, comments, docstrings, log
  messages, variable names, or string literals. Use text labels only.
- **Human-readable.** All output must be understandable by a human auditor
  who has never seen the AI context.
- **Human-auditable.** Every claim must include the file:line reference
  verified against the live W: drive code.
- **Best practices.** Follow coding fundamentals: proper error handling,
  consistent formatting, meaningful names, DRY, separation of concerns.

## AFTER COMPLETION

1. Save the audit to `docs/audits/panels/controller-chuck-v2-audit.md`
2. Update ROLLING_LOG.md with an entry for this audit session
3. List the top 5 P0 blockers in order of fix priority
