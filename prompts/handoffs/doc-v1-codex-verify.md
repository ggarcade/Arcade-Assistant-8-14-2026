# DOC (SYSTEM HEALTH) V1 — Codex Verification Pass

You are performing a cold-eyes verification audit of the Doc V1 safety package.
Your job is to confirm everything was done correctly, catch anything missed, and
flag regressions. You are NOT implementing — you are verifying only.

## Context

The Doc V1 package adds voice-write safety infrastructure to the Doc (System
Health) panel — the final panel (9 of 9) in the V1 sweep. The work was done on
`W:\Arcade Assistant Master Build\Arcade Assistant Local`.

Doc spans TWO backend routers:
- `doc_diagnostics.py` — all reads (bio, vitals, alerts, processes, WebSocket)
- `health.py` — health summary + the only 2 write endpoints (dismiss, optimize)

## Files Changed by Claude Code

**New files:**
- `backend/services/doc_constitution.py` — 3-tier capability registry
- `backend/tests/test_doc_constitution.py` — 30 unit tests
- `docs/audits/panels/doc-v1-evidence.md` — evidence pack

**Modified files:**
- `backend/routers/health.py` — import + 2 reject_voice_write() guards
- `frontend/src/panels/system-health/SystemHealthPanel.jsx` — onCapabilityAction N/A comment
- `prompts/doc.prompt` — VOICE SAFETY block appended
- Various files with TODO(panel-v2) markers (9 locations)

## Verification Checklist

### 1. Voice-Write Guard Completeness

Doc has only 2 write endpoints, both in health.py:

**health.py — expect exactly 2 guards:**
- [ ] POST /alerts/{alert_id}/dismiss -> reject_voice_write(request, "doc.alert_dismiss") at line ~657
- [ ] POST /actions/optimize -> reject_voice_write(request, "doc.optimize") at line ~668
- [ ] Verify guards are placed AFTER the existing _require_mutation_headers() call
- [ ] Verify the import exists: `from backend.services.controller_shared import reject_voice_write`

**doc_diagnostics.py — expect 0 guards (all reads):**
- [ ] Verify NO reject_voice_write calls exist in this file
- [ ] Verify a comment documents why (all endpoints are reads)

**Unguarded read endpoints (verify these remain open):**
- [ ] doc_diagnostics.py: GET /bio, GET /vitals, GET /alerts, GET /processes
- [ ] health.py: GET /, GET /summary, GET /performance, GET /performance/timeseries, GET /processes, GET /hardware, GET /alerts/active, GET /alerts/history, GET /diagnose

### 2. Constitution Integrity

Read `backend/services/doc_constitution.py` and verify:
- [ ] File is flat in `backend/services/`, not a subdirectory
- [ ] 3 tiers: readable, writable, route_only (NO ephemeral)
- [ ] Readable capabilities: 13 (all GET endpoints across both routers)
- [ ] Writable capabilities: 2 (alert dismiss + optimize)
- [ ] Route-only: 9 (WebSocket + 8 cross-persona handoff lanes)
- [ ] Total: 24 capabilities
- [ ] reject_voice_write() function exists and raises on voice mode
- [ ] enforce_capability_action() function exists
- [ ] capability_tier_summary() returns correct tier counts
- [ ] capability_registry_for_prompt() returns JSON-serializable dict
- [ ] CAPABILITY_REGISTRY alias exists
- [ ] DOC_CAPABILITY_REGISTRY exists (panel-specific name)

### 3. Test Suite
- [ ] Run `python -m pytest backend/tests/test_doc_constitution.py -v` — expect 30 pass
- [ ] Run `python -m py_compile backend/services/doc_constitution.py` — expect clean
- [ ] Run `python -m py_compile backend/routers/health.py` — expect clean

### 4. Prompt Changes (Additive Only)
Read `prompts/doc.prompt` and verify:
- [ ] Original content is UNCHANGED (domain, persona, rules, capabilities, action blocks)
- [ ] Only addition is the VOICE SAFETY block after CAPABILITIES
- [ ] Content mentions: voice can read vitals/alerts/processes/diagnostics, cannot dismiss alerts or trigger optimization

### 5. Frontend (Minimal Touch)
Read SystemHealthPanel.jsx and verify:
- [ ] A comment explains the onCapabilityAction N/A determination
- [ ] No functional changes to the component
- [ ] EngineeringBaySidebar still mounted with DOC_PERSONA config

### 6. V2 Stubs
Verify TODO(panel-v2) markers exist at 9 locations:
- [ ] Wire /diagnose endpoint into panel UI
- [ ] Add disk-full alerting thresholds
- [ ] Surface Supabase health in dependency cards
- [ ] Scope /diagnose and /doc/vitals endpoints
- [ ] Fix heartbeat IP from 127.0.0.1
- [ ] Consolidate dual Doc AI backends
- [ ] Add proactive push alerts
- [ ] Display LaunchBox plugin URL
- [ ] Enrich docContextAssembler with live telemetry

### 7. No Regressions
- [ ] No files outside scope were modified (beyond TODO comments)
- [ ] Existing imports in health.py and doc_diagnostics.py are preserved
- [ ] All existing docstrings and comments are intact
- [ ] No emojis in any changed code

### 8. Evidence Pack
Read `docs/audits/panels/doc-v1-evidence.md` and verify:
- [ ] Endpoint inventory matches actual routes in both routers
- [ ] Guard matrix matches the 2 verified guards
- [ ] Constitution capability count matches (13 readable, 2 writable, 9 route_only)
- [ ] Spec deviations are documented

## Output

Write a verification report with:
1. Each checklist item marked PASS or FAIL
2. Any findings or concerns
3. Final verdict: APPROVED or NEEDS FIXES

If everything passes, update ROLLING_LOG.md with a Codex verification entry.

## RULES
- Do NOT modify any code. You are verifying only.
- If you find a problem, document it but do NOT fix it. Report back.
- Read every file yourself — do not trust the evidence pack alone.

## CODE QUALITY STANDARDS (Mandatory — verify these were followed)
- **No emojis** in code, comments, docstrings, log messages, or variable names. Zero tolerance.
- **Human-readable**: All code must be readable and understandable by a human auditor without needing the AI context. Variable names, function names, and comments must be self-documenting.
- **Human-auditable**: Every change must be traceable. No magic numbers, no unexplained logic, no dead code left behind without a documented reason.
- **Coding fundamentals and best practices**: Proper error handling, consistent formatting, meaningful docstrings, DRY principles, separation of concerns. Follow the existing codebase conventions exactly.
