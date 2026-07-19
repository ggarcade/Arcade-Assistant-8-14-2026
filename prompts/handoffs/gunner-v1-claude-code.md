# GUNNER V1 PACKAGE — Implementation Spec

You are implementing the V1 safety package for the Gunner (Light Guns) panel of the Arcade Assistant. Follow the EXACT same formula used for all other panels (Chuck, Blinky, Console Wizard, Vicky, Dewey, Sam).

## SCOPE CONSTRAINT
V1 = safety infrastructure ONLY. Do NOT refactor, consolidate routers, redesign UI, or add new features. The user only cares about Retro Shooters (Sinden light guns). Everything else is V2.

## FILES TO READ FIRST (Pre-Audit)
1. backend/routers/gunner.py — 973 lines, primary router
2. backend/routers/lightguns.py — 467 lines, secondary CRUD router
3. frontend/src/components/gunner/GunnerPanel.jsx — Feb redesign panel
4. frontend/src/panels/lightguns/LightGunsPanel.jsx — 53K legacy panel
5. prompts/gunner.prompt — system prompt (57 lines)
6. prompts/gunner_knowledge.md — knowledge file
7. backend/services/controller_shared.py — contains reject_voice_write()
8. backend/services/scorekeeper/sam_constitution.py — reference pattern for constitution

## TASK 1: Create gunner_constitution.py

Create `backend/services/gunner/gunner_constitution.py` following the pattern from sam_constitution.py and existing constitutions.

Access tiers (3-tier, not 4-tier — no ephemeral for Gunner):
- READABLE: device scan, profile list, registry, modes list, advice, test readiness, all preview endpoints
- WRITABLE: calibrate (point, full, stream), profile save/apply, tendencies apply, test apply, profile restore
- ROUTE_ONLY: WebSocket /ws endpoint

Capability registry should map capabilities to endpoints across BOTH routers:
- gunner.py endpoints (prefix: /gunner/)
- lightguns.py endpoints (determine the actual prefix from the router registration)

Voice safety rules: voice CAN trigger readable (scan devices, list profiles, get advice). Voice CANNOT trigger writable (calibrate, save profile, apply tendencies).

## TASK 2: Voice-Write Guards on BOTH Routers

Import `reject_voice_write` from `backend.services.controller_shared` and add guards to ALL persistent-write endpoints.

### gunner.py write endpoints to guard:
- POST /calibrate/point (line ~336)
- POST /profile/save (line ~418)
- POST /calibrate (line ~522)
- POST /calibrate/stream (line ~578)
- POST /tendencies/apply (line ~675)
- POST /profile/apply (legacy, line ~393)
- POST /test (line ~736)

### lightguns.py write endpoints to guard:
- POST /calibrate/apply (line ~206)
- POST /profile/apply (line ~298)
- POST /profile/restore (line ~358)
- POST /test/apply (line ~420)

DO NOT guard these read/preview endpoints:
- GET /devices (either router)
- GET /profiles
- GET /registry
- GET /modes
- GET /advice
- POST /calibrate/preview (lightguns.py)
- POST /profile/preview (lightguns.py)
- POST /tendencies/preview (gunner.py)
- POST /test/preview (lightguns.py)

## TASK 3: Verify onCapabilityAction

GunnerPanel.jsx already imports EngineeringBaySidebar with GUNNER_PERSONA config (line 169). Verify:
1. Does the sidebar's onCapabilityAction callback dispatch to gunnerClient.js methods?
2. If NOT wired, wire it following the pattern from other panels (Blinky, Chuck, Console Wizard).
3. If ALREADY wired (via EngineeringBaySidebar default handling), document as N/A with explanation.

## TASK 4: Prompt Enrichment

Add voice-safety rules to `prompts/gunner.prompt`:
- After the existing CAPABILITIES section in the diagnosis block, add: "VOICE SAFETY: Voice commands can scan devices and list profiles but CANNOT calibrate, save profiles, or modify tendencies. These require panel UI interaction."
- Do NOT rewrite the existing prompt. Append/insert only.

## TASK 5: Determine Active Panel

Critical question: Is the app rendering GunnerPanel.jsx (components/gunner/) or LightGunsPanel.jsx (panels/lightguns/)? Check:
- frontend/src/panels/index.json (panel registry)
- Any router/lazy-load config that maps to the gunner panel
- Document which panel is active and which is legacy/dead

## TASK 6: V2 Stubs

Add TODO(panel-v2) comments for deferred items:
1. Router consolidation (merge lightguns.py into gunner.py)
2. CalibrationTab live wiring (currently UI shell only)
3. ProfilesTab live wiring
4. RetroModesTab live wiring
5. Legacy LightGunsPanel.jsx retirement (if confirmed dead)
6. WebSocket calibration wizard live testing
7. Multi-gun support (Gun4IR, AimTrak beyond Sinden)

## TASK 7: Evidence Pack

Create `docs/audits/panels/gunner-v1-evidence.md` with:
- Complete endpoint inventory (both routers)
- Voice-write guard matrix (endpoint -> guarded Y/N -> reason)
- Constitution capability registry snapshot
- Active vs legacy panel determination
- V2 deferred items list

## RULES
- Preserve ALL existing docstrings and comments
- Do not consolidate or refactor routers (that is V2)
- Do not modify the UI/frontend beyond onCapabilityAction wiring (if needed)
- Import pattern for gunner.py: `from ..services.controller_shared import reject_voice_write`
- For lightguns.py, check existing imports to determine the correct relative import path
- Update the ROLLING_LOG.md with a session entry when complete

## CODE QUALITY STANDARDS (Mandatory)
- **No emojis** in code, comments, docstrings, log messages, or variable names. Zero tolerance.
- **Human-readable**: All code must be readable and understandable by a human auditor without needing the AI context. Variable names, function names, and comments must be self-documenting.
- **Human-auditable**: Every change must be traceable. No magic numbers, no unexplained logic, no dead code left behind without a documented reason.
- **Coding fundamentals and best practices**: Proper error handling, consistent formatting, meaningful docstrings, DRY principles, separation of concerns. Follow the existing codebase conventions exactly.
