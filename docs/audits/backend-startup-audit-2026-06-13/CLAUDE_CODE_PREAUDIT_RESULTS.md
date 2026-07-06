# Backend Startup Pre-Audit Results — 2026-06-14

**Auditor:** Claude Code (read-only verification)
**HEAD:** `db88ba6` (all target files clean — working tree == committed)
**Ordered by:** Antigravity (audit prompt: `CODEX_ORDER_BACKEND_STARTUP_PREAUDIT.md`)

---

## Verdict Summary

| # | Claim | Verdict | Evidence (file:line) | Notes |
|---|-------|---------|---------------------|-------|
| 1 | Plugin preflight blocks ready ~6s | **NOT_A_DEFECT** (severity false) | `app.py:910` awaited before `ready=True`; but `launchbox_plugin_client.py:178-187,196-198` → `get_health()` returns None, never raises | On the ready path = TRUE. "Retries ~6s when closed" = **FALSE**: closed plugin → None → loop break at `app.py:813`; the 2s+4s sleeps (`:819-820`) only fire on a raised exception, which never happens. Real cost ≈ one connection-refused (~ms). |
| 2 | Cabinet registration: no timeout, silent fail | **CONFIRMED STILL_BROKEN (worse)** | inline await `app.py:834` (via `:911`); `cabinet_registration.py:286` `await asyncio.to_thread(...)` no `wait_for`; failure swallowed `:245-248`→print-only `app.py:841/846`; `supabase_client.py:259/276` ClientOptions sets no timeout | Corrected anchor: inline await is `app.py:834`, not 911. No app-level timeout + supabase-py default (~120s/call × 2 calls) → a Supabase hang delays `ready=True` (UI gate) by up to minutes, surfaced nowhere. **The real backlog item.** |
| 3 | Backend binds 0.0.0.0 | **CONFIRMED STILL_BROKEN (wrong file)** | real bind: `start_backend.ps1:9` (`$BindHost="0.0.0.0"` default) → `--host :231`, via `start-aa.bat:159`→`run-backend.bat:19` | `app.py:1256` `host="0.0.0.0"` is dead under uvicorn module-launch (`__main__` not executed). **Fix belongs in `start_backend.ps1`, not `app.py`.** |
| 4 | Dead `_legacy_blocking_lifespan` + dup reg | **CONFIRMED STILL_BROKEN** | `app.py:281-632` (~352 lines), referenced nowhere in code; dup reg block `:549-564` | Live lifespan = `def lifespan` at `:1053`, wired at `FastAPI(lifespan=lifespan) :1109`. Safe to delete. |
| 5 | Stale "<3s for 14k games" docstring | **CONFIRMED STILL_BROKEN** | `launchbox_parser.py:5-7` "Initial parse: <3 seconds for 14k+ games" | Recorded cold parse 362s. Rule-2 honesty defect. |
| 6 | StartupGate not in committed dist | **CONFIRMED STILL_BROKEN (now worse)** | source wired `main.jsx:6,67-69`, gate `StartupGate.jsx:38`; committed `dist/index.html`→`index-f2bcf2d8.js` (0 gate strings); working-tree dist also →`f2bcf2d8` | The prior rebuild was reverted — gate is absent from BOTH committed AND working tree. A fresh `vite build` is required, not just a commit. |

## Startup Sequence Map

