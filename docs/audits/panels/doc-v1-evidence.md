# Doc (System Health) V1 Safety Package - Evidence Pack

Date: 2026-05-30
Branch: codex/2026-04-23-baseline
Scope: V1 = voice-write safety infrastructure ONLY. No router consolidation, no
/diagnose tab, no disk thresholds, no dual-AI-backend fix, no UI redesign, no
wiring of orphaned endpoints (all deferred to V2; see
docs/audits/panels/system-health-doc.md).

This pack documents the V1 safety work for the Doc persona, which spans two HTTP
routers (doc_diagnostics.py and health.py), the health gateway proxy, and the
SystemHealthPanel frontend.
Doc is panel 9 of 9 - the final panel in the V1 sweep. Every path below was
verified against the live tree on W:\Arcade Assistant Master Build\Arcade
Assistant Local (not the handed-in spec, which contained stale paths and sizes -
see "Spec deviations" at the end).

---

## 1. Endpoint inventory (both routers)

### doc_diagnostics.py (backend/routers/doc_diagnostics.py, 647 lines, mounted at /api/doc)

The router is created with an empty prefix; the app mounts it at /api/doc, so the
contract paths are /api/doc/*.

| Method | Path                 | Handler             | Line | Persists? | Tier       |
|--------|----------------------|---------------------|-----:|-----------|------------|
| GET    | /bio                 | get_bio             | 525  | No        | readable   |
| GET    | /vitals              | get_vitals          | 538  | No        | readable   |
| GET    | /alerts              | get_alerts          | 580  | No        | readable   |
| GET    | /processes           | get_processes       | 616  | No        | readable   |
| WS     | /ws/events           | doc_event_stream    | 621  | -         | route_only |

The handler bodies are short helpers around system_health.health_service and
scan_hardware_bio. There are ZERO HTTP write endpoints in this router. A code
comment before the route block records that the absence of voice-write guards is
intentional.

### health.py (backend/routers/health.py, 826 lines, mounted at /health and proxied by gateway /api/local/health)

| Method | Path                          | Handler                       | Line | Persists? | Tier       |
|--------|-------------------------------|-------------------------------|-----:|-----------|------------|
| GET    | "" (root)                     | health_check                  | 598  | No        | readable   |
| GET    | /summary                      | health_summary                | 608  | No        | readable   |
| GET    | /performance                  | health_performance            | 615  | No        | readable   |
| GET    | /performance/timeseries       | health_performance_timeseries | 620  | No        | readable   |
| GET    | /processes                    | health_processes              | 625  | No        | readable   |
| GET    | /hardware                     | health_hardware               | 630  | No        | readable   |
| GET    | /alerts/active                | health_alerts_active          | 635  | No        | readable   |
| GET    | /alerts/history               | health_alerts_history         | 649  | No        | readable   |
| POST   | /alerts/{alert_id}/dismiss    | dismiss_alert                 | 655  | Yes       | writable   |
| POST   | /actions/optimize             | optimize_action               | 666  | Yes       | writable   |
| GET    | /diagnose                     | diagnose_all                  | 682  | No        | readable   |

Both write endpoints already call the local helper `_require_mutation_headers`
(health.py:80), which requires `x-scope=state`, an `x-device-id`, and
`x-panel=doc` before any mutation.

---

## 2. Voice-write guard matrix

Guard mechanism: `from backend.services.controller_shared import
reject_voice_write`, called immediately AFTER the existing
`_require_mutation_headers(request)` check on each persistent-write route.
`reject_voice_write(request, action)` reads the `x-turn-mode` header (fail-open
to chat) and raises HTTP 403 when the turn is voice. This is the same shared
helper used by Chuck, LoRa, Console Wizard, Dewey, and Gunner.

| Endpoint                                   | Guarded | Action string       | Reason |
|--------------------------------------------|---------|---------------------|--------|
| health POST /alerts/{alert_id}/dismiss     | YES     | doc.alert_dismiss   | Writes a dismissal to the alert store |
| health POST /actions/optimize              | YES     | doc.optimize        | Queues an optimize action (logs to changes.jsonl) |
| health GET "" /summary /performance ...    | no      | -                   | Reads; voice-allowed |
| health GET /alerts/active /alerts/history  | no      | -                   | Reads; voice-allowed |
| health GET /diagnose                       | no      | -                   | Read (cross-panel aggregator); voice-allowed |
| doc GET /bio /vitals /alerts /processes    | no      | -                   | Reads; voice-allowed |
| doc WS /ws/events                          | no      | -                   | route_only WebSocket; not an HTTP write |

Totals: exactly 2 endpoints guarded, both in health.py. doc_diagnostics.py has
zero write endpoints, so it receives NO guards by design (documented here so the
absence is not read as an oversight). The WebSocket is route_only and not a
voice write.

The import was added to health.py because, contrary to the spec, health.py did
NOT previously import reject_voice_write and defines `_require_mutation_headers`
locally rather than importing it from controller_shared.
`gateway/routes/healthProxy.js` now forwards `x-turn-mode` with a `chat` default
so the backend guard sees voice/chat provenance on proxied health writes.

---

## 3. Constitution capability registry snapshot

File: backend/services/doc_constitution.py (3-tier: readable / writable /
route_only; no ephemeral, no session). Mirrors gunner_constitution.py and
lora_constitution.py exactly (DocCapabilityFault, normalize_mode,
_read_actions/_writable_actions, _capability, DOC_CAPABILITY_REGISTRY +
CAPABILITY_REGISTRY alias, capability_tier_summary, enforce_capability_action,
reject_voice_write, capability_registry_for_prompt).

readable (13):  doc.bio, doc.vitals, doc.alerts, doc.processes,
                doc.health_check, doc.health_summary, doc.performance,
                doc.performance_timeseries, doc.health_processes, doc.hardware,
                doc.alerts_active, doc.alerts_history, doc.diagnose
writable (2):   doc.alert_dismiss, doc.optimize
route_only (9): doc.events_ws (the /api/doc/ws/events WebSocket) + 8
                cross-persona handoff lanes (Chuck, Wiz, LoRa, Blinky, Vicky,
                Gunner, Sam, Dewey)

Total registry entries: 24. The registry maps capabilities to endpoints across
BOTH routers in each capability's targetHint.

Voice rule (capability_registry_for_prompt / reject_voice_write):
- chat:  may read every health metric, alert, process, and diagnostic, and
         perform confirmed alert-dismiss and optimize actions.
- voice: read all vitals, alerts, processes, and diagnostics. Dismissing alerts
         and triggering optimization must switch to chat.

Each writable capability owns only its real write verb (`dismiss` for
doc.alert_dismiss, `optimize` for doc.optimize). Both verbs are chat-only with
requiresConfirmation. Unlike Gunner/LoRa there is no voice-allowed "preview"
action, because Doc's two writes have no preview endpoint.

---

## 4. onCapabilityAction (Task 3): N/A - documented

Determination: N/A for Doc, even more clearly than for Gunner.

- Doc's prompt (prompts/doc.prompt) is explicitly READ-ONLY. Its ACTION POLICY
  states "Doc currently has no verified production repair endpoint" and "Do not
  invent repair endpoints or emit action blocks for system fixes." Doc therefore
  never emits a capability-action block for the sidebar to dispatch.
- EngineeringBaySidebar only invokes `onCapabilityAction` for typed capability
  action blocks emitted by personas that DO write through the sidebar (Chuck,
  Console Wizard, Vicky, Blinky). This mirrors the Gunner V1 finding
  (gunner-v1-evidence.md section 5).
- SystemHealthPanel.jsx mounts the sidebar (around line 918) with only
  `persona={DOC_PERSONA}` and `contextAssembler={docContextAssembler}`. No
  `onCapabilityAction` is needed; a documenting comment was added at the mount so
  the absence is intentional and auditable.
- The backend stays authoritative regardless: the only two Doc writes are
  hard-guarded by reject_voice_write in health.py (section 2).

V2: if Doc is ever given a verified repair endpoint and its prompt is upgraded to
emit `doc_capability_action` blocks, wire `onCapabilityAction` to a Doc
dispatcher following the Chuck/Wiz pattern.

---

## 5. Prompt enrichment (Task 4)

prompts/doc.prompt: inserted a VOICE SAFETY block immediately after the existing
CAPABILITIES section (after the GUIDE line, before ACTION POLICY). No existing
content was rewritten:

    VOICE SAFETY: Voice commands can read all system vitals, alerts, processes,
    and diagnostic information. Voice CANNOT dismiss alerts or trigger system
    optimization actions. These require panel UI interaction.

---

## 6. V2 deferred items (TODO(panel-v2) markers)

The nine deferred items from the audit (Issues #2-#10), with the live file each
TODO marker targets:

1. Wire /api/local/health/diagnose into a "System-Wide Status" tab (Issue #2) -
   `SystemHealthPanel.jsx:562`.
2. Add disk-full alerting threshold at 85/90/95% (Issue #3) -
   `backend/services/system_health.py:384`.
3. Surface Supabase health in dependency cards (Issue #4) -
   `backend/routers/health.py:185`.
4. Scope /health/diagnose and /doc/vitals endpoints (Issue #5) -
   `backend/routers/health.py:678` and `backend/routers/doc_diagnostics.py:534`.
5. Fix heartbeat IP from 127.0.0.1 to real IP (Issue #6) -
   `backend/services/heartbeat.py:33`.
6. Consolidate dual Doc AI backends (Issue #7) -
   `backend/routers/doc.py:16`.
7. Add proactive push alerts for threshold crossings (Issue #8) -
   `backend/routers/doc_diagnostics.py:95`.
8. Display LaunchBox plugin URL in dependency cards (Issue #9) -
   `SystemHealthPanel.jsx:1158`.
9. Enrich docContextAssembler with live telemetry (Issue #10) -
   `frontend/src/panels/system-health/docContextAssembler.js:36`.

All markers are documentation-only comments; no functional change.

---

## 7. Tests (Task 7)

File: backend/tests/test_doc_constitution.py, modeled on
test_gunner_constitution.py. Coverage:
- Registry shape: alias identity, owned tiers == {readable, writable,
  route_only}, no ephemeral/session tier, key==capabilityId, required fields.
- Voice rules: all readable actions allowed by voice; all writable write actions
  chat-only.
- Tier summary: membership and exact counts (readable 13, writable 2,
  route_only 9; total == len(registry)).
- reject_voice_write helper: blocks voice, allows chat, missing mode fails open.
- enforce_capability_action: voice rejects dismiss/optimize; voice allows reads;
  chat allows the matching write; writable capabilities reject the other write
  verb; readable rejects writes; route_only WS and handoff reject writes; unknown
  capability raises; unknown action raises; whitespace/case hygiene.
- Prompt view: exposes modeRules + capabilities; JSON-serializable.

---

## 8. Spec deviations (verified against live code)

1. doc_diagnostics.py size. Spec said 637 lines; the live file is 647 lines with
   4 GET reads and 1 WebSocket. No write endpoints. The pre-audit's "GET /bio,
   /vitals, /alerts, /processes, WS /ws/events" inventory is correct; the line
   count and per-endpoint line references in the spec are stale.

2. health.py size and imports. Spec said ~332 lines locally / ~1200 on W:; the
   live file is 826 lines. health.py defines `_require_mutation_headers` locally
   (line 80) and did NOT previously import reject_voice_write. The V1 work adds
   the `from backend.services.controller_shared import reject_voice_write` import
   plus the two guard calls.

3. Router exposure. app.py mounts `doc_diagnostics.py` at `/api/doc` only; the
   `/api/local/doc` prefix belongs to the Doc chat router. app.py mounts
   `health.py` at `/health`; `gateway/routes/healthProxy.js` exposes the
   frontend contract at `/api/local/health/*`.

4. Constitution location. Spec Task 1 asked for backend/services/
   doc_constitution.py "flat in services/", which matches the live layout (all
   six existing constitutions - chuck, sam, lora, blinky, wiz, gunner - are flat
   in backend/services/). Created at backend/services/doc_constitution.py.

5. Constitution API shape. The spec's Task 1/Task 7 described an is_voice /
   tier-count API. The live gunner/lora/sam/chuck/blinky/wiz constitutions all
   use a mode-string ("chat"/"voice") dict-based API (access/actions/modeAllowed,
   a <Persona>CapabilityFault, reject_voice_write(mode, action),
   enforce_capability_action(*, capability_id, action, mode),
   capability_tier_summary -> Dict[str, List[str]]). To follow the EXACT same
   formula as the other panels and keep the series consistent and auditable,
   doc_constitution.py uses the live shape. The spec's required exports
   (reject_voice_write, enforce_capability_action, capability_tier_summary,
   capability_registry_for_prompt, CAPABILITY_REGISTRY) are all present; tier
   counts are obtained via len() of the per-tier id lists.

6. doc.prompt content. The spec's Task 4 anchor ("after the existing
   CAPABILITIES section around line 32" / a "RESPONSE STYLE" section) did not
   match the live prompt, which has CAPABILITIES at line 37 and ACTION POLICY at
   line 45 and no RESPONSE STYLE section. The VOICE SAFETY block was inserted
   after CAPABILITIES (before ACTION POLICY) as intended.

7. Read reliability on W:. Several Read/Grep calls against the W: network drive
   returned transiently empty or partial output during this session; every fact
   in this pack was re-verified with a second tool (grep + PowerShell
   Select-String) before being recorded.

---

## 9. Clone-readiness Task 0 addendum (2026-07-04)

Task 0 kept the existing Doc constitution, prompt, health writes, and evidence
shape intact while hardening clone startup behavior. `doc_service.py` no longer
requires `AA_DRIVE_ROOT` at import time; it loads the repo prompt first and only
adds the drive-root prompt candidate when the root is configured. Doc dependency
checks in `health.py` now expose runtime-relative labels for cabinet paths when
a drive root is reachable, so health payloads do not leak a builder-specific
absolute root. The existing VOICE SAFETY block in `prompts/doc.prompt` already
matched the requested rule and was not duplicated. Verification passed:
`python -m py_compile backend/services/doc_service.py backend/routers/health.py backend/tests/test_doc_constitution.py`
and `python -m pytest backend/tests/test_doc_constitution.py -v` (36 passed,
23 existing Pydantic deprecation warnings).

## 10. Golden Drive Seal Execution - Doc Focus (2026-07-04 verification on test copy)

Golden Drive Seal Execution Started on Test Copy. Doc verified. All panels duplication-ready check.

**Test copy:** W:\Arcade Assistant Master Build\Arcade Assistant Local (chore/golden-prep-2026-06, pre-dirty tree, source of truth for this seal run; C: AI-Hub NOT used).

**Drive root mental model:** AA_DRIVE_ROOT resolves via backend/constants/drive_root.py:get_drive_root() to the cabinet root (parent of Arcade Assistant Local/ in this layout). clean_for_clone.bat derives SEAL_DRIVE_ROOT from parent of script. relativize_runtime_path() + resolve_runtime_path() produce safe relative labels (e.g. under LaunchBox/, Emulators/, bare relative). No literal <AA_DRIVE_ROOT or builder absolutes leak in Doc telemetry.

**Preps performed (read-only until clear):**
- All key reads via absolute W: paths + powershell + python -c + git show (master) + grep limited to Doc scope.
- First-boot exercise (unset/set AA_DRIVE_ROOT, import drive_root + doc_constitution + health, load caps, constitution checks).
- clean_for_clone.bat simulation (echo N cancel path + target listing; no deletes executed).
- Doc exercised: constitution registry (26 caps, 2 writable), enforce_capability_action voice-reject, health router guards, prompt, panel tabs (hardware/alerts/diagnose/chat), relative paths.

**Gates summary in final report below.**

NotebookLM handoff paragraph appended at session end (user to `nlm note create`).

(End of 2026-07-04 golden seal addendum)
