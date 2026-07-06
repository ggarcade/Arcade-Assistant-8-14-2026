# Audit Evidence Freshness Verification — 2026-06-14

**HEAD:** db88ba6 (LORA-ALLGAMES-CLEAR-01). **Branch:** chore/golden-prep-2026-06.
**Scope:** every defect/active/latent/plan claim in 10 audit directories under `docs/audits/`, verified against **actual source at HEAD** (not the audit's line numbers), cross-referenced to the git log, then **adversarially re-checked to flip each verdict**.
**Method:** 20 agents — one verifier + one adversarial challenger per audit. The challenger's job was to catch the two dangerous failure modes: a **false STILL_BROKEN** (writes a work order for done work — the LORA-10 mistake that motivated this) and a **false ALREADY_FIXED** (drops a real defect). This document is read-only; no source, test, config, or commit was changed.

> **Two directories the task didn't list are folded in:** `lora-voice-tts-2026-06-12/` (a real defect audit, LORA-12 voice family — verified) and excluded `docs/audits/panels/` (11 per-panel architecture references, not defect audits) and `docs/audits/change-detection-synthesis-2026-06-13/` (this advisor's own orders from 2026-06-13; all three — SS-LORA-FP-01, DEWEY-DRIFT-BG-01, READY-GATE-01 — are in tonight's git log and are verified *inside* the backend-startup audit below).

---

## The short version (read this first)

**Almost everything the audits flagged has already been fixed.** The adversarial pass flipped **12 verdicts**, every one away from "still broken":

- **PAUSE-1: 9 emulator pause-key flips were falsely PENDING.** They were executed as **drive-level config writes in PAUSE-1 R2/R3** (recorded in `ROLLING_LOG.md:8895`, live files confirmed reading `PauseOnFocusLost = True`). A source-only check can't see them. **Do not write a work order to perform these — it is already-done work.**
- **dewey-front-desk: 2 "plugin drift" defects were falsely STILL_BROKEN.** The first pass inspected only the stale `launchbox-plugin/` tree (port 31337) and missed the **committed `plugin/` tree (port 9999)** that is the actual source of the deployed DLL. No work order needed.
- **lora-menu: 1 deploy-state correction** — the All Games fix *is* in source and was even built into the working-tree dist, just never committed.

**The genuinely-remaining work is small and concentrated.** The single highest-value item is a **one-command dist rebuild + commit** that ships *two* already-written, already-tested source fixes that never reached the committed bundle: the **All Games / Clear Filters** fix and the **startup readiness gate**. After that, a cluster of **5 small backend-startup cleanups** is the only real code-defect backlog. Everything else is fixed, not-a-defect, a design decision, or a test-coverage gap.

---

## Summary Table

| Audit | Claims | Still Broken (code) | Fixed / Done | Not-a-defect | Open test/verify | Notable |
|---|---|---|---|---|---|---|
| lora-loading-state | 4 | 0 | 3 | 0 | 1 | S9/S10/S11 fixed by LORA-11+13 |
| lora-menu-behavior | 4 | 0 (1 **deploy gap**) | 1 | 1 | 1 | All Games fix in source, **not committed dist** |
| overlay-boot-reveal | 11 | 0 | 3 | 2 | 6 | OVERLAY-1 fixed it; 6 small test pins missing |
| pause-1 | 16 | 0 | 10 | 3 | 2 | **9 false-PENDING flipped to DONE**; 2 real open |
| summon-2-clearing | 9 | 0 | 9 | — | 0 | fully closed; 1 provenance caveat |
| dewey-front-desk | 7 | 0 | 4 | 2 | 0 (1 live) | **2 plugin defects flipped to not-broken** |
| **backend-startup** | 11 | **5 (+1 deploy gap)** | 2 | 1 | 1 (dist test) | **the real backlog lives here** |
| scorekeeper-sam-extraction | 7 | 0 | 7 | — | 0 | refactor fully done — but see ⚠ below |
| console-wizard-architecture | 7 | 0 | 7 | — | 0 | WIZ-EXTRACT R1-R3 done; 165 tests pass |
| lora-voice-tts | 9 | 0 | 2 | 6 | 1 | LORA-12 R1 fixed both; in committed dist |

⚠ **Cross-agent discrepancy to verify (not a verdict):** while testing lora-menu, the adversarial agent ran the root `npm test` and saw **3 failures in `scorekeeperActionSafety.spec.js` and `scorekeeperLivePathStatic.spec.js`**, attributed to SAM-EXTRACT refactor fallout. The dedicated scorekeeper-sam-extraction audit only ran `vite build` (which passes) and did **not** run those specs, so it reported the refactor clean. These two observations don't conflict — they tested different things — but the 3 failing specs are **unconfirmed by a direct run** (this audit honored "no test runs"). **Action: run those two specs before trusting "SAM-EXTRACT fully done."**

---

## Recommended Order of Operations

Ordered by dependencies first, then risk-adjusted value.

1. **Dist rebuild + commit (the missing "R2").** `cd frontend && npx vite build`, commit `frontend/dist`. **One commit ships two source fixes that are currently invisible on a clean checkout:** the All Games / Clear Filters clear-all (`db88ba6`) and the startup readiness gate (`7e58e38`). Add a test asserting the shipped bundle contains the gate string so the deploy gap can't recur. **Smallest effort, highest user-visible value, fixes a Rule-2 committed≠deployed lie.** No dependencies.
2. **Backend-startup small mechanical cleanups (batch).** All independent, all small: move plugin preflight off the ready path; bind backend to `localhost` not `0.0.0.0`; delete the dead `_legacy_blocking_lifespan` + duplicate registration block; correct the stale "<3s for 14k games" docstring. Pure, low-risk, high-clarity.
3. **Cabinet registration timeout + fail-loud (medium).** Add a bounded timeout around the Supabase round-trips on the ready path and surface the failure (it currently fails silently). Needs care not to break registration ordering.
4. **PAUSE-1 hide-path focus restore (verify-then-fix).** Live-verification question first (Greg's hands): does the game regain focus / auto-unpause when the overlay hides? If not, a small focus-restore on the hide path. Pending live acceptance per `ROLLING_LOG.md:8900`.
5. **Verify the 3 scorekeeper spec failures (⚠ above)** — confirm/deny the SAM-EXTRACT test fallout.
6. **Test-coverage gaps (decide infra first).** The overlay has 6 small source-contract pins missing. The LoRa mounted-runtime tests are **blocked on missing frontend test infra** (no `@testing-library/react`, no jsdom/babel transform — the supposed working `ConsoleWizardPanel.test.jsx` pattern does not even run). Decide whether to invest in frontend test infra; until then "write a mounted test" is infra work, not a quick test.
7. **Design / cleanup (low priority).** Ownership ruling for the 8 emulator lanes with no native focus-loss key (app-level pause/mute strategy). Optional Rule-2 hygiene: remove the stale `launchbox-plugin/` (31337) dead tree; note the un-versioned Hypseus rebind.

---

## Detailed Findings

### backend-startup-audit-2026-06-13 — the real backlog
All 11 verdicts survived the adversarial challenge (no flips). Two of tonight's three commits are complete; the third has a deploy gap; five findings are genuinely unaddressed.

| Finding | Verdict | Effort | Evidence at HEAD |
|---|---|---|---|
| SS-LORA-FP-01 signature gate | **ALREADY_FIXED** | — | `launchbox_parser.py:608-629` (mismatch→reparse, 30d backstop, signature-absent→7-day fallback); fail-safe; commit `16f8ef8` |
| DEWEY-DRIFT-BG-01 staleness off ready path | **ALREADY_FIXED** | — | `app.py:914` `asyncio.create_task(...)`; `ready=True` at `:1006` doesn't await it; commit `5eeee5c` |
| READY-GATE-01 | **PARTIALLY_FIXED (deploy gap)** | small | Source committed (`StartupGate.jsx`, `main.jsx:67-69`, gates on `details.ready===true`). **But `7e58e38` touched no dist;** committed `dist/index.html`→`index-f2bcf2d8.js` has **0** gate markers; the gate-bearing `index-956fdc81.js` is untracked. Rule-2. → **Item 1** |
| Plugin preflight on ready path | **STILL_BROKEN** | small | `_run_plugin_preflight` awaited inline `app.py:910` before `ready=True`; retries up to ~6s when plugin closed |
| Cabinet registration on ready path, no timeout, silent fail | **STILL_BROKEN** | medium | `app.py:911` awaited inline; `register_cabinet_async` (`cabinet_registration.py:286`) has no `wait_for`/timeout; failure logged-only, not surfaced |
| Backend binds 0.0.0.0 | **STILL_BROKEN** | small | `app.py:1254-1258` `host="0.0.0.0"`; reachable off-box / co-resident containers |
| Dead `_legacy_blocking_lifespan` + dup registration | **STILL_BROKEN** | small | Defined `app.py:281-632`, referenced nowhere (live lifespan at `:1109`); dup reg block at **`:548-564`** (audit said 548-590 — minor range correction) |
| Stale "<3s for 14k games" docstring | **STILL_BROKEN** | small | `launchbox_parser.py:5-7`; recorded cold parse was 362s — Rule-2 honesty defect |
| Open WebUI :3000 conflict | **NOT_A_DEFECT** | — | No Open WebUI ref anywhere in repo; deployment-topology, not code |
| Startup test coverage | **DONE** | — | 3 committed tests; **no test asserts dist contains the gate** — which is why the deploy gap passed green |

### lora-loading-state-2026-06-12 (LORA-10-AUDIT)
- **S9 timeout-abort / S10 restart-window / S11 stale warmup-error stranding** — all **ALREADY_FIXED** by LORA-11 (`6348b1e`) + LORA-13 (`3c575ae`). The stale-symmetry gates (`LaunchBoxPanel.jsx:1873/1877/1881`, `3414-3416`) and the `loadedLibraryPageCacheKeyRef` mirror (`:1847`) are present, fail-loud, and in the committed dist `5180b4c5`.
- **Test gap (mounted runtime test): OPEN.** A 15-test source-contract suite exists and passes, but no mounted-panel test. **Correction to the audit's reasoning:** the claim that a working jsdom/@testing-library pattern exists (`ConsoleWizardPanel.test.jsx`) was **disproven** — that test doesn't run (`SyntaxError: Cannot use import statement outside a module`; root jest is `testEnvironment:node, transform:{}`, libraries absent). Closing this needs **test-infra work**, not just writing a test.

### lora-menu-behavior-2026-06-13 (LORA-12-AUDIT menu)
- **S1 fetch-success ref mirror: ALREADY_FIXED** (LORA-13; in committed dist — durable).
- **S2 All Games incomplete clear: source FIXED, deploy gap (FLIP).** `db88ba6` added a frozen `DEFAULT_LIBRARY_FILTERS`, a six-dimension `handleClearAllFilters` (`:2705-2715`), and a Clear Filters button — with a passing test. The first pass said "live cabinet still runs OLD two-dimension behavior" from `git show --stat` alone; the challenger found the gateway serves the **on-disk** dist (`server.js:288,326`) and a full uncommitted rebuild was present (then got reverted mid-session by an external process — proving it's **fragile because uncommitted**). **Durable fix = rebuild + commit dist → Item 1.**
- **S3 starts-with-letter: NOT_A_DEFECT.** No letter-filter anywhere; `/games` (`launchbox.py:2790-2803`) has no such param; free text falls through to honest search. Missing feature, explicitly scoped out.
- **S4 mounted test: OPEN** (same infra blocker as LORA-10).

### overlay-boot-reveal-2026-06-12 (OVERLAY-1-AUDIT)
- **Overlay born-visible + click-intercept + second-instance reveal: all ALREADY_FIXED** by OVERLAY-1 (`e76a868`): `main.cjs:50` `isVisible=false`, `:158` `show:false`, `:176` `setIgnoreMouseEvents(true)`, `:477-480` second-instance hidden guard. Each carries a WHY comment; fails toward hidden.
- **2 plan items (hidden-start flag, reveal-on-ready): NOT_A_DEFECT** — superseded by making hidden-start unconditional; reveal works structurally because `isVisible=false` routes the first hotkey through the SHOW branch.
- **6 test gaps OPEN** (small each): no test pins `show:false`, initial `isVisible=false`, startup mouse pass-through, boot-vs-summon, duplicate-instance-hidden, preflight hidden-intent. `e76a868` touched only `main.cjs`. *(Note: PAUSE-1 later added `win.focus()` to the reveal path — a deliberate feature, not a regression.)*

### pause-1-audit-2026-06-12
- **OVERLAY-FOCUS-RUNG: ALREADY_FIXED** (PAUSE-1 R1 `899737f` — `main.cjs:115` `win.focus()` on reveal, the trigger the whole wave depends on).
- **9 emulator pause-key flips (Dolphin ×3, PCSX2, PPSSPP ×2, Yuzu ×2, DuckStation): FLIPPED PENDING→DONE.** Executed as drive-level writes in PAUSE-1 R2/R3 (`ROLLING_LOG.md:8895`); live `.ini` files confirmed (`PauseOnFocusLost/Loss = True`, backups under `.aa/backups/20260613/`). **DO NOT WORK-ORDER THESE.**
- **HIDE-PATH-FOCUS-RESTORE: OPEN (verify-then-fix, medium).** Overlay hide (`main.cjs:271-290`) never restores focus to the game window → game may not auto-unpause on dismiss. Pending live acceptance (`ROLLING_LOG.md:8900`). → **Item 4.**
- **GAP-NO-NATIVE-PAUSE-KEY: OPEN (design).** MAME, Hypseus, Model 2, Super Model, Cemu, Redream, RPCS3, TeknoParrot expose no native focus-loss key — need an app-level pause/mute strategy or ownership ruling.
- F9 collisions + missing-exe observations: **NOT_A_DEFECT** (summon moved to backslash; install observations).

### summon-2-clearing-2026-06-12 (SUMMON-2 R0)
- **Fully closed.** Hypseus backslash collision rebound to `SDLK_END` (live `hypinput.ini:23` confirmed); all own-actor migrations landed (R1-R5 `529ca23..c1458d0`): `main.cjs` binds `\`/`Ctrl+\`, `hotkey_manager.py:17` default `\`, docstrings F9-free; tests pass; dist rebuilt. **Caveat:** the Hypseus rebind is an out-of-repo drive edit with **no visible backup file and no git trace** — provenance rests on live file state only.

### dewey-front-desk-2026-06-12 (DEWEY-14-AUDIT)
- **Launcher-overlay defect: ALREADY_FIXED** (DEWEY-15 `a143d05` — `start-aa.bat` launches/reuses the sidecar, fails loud, "launched separately" gone, pinned by `test_preflight_appliance.py`).
- **Rule-1 "200-with-empty-answer": ALREADY_FIXED** (`dewey_chat.py:2108-2110` raises on empty; `:2154-2179` logs+retries+visible fallback; constant `:382-385`). No silent swallow.
- **2 plugin "drift" defects: FLIPPED STILL_BROKEN→not-broken.** The deployed 9999 DLL's source **is committed** — at `plugin/` (`HttpBridge.cs:19` port 9999, `Plugin.cs:79/105/107` emits the exact audit-log strings, `deploy.ps1` builds+installs it). The first pass only read the stale `launchbox-plugin/` (31337) tree. Backend client targets 9999 (`launchbox_plugin_client.py:24`). **Residual = optional dead-tree cleanup** of the obsolete `launchbox-plugin/` tree (two contradictory plugin trees is itself a Rule-2 smell).
- **DEWEY-13 vision + COACH-1 coaching: DONE**, fully wired and fail-loud. Electron/hotkey liveness: **PENDING-LIVE** (runtime acceptance, not a code defect).

### scorekeeper-sam-extraction-2026-06-13 (refactor plan)
- **All 4 extractions (bracketHelpers, LeaderboardRankRow, useSamVoice, useTournament) + both dead-code removals: DONE** (`238f38c/952f1c0/39e4474/5ea1737`). Every moved symbol is gone from the panel and present in its module; `vite build` passes. **But see the ⚠ cross-agent discrepancy** — 3 scorekeeper spec failures were observed by a different agent and are unverified here.

### console-wizard-architecture-2026-06-13 (evidence + plan)
- EVIDENCE.md is a **read-only inventory (NOT_A_DEFECT)**. All 3 hook extractions (useWizardVoice, useWizardGamepadDiagnostics, useCemuControllerProfile) **DONE** (WIZ-EXTRACT R1-R3); Option-B props (no circular import); **165/165 console-wizard tests pass**; `vite build` clean. Nothing open.

### lora-voice-tts-2026-06-12 (LORA-12-AUDIT voice)
- **Both real defects FIXED** by LORA-12 R1 (`75223aa`): MediaRecorder dead-air now has three bounded timers with visible chat+toast (`useVoiceRecording.js:21-24,136-144,313-330`); dead TTS now maps error codes to actionable copy (`buildLoraVoiceFailureCopy`, `LaunchBoxPanel.jsx:82-132`), all codes genuinely thrown by `ttsClient.js`. Fail-loud, no silent swallow. **In committed dist** (`5180b4c5` + `ttsClient-512cfa35.js` contain the R1 strings) — committed==deployed holds. The other 11 hypotheses were refuted/inconclusive/observations (NOT_A_DEFECT).

---

## Consolidated open-work list (what tomorrow's orders draw from)

| # | Item | Type | Effort | Dep |
|---|---|---|---|---|
| 1 | Rebuild + commit `frontend/dist` → ships All Games clear-all **and** readiness gate; add dist-content test | deploy gap (Rule-2) | small | none |
| 2 | Plugin preflight off ready path | code | small | none |
| 3 | Bind backend to localhost | code | small | none |
| 4 | Delete dead `_legacy_blocking_lifespan` + dup reg block | code | small | none |
| 5 | Fix stale "<3s/14k games" docstring | code (Rule-2) | small | none |
| 6 | Cabinet registration: bounded timeout + fail-loud | code | medium | none |
| 7 | PAUSE-1 hide-path focus restore | verify→code | medium | live test |
| 8 | Verify 3 scorekeeper spec failures (SAM-EXTRACT fallout?) | investigate | small | run specs |
| 9 | Overlay hidden-start contract tests (×6) | test | small each | none |
| 10 | LoRa mounted-runtime test **infra** (jsdom/@testing-library/babel) | test infra | medium | decision |
| 11 | App-level pause/mute for 8 no-native-key lanes | design/ownership | — | ruling |
| 12 | Remove stale `launchbox-plugin/` 31337 dead tree | cleanup (Rule-2) | small | none |

**Do NOT work-order (already done — this audit's catch):** the 9 PAUSE-1 emulator pause-key flips; the 2 dewey plugin "drift" defects; the LORA-10/12 stranding + voice/TTS defects; the SAM/WIZ extractions.

---

*Read-only verification. No source, test, config, or database changed; no commits. Verification workflow run id: wf_99f60fa4-fbd (20 agents, 10 verifier + 10 adversarial). HEAD db88ba6.*
