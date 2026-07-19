# DOC (SYSTEM HEALTH) V1 PACKAGE — Implementation Spec

You are implementing the V1 safety package for the Doc (System Health) panel of
the Arcade Assistant. This is panel 9 of 9 — the final panel in the V1 sweep.
Follow the EXACT same formula used for all other panels (Chuck, Blinky, Console
Wizard, Vicky, Dewey, Sam, LoRa, Gunner).

## Important Context for This Session

You are starting a fresh session with no prior context. Read the files listed
below carefully before making any changes. The code lives on the W: drive at:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

All file paths in this spec are relative to that root.

---

## SCOPE CONSTRAINT

V1 = safety infrastructure ONLY. Do NOT refactor, wire new features, add the
/diagnose tab, fix the dual-AI-backend problem, add disk thresholds, or do
anything beyond the safety package. All of those are documented in the existing
audit (docs/audits/panels/system-health-doc.md) and will be addressed in V2.

**What V1 IS**: constitution, voice-write guards, prompt enrichment, V2 stubs,
evidence pack.

**What V1 IS NOT**: feature work, UI changes, refactoring, wiring orphaned
endpoints, fixing the heartbeat IP.

---

## FILES TO READ FIRST (Pre-Audit)

Read every one of these files before writing any code. Some paths in this spec
may be stale — verify against the live tree first. If a file does not exist,
document the absence and proceed.

1. `backend/routers/doc_diagnostics.py` — 637 lines. The Doc-specific router
   with GET /bio, GET /vitals, GET /alerts, GET /processes, WS /ws/events.
   Mounted at /api/doc and /api/local/doc.

2. `backend/routers/health.py` — ~332 lines in the local repo (may be ~1200 on
   W: drive). The general health router with GET /, GET /summary,
   GET /performance, GET /performance/timeseries, GET /processes,
   GET /hardware, GET /alerts/active, GET /alerts/history,
   POST /alerts/{id}/dismiss, POST /actions/optimize, GET /diagnose.
   Mounted at /api/local/health and possibly /health.

3. `frontend/src/panels/system-health/SystemHealthPanel.jsx` — 51K (1268 lines).
   The main Doc panel with multi-tab dashboard.

4. `frontend/src/panels/system-health/DocVoiceControls.jsx` — 18K (510 lines).
   Voice integration — the reference implementation.

5. `prompts/doc.prompt` — 46 lines. System prompt for Doc persona.

6. `backend/services/controller_shared.py` — contains reject_voice_write().

7. `backend/services/gunner_constitution.py` — latest constitution pattern to
   reference (just created today, 417 lines, 3-tier model).

8. `docs/audits/panels/system-health-doc.md` — 297-line pre-existing audit with
   complete endpoint inventory, cross-panel analysis, and issue list. READ THIS
   to understand the full state of Doc. Many issues are documented here that
   are explicitly V2.

---

## TASK 1: Create doc_constitution.py

Create `backend/services/doc_constitution.py` (flat in services/, matching all
6 existing constitutions: chuck, sam, lora, blinky, wiz, gunner).

Follow the gunner_constitution.py pattern exactly.

Access tiers (3-tier: readable / writable / route_only — no ephemeral):

### readable (voice-allowed, no disk writes)
These endpoints read system state and never persist anything:

From doc_diagnostics.py (prefix /api/doc):
- GET /bio — hardware bio scan
- GET /vitals — system metrics (CPU, RAM, drive latency, hardware)
- GET /alerts — active alerts evaluation
- GET /processes — running process list

From health.py (prefix /api/local/health):
- GET / — health check summary
- GET /summary — extended health summary
- GET /performance — CPU/RAM/disk/network snapshot
- GET /performance/timeseries — recent performance samples
- GET /processes — process list
- GET /hardware — hardware inventory
- GET /alerts/active — active alerts with performance context
- GET /alerts/history — historical alerts
- GET /diagnose — cross-panel diagnostic aggregator

### writable (voice-blocked, requires confirmation)
These endpoints mutate state on disk or trigger actions:

From health.py:
- POST /alerts/{alert_id}/dismiss — dismisses an alert (writes to alert store)
- POST /actions/optimize — queues an optimization action (logs to changes.jsonl)

### route_only
- WS /api/doc/ws/events — real-time health event WebSocket
- Cross-persona handoff lanes (Chuck, Wiz, LoRa, Blinky, Vicky, Gunner, Sam,
  Dewey) — same 8 lanes as gunner_constitution.py

Capability registry should map capabilities to endpoints across BOTH routers.

Voice safety rules: voice CAN read all health metrics, alerts, diagnostics.
Voice CANNOT dismiss alerts or trigger optimization actions.

Expose: reject_voice_write, enforce_capability_action,
capability_tier_summary, capability_registry_for_prompt, CAPABILITY_REGISTRY.

---

## TASK 2: Voice-Write Guards

Import `reject_voice_write` from controller_shared and add guards to ALL
persistent-write endpoints.

### health.py — 2 write endpoints to guard:
- POST /alerts/{alert_id}/dismiss (currently has _require_mutation_headers)
- POST /actions/optimize (currently has _require_mutation_headers)

