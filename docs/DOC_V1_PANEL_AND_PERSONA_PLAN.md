# Doc V1 Panel And Persona Plan

Date: 2026-05-27

This is the next-session handoff for Doc, the System Health panel. It captures what is already built, why the current GUI feels like it is missing diagnostic mode, and the V1 boundary for making Doc the cabinet-wide diagnostic authority without turning him into an unsafe repair bot.

## V1 Scope Decision

Doc V1 is the cross-cabinet diagnostician. He owns system-level health, runtime telemetry, dependency status, alert triage, process visibility, hardware visibility, and routing the customer to the correct specialist Gem.

Doc V1 should be mostly read-only. The safe write surface is limited to state/audit actions such as dismissing alerts or recording an optimization review request. Actual config repair belongs to the owning Gem unless Doc has a verified, typed capability with preview/apply/restore semantics.

Doc should answer the cabinet-level question:

- "What is wrong?"
- "Is the system healthy?"
- "Why is Arcade Assistant acting broken?"
- "Which Gem should fix this?"

## Current GUI Audit

Primary mounted panel:

- `frontend/src/panels/system-health/SystemHealthPanel.jsx`
- Mounted for `agent=health`, `agent=system-health`, `agent=doc`, `agent=diagnostics`, and `agent=diag`

Visible surface:

- System Health header
- Refresh Data button
- Ask Doc chat drawer
- status cards for Gateway/Backend, Configured Root, Manifest, LaunchBox, Plugin Bridge, Emulator Paths, ROM Folders, BIOS
- Doc's Quick Diagnosis banner
- Performance tab
- Processes tab
- Hardware tab
- Alerts tab
- alert dismiss buttons
- "Record Optimization Request" state action

Important diagnostic-mode finding:

- The panel sets `DOC_PERSONA.diagPermanent = true`.
- `EngineeringBaySidebar` honors that and forces the sidebar into diagnostic mode.
- Because `diagPermanent` is true, the normal Diagnostic Mode toggle is intentionally hidden.
- The only visible clue is a mode pill inside the chat drawer and the subtitle "diagnostic mode always on."

So the user is right: diagnostic mode exists functionally, but the GUI does not make it obvious. Doc needs a visible first-class diagnostic surface, not just an "Ask Doc" drawer.

Unused or disconnected GUI pieces:

- `DocVoiceControls.jsx` exists but is not mounted by `SystemHealthPanel.jsx`.
- The shared Engineering Bay sidebar handles voice via its generic path instead.
- `DiagnosticsPanel.jsx` is a small recent-launches panel and is not the canonical Doc panel.
- `frontend/src/components/SystemHealth.jsx` is legacy and separate from the current panel.

## Built Backend Surface

Main routes:

- Gateway proxy: `/api/local/health/*` routes through `gateway/routes/healthProxy.js`.
- FastAPI health routes: `/health/*`.
- Doc chat: `/api/local/doc/chat`.
- Doc diagnostics contract: `/api/doc/bio`, `/api/doc/vitals`, `/api/doc/alerts`, `/api/doc/processes`, `/api/doc/ws/events`.
- System routes: `/api/system/*` and `/api/local/system/*`.

Built capabilities:

- health summary and dependency checks
- gateway/backend connectivity readout
- configured root, manifest, LaunchBox, plugin, emulator path, ROM folder, and BIOS checks
- CPU, memory, disk, network placeholder, FPS placeholder, latency placeholder
- performance timeseries storage in app state
- process listing grouped into gaming, assistant, and system
- hardware collection through USB/device inventory paths
- dynamic alerts for high CPU, high memory, and hardware/backend issues
- alert dismiss with state write and change logging
- alert history
- optimization review request logging
- unified `/health/diagnose` endpoint that aggregates several panel statuses
- separate `/api/doc/*` vitals/bio/process/alert contract with WebSocket event support
- Doc chat service with forced diagnosis mode at the backend

Current tests:

- `backend/tests/test_doc_diagnostics.py` covers parts of `/api/doc/vitals` and `/api/doc/bio`.
- I did not find focused tests for `/health/summary`, `/health/diagnose`, alert dismiss, optimize request, gateway proxy, or the mounted frontend panel.

## Built Versus Needed Summary