1. **Module load** — `FastAPI(lifespan=lifespan)` `app.py:1105-1110`; `_initialize_readiness_state :1111` → `ready=False`. — **blocks ready? no**
2. **`lifespan()` start `:1053`** → `_initialize_readiness_state :1059` → `ready=False`, `status=warming_up`. — **blocks ready? no**
3. **`:1060` `asyncio.create_task(_run_startup_warmup(app))`** — backgrounded, not awaited. — **blocks ready? no**
4. **`:1064` `yield`** → uvicorn serves; `/api/health` answers `ready=False`. ← **server is UP here.** — **blocks ready? no**
5. **(bg)** `_run_startup_warmup :972` → warmup delay (`:981`, def 0.25s) → `validate_on_startup :989` → `await validate_environment :992` → `await initialize_app_state :996`. — **blocks ready? yes**
6. **(bg)** `await _run_deferred_startup :1004` → inside `:890`:
   - a. deferred delay (`:897`, def 1s)
   - b. scorekeeper `:905`
   - c. launchbox prewarm `:906`
   - d. blinky `:907`
   - e. hotkey `:908`
   - f. auto-revalidate `:909`
   - g. `await _run_plugin_preflight :910` [Claim 1: **fast** for closed plugin]
   - h. `await _start_cabinet_registration_and_heartbeat :911→:834` [Claim 2: **unbounded, silent**]
   - i. `asyncio.create_task(_run_dewey_maintenance_background) :914` (backgrounded — DEWEY-DRIFT-BG-01 ✓, does not block)
   - j. panel_config sync `:915`
   - k. trivia `:918`
   — **blocks ready? yes (except 6i)**
7. **(bg)** `ready=True`, `status=ready` `app.py:1006-1008`. ← **readiness flips here.**
8. **Frontend** `StartupGate` polls `/api/health` every 2s (`StartupGate.jsx:281`), mounts the app when `details.ready===true` (`:38`); until then shows "Starting local services."

**What gates the UI:** steps 5–6. The only unbounded risk on that path is step 6h cabinet registration (no timeout; ~120s×2 worst case). Plugin preflight (6g) is fast unless the plugin port is hung (not merely closed). The socket/health endpoint is never blocked — good design; the exposure is entirely the readiness flag.

## Bonus Findings (things the 20-agent audit missed)

| ID | Finding | Severity | Evidence |
|----|---------|----------|----------|
| B1 | `start-aa.bat:158` echoes "127.0.0.1" while actually binding 0.0.0.0 | Rule-2 | start-aa.bat:158 vs start_backend.ps1:9/231 |
| B2 | Plugin preflight retry loop is dead code | Rule-2 clarity | `app.py:816-823` unreachable (get_health swallows to None) |
| B3 | StartupGate has a soft bypass — fastapi.connected===true without details opens gate | Design | `StartupGate.jsx:42-44` |
| B4 | Gate can't see registration failures — deferred-startup failures never set `app.state.startup_error` | Design | Only raised exceptions in warmup chain set startup_error (`app.py:1016`) |
| B5 | Dup registration block is a divergence hazard (near-verbatim copy) | Risk | `app.py:549-564` vs `:828-853` |
| B6 | Fire-and-forget Dewey task is untracked (not on app.state, not cancelled at shutdown) | Minor | `app.py:914` vs `_deferred_startup_task` at `:1060` |

## Claude Code's Recommended Order of Operations

1. **Claim 6** — Dist rebuild + commit (do first, fresh build). Ships All Games + Clear Filters + readiness gate. Add dist-content test.
2. **Claim 2** — Registration timeout + fail-loud (highest real risk). Wrap in `asyncio.wait_for` (10–15s) AND/OR background it. Surface failure into `app.state.startup_error`. Pair with B3/B4 gate hardening.
3. **Claim 3** — Bind localhost in `start_backend.ps1:9` (default → 127.0.0.1, env-overridable). Fix the dead `app.py:1256` for honesty. Fix `start-aa.bat:158` echo (B1).
4. **Claim 4** — Delete `_legacy_blocking_lifespan` (`app.py:281-632`). Removes dup-reg divergence (B5) for free.
5. **Claim 5** — Correct parser docstring to honest numbers.
6. **Claim 1** — Drop or rescope. Don't write a work order that claims it "fixes a 6s block." Optional: background preflight for robustness, clean up dead retry loop (B2).

---

*Saved from Claude Code's audit output, 2026-06-14 10:27 AM ET. Read-only — no source changed.*
