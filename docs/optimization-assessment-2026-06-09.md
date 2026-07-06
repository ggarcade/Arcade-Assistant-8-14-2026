# Optimization Assessment — Fresh-Eyes Cold Read

**Date:** 2026-06-09
**Requested by:** Greg
**Method:** Four independent read-only reviewers swept the codebase in parallel — one each for
the Python backend, the frontend + gateway, repository/config hygiene, and runtime performance.
No prior audit findings were read (deliberately cold). **No code, config, or git state was
changed.** This document is the only file created.
**Scope:** `W:\Arcade Assistant Master Build\Arcade Assistant Local`, branch
`codex/appliance-readiness-2026-06-08` (~487 backend .py files / 172k lines, ~194 frontend
files / 59k lines, ~98 gateway files / 21k lines).

> **This is a plan, not a work order.** Nothing below has been done. Every item is a
> proposal to discuss. Items are numbered (Q-, C-, S-, P-) so we can talk about them by name.

---

## Executive summary

**Overall grade: B / B+. The path to A is mostly deletion and consolidation, not new engineering.**

This is a tale of two codebases. Everything written under CODE_STANDARD.md discipline —
the panel chat services, `drive_a_ai_client.py` (SecureAIClient), `ai_config.py`, the gateway
composition root, the deferred-startup architecture, the lazy-loaded panel system, the
preflight/release gates — is genuinely good, in places exemplary. The debt lives in two
specific places:

1. **The older core that predates the standard** — `app.py`, `routers/launchbox.py`,
   `services/launcher.py`, `services/supabase_client.py` — which carries most of the silent
   failures, dead code, and stale values.
2. **Nine-times-repeated panel plumbing** — the same AI-reply extraction, retry/fallback,
   chat loop, and voice-capture logic copy-pasted per panel instead of shared once.

Three findings deserve immediate attention regardless of everything else:

- 🚩 **SEC-1:** `.env.bak-*` files on disk contain real Supabase JWTs, including old
  service-role keys that may never have been revoked. (Not in git — but on a drive that gets
  cloned to golden images.)
- 🐛 **Q1:** The score-upload outbox **deletes spooled score data even when every upload
  failed**, silently. This is real data loss in the appliance's core job.
- 🐛 **Q2:** The autostart installer registers the **dev launcher**, not `start-aa.bat` —
  a cabinet provisioned via `Install-AutoStart.bat` boots a different code path than the
  one you've been validating.

Performance posture is also B with A-grade bones: the appliance does real work **every 30
seconds while idle** (full USB scan + MAME config regeneration per heartbeat, plus a Supabase
Realtime subscription that fails and retries forever), and boot serializes ~5–10 seconds it
doesn't need to. Findings P1–P5 would plausibly take "boot to LoRa answering" from ~20s to
~10s and cut idle churn to near zero.

| Lane | Grade | One-line verdict |
|---|---|---|
| Backend (Python/FastAPI) | B / B+ | New panel code is strong; old core carries 230 silent `except: pass` and dead startup code |
| Frontend (React/Vite) | B | Shared seams (gateway.js, identity.js, ttsClient.js) are excellent; panel interiors are monoliths |
| Gateway (Node) | B+ | Clean composition root; header-forwarding duplicated 5 ways, one 3,727-line route file |
| Repo hygiene | B | gitignore and gates are solid; the root directory is a flea market |
| Runtime/performance | B | Already had a real perf pass; idle loops and boot serialization hold it back |

---

## 🚩 SEC-1 — Handle this week: stale secrets on disk

**The one finding that shouldn't wait for a planning discussion.**