Place reject_voice_write AFTER the existing _require_mutation_headers call so
both checks run in sequence.

### doc_diagnostics.py — 0 write endpoints
All 4 HTTP endpoints are reads. The WebSocket is route_only. NO guards needed
on this router. Document this explicitly so the absence is not mistaken for an
oversight.

### DO NOT guard these (all reads):
- Every GET endpoint in both routers
- The WebSocket endpoint

---

## TASK 3: Verify onCapabilityAction

The existing audit (system-health-doc.md, Issue #1) documents that
onCapabilityAction is MISSING from SystemHealthPanel.jsx. This is the THIRD
occurrence of this bug across the codebase.

Check the live code on W: drive:
- If still missing, wire it following the pattern from other panels
- If already fixed by a prior session, document as resolved

The sidebar mount is at approximately line 896 of SystemHealthPanel.jsx:
```jsx
<EngineeringBaySidebar
  persona={DOC_PERSONA}
  contextAssembler={docContextAssembler}
/>
```

Check how Doc's prompt emits action blocks (type: "system_fix") and how
EngineeringBaySidebar handles them. The same N/A determination that applied
to Gunner may apply here — document your finding either way.

---

## TASK 4: Prompt Enrichment

Add voice-safety rules to prompts/doc.prompt.

After the existing CAPABILITIES section (around line 32), insert:

    VOICE SAFETY: Voice commands can read all system vitals, alerts, processes,
    and diagnostic information. Voice CANNOT dismiss alerts or trigger system
    optimization actions. These require panel UI interaction.

Do NOT rewrite the existing prompt. Append or insert only.

---

## TASK 5: V2 Stubs

Add TODO(panel-v2) comments for deferred items documented in the audit:

1. Wire /api/local/health/diagnose into a "System-Wide Status" tab (Issue #2)
2. Add disk-full alerting threshold at 85/90/95% (Issue #3)
3. Surface Supabase health in dependency cards (Issue #4)
4. Scope /health/diagnose and /doc/vitals endpoints (Issue #5)
5. Fix heartbeat IP from 127.0.0.1 to real IP (Issue #6)
6. Consolidate dual Doc AI backends (Issue #7)
7. Add proactive push alerts for threshold crossings (Issue #8)
8. Display LaunchBox plugin URL in dependency cards (Issue #9)
9. Enrich docContextAssembler with live telemetry (Issue #10)

Place TODO comments at the relevant code locations, not in a bulk block.

---

## TASK 6: Evidence Pack

Create `docs/audits/panels/doc-v1-evidence.md` with:

- Complete endpoint inventory (both routers with accurate line numbers)
- Voice-write guard matrix (endpoint -> guarded Y/N -> reason)
- Constitution capability registry snapshot (tier summary)
- onCapabilityAction finding (wired / N/A / fixed)
- V2 deferred items list (all 9 items from Task 5)
- Any spec deviations (paths that were stale, files that did not exist, etc.)

---

## TASK 7: Tests

Create `backend/tests/test_doc_constitution.py` following the pattern from
test_gunner_constitution.py. Test:

- All readable capabilities allow voice mode
- All writable capabilities reject voice mode
- enforce_capability_action raises on unknown capabilities
- enforce_capability_action raises on voice + write combinations
- capability_tier_summary returns correct tier counts
- capability_registry_for_prompt returns JSON-serializable dict
- CAPABILITY_REGISTRY alias exists and matches

---

## CODE QUALITY STANDARDS (Mandatory)

These standards are non-negotiable. Every line of code you produce must meet
ALL of the following criteria:

- **No emojis.** Zero tolerance. Not in code, not in comments, not in
  docstrings, not in log messages, not in variable names, not in string
  literals used for display. Use text labels, CSS classes, or Unicode
  non-emoji symbols instead.

- **Human-readable.** All code must be readable and understandable by a human
  auditor who has never seen the AI context that produced it. Variable names,
  function names, and comments must be self-documenting. No abbreviations
  that require insider knowledge.

- **Human-auditable.** Every change must be traceable and explainable. No
  magic numbers without a comment. No unexplained logic. No dead code left
  behind without a documented reason (and a TODO for cleanup).

- **Best practices.** Proper error handling with specific exception types.
  Consistent formatting matching the existing codebase. Meaningful docstrings
  on all public functions. DRY principles. Separation of concerns. Type hints
  on function signatures. Import ordering (stdlib, third-party, local).

- **Preserve existing code.** Do not modify, reformat, or delete existing
  docstrings, comments, or imports that are unrelated to your changes. Your
  diff should be minimal and targeted.

- **Latest Python conventions.** Use `from __future__ import annotations`
  for type hint forward references. Use `dataclass(frozen=True)` for
  immutable data. Use f-strings, not `.format()` or `%` formatting.

---

## AFTER COMPLETION

1. Run `python -m py_compile` on all changed Python files
2. Run the new test suite: `python -m pytest backend/tests/test_doc_constitution.py -v`
3. Update ROLLING_LOG.md with a session entry documenting what was done
4. Verify guard count: should be exactly 2 guards (both in health.py)
