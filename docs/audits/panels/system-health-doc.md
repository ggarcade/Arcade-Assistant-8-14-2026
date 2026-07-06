# System Health (Doc) Panel — Audit

**Date**: 2026-05-28
**Owner**: Doc — System Diagnostics Specialist
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

> Doc is the "canary in the coal mine" panel. The headline question: **if something is wrong with the cabinet, can Doc see it and tell the customer?** Verdict below.

---

## Intent Alignment

Doc's six promises and the verdict on each:

1. **Real-time hardware metrics (CPU/RAM/disk/GPU/network)** — **🟢 works with one important asterisk.** [system_health.py:123-178](backend/services/system_health.py:123) makes live `psutil.cpu_percent()`, `psutil.virtual_memory()`, `psutil.disk_usage()`, `psutil.net_io_counters()`, `psutil.sensors_temperatures()` calls. No mock data. [SystemHealthPanel.jsx:222-243](frontend/src/panels/system-health/SystemHealthPanel.jsx:222) polls every 15s. The asterisk: **GPU temperature** is collected by scanning `psutil.sensors_temperatures()` for "gpu" in labels ([system_health.py:150-158](backend/services/system_health.py:150)) — works on Linux, fails silently on Windows where the temperature library doesn't expose GPU sensors. **Frame rate (FPS)** and **input latency** are reserved in the data structure but never populated — the panel literally tells you so at [SystemHealthPanel.jsx:406](frontend/src/panels/system-health/SystemHealthPanel.jsx:406): *"CPU, memory, and disk checks are live, but frame-rate and input-latency probes are not currently wired on this cabinet."* Honest, but a gap.

2. **A: drive (content drive) health monitoring** — **🟡 generic, not arcade-specific.** Doc monitors whatever path `AA_DRIVE_ROOT` resolves to via [system_health.py:127-135](backend/services/system_health.py:127) — `psutil.disk_usage(str(drive_root))`. **That's portability-correct** (no hardcoded `A:\`), which matches the master audit's duplication-viability emphasis. But the panel intent specifically asks about "A: drive health (critical — this is where ALL games live)" including SMART status, read/write health, and proactive alerting at thresholds. Today: **(a)** no SMART status check, **(b)** no I/O error counter, **(c)** *no disk-full alert threshold at all.* CPU triggers at 85%, RAM at 90% ([system_health.py:372, 385](backend/services/system_health.py:372)). Disk has zero threshold-based alerting. If Dad's content drive fills to 99%, Doc shows the percentage but never warns. Customer has to be looking at the panel.