- `.env.bak-20260604-162414` and `.env.bak-20260604-181726` at the repo root each contain
  **four real JWT-shaped values**: `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
  `SUPABASE_SERVICE_KEY`, `VITE_SUPABASE_ANON_KEY`. There is also a
  `register_cabinet.py.bak-20260604-181726`.
- Good news: **none of these are git-tracked** — your `*.bak-*` gitignore rule caught them.
- Bad news: the service-role values **differ from the current live `.env`** — they look like
  pre-rotation keys. A service-role key is full database access. If the old key was replaced
  locally but never **revoked in the Supabase dashboard**, it still works.
- These files sit on the exact drive that `clean_for_clone.bat` exists to scrub before
  golden-image cloning.

**Proposed action (2 minutes + 1 dashboard check):** delete all three `.bak` files (git is the
backup), then verify in Supabase → Settings → API that the old service-role key is actually
revoked, not just unused.

---

## Tier 1 — Quick wins (small effort, high payoff)

These are the "B+ → A−" items. Each is hours or less, behavior-preserving or
trivially verifiable, and most are deletions. Suggested as a series of small, single-purpose
commits — **after** the demo/physical-validation window, on a branch.

### Q1. Score outbox deletes data on failed upload 🐛
- **Impact: high · Effort: small** — `backend/services/supabase_client.py:674-688`
- `flush_outbox()` loops over spooled `scores.jsonl` rows, wraps each insert in
  `except Exception: pass`, then **unconditionally deletes the spool file**. If Supabase
  rejects every row (auth, schema drift), all offline scores vanish with zero log. The
  telemetry block directly above it (lines 662-673) does this correctly ("keep file for next
  attempt").
- **Action:** mirror the telemetry pattern — only delete rows that succeeded; log each failure
  with context. This is the single most CODE_STANDARD-violating line in the repo.

### Q2. Autostart installs the dev launcher 🐛
- **Impact: high · Effort: small** — `scripts/install_autostart.ps1:7`
- It registers `Start-Arcade-Assistant-8787.bat` (the dev launcher: no bootstrap, no dist
  verification, no health gates). README, ARCHITECTURE.md, and `deploy-to-golden.bat` all say
  `start-aa.bat` is canonical. A cabinet provisioned with `Install-AutoStart.bat` runs a
  different boot path than the one being validated.
- **Action:** point the installer at `start-aa.bat`. That also removes the last live reference
  to the dev launcher, which can then be retired.

### Q3. Global exception handler returns 500 without logging
- **Impact: high · Effort: small (one line)** — `backend/app.py:1202-1210`
- With a custom handler registered, Starlette won't log unhandled exceptions either — so any
  uncaught backend error **vanishes** unless DEBUG is on. Possibly the highest-value single
  line in this report.
- **Action:** add `logger.exception(...)` inside the handler.

### Q4. Unknown `/api/*` requests return 200 + HTML
- **Impact: high · Effort: small** — `gateway/server.js:356-358`
- The SPA catch-all has no `/api` guard: a typo'd API path returns the HTML shell with
  status 200. This is the exact "fake-OK" class CODE_STANDARD's Dewey example warns about —
  a frontend JSON-parse error that looks like a backend mystery.
- **Action:** one `app.all('/api/*' → 404 JSON)` route just before the catch-all.

### Q5. Delete the dead 360-line legacy startup in app.py
- **Impact: high (auditability) · Effort: small** — `backend/app.py:253-613`
- `_legacy_blocking_lifespan` is an inactive "reference copy" of the old startup path, with
  its own internal contradictions, sitting in the first file any auditor opens. Also in
  app.py: 195 `print()` calls including `DEBUG: Importing X...` narration between 60+ imports.
- **Action:** delete the legacy lifespan; convert prints to the `aa.startup` logger in a
  follow-up pass.

### Q6. Delete orphaned code posing as live (~5,900 lines)
- **Impact: high · Effort: small** — all verified as imported/mounted by nothing:
  - Frontend (~4,300 lines): `components/ControllerWizardPanel.jsx` + its CSS,
    `components/WiringWizard.jsx` (contains 7 live-looking fetch calls a cold auditor will
    read as real API surface), `components/ClickableCabinetDisplay.jsx`,
    `components/LEDBlinkyPanel.css`.
  - Gateway (613 lines, 5 route files never mounted): `routes/config.js`,
    `systemMetrics.js`, `launchboxLocal.js`, `controllerBoard.js`, `controllerAI.js`.
    (`policies/manifestValidator.js:194-215` even scans one dead file for forbidden writes.)
  - Backend: `services/scorekeeper/service_optimized.py` (994 lines, imported by nothing).
- **Action:** one labeled deletion commit per lane after a build-time unused-module check.

### Q7. Retired Anthropic model IDs hardcoded in four places
- **Impact: med-high · Effort: small**
- `services/model_router.py:68` → `claude-3-opus-20240229` (retired — any Opus-tier
  escalation 404s at the worst moment); `routers/claude_api.py:13` → `claude-3-sonnet-20240229`
  (retired); `services/dewey/trivia_generator.py:506` → `claude-3-haiku-20240307`;
  `services/drive_a_ai_client.py:102/673` two more variants.
- **Action:** make `drive_a_ai_client`'s env-overridable defaults the single source for Claude
  IDs (exactly as `ai_config.py` already does for Gemini); have model_router and
  trivia_generator read from it. Separately decide whether the `/claude` router
  (`routers/claude_api.py` — bypasses SecureAIClient via an importlib path hack) should be
  retired outright.

### Q8. Two tests can never run; one is impossible
- **Impact: med · Effort: small**
- `tests_gateway/test_no_local_writes.js` and `gateway/tests/test_panel_config_resolver.js`
  use the `test_*.js` prefix, which Jest's default testMatch never picks up — they have
  silently never executed. `frontend/src/__tests__/ConsoleWizardPanel.test.jsx` imports
  `@testing-library/react`, which **isn't installed anywhere** — and it claims to test the
  7,663-line panel. The Makefile `test-frontend` target is also broken (frontend has no test
  script).
- **Action:** rename the two specs so they run; delete or properly stand up the RTL test;
  fix or delete the Makefile target. Tests that look like coverage but never run certify
  nothing.

### Q9. TTS voice-profile file lies twice
- **Impact: med · Effort: small** — `backend/routers/tts.py`
- Line 115 re-hardcodes the literal that line 25 already defines as `DEFAULT_VOICE`; the
  docstring at line 95 claims Chuck's voice is `f5HLTX...` but the actual mapping (line 72)
  is `OBLxU...`. In a file every auditor will read.
- **Action:** use the constant; fix the docstring; consider one voice-profile constants module
  (the nine IDs also live as test expectations).

### Q10. `.env` template chaos — three templates, none truthful
- **Impact: med · Effort: small**
- Live `.env` has 42 keys. `.env.example` (41 keys) is missing ~16 keys the live env uses and
  carries ~15 it doesn't. `.env.template` is a third 14-key subset. And `.env.production` is
  **tracked in git while also being gitignored** — a loaded trap: a real value pasted into it
  would be committed.
- **Action:** regenerate `.env.example` from the live key list (values blanked), delete
  `.env.template`, and either rename `.env.production` to `.example` or `git rm --cached` it.
  A rebuild-from-template should produce a booting cabinet.

### Q11. Root directory sweep (~60 files)
- **Impact: med · Effort: small** — the repo root is the first thing any human or agent sees.
  - 13 start/stop scripts, ~4 live. Dead: `start-arcade-assistant-robust.bat`,
    `start-dev.bat`→`start-gui.bat`, `start_uvicorn.ps1`, `Start-Arcade-Assistant-8787.bat`
    (after Q2), `START_FLEET_MANAGER.bat` (hardcodes a clone-hostile absolute path to a
    different project). Bonus: `backend/app.py:250`, `routers/chuck_hardware.py:1344,1933`,
    `routers/wizard_mapping.py:279` still tell operators to run the dead `start-gui.bat`.
  - ~30 tracked one-off test/diagnostic scripts (`Untitled-1.ps1`, `test_*.py`, demo HTMLs,
    `mame_config_preview*.cfg`, `test-launch.json`...). `clean_for_clone.bat` already lists
    most as deletable — the repo knows they're clutter.
  - ~17 untracked session docs (CODEX_ORDER_*, HANDOFF_*, RESEARCH_INBOX_*; two are 0-byte
    stubs), stray `*.log` files, a 105KB PNG, and the `AA_DRIVE_ROOT_NOT_SET/` bug-artifact
    directory (confirmed safe to delete).
  - Root scaffold dirs named exactly like real app dirs — `panels/`, `components/`,
    `services/`, `src/` — are an abandoned TypeScript scaffold nothing imports, actively
    misleading navigation.
- **Action:** one cleanup session: delete dead launchers, move keeper diagnostics to
  `tools/diagnostics/`, sweep session docs to `docs/sessions/2026-06/`, delete the scaffold
  dirs (or archive under `docs/archive/`), fix the three stale error strings. Add
  `testpaths = tests backend/tests` to `pytest.ini` so a bare `pytest` doesn't try to collect
  hardware scripts.

### Q12. 57 MB JSON tracked in git
- **Impact: med · Effort: small** — `backend/data/dewey_image_index.json` is 57 MB; the git
  pack is 114 MB — **this one file is roughly half the repo**. Every clone hauls it; every
  edit rewrites 57 MB into history forever.
- **Action:** move it to the already-ignored `backend/cache/` and regenerate on boot (or
  ship it via the golden-drive copy, not git). Stopping new versions is the easy 90%;
  history rewrite is optional later.

### Q13. Agent docs: five files, three doctrines
- **Impact: med · Effort: small** — `AGENTS.md` ≡ `GEMINI.md` ≡ `GROK.md` (byte-identical),
  `OPENAI.md` was edited to a *different* doctrine (codebase-as-truth vs NotebookLM-as-truth),
  and root `CLAUDE.md` is a third document with a stale `A:\` workspace root. Different AIs
  are literally being handed contradictory constitutions.
- **Action:** make `AGENTS.md` the single source; reduce the others to 3-line pointers;
  refresh CLAUDE.md's path and decide whether the NotebookLM doctrine is still true.

---

## Tier 2 — Consolidations (medium effort, the "A-grade" moves)

Each of these turns N copies of something into one. They're the highest-leverage work in the
repo, but they touch live code — sequence them after physical validation, one panel at a time,
with the focused test suites as the gate.

### C1. One shared panel-AI module (backend) — the big one
- **~1,500–2,000 duplicated lines.** `_extract_reply`, `_extract_stop_reason`, prompt-variant
  loading, empty-reply retry, and provider-failure fallback are copy-pasted near-verbatim in
  **ten places**: `blinky_chat_service.py`, `chuck_service.py`, `doc_service.py`,
  `gunner_chat_service.py`, `lora_service.py`, `sam_service.py`, `vicky_service.py`,
  `wiz_service.py`, `engineering_bay/ai.py`, plus a variant inside `routers/dewey_chat.py`.
  The router side is cloned 9× too (`class ChatTurn` ×9; `blinky_chat.py` and
  `gunner_chat.py` are ~115-line near-duplicates).
- **Why it matters:** the exact bug class in CODE_STANDARD's Dewey example (reply extraction)
  currently needs fixing in ten places. Drift between copies is guaranteed — and the quality
  of each copy is *good*, which is what makes the duplication a shame rather than a rewrite.
- **Action:** extract one `panel_chat_shared.py` (extraction, stop-reason, retry/fallback
  policy) + one router helper. Migrate one panel, run its tests, repeat. Personas keep their
  own constitutions/templates.

### C2. One shared chat hook (frontend)
- The chat loop (message state, send, loading flag, error-to-bubble, TTS-after-reply) is
  hand-rolled in **six places**: `VoicePanel.jsx:603`, `ScoreKeeperPanel.jsx:1885`,
  `LaunchBoxPanel.jsx:2771`, `DeweyPanel.jsx:863`, `_kit/EngineeringBaySidebar.jsx`,
  `dewey/news/useNewsChat.js`.
- **Action:** a `useChatSession({ panel, endpoint, speakFn })` hook in `panels/_kit` (which
  already exists and is already imported by several panels — a natural home). Adopt one panel
  at a time.

### C3. One voice-capture hook (frontend)
- Mic capture (getUserMedia/MediaRecorder, VAD, cleanup) is implemented **five times**:
  `hooks/useGemSpeech.js`, `panels/launchbox/hooks/useVoiceRecording.js` (526 lines),
  `panels/system-health/DocVoiceControls.jsx`, `_kit/EngineeringBaySidebar.jsx`, and inline in
  `ConsoleWizardPanel.jsx`. Mic-permission and audio-context-leak bugs must currently be fixed
  in five places.
- **Action:** converge on one hook (`useGemSpeech` is the most general candidate); delete the
  forks panel by panel.

### C4. One header-forwarding helper (gateway)
- The `x-panel`/`x-scope` scope-enforcement middleware is duplicated verbatim in three proxy
  routes, and **four different `buildHeaders` implementations** exist — with real drift
  already: `localProxy` forwards `x-diagnostic-mode` + `Authorization` but not
  `x-session-owner`; `healthProxy` does the reverse. The next header added will silently miss
  some panels.
- **Action:** one shared `forwardPanelHeaders(req)` + one scope middleware in `gateway/lib/`,
  imported everywhere. Small enough to almost be Tier 1; it touches every proxy, hence here.

### C5. One heartbeat owner (backend)
- Cabinet heartbeat/registration exists twice: `services/heartbeat.py` +
  `services/cabinet_registration.py` (used by deferred startup) **and** a second
  implementation inside `services/supabase_client.py:430-484` with its own silent failures.
  Two writers for "is this cabinet alive" — Fleet may read whichever wrote last.
- **Action:** pick one owner, delete or delegate the other. Pairs naturally with Q1 and P1/P2
  since they're all in the same files.

### C6. One `apiFetch` wrapper (frontend) + stop bypassing services
- Panels make raw `fetch()` calls — `ConsoleWizardPanel.jsx` (34), `LaunchBoxPanel.jsx` (20),
  `ContentDisplayManager.jsx` (17), `ControllerChuckPanel.jsx` (15) — while sibling panels
  correctly use `src/services/*Client.js`. Even the services repeat the same
  `if (!response.ok)` block dozens of times.
- **Action:** one small `apiFetch(path, { panel, scope })` built on the already-excellent
  `gateway.js` + `identity.js`; migrate call sites opportunistically, never in bulk.

### C7. Test layout: five homes → two
- Tests live in `frontend/src/**/__tests__` (25), `tests/frontend/` (16), `tests/gateway/`
  (2), `gateway/tests/` (16), `tests_gateway/` (1), plus root `test_*.py` and
  `backend/test_parser_cache.py`. "Where do gateway tests live?" currently has three answers.
- **Action:** pick two homes (`gateway/tests/`, one frontend location), move files in a
  no-logic-change commit. Also fix the Jest open-handle source: `gateway/tests/spa_shell.spec.js`
  boots the **real** server (real listener, real WebSocketServer, and `process.exit()` paths
  that can kill the Jest worker — the likely cause of the timeouts you've been seeing).

### C8. CI that runs tests
- The only mandatory PR gate is `plan-gate.yml`, which validates `plan/por.yaml` — a plan file
  versioned **2025-10-23**. The real gates (`preflight:appliance`'s curated pytest + jest
  allowlists) run only on your machine. A PR can merge green having executed zero tests.
- **Action:** one GitHub-hosted workflow running the hardware-free slice of
  `preflight:appliance` on PR; refresh or retire `por.yaml`. You already built the gate —
  this just wires it to the cloud.

---

## Tier P — Performance (the appliance should be idle when idle)

Measured from the repo's own logs (live endpoints were down during review, so no processes
were touched). Findings P1–P5 plausibly take **boot-to-LoRa-answering from ~20s to ~10s** and
idle background work to near zero.

### P1. Heartbeat does a full hardware sweep every 30 seconds, forever
- **Impact: high · Effort: small** — `services/heartbeat.py:24,160`
- Every 30s beat calls `CabinetOverviewService().build()` → all nine readiness adapters,
  including USB board scans and MAME config generation. Measured in one ~50-minute
  `uvicorn.err.log` session: **99 heartbeats → 99 USB-scan-failed tracebacks, 202 "Generating
  MAME config" runs, 117 XInput enumerations.** The cabinet burns CPU/disk/USB-bus around the
  clock for telemetry nobody reads per-tick.
- **Action:** cache the panel summary with a 5–15 min TTL (or send only on change); let the
  30s beat carry just CPU/RAM/disk numbers.

### P2. Blocking Supabase calls on the async event loop
- **Impact: high · Effort: small** — `heartbeat.py:175-194`
- 2–3 synchronous network round-trips inside `async def send_heartbeat` every 30s freeze the
  event loop for their duration — any panel request in flight stutters.
- **Action:** wrap in `asyncio.to_thread` (the pattern already used at `app.py:786`).

### P3. Realtime subscription fails and retries every 30s, forever
- **Impact: med · Effort: small** — `services/panel_config_sync.py:81,137`
- Realtime isn't enabled on the `panel_config` table, so the subscribe can never succeed:
  **80 connect/timeout/teardown cycles** in one session, ~10 log lines each (this noise is
  most of the 888KB `uvicorn.err.log`, mislabeled under a `[LEDWizDirect]` logger).
- **Action:** enable Realtime on that table in Supabase, or add exponential backoff capped
  at ~30 min after repeated identical failures.

### P4. LoRa chat waits for things it doesn't need
- **Impact: high · Effort: medium** — `gateway/routes/launchboxAI.js:1682`, `app.py:867-974`
- Chat refuses requests until the backend is "fully ready," but full-ready serially awaits
  fleet registration (network), scorekeeper init, hotkey start, plugin preflight, and 1.25s
  of pure `sleep()` — measured 8.9s after bind. LoRa only actually needs the library cache,
  which preloads independently.
- **Action:** flip `ready=true` once core state + library cache are up; let fleet/registration
  finish in the background (they already tolerate failure).

### P5. Boot script serializes the launcher-agent gate
- **Impact: med · Effort: small** — `start-aa.bat:132-145, 234-254`
- The launcher agent is started and health-gated **before** backend and gateway even launch,
  spawning a fresh Python interpreter once per second to poll (then once more just to print
  the OK). Neither backend nor gateway depends on the agent at startup — it's only consulted
  at game-launch time. Estimated 2–5s of dead serial time every boot.
- **Action:** start all three in the same breath; verify the agent protocol afterwards.

### P6. TTS proxy buffers the whole MP3 before sending
- **Impact: med · Effort: small** — `gateway/routes/tts.js:262-285`
- It requests ElevenLabs' lowest-latency streaming mode, then `await arrayBuffer()`s the
  entire file before responding — defeating its own setting. Time-to-first-audio = full
  synthesis + full download; likely 0.5–2s of perceived lag on **every** voice line. The
  lighting-command route directly above already pipes correctly.
- **Action:** pipe the provider body to the response like its sibling route does.

### P7. LoRa conceptual lookups: ~15 serial HTTP calls per turn, repeated up to 4×
- **Impact: med · Effort: small** — `gateway/routes/launchboxAI.js:962-1009`
- Genre/platform/title lookups run in serial `for`/`await` loops, and the log shows the same
  battery executed four times in one short window with no memoization — all before the LLM
  even starts responding. (Also multiplies prompt size — relevant to the Anthropic
  rate-limiting you observed.)
- **Action:** `Promise.all` the lookups; add a 30–60s memo keyed by rule.

### P8. Library cache freshness check ignores the signature it already computes
- **Impact: med · Effort: small** — `launchbox_parser.py:557-594`, `launchbox_cache.py:41-53`
- The 23.8MB disk cache is accepted on version + 7-day age only; the XML-signature machinery
  exists but the auto-revalidate flag (`AA_LB_AUTO_REVALIDATE`) isn't in `.env`. Library
  edits in LaunchBox can be invisible to the cabinet for up to a week.
- **Action:** compute the (cheap — 47 stat calls) signature at cache-load and reload on
  mismatch. This completes the SWR design that's already 80% built.

### P9. `/health` rebuilds full dependency checks on every poll
- **Impact: med · Effort: small** — `routers/health.py:188-495`
- Each call globs all platform XMLs, resolves every configured emulator path, and checks
  ROM/BIOS trees — synchronously, on the event loop — and the gateway polls it repeatedly.
- **Action:** cache the dependency snapshot for 30–60s (the plugin client already demonstrates
  the TTL pattern at `launchbox_plugin_client.py:148-152`).

### P10. Smaller items worth a line each
- **Import wall:** `app.py` eagerly imports 60+ routers incl. pygame/SDL at module top
  (est. 5–10s to socket bind). Defer pygame/device-scanner to function-level imports first.
- **Phantom probe:** the gateway repeatedly polls `/api/ai/health`, which the backend doesn't
  serve — recurring guaranteed 404s.
- **Log growth:** `logs/*.jsonl` (2.7MB and growing), `uvicorn.err.log` (888KB, mostly P3
  noise), `ROLLING_LOG.md` (518KB, 87 commits, append-only — rotate quarterly to
  `docs/history/`, keep a slim current file).
- **Encoder WebSocket:** per-client 2s USB snapshot polls — share one scanner loop across
  clients, stretch the interval when nothing changes.
- **Hot frontend pollers:** 500ms intervals in `MarqueeDisplayV2`/`WiringWizard`, 700ms in
  `ControllerWizardPanel` — push over the existing WS/SSE channels instead. (All are
  mount-scoped; they only cost while that screen is open.)

---

## Tier 3 — Structural (incremental only, no big-bang)

Do these opportunistically — "when you next touch the file, leave it smaller" — never as a
rewrite. The seams are already visible in each case.

- **S1. The four backend mega-routers:** `console_wizard.py` (5,585 lines — including ~1,500
  lines of helpers duplicating a clean 8-file service layer that already exists),
  `scorekeeper.py` (4,438), `launchbox.py` (4,204), `dewey_chat.py` (2,070 — a service
  wearing a router costume). The house pattern (99-line `blinky_chat.py` router + 365-line
  service) is the target shape.
- **S2. `gateway/routes/launchboxAI.js` (3,727 lines = 15% of the gateway):** split into
  `services/lora/` modules (intent, browse, launch, session). The existing `gems/aa-lora/`
  dir suggests this split was started and stalled.
- **S3. `ConsoleWizardPanel.jsx` (7,663 lines):** the largest single file in the project.
  Same incremental treatment.
- **S4. Silent-failure triage at scale:** 230 `except: pass` across 64 backend files (top:
  `launchbox.py` 40, `emulator.py` 25, `launcher.py` 20) + 31 bare `except:` + ~31 empty
  `catch {}` in the frontend. Don't chase all of them — a one-file-at-a-time pass over the
  top five files, where each site gets a log-with-context, a visible user state, or a
  `# why this is safe to ignore` comment. The dangerous subset is concentrated in the
  game-launch path. Notable frontend example: `deweySearchClient.js:26` returns
  `{ items: [] }` on any HTTP failure — the user sees "no lore," not an error.
- **S5. `config/` vs `configs/`:** both live, one keystroke apart, both heavily referenced.
  Merging is medium-effort; at minimum add a README line in each saying what lives where.
- **S6. Test coverage where the risk is:** zero test files for `services/launcher.py`
  (2,440 lines, 20 silent swallows — the launch path is the appliance's core job),
  `routers/marquee.py`, `routers/content_manager.py`, `routers/emulator.py`. Coverage is
  currently inversely correlated with risk.
- **S7. Dependency locking:** `backend/requirements.txt` is floor-pinned (`>=`); a fresh
  install next year resolves different versions than you validated. Keep it as intent; add a
  generated lock snapshot used by the cabinet install scripts. Frontend: drop unused
  `@supabase/supabase-js` (its client literally exports `null`), `msw`, and the dead vite
  manualChunks for libraries that aren't imported (`three`, `pixi.js`).
- **S8. CSS strategy (lowest priority):** `index.css` is 5,458 lines plus 1,000–3,200-line
  per-panel sheets plus inline styles — three competing styling sources. Future: scoped
  prefixes or CSS modules per panel. Not an RC concern.

---

## What's already strong — protect these patterns

Worth listing so cleanup never touches them, and so new code imitates them:

- **`CODE_STANDARD.md` itself** — concrete, example-driven, cited by every reviewer as the
  best document in the repo. The reviewers measured the code *against your own standard*,
  which is only possible because the standard is real.
- **`services/drive_a_ai_client.py` (SecureAIClient) + `services/ai_config.py`** — model
  single-source-of-truth done exactly right. Q7's fix is "make everything else use this."
- **The panel chat services' failure honesty** — truthful "provider unavailable" fallbacks,
  empty-reply retry with stop-reason logging. The problem is only that it's copied 10×, not
  its quality.
- **`gateway/server.js` as a composition root** — loud startup guards (exit 78), validated
  CORS allowlist, WS path allowlist, SPA build-id stamping, graceful shutdown.
- **`routes/localProxy.js` + `routes/tts.js` error discipline** — distinct 501/429/502/408
  responses with operator hints. Textbook fail-loud.
- **Frontend seams** — `services/gateway.js`, `utils/identity.js`, `services/ttsClient.js`,
  `panels/index.json`, lazy-loaded panels behind ErrorBoundary+Suspense, 15KB entry JS.
- **Deferred-startup architecture + honest `/health` states**, the 23.8MB parser disk cache
  with background preload, heartbeat failure backoff, the plugin client's pooled session +
  TTL cache, `gateway/services/platformResolver.js` reading from the backend instead of
  keeping its own alias maps.
- **Repo discipline** — comprehensive commented `.gitignore` (no secrets/logs/caches
  tracked), honest README with a documentation map, exemplary `start-aa.bat`, the
  legacy-shim pattern, real curated `preflight:appliance`/`release:rc` gates, 145 fast
  focused backend tests with `dependency_overrides`.
- **`frontend/dist` being committed is deliberate and fine** — the appliance boots from dist
  without a build step, and the SPA build-id header exists to catch drift. Keep honoring the
  "own build commit" rule.

---

## Suggested sequencing

Nothing below should happen during the demo/physical-validation window without an explicit
decision. The order respects risk:

| Phase | When | Items | Risk |
|---|---|---|---|
| **0. Security** | This week | SEC-1 (delete .bak files, verify key revocation) | None — files aren't referenced by anything |
| **1. Truth fixes** | Next work session, own branch | Q1, Q2, Q3, Q4, Q9 (real bugs, each ≤ a few lines, each testable) | Very low |
| **2. Deletion pass** | After physical validation | Q5, Q6, Q11, Q12, Q13, Q10 | Low — deletions of verified-dead things, one labeled commit each |
| **3. Idle & boot perf** | Same window | P1, P2, P3, P5, P6, P8, P9 | Low-medium — each independently verifiable against the boot-seconds map |
| **4. Consolidations** | One per session, tests as gate | C4, C5, then C1 (one panel at a time), C2, C3, C6, C7, C8, P4, P7 | Medium — live code, but each step is small and reversible |
| **5. Structural** | Opportunistic, forever | S1–S8 | Touch only when already editing the file |

**Ground rules for whoever executes (human or AI):** one change-type per commit; run the
focused suite for the touched subsystem before and after; never mix a deletion commit with a
behavior commit; anything from Tier 2 onward gets its finding ID in the commit message so
this document stays the index.

---

# GOLDEN-DRIVE ADDENDUM (added 2026-06-09, same day)

**Scope clarification from Greg:** this drive is intended to become the **golden image** —
the master that gets cloned into production cabinets. That reframes the assessment in two
ways the original tiers didn't fully capture:

1. **Everything on the disk ships, not just what's in git.** The original assessment was
   partly git-centric. On a golden drive, untracked files, logs, session docs, and backup
   files ride the clone unless the scrub catches them.
2. **Every fix after the image is cut costs N× more.** Once cabinets exist, a change means
   either re-cloning or a working remote-update channel. Cleanup is cheap today and
   expensive forever after.

The clone pipeline itself is therefore the most important — and least audited — code path
in the project. I read `clean_for_clone.bat`, `deploy-to-golden.bat`, and
`register_cabinet.py` end to end. New findings, G-series:

### G1. Two contradictory clone pipelines exist — one is stale and produces a broken cabinet
- **Impact: high · Effort: small (decide + delete)**
- `deploy-to-golden.bat` mirrors **`C:\Users\Dad's PC\Desktop\AI-Hub` → `A:\Arcade
  Assistant Local`** — the *old* dev location, not this drive. Worse, its robocopy
  `/XD node_modules` excludes **every** node_modules including `gateway/node_modules`,
  which `clean_for_clone.bat` explicitly preserves because the gateway can't run without
  it — and it excludes `.env` entirely while the clean-for-clone flow expects a sanitized
  `.env` + DPAPI vault. A cabinet produced by this script today would not boot.
- `clean_for_clone.bat` (in-place scrub of this drive) is the live concept; the deploy
  script describes a workflow that no longer matches reality — CODE_STANDARD Rule 2 at the
  process level.
- **Action:** declare ONE canonical pipeline in writing (presumably: validate → run
  `clean_for_clone.bat` on a copy → image that copy), update or delete
  `deploy-to-golden.bat`, and record the procedure in a `docs/clone-procedure.md` runbook.

### G2. `clean_for_clone.bat` has concrete gaps — including missing the SEC-1 files
- **Impact: high · Effort: small** — the scrub is genuinely good (removes `.git`, identity
  files, state, caches, agent docs, ~30 root test scripts), but verified gaps:
  - **(a) It never deletes `*.bak*` files.** The SEC-1 `.env.bak-*` files (real Supabase
    JWTs) survive the scrub — and `deploy-to-golden.bat`'s `/XF .env` doesn't match them
    either. Both pipelines ship them today.
  - **(b) The secret check (step 9.8) checks the wrong keys.** It looks for plaintext
    `SUPABASE_ANON_KEY` and `AA_PROVISIONING_TOKEN` but **never checks
    `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_SERVICE_KEY`** — the most dangerous values on
    the drive, which the live `.env` currently carries.
  - **(c) Warnings don't block.** Even with a live key found, the script prints a WARNING
    and still exits `[OK] Drive cleaned for cloning` / exit 0 — a fail-quiet outcome on the
    one script whose whole job is fail-loud.
  - **(d) Step 9's own threat model is applied inconsistently.** It removes AGENTS/CLAUDE/
    GEMINI/GROK/OPENAI.md for "architecture exposure," but ships `ARCHITECTURE.md` (41KB of
    internal design), `A_DRIVE_MENTAL_MODEL.md`, `prompts/`, `agents/`, `.codex/` (removes
    `.claude` but not `.codex`), all `CODEX_ORDER_*/CODEX_PROMPT_*` session docs (including
    this assessment and its execution orders), `HANDOFF_*/RESEARCH_INBOX_*` docs, root
    `*.err.log`/`*.out.log` files, and the 105KB screenshot. Decide deliberately what the
    cabinet should contain; right now the line is arbitrary.
  - **(e) It deletes `.venv`** — meaning every cabinet reinstalls Python dependencies at
    provisioning. That **elevates S7 (floor-pinned requirements)** from hygiene to clone
    correctness: a cabinet provisioned next year resolves different package versions than
    the ones you physically validated. A lock snapshot becomes a pre-clone gate.
- **Action:** patch the scrub list (a, d), fix the key check (b), make secret findings exit
  nonzero (c), and add a dependency lock (e).

### G3. There is no automated clone preflight — build one (this is the cheapest big win)
- **Impact: high · Effort: small-medium** — you already have the pattern
  (`preflight:appliance`, `release:rc` with verdicts and reports). The clone step deserves
  the same: a `preflight:clone` that scans the **entire drive** and **fails loud** on:
  any secret-shaped content (`eyJ`-JWTs, `sk-`-keys, service-role strings) anywhere outside
  the DPAPI vault; any `*.bak*` file; surviving identity files (`.aa/device_id.txt`,
  `cabinet_manifest.json`); surviving `.git`/caches/agent docs; missing must-ship items
  (`frontend/dist`, `gateway/node_modules`, `start-aa.bat`, sanitized `.env`).
- Eyeball-verification of a clone is exactly where a tired human misses one file. A script
  can't get tired, and the report artifact becomes your clone evidence trail.

### G4. First-boot identity and vault portability must be PROVEN on clone #1
- **Impact: high · Effort: medium (mostly testing, not coding)**
- The scrub deletes `.aa/device_id.txt` and sets `DEVICE_SERIAL=UNPROVISIONED` — good. What
  must be proven end-to-end on the first real clone: a fresh cabinet **generates a new
  identity, registers as a NEW cabinet row, and heartbeats distinctly** (not as a ghost of
  the master). `register_cabinet.py` requires `AA_CABINET_ID`/`AA_DEVICE_ID`/device_id.txt
  and errors without one — so something at first boot must create it; verify which service
  does, and that it happens before registration.
- **DPAPI caveat:** `clean_for_clone` step 9.7 treats `.aa\credentials.dat` as a good sign
  at clone time — but DPAPI ciphertext is bound to the Windows machine/user that encrypted
  it. If cloning is a **file-level copy to different hardware/Windows**, the vault will NOT
  decrypt on the cabinet and the app silently falls back to whatever plaintext remains. If
  cloning is a **full-disk image** (Windows included), it likely decrypts. Which one is true
  decides whether `encrypt_secrets.py` must run per-cabinet at provisioning. Prove it on
  clone #1 before fleet-scale.

### G5. Decide the credential tier that ships
- **Impact: high if cabinets go to customers; medium if in-shop only · Effort: medium**
- The live `.env` carries `SUPABASE_SERVICE_ROLE_KEY`/`SUPABASE_SERVICE_KEY`, and
  `register_cabinet.py` *prefers* service keys over anon. A service-role key is full
  database access for the entire fleet's backend; on a customer's cabinet it's extractable
  by anyone with a screwdriver. The architecture already has the right shape (edge
  functions with auth, anon key, device-id propagation) — the goal state is: **no
  service-role key on the golden image, period.** Privileged writes (heartbeat, scores,
  registration) go through edge functions or RLS-scoped policies instead.
- **Action:** inventory which backend writes actually require service-role today, then
  migrate them; until then, this is the strongest argument for G3's whole-drive secret scan.

### G6. Settle the update path BEFORE cutting the image
- **Impact: high (sequencing) · Effort: decision now, work later**
- `UpdateAssistant` handles `PING`/`RUN_PREFLIGHT`/`RESTART_BACKEND`; remote update
  apply/rollback is explicitly fast-follow. That's fine — but it means the realistic fix
  channel for early cabinets is **re-cloning**. Consequence: every Tier-1 truth fix and
  P-series idle fix you intend cabinets to have should land **before** the image is cut,
  because afterward each one costs a re-clone or waits for the update channel to exist.

### Priority changes to the original findings

| Item | Change | Why |
|---|---|---|
| SEC-1 | ↑ even higher | Both clone pipelines ship the `.bak` JWT files today (G2a) |
| Q1 (score outbox) | ↑ | On fielded cabinets, silent score loss is customer-facing and unpatchable without G6 |
| Q2 (autostart) | ↑ | The installer's choice is what every cabinet boots forever |
| S7 (dependency lock) | ↑↑ from Tier 3 to pre-clone gate | Scrub deletes `.venv`; cabinets reinstall deps at provisioning (G2e) |
| P1/P2 (heartbeat) | ↑ | ×N cabinets: every cabinet burns the 30s USB/MAME sweep, and N heartbeats/30s hit one Supabase project |
| P3 (Realtime retry) | ↑ | ×N cabinets producing the same forever-noise |
| Q12 (57MB in git) | ↓ for the image (scrub removes `.git`), unchanged for the dev repo/GitHub backup | |
| Q11 (root sweep) | partially absorbed by G2d | Doing Q11 in the dev repo is still cleaner than relying on the scrub |

### Revised sequencing (replaces the original table's framing)

| Phase | When | Items |
|---|---|---|
| 0. Security | This week | SEC-1 **plus G2a/G2b/G2c** (scrub gaps — small edits to one script) |
| 1. Truth fixes | Next session | Q1, Q2, Q3, Q4, Q9 (unchanged) |
| 2. Clone gate | Before ANY image is cut | **G1 (one pipeline), G3 (clone preflight), S7 (dep lock), G5 decision, G6 decision** |
| 3. Pre-image cleanup & perf | After physical validation, before image cut | Q5, Q6, Q10–Q13, P1, P2, P3, P5, P6, P8, P9 |
| 4. Clone #1 proof | First clone | **G4** (identity + vault + registration end-to-end) — treat as a physical-validation lane like Gunner/Blinky |
| 5. Consolidations | Post-clone, via update channel or next image rev | C1–C8, P4, P7, S-series |

The logic: phases 0–3 are cheap now and N× later. Phase 5 deliberately moves the riskier
consolidation work *after* the first image, so refactors never race the clone deadline.

---

*Assessment produced 2026-06-09 by four independent read-only review agents (backend,
frontend+gateway, repo hygiene, runtime/performance), synthesized by Claude. Golden-drive
addendum added same day after Greg clarified the drive's intended role, based on a direct
read of clean_for_clone.bat, deploy-to-golden.bat, and register_cabinet.py. No prior audit
findings were consulted. No code was modified.*