| Panel promise | Built today | Needed for V1 |
| --- | --- | --- |
| Show cabinet health | Status cards and quick diagnosis are built. | Make "What is wrong?" the main visible action and explain what Doc can and cannot fix. |
| Diagnostic mode | Forced in sidebar via `diagPermanent`. | Add visible top-level diagnostic affordance; do not hide the state only inside chat. |
| Performance telemetry | CPU, memory, disk, samples, process list exist. | Label FPS/latency/network as unavailable unless real probes exist. |
| Dependency checks | Root, manifest, LaunchBox, plugin, emulators, ROMs, BIOS checks exist. | Add source timestamps and confidence/state so old data is not mistaken for live truth. |
| Hardware health | Hardware tab and `/api/doc/bio` exist. | Reconcile `/health/hardware` and `/api/doc/bio` into one visible hardware truth model. |
| Alerts | Active/history/dismiss exist. | Add severity rules, suppress noisy repeats, and require a reason for customer-facing dismiss if needed. |
| Optimize action | Request logging exists. | Keep as "record review request" only; do not imply automatic cleanup. |
| Cross-panel diagnosis | `/health/diagnose` exists. | Wire it into the GUI and persona as Doc's primary triage endpoint. |
| Voice | Generic sidebar voice works; Doc-specific voice control exists unused. | Decide one voice path. Use the shared sidebar unless DocVoiceControls is deliberately integrated. |
| AI repair | Prompt forbids invented repair endpoints. | Add deterministic constitution, routing templates, and a typed capability registry. |

## Critical Architecture Findings

### 1. Doc Has Diagnostic Mode, But Not A Diagnostic UX

The code says Doc is always in diagnosis mode, but customers only see "Ask Doc." For Doc, the top of the panel should make the diagnostic workflow explicit.

Recommendation:

- Rename the primary chat button to "Ask Doc (DIAG)" or "Run Diagnosis."
- Add a first-class "What's wrong?" button that calls `/api/local/health/diagnose` through the gateway.
- Keep the drawer for follow-up conversation.
- Show a fixed diagnostic status strip: `DIAG ACTIVE`, last telemetry refresh, last full diagnosis, active alert count.

### 2. There Are Two Health API Families

The panel uses `/api/local/health/*` through the gateway. FastAPI owns `/health/*`. Separately, `/api/doc/*` exposes Doc Pulse vitals.

Recommendation:

- Keep `/api/local/health/*` as the frontend contract.
- Treat `/health/*` as the FastAPI internal contract.
- Decide whether `/api/doc/*` is V2 pulse/streaming or promote it into V1. Do not leave it as a parallel health truth that the GUI ignores.

### 3. Doc Must Route Repairs, Not Own Them

Doc sees cross-panel symptoms, but most fixes belong elsewhere:

- Controller inputs: Chuck
- emulator/gamepad config: Wiz
- LaunchBox routing and metadata: LoRa
- LED output: Blinky
- light guns: Gunner
- voice identity, microphone, TTS consent: Vicky
- scores/tournaments: Sam

Doc can say what is wrong and package the handoff. He should not edit those domains unless a narrow Doc-owned capability exists.

### 4. Old Audit Docs Overstate Readiness

`docs/PANEL_DIAGNOSTIC_AUDIT.md` says all panels can preview/apply fixes and that Doc health is ready. The current code is more honest:

- Doc can read a lot.
- Doc can dismiss alerts and record an optimization request.
- Doc does not have verified production repair endpoints.
- That is the correct safety posture for V1.

## V1 Implementation Plan

### Phase 1: Make Diagnostic Mode Visible

Goal: Doc feels like the cabinet diagnostic console immediately.

Work:

- Add a visible top-level `DIAG ACTIVE` status chip in the header.
- Rename `Ask Doc` to `Ask Doc (DIAG)` or add a separate `Run Diagnosis` button.
- Add a "What's wrong?" CTA that calls the unified diagnosis endpoint.
- Display last full-diagnosis timestamp and result.
- Keep diagnostic mode forced; do not add a toggle that suggests Doc can be non-diagnostic.

Acceptance:

- A customer can open Doc and immediately understand that Doc is already diagnosing.
- The panel can answer "what is wrong?" without requiring free-form chat first.

### Phase 2: Consolidate Health Truth

Goal: one frontend truth model for cabinet health.

Work:

- Keep `/api/local/health/*` as the panel contract.
- Add gateway proxy for `/health/diagnose` if missing, exposed as `/api/local/health/diagnose`.
- Decide how `/api/doc/bio` and `/api/doc/vitals` contribute to `/api/local/health/hardware` and `/performance`.
- Add per-section timestamps and source labels.
- Mark unavailable telemetry explicitly instead of rendering it as a normal zero/blank.

Acceptance:

- Hardware status, process status, dependency status, and alerts all show freshness.
- `/api/doc/*` does not conflict with `/api/local/health/*`.

### Phase 3: Cross-Panel Triage And Handoff

Goal: Doc identifies the owning Gem and prepares context.

Work:

- Define a Doc handoff payload compatible with the Wiz/Gunner/Blinky shape.
- On "repair" intent, Doc routes to the owner with a short explanation and current evidence.
- Do not generate repair action blocks for other panels.
- Add a visible handoff chip area after diagnosis: Chuck, Wiz, LoRa, Blinky, Gunner, Vicky, Sam.

Acceptance:

- "My controller is not working" routes to Chuck with USB/hardware evidence.
- "RetroArch controls are wrong" routes to Wiz with emulator/config evidence.
- "LaunchBox cannot start games" routes to LoRa with plugin/root evidence.
- The receiving panel does not need to restart intake once handoff is implemented.

### Phase 4: Doc Capability Constitution

Goal: deterministic Doc behavior across chat, voice, master-prep, and customer modes.

Work:

- Add template resolver keyed by `{situation}.{mode}.{sessionAudience}`.
- Mode remains diagnostic by default; chat is the only place for any state-changing action confirmation.
- Voice stays short and read-only except allowed state actions if explicitly confirmed in chat.
- Backend rejects any unregistered persistent repair action from Doc.
- Suppress play-by-play narration.
- Add routing templates for every other Gem.

Acceptance:

- Doc never invents repair endpoints.
- Doc says "I can diagnose that, but the fix belongs to X" consistently.
- Customer mode is concise; master-prep mode includes more system evidence.

### Phase 5: Safe Action Registry

Goal: separate read, state, and repair semantics.

Suggested capability IDs:

- `doc.health_summary_read`
- `doc.full_diagnosis_read`
- `doc.performance_read`
- `doc.processes_read`
- `doc.hardware_read`
- `doc.alerts_read`
- `doc.alert_dismiss`
- `doc.optimize_review_request`
- `doc.system_identity_read`
- `doc.handoff_prepare`

Registry classes:

- `readable`: summary, diagnose, performance, processes, hardware, alerts, identity
- `state`: alert dismiss, optimization review request, handoff package creation
- `writable`: none for V1 unless a narrow Doc-owned repair is explicitly designed
- `route_only`: all panel-owned config repairs

Persistent repair writes should not be added to Doc V1. If added later, they must use preview/apply/restore with backend-owned writes, sanctioned paths, backup, validation, and logs.

## Persona Plan

Doc's V1 lane:

- diagnose cabinet-wide health
- name the most important current problem first
- distinguish live evidence from unavailable telemetry
- route fixes to the owner Gem
- avoid claiming cleanup, repair, or optimization happened unless an endpoint actually did it

Doc should not be theatrical. Calm, clinical, direct.

Required templates:

Capability discovery:

- "I diagnose cabinet health: backend, gateway, storage, manifest, LaunchBox, emulator paths, ROM folders, BIOS, performance, processes, hardware, and alerts."

All healthy:

- "The cabinet looks stable. I do not see active alerts or dependency failures in the current telemetry."

Degraded system:

- "The cabinet is degraded. The main issue is {issue}. The owning Gem is {owner}."

Critical system:

- "This needs attention before play. {issue} is critical, and the next safe step is {step}."

Unavailable telemetry:

- "I cannot read {source} right now, so I will not guess. The visible evidence is {evidence}."

Repair request for another Gem:

- "I can diagnose it, but {owner} owns the fix. I will package the current evidence for handoff."

Optimize request:

- "I recorded an optimization review request. No cleanup or hardware changes were performed."

Voice diagnosis:

- "Doc is in diagnostic mode. The main finding is {issue}."

Backend rejected repair:

- "That repair is not a verified Doc action. I can route it to {owner} with the current diagnosis."

## Test Plan

Keep existing Doc diagnostics tests and add:

- backend route tests for `/health/summary`, `/health/performance`, `/health/processes`, `/health/hardware`, `/health/alerts/active`, `/health/alerts/history`
- backend tests for `/health/diagnose` status aggregation and issue ownership
- gateway proxy tests for `/api/local/health/*`, including `/diagnose`
- backend tests for alert dismiss requiring `x-panel=doc`, `x-scope=state`, and `x-device-id`
- backend tests for optimize request proving it only logs/queues review and does not mutate system config
- frontend tests for the visible `DIAG ACTIVE` state
- frontend tests for "What's wrong?" rendering diagnosis results
- frontend tests for unavailable telemetry labels
- frontend tests for active alert dismissal and history refresh
- prompt tests for no invented repair endpoints
- prompt tests for routing to every owner Gem
- prompt tests for customer/master-prep template variants and short voice responses

Manual acceptance:

- open Doc and immediately see diagnostic mode is active
- click "What's wrong?" and get a full cabinet triage
- unplug/disable a dependency and see the affected card degrade
- dismiss an alert and verify it moves to history
- record an optimization request and verify no cleanup claim is made
- ask Doc to fix a controller issue and verify Chuck routing
- ask Doc to fix emulator controls and verify Wiz routing

## Deferred To V2

- automatic cleanup
- service restart actions
- driver installation or repair
- disk cleanup
- config repair outside Doc-owned state files
- scheduled background health monitors
- fleet/cloud health remediation
- real-time Doc Pulse WebSocket UI unless `/api/doc/ws/events` is promoted