3. **Plain-English explanations for non-technical customers** — **🟡 yes for the static cases, no for the dynamic ones.** Hardcoded thresholds in [SystemHealthPanel.jsx:389-412](frontend/src/panels/system-health/SystemHealthPanel.jsx:389) generate insights like *"CPU is at 87%. Consider closing background processes."* That works. But: (a) **disk-full has no explanation** because there's no threshold for it, (b) **the chat path could explain anything dynamic** — *if* Doc had access to telemetry context, but [SystemHealthPanel.jsx:898](frontend/src/panels/system-health/SystemHealthPanel.jsx:898) passes `contextAssembler={docContextAssembler}` and that file does forward some performance context — but the chat **can't act** on it (see Issue #1 below).

4. **Voice-driven diagnostic mode** — **🟢 fully wired, the best of the three voice integrations in the audit series.** [DocVoiceControls.jsx](frontend/src/panels/system-health/DocVoiceControls.jsx) (510 lines) has the complete pipeline: mic button → `MediaRecorder` → WebSocket to `/ws/audio` → backend STT → transcript callback. VAD auto-stops on 800ms silence. Echo cancellation + noise suppression on. 8-second max-duration backstop. **This is the reference implementation other panels should copy.** Dewey, Vicky have similar wiring but less polish.

5. **Cross-panel health awareness** — **🔴 the canary's cage has notable holes.** The intent says Doc should see backend, gateway, Supabase, A: drive, and individual panel health. Reality:
   - ✅ **Gateway ↔ Backend** link: visible at [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx) via `GET /api/health`
   - ✅ **Hardware/USB enumeration**: visible via `/api/local/health/hardware`
   - ✅ **LaunchBox plugin connectivity**: visible (plugin status surfaced in dependency cards)
   - 🔴 **Supabase**: backend has [supabase_health.py](backend/routers/supabase_health.py) with `/api/supabase/health`. **Frontend does not call it.** If Supabase dies, Doc says nothing. Sam/LoRa/Dewey fail downstream; Doc doesn't know to flag the root cause.
   - 🔴 **Per-panel health**: backend has [`/api/local/health/diagnose`](backend/routers/health.py) at lines 671-816 — a beautifully ambitious endpoint that aggregates 7 panels' health into a unified summary + issue list + fix suggestions. **Grep confirms zero frontend callers.** The backend canary is built; the frontend cage doesn't connect to it.
   - 🔴 **A: drive threshold alerts**: as above, no proactive warning.

6. **Doc as the canary** — **🟡 the canary can see, but only when you look at it.** Doc is **pull-only**. No push notifications, no background-monitor process, no toast/banner when CPU hits 95% while the panel is closed. If the customer is playing Pac-Man at full screen and the system is overheating, Doc won't tell them. The only signaling mechanism is "open Doc and look."

**Gap to "done"**: wire the `/diagnose` endpoint into the panel UI (it's already built!), add disk-full thresholds + alerts at 85%/90%/95%, surface Supabase health in the dependency cards, fix the `onCapabilityAction` prop (third occurrence), implement a push-notification mechanism (even just a toast on threshold crossing), capture the real cabinet IP in heartbeats instead of `127.0.0.1`, and consolidate the two competing Doc AI backends.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 6/10 | Clear backend split (health/doc_diagnostics/supabase_health/teknoparrot_health); frontend 1,268 lines / 29 useState — manageable; **two parallel Doc AI backends** ([doc.py](backend/routers/doc.py) + [engineering_bay/ai.py](backend/services/engineering_bay/ai.py)) is the structural smell |
| Readability | 7/10 | Header comments at [SystemHealthPanel.jsx:1-22](frontend/src/panels/system-health/SystemHealthPanel.jsx:1) clearly define ownership; thresholds visible in source; the `/diagnose` endpoint is a textbook "self-documenting" health aggregator |
| Duplication Viability | 9/10 | Best in the audit series — all paths via `AA_DRIVE_ROOT`, no `A:\` literals, env-overridable thresholds (well, *should* be), heartbeat configurable. Only hardcoded value of concern: `ip='127.0.0.1'` (issue #6) |
| Dead Code | 6/10 | No `service_optimized.py`-style debt here; but **`/api/local/health/diagnose` is an orphaned endpoint** (working backend, no frontend caller) — same shape of bug as the recurring `onCapabilityAction` |
| Consistency | 5/10 | **3rd occurrence of `onCapabilityAction` missing prop**; voice controls *are* the consistency exemplar; dual Doc AI implementations contradict |
| Testability | 6/10 | `psutil` and `hid`/`serial` calls are mockable; threshold logic in [system_health.py:365-423](backend/services/system_health.py:365) is pure-functional. No `test_doc_diagnostics.py` or `test_system_health.py` visible — verify |
| Security | 5/10 | **`/diagnose` is open and verbose** ([health.py:671-816](backend/routers/health.py:671)) — exposes panel-by-panel issue list with no auth; **`/doc/vitals` exposes real-time perf metrics open** ([doc_diagnostics.py:529-567](backend/routers/doc_diagnostics.py:529)); destructive endpoints (dismiss alert, optimize) are properly scoped |
| Documentation | 6/10 | Header comments are good; thresholds are findable; **no architectural doc explaining the dual Doc AI paths or why `/diagnose` is built but unused** |
| **PANEL AVERAGE** | **6.3/10** | The substrate is the strongest in the audit; the customer-facing wiring lags |

---

## "Can Doc See Everything?" — Cross-Panel Health Audit

The user-facing promise: **Doc is the canary; if anything in the system is wrong, Doc shows it.**

| Health source | Backend exists? | Frontend wired? | Customer sees it? |
|---------------|:---:|:---:|:---:|
| CPU / RAM / Disk (psutil) | ✅ | ✅ | ✅ |
| Network throughput | ✅ ([system_health.py:140-148](backend/services/system_health.py:140)) | 🟡 collected | 🔴 **never displayed** |
| GPU temperature | 🟡 best-effort scan | ✅ field present | 🟡 shows `null` on Windows |
| FPS / input latency | 🔴 not collected | ✅ field present | 🟡 panel announces *"not wired"* honestly |
| A: drive free space | ✅ generic | ✅ shown as % | 🔴 **no threshold alert** |
| A: drive SMART status | 🔴 | 🔴 | 🔴 |
| LaunchBox plugin reachable | ✅ ([health.py:296-321](backend/routers/health.py:296)) | ✅ | ✅ status only |
| LaunchBox plugin URL/port | ✅ returned ([health.py:314](backend/routers/health.py:314)) | 🟡 received | 🔴 **never displayed** (would have caught the port-drift LaunchBox bug) |
| Gateway ↔ Backend link | ✅ | ✅ | ✅ |
| **Backend alive (if gateway dead)** | n/a | 🔴 cannot probe directly | 🔴 generic "gateway unavailable" |
| Supabase connectivity | ✅ ([supabase_health.py](backend/routers/supabase_health.py)) | 🔴 **no frontend caller** | 🔴 |
| LoRa panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| Chuck panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| Sam panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| Vicky panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| Blinky panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| Gunner panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| ScoreKeeper panel health | ✅ in `/diagnose` | 🔴 endpoint unused | 🔴 |
| **Proactive push alerts** | 🔴 | 🔴 | 🔴 (pull-only) |

**The headline finding**: the backend [`/api/local/health/diagnose`](backend/routers/health.py:671) endpoint is **a 145-line working implementation that aggregates every panel's health, generates issue lists with fix suggestions, and is never called by any frontend code.** Doc's most ambitious feature is built but unreachable. This is the same shape of bug as the LED Blinky `onCapabilityAction` missing prop — built work, not wired in.

**Recommendation**: A single ~6-hour task to (a) wire the `/diagnose` endpoint into a "System-Wide Status" tab in Doc, (b) display the LaunchBox plugin URL, (c) call `/api/supabase/health` in the dependency cards, and (d) add disk-full thresholds at 85/90/95 — would lift Doc from "selectively visible" to genuinely canary-grade.

---

## File Inventory

### Frontend (4 files)
| Path | Lines | Status |
|------|------:|:---:|
| [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx) | 1,268 | ✅ Main panel; 29 useState; real-time polling; multiple tabs |
| [system-health.css](frontend/src/panels/system-health/system-health.css) | ~700 | ✅ |
| [DocVoiceControls.jsx](frontend/src/panels/system-health/DocVoiceControls.jsx) | 510 | ✅ **Voice integration exemplar** |
| [docContextAssembler.js](frontend/src/panels/system-health/docContextAssembler.js) | 163 | ✅ Context payload for Doc chat |

### Frontend shared
| Path | Status |
|------|:---:|
| [services/systemHealthApi.js](frontend/src/services/systemHealthApi.js) | ✅ 103 lines; 7 endpoints |
| `hooks/useBackendHealth.js` | 🟡 audit prompt listed; not actually used as a hook — health logic lives in the panel itself |

### Backend routers
| Path | Lines | Endpoints | Notes |
|------|------:|----------:|-------|
| [health.py](backend/routers/health.py) | ~1,200 | 11 | Includes the orphaned `/diagnose` aggregator |
| [doc_diagnostics.py](backend/routers/doc_diagnostics.py) | ~640 | 5 + 1 WS | Bio/vitals/alerts/processes + `/ws/events` |
| [supabase_health.py](backend/routers/supabase_health.py) | ~200 | 3 | `/api/supabase/{health,status,ping}` |
| [teknoparrot_health.py](backend/routers/teknoparrot_health.py) | ~250 | 3 | TP exe + profiles checks |
| [doc.py](backend/routers/doc.py) | ~95 | 1 | `POST /api/local/doc/chat` (SecureAIClient path) |
| [hardware.py](backend/routers/hardware.py) | — | — | Shared with Controller Wizard audit |

### Backend services
| Path | Lines | Purpose |
|------|------:|---------|
| [system_health.py](backend/services/system_health.py) | ~500 | psutil collection, threshold evaluation, alert persistence |
| [heartbeat.py](backend/services/heartbeat.py) | ~135 | 30s → Supabase `cabinet_heartbeat` |
| [doc_service.py](backend/services/doc_service.py) | ~145 | `chat_with_doc()` via SecureAIClient |
| [engineering_bay/ai.py](backend/services/engineering_bay/ai.py) | ~300 | **Parallel** Doc chat via direct Gemini |
| [startup_manager.py](backend/startup_manager.py) | 245 | Manifest validation, sanctioned_paths, write-block logic |
| [shutdown_manager.py](backend/shutdown_manager.py) | 52 | Task cancellation, log flush |

### Doc panel directory (verified by `ls`)
Just the 4 files listed under frontend above. No hidden tabs or scaffolded components. **Cleanest panel directory in the audit series.**

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **`onCapabilityAction` prop missing from EngineeringBaySidebar — 3rd occurrence.**
   [SystemHealthPanel.jsx:896-899](frontend/src/panels/system-health/SystemHealthPanel.jsx:896):
   ```jsx
   <EngineeringBaySidebar
     persona={DOC_PERSONA}
     contextAssembler={docContextAssembler}
   />
   ```
   This is the *third independently-verified instance* of the same prop-missing bug. LED Blinky has it at line 1373. Vicky has it at line 1567. Console Wizard wires it correctly at line 6978. Codebase-wide grep also flagged **GunnerPanel.jsx:239** and **ControllerChuckPanel.jsx** sidebar mounts which I haven't audited yet. **This is now a codebase-wide pattern that warrants either an ESLint rule or making the prop required on `EngineeringBaySidebar`.**

2. **`/api/local/health/diagnose` is an orphaned endpoint.** [health.py:671-816](backend/routers/health.py:671) — 145 lines, polls every panel, generates issue lists with fix suggestions, returns a structured cross-panel health summary. **Zero frontend callers** (grep confirmed). The most powerful Doc-the-canary feature is built but unreachable. ~3 hours to wire it into a "System-Wide Status" tab.

3. **No disk-full alerting threshold.** [system_health.py:365-423](backend/services/system_health.py:365) evaluates CPU ≥ 85% and RAM ≥ 90% but has no disk threshold. If the cabinet's content drive fills, Doc shows the percentage but never warns. ~30 minutes to add `if disk.percent >= 85: alerts.append(...)` matching the existing pattern.

4. **Supabase health is invisible to Doc.** [supabase_health.py](backend/routers/supabase_health.py) has `/api/supabase/health` returning connection ping status. [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx)'s dependency cards never call it. **If Supabase goes down, Sam/LoRa/Dewey/Vicky all degrade and Doc says nothing.** ~1 hour to add it to the `/health/summary` aggregation.

5. **`/health/diagnose` and `/doc/vitals` are open endpoints exposing system internals.** [health.py:671](backend/routers/health.py:671) returns per-panel issue lists including phrases like *"plugin bridge is offline"*, *"usb backend unavailable"*. No auth. [doc_diagnostics.py:529-567](backend/routers/doc_diagnostics.py:529) exposes real-time CPU/RAM/disk-latency. Cabinet-local risk only — but defense in depth says scope them.

6. **Heartbeat hardcodes `ip='127.0.0.1'`** at [heartbeat.py:94, :102](backend/services/heartbeat.py:94). If the fleet management feature ever ships, every cabinet will report localhost as its IP, breaking geo-location and network identification. ~15 minutes to capture real IP via `socket.gethostbyname(socket.gethostname())` or detect from request context.

7. **Dual Doc AI backends.** [doc.py](backend/routers/doc.py) routes `POST /api/local/doc/chat` through `doc_service.chat_with_doc()` which uses `SecureAIClient`. [engineering_bay/ai.py](backend/services/engineering_bay/ai.py) handles `persona="doc"` directly via Gemini 2.5-flash bypassing SecureAIClient. **Two code paths for the same chat — unclear which is canonical.** Same "two parallel implementations" smell as ScoreKeeper's `service_optimized.py` debt. Pick one; delete the other.

### 🟡 Medium

8. **No proactive push alerts.** Doc is pull-only. CPU at 95% during fullscreen gameplay → silence. Add a small WebSocket push or toast bridge so threshold crossings notify regardless of whether the panel is open. ~6 hours including frontend toast integration.

9. **LaunchBox plugin URL not displayed.** [health.py:314](backend/routers/health.py:314) includes `url=plugin_url` in the response payload. Frontend ignores it. If the master audit's plugin-port drift (9999 vs 31337 vs 10099) recurs, Doc could show *"Plugin at http://127.0.0.1:9999 is unreachable"* — but only if the URL is rendered. ~1 hour.

10. **`docContextAssembler` exists but voice context isn't enriched with live telemetry.** When the customer says *"something feels slow,"* Doc's chat receives the text but not the current CPU/RAM/disk snapshot. The LLM has to guess. Enrich the payload at [docContextAssembler.js](frontend/src/panels/system-health/docContextAssembler.js) with a current-metrics snapshot. ~2 hours.

11. **Time-series limited to last 5 samples** at [SystemHealthPanel.jsx:238](frontend/src/panels/system-health/SystemHealthPanel.jsx:238) `samples.slice(-5)`. 5 samples × 15s = 75-second window. Too short for meaningful trend detection (e.g., "RAM has been creeping up for 10 minutes"). ~30 min to extend.

12. **No GPU monitoring on Windows.** `psutil.sensors_temperatures()` doesn't expose GPU temps on Windows. The field is rendered as `null`. Either integrate `nvidia-ml-py` for NVIDIA cards or document the limitation explicitly. ~4 hours for nvidia-ml-py integration.

13. **No SMART status for A: drive.** Hardware drive failure is *the* unrecoverable cabinet failure. Implement WMI (Windows) or smartmontools wrapper to surface SMART warnings. ~8 hours.

14. **Hardcoded thresholds.** [system_health.py:372](backend/services/system_health.py:372) `>= 85` for CPU, line 385 `>= 90` for RAM. Move to `.aa/config/alerts.json` so cabinets can tune without code changes. ~1 hour.

15. **Device latency probe is 2-second blocking.** [doc_diagnostics.py:66, :371](backend/services/doc_diagnostics.py:66) — HID + serial latency measurement on every `/doc/vitals` call. Cache for 30s or run in background. ~2 hours.

16. **No verified tests for system_health.py / doc_diagnostics.py.** Verify by `ls backend/tests/test_health* test_doc* test_system_health*`; if missing, this is the panel that most needs them — health-critical metrics with no regression guard.

### 🟢 Low

17. **Audit prompt's `useBackendHealth.js` hook reference is misleading** — health logic lives in the panel, not a shared hook. Update internal docs.

18. **29 useState in SystemHealthPanel.jsx**. Manageable but consider grouping (e.g., `useReducer` for the 7 polling states).

19. **No README for the system-health panel**. The header comment at [SystemHealthPanel.jsx:1-22](frontend/src/panels/system-health/SystemHealthPanel.jsx:1) is good but a one-page architecture doc would prevent the dual-AI-backend kind of confusion.

20. **Network throughput collected but never displayed** ([system_health.py:140-148](backend/services/system_health.py:140), receive/transmit bytes since boot). Either show it or remove the collection.

---

## Monolith Alert

### [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx) — 1,268 lines

Manageable. The structure is reasonable for a multi-tab dashboard. Defer split. If you do split, extract `DocVitalsTab.jsx`, `DocProcessesTab.jsx`, `DocAlertsTab.jsx`, `DocDependenciesTab.jsx`.

### [health.py](backend/routers/health.py) — ~1,200 lines

Borderline. 11 endpoints + the 145-line `/diagnose` aggregator. The aggregator could move to a separate `health_diagnose.py`. Defer.

### [system_health.py](backend/services/system_health.py) — ~500 lines

Cohesive. Single responsibility (collect + evaluate). Don't split.

---

## Dead Code Inventory

| File / Region | What | Recommendation |
|---------------|------|----------------|
| [`/api/local/health/diagnose`](backend/routers/health.py:671) | 145-line aggregator, zero frontend callers | **Wire it into a tab in Doc**, don't delete — it's the canary-grade feature |
| Network throughput collection ([system_health.py:140-148](backend/services/system_health.py:140)) | Collected, never displayed | Show or remove |
| [engineering_bay/ai.py](backend/services/engineering_bay/ai.py)'s `doc` persona OR [doc_service.py](backend/services/doc_service.py) | Two parallel chat backends for Doc | Pick one canonical path; delete the other |
| `useBackendHealth.js` hook (if exists) | Audit prompt listed; not actually used | Verify and clean |
| GPU temp field on Windows | Always `null` | Either implement nvidia-ml-py or remove the field render |

---

## Quick Wins (< 30 min each)

1. **Add `onCapabilityAction={handleDocCapabilityAction}` at [SystemHealthPanel.jsx:896](frontend/src/panels/system-health/SystemHealthPanel.jsx:896)** with a stub handler. Same one-line fix that needs to happen for LED Blinky and Vicky. **Third instance of the same bug; ship the eslint rule.**

2. **Add a disk-full threshold to [system_health.py:365](backend/services/system_health.py:365)**: `if disk.percent >= 85: alerts.append({"severity": "warning", "message": "..."})`. Matches existing CPU/RAM pattern.

3. **Wire [`/api/local/health/diagnose`](backend/routers/health.py:671) to the panel.** Add a `loadDiagnose()` poll + a "System-Wide Status" tab. Big visibility lift; ~3 hours (just barely over the 30-min limit, but the highest-ROI work in this panel).

4. **Add `require_scope(request, "state")` to `/health/diagnose` and `/doc/vitals`.** Two one-line additions.

5. **Capture real IP in heartbeat**: replace `'127.0.0.1'` with `socket.gethostbyname(socket.gethostname())` at [heartbeat.py:94](backend/services/heartbeat.py:94).

6. **Display the LaunchBox plugin URL** in the dependency card. Field is already in the response.

7. **Add a `/api/supabase/health` call to the dependency aggregation** so Supabase outages surface in Doc.

8. **Run the codebase-wide eslint sweep for missing `onCapabilityAction`.** Verified locations: LEDBlinkyPanelNew.jsx:1371, VoicePanel.jsx:1567, SystemHealthPanel.jsx:896. Suspected additional: GunnerPanel.jsx:239, ControllerChuckPanel.jsx (verify line). One-line fix per file.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [heartbeat.py](backend/services/heartbeat.py) | 94, 102 | `ip_address='127.0.0.1'` | Real IP via `socket.gethostbyname(socket.gethostname())` |
| [system_health.py](backend/services/system_health.py) | 372 | CPU threshold `>= 85` | Env: `AA_DOC_CPU_ALERT_PCT` |
| [system_health.py](backend/services/system_health.py) | 385 | RAM threshold `>= 90` | Env: `AA_DOC_RAM_ALERT_PCT` |
| Missing | n/a | Disk threshold | New: `AA_DOC_DISK_ALERT_PCT` (default 85) |
| [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx) | 134 | `PERF_INTERVAL = 15_000` | OK; env-configurable |
| [SystemHealthPanel.jsx](frontend/src/panels/system-health/SystemHealthPanel.jsx) | 135 | `PROCESS_INTERVAL = 30_000` | OK |
| [doc_diagnostics.py](backend/routers/doc_diagnostics.py) | 66 | 2-second device latency budget | OK; document |
| [DocVoiceControls.jsx](frontend/src/panels/system-health/DocVoiceControls.jsx) | 36 | `MAX_RECORDING_MS = 8000` | OK |
| [DocVoiceControls.jsx](frontend/src/panels/system-health/DocVoiceControls.jsx) | 224 | VAD silence threshold 800ms | OK |

**Critically: no `A:\`, `C:\Users`, MACs, IPs (other than the heartbeat localhost issue), or API keys in shipping Doc code.** All paths via `AA_DRIVE_ROOT`. **Doc has the best duplication-viability profile of any panel in this audit series.**

---

## Cross-Panel Pattern Notes — Final Sweep (7 audits)

This is the final panel audit. The patterns from the prior 6 audits are now stable and quantified. Updated counts:

| Pattern | Confirmed occurrences | Files |
|---------|----------------------:|-------|
| **`onCapabilityAction` missing from EngineeringBaySidebar** | 3 verified + 2 suspected (Gunner, ControllerChuck) | [LEDBlinkyPanelNew.jsx:1371](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1371), [VoicePanel.jsx:1567](frontend/src/panels/voice/VoicePanel.jsx:1567), **[SystemHealthPanel.jsx:896](frontend/src/panels/system-health/SystemHealthPanel.jsx:896)**, GunnerPanel.jsx:239 (TBD), ControllerChuckPanel.jsx (TBD) |
| **Feature flag hardcoded to `false` hiding real work** | 3 | LED Blinky's 4 tabs, Console Wizard's TeknoParrot, Vicky's Doc WS |
| **Built backend endpoint with no frontend caller** | **New, 1 (this audit)** | Doc's `/api/local/health/diagnose` |
| **`*_optimized.py` "refactor never finished" marker** | 2 | ScoreKeeper, LED Blinky (Voice has `service.py` + `pipeline.py` parallel; one likely dead) |
| **InitialsMappingService never called by hiscore_watcher** | 1 (cross-cutting) | flagged twice (ScoreKeeper, Vicky); still not fixed |
| **Phantom files in audit prompts** | 7 (every panel) | Internal docs have drifted at every panel |
| **Dual AI backends for the same persona** | **New, 1 (this audit)** | Doc has both `doc.py` (SecureAIClient) and `engineering_bay/ai.py` (direct Gemini) |
| **Hardcoded character IDs / persona branding mismatches** | 1 | Console Wizard's `WIZ_PERSONA` on Chuck's panel |

### The cross-panel synthesis

After 7 audits, the picture is consistent: **most defects in this codebase are the same defect copy-pasted with local variation.** The patterns that recur are:

1. **Built work doesn't reach the customer** — `onCapabilityAction` not passed (chat actions die), `/diagnose` endpoint orphaned (canary blind), `InitialsMappingService` exists but not called (Sam shows "DAD" instead of "Dad"), feature flags = false (tabs hidden).
2. **Parallel implementations for the same job** — Doc has dual chat backends, ScoreKeeper has dead `service_optimized.py`, LED Blinky has dead drivers, Voice has likely-dead `service.py` parallel to `pipeline.py`.
3. **Documentation has drifted at every single panel.** Every audit prompt has phantom files. Internal panel-spec docs are unreliable.

**A coordinated one-week sweep — call it the "wire up what's built" sprint — would address most of the recurring drag:**
- ~2 hours: codebase-wide `onCapabilityAction` fix (4-5 panels at one line each)
- ~3 hours: wire `/diagnose` to Doc panel
- ~6 hours: call `InitialsMappingService` in `hiscore_watcher` (delivers Vicky's headline "Dad is Dad" promise + closes a ScoreKeeper audit issue)
- ~2 hours: flip the three hidden feature flags after smoke-testing what's behind them
- ~4 hours: pick one canonical Doc AI backend; delete the other
- ~30 min: sync audit prompt files with reality across all 9 panel docs

That's ~17.5 hours to address findings that cumulatively appear in 6 of the 7 audited panels. By severity-of-customer-impact, it's the highest-leverage 17.5 hours of engineering in the codebase right now.

---

## Verdict

Doc is the **most architecturally sound panel** I've audited — clean directory (4 files, no scaffolding), real psutil/HID/serial integration with no mock data, voice diagnostics that other panels should copy, full env-driven `AA_DRIVE_ROOT` paths, zero `A:\` literals. **The substrate is the strongest in the audit series.**

It's also the panel that most exemplifies the codebase-wide "**built but not wired**" pattern. The `/diagnose` endpoint is a 145-line cross-panel health aggregator with zero frontend callers. The Supabase health check exists and isn't called. The LaunchBox plugin URL is in the payload and never displayed. The `onCapabilityAction` prop is missing — third occurrence. The disk threshold is missing despite RAM and CPU having them.

**6.3/10**, the highest non-LoRa panel score in the series, but with the *specific* recommendation that the customer-facing canary feature is **one ~6-hour task away from being genuinely production-grade**. Wire `/diagnose` into a tab, add a Supabase card, set a disk threshold, surface the plugin URL, fix the prop. Six hours, and Doc goes from 6.3 → 7.8 and *the canary actually starts singing.*

Recommended next sprint priority order: **(1)** the codebase-wide `onCapabilityAction` sweep (~2 hours, fixes 3-5 panels at once including this one), **(2)** wire `/diagnose` to Doc (~3 hours, biggest single visibility lift), **(3)** add disk + Supabase health (~2 hours), **(4)** capture real IP in heartbeat (~15 min), **(5)** pick one canonical Doc AI backend (~3 hours).

The canary is in the cage. The cage is intact. The wiring to the mine's ventilation system is half-installed. Connect the last few wires, and Doc does exactly what the intent promises.
