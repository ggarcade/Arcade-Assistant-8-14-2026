# Golden Drive Execution Plan
**Created:** 2026-06-09 · **Owner:** Greg · **Advisor:** Claude (writes orders, reviews results)
**Source findings:** `docs/optimization-assessment-2026-06-09.md` (IDs: SEC, Q, C, P, S, G)
**Supersedes:** `CODEX_ORDER_SEC1_Q1_Q2_2026-06-09.md` (its three items are now WO-01/02/03)

---

## HOW TO USE THIS PLAN (read this first)

1. Work orders are executed in **advisor-authorized batches** (updated 2026-06-09 after
   the executor proved reliable on WO-01/02): normally **two orders per batch**, up to
   three when all are trivial. The advisor names each batch in the go-ahead message.
2. Copy the **STANDING RULES** block plus the **work orders in the authorized batch**.
   Paste together into your executor LLM as a single message.
3. Batch discipline: orders run **sequentially** inside the batch, **one commit per
   order**, one report **section per order** with its own verification output. A STOP
   condition on any order halts the entire batch — never "skip and continue."
4. Batches never cross a phase boundary. Hazard-class orders (clone scripts, installers,
   deletion of tracked code) cap the batch at two, with the hazardous order LAST.
5. Paste the executor's full report back to the advisor (Claude) for review. Only after
   sign-off, check the boxes and move on.
6. Work orders for Phase 3 and later are intentionally **not written yet** — they cite line
   numbers, and line numbers drift as earlier work lands. When a phase opens, ask the
   advisor: *"Write the order for WO-NN"* and it will be drafted against the current code.

**The rule that matters most now:** one batch, one report, one review — and inside the
batch, every order stands alone.

---

## PROGRESS TRACKER

| Done | Order | What | Phase |
|---|---|---|---|
| ☑ | WO-01 | Delete secret-bearing .bak files (SEC-1) — done 2026-06-09, no commit (untracked) | 0 — Security |
| ☑ | WO-02 | Fix score outbox data loss (Q1) — done 2026-06-09, commit 5a3fb47 | 0 — Security |
| ☑ | WO-03 | Fix autostart launcher target (Q2) — done 2026-06-09, commit 4ce4aca | 0 — Security |
| ☑ | WO-04 | Close the clone-scrub gaps (G2a/b/c) — done 2026-06-09, commit cc62462 | 0 — Security |
| ☑ | WO-05 | Log unhandled backend errors (Q3) — done 2026-06-09, commit 1b1eb08 | 1 — Truth fixes |
| ☑ | WO-06 | Unknown /api/* must return 404 (Q4) — done 2026-06-09, commit a4472a7 | 1 — Truth fixes |
| ☑ | WO-07 | Fix TTS voice-profile lies (Q9) — done 2026-06-09, commit 2b09009 | 1 — Truth fixes |
| ☑ | D1–D4 | **Decided 2026-06-09: full-disk image / customers eventually / re-clone until Fleet update is real / nothing internal ships** | 2 — Clone gate |
| ☑ | WO-08 | One canonical clone pipeline (G1) — done 2026-06-09: first pass 33d2c90 (stale D1), corrected by WO-08R commit 3607450; runbook = docs/clone-procedure.md; golden-drive\ docs superseded | 2 — Clone gate |
| ☑ | WO-09 | Build the clone preflight script (G3) — done 2026-06-09, commit 0d9c9fe; dev drive correctly reports BLOCKED (359 blockers) | 2 — Clone gate |
| ☑ | WO-10 | Lock backend dependencies (S7) — done 2026-06-09, commit 4e333f0 | 2 — Clone gate |
| ☑ | WO-25 | Scrub internal docs at clone time (D4/G2d) — done 2026-06-09, commit 1df9201; pre-check kept runtime-referenced prompts\ and docs\ | 2 — Clone gate |
| ☑ | WO-28 | Drive-level inventory (G8) — done 2026-06-10, commit f6c0401; report in docs/release-readiness/ | 2 — Clone gate |
| ☑ | WO-27 | Scrub drive-level identity + dead .git + helper quoting (G7/G8) — done 2026-06-10, commit bfda317; diff verified by advisor | 2 — Clone gate |
| ☑ | D5 | **Decided 2026-06-10:** A) config\/configs\ ship as-is; B) state\/logs\/Arcade Assistant\profiles\/prompts\ keep dirs, reset contents at clone time; C) backend\/frontend\/templates\/fleet-console\/golden-drive\/launchbox-plugin\/.vscode\ scrub at clone time, deletable from master; D) .git resolved by Antigravity archive move (see EXT-2) | 2 — Clone gate |
| ☑ | WO-31 | Implement D5 groups B+C + ScoreKeeper detection edge — done 2026-06-10, commit b03639b; advisor reviewed the committed diff directly and approved (incl. the guard-before-confirm reorder) | 2 — Clone gate |
| ☐ | WO-30 | Unify the identity root + migrate drive-root state\/logs\ writers to one deterministic home (root cause from WO-27 pre-check: drive_root.py falls back to AA_DRIVE_ROOT while run-backend/run-gateway set AA_IDENTITY_ROOT=repo) — stub, order on request | 3 |
| ☑ | EXT-2 | **Drain COMPLETE 2026-06-10 10:30 AM** — advisor resumed the move with Greg's authorization; final 67.0 GB / 10,403 files transferred in 28 min, zero failures; `W:\Arcade Assistant Master Build\.git` no longer exists. Residual: the archive holds ~492 GB of "extras" from the zombie-vs-mover duplication — flag to Antigravity for its own archive dedup. Watch item: nothing should recreate .git at the drive root (orphan-snapshot caution stands; WO-09 preflight blocks it from shipping regardless) | 2 — Clone gate |
| ☐ | WO-26 | Remove service-role key from image (G5) — **hard gate before customer clones** | 2 — Clone gate |
| ☐ | WO-29 | Narrow what ships in docs\ (runtime refs force docs\ to ship whole today, internal plans included) — stub, order on request | 3 |
| ◐ | EXT-1 | Drive Manager overhaul **COMMITTED 2026-06-10** (`15bae39` on its master: 13 files, py_compile + vite build clean — Antigravity). **Proof clone STOOD DOWN 2026-06-10 (~12:31):** the hard-gate inventory found I: holds
Greg's Xbox (~1.77 TB) and Xbox 360 (~1.71 TB) libraries — robocopy /MIR to the drive
root would have destroyed them. Greg declined both workarounds. REAL FINDING (EXT-3
below): the Drive Manager UI only targets drive roots; it needs a subfolder-target
option before it can safely clone to non-empty drives. Tool remains UNPROVEN for
clone #1; Greg mentioned a separate cloning program on C: for "the actual drive copy" —
**canonical-tool question OPEN as D6** (the runbook currently names the Drive Manager). | NOTE: this scratch clone proves the TOOL (copy+verify integrity), not clone-readiness — the preflight will rightly report BLOCKED on a raw dev copy; that is expected and fine for EXT-1 | 4 — Clone proof |
| ☐ | WO-11..22 | Pre-image cleanup & perf (stubs below; orders written when phase opens) | 3 |
| ☐ | WO-23 | Clone #1 proof checklist (G4) — mostly human steps | 4 |
| ☐ | (later) | Consolidations C1–C8 — after first image ships | 5 |

---

## STANDING RULES (copy this block with EVERY work order)

```
STANDING RULES — these override anything else you believe about how to work.

You are an execution coder for the Arcade Assistant golden-drive project.
- Repo root: W:\Arcade Assistant Master Build\Arcade Assistant Local
- Environment: Windows 11, PowerShell. Python venv at .venv. Run tests as
  `python -m pytest` from the repo root.
- All work happens on branch `chore/golden-prep-2026-06`. If that branch does
  not exist yet, create it (exactly once) from branch
  `codex/appliance-readiness-2026-06-08`. Every later order commits to
  `chore/golden-prep-2026-06`.
- MANDATORY FIRST STEP every session: read CODE_STANDARD.md at the repo root.
  Fail loud. Don't lie. Leave the why. Verify before claiming done.

Conduct:
1. Do EXACTLY the work order(s) in this message, in the order given, and nothing
   else. No refactors, no formatting, no "while I'm here" fixes. If you notice
   another problem, write it in your report; do not touch it. If a STOP condition
   triggers on any order, halt the remaining orders in the batch and report what
   was completed.
2. Before editing any file, re-read the lines the order cites. If the code does
   not match the order's description, STOP that item and report the difference.
   Do not adapt or improvise.
3. If anything in the order is ambiguous to you, STOP and ask. Choosing an
   interpretation yourself counts as failure, even if you guess right.
4. One commit per work order unless the order says otherwise. Commit message
   starts with the order ID (e.g. "WO-02: ...").
5. Run every verification step listed and paste the VERBATIM output in your
   report. "It should work" is not verification.
6. Never: push to any remote, touch frontend/dist, modify or print the live .env,
   print any secret value (describe shapes only, e.g. "a JWT-shaped eyJ... value"),
   start/stop/restart any running service, or run clean_for_clone.bat or any
   installer on this machine.
7. End every report with: `git status --short` output, `git diff --check` output,
   an accounting of every changed file, and anything you saw that contradicts the
   order. A truthful partial beats an improvised whole.
8. THE PLAN DOCUMENT ON DISK IS THE SOURCE OF TRUTH
   (docs/golden-drive-execution-plan-2026-06-09.md). Before starting any
   batch, re-read its DECISIONS section and the current text of each order in
   the batch. If the pasted authorization message contradicts the plan
   document in any way, the plan document wins - STOP and report the conflict
   instead of executing either version. (Added after WO-08's first pass was
   executed against a stale authorization block carrying a superseded D1.)
9. IDENTIFY YOURSELF AND DELIVER THE REPORT. Every report begins
   "Executor: <Codex|Antigravity>". A commit is not complete until its report
   has reached the advisor - work that lands without a report gets reviewed
   from the raw diff, which slows everyone. (Added 2026-06-10 after three
   commits arrived with no report and no executor identity.)
```

---

# PHASE 0 — SECURITY (do this week)

## WO-01 — Delete secret-bearing .bak files (finding SEC-1)

```
WORK ORDER WO-01 (finding SEC-1) — delete secret-bearing backup files. No commit expected.

Files (all at repo root):
  .env.bak-20260604-162414
  .env.bak-20260604-181726
  register_cabinet.py.bak-20260604-181726

Steps, in order:
1. Create the working branch per STANDING RULES if it doesn't exist yet.
2. For each of the three files, run: git ls-files --error-unmatch <file>
   EXPECTED: the command FAILS for all three (they are untracked). If it
   SUCCEEDS for any file, STOP everything and report — a tracked secret file
   changes the plan.
3. Delete the three files from disk.
4. Sweep for other stray secret files: search the repo root and all
   subdirectories EXCEPT node_modules, .venv, .git for files whose NAME matches
   *.bak* or .env* — excluding exactly these four: .env, .env.example,
   .env.production, .env.template — and whose CONTENT contains the string "eyJ".
   Report any hits by FILENAME and KEY NAME only. Never print a value.
   Do not delete sweep hits; just report them.
5. Verify: list the repo root showing the three files are gone.

Report: the git ls-files results, the deletion confirmation, the sweep result
(clean, or filenames), plus this reminder to Greg verbatim: "HUMAN STEP: in the
Supabase dashboard, confirm the OLD service-role key from these backups is
revoked, not just replaced."
```

## WO-02 — Fix score outbox data loss (finding Q1)

```
WORK ORDER WO-02 (finding Q1) — the score outbox must never delete scores that
failed to upload.

File: backend/services/supabase_client.py
Where (as of 2026-06-09): function flush_outbox(), lines ~674-688. Each spooled
row insert is wrapped in `except Exception: pass`, then `scores_path.unlink()`
runs UNCONDITIONALLY — if Supabase rejects every row, all offline scores are
silently destroyed. The telemetry block directly above (lines ~662-673) shows
the correct pattern ("keep file for next attempt").
Per STANDING RULES: re-read first; STOP if it doesn't match.

Required behavior after your change:
1. Each spooled score row is attempted, with per-row success/failure tracked.
2. Every failure is logged with context: a non-secret row identifier
   (game/score/timestamp) and the real exception. Use a specific exception
   scope, never a bare `except: pass`.
3. The spool file is deleted ONLY if every row succeeded.
4. On partial/total failure, the spool file retains exactly the failed rows
   for the next attempt (match the telemetry block's approach for consistency).
5. A malformed/unparseable line is logged with context and NOT re-spooled
   (a permanently bad line must not wedge the outbox forever). Leave a one-line
   WHY comment explaining that choice.

Tests: create backend/tests/test_supabase_outbox.py following the existing
conventions in backend/tests/ (no live services; stub the Supabase client).
Minimum three cases: all-fail (file kept with rows, failures logged),
all-succeed (file removed), partial-fail (only failed rows remain).

Verify and paste verbatim output:
  python -m py_compile backend/services/supabase_client.py
  python -m pytest backend/tests/test_supabase_outbox.py -q
  Also: search backend/tests for existing tests importing supabase_client;
  if any exist, run them and paste the result.

Commit: "WO-02: preserve score outbox rows when upload fails (Q1)"
```

## WO-03 — Fix autostart launcher target (finding Q2)

```
WORK ORDER WO-03 (finding Q2) — the autostart installer must register the
canonical launcher.

File: scripts/install_autostart.ps1
Where (as of 2026-06-09): line ~7 reads
  $launcher = Join-Path $Root 'Start-Arcade-Assistant-8787.bat'
That is the DEV launcher. README, ARCHITECTURE.md, and the project's own
deployment docs name start-aa.bat as the canonical production launcher.
Per STANDING RULES: re-read first; STOP if it doesn't match.

Steps:
1. Confirm start-aa.bat exists at the repo root.
2. Change the installer to register start-aa.bat instead.
3. Read ALL of install_autostart.ps1 and Install-AutoStart.bat. If anything
   else assumes the old launcher (window title, arguments, working directory),
   report it; change only what is required for start-aa.bat to be registered
   correctly.
4. At the changed line, add a one-line WHY comment: start-aa.bat is the
   canonical golden-drive launcher; the 8787 bat is dev-only (finding Q2).

Do NOT delete Start-Arcade-Assistant-8787.bat (separate, later cleanup).
Do NOT run the installer.

Verify and paste verbatim:
- The edited lines of the script.
- Proof the script still parses without executing it, e.g.:
  powershell -NoProfile -Command "[scriptblock]::Create((Get-Content 'scripts/install_autostart.ps1' -Raw)) | Out-Null; 'PARSE OK'"

Commit: "WO-03: autostart installer registers start-aa.bat (Q2)"
```

## WO-04 — Close the clone-scrub gaps (findings G2a, G2b, G2c)

```
WORK ORDER WO-04 (findings G2a/G2b/G2c) — fix three gaps in clean_for_clone.bat.

DANGER — READ TWICE: you must NEVER execute clean_for_clone.bat on this machine.
It deletes .git, .venv, and identity files from whatever directory it runs in.
You are EDITING it only. All verification is static or against throwaway temp
files, never by running the script.

File: clean_for_clone.bat (repo root). Read the whole file before editing.

Change A (gap G2a — scrub must remove backup files):
In Step 8 ("Removing temp/debug files"), add root-level deletions for backup
files, following the existing style of that step:
  - all files at the repo root matching .env.bak*
  - all files at the repo root matching *.bak-*
Root level only — do NOT add a recursive delete for *.bak-* (it could reach
into data directories). Add a one-line REM comment: backup files have carried
live Supabase keys before; they must never ship on a clone (finding SEC-1/G2a).

Change B (gap G2b — the secret check misses the most dangerous keys):
In Step 9.8 ("Checking .env for live Tier 1 secrets"), there are findstr checks
for SUPABASE_ANON_KEY=ey and AA_PROVISIONING_TOKEN=ey. Add two more checks in
the identical style for:
  SUPABASE_SERVICE_ROLE_KEY=ey
  SUPABASE_SERVICE_KEY=ey

Change C (gap G2c — warnings must block):
Today, a found secret prints a WARNING and the script still ends with
"[OK] Drive cleaned for cloning" and exit /b 0. Required behavior instead:
1. Introduce a variable (e.g. set "CLONE_BLOCKED=") near the top of Step 9.8.
2. Every secret-check hit (all four findstr checks) sets CLONE_BLOCKED=1 in
   addition to printing its warning.
3. At the end of the script: if CLONE_BLOCKED is set, print a clearly marked
   [BLOCKED] message saying the drive is NOT safe to clone and which class of
   problem was found, and exit /b 1. Only print the [OK] line and exit /b 0
   when nothing blocked.

Verification (static only — never run the script):
1. Paste the full diff of clean_for_clone.bat.
2. Test each new findstr expression standalone: create a throwaway file
   %TEMP%\wo04_probe.txt containing the line
   SUPABASE_SERVICE_ROLE_KEY=eyFAKEFAKE, run each new findstr command against
   it, show that it matches, then show it does NOT match a line reading
   SUPABASE_SERVICE_ROLE_KEY=VAULT_MANAGED. Delete the throwaway file.
3. Walk through (in writing) the blocked path and the clean path, quoting the
   relevant lines, showing exit /b 1 vs exit /b 0.

Commit: "WO-04: clone scrub removes .bak files, checks service keys, fails loud (G2)"
```

---

# PHASE 1 — TRUTH FIXES (next work session)

## WO-05 — Log unhandled backend errors (finding Q3)

```
WORK ORDER WO-05 (finding Q3) — the backend's global exception handler must log.

File: backend/app.py
Where (as of 2026-06-09): the global exception handler at lines ~1202-1210
returns a 500 response WITHOUT logging the exception. Because a custom handler
is registered, the framework will not log it either — uncaught errors vanish.
Per STANDING RULES: re-read first; STOP if it doesn't match.

Steps:
1. Inside the handler, before building the response, log the exception with
   stack trace and request context (method + path). Use the module's existing
   logger if one exists; otherwise logging.getLogger("aa.app"). Do not include
   any header or body content in the log line (may contain secrets).
2. Do not change the response the user receives.
3. Test: create backend/tests/test_global_exception_handler.py following the
   existing backend/tests conventions: a minimal app/route that raises, assert
   the response is 500 with the existing generic body, and assert (via caplog)
   that the exception was logged with the stack trace.

Verify and paste verbatim:
  python -m py_compile backend/app.py
  python -m pytest backend/tests/test_global_exception_handler.py -q

Commit: "WO-05: global exception handler logs with context (Q3)"
```

## WO-06 — Unknown /api/* must return 404 JSON, not the web page (finding Q4)

```
WORK ORDER WO-06 (finding Q4) — stop serving the SPA HTML shell for unknown API
paths.

File: gateway/server.js
Where (as of 2026-06-09): the SPA catch-all near lines ~356-358
(app.get('*', sendSpaShell)) has no /api guard, so a mistyped API path returns
HTML with status 200 — a fake success.
Per STANDING RULES: re-read first; STOP if it doesn't match.

Steps:
1. Immediately BEFORE the catch-all (and therefore AFTER every real /api route
   is mounted), add a handler for all methods on unmatched /api/* paths that
   responds 404 with a small JSON body: an error field ("unknown API route")
   and the requested path. Add a one-line comment: unknown API paths must fail
   loud, not return the SPA shell as a fake 200 (finding Q4).
2. Confirm by reading server.js that every legitimate /api mount happens
   earlier in the file than your new handler. List them in your report.

Verify and paste verbatim:
  node --check gateway/server.js
  Then look at gateway/tests/ for an existing spec that exercises routing
  without booting the real server (in-memory express app pattern). If the
  routing logic is testable that way, add a small spec asserting GET
  /api/not-a-real-route returns 404 JSON and GET /some/page still returns the
  shell; run it and paste output. If it is NOT testable without booting the
  real server, say so plainly and do this instead: IF AND ONLY IF the gateway
  is already running on 127.0.0.1:8787, GET /api/definitely-not-real and paste
  status + content-type. If it is not running, skip and say so. Do not start it.

Commit: "WO-06: unknown /api/* returns 404 JSON instead of SPA shell (Q4)"
```

## WO-07 — Fix the TTS voice-profile lies (finding Q9)

```
WORK ORDER WO-07 (finding Q9) — one file, two small truth fixes.

File: backend/routers/tts.py
Where (as of 2026-06-09):
  - Line ~25 defines DEFAULT_VOICE = "pFZP5JQG7iQjIQuC4Bku".
  - Line ~115 re-hardcodes that same literal instead of using DEFAULT_VOICE.
  - The docstring near line ~95 claims chuck maps to voice f5HLTX707KIM4SzJYzSz,
    but the actual mapping near line ~72 is OBLxU3DhFiBOh33EeRvi.
Per STANDING RULES: re-read first; STOP if it doesn't match.

Steps:
1. Replace the duplicated literal at ~115 with the DEFAULT_VOICE constant.
2. Correct the docstring so every voice ID it mentions matches the actual
   mapping in the code. If other docstring IDs are also wrong, fix them too and
   list each correction in your report.
3. Change nothing else in the file.

Verify and paste verbatim:
  python -m py_compile backend/routers/tts.py
  python -m pytest backend/tests/test_tts_voice_profiles.py -q

Commit: "WO-07: tts.py uses DEFAULT_VOICE constant; docstring matches mapping (Q9)"
```

---

# PHASE 2 — CLONE GATE (before ANY image is cut)

## DECISIONS — answered by Greg 2026-06-09

- **D1 — Clone method (CORRECTED same day): FILE-LEVEL CLONE via the Arcade Drive Manager**
  (`C:\Users\Dad's PC\Desktop\Arcade Drive Manager` — Greg's purpose-built app wrapping
  `robocopy /MIR /MT:16`, source locked to `W:\Arcade Assistant Master Build`, with SMART
  pre-checks and file-count/size/SHA-256 post-verification). Greg confirmed each cabinet PC
  has **its own Windows install**; the cloned drive goes in as the data drive. Consequences:
  (a) the DPAPI vault is machine-bound and will **NOT decrypt on cabinets** — per-cabinet
  `encrypt_secrets.py` is a required provisioning step until WO-26 removes the need for
  privileged secrets entirely; (b) the scrub (`clean_for_clone.bat`) runs **on the TARGET
  drive after cloning**, never on the W: dev master; (c) the clone preflight (WO-09) runs
  against the target via its `--root` argument. The earlier "full-disk image" record was
  wrong about the tooling and is superseded by this entry.

**Clone-tooling fact sheet (recorded 2026-06-09):** the Arcade Drive Manager received a
27-task overhaul by Antigravity on 2026-06-09 (previously its clone/health/verification were
simulated in the UI; now wired to real backend calls). As of that session its 12 changed
files are **uncommitted and untested end-to-end** — see EXT-1 in the tracker. Its repo also
carries a 376 MB `clone_log.txt` worth pruning. The app is outside this repo and outside
Codex's mutation boundary; proving it is an Antigravity/human lane.

**Drive-level findings (verified 2026-06-09, late session):** `AA_DRIVE_ROOT` is the
"Arcade Assistant Master Build" folder — the clone unit is the whole drive tree, and the
repo is one folder inside it. Verified at the drive level:
- **G7 — DUAL CABINET IDENTITY:** two live `.aa` directories exist — `<root>\.aa\`
  (device_id.txt + cabinet_manifest.json, state written same day) AND
  `<root>\Arcade Assistant Local\.aa\` (own device_id.txt + cabinet_manifest.json, also
  current). Their manifests differ. `clean_for_clone.bat` scrubs ONLY the repo-level one —
  a cloned cabinet would inherit the master's drive-level identity. Fixed by WO-27 (scrub)
  + WO-09 blocker 3 (gate). Root cause (which code writes which .aa, and why two) should be
  answered during WO-27's pre-check.
- **G8 — DRIVE-LEVEL DEAD WEIGHT SHIPS:** a dead `.git` remnant at `<root>\.git`
  (objects-only, not a valid repo), plus legacy app-generation directories at the drive
  root (`backend`, `frontend`, `config`, `configs`, `prompts`, `templates`, `state`,
  `logs`, the "Arcade Assistant" sibling, `fleet-console`, `golden-drive`) all ride every
  clone. Disposition is Greg's decision **D5** (below); until decided, WO-09 reports them
  as warnings.
- **G9 — PRIOR CLONE DOCTRINE EXISTS:** `<root>\golden-drive\` holds six stalled planning
  docs from April (PORTABILITY_RULES.md is mostly "UNKNOWN / needs audit"). WO-08's runbook
  must absorb and supersede them so exactly one clone doctrine exists.
- **D5 (OPEN — Greg):** what happens to the G8 drive-level legacy dirs and dead .git —
  scrub at clone time, delete from the master now, or deliberately keep? CAUTION: "legacy"
  is not yet proven for every dir (drive-level `backend\` was modified 2026-05-28; something
  may still reference these). **WO-28** (read-only reference inventory, within the agreed
  read-only-parent allowance) runs BEFORE this decision: for each drive-level dir, find what
  on the drive or in the repo points at it, and report live/dead per dir with evidence.
  Until D5 is answered, the dirs ship and WO-09 reports them as warnings.
- **D2 — Recipients: CUSTOMERS, now or eventually.** Consequence: **finding G5 is a HARD
  GATE before any cabinet leaves Greg's control** — no service-role key on a shipped image,
  period. Tracked as WO-26 below.
- **D3 — Fix channel: Fleet Manager remote update is the INTENT; re-clone is the REALITY
  until it's built.** The cabinet-side UpdateAssistant can receive commands
  (PING/RUN_PREFLIGHT/RESTART_BACKEND), but a remote code-update apply/rollback path does
  not exist yet and must not be assumed. Operating rule: early cabinets get fixes by
  re-imaging; building and PROVING the Fleet update channel is its own future lane (it
  also touches the Fleet Manager app outside this repo) and must land before the fleet
  grows past what hand re-imaging can serve.
- **D4 — Docs on the image: NOTHING INTERNAL.** Consequence: the scrub gets expanded
  (WO-25) to remove architecture/process/session documentation at clone time, with a
  runtime-reference safety check so nothing the app actually loads gets scrubbed.
  **Known D4 gap (accepted for now, 2026-06-09):** WO-25's pre-check found `prompts\` and
  `docs\` are runtime-referenced (panel prompt loading; manifest validators), so both ship
  whole — meaning internal planning docs inside `docs\` (this plan, the assessment, preflight
  reports) currently ride along. `prompts\` shipping is correct (runtime asset). Narrowing
  `docs\` is tracked as WO-29 (relocate the runtime-read files or scrub docs\ selectively).
- **D5 — Drive-level directory disposition (decided 2026-06-10, from WO-28's evidence):**
  **A) Ship as-is:** `config\`, `configs\` — live runtime configuration, load-bearing.
  **B) Keep directories, reset contents at clone time:** `state\`, `logs\` (live legacy
  writers exist — see WO-30), `Arcade Assistant\profiles\` (master's personal player
  profiles must not ship), `prompts\` (delete the agent-README contents; the runtime
  fallback path stays valid and the shipping prompts live in the repo).
  **C) Scrub at clone time; deletable from the master anytime:** `backend\`, `frontend\`,
  `templates\`, `fleet-console\`, `golden-drive\`, `launchbox-plugin\`, `.vscode\`.
  **D) The 137 GB `.git`:** being archived off the clone tree by Antigravity's
  `2026-06-09-deduplication-prep` move (EXT-2 verifies completion). Root cause of its
  growth: ORPHANED agent-harness `git add -A` snapshot processes (dead parents) hashing
  the 3.21 TB tree — five were found and stopped 2026-06-10 with Greg's authorization.
  Standing caution: agent sessions must not run `git` snapshots with cwd at the drive
  root; WO-09 blocks any future `.git` regrowth from shipping.
  Implementation of B+C is WO-31.

## WO-08 — One canonical clone pipeline (finding G1) — *needs D1 answered*

```
WORK ORDER WO-08 (finding G1) — there must be exactly one documented way to
produce a cabinet drive.

GREG'S D1 DECISION (2026-06-09, corrected): the golden drive is cloned
FILE-LEVEL by the Arcade Drive Manager app at
C:\Users\Dad's PC\Desktop\Arcade Drive Manager (robocopy /MIR /MT:16, source
locked to W:\Arcade Assistant Master Build). Cabinet PCs run their own Windows;
the clone is the data drive. The runbook's flow is therefore:
  (1) Drive Manager clones W: -> target drive (its own verification must pass);
  (2) clean_for_clone.bat runs ON THE TARGET drive's repo folder - never on W:;
  (3) scripts/preflight_clone.py runs against the target via --root and must
      exit 0;
  (4) per-cabinet provisioning on first boot, INCLUDING: (a) assigning the
      cloned drive the expected drive letter so the deterministic root
      (AA_DRIVE_ROOT and every hardcoded path under it) resolves - the
      Arcade Assistant is deliberately deterministic (all emulator/config
      paths are fixed), so this one assignment is the keystone of the whole
      drive, and the gateway fails loud if it is wrong; and (b)
      encrypt_secrets.py (the DPAPI vault from W: cannot decrypt on a
      different Windows machine);
  (5) physical install.
The runbook must also record: (D2) no cabinet leaves Greg's control while a
service-role key is on the drive - hard gate referencing WO-26; (D4) internal
documentation is scrubbed at clone time per WO-25; and the EXT-1 dependency
(the Drive Manager itself is mid-overhaul, uncommitted, and must be proven
before clone #1).

Steps:
1. Write docs/clone-procedure.md: a numbered, plain-English runbook from
   "validated working drive" to "cabinet ready to power on", matching the D1
   decision. It must name: which scrub runs (clean_for_clone.bat), on WHAT COPY
   it runs (never the dev master), the clone preflight gate (WO-09) that must
   pass with exit 0, the imaging/copy step, and the first-boot provisioning
   steps (identity, vault, registration). It must also state that the clone
   unit is the whole "Arcade Assistant Master Build" tree (AA_DRIVE_ROOT), and
   absorb/supersede the six stalled planning docs in <root>\golden-drive\
   (read them; carry forward anything still true; end the runbook with a line
   declaring those docs superseded by it — do not edit or delete them, they
   are outside the repo boundary).
2. deploy-to-golden.bat currently mirrors from C:\Users\Dad's PC\Desktop\AI-Hub
   (an old source), excludes every node_modules directory including
   gateway/node_modules (which the gateway needs to run), and excludes .env
   entirely. Per the runbook you just wrote, either (a) fix it to match the
   canonical procedure exactly, or (b) delete it and note in the runbook that
   no such script exists on purpose. Choose whichever the runbook implies —
   and say in your report which you chose and why in one sentence.
3. Do not run any clone, scrub, or robocopy command. This order produces a
   document and at most one script edit/deletion.

Verify: paste docs/clone-procedure.md in full in your report.
Commit: "WO-08: canonical clone procedure documented; deploy script reconciled (G1)"
```

## WO-09 — Build the clone preflight (finding G3)

```
WORK ORDER WO-09 (finding G3) — a script that refuses to bless an unsafe drive.

Model it on the existing pattern: read scripts/preflight_appliance.py first and
copy its report/verdict style.

Create scripts/preflight_clone.py. THE SCAN UNIT IS THE WHOLE DRIVE TREE, not
the repo: the deterministic root (AA_DRIVE_ROOT) is the "Arcade Assistant
Master Build" folder, and the repo lives at "<root>\Arcade Assistant Local\"
inside it. Default --root: two directory levels above the script itself (the
Master Build root); accept --root to point at a cloned target drive's copy.

PERFORMANCE FENCE: the content trees are ~3 TB. The secret scan must SKIP
these top-level content directories entirely (list them in the report as
"skipped by design"): LaunchBox, Emulators, Roms, Console ROMs, Bios,
Gun Build, Playnite, RocketBlinky, ThirdScreen*, Tools, _INSTALL,
Dewey Images*, $RECYCLE.BIN — plus node_modules, .venv, dist, __pycache__
everywhere. Everything else under the root gets scanned.

BLOCKERS (any hit => verdict BLOCKED, exit code 1):
1. Secret-shaped content outside the DPAPI vault, within the scanned set:
   JWT shape ("eyJ" followed by 20+ base64 chars), "sk-" API-key shape, and
   the literal key names SUPABASE_SERVICE_ROLE_KEY / SUPABASE_SERVICE_KEY
   with a non-empty, non-VAULT_MANAGED, non-placeholder value. Report
   filename + key name only — NEVER the value.
2. Any file matching *.bak* or .env.bak* in the scanned set.
3. Cabinet identity leftovers AT EITHER LEVEL — this drive has TWO .aa
   directories and both carry identity (verified 2026-06-09):
     <root>\.aa\device_id.txt           <root>\.aa\cabinet_manifest.json
     <root>\Arcade Assistant Local\.aa\device_id.txt
     <root>\Arcade Assistant Local\.aa\cabinet_manifest.json
   Any of the four present = BLOCKED.
4. Dev leftovers at either level: <root>\.git (NOTE: the master currently has
   a dead .git remnant at drive level containing only an objects/ folder — it
   must not ship; detect a .git DIRECTORY by name, valid repo or not),
   <root>\Arcade Assistant Local\.git, .venv, .pytest_cache, .hypothesis
   anywhere in the scanned set.
5. Must-ship items MISSING (repo level): Arcade Assistant Local\start-aa.bat,
   ...\frontend\dist\index.html, ...\gateway\server.js,
   ...\gateway\node_modules, ...\.env (sanitized), ...\backend\app.py.
6. Must-ship items MISSING (drive level — the deterministic ecosystem roots
   per A_DRIVE_MENTAL_MODEL.md): LaunchBox\LaunchBox.exe,
   LaunchBox\Data\Emulators.xml, Emulators\ directory,
   Gun Build\Emulators\RetroArch\retroarch.exe.

WARNINGS (reported, do not block): agent/dev docs at repo root (AGENTS.md,
CLAUDE.md, GEMINI.md, GROK.md, OPENAI.md, ROLLING_LOG.md, CODEX_*.md,
HANDOFF_*.md), .codex directory, repo-root *.log files; AND drive-level
legacy app directories pending Greg's D5 decision: backend, frontend, config,
configs, prompts, templates, state, logs at <root> level, the "Arcade
Assistant" sibling directory, golden-drive\, fleet-console\.

Output: human-readable summary to stdout ending in one line
"VERDICT: READY TO CLONE" or "VERDICT: BLOCKED (<n> blockers)", plus a markdown
report written to docs/preflight/<YYYY-MM-DD>/clone-preflight-<HHMMSS>.md in
the same style as the appliance preflight reports. Exit 0 only when no blockers.

IMPORTANT: running this script against the CURRENT dev drive will and should
report BLOCKED (it has .git, .venv, live keys). That is correct behavior —
it is a gate for cloned copies, not the dev master.

Tests: tests/test_preflight_clone.py using temporary directories that mimic
the Master Build layout (a root containing "Arcade Assistant Local\" plus
LaunchBox\Data\ stubs): one fixture arranged to pass (verdict READY, exit 0),
one with a planted fake "eyJ..." file (BLOCKED), one with a planted .env.bak
file (BLOCKED), one with a drive-LEVEL .aa\device_id.txt planted (BLOCKED —
this is the case the old scrub missed), one missing
Arcade Assistant Local\frontend\dist\index.html (BLOCKED). Follow conventions
of the existing tests/test_preflight_appliance.py.

Verify and paste verbatim:
  python -m py_compile scripts/preflight_clone.py
  python -m pytest tests/test_preflight_clone.py -q
  python scripts/preflight_clone.py   (against the dev drive — expect BLOCKED;
  paste the summary; confirm no secret VALUES appear in the output or report)

Also add an npm script "preflight:clone" to package.json mirroring how
"preflight:appliance" is wired.

Commit: "WO-09: clone preflight gate with fail-loud verdict (G3)"
```

## WO-10 — Lock backend dependencies (finding S7, elevated by G2e)

```
WORK ORDER WO-10 (finding S7) — cabinets reinstall Python deps at provisioning
(the scrub removes .venv), so the exact validated versions must be recorded.

Steps:
1. Generate a lock snapshot from the project venv:
   & .venv\Scripts\python.exe -m pip freeze > backend\requirements.lock.txt
   Open the result and confirm it contains pinned == versions and no editable/
   local-path entries (lines starting with -e or containing file://). If any
   exist, report them and STOP for advice.
2. Add a 3-line header comment to backend/requirements.txt (keep its contents
   otherwise unchanged): requirements.txt = intent (floors);
   requirements.lock.txt = the exact versions validated on the golden drive;
   cabinets install from the lock.
3. Read install-cabinet.bat and any script the clone runbook (WO-08) names for
   provisioning. Find where pip install runs. Change it to install from
   backend\requirements.lock.txt when that file exists, falling back to
   requirements.txt with a loud warning when it doesn't. Keep the edit minimal;
   quote the before/after lines in your report.

Verify and paste verbatim:
  First and last 10 lines of backend/requirements.lock.txt
  The edited provisioning lines
  python -m pip check   (run with the venv's python; paste output)

Commit: "WO-10: lock validated dependency versions for cabinet provisioning (S7)"
```

## WO-25 — Scrub internal documentation at clone time (decision D4) — HAZARD-CLASS

```
WORK ORDER WO-25 (decision D4 / finding G2d) — expand clean_for_clone.bat
Step 9 so no internal documentation ships on a cabinet.

DANGER — same rule as WO-04: NEVER execute clean_for_clone.bat. Edit only.
Verification is static.

SAFETY PRE-CHECK (do this BEFORE editing — it decides the final list):
For each path on the candidate list below, search the backend, gateway, and
frontend source (exclude node_modules, .venv, dist, tests) for any runtime
reference to it (imports, file reads, path constants). Anything referenced at
runtime is EXCLUDED from the scrub list and reported with the referencing
file:line. Paste the per-path verdict table (SCRUB or KEEP: reason) in your
report. Suspected hot spot: prompt files — if any panel loads prompt variants
from a docs/ or prompts/ path, that path must be KEPT and flagged.

Candidate scrub list (root-relative; remove at clone time, dev copy untouched):
  ARCHITECTURE.md, A_DRIVE_MENTAL_MODEL.md, CODEBASE_HUMAN_INDEXING_STANDARD.md,
  CODE_STANDARD.md, HANDOFF_*.md, RESEARCH_INBOX_*.md, ANTIGRAVITY_SPEC_*.md,
  CODEX_ORDER_*.md, CODEX_PROMPT_*.md, docs\ (entire directory), prompts\,
  agents\, .codex\, plan\, *.out.log and *.err.log at root,
  wiz-console-wizard-live.png

Steps:
1. Run the safety pre-check above; finalize the list.
2. Add a Step 9.9 block to clean_for_clone.bat, in the existing style of
   Step 9, deleting the finalized list. One REM comment at the top: production
   cabinets ship runtime only; internal design/process docs are threat surface
   and clutter (decision D4, finding G2d).
3. Do not touch any other part of the script.

Verification (static only):
- Full diff pasted.
- Written walkthrough confirming each deletion target is on the finalized list
  and nothing runtime-referenced is deleted.
- Confirm README.md is NOT in the scrub list (operator doc decision is part of
  WO-08's runbook, not this order).

Commit: "WO-25: clone scrub removes internal documentation (D4/G2d)"
```

## WO-28 — Read-only inventory of drive-level directories (finding G8, feeds decision D5)

```
WORK ORDER WO-28 (finding G8) — determine, with evidence, which drive-level
directories are live versus dead, so Greg can decide their fate (D5).

READ-ONLY at the drive level: you may read anything under
W:\Arcade Assistant Master Build\ but must not modify, move, or delete
anything outside the repo. The ONLY writes permitted are the report file
inside the repo and its commit.

Subjects (all at <root> = W:\Arcade Assistant Master Build):
  backend\   frontend\   config\   configs\   prompts\   templates\
  state\   logs\   "Arcade Assistant"\   fleet-console\   golden-drive\
  launchbox-plugin\   .vscode\   .git (dead remnant, objects-only)

For EACH subject, report:
1. What it appears to be (one line, from reading a few files inside it).
2. Size on disk and most recent file modification anywhere inside it
   (PowerShell recursive max LastWriteTime — note: can be slow; cap with
   sensible depth if a dir is huge and say so).
3. References pointing at it: search the repo (Arcade Assistant Local\) for
   the directory's name/path in code and configs; also check the drive-level
   scripts and any scheduled-task definitions you can read. Cite file:line
   for each hit, or state "no references found".
4. Verdict: LIVE (something references it or it changed recently with
   evidence of a writer), DEAD (no references, stale), or UNKNOWN (conflicting
   evidence — state the conflict). Special attention: backend\ at drive level
   was modified 2026-05-28 — find out WHAT touched it if you can (file types,
   which subpaths changed).

Deliverable: docs/release-readiness/2026-06-10-drive-level-inventory.md with
a one-page verdict table up top and per-directory evidence below. This report
feeds Greg's D5 decision — write the summary so a non-coder can decide from
the table alone.

Verification: paste the verdict table in your report.
Commit: "WO-28: drive-level directory inventory for D5 (G8)"
```

## WO-27 — Scrub the DRIVE-LEVEL cabinet identity (finding G7) — HAZARD-CLASS

```
WORK ORDER WO-27 (finding G7) — clean_for_clone.bat must scrub the drive-level
.aa identity, not just the repo-level one.

DANGER — same rule as WO-04/WO-25: NEVER execute clean_for_clone.bat. Edit
only. Static verification only.

Background (verified 2026-06-09): AA_DRIVE_ROOT is the parent "Arcade
Assistant Master Build" folder. TWO .aa directories carry cabinet identity:
%~dp0..\.aa (drive level) and %~dp0.aa (repo level). The script currently
cleans only the repo level.

PRE-CHECK (report findings; they do not block the edit): grep the backend for
what writes device_id.txt / cabinet_manifest.json and determine why two .aa
trees exist (likely AA_DRIVE_ROOT vs CWD-relative writers). Report which code
paths write to which location, file:line. Do not fix the code in this order.

Steps:
1. Add a guarded drive-level identity scrub to Step 1/Step 2 of
   clean_for_clone.bat:
   - GUARD: only act on %~dp0..\.aa if the parent directory is recognizably
     the deterministic root — require BOTH "%~dp0..\LaunchBox\Data" and
     "%~dp0..\.aa" to exist before touching anything. If the guard fails,
     echo a clearly-labeled SKIP line and do nothing at the parent level.
     One REM comment: why = a repo checkout outside the Master Build tree
     must never reach into an unrelated parent directory (finding G7).
   - When guarded-in, delete: ..\.aa\device_id.txt and
     ..\.aa\cabinet_manifest.json; clear contents of ..\.aa\logs and
     ..\.aa\state using the SAME ScoreKeeper-preservation confirmation flow
     the repo-level .aa\state already gets.
   - Preserve ..\.aa\manifest.json (mirror the existing "Preserved
     intentionally" rule for the repo-level manifest.json).
2. Also delete the dead drive-level git remnant: guarded the same way, remove
   ..\.git only if it exists AND contains no HEAD file (i.e., it is not a real
   repo). If a HEAD file exists, leave it and print a loud warning instead.
3. FIX THE PRE-EXISTING HELPER QUOTING BUG (found during WO-25): the
   :RemoveTree, :DeleteFile, :CleanFolderContents, and
   :CleanFolderContentsExcept subroutines test `if exist %~1` UNQUOTED. On
   any path containing spaces (this drive: "Arcade Assistant Master Build")
   that breaks at runtime — latent because the script has never been executed
   here. Quote every %~1 usage in those helpers (`if exist "%~1"` etc.),
   changing nothing else about their behavior. Leave a one-line REM: paths on
   this drive contain spaces; unquoted if-exist breaks at clone time (found
   in WO-25 review).
4. Update the script's header "Targets:" list so it tells the truth about the
   new scope.

Verification (static only):
- Full diff pasted.
- Written walkthrough of: guard-pass case, guard-fail case (script run from a
  stray checkout), and the ..\.git HEAD-present vs HEAD-absent branches,
  quoting the relevant lines.

Commit: "WO-27: clone scrub covers drive-level identity and dead git remnant (G7/G8)"
```

## WO-31 — Implement D5 groups B and C in the clone scrub — HAZARD-CLASS

```
WORK ORDER WO-31 (decision D5, findings G8/G7-edge) — clean_for_clone.bat
implements the D5 ruling for drive-level content.

DANGER — same rule as WO-04/25/27: NEVER execute clean_for_clone.bat. Edit
only. Static verification only. All drive-level actions go inside the
existing DRIVE_ROOT_GUARD gate (both ..\LaunchBox\Data and ..\.aa must
exist), with the existing [SKIP] message pattern when the guard fails.

Change A — D5 group B, keep directories but reset contents (guarded):
  - Clear contents of ..\state\* and ..\logs\* using the existing
    :CleanFolderContents helper, EXCEPT: ..\state\scorekeeper follows the
    ScoreKeeper-preservation flow (see Change C).
  - Clear contents of "..\Arcade Assistant\profiles\*" (master's personal
    player profiles must not ship — D5). Keep the directory.
  - Clear contents of ..\prompts\* (current contents are agent README
    material, internal docs per D4; the runtime fallback path stays valid
    because the directory remains and shipping prompts live in the repo).
  - One REM per block naming the D5 group and why.

Change B — D5 group C, remove entirely (guarded):
  ..\backend  ..\frontend  ..\templates  ..\fleet-console  ..\golden-drive
  ..\launchbox-plugin  ..\.vscode
  via :RemoveTree, one REM: WO-28 inventory verdict DEAD, decision D5 group C.

Change C — extend ScoreKeeper-preservation detection (G7 edge found in the
WO-27 review): :ConfirmScoreKeeperCleanup currently only detects repo-level
score state, so a drive that holds scores ONLY at drive level would skip the
confirmation prompt. Add detection (guarded) for:
  ..\.aa\state\scorekeeper  and  ..\state\scorekeeper
and make the drive-level state clears in WO-27's block and Change A respect
CLEAN_SCOREKEEPER the same way the repo-level clears do.

Change D — update the script's header "Targets:" / "Preserved intentionally:"
lists so they tell the truth about the new scope.

Verification (static only):
- Full diff pasted.
- Written walkthrough quoting lines for: guard-fail (nothing drive-level
  happens), guard-pass with CLEAN_SCOREKEEPER=N (scorekeeper state survives
  at BOTH levels), guard-pass with DELETE SCOREKEEPER confirmed (it goes).
- Confirm config\, configs\, and "Arcade Assistant\" (except profiles
  contents) are NOT touched anywhere in the diff — they are D5 group A /
  keep.

Commit: "WO-31: clone scrub implements D5 drive-level disposition (G8)"
```

## WO-26 — No service-role key on a shipped image (finding G5) — HARD GATE before any cabinet leaves Greg's control

**Order not yet written — this is a lane, not a single edit.** Scope locked now:
inventory every backend write that currently uses `SUPABASE_SERVICE_ROLE_KEY` /
`SUPABASE_SERVICE_KEY` (heartbeat, scores, registration, panel-config sync, anything in
`supabase_client.py`), then migrate each behind the already-authenticated Supabase edge
functions or RLS-scoped anon access, then remove the service keys from the cabinet `.env`
entirely. The clone preflight (WO-09) already blocks on plaintext service keys; this order
makes the key unnecessary rather than merely hidden. Ask the advisor to draft the orders
when Phase 2 completes. **In-house clones may proceed before WO-26; customer clones may not.**

---

# PHASE P — PANEL QUALITY LANE (opened 2026-06-10, runs parallel to the clone gate)

Greg's six panel priorities, each diagnosed read-only by the advisor's agents before any
order was written. Diagnoses are summarized in the rolling log; orders below are grounded
in those traces. Allocation approved by Greg 2026-06-10: Codex (pre-reset) → LORA-1+2;
tonight after quota reset → SAM-2/3/4 + LORA-3; Antigravity → EXT-1 + WIZ-3 (calibration);
Greg by hand → SAM-1, WIZ-1.

### Phase P tracker

| Done | Item | What | Executor |
|---|---|---|---|
| ☐ | SAM-1 | Enable hiscore plugin in plain MAME plugin.ini (drive-level, one line) — **verified NOT yet applied as of 2026-06-10 1 PM** (flag still 0; morning Galaga run was launch-only, then the bezel incident intervened). Ritual re-issued; now doubles as the bezel-fix acceptance test | Greg, guided |
| ☑ | SAM-2 | Live-score plugin paths derive from drive root — done 2026-06-10, commit bc83f00 (Executor: Antigravity); advisor reviewed diff + ran tests directly: 6/6 green | Antigravity |
| ☑ | SAM-3 | Live watcher → mame_live_score.json + cross-language filename pin — **done 2026-06-10 15:33, commit e8bd8ba, Executor: ANTIGRAVITY (Batch 10, executed silently — no report; discovered 12:36 AM when Codex's Batch 14 found both commits already ancestors of HEAD).** Advisor reviewed post-hoc: diff on-order, pinning test exemplary, 26 SAM tests green | Antigravity |
| ☑ | SAM-4 | Loud parse failures + matrix-backed /supported (503 death removed) + honest readiness counts — **done 2026-06-10 15:37, commit 025cc06, Executor: ANTIGRAVITY.** Advisor reviewed post-hoc and approved. DOUBLE CORRECTION: (1) the "never produced commits" claim was the advisor's shallow-log error; (2) "silent execution" was wrong too — AG reported to Greg; the report was never relayed forward (courier hop, Greg's own accounting, ~12:50 AM). AG executed and reported correctly. Batch 14 closed as a verification no-op (Codex correctly created nothing) | Antigravity |
| ☐ | SAM-5 | Grow the 9-ROM live RAM map via existing discovery tooling | later |
| ☑ | LORA-1 | Unified browse-word list + dead menu code removed — done 2026-06-10, commit f3f9059; advisor verified suite 75/75 | Codex, Batch 8 |
| ☑ | LORA-2 | Spoken undo after auto-launch — done 2026-06-10, commit 40b2730; advisor verified suite 75/75. NOTE: live gateway must be RESTARTED to load LORA-1/2 | Codex, Batch 8 |
| ☑ | LORA-3 | General act-with-confidence rule; Pac-Man band-aid retired (now a 3-line data wrapper over resolveTitleOnPlatform); last-offered trust amplifier; copy fix — done 2026-06-10, commit ed16e84 (Executor: Codex); advisor verified 80/80 then spot-checked the wrapper | Codex |
| ☑ | LORA-6 | Supersession across ALL pending contexts; possession questions answered; no-op narrowing impossible; both live transcripts now law — done 2026-06-10, commit ab6f5d0 (Executor: Codex); advisor verified 83/83 | Codex |
| ☑ | LORA-4 | Three intent policies in the prompt layer (system_prompt.js verbatim + lora.prompt persona-worded) — done 2026-06-10, commit 41c150b (Executor: Codex); advisor read the full diff, approved | Codex |
| ☑ | LORA-8 | Live-failure fix (Tecmo Bowl/"Technoble" STT garble + session context lost across the 4:07 PM gateway restart): shared titleAliasResolver.js + configs/title_aliases.json (human-editable, mini-RESOLVER-1), rich session persistence with legacy hydration, cold-context fallback, bare title+platform fast path. Advisor verified suite 88/88, spec purely additive (137 ins / 0 del — the 83 stood). **Committed 26e25fd 2026-06-10 17:01; stale pending-note cleared at the 2026-06-11 session-start reconcile (commit verified in ancestry)** | Codex, direct |
| ☑ | LORA-5 | **REBUILD COMPLETE — all four rungs in one night (2026-06-10):** R1 `cde4874`, R2 `288455f`, R3a `ed45c13` (launch-parity spec), R3b `3dbc7d0` (stateful trio under the machine; tool exposure verdict-driven), R4 `3ce184b` (demolition + counts unified). Advisor-verified 135/135 across 5 suites; route 4,239→3,941 lines; header truthful. First sitting correctly bailed at R2; parity-first revision cleared the seam same night. Remaining corridor code = pinned handler bodies, extractable opportunistically | Codex |
| ☑ | LORA-7 | Category-count SSOT — **folded into R4**: football browse/count unified through one index-first helper with backend fallback; pinned counts preserved (suite green) | Codex, via R4 |
| ☐ | WIZ-1 | Curate LaunchBox Emulators.xml inventory (drive-level; backup first) | Greg/Antigravity, guided |
| ☑ | WIZ-2 | Certify Cemu into the one-click batch — **done 2026-06-11 (Executor: Codex, plan mode): step-0 85dfbb2 (CHUCK-2 follow-up wording-pin repair, behavioral assertions untouched), R1 0ed41e1 (batch adapter beside the gate), R2 b0e349d (cemu certified; four lanes pinned still-parked), R3 5ffe4c8 (domain evidence cites proof).** R0 environmental proof ran READ-ONLY against the live drive: status proof_collected, hash 8ced76d8…3810b78, safety flags all false/none — found controller0.xml under cemu_1.26.2. Advisor verified independently: 554/554 across wizard + all 17 cemu files + the new 401-line adapter suite re-run personally; certified-set WHY cites the proof hash; adapter confirmed REUSING the existing guarded services (backup_cemu_controller_config first in the apply chain — invariants hold); footprint exactly in-scope. Diagnosis history: Cemu was installed all along (cemu_1.26.2 + controllerProfiles); the deep panel's "PROFILE DISCOVERED: no" was idle pre-refresh state; the only parking force was set membership. **Backend restart required; Greg's GUI acceptance = Cemu shows [READY] and configure-all carries it through backup→apply→readback** | Codex |
| ☑ | WIZ-3 | Doc's breadcrumb fixed — done 2026-06-10, commit 1e8894f. **Executor: Antigravity — CALIBRATION PASSED** (full report delivered same day: pre-read verification, justified owner-routing judgment, declared observations, untouched advisor docs). Antigravity cleared for normal orders/batching | Antigravity |
| ☐ | WIZ-6 | The `bios` next-action breadcrumb (doc_readiness_service.py:31, "Open Wiz to verify BIOS folders") has the same honesty problem WIZ-3 fixed for emulators — Antigravity's observation, 2026-06-10. **Folded into WIZ-7 R3** | → WIZ-7 |
| ☐ | WIZ-7 | The Wiz finishers (advisor diagnosis 2026-06-11 evening; closes Greg's remaining arrows): R1 sync-signature truth — the amber banner's own message names the bug ("generate-configs does not refresh sync-from-chuck status", manager ~:1101; signature only stamps via sync_from_chuck ~:1035 while generate-configs re-renders from the same controls.json without stamping); R2 identity-message tone — the machine-fallback/identity-differs strings (gamepad_preferences.py ~:327, manager ~:2287, AutoConfigureSection.jsx ~:261, GamepadSetupOverlay.jsx ~:849) read as alarms when they describe expected healthy states (GUEST → machine fallback by design; XInput generic identity is normal); R3 executes WIZ-6 (bios breadcrumb truth-fix, WIZ-3 pattern); R4 SELF-GATING redream completion — runs WIZ-4 R2 per its original contract ONLY if redream.cfg now shows non-empty profile0=/input0= (Greg's binding step done), else skips with a report. PLAN MODE. Order text below. **DONE through R3, 2026-06-11 evening: R1 8f23832 (signature stamps on full renders — amber banner now appears only when Chuck truly moved), R2 51027d8 (message sites reworded — advisor verified the diff names the profile + the action, facts intact), R3 4b4bd8a (bios breadcrumb names the true path + check — WIZ-6 CLOSED; note: Wiz's bios surface itself remains thin, future panel item if arrowed). R4 gate correctly CLOSED (profile0=/input0= still blank — re-run when Greg's binding step is done). Advisor verified: 71/71 wizard suite re-run personally; Codex cross-suites to 446 green** | Codex |
| ☐ | EXT-3 | Drive Manager enhancement: subfolder-target option (UI + engine) so it can clone safely to non-empty drives — real finding from EXT-1's stood-down proof. Outside this repo; Antigravity lane; needed before the tool can be proven without a dedicated blank drive | Antigravity, later |
| ☑ | D6 | **Decided 2026-06-10: the Arcade Drive Manager stays canonical.** The runbook stands unchanged. Real cabinet drives are blank/dedicated, where root-targeting is safe; the deferred EXT-1 proof runs on the first blank drive available (scratch or cabinet #1's actual drive, gated by the app's built-in verification). EXT-3 (subfolder targeting) removes the blank-drive constraint when built. The "separate C: program" is NOT part of the cabinet pipeline | Greg |
| ◐ | WIZ-4 | Certify the four remaining wizard lanes — **R0 d9270ed + R1 4debb05 + R3 54a9679 (rpcs3: structure-preserving Default.yml patching via the active_profiles chain, stale rpcs3_preview/pad0 block detect-and-remove, domain hints re-targeted) + R4 052c67f (yuzu: native Qt [Controls] player_0_* grammar with SDL templates + companion default flags; membership pin = EIGHT certified + redream honestly parked) — all advisor-verified (final superset re-run personally: 100/100 across the wizard suite + all four adapter suites; Codex also ran grep-derived cross-suites to 806 green per the new coverage rule). ONLY R2 (redream) remains, parked pending Greg's one-minute live serialization step (bind any controller in Redream once, exit; then the R2 re-run captures the fixture). Certified set: retroarch, dolphin, pcsx2, ppsspp, cemu, duckstation, rpcs3, yuzu — eight of nine.** Earlier state: R0 d9270ed + R1 4debb05 done 2026-06-11, advisor verified 84/84 independently: DuckStation certified with native [InputSources]/[Pad1] grammar + stale-flat-key detection (_is_stale_duckstation_generic_key) for the junk an earlier generic write left on the live drive. R0 grammar verdicts: ALL FOUR generic writers mismatched their emulators' native grammar (demul-class trap caught 4×); RPCS3's true input target is the active-profile chain (active_profiles.yml → input_configs/global/Default.yml), not config.yml, which carries its own stale wizard-shaped block. R2 (redream) PARKED on a correct STOP: live redream.cfg has blank profile0=/input0= slots — no serialization evidence; unparks after Greg binds a controller in Redream once (his hands). R3 (rpcs3, amended: true target + stale-block cleanup) and R4 (yuzu, amended: eight-member pin) re-authorized as independent rungs — see CONTINUATION RULING in the order text.** Original diagnosis 2026-06-11 ~5 PM: all four installed (Duckstation at Emulators\Duckstation; redream.x86_64-windows-v1.5.0, rpcs3, yuzu under LaunchBox\Emulators\); parked SOLELY by the certified set; generic format writers ALREADY exist (controller_cascade.CONFIG_WRITERS serves cfg/ini/yaml via _config_writer_for_emulator ~:3338) — the unproven part is NATIVE KEY CORRECTNESS per emulator (the Chuck demul/flycast lesson) + readback validators; ALSO the domain registry OVERCLAIMS ("Certified Wizard lane… covered by the batch contract" at domains :374/:397/:445/:491 while the gate parks them) — WIZ-4 makes the words true. One rung per emulator; stopping = success. PLAN MODE. Order text below | Codex |
| ☐ | WIZ-5 | Wiz dead-code sweep (orphaned lanes, dormant generators, stale comments) | later |
| ☑ | DEWEY-3 | Outage ≠ "not found": ok/miss/unavailable client shape + honest panel outage state — done 2026-06-10, commit 712de62 (Executor: Codex); advisor verified | Codex |
| ☑ | DEWEY-4 | Live probe matches LaunchBox-sanitized/region filenames with deterministic ranking; scope fence held — done 2026-06-10, commit 30c1727; advisor verified 123/123 across 5 suites incl. LoRa compat unmoved | Codex |
| ☑ | DEWEY-2 | Dual-tree index, SWR staleness rebuild, shared normalization, stale-fallthrough, **57MB index untracked — FINDING Q12 CLOSED** — done 2026-06-10, commit 915c01f; advisor verified (git ls-files clean, 50 backend dewey tests green) | Codex |
| ☑ | DEWEY-5 | Local library outranks web (web only when NOTHING local; alternates flagged; "from the web" labels; fallback fails loud with ok/miss/unavailable/disabled) — done 2026-06-10, commit d9da7cd; advisor verified 122/122 incl. LoRa compat unmoved | Codex |
| ☐ | DEWEY-1 | Single media authority: gateway resolver becomes the one brain; backend relays (kills dual-resolver/dual-normalizer/drifted-regex class) — structural. **LIVE FIELD EVIDENCE (Greg, 2026-06-11 ~10:30 PM): asked Dewey for Pac-Man gameplay pre-BUILD-1 — the gateway fast path resolved and PLAYED the correct snap (Pac Man-01.mp4, exact-stem manifest hit) in the top carousel while Dewey's chat text disclaimed any video (backend door fenced/uninformed). The two-door split, observed live: the model's grounded context only ever describes what the BACKEND resolved; gateway-door attachments are invisible to the prompt. DEWEY-7's byte-identical URL grammar makes the doors dedupe when they AGREE; this row remains the fix for when they diverge** | after LORA-3 |
| ☐ | BLINKY | Pending hardware session (channel map / roll-call / physical proof). **2026-06-11 night: Greg has an LEDBlinky-compatible LED encoder board IN THE OFFICE — the proof no longer waits for a cabinet; it rides BENCH-1** | Greg + advisor |
| ☐ | BENCH-1 | **OFFICE-BENCH PROOF DAY** (answers Greg's "unproven until physical hardware" anxiety with what is provable AT THE DESK — Greg, 2026-06-11 night: the office holds an encoder board, an LEDBlinky-compatible LED board, an arcade stick, and a controller). Stations: (a) Blinky channel-map/roll-call against the office LED board; (b) Chuck native-lane mapping against the office encoder + stick; (c) Sam live capture on the dev PC (SAM-1 hiscore flip → Galaga → score captured); (d) Wiz [READY]/configure-all spot checks with the office controller. Cabinet-only items stay honestly gated (light gun, cabinet-mounted hardware) and are NAMED as such in the checklist so the residual unknown is a short list, not a fog. Advisor drafts the per-station checklist when Greg schedules the bench day | Greg + advisor |
| ☐ | VICKY-1 | **VICKY INTENT CAPTURED (Greg, 2026-06-11 night — constitution material):** Vicky is "the SECRETARY of the group" — she owns (a) physical presence: "who's physically standing at the cabinet where"; (b) identity propagation: "announcing a person's profile to the other nine agents"; (c) that coordination pipeline "done to fruition." This is her domain-ownership row for the constitution map (add at ratification) and the seed for her panel plan. Audit when her turn comes: what presence/identity plumbing exists today (profile context, identity headers, the GUEST/fergdaddy machinery Wiz already reads) vs. this intent | advisor, plan pass |
| ☐ | DOC-1 | Doc refinement pass (Greg, 2026-06-11 night: "least amount of attention of the nine… he's basically reading the entire computer… needs to be a little more refined, a little more nuanced"). Audit seeds: the launcher card's real-time claim, the readiness contract + dated-waiver pattern (dev-PC hardware absences — gun, encoder, LED), report nuance/tone. Plan-pass audit → punch list | advisor, plan pass |
| ☐ | PIXEL-1 | **PIXELCADE — the would-be TENTH persona (Greg, 2026-06-11 night):** the marquee/bezel persona is DEFERRED to v2; v1 buys Pixelcade instead ("I've got customers waiting"). Assessment NOW, build never (this pass): verify the native LaunchBox→Pixelcade path covers v1 with ZERO Arcade Assistant work; enumerate any integration surface worth a v2 hook (e.g., F9 front-desk marquee moments, Blinky-adjacent event taps); one-page verdict into this doc. Research only | advisor, research |
| ☐ | CONST | Persona Constitution draft → Greg ratifies → cited by all future panel orders | advisor drafting |
| ☐ | RESOLVER-1 | **One library brain** (strategic, Greg's 2026-06-10 insight): a single title-resolution authority — one normalizer, one alias table, one fuzzy matcher, one confidence scorer — consumed by LoRa (launch), Dewey (media), and Sam (attribution). Today they are separate, drifting resolvers (Dewey diagnosis: gateway deletes punctuation, backend spaces it; alias SSOT migration "explicitly pending" in the code's own comments). Sequencing: AFTER the current LORA/DEWEY order waves stabilize behavior under tests — the tests are what make this consolidation safe. The house pattern already exists (gateway platformResolver reads backend as SSOT) | strategic, post-wave |
| ◐ | INCIDENT | **Bezel regression 2026-06-10 — REPAIRED, COMMIT PENDING.** Cause: `Emulators\MAME\cfg\galaga.cfg` carried view "Screen 0 Pixel Aspect (7:9)" (likely persisted by MAME during the morning's SAM-1 Galaga proof session — hypothesis, not proven). Fix (Codex, direct assignment by Greg): guarded `-view "Bezel Artwork"` in launcher.py (only when layout exists and no explicit -view), new mame_artwork.py detection, guarded dry-run/apply repair script, 14 tests passed. Live drive-level repair of galaga.cfg applied under Greg's direct authority with backup at `.aa\backups\20260610\120439_*` and clean follow-up dry-run. Advisor reviewed the working-tree diff and APPROVED on content. **CLOSED 2026-06-10 ~1 PM:** commit 32b1249 (four files only, advisor docs excluded, executor identified per rule 9). Root cause: not determined; evidence = galaga.cfg mtime 11:36:12 AM, seconds after the morning Galaga launch (11:35:39) — MAME likely persisted the view during that session; exact trigger unobserved. Advisor follow-up check: `hiscore` flag was STILL 0 at incident close — SAM-1 had never been applied; the morning session was launch-only | Codex, direct |
| ☑ | DOCS-1 | Advisor docs housekeeping commit — done 2026-06-11, commit 0829ffb (Executor: Codex, ran direct); advisor verified: exactly the three advisor files, worktree clean after | Codex |
| ☑ | DOCS-2 | Advisor docs housekeeping #2 — **done 2026-06-11 20:27, commit 0c47e7d (Executor: Codex, ran direct from the session-start block)**: exactly the four day-3-close files, +1,481/−129, parent 4b4bd8a. Advisor verified independently (stat + status re-run). SEQUENCE NOTE: the commit PREDATES the advisor's DEWEY-7/DEWEY-10 order text, so the plan doc went dirty again immediately (+338/−1, advisor additions only — rides the next housekeeping commit). The night-batch paste still carried DOCS-2 with its four-file precondition; **Codex's STOP was CORRECT** (the precondition described the pre-commit worktree); advisor amended the batch to resume at DEWEY-7 with an expected-dirty worktree note | Codex, direct |
| ☑ | SAM-6 | Sam front-door wave R1–R4 — **done 2026-06-11, all four rungs in one plan-mode run (Executor: Codex): R1 5ee79b5, R2 9f1df32, R3 35c76df, R4 b2c14e8.** Advisor verified independently: 165/165 across 8 suites re-run personally; wave footprint exactly 6 files; fences held (no gateway/ or frontend/ changes, configs/title_aliases.json untouched, scorekeeper.py limited to the normalizer import swap — zero `re.` usages left behind). History: order AMENDED ~12:15 PM after a correct rule-8 STOP (R1 baseline referenced the spec file R1 itself creates; route_handoff ruling codified from plan mode). Review observations spun into SAM-7. **Backend restart required for live effect** | Codex |
| ☐ | SAM-7 | Front-door polish stubs from the SAM-6 advisor review (2026-06-11): (a) `normalize_alias_key` in sam_title_resolution.py misses the typographic-apostrophe strip the gateway contract has (titleAliasResolver.js `/['']/g`; the Python mirror carries a duplicated straight-quote replace instead) — one-character fix + a curly-apostrophe pin-test row; (b) `_is_tournament_history_intent` MIRRORS `looks_like_tournament_history_query` rather than delegating (parity-pinned by tests, still a drift seed) — prefer one-line delegation; (c) `_current_game_score_context` synthesizes a fake request + asyncio.run to reuse the route handler (functional, WHY-documented; forced by the scorekeeper fence) — extract a plain function when that fence next opens. Fold into the next Sam batch | stub |
| ◐ | CHUCK-1 | Native demul + flycast_arcade config renderers (advisor GUI-first promise audit, 2026-06-11, "GUI is the spec" doctrine). **R0 done a2185a9 + R3 done 79e64cd (Executor: Codex, plan mode) — advisor verified both: fixtures confirm the gap (Demul = sectioned INI with numeric codes; RetroArch core = input_player1_* grammar; _generic_patch output matches neither), R3 diff clean (alias moved to redesign block), vite build clean.** R0's launch evidence triggered decision D7: the cabinet launches Naomi/Atomiswave via RetroArch flycast_libretro with Wiz-owned appendconfigs; standalone Flycast and Demul are NOT installed at Chuck's registered main-drive paths (both exist only in Gun Build). **R1/R2 SUPERSEDED by the D7 ruling — replaced by CHUCK-2 (descope + Gunner handoff); the R0 fixtures stay as Gunner groundwork.** Plan-mode rulings during execution: stop rule honored on absent installs; R3 executed as independent rider | Codex |
| ☑ | D7 | **DECIDED 2026-06-11 (Greg): "Gunner is in charge of all the light gun games — lessen Controller Chuck's scope."** Disposition: (D7a) Chuck's flycast_arcade lane is REMOVED, not re-targeted — non-gun Naomi/Atomiswave input stays with Wiz's working RetroArch canonical-config machinery; (D7b) Chuck's demul lane is REMOVED — Demul lives only in Gun Build = Gunner territory; the R0 grammar fixtures are retained as groundwork for a future GUNNER order; LaunchBox's dead Demul entries fold into WIZ-1's Emulators.xml curation; (D7c) Gun Build is OUT of Chuck's scope entirely. Chuck descopes to his four native lanes (mame, mame_gamepad, model2, supermodel) with a widened chat handoff to Gunner. Original evidence: where do Chuck's demul + flycast_arcade lanes point? Evidence (R0, fixtures + SOURCES.md): (a) LaunchBox launches Sega Naomi / Naomi 2 / Sammy Atomiswave via RetroArch flycast_libretro core with `--appendconfig` into Wiz-owned `.aa\state\wiz\canonical_configs\*.cfg`; (b) standalone Flycast exists only in Gun Build and its emu.cfg holds no input settings; (c) Demul exists only in Gun Build; LaunchBox's three Demul entries point at absent `Emulators\Demul 0.7*` paths (dead launcher entries); (d) chuck_config_writer's contract currently says Chuck does NOT write RetroArch configs. **D7a (Flycast):** re-target Chuck's flycast_arcade lane at the RetroArch-core input config the cabinet actually reads — requires an explicit Chuck/Wiz ownership ruling (re-draw: the two arcade appendconfigs become Chuck-owned; or Chuck writes through a Wiz-provided interface) — vs park the lane. **D7b (Demul):** build the renderer now from the captured Gun Build grammar (code-ready; lane activates when Demul is installed at a registered path) — and separately, fix or remove LaunchBox's dead Demul entries (drive-level). **D7c (scope):** is Gun Build inside Chuck's management scope? Advisor recommendation: D7b build now; D7a re-target with explicit ownership re-draw; D7c Gun Build stays OUT of scope (separate build) | Greg |
| ☑ | DEWEY-6 | Dewey front-door + persona wave — **done 2026-06-11, five rungs (Executor: Codex, plan mode): R1 b9f45e4, R2 e5f2d49, R3a 0cd40ca, R3b af0bb2c, R4 15618a0.** Advisor verified independently: 99/99 across all 9 suites re-run personally; 7 files +1,139/−344; fences held (no gateway/frontend/alias-file changes; SSE contract intact). Highlights approved: classifier reuses sam_title_resolution (no third normalizer); specialist registry chipRenderable matches TODAY's PANEL_TARGET_MAP truth (doc was added to the map since the May audit — SAM is now the only non-renderable target); prompt rewrite removes the LLM routing map + the entire [MEDIA:] tag protocol and REVERSES the never-reference-images rule (the de-stilting core); "video resolution is not enabled here" pre-positions DEWEY-7. **DEVIATION NOTE (recorded, not blocking):** R3a ordered the filler-phrase magic-string overwrites removed; they survived narrowed at dewey_chat.py ~:2378-2382 (behaviorally inert per pinned tests — the ok-path persona reply stands) and the report did not flag it — removal rides DEWEY-9. **Post-hoc approved:** test_dewey_historian_prompt.py repointing (off-authorization-list but the legitimate prompt-pin class). Index summary regenerated by the SWR rebuild during tests (v2, dialect dewey-launchbox-media-v1) — rides next housekeeping commit | Codex |
| ☑ | DEWEY-7 | Video snaps end-to-end (Greg, 2026-06-11: "what does Pac-Man look like with gameplay?" — the historian-for-a-younger-generation purpose): drive has 10,821 videos under LaunchBox\Videos by platform; gateway deweyResolve.js already carries video fields (videos/primaryVideo/selectedVideoFilename); the gap is backend chat media detection (image-only index) + panel video playback + honest miss/unavailable for snap-less titles. **ORDER WRITTEN 2026-06-11 night (§DEWEY-7 below) — diagnosis upgraded by advisor evidence: drive census 10,821 snaps, 100% .mp4, 114 GB; gateway serving already mounted (/api/launchbox/video, server.js:223-224, Range-capable) + gateway resolver video manifest + panel `<video>` rendering (DeweyPanel.jsx ~:329/:2121) ALL exist. The real gap is the CHAT door only: the deliberate DEWEY-6 fence (_media_resolution_supported ~:1025), the image-only index, and the List[str] gallery_images payload. Batch order: DOCS-2 → DEWEY-7 → DEWEY-10. **DONE 2026-06-11 night (Executor: Codex, plan mode, one sitting): R1 03d055d (video tree + maintenance learns Videos root; image entries pinned unchanged), R2 bc69dfb (fence retired — zero references remain; ok/miss/unavailable video states; cross-language URL pin), R3 7e62937 (gallery_media beside gallery_images in SSE + JSON, exclude_none; panel threads through existing normalizer), R4 ccad9a3 (prompt speaks motion truthfully; dead line pinned ABSENT; Greg's gameplay phrasings law). Advisor verified independently: backend 37 + 116-sweep, gateway 109/109, frontend 19/19 re-run personally; prompts/dewey.prompt diff read line-by-line.** Backend restart required | Codex |
| ☑ | DEWEY-8 | Trivia freshness: the generation engine is REAL (news-headline rule-based + AI via Claude, 30-day expiry pool) and trivia_scheduler.py exists (24h default) — wire default-on cadence per Greg ("constantly refreshing or weekly"), surface last-refreshed in the GUI, and disposition the /trivia/collection-questions GET stub (dewey.py ~:406 "coming soon"; the POST /trivia/collection in dewey_chat.py works — converge them). **ORDER WRITTEN 2026-06-11 night (§DEWEY-8 below) — diagnosis refreshed: start_trivia_scheduler() is deliberately COMMENTED OUT at backend startup (app.py ~:568-569) while stop still runs at shutdown, so the cadence never runs; R1 must establish the recorded disable reason BEFORE enabling. The GET /trivia/collection-questions stub has since become REAL and tested (dewey.py ~:440, test_dewey_collection_trivia.py) — R3 verifies/pins convergence instead of building. Scheduler admin/status routes already exist (dewey.py ~:817-884) for the GUI freshness surface. Frontend bit rides BUILD-2 after the batch. **DONE 2026-06-11 night (Executor: Codex, plan mode): R1 4e9ed8a (non-fatal _start_dewey_trivia_scheduler wired into BOTH startup paths, env-disable respected, WHY records the resolved pause: "PAUSED… until first customer" — Greg's cadence ask overrides the pre-launch pause; idempotence pinned in the new startup test), R2 61b0b7f (TriviaExperience freshness line + triviaFreshness.js helper + status timestamp, honest never-run/disabled states), R3 3dd0dad (NEW backend/services/dewey/collection_trivia.py — both routes delegate, ~225 duplicated lines deleted, convergence + expiry pins). Advisor verified independently: 22 backend + 6 frontend re-run personally; app.py diff read line-by-line. CONDUCT NOTE: collection_trivia.py ships with NO module docstring or DEWEY-8 citation — code is clean but the convergence WHY is invisible to the six-months reader; docstring-only rider queued for the DEWEY-9 batch** | Codex |
| ☑ | DEWEY-9 | THE LIAISON RESTORATION + chip hardening (Greg, 2026-06-11: F9 summons Dewey as the customer front desk): **HotkeyOverlay.jsx has been QUARANTINED since 2026-04-13 and is mounted NOWHERE — the F9 front door is currently broken in this tree** while backend /api/hotkey/ws + bootstrap-overlay wait for a consumer. Scope: remount-or-replace the overlay consuming the existing hotkey stream; F9 entry SEEDS Dewey's active subject from runtime state (press F9 during Galaga → Dewey already knows); add doc to PANEL_TARGET_MAP (May audit: 5-of-6 specialists); harden the file-drop /handoff endpoints (no target validation = path-traversal risk, no scope guard, no expiry, no schema, no tests); May-audit riders: prompt-injection sanitization on headlines, Dewey voice-ID pin. **Updated post-DEWEY-6 review:** doc is ALREADY in PANEL_TARGET_MAP (added since the May audit) — the missing chip is SAM/scores (registry marks it chipRenderable=False); add the Sam chip + flip the registry flag. New rider: delete the R3a-surviving filler magic-string overwrites (dewey_chat.py ~:2378-2382, deviation note in DEWEY-6 row). Stub; order after DEWEY-6 (chips ride the classifier). **DIAGNOSIS REVISED 2026-06-12 morning (Greg's live F9 proof, screenshot held): THE F9 DOOR IS ALIVE — an Electron HUD sidecar (frontend/electron/main.cjs, launched separately from start-aa.bat) loads the SPA in overlay mode, registers F9 as a global shortcut AND consumes /ws/hotkey with cross-source echo dedup. The quarantined HotkeyOverlay.jsx was REPLACED, not broken — it is dead code (grep: zero external imports). DEWEY-9 re-scoped from restoration to polish/seed/harden: R1 F9 reveal responsiveness (Greg: "a little laggy but it works well"; causes found in main.cjs — Electron backgroundThrottling default throttles the hidden renderer, the expanded-toggle path reloads the full SPA, first reveal races hydration; Greg asked for a countdown/expectation frame), R2 runtime-state subject seeding (GET /api/local/runtime/state — router prefix runtime_state.py:14, served through the gateway generic /api/local proxy server.js:200; seed only mode=="in_game" with a game_title), R3 Sam chip + /handoff target validation (dewey.py:464 path-joins unvalidated handoff.target) + headline sanitization + voice-ID pin verify, R4 riders. ORDER WRITTEN (§DEWEY-9 below); batch DEWEY-9 → LORA-9 → BUILD-3. DEWEY ACCEPTANCE PASSED 2026-06-12 morning (Greg, blanket yes): packmate art + first-sentence voice, gameplay-of-that plays and is referenced, cold-pronoun ask-back, snapless honest miss, trivia freshness line — all five, plus F9 works. The night-3 wave (DEWEY-7/8/10/11, BUILD-1/2) is now user-verified.** **DONE 2026-06-12 morning (Executor: Codex, plan mode, one sitting): R1 4f5e820 (backgroundThrottling off + expanded reloads moved to HIDE time so shows are always warm + archive boot frame + reveal diagnostics; the aa:overlay-revealed dispatch landed here for R2 to consume), R2 675a948 (deweyOverlayRuntimeSubject.js — seeds ONLY in_game + non-empty title through the existing DEWEY-10 rememberActiveSubject setter, overlay-mode-only listener, fail-soft), R3 59ab71a (handoff door: x-scope state guard + registry-derived target validation + pydantic field caps — traversal dead; documented alias map for live panel route IDs; Sam chipRenderable=True with WHY; headlines/sources/summaries JSON-quoted as labeled data), R4 009916f (filler magic-string overwrites deleted, collection_trivia.py docstring cites DEWEY-8, HotkeyOverlay.jsx/.css retired −420 lines after grep-proof). Advisor verified independently: backend dewey 129 + launchbox 96, frontend 15/15 (3 suites), gateway 15/15 (2 suites) re-run personally; node --check main.cjs; R1/R2/R3-security/R4 diffs read line-by-line. test_dewey_front_door.py edit = the pre-authorized registry-pin class (Sam rows flip to renderable) — within authorization. Backend restart + BUILD-3 required for live effect; Greg's final F9-feel acceptance closes Dewey for this pass.** | Codex |
| ☑ | DEWEY-10 | **Subject continuity + junk-title firewall + provenance coherence** (advisor diagnosis from Greg's LIVE transcript, 2026-06-11 ~8:31 PM, screenshot held): Turn 1 "what does a packmate cabinet look like?" — the LLM reply resolved the garble ("Ah, Pac-Man!") but the media pipeline attached NOTHING (deterministic extractor knows no "packmate"; active_subject arrived empty — the classifier fallback at _extract_media_game_title ~:405-407 is fully plumbed but never fed by the panel). Turn 2 "Can you show me gameplay of that?" — backend chat correctly declined (no resolvable title), but the frontend fast path (DeweyPanel ~:929-932) called gateway resolve with the raw message, and the gateway's NO-MATCH branch ran the WEB fallback on the unmatched pronoun query (deweyResolve.js ~:266-312 — violates DEWEY-5's matched-game-only contract) → Wikimedia returned a screenshot of a Wikipedia article about Eckersdorf, Bavaria → shipped found:true/'web', card title composed "that screenshot", provenance text contradicted itself (WEB badge + "local artwork index" captions), and the chip system offered "LoRa: Find 'that screenshot' in Library". Four rungs: R1 panel feeds the active subject (+ backend history fallback); R2 pronoun firewall + web-fallback contract enforcement (the Eckersdorf killer); R3 one provenance story per card; R4 "packmate" alias entry (LORA-8 ledger, one additive entry) + honest ask-back when titleless. Order text below; batch AFTER DEWEY-7. **DONE 2026-06-11 night (Executor: Codex, plan mode, same sitting): R1 74c9de7 (panel tracks/sends the subject; backend history fallback feeds the existing ~:405 classifier hook; WHY pins "deterministic prior titles, never LLM guesses"), R2 2f55a4e (named TITLELESS_PRONOUN_MEDIA_WORDS constant + WHY; no-match branch returns honest found:false/source:'none'; BONUS KILL: inferRequestedTitleFromMessage — the actual "that"→title fabricator — DELETED outright), R3 3a8d82a (one provenance story per card), R4 ca22fa3 ("packmate": "Pac-Man" exactly one alias line + cross-language pin; ask-back "Which game should I pull from the archive?"). Advisor verified independently: deweyResolve.js diff read line-by-line; alias diff exact; suites re-run personally (gateway 109/109 incl. LoRa compat fence, frontend 19/19, backend sweep 116). CONDUCT NOTE (third occurrence of the class): test_dewey_historian_prompt.py edit was the authorized prompt-pin class but unenumerated in the report text — keep requiring explicit enumeration.** Backend + gateway restart required; frontend serving path to confirm with Greg (dist churn deliberately not committed) | Codex |
| ☑ | DEWEY-11 | **TTS keeps pace with the text** (Greg live report 2026-06-11 night: "when the words are produced on screen, the voice is really lagging behind"). Advisor diagnosis: Dewey's voice fires ONLY at stream end (DeweyPanel.jsx ~:1138-1148 speaks after the full SSE reply), then POSTs the whole 6-sentence/700-char trimmed text to /api/voice/tts → backend proxies Supabase Edge → ElevenLabs (eleven_turbo_v2), and ttsClient.js BUFFERS THE COMPLETE MP3 (`await response.blob()`, ~:572) before playback. Serial total = full text stream + full cloud synthesis + full audio download; DEWEY-6's wordier de-stilted replies made it loud. Fix: first-sentence pipelined speech — speak chunk 1 while the rest still streams, synthesize chunk N+1 while N plays, one cancel token for the whole queue, speaking-light signal held across the queue (no per-chunk LED flapping), circuit-breaker/browser-fallback continuation preserved. ElevenLabs bills per character, so chunking costs nothing extra. One-shot speak() for the other eight panels UNTOUCHED (per-panel rollout is each panel's own plan). Order text below. **DONE 2026-06-11 night (Executor: Codex, plan mode): R1 2b6eb95 (createSpeechStream beside one-shot speak; pipeline depth 1; one cancel token; light ON-once/OFF-once; mid-queue provider failure continues in browser voice), R2 881b4be (deweySpeechChunker.js — documented simple sentence boundary, 160-char first-chunk word-boundary rule, filler-trim chunk 1 only, 6-sentence/700-char cap budgeted ACROSS the queue; legacy speak-at-end REMOVED; error path cancels; BONUS: machine-tag/HTML stripping before speech), R3 626e4fd (queue diagnostics in __AA_TTS_DIAGNOSTICS__, first-audio latency, pinned audible-before-stream-done). Advisor verified independently: 32/32 across the three frontend suites re-run personally; chunker read line-by-line; panel wiring diff read line-by-line; footprint exactly 5 frontend files.** LIVE-EFFECT GATE: the gateway serves the SPA from frontend/dist (server.js ~:288-337) — BUILD-1 must run before any of tonight's frontend work is visible/audible | Codex |
| ☐ | BUILD-1 | Frontend dist rebuild + commit (the live-effect gate for DEWEY-10's panel half and all of DEWEY-11): gateway serves the SPA from the TRACKED frontend/dist build artifact (server.js ~:288-337; dist commit precedent 0913a67/8dda55e). RUN DIRECT; order text below. **DONE 2026-06-11 night: BUILD-1 8ccf34f + BUILD-2 d907fc3 (Executor: Codex, both dist-only). Advisor verified: the new bundle DeweyPanel-927a7b4c.js grep-confirmed to carry the gallery_media threading AND the trivia-freshness strings — tonight's frontend work is genuinely in the served artifact** | Codex, direct |
| ☐ | DOCS-3 | Night-3 advisor docs housekeeping: ROLLING_LOG.md (the 2026-06-11 night session record + tomorrow's checklist) + this plan doc (tonight's order texts, tracker flips, conduct notes, new rows). RUN DIRECT; order text below; closes the night | Codex, direct |
| ☑ | CHUCK-2 | Descope Chuck to four native lanes + widen the Gunner handoff (executes D7) — **done 2026-06-11: R1 dde48c3, R2 9051069, R3 eec09db (Executor: Codex, plan mode).** Advisor verified independently: 89/89 backend superset + 40/40 frontend lanes re-run personally; 15 files, +119/−405; fences held (console_wizard_domains = doc-notes only, behavior fields untouched; R0 fixtures intact; four native render paths untouched; two lane components deleted). Notable approved judgment: `_looks_like_native_chuck_config_ask` guard so "configure mame gamepad" does NOT route to Wiz's generic gamepad trigger (WHY-commented, negative-tested). **CONDUCT NOTE:** test_chuck_readiness_service.py mock stub (ready 6→4) was outside the order's test-authorization list and unflagged in the report — substantively correct, approved post-hoc; future reports must flag any off-list test edit explicitly. **POST-CLOSE REGRESSION (found 2026-06-11 ~4:25 PM by WIZ-2's R0 baseline, correct Codex STOP):** the D7 rewrite of console_wizard_domains.py notes broke wizard-side wording pins in test_console_wizard.py (~:2028 failing, ~:2148 same class) — neither CHUCK-2's verify list nor the advisor's review ran the wizard suite despite the order touching a wizard file (advisor verify-list omission, lesson recorded). Repair authorized via WIZ-2 R0 step 0 | Codex |
| ☐ | LORA-9 | **Big Box launch feedback is invisible when the chat drawer is closed** (Greg live, 2026-06-12 morning, screenshot of the LB toolbar button): LoRa announced the launch ONLY into the closed chat transcript, then went deliberately silent — "even I'm the one who created this program and I didn't know what was going on." The felt "extreme lag" is BigBox's own cold boot loading the ~9.3k-game library (ALL GAMES 9,260 in the screenshot), NOT our code: POST /frontend/launchbox/launch returns in milliseconds after a detached Popen (launchbox.py:927). The panel ALREADY owns the fix: showToast/lora-toast (LaunchBoxPanel.jsx ~:1287-1292) renders on the panel surface regardless of drawer state, and GAME launches already use it (~:1943) — only the Big Box button path (launchPegasus ~:2705) skips it. Scope: wire the toast with an honest cold-boot expectation line, additive durationMs param (default 2s unchanged for existing callers), error-path toasts, backend already-running guard (psutil — already imported in launchbox.py; FAIL-OPEN so a broken check never blocks a launch) answering "Big Box is already open." Feeds the warm-boot half of the BOOT-1 story. ORDER WRITTEN (§LORA-9 below). **IMPLEMENTED 2026-06-12 morning; commit gated by a CORRECT Codex STOP (the seventh in three days): the order's verbatim esbuild verify fails on PRE-EXISTING launchbox.css .woff2 font URLs (no loader configured) — an ADVISOR VERIFY-COMMAND FLAW, not a code defect (the esbuild pattern was copied from a panel whose CSS carries no font URLs). Codex proved the bundle green with --loader:.woff2=file; advisor re-ran the loader-variant command (exit 0), backend launchbox 96, and the new frontend suite personally, and read the full worktree diff: process guard fail-open with WHY + basenames restricted to the route's own candidate executables, response fields additive, showToast durationMs additive (default 2s unchanged) with WHY, immediate boot toast + every failure path toasts + honest already-open swap. CONTENT APPROVED; COMMIT AUTHORIZED under the amended verify line (updated in place in §LORA-9 below).** **DONE 2026-06-12 ~10:28 AM: commit 4fd3783, exactly the five authorized files (+228/−3), no off-list test edits, all amended verifies green (Codex + advisor re-runs). Codex observation recorded: one pre-existing throttle test timed out on a focused run, passed on rerun + full file (known flake class, no action). Greg's live acceptance = the toast with the chat drawer CLOSED + "Big Box is already open" on a second press** | Codex |
| ☐ | BOOT-1 | **THE POWER-BUTTON STORY (design row — no code yet).** Greg, 2026-06-12 morning: production cabinets should boot Arcade Assistant AND BigBox when the power button is pressed; a cold boot (BigBox loading 10k games) sets a very different expectation than a warm relaunch, and "that dynamic probably needs to be discussed slightly more to get that whole system worked out where it's going to make sense consistently." Today's reality (start-aa.bat read 2026-06-12): services boot headless fine (identity → launcher agent 9123 → backend 8000 + gateway 8787 in parallel, health-gated); the bat then OPENS A PLAIN BROWSER TAB as the UI surface (start-aa.bat:163) — Greg's "AA requires a browser" constraint is the panel SURFACE, not a service dependency; the Dewey Electron HUD launches SEPARATELY (golden-image note in main.cjs:9-10); BigBox is NOT in the boot script at all; marquee stays disabled per PIXEL-1. Design questions for the session: (a) one orchestrated boot — services → UI surface → HUD sidecar → BigBox — vs LaunchBox's own autostart; (b) THE KIOSK-SHELL QUESTION: could the Electron sidecar BE the appliance surface instead of a loose browser tab (it already loads the SPA from the gateway)?; (c) per-stage expectation UX during the cold window (what does the customer see for the first ~90 seconds); (d) crash/relaunch policy per stage; (e) Install-AutoStart.bat → scripts/install_autostart.ps1 as the registration point. Intersects golden-drive provisioning + PIXEL-1. Assessment + design discussion AFTER Dewey closes (Dewey-first ruling). **FIELD EVIDENCE 2026-06-12 ~11:02 AM (incident, rolling log): a routine restart produced a ~12-MINUTE silent backend startup grind (~750 CPU-s, 1.4GB — likely a full Dewey media-index rebuild) during which every LoRa library call timed out. Two agenda items added: (f) startup-work deferral — heavy index rebuilds must run as background SWR AFTER the API serves, never before; (g) boot progress surfaced to panels ("archive indexing, library arrives in a few minutes") instead of dead timeouts** | advisor + Greg, design |
| ☑ | BUILD-3 | Frontend dist rebuild + commit — live-effect gate for DEWEY-9's panel work (boot frame, subject seeding, Sam chip render) + LORA-9's toast (gateway serves the SPA from TRACKED frontend/dist, server.js ~:288-337; precedent BUILD-1 8ccf34f / BUILD-2 d907fc3). RUN DIRECT; order text below (§BUILD-3). **DONE 2026-06-12 ~10:31 AM: commit af16ab0, PURE dist (advisor verified all 27 files under frontend/dist, zero source files); both feature markers grep-confirmed by Codex AND the advisor independently in the new bundles (DeweyPanel-a14820be.js carries the ARCHIVE SPINNING UP boot frame; LaunchBoxPanel-ee3935a5.js carries the Big Box toast). Worktree after = exactly the three known-dirty carry files (two advisor docs + index-summary churn) → DOCS-4 at day close. NOTE: main.cjs changes (throttling/warm reloads/reveal event) live in the ELECTRON SIDECAR process, not the dist — Greg must Shift+F9 quit and relaunch the overlay to pick them up** | Codex, direct |
| ☐ | RUNTIME-1 | **PROPOSED (awaiting Greg's go) — game truth reaches runtime state from EVERY launch path** (advisor diagnosis 2026-06-12 ~10:47 AM from Greg's F9-mid-game field test; full chain in the rolling log): the LaunchBox plugin already posts /api/game/start (Plugin.cs:149) and /api/game/stop (:187), and game_lifecycle.py receives them for Blinky lighting + score tracking — but the handlers NEVER stamp update_runtime_state, so BigBox-direct launches are invisible to F9 seeding (Greg's NES test: state said "browse", the seeder honestly refused, Dewey deflected — pinned behavior WORKING; the gap is upstream). Scope: (R1) /api/game/start stamps in_game + title/platform/game_id, /api/game/stop clears to browse — also fixes the never-resets-on-exit hole; (R2) freshness gate in deweyOverlayRuntimeSubject (scorekeeper convention; advisor's R2 order omitted it — the orphaned April file at the repo-local .aa proves the stale-lie risk); (R3) Dewey chat grounding: fresh in_game truth enters the prompt context with honest provenance so "What game am I playing?" answers naturally; absent/stale keeps today's honest deflection. PRECONDITION: the one-launch plugin proof (launch from inside BigBox → GET /api/game/lifecycle-proof/status → start_count increments); if the installed DLL isn't firing, a plugin rebuild/install step precedes R1. Path-scheme debt note (orphan April file + the writer's None-fallback third path) folded into WO-30. **PRECONDITION PASSED 2026-06-12 ~11:15 AM: Greg's Dolphin run delivered the proof unprompted — start_count=2, last_start = "F-Zero GX" / Nintendo GameCube / game_id, received 15:14:27Z with a clean exit at 15:15:35Z, while runtime state sat at mode="browse" the whole time. The installed plugin DLL is LIVE on BigBox-direct launches; no rebuild step needed. SCOPE CLARIFICATION (recorded for the next reader): RUNTIME-1 = Dewey KNOWS THE TITLE (runtime truth). LITERAL SCREEN-VISION (Dewey commenting on what is on screen via screenshots + a multimodal model) is a DIFFERENT, larger concept — Greg's 2026-06-12 ruling: let vision go for now (explicit non-goal this pass); his persona's deflections ("my optics aren't wired up to the main screen") are working as designed and stay as the fallback voice for anything runtime truth cannot answer** **ORDER WRITTEN 2026-06-12 midday (§RUNTIME-1, four rungs incl. its own dist rebuild) — Rung 1 of the LIVE-PLAY STACK; batched with PAUSE-1-AUDIT (Greg asked for all four rungs in one run; advisor counter-ruled: the pause WAVE cannot be written blind per the WIZ-4 grammar lesson, and COACH still has open Greg rulings — batch = RUNTIME-1 + read-only PAUSE-1-AUDIT, the rest staged).** **DONE 2026-06-12 ~1:15 PM (Executor: Codex, plan mode; plan reviewed by advisor with a 3-point adjustment — no-fallback drive roots, started_at dropped, constants named): R1 54a5ee8 (lifecycle stamps in_game/clears on stop; skip-stamp-with-warning when app.state.drive_root missing, WHY cites the April orphan), R2 af73fa5 (24h freshness gate, marathon-session WHY verbatim; BONUS: legacy `platform`-field fallback removed — contract fields only), R3 ffcf47b (get_fresh_runtime_game {title, platform} only; CABINET RUNTIME TRUTH block appended to the system prompt when fresh, nothing when absent; built a STRICTER drive-root resolver beside the legacy fallback one), R4 252728b (dist-only, 23 files). Codex's plan-mode contradiction note (plan-doc base text still said started_at; adjustment controls) = the discipline working. Advisor verified independently: lifecycle 28 / dewey 132 / scorekeeper 99 / helper 7 / frontend 15/15 re-run personally, all matching Codex's numbers; R1/R2/R3 diffs read line-by-line; dist marker grep-confirmed. Constants agree: 86,400,000 ms / 86,400 s. LIVE ACCEPTANCE (Greg): backend restart + overlay relaunch → launch any game from inside BigBox → F9 → "what game am I playing?" → Dewey names it.** **ACCEPTANCE FAILED 3× 2026-06-12 afternoon → ROOT CAUSE FOUND, LIVE-REPRODUCED, NOT RUNTIME-1's code (full chain in the rolling log): the plugin's start post sends the game as `title` (Plugin.cs:143) but GameStartRequest requires `game_name` — FastAPI 422s BEFORE the handler, so the stamp (and the endpoint's pre-existing LED/score/marquee bridging) has NEVER run for a plugin start; the stop post is unvalidated and always succeeds, which is why exits clear. Advisor replayed the exact captured payload → 422 confirmed. ADVISOR CORRECTION on this row: the earlier "field-proven both directions" claim was wrong — only the stop side was ever observed; the start-stamp was inference from a final state. FIX = RUNTIME-1b (§ below): backend accepts the plugin dialect + the verbatim-payload pin test that was always missing + the truth-block usage-guidance rider** | Codex |
| ☑ | RUNTIME-1b | **The 422 killer** — backend accepts the plugin's real start payload (`title` alias for game_name, at-least-one validator), pins the VERBATIM captured F-Zero GX payload → 200 + stamped (the cross-contract test whose absence hid this for months), negative pin (neither field → still 422), plus the truth-block usage-guidance line in dewey_chat. No DLL rebuild — the installed plugin stays untouched. **DONE 2026-06-12 ~3:00 PM (Executor: Codex, plan mode; advisor 3-point adjustment honored — v2 validator with runtime check documented (pydantic 2.12.3, sibling-model precedent), response-field assert, empty-game_name negative): R1 720d837 (validator copy-don't-mutate, whitespace-aware, both WHYs incl. "empty names stamp lies"), R2 2a79b67 (guidance line inside the block; fresh/stale/missing-root pins extended). Advisor verified independently: lifecycle 31, dewey 132, touched-files 28 re-run personally, all matching; both diffs read line-by-line. Backend restart → Greg's fourth-time acceptance** Side notes queued: plugin installed twice (LaunchBox\Plugins\ + Core\Plugins\, drift risk); blast-radius observation — plugin-start LED/score/marquee bridging has been dead since the plugin shipped, panels visibly worked via other paths | Codex |
| ☐ | PAUSE-1 | **GAME QUIETS WHEN DEWEY IS SUMMONED (Greg's priority ruling 2026-06-12 ~11:25 AM: this outranks screen-vision — "when you're trying to talk to Dewey and there's a loud game playing, it's going to be very difficult for the [mic capture] to pick up" — the STT-garble case).** Field finding: F9 quiets RetroArch games but NOT Dolphin (F-Zero GX kept running under the overlay). MECHANISM DIAGNOSED (advisor, from the live configs): RetroArch's behavior is a HAPPY ACCIDENT — RetroArch-Controller\retroarch.cfg has input_audio_mute="f9" (:185 — the same key Dewey summons on = instant silence) AND pause_nonactive="true" (:3045 — full pause when the window loses focus, e.g. clicking the overlay). Nobody built it; it IS the spec to replicate. Dolphin HAS the equivalent flag and it is OFF: dolphin-emu\...\Config\Dolphin.ini:22 PauseOnFocusLost = False. Proposed lane (audit → design → orders): (a) AUDIT all certified lanes for native pause-on-focus-loss settings (dolphin, cemu, pcsx2, ppsspp, duckstation, rpcs3, yuzu, redream + Chuck's mame/model2/supermodel/teknoparrot) — settings flips are EMULATOR CONFIG WRITES = Wiz's guarded machinery, his backups, his grammar adapters; (b) OVERLAY FOCUS RUNG: main.cjs deliberately does NOT take focus on reveal (to avoid stealing game input) — with pause-as-goal, taking focus IS the feature trigger; flip to focus-on-reveal / restore-on-hide, design tension recorded; (c) named honest gaps for emulators without the setting (mute-fallback option needs its own audit — per-app audio session control is a new dependency question); (d) the RetroArch F9-mute collision gets a ruling (keep the accidental mute? rebind? it double-fires with the summon). Sequencing: audit order can be written immediately; build wave AFTER RUNTIME-1 closes Dewey; Greg rules whether it executes before the Gunner plan pass. **GO (Greg, 2026-06-12 ~11:40 AM): "let's build in the pause capability for the whole Arcade Assistant library" — full-library scope authorized; PAUSE-1 is Rung 2 of the DEWEY LIVE-PLAY STACK (§ design plan above); jumps the Gunner pass. AUDIT ORDER WRITTEN midday (§PAUSE-1-AUDIT, read-only, evidence doc + proposed flip list under docs/audits/) — batched after RUNTIME-1; the write-wave order gets drafted FROM the audit evidence.** **AUDIT DONE 2026-06-12 ~1:20 PM: commit 1d49ea2, EVIDENCE.md only (+175), zero writes outside the folder, every claim file:line-cited — advisor reviewed and APPROVED. Key findings for the wave: (a) STRONG NATIVE FITS, flips through existing Wiz lanes: Dolphin Tri-Force PauseOnFocusLost, PCSX2 PauseOnFocusLoss (dedicated preview/apply lane), PPSSPP PauseOnLostFocus + PauseWhenMinimized, yuzu pauseWhenInBackground + muteWhenInBackground, DuckStation PauseOnFocusLoss; RetroArch ×3 already true, no flip; (b) THREE-DOLPHINS FINDING: LaunchBox's "Dolphin" entry points at a MISSING exe (dead entry → WIZ-1); the live GameCube lane is Dolphin-Controller (dolphin-2412) whose 10-line Dolphin.ini LACKS the key entirely — key-add is fixture-gated (sibling-file grammar exists ×2, or Greg's one-minute GUI toggle, Redream precedent); (c) NAMED GAPS (no native key found): Cemu, Redream, RPCS3, MAME, Hypseus, Model 2, Super Model, TeknoParrot; (d) F9 COLLISION FAMILY (now THREE, the keymap sweep is mandatory): RetroArch input_audio_mute=f9; Supermodel music-volume-down (docs); **Dolphin default TakeScreenshot=F9 (Greg live, 2026-06-12 ~3:33 PM — every Dewey summon during a Dolphin game snaps a PNG; the Dolphin lane gains a second fixture-gated write: unbind/move TakeScreenshot in the hotkey config)**; (e) WIZ SANCTION QUESTION for the wave: pause keys are UI/interface-class, likely outside the controller-scoped sanctioned key sets — the wave order must extend the sanctioned-key whitelist explicitly with WHYs + tests, not write around it; (f) six dead LaunchBox emulator entries enumerated → WIZ-1 evidence. Overlay focus rung notes captured (forceRevealWindow :97-104; hide-focus-restoration = live-verify question)** | advisor audit → Codex |
| ☐ | DEWEY-13 | **DEWEY'S EYES — live screen-vision (Greg, 2026-06-12 ~11:35 AM: "if we could build that in, that's magical" — supersedes the let-go ruling from an hour earlier; the advisor's "much bigger concept" framing was priced for building from scratch and is WITHDRAWN on evidence):** the ENTIRE pipeline already exists — backend/services/vision_score_service.py captures screenshots (mss, window-targeted with full-screen fallback, saved under a screenshots dir) and sends them to GEMINI VISION (httpx → GEMINI_ENDPOINT/GEMINI_MODEL from ai_config, base64 inline) to read scores for Sam. Dewey vision = REUSE: same capture, same endpoint, a historian prompt instead of a score prompt. Genuinely new pieces (the design): (a) a deterministic "look at the screen" intent in the DEWEY-6 classifier + capability action (capture only WHEN ASKED — privacy/scope fence; the screen can contain anything); (b) ad-hoc capture door (Sam's trigger is game-exit; capture_screen() looks directly reusable); (c) THE OVERLAY-IN-SHOT problem: Dewey's own HUD occupies a fixed ~420×700 bottom-right rect when summoned — crop it from the capture (cleanest), or hide-capture-reveal; (d) provenance + persona honesty: answers cite "from a live look just now," deflection rights retained ("I looked but can't tell"), screenshots expire, never silently persisted; (e) cost/latency: one Gemini Vision call per look (~1-3s) on Greg's existing key — trivial at cabinet scale. LAYERING: RUNTIME-1 stays the deterministic instant title truth; vision adds "what's HAPPENING on screen." SYNERGY: PAUSE-1 before vision — a paused game is a STABLE screenshot and a quiet mic. Proposed ladder: RUNTIME-1 → PAUSE-1 → DEWEY-13; Greg ranks. **RATIFIED into the DEWEY LIVE-PLAY STACK as Rung 3 (Greg, 2026-06-12 ~11:40 AM, "let's do it right") — design in the § plan section; order drafted after the PAUSE-1 wave lands** | advisor design → Codex |
| ☐ | COACH-1 | **DEWEY THE COACH — Rung 4 of the DEWEY LIVE-PLAY STACK (Greg, 2026-06-12 ~11:40 AM: "Dewey can actually be a coach from time to time in certain games… that's a game changer, for real").** V1 model = PAUSED-FRAME COACHING: summon Dewey mid-game (pause holds the frame, mic is quiet), he looks (Rung 3) + knows (Rung 1 title, LaunchBox metadata, Gemini game knowledge) and coaches — boss patterns, routes, what-to-try-next — like a corner man between rounds. Scope honesty per Greg's own instinct ("maybe not all 10,000 games"): ALWAYS best-effort-with-honesty, PLUS a small curated COACH-CERTIFIED starter set proven on the office bench (clear-HUD, knowledge-rich classics) advertised confidently — the Wiz certified-lanes idiom. Teachable per-game coach-notes ledger (human-editable, alias-file precedent) outranks model knowledge. LIVE running commentary = explicitly v2+ (cost/latency/UX unsolved; must not block v1). Full design + discussion agenda in the § plan section; orders after Rungs 1-3 | advisor design → Codex, after rungs 1-3 |
| ☐ | SUMMON-1 | **THE CANONICAL SUMMON INPUT (Greg's realization, 2026-06-12 ~3:50 PM: "F9 is a function in other emulators that I was essentially trying to supersede… maybe not the best keyboard choice… I'm open to F1, or a combination… something that would definitely cause Dewey to come up FOR SURE").** Design ruling needed: today F9 is CONTESTED TERRITORY — three emulator-native collisions found in one afternoon (RetroArch mute, Supermodel volume, Dolphin screenshot) + the backend hook + the Electron registration all share it. Candidate analysis for the discussion: F1 is WORSE (RetroArch's menu toggle, legacy AHK pause service precedent); true multi-key chords (F8+F9) are NOT OS-registrable as global hotkeys; MODIFIER combos ARE (Ctrl+F9 / Ctrl+Alt+D class — essentially never bound by emulators, Electron-accelerator-native); rare keys (Scroll Lock class) are unowned but obscure. THE ARCADE INSIGHT that should drive the ruling: the production summon is ultimately a PHYSICAL CABINET BUTTON wired through the encoder — the keyboard binding just needs to be (a) encoder-emittable, (b) unowned by every emulator lane, (c) one canonical choice forever. Path: pick 2-3 candidates → clear them against the PAUSE-1-AUDIT evidence (the per-lane keymap sweep already exists) → Greg rules → one small order migrates sidecar accelerator + backend hook + Shift+F9-quit + docs; the PAUSE wave then unbinds the old F9 collisions per lane. Note: "F9 broken" today = the DEAD SIDECAR (verified ~3:40 PM, no Electron process), NOT a key-design failure — diagnosis precedes redesign. **VOICE-FIRST RE-WEIGHTING (Greg, ~4:40 PM: "there's a voice component… I'm trying to take great strides in getting this right"):** customers summon-and-TALK; typed-character costs are OPERATOR-side only (the global hotkey still eats its key machine-wide — initials entry, search fields, paths — but that's Greg's workflow, not the customer's). Insert vs Backslash now effectively co-equal for customers; Greg's ruling. **DESIGN ADDITION for the migration order: the summon ARMS, not just reveals — press → game quiets (PAUSE wave) → overlay appears → MIC ALREADY LISTENING (press-and-speak, no second action). The overlay's existing voice-capture machinery gains an auto-arm-on-summon path, gated on the quiet rung landing first (clean audio).** **RULED 2026-06-12 ~4:45 PM (Greg): THE SUMMON KEY IS BACKSLASH (\) — "a definite decision… does not interfere with any other emulators… seldom used." Candidate gauntlet (D → Space → Alt+Space → Shift+Z) each rejected on the ratified filter with Greg concurring; voice-first re-weighting made the operator-side path-typing cost his knowing, accepted call. WINDFALL: F9 RETURNS TO THE EMULATORS — the collision unbinds drop out of the pause wave. SUMMON-1-AUDIT superseded, folded into SUMMON-2 R0. Migration order written: §SUMMON-2 (R0 clearing sweep with STOP-on-any-binding → R1 sidecar '\\' + 'Shift+\\' quit → R2 backend listener → R3 advertised-string sweep → R4 ARM-ON-SUMMON → R5 dist); acceptance = press \ mid-game → overlay appears LISTENING → speak "what game am I playing?" → Dewey names it (closes Rung-1 acceptance in the same breath). SUMMON-2 DONE 2026-06-12 evening — reports never relayed (courier hop); advisor reconciled ENTIRELY FROM DIFFS per the handoff pattern: R0 657d92c (grammar-aware evidence; the Hypseus KEY_CONSOLE STOP + disposition), R0.5 drive-level eviction VERIFIED LIVE (hypinput.ini KEY_CONSOLE = SDLK_END, columns intact), R1 529ca23 (named accelerator constants, isRegistered verdict logging, aa:overlay-hidden dispatch, Ctrl+backslash quit, honest strings), R2 b6ba132 (DEFAULT_SUMMON_HOTKEY backslash + WHY, HOTKEY_OVERLAY env knob preserved, gateway bridge comment-only as pre-authorized; BONUS INTEL: hotkey.py carries a best-effort sidecar BOOTSTRAP, AA_HOTKEY_BOOT_DEWEY_OVERLAY default true — BOOT-1 reads its mechanics), R3 055a0f8 (11 mechanical truth lines; living-doc edits judged in-scope post-hoc, true session records untouched), R4 0329f64 (pure arm/disarm predicates in deweyOverlayVoiceArm.js, full eligibility + disarm-on-hide), R5 c1458d0 (PURE dist, 24 files). Advisor re-ran personally: hotkey 10, frontend 22/22 across 4 suites. GRAND ACCEPTANCE PENDING. INCIDENT-2 reconciled in the same pass: LoRa platform-filter stale results, Greg-assigned DIRECT fix self-reported same hour (bezel precedent) — a303c83 + pure dist 81710dd: stale filter results now BLANK honestly with the blocking-load state instead of lying (loadedLibraryPageCacheKey tracking, WHY present, Codex added launchboxLibraryFilterFreshness.test.js unprompted); advisor approved post-hoc from the diff, no collision with LORA-9's toast region** | advisor design → Greg ruling |
| ☐ | DOCS-4 | Day-4 advisor docs housekeeping (this morning's session record + acceptance verdicts, DEWEY-9 diagnosis revision, LORA-9/BOOT-1/BUILD-3/DOCS-4 rows + order texts). RUN DIRECT at day close | Codex, direct |

## DOCS-1 — Advisor docs housekeeping commit (RUN DIRECT — no plan mode)

```
WORK ORDER DOCS-1 — advisor docs housekeeping commit. Docs only; no code.
RUN DIRECT — no plan mode (verbatim steps, nothing to plan).

WHY (2026-06-11): the worktree has carried uncommitted advisor docs since the
2026-06-10 night session (handoff: "have an executor do the docs housekeeping
commit"). Committing them separately keeps advisor history clean of product code.

1. Run: git status --short
   EXPECTED exactly three entries:
     M ROLLING_LOG.md
     M docs/golden-drive-execution-plan-2026-06-09.md
     ?? docs/persona-constitution-2026-06-10-DRAFT.md
   If ANYTHING else appears (any code file, frontend/dist, anything), STOP and report.
2. git add ROLLING_LOG.md docs/golden-drive-execution-plan-2026-06-09.md "docs/persona-constitution-2026-06-10-DRAFT.md"
3. Commit exactly:
   "DOCS-1: advisor housekeeping - rolling log + plan doc through 2026-06-11; persona constitution draft added"
4. Verify (paste verbatim): git status --short; git log -1 --stat; git diff --check
   The commit must contain exactly the three files. Working tree clean after
   (advisor may still be editing docs live - if status shows the same advisor
   docs modified again post-commit, report it, do not commit twice).

Report per standing rule 9.
```

## SAM-6 — Sam front-door wave R1–R4 (advisor diagnosis 2026-06-11)

```
WORK ORDER SAM-6 (advisor diagnosis 2026-06-11) — Sam front-door wave, R1–R4.
One commit per rung. Stopping on a rung is SUCCESS. You will be run in PLAN
MODE: produce your rung-by-rung plan first; execute after approval.

AUDIENCE NOTE (applies to every line you write): a human being will read this
code and must understand what was done and why without asking you. Favor plain
names and small functions over cleverness; every non-obvious line carries a
WHY comment citing SAM-6 and the rung. Fail loud. Don't lie. Leave the why.

WHY: Sam's constitution library has a tested deterministic front-door —
route_for_text (sam_constitution.py ~:751), detect_direct_template (~:806),
21 green tests in backend/tests/test_sam_constitution.py — but the live chat
path NEVER CALLS IT: backend/routers/sam.py imports only
capability_registry_for_prompt (:19). Chuck and Blinky both wire theirs
(chuck_service.py chat_with_chuck ~:223/:236, blinky_chat_service.py
~:232/:245); Sam — the panel Greg says must work at all times — is the
outlier. Second gap: a named-game score question ("what's the high score on
Galaga?") loads NO score data into context — _assemble_extra_context
(sam.py ~:61-80) loads capabilities/player/readiness/session and tournament
history only; the LLM is left to answer Sam's core question with no scores =
hallucination or deflection risk. Third gap: the spoken-title garbles LORA-8
solved for LoRa (configs/title_aliases.json + gateway/services/
titleAliasResolver.js) hit Sam identically; the backend has no alias
consumption. This wave applies the ratified LORA-5 front-door pattern
(normalize → classify once → verdict-driven handlers/context; one resolver)
at Sam's actual scale.

Re-read FIRST; STOP on mismatch (line numbers drift — anchor by names):
- backend/routers/sam.py: _assemble_extra_context (~:61), the
  looks_like_tournament_history_query gate (~:74), sam_chat (~:83),
  SamChatRequest (~:41), SamChatResponse (~:47)
- backend/services/sam_service.py: chat_with_sam (~:138), _build_system_prompt (~:78)
- backend/services/sam_constitution.py: route_for_text (~:751),
  detect_direct_template (~:806), capability_registry_for_prompt (~:927)
- backend/services/chuck_service.py: chat_with_chuck ~:199-252 (the house
  wiring pattern to mirror, incl. the provider "deterministic" reply shape)
- backend/routers/scorekeeper.py: _normalize_game_name (~:520),
  get_high_scores_index_file (~:533), load_high_scores_index (~:650)
- backend/services/sam_tournament_history.py: looks_like_tournament_history_query
- configs/title_aliases.json (repo root; LORA-8; HUMAN-EDITABLE — READ ONLY here)
- gateway/services/titleAliasResolver.js (parity reference only — do not edit)

SCOPE FENCES (whole wave):
- Touch NOTHING under gateway/ or frontend/. configs/title_aliases.json is
  read-only. No writes from the chat path — Sam READS state; index
  regeneration stays with the scorekeeper endpoints. Do not refactor
  scorekeeper.py beyond the single normalizer extraction in R3. Do not merge
  sam_constitution with its siblings — per-panel siloing is a chosen tradeoff
  (Greg, 2026-06-10), not drift.
- Existing tests are IMMUTABLE LAW. If any rung needs a pinned test changed,
  STOP — advisor sign-off first.

R1 — classifier beside the flow (no behavior change)
0. Baseline (AMENDED 2026-06-11 after a correct Codex STOP — the original
   text referenced the spec file R1 itself creates): run the PRE-EXISTING
   suites once and paste the output (all green expected; STOP and report if
   not — do not start on red):
     python -m pytest backend/tests/test_sam_constitution.py backend/tests/test_sam_s3_safety.py backend/tests/test_scorekeeper_service.py backend/tests/test_scorekeeper_endpoints.py backend/tests/test_scorekeeper_live_score.py backend/tests/test_scorekeeper_mame_status.py -q
   backend/tests/test_sam_front_door.py does NOT exist yet — R1 step 2
   creates it; it is excluded from this baseline by design.
1. New backend/services/sam_intent_classifier.py: normalize(text) +
   classify(text) → verdict {intent, slots} for intents:
   route_handoff (slots: targetGem, situation — RULED 2026-06-11 in plan
   mode: handoffs are a first-class verdict so one classification pass
   decides everything), capability_discovery, live_score_truth,
   voice_write_request, tournament_history, score_lookup_named_game
   (slot: rawTitle), score_lookup_current, open_chat (default).
   Table-driven patterns, each pattern group commented with an example
   utterance. REUSE CONSTRAINT: for route_handoff the classifier CONSUMES
   the existing ROUTING_TRIGGERS table from sam_constitution.py as its
   single pattern source — wrap it, do not copy its patterns into a second
   table (LORA-1's drifted-lists finding, kept out of the new front-door);
   same rule for detect_direct_template's three cases: reuse, don't
   duplicate.
2. New backend/tests/test_sam_front_door.py: utterance table (≥25 rows;
   include STT-garble rows) → expected intent+slots. PARITY REQUIRED before
   anything is wired: for every input matched today by route_for_text
   triggers, detect_direct_template's three cases, and
   looks_like_tournament_history_query, the classifier returns the
   equivalent verdict — same inputs in, same decisions out (LORA-5 R3a
   lesson: parity first).
3. No production call sites change in R1.
Verify (paste verbatim):
  python -m py_compile backend/services/sam_intent_classifier.py
  python -m pytest backend/tests/test_sam_front_door.py backend/tests/test_sam_constitution.py -q
Commit: "SAM-6 R1: sam intent classifier beside the flow; parity with existing detectors pinned"

R2 — wire the front-door (Sam matches its siblings)
1. Sam's chat path classifies ONCE per turn, before context assembly and LLM
   dispatch; the verdict drives: route_for_text handoff reply first, then
   detect_direct_template reply — mirroring chat_with_chuck's order and its
   deterministic reply shape (provider "deterministic", model
   "sam_constitution"). Placement (router vs service) is your call — make it
   in the plan, keep the route thin, classify exactly once, leave a WHY at
   the call site.
2. SamChatRequest gains the optional mode/audience fields its siblings'
   requests carry (re-read the chuck router for the exact field names; STOP
   on mismatch); defaults preserve today's behavior (chat/customer).
   SamChatResponse gains OPTIONAL fields only (routed, directTemplate,
   turnMode, sessionAudience — None defaults); the existing four fields are
   untouched so existing clients are unaffected. No frontend changes.
3. Deterministic replies short-circuit BEFORE _assemble_extra_context (no
   context cost on template turns); open_chat flows exactly as today.
4. Tests (route level, through POST /api/local/sam/chat): capability
   discovery answers deterministically; live-score truth template fires;
   voice write request refuses in voice mode; a routing-trigger utterance
   returns the handoff shape; an open-chat utterance still reaches the LLM
   path.
Verify (paste verbatim):
  python -m pytest backend/tests/test_sam_front_door.py backend/tests/test_sam_constitution.py backend/tests/test_sam_s3_safety.py -q
Commit: "SAM-6 R2: Sam chat wires the constitution front-door (route + direct templates)"

R3 — named-game score context (the honesty rung)
1. New backend/services/sam_title_resolution.py: normalize + alias-aware
   resolution of a spoken title to a high-scores-index key. Move
   _normalize_game_name out of routers/scorekeeper.py into this module and
   import it back from there (one normalizer — kills the drifted-regex
   class; scorekeeper.py changes are limited to that import swap). Alias
   source: configs/title_aliases.json, read-only, tolerated-absent.
2. Cross-language pin test (SAM-3 precedent): a real alias from
   configs/title_aliases.json resolves identically through the Python
   reader as through the gateway resolver's documented mapping — pin the
   FILE CONTRACT (shape + at least one real alias), not the JS
   implementation.
3. _assemble_extra_context: verdict score_lookup_named_game → resolve title
   → read that game's top entries from the high-scores index FILE
   (read-only; include indexGeneratedAt) into context as
   {status: ok|miss|unavailable, game, topScores}. miss = title resolved,
   no scores recorded — say so; unavailable = index missing/unreadable —
   say so (DEWEY-3 shape; never silent). score_lookup_current reuses the
   existing current-game context loader read-only.
4. _build_system_prompt gains ONE instruction line: score answers come ONLY
   from provided context; on miss/unavailable, say so plainly.
5. Tests: named-game query loads targeted context (tmp drive_root fixture);
   garbled title resolves via alias; unknown title → miss honesty; missing
   index → unavailable honesty; current-game query unchanged; scorekeeper
   suites still green after the normalizer extraction.
Verify (paste verbatim):
  python -m pytest backend/tests/test_sam_front_door.py backend/tests/test_scorekeeper_service.py backend/tests/test_scorekeeper_endpoints.py backend/tests/test_scorekeeper_live_score.py backend/tests/test_scorekeeper_mame_status.py -q
Commit: "SAM-6 R3: named-game score context with honest miss/unavailable; one title normalizer"

R4 — classify once (absorb the ad-hoc hook)
1. The looks_like_tournament_history_query gate in _assemble_extra_context
   is replaced by the R1 verdict (tournament_history) — context loaders are
   keyed off the single classify call. grep FIRST for other callers of
   looks_like_tournament_history_query; if any exist outside tests, STOP
   and report. The query function itself stays.
2. Tests: the R1 parity utterances still load tournament-history context;
   sam.py contains exactly one classification entry point (WHY comment at it).
Verify (paste verbatim):
  python -m pytest backend/tests/test_sam_front_door.py backend/tests/test_sam_constitution.py backend/tests/test_sam_s3_safety.py backend/tests/test_scorekeeper_service.py -q
  git grep -n "looks_like_tournament_history_query" -- "*.py"
Commit: "SAM-6 R4: classify once; ad-hoc tournament hook absorbed"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## CHUCK-1 — Native demul + flycast arcade config renderers (advisor diagnosis 2026-06-11)

```
WORK ORDER CHUCK-1 (advisor GUI-first promise audit, 2026-06-11) — make the
demul and flycast_arcade config lanes REAL, rungs R0–R3. One commit per rung.
Stopping on a rung is SUCCESS. You will be run in PLAN MODE: produce your
rung-by-rung plan first; execute after approval.

AUDIENCE NOTE (applies to every line you write): a human being will read this
code and must understand what was done and why without asking you. Favor plain
names and small functions over cleverness; every non-obvious line carries a
WHY comment citing CHUCK-1 and the rung. Fail loud. Don't lie. Leave the why.

WHY (Greg's doctrine, 2026-06-11: the GUI is the SPEC — missing features get
BUILT): Chuck's panel promises six arcade emulator config lanes
(CHUCK_PREVIEW_EMULATORS, ControllerChuckPanel.jsx ~:70). Four are native:
mame/mame_gamepad render validated MAME XML
(chuck_appliance_mapping.py _render_for_emulator ~:453), model2/supermodel
have hand-built native key maps (_model2_patch ~:373, _supermodel_patch
~:386). demul and flycast_arcade fall through to _generic_patch (~:417) — a
generic key transform with NO emulator grammar behind it. The domain registry
(controller_chuck_domains.py demul ~:198, flycast_arcade ~:224) targets the
real config files (padDemul.ini, emu.cfg) and the writer
(chuck_config_writer.py) backs up and validates honestly — but the CONTENT
written is almost certainly keys neither emulator reads. Additionally,
Flycast commonly stores per-device input mappings in mappings/*.cfg rather
than emu.cfg — the true write target must be DETERMINED, not assumed.

Re-read FIRST; STOP on mismatch (anchor by names, line numbers drift):
- backend/services/chuck_appliance_mapping.py: CHUCK_TARGETS (~:32),
  _render_text_config (~:425), _render_for_emulator (~:453),
  _model2_patch (~:373), _generic_patch (~:417), _candidate_config_hints (~:463)
- backend/services/controller_chuck_domains.py: demul (~:198),
  flycast_arcade (~:224) ChuckDomain entries incl. config_path_hints
- backend/services/chuck_config_writer.py: CHUCK_LIVE_WRITE_DOMAIN_IDS (~:53),
  apply_chuck_config_patch (~:81)
- backend/tests/test_chuck_appliance_mapping.py (existing expectations)
- frontend/src/components/Assistants.jsx ~:238-243 (the chuck-redesign alias
  renders the LEGACY components/ControllerChuckPanel — R3 only)

SCOPE FENCES (whole order):
- READ-ONLY at drive level: you may read Emulators\Demul\* and
  Emulators\Flycast\* config files; you must NEVER write, create, or modify
  anything under Emulators\ (repo code + repo tests + fixtures only).
- Do not touch mame/mame_gamepad/model2/supermodel render paths.
- Do not touch Wizard-owned configs or services. Do not modify
  chuck_config_writer's safety architecture.
- Existing tests are IMMUTABLE LAW; STOP for advisor sign-off if one must change.

R0 — diagnose the real grammar on the drive (read-only; fixtures committed)
1. Read the ACTUAL installed configs: Emulators/Demul/padDemul.ini and
   Emulators/Flycast/emu.cfg; list Emulators/Flycast/ recursively for
   mappings/ or per-device input files and read any found. If an install is
   absent, STOP that emulator's lane and report (the other lane continues).
2. In your report: paste each file's input/controller-relevant sections
   verbatim, and state where Flycast ACTUALLY reads arcade input mappings
   (emu.cfg vs mappings/*.cfg) based on what exists on disk.
3. Run _generic_patch over the standard controls.json mapping set (a quick
   python -c or scratch test is fine) and paste what keys it currently
   produces — this documents the before-state gap.
4. Commit sanitized copies of the real input sections as test fixtures under
   backend/tests/fixtures/chuck_native_configs/ (input mappings only, no
   paths/secrets), plus a SOURCES.md noting drive origin and date.
Verify (paste verbatim): git status --short; the fixtures directory listing.
Commit: "CHUCK-1 R0: real demul/flycast config grammar captured as fixtures"

R1 — demul native renderer
1. New _demul_patch in chuck_appliance_mapping.py mapping controls.json
   control keys to demul's REAL padDemul.ini grammar (sections + key names
   exactly as the R0 fixture shows). Wire it into _render_text_config beside
   _model2_patch. If padDemul.ini is sectioned INI, the renderer must produce
   section-correct patches — if the managed-block approach cannot express
   that correctly, say so in the plan and patch via the line/section writer
   instead; do not ship a block demul ignores.
2. Update the demul ChuckDomain support_evidence to cite the R0 fixture.
3. Tests: render against the fixture grammar; assert real demul key names;
   assert non-input lines untouched; configure-all preview includes demul
   with native keys.
Verify (paste verbatim):
  python -m pytest backend/tests/test_chuck_appliance_mapping.py backend/tests/test_cemu_controller_config_preview.py backend/tests/test_cemu_controller_config_backup.py backend/tests/test_chuck_readiness_service.py -q
Commit: "CHUCK-1 R1: demul renders native padDemul.ini grammar (fixture-pinned)"

R2 — flycast_arcade native renderer + true target
1. Per R0's determination: if Flycast reads arcade input from mappings/*.cfg,
   update flycast_arcade's ChuckDomain config_path_hints to the true
   target(s) and write the native per-device grammar; if emu.cfg is truly
   the input home, render its native keys. Either way: new _flycast_patch
   (or equivalent) producing grammar the fixture proves Flycast reads.
2. Update support_evidence to cite the R0 fixture and the determined target.
3. Tests: same shape as R1 (native keys asserted against fixture; wrong-file
   regression: the renderer must target the determined file, not blindly
   emu.cfg).
Verify (paste verbatim): same pytest list as R1.
Commit: "CHUCK-1 R2: flycast arcade renders native grammar to its true config target"

R3 — rider: chuck-redesign alias renders the redesign
1. In Assistants.jsx (~:238-243), the alias 'chuck-redesign' currently
   renders the LEGACY components/ControllerChuckPanel. Point it at
   ControllerChuckPanelRedesign (or delete the alias if you find nothing
   references it — grep first and report which you did and why).
2. Verify: cd frontend && npx vite build 2>&1 | findstr /i "error" (no
   matches expected); restore any dist churn before commit.
Commit: "CHUCK-1 R3: chuck-redesign alias renders the redesign panel"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## CHUCK-2 — Descope Chuck to four native lanes; widen the Gunner handoff (D7)

```
WORK ORDER CHUCK-2 (D7 ruling, 2026-06-11) — descope Chuck to his four native
lanes; widen the Gunner handoff. Rungs R1–R3. One commit per rung. Stopping on
a rung is SUCCESS. PLAN MODE: plan first, execute after approval.

AUDIENCE NOTE (every line): a human being will read this code and must
understand what was done and why without asking you. Plain names, small
functions, WHY comments citing CHUCK-2/D7 at every non-obvious line. Fail
loud. Don't lie. Leave the why.

WHY (decision D7, Greg 2026-06-11): "Gunner is in charge of all the light gun
games — lessen Controller Chuck's scope." CHUCK-1 R0's drive evidence showed
Demul and standalone Flycast exist ONLY inside Gun Build (Gunner's world);
the cabinet's non-gun Naomi/Atomiswave runs through Wiz's RetroArch
canonical-config machinery, which works today. Chuck therefore descopes from
six promised lanes to the four that are native and real (mame, mame_gamepad,
model2, supermodel). Chat asks about Demul/Flycast/light-gun configuration
hand off to Gunner through the chip system. The GUI is the spec — and the
spec's author just changed it: the GUI must now present exactly four lanes.

ADVISOR TEST AUTHORIZATION (standing-rule exception, granted in this order):
descoping legitimately changes pinned expectations. You are authorized to
update ONLY these existing tests, in the named ways:
- backend/tests/test_chuck_appliance_mapping.py: target lists shrink to four
  (the demul/flycast rows at ~:126-127 and any six-target enumerations).
- backend/tests/test_chuck_constitution.py: registry/tier expectations that
  enumerate demul/flycast lanes or count six targets.
- frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js:
  the demul/flycast lane rows (~:43-44) are removed.
Any OTHER pinned test that fails = STOP and report; no further exceptions.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/services/chuck_appliance_mapping.py: CHUCK_TARGETS (~:32)
- backend/services/chuck_config_writer.py: CHUCK_LIVE_WRITE_DOMAIN_IDS (~:53)
- backend/services/controller_chuck_domains.py: demul (~:198),
  flycast_arcade (~:224)
- backend/services/chuck_constitution.py: CHUCK_READABLE_LANES demul/flycast
  tuples (~:139-140), controls.configure_all targetHint (~:172),
  handoff_gunner template (~:331), the Gunner ROUTING_TRIGGERS entry (~:392)
- backend/services/console_wizard_domains.py: flycast policy notes
  (~:716-761) describing the "Chuck-owned arcade side" split
- frontend/src/panels/controller/ControllerChuckPanel.jsx:
  CHUCK_PREVIEW_EMULATORS (~:70)
- frontend/src/panels/controller/DemulControllerConfigLane.jsx and
  FlycastArcadeControllerConfigLane.jsx (to be deleted; grep imports first)
- backend/tests/fixtures/chuck_native_configs/SOURCES.md (gets a D7 note)

SCOPE FENCES:
- Chuck-side removal ONLY. Build NOTHING in Gunner this order — Gunner gains
  ownership on paper (D7) and in routing; Gunner-side config lanes await a
  future GUNNER order after its own audit.
- Do not touch Wiz's RetroArch canonical configs, services, or the
  .aa\state\wiz tree. Do not touch mame/mame_gamepad/model2/supermodel paths.
- Do not delete the R0 fixtures — they are Gunner groundwork.
- No drive-level changes of any kind.

R1 — backend descope
1. CHUCK_TARGETS → four (mame, mame_gamepad, model2, supermodel); WHY cites D7.
2. CHUCK_LIVE_WRITE_DOMAIN_IDS → the same four.
3. controller_chuck_domains.py: REMOVE the demul and flycast_arcade
   ChuckDomain entries; in their place one dated comment block: transferred
   per D7 — gun-build emulators belong to Gunner; non-gun Naomi/Atomiswave
   input lives in Wiz's RetroArch canonical configs; fixtures retained at
   backend/tests/fixtures/chuck_native_configs/.
4. chuck_constitution.py: remove the two CHUCK_READABLE_LANES tuples; update
   controls.configure_all targetHint to name the four.
5. console_wizard_domains.py: update the flycast/flycast_dreamcast policy
   NOTES (doc strings only, no behavior) to the D7 wording: arcade
   Naomi/Atomiswave input = Wiz RetroArch canonical configs; light-gun =
   Gunner. Do not change policy behavior fields.
6. SOURCES.md: append a dated D7 note (fixtures retained as Gunner groundwork).
7. Tests: per the authorization block; plus a NEW regression asserting
   configure-all preview enumerates exactly the four targets and the
   constitution registry exposes no demul/flycast capability.
Verify (paste verbatim):
  python -m pytest backend/tests/test_chuck_appliance_mapping.py backend/tests/test_chuck_constitution.py backend/tests/test_chuck_readiness_service.py backend/tests/test_cemu_controller_config_preview.py backend/tests/test_cemu_controller_config_backup.py -q
Commit: "CHUCK-2 R1: Chuck descopes to four native lanes (D7); demul/flycast domains transferred"

R2 — widen the Gunner handoff
1. Extend the existing Gunner ROUTING_TRIGGERS entry's patterns so chat/voice
   asks about Demul, Flycast, Naomi/Atomiswave GUN games, or light-gun
   configuration route to Gunner via handoff_gunner. Reuse the existing
   template; only add pattern coverage (plus template wording tweaks ONLY if
   a variant reads wrong for the new cases — say so in the plan if so).
2. Take care non-gun phrasings still flow normally: "configure mame controls"
   etc. must NOT route away. Negative tests required.
3. Tests: new cases in the constitution suite — demul/flycast/light-gun asks
   route to Gunner (both modes/audiences sampled); the four native-lane asks
   do not.
Verify (paste verbatim):
  python -m pytest backend/tests/test_chuck_constitution.py backend/tests/test_chuck_voice_write_rejection.py -q
Commit: "CHUCK-2 R2: Demul/Flycast/light-gun asks hand off to Gunner (D7)"

R3 — frontend descope
1. CHUCK_PREVIEW_EMULATORS → four.
2. Delete DemulControllerConfigLane.jsx and FlycastArcadeControllerConfigLane.jsx
   after grepping for every import/usage (STOP if anything outside the Chuck
   panel imports them); remove their wiring from the panel.
3. chuckConfigPreviewLanes.test.js per the authorization block.
4. Verify: cd frontend && npx vite build 2>&1 | findstr /i "error" (no
   matches); run the chuck lanes test if the frontend test runner supports it
   (report the command you used); restore any dist churn before commit.
Commit: "CHUCK-2 R3: Chuck panel presents exactly his four lanes (D7)"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## DEWEY-6 — Dewey front-door + persona wave (advisor diagnosis 2026-06-11)

```
WORK ORDER DEWEY-6 (advisor diagnosis 2026-06-11; prior audit
docs/audits/panels/dewey.md is REQUIRED READING before the plan) — Dewey
front-door + persona wave, rungs R1–R4 (R3 splits a/b). One commit per rung.
Stopping on a rung is SUCCESS. PLAN MODE: plan first, execute after approval.

AUDIENCE NOTE (every line): a human being will read this code and must
understand what was done and why without asking you. Plain names, small
functions, WHY comments citing DEWEY-6 and the rung. Fail loud. Don't lie.
Leave the why.

WHY: Dewey is the LIAISON (Greg, 2026-06-11): F9 during LaunchBox play
summons him as the customer's front desk; he answers or dispatches to a
specialist via the chip system. Today his turn pipeline violates the
constitution ladder top to bottom: (1) at least nine scattered detectors
re-scan each turn (_detect_media_request ~:972, _is_news_query ~:1487,
_match_hardware_entity ~:845, _find_variant_title ~:619,
_infer_active_subject_from_history ~:999, more); (2) the LLM speaks FIRST
and template logic overwrites or appends to its reply afterward
(_build_media_reply ~:1135 + filler-phrase magic strings ~:2383-2393) — the
root cause of Greg's "stilted conversations"; (3) THE CHIP DECISION IS
UNGOVERNED: target_gem comes from regex-extracting an LLM-emitted
[ROUTE: id] tag (~:2403) with NO validation against known specialists and
NO tests — any tag the model invents becomes a chip; (4) a hard-coded
band-aid (_correct_duck_hunt_arcade_reply ~:898) patches output post-hoc,
same disease as LoRa's retired Pac-Man wrapper; (5) dewey_chat.py carries
its own private normalizers/aliases while sam_title_resolution.py is the
house normalizer (RESOLVER-1 direction: reuse, never fork a third).
This wave applies the ratified LORA-5 front-door pattern at the liaison's
scale: classify once -> verdict drives context, media grounding, routing,
and persona; deterministic facts, model language.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/routers/dewey_chat.py: dewey_chat handler (~:2249-2431), the
  detectors named above, _build_active_subject_context (~:662),
  _build_variant_context (~:684), _build_news_context (~:1582),
  _parse_media_tag (~:789), _extract_tool_call (~:815), DEWEY_MEDIA_TOOL,
  _stream_sse (response contract: reply + gallery_images + target_gem),
  [ROUTE:] extraction (~:2402-2406)
- backend/services/sam_title_resolution.py: normalize_game_name,
  apply_title_alias, load_title_aliases (REUSE — do not duplicate)
- configs/title_aliases.json (HUMAN-EDITABLE; READ ONLY here)
- prompts: _load_prompt (~:1353) / _load_knowledge (~:1341) resolve Dewey's
  prompt + knowledge files — locate the real files before editing
- docs/audits/panels/dewey.md (2026-05-28): the chip map covers
  chuck/wiz/gunner/blinky/lora/voice (doc missing); chip dispatch is
  frontend PANEL_TARGET_MAP -> WS /ws/session
- Existing suites (baseline + immutable): backend/tests/test_dewey_media_intent.py,
  test_dewey_context.py, test_dewey_router.py, test_dewey_service.py,
  test_dewey_news_chat.py, test_dewey_collection_trivia.py,
  test_dewey_historian_prompt.py, tests/backend/test_dewey_image_index_builder.py

ADVISOR TEST AUTHORIZATION (standing-rule exception, granted in this order):
tests that import PRIVATE detector functions this wave retires
(test_dewey_media_intent.py, test_dewey_context.py — verify which) may be
REPOINTED to the classifier equivalents with the SAME assertion semantics
(same inputs -> same decisions). Enumerate every repointed test in the
report. Any other pinned test that fails = STOP; no further exceptions.

SCOPE FENCES (whole wave):
- backend only: touch NOTHING under gateway/ or frontend/. The SSE response
  CONTRACT is frozen: reply text streaming + gallery_images + target_gem
  exactly as today — the chips and panel must not notice this wave.
- /search, /interpret, /news/chat, /trivia/collection endpoints: behavior
  unchanged (they may consume the classifier internally only if zero
  behavior change is proven by their existing tests).
- The file-drop /handoff endpoints, HotkeyOverlay, PANEL_TARGET_MAP, and
  prompt-injection sanitization belong to DEWEY-9 — do not touch.
- Video media types: design the classifier's mediaType slot to carry
  "video" values, but do NOT build video resolution (DEWEY-7).
- configs/title_aliases.json is read-only. No drive-level changes.

R1 — classifier beside the flow (no behavior change)
0. Baseline: run the full suite list above once and paste the output (all
   green expected; STOP and report if not — do not start on red).
1. New backend/services/dewey_intent_classifier.py: normalize(text) +
   classify(text, active_subject, has_prior_turns) -> verdict
   {intent, slots} for intents: route_handoff (slots: targetGem — validated
   against a SPECIALIST registry you define in this module: chuck, wiz,
   gunner, blinky, lora, sam, doc, vicky, with a per-entry chipRenderable
   flag reflecting today's PANEL_TARGET_MAP truth), media_request
   (slots: rawTitle, mediaType — include video as a legal value),
   news_query, trivia_request, lore_question, hardware_entity,
   open_chat (default). Title normalization/aliases via
   sam_title_resolution imports — zero new normalizers.
2. New backend/tests/test_dewey_front_door.py: utterance table (≥30 rows;
   include Greg-style phrasings and STT garbles) -> expected intent+slots.
   PARITY REQUIRED: for every input matched today by each scattered
   detector, the classifier returns the equivalent verdict — same inputs
   in, same decisions out (LORA-5 R3a lesson). Routing rows must cover:
   a valid specialist ask per registry entry, an INVALID/unknown specialist
   tag case, and non-routing asks that must stay home.
3. No production call sites change in R1.
Verify (paste verbatim):
  python -m py_compile backend/services/dewey_intent_classifier.py
  python -m pytest backend/tests/test_dewey_front_door.py backend/tests/test_dewey_media_intent.py backend/tests/test_dewey_context.py -q
Commit: "DEWEY-6 R1: dewey intent classifier beside the flow; parity with scattered detectors pinned"

R2 — chip routing governed (deterministic first, validated fallback)
1. In the /chat handler: classify ONCE at the top of the turn. A
   route_handoff verdict decides target_gem deterministically BEFORE the
   model call (reply still comes from the persona, told via prompt context
   that a handoff chip is being offered, so the words match the chip).
2. The LLM [ROUTE: id] tag is DEMOTED to fallback: only consulted when the
   classifier said open_chat/no-route; the extracted id must validate
   against the specialist registry or be DROPPED with a loud log line
   (never an invented chip). chipRenderable=false targets (e.g. doc until
   DEWEY-9 fixes the frontend map) produce in-reply guidance instead of a
   dead chip — WHY comment explaining the flag.
3. Tests (route level through POST /api/local/dewey/chat, SSE parsed):
   deterministic route ask yields the right target_gem; invalid LLM tag is
   dropped + logged; no-route turns carry target_gem null exactly as today.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_front_door.py backend/tests/test_dewey_router.py -q
Commit: "DEWEY-6 R2: chip routing decided deterministically; LLM route tag demoted to validated fallback"

R3a — media grounded BEFORE the model (the de-stilting rung)
1. media_request verdicts resolve gallery media FIRST (existing image
   resolvers, unchanged), then the model is called WITH a grounded media
   context section (what was found: titles, types, counts, or an honest
   miss/unavailable) so the persona TALKS ABOUT what it is showing.
2. The persona's reply STANDS. _build_media_reply demotes to the
   miss/unavailable honesty shape only (DEWEY-3's ok/miss/unavailable
   states); the filler-phrase magic-string overwrites (~:2383-2393) are
   removed. Galleries ride alongside the reply exactly as today
   (gallery_images contract unchanged).
3. Tests: media ask with local hits -> persona reply references the find +
   gallery populated; media ask with no hits -> honest miss language, no
   template ghost-reply; outage -> unavailable language (existing DEWEY-3
   pins stay green).
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_front_door.py backend/tests/test_dewey_media_intent.py tests/backend/test_dewey_image_index_builder.py -q
Commit: "DEWEY-6 R3a: media resolved before the model; persona speaks over grounded media context"

R3b — verdict-driven context; band-aid retired to data
1. Context loaders (active subject, hardware entity, variant, news) load
   keyed off the single verdict — no detector re-scans. news_query loads
   news context; hardware_entity loads hardware; open_chat loads the lean
   default; every loader's trigger condition carries a WHY.
2. _correct_duck_hunt_arcade_reply retires into a data-driven correction
   table (configs or module-level, human-editable, with the Duck Hunt row
   as the seed) applied as PROMPT GUIDANCE (the model is told the fact),
   not post-hoc output surgery. grep first for other callers; STOP if any.
3. Tests: the pinned duck-hunt behavior still holds via the new path;
   context loading per verdict (news ask gets news context, lore ask does
   not, etc.).
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_front_door.py backend/tests/test_dewey_news_chat.py backend/tests/test_dewey_historian_prompt.py -q
Commit: "DEWEY-6 R3b: context loaders keyed off the one verdict; duck-hunt band-aid retired to data"

R4 — prompt layer + demolition
1. Dewey's prompt file gains the intent policies verbatim (LORA-4 pattern):
   classify-first language, act-in-proportion, honest-miss phrasing, and
   PERSONA VOICE guidance to kill the stilted register (vary sentence
   openings, no canned filler, reference what the gallery shows). Locate
   the real prompt file via _load_prompt candidates first.
2. Demolish the now-dead scattered detectors and private normalizer
   helpers superseded by the classifier + sam_title_resolution. grep every
   name before deleting; anything still referenced stays with a WHY.
3. Full regression: entire suite list from R0 plus the new front-door spec.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_front_door.py backend/tests/test_dewey_media_intent.py backend/tests/test_dewey_context.py backend/tests/test_dewey_router.py backend/tests/test_dewey_service.py backend/tests/test_dewey_news_chat.py backend/tests/test_dewey_collection_trivia.py backend/tests/test_dewey_historian_prompt.py tests/backend/test_dewey_image_index_builder.py -q
  git grep -n "_detect_media_request\|_is_news_query\|_match_hardware_entity\|_correct_duck_hunt" -- "*.py"
Commit: "DEWEY-6 R4: intent policies in Dewey's prompt layer; scattered detectors demolished"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## WIZ-2 — Certify Cemu into the one-click batch (advisor diagnosis 2026-06-11)

```
WORK ORDER WIZ-2 (advisor diagnosis 2026-06-11, from Greg's arrowed Console
Wizard screenshots) — certify Cemu into AUTO_CONFIGURE_BATCH_CERTIFIED.
Rungs R0–R3. One commit per rung (R0 may be report-only if nothing changes).
Stopping on a rung is SUCCESS. PLAN MODE: plan first, execute after approval.

AUDIENCE NOTE (every line): a human being will read this code and must
understand what was done and why without asking you. Plain names, small
functions, WHY comments citing WIZ-2 and the rung. Fail loud. Don't lie.
Leave the why.

WHY: the Console Wizard banner shows [PREVIEW] cemu — parked by
AUTO_CONFIGURE_BATCH_CERTIFIED = {"retroarch", "dolphin", "pcsx2", "ppsspp"}
(console_wizard_manager.py ~:114; the preview_only branch ~:2577 returns the
honest reason "parked from one-click apply until a native writer and
readback validator are certified"). The advisor verified TODAY: Cemu is
installed at LaunchBox\Emulators\cemu_1.26.2 with
controllerProfiles\controller0.xml / controller1.xml / controller3.xml
present, exactly where CEMU_INSTALL_ROOTS looks
(cemu_controller_config.py ~:20-25). Cemu's guarded single-lane pipeline is
FULLY BUILT AND TESTED: discovery (cemu_controller_config.py), parser,
preview, apply, apply_plan, backup, backup_list, restore, and
cemu_environmental_proof — ~13 test files. Certification is therefore a
WIRING-AND-PROOF job: the batch (configure-all) path must drive Cemu through
the EXISTING guarded services with readback validation, then the set gains
"cemu". Greg's words: "get Cemu fixed."

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/services/console_wizard_manager.py: AUTO_CONFIGURE_BATCH_CERTIFIED
  (~:114), the preview/apply lane evaluation around ~:2560-2610 incl. the
  preview_only branch (~:2577), _config_writer_for_emulator (~:2595), and
  the pcsx2 special-case branch (~:2603) — the house precedent for an
  emulator needing its own batch handling.
- backend/services/cemu_controller_config.py (discovery roots ~:20-38),
  cemu_controller_config_parser.py, cemu_controller_config_apply_plan.py,
  cemu_controller_config_apply.py (its backup-before-write + readback
  invariants), cemu_controller_config_backup.py / _backup_list.py /
  _restore.py, cemu_environmental_proof.py (read what it proves and how).
- backend/routers/console_wizard.py: the cemu deep-lane routes (preview,
  backup create/list, proposed-config, apply-plan, apply, restore — the
  test files name them).
- backend/services/console_wizard_domains.py: the cemu domain policy entry.
- Existing tests (baseline + immutable): the 13 cemu test files
  (test_cemu_* and test_console_wizard_cemu_*) plus
  backend/tests/test_console_wizard.py.

SCOPE FENCES (whole order):
- Cemu lane ONLY. Do not touch duckstation/redream/rpcs3/yuzu (WIZ-4),
  the other certified lanes' writers, Chuck services, or anything under
  gateway/ or frontend/.
- REUSE the existing cemu services for the batch path — adapter, not a
  second writer. The single-lane invariants are LAW and must hold in batch
  context: backup before any write, readback validation after, and the
  Cemu-process/preflight safety the apply service enforces. If an invariant
  cannot be honored in batch context, STOP and report the conflict rather
  than weakening it.
- NEVER run Cemu, write into LaunchBox\Emulators\cemu_1.26.2, or modify any
  live drive file. All write-path tests run against tmp drive-root
  fixtures. The ONLY live-drive interaction permitted is READ-ONLY
  discovery/proof (R3), and only if the proof runner is verifiably
  read-only — STOP if it would write anything.
- Existing tests are IMMUTABLE except: tests that pin the certified set's
  membership or the cemu preview_only status may be updated to the new
  truth (enumerate each in the report). Flag ANY other test edit explicitly
  and STOP if it isn't in this class.

R0 — baseline repair + proof reconnaissance
0. AUTHORIZED BASELINE REPAIR (advisor sign-off in this order text; added
   2026-06-11 ~4:35 PM after a correct R0 STOP): CHUCK-2's D7 rewrite of the
   demul/flycast/flycast_dreamcast policy NOTES in console_wizard_domains.py
   broke wizard-side WORDING pins. test_console_wizard.py asserts
   "Chuck owns" in the reason at ~:2028 (failing) and ~:2148 (same stale
   anchor class — check it). Update ONLY assertions that pin the rewritten
   rows: keep every behavioral assertion exactly as-is (not actionable,
   read/preview/write flags) and re-anchor the wording check to the new
   stable text (e.g. "CHUCK-2/D7" or the routes-to-Gunner phrasing).
   Assertions against rows CHUCK-2 did not rewrite stay untouched. Commit
   this repair as its own commit BEFORE the baseline run:
   "CHUCK-2 follow-up: wizard wording pins updated to the D7 ownership text"
1. Run the full cemu + console wizard suite list once; paste the summary
   (green expected after the step-0 repair; STOP on any OTHER red — do not
   start R1 on a broken baseline).
2. Read cemu_environmental_proof.py and report VERBATIM what it checks and
   whether it has a runnable read-only entry point. If yes, run it against
   the live drive root READ-ONLY and paste the verdict (this is
   certification evidence). If it would write, STOP that step and say so.
3. Report what _config_writer_for_emulator currently returns for cemu's
   config_format and exactly where the batch path would reject cemu today.
Commit: only if files changed (none expected): n/a — otherwise report-only.

R1 — batch adapter beside the gate (no membership change yet)
1. Build the cemu batch adapter in console_wizard_manager.py (or a small
   dedicated module it imports): batch preview for cemu produces a real
   per-lane entry (operation, has_changes, current_hash, managed_files)
   by driving the EXISTING cemu preview/apply-plan services; batch apply
   drives the EXISTING backup -> apply -> readback chain. Follow the pcsx2
   special-case precedent in shape (~:2603) — cemu is XML-profile-based,
   so its readback validation comes from the existing parser, not a new
   one.
2. The certified set is UNCHANGED in R1 — cemu still parks. The adapter is
   exercised by NEW tests only (tmp drive-root fixtures with a synthetic
   cemu_1.26.2 tree: controllerProfiles present, absent, and malformed
   cases; backup-created assertion; readback-failure rolls back and
   reports loudly).
Verify (paste verbatim):
  python -m pytest backend/tests/test_console_wizard.py backend/tests/test_cemu_controller_config_apply.py backend/tests/test_cemu_controller_config_apply_plan.py backend/tests/test_cemu_controller_config_preview.py backend/tests/test_cemu_controller_config_backup.py backend/tests/test_cemu_controller_config_restore.py -q
  plus the new adapter tests file
Commit: "WIZ-2 R1: cemu batch adapter drives the existing guarded services; gate unchanged"

R2 — membership + integration truth
1. Add "cemu" to AUTO_CONFIGURE_BATCH_CERTIFIED with a WHY comment citing
   WIZ-2 and the R0 proof evidence.
2. Integration tests through the configure-all preview/apply routes: cemu
   now reports ready/changed/unchanged honestly (not preview_only) on a
   fixture tree; apply performs backup + write + readback; a readback
   failure surfaces as a loud failed lane, never silent success.
3. Update any tests pinning the old four-member set / cemu preview_only
   status per the fence's authorized class — enumerate them.
4. The honest parked-reason text (~:2589) must remain intact for the four
   still-parked lanes (duckstation, redream, rpcs3, yuzu) — assert one of
   them still reports preview_only in a test so WIZ-4's truth stays pinned.
Verify (paste verbatim):
  python -m pytest backend/tests/test_console_wizard.py backend/tests/test_cemu_controller_config_apply.py backend/tests/test_cemu_controller_config_apply_plan.py backend/tests/test_cemu_controller_config_preview.py backend/tests/test_cemu_controller_config_backup.py backend/tests/test_cemu_controller_config_restore.py backend/tests/test_cemu_environmental_proof.py -q
Commit: "WIZ-2 R2: cemu certified into the one-click batch; readback-validated, four lanes stay honestly parked"

R3 — domain truth + proof record
1. Update the cemu entry in console_wizard_domains.py support evidence to
   cite the R0 proof + this certification (doc fields only, no behavior).
2. If R0's read-only proof ran, record its verdict in the report verbatim
   for the rolling log; if it could not run read-only, say exactly why so
   the advisor can schedule the live proof with Greg.
Verify (paste verbatim): python -m pytest backend/tests/test_console_wizard.py -q
Commit: "WIZ-2 R3: cemu domain evidence cites the certification proof"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## WIZ-4 — Certify duckstation, redream, rpcs3, yuzu (advisor diagnosis 2026-06-11)

```
WORK ORDER WIZ-4 (advisor diagnosis 2026-06-11) — certify the four remaining
wizard lanes into AUTO_CONFIGURE_BATCH_CERTIFIED: duckstation, redream,
rpcs3, yuzu. Rungs R0–R4: R0 is reconnaissance; then ONE EMULATOR PER RUNG.
One commit per rung. Stopping on a rung is SUCCESS — each certified lane
ships value alone. PLAN MODE: plan first, execute after approval.

AUDIENCE NOTE (every line): a human being will read this code and must
understand what was done and why without asking you. Plain names, small
functions, WHY comments citing WIZ-4 and the rung. Fail loud. Don't lie.
Leave the why.

WHY: the Console Wizard banner parks [PREVIEW] duckstation/redream/rpcs3/
yuzu via AUTO_CONFIGURE_BATCH_CERTIFIED (console_wizard_manager.py ~:125,
preview_only branch ~:2577 — now five members after WIZ-2). Advisor
verified all four are INSTALLED (Duckstation at Emulators\Duckstation;
redream.x86_64-windows-v1.5.0, rpcs3, yuzu under LaunchBox\Emulators\).
_config_writer_for_emulator (~:3323) already serves them generic format
writers from controller_cascade.CONFIG_WRITERS (cfg/ini/yaml) — what is
UNPROVEN per emulator is (a) that the written keys are the NATIVE grammar
the emulator actually reads (the CHUCK-1 demul/flycast lesson: well-formed
writes an emulator ignores are not a feature), and (b) readback validation.
ALSO: the domain registry OVERCLAIMS today — the four entries
(console_wizard_domains.py rpcs3 ~:374, redream ~:397, duckstation ~:445,
yuzu ~:491) already say "Certified Wizard lane … covered by the batch
contract" while the gate parks them. WIZ-4 makes those words true, one
emulator at a time, with evidence — never the reverse.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/services/console_wizard_manager.py: AUTO_CONFIGURE_BATCH_CERTIFIED
  (~:125), preview_only branch (~:2577), _config_writer_for_emulator
  (~:3323), _config_mapping_matches (~:3341), the cemu adapter precedent
  (_build_auto_configure_cemu_entry ~:2678, _apply_auto_configure_cemu_entry
  ~:2761) and the pcsx2 special-case branch — the two house patterns for
  lane-specific handling.
- backend/services/controller_cascade.py: CONFIG_WRITERS (the generic
  cfg/ini/yaml writers — what they preserve, how they patch).
- backend/services/console_wizard_domains.py: the four domain entries with
  config_path_hints and config_format (duckstation ini settings.ini;
  redream cfg redream.cfg; rpcs3 yaml config/config.yml; yuzu ini
  user/config/qt-config.ini).
- configs/console_wizard/current/ — the canonical content tree the batch
  renders from: report what exists per emulator.
- backend/tests/test_console_wizard.py (incl. the WIZ-2 still-parked pin and
  certified-set membership pins) and
  backend/tests/test_console_wizard_cemu_batch_adapter.py (regression fence).

SCOPE FENCES (whole order):
- These four lanes ONLY. Do not touch the five certified lanes' writers,
  Chuck services, gateway/, or frontend/.
- REUSE the cascade writers and the existing backup/snapshot/restore
  machinery — extend key-correctness and validation; never fork a second
  writer for a format that has one. Lane-specific adapters only where the
  generic path cannot express the emulator's truth (cemu precedent).
- NEVER launch an emulator or write under Emulators\ or LaunchBox\Emulators\.
  Write-path tests run on tmp drive-root fixtures only. Live-drive reads
  are READ-ONLY (R0 fixtures + per-rung verification reads).
- Existing tests IMMUTABLE except: certified-set membership pins and the
  still-parked pin may update to each rung's new truth — enumerate every
  such update per rung; after R4 (zero parked lanes remain) the parked pin
  becomes an exact-membership assertion of the full nine. Flag ANY other
  test edit explicitly and STOP if it isn't in this class.
- CROSS-SUITE COVERAGE RULE (standing, added after the CHUCK-2→WIZ-2 break):
  before each rung's commit, grep the test tree for suites asserting
  against every file you touched and run them in that rung's verify step.

CONTINUATION RULING (advisor, 2026-06-11 ~6:20 PM — after R0/R1 closed and a
correct R2 STOP): R0 d9270ed and R1 4debb05 are advisor-approved (84/84
re-run independently; R0's grammar verdicts proved ALL FOUR generic writers
would have written grammar their emulators ignore — diagnose-first paid out;
R1's duckstation adapter detects and handles the stale flat p1.* keys an
earlier generic write left in the live settings.ini).
- R2 (redream) is PARKED, not failed: the live redream.cfg has BLANK
  profile0=/input0= slots — no native serialization evidence exists to copy,
  and guessing is forbidden. UNPARK CONDITION: Greg launches Redream once,
  binds/changes any controller binding in its menu, exits cleanly — Redream
  then serializes real profile0=/input0= values into redream.cfg. A small
  R2 re-run re-captures the fixture read-only and proceeds per the original
  R2 contract. Greg's hands only; executors never launch emulators.
- R3 and R4 are INDEPENDENT lanes and proceed NOW, with amendments:
  R3 (rpcs3) AMENDED per R0 evidence: the true input target is the ACTIVE
  PROFILE file — config/input_configs/global/Default.yml as pointed to by
  config/input_configs/active_profiles.yml (native shape "Player 1 Input ->
  Handler/Device/Config") — NOT config.yml alone. Update the rpcs3 domain
  config_path_hints to the true target chain. Additionally AUTHORIZED: the
  stale Wizard-shaped rpcs3_preview/pad0 block inside config.yml is
  wizard-created junk from an earlier generic write — the adapter detects
  it and removes it at next legitimate apply (duckstation stale-key
  precedent, tested the same way).
  R4 (yuzu) AMENDED: with redream parked, R4's membership pin asserts
  EIGHT certified members + redream still honestly parked (preview_only).
  Commit message becomes: "WIZ-4 R4: yuzu certified — native qt-config.ini
  grammar, readback-validated; certified set at eight, redream parked
  pending live serialization evidence." The exact-membership-of-nine pin
  lands with the eventual R2.

R0 — reconnaissance + fixtures (read-only at drive level)
1. Per emulator, report VERBATIM: the resolved install root and config file
   on the live drive (read-only); the input/controller-relevant sections of
   the REAL config; what _config_writer_for_emulator returns today; what
   canonical content exists under configs/console_wizard/current for it;
   and whether the generic writer's output grammar MATCHES the native
   grammar the real config shows (cite both). If an install or config is
   absent, that lane's later rung is SKIPPED — report and continue.
2. Commit sanitized input-section fixtures under
   backend/tests/fixtures/wizard_native_configs/ + SOURCES.md (origin,
   date, WIZ-4 R0) — the CHUCK-1 R0 precedent.
Verify (paste verbatim): git status --short; fixtures directory listing;
  python -m pytest backend/tests/test_console_wizard.py -q
Commit: "WIZ-4 R0: real duckstation/redream/rpcs3/yuzu config grammar captured as fixtures"

R1 — DuckStation (ini, Emulators\Duckstation\settings.ini)
R2 — Redream (cfg, LaunchBox\Emulators\redream*/redream.cfg)
R3 — RPCS3 (yaml, LaunchBox\Emulators\rpcs3\config\config.yml — structure-
     preserving patching; a YAML rewrite that reorders or restyles the
     whole file fails the spirit of managed patching)
R4 — Yuzu (ini, LaunchBox\Emulators\yuzu\user\config\qt-config.ini —
     respect yuzu's qt profile syntax)
Each rung, same contract:
1. Prove or fix NATIVE KEY CORRECTNESS: the batch path must write the
   sections/keys the R0 fixture shows the emulator actually reads, via the
   cascade writer where its output already matches, or a lane adapter
   (cemu/pcsx2 precedent) where it does not. Non-input content is
   preserved byte-for-byte outside the managed patch.
2. Wire readback validation for the lane (parse back what was written;
   mismatch = loud failed lane + restore path intact — never silent
   success).
3. Add the emulator to AUTO_CONFIGURE_BATCH_CERTIFIED with a WHY citing
   the R0 fixture.
4. True-up the domain entry's support_evidence to cite the fixture and
   this rung (replace the aspirational "covered by the batch contract"
   wording with the evidence-backed version).
5. Tests on tmp fixtures: present/absent/malformed config; backup created
   before write; readback failure rolls back loudly; configure-all
   preview/apply integration shows the lane honestly
   (ready/changed/unchanged); remaining parked lanes still pinned parked
   (until R4 converts the pin to exact membership).
Verify (paste verbatim, each rung):
  python -m pytest backend/tests/test_console_wizard.py backend/tests/test_console_wizard_cemu_batch_adapter.py <this rung's new/updated test files> -q
  plus any suites the cross-suite grep surfaces for touched files
Commits:
  "WIZ-4 R1: duckstation certified — native settings.ini grammar, readback-validated"
  "WIZ-4 R2: redream certified — native redream.cfg grammar, readback-validated"
  "WIZ-4 R3: rpcs3 certified — structure-preserving config.yml patching, readback-validated"
  "WIZ-4 R4: yuzu certified — native qt-config.ini grammar, readback-validated; certified set complete at nine"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## WIZ-7 — The Wiz finishers (advisor diagnosis 2026-06-11 evening)

```
WORK ORDER WIZ-7 (advisor diagnosis 2026-06-11) — the Wiz finishers:
sync-signature truth, identity-message tone, the WIZ-6 bios breadcrumb,
and a self-gating redream completion. Rungs R1–R4. One commit per rung.
Stopping on a rung is SUCCESS. PLAN MODE: plan first, execute after approval.

AUDIENCE NOTE (every line): a human being will read this code and must
understand what was done and why without asking you. Plain names, WHY
comments citing WIZ-7 and the rung. Fail loud. Don't lie. Leave the why.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/services/console_wizard_manager.py: _controls_signature (~:5965),
  sync_from_chuck (~:1035-1110 incl. the staleness banner text ~:1101),
  the generate-configs path that renders wizard outputs from controls.json
  (locate it — the banner says it does not refresh the signature), and the
  identity-differs string (~:2287).
- backend/services/gamepad_preferences.py: the machine-fallback message
  (~:327) and its surrounding identity-resolution logic.
- frontend/src/panels/console-wizard/AutoConfigureSection.jsx (~:261) and
  GamepadSetupOverlay.jsx (~:849): the 'Using machine fallback' strings.
- backend/services/doc_readiness_service.py (~:31): the bios breadcrumb.
  Plus the WIZ-3 commit (1e8894f) — the house pattern for breadcrumb
  truth-fixes (owner-routed, honest next-action).
- backend/tests/test_console_wizard.py sync-from-chuck tests (~:2423+).
- WIZ-4's R2 contract + CONTINUATION RULING in §WIZ-4 (for R4 here), and
  backend/tests/fixtures/wizard_native_configs/SOURCES.md.

SCOPE FENCES:
- No changes to certified writers/adapters, Chuck services, or Dewey.
- Frontend changes limited to the two named string sites (plus any sibling
  string the same component renders for the same state — enumerate).
- R4 is READ-gated: it runs ONLY if the live redream.cfg ALREADY contains
  non-empty profile0=/input0= values (Greg's hands produced them). Never
  launch redream; never write under LaunchBox\Emulators\.
- Existing tests IMMUTABLE except: tests pinning the exact message strings
  or signature-staleness behavior this order changes (enumerate each);
  R4's certified-set/parked pins per WIZ-4's authorized class. Flag any
  other test edit and STOP.
- Cross-suite coverage rule applies every rung.

R1 — sync-signature truth
1. Find the generate-configs render path the banner indicts. Fix the
   SEMANTICS honestly: the signature means "wizard outputs reflect
   controls.json as of hash X" — any path that re-renders ALL wizard
   outputs from the current controls.json stamps the signature; partial
   renders do not (WHY comment explaining the boundary). The staleness
   banner then only appears when Chuck's controls.json has actually moved
   past the last full render/sync.
2. Tests: full render stamps; partial render does not; a controls.json
   change after stamping shows stale again; sync_from_chuck behavior
   unchanged (existing tests stay green).
Verify (paste verbatim):
  python -m pytest backend/tests/test_console_wizard.py -q
  plus cross-suite grep results
Commit: "WIZ-7 R1: signature stamps on full renders; stale banner only when Chuck truly moved"

R2 — identity-message tone (honest, not alarming)
1. Reword the four sites so expected states read as healthy: machine
   fallback for a profile with no saved mapping = "expected" language
   naming the profile (e.g. GUEST) and the one action that changes it
   (save a mapping); the XInput generic-identity line states it is normal
   transport behavior. Keep every fact; change the register. Do NOT
   invent new states or hide the information.
2. Tests: backend message tests updated per the authorized class;
   cd frontend && npx vite build 2>&1 | findstr /i "error" (no matches);
   restore dist churn before commit.
Commit: "WIZ-7 R2: fallback/identity messages read as expected states, facts intact"

R3 — the WIZ-6 bios breadcrumb (executes the stub)
1. Apply the WIZ-3 pattern to doc_readiness_service.py's bios next-action
   (~:31): the breadcrumb must name the true owner/action for BIOS
   verification (re-read WIZ-3's diff first; LaunchBox\Emulators\bios is
   the drive reality). Honest, owner-routed, no dead-end advice.
2. Tests: readiness service suite green; breadcrumb content pinned anew.
Verify: python -m pytest backend/tests/test_doc_readiness*.py backend/tests/test_console_wizard.py -q (adjust to the real test filename found by grep)
Commit: "WIZ-7 R3: bios breadcrumb routes to the true owner (WIZ-6 closed)"

R4 — redream completion, SELF-GATING (WIZ-4 R2 by its original contract)
1. GATE: read LaunchBox\Emulators\redream.x86_64-windows-v1.5.0\redream.cfg
   (read-only). If profile0=/input0= are STILL blank → skip with a report
   line ("gate closed; Greg's binding step pending") and end the batch
   successfully.
2. If non-empty: capture the serialized grammar as the R0-style fixture
   (update wizard_native_configs/ + SOURCES.md), then execute WIZ-4 R2
   exactly per its contract: native cfg grammar, readback validation,
   certify redream, convert the membership pin to the exact NINE, true up
   the domain evidence.
Verify (paste verbatim):
  python -m pytest backend/tests/test_console_wizard.py backend/tests/test_console_wizard_cemu_batch_adapter.py backend/tests/test_console_wizard_duckstation_batch_adapter.py backend/tests/test_console_wizard_rpcs3_batch_adapter.py backend/tests/test_console_wizard_yuzu_batch_adapter.py backend/tests/test_console_wizard_redream_batch_adapter.py -q
Commit: "WIZ-4 R2 via WIZ-7: redream certified — native cfg grammar from live evidence; certified set complete at nine"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## DOCS-2 — Advisor docs housekeeping commit #2 (RUN DIRECT — no plan mode)

```
WORK ORDER DOCS-2 — advisor docs + index-summary housekeeping. Docs/data only;
no product code. RUN DIRECT — no plan mode (verbatim steps, nothing to plan).

WHY (2026-06-11 night): day-3 closed with four dirty files — the rolling log,
this plan doc (which now also carries tonight's DEWEY-7 and DEWEY-10 order
texts), the persona-constitution draft, and
backend/data/dewey_image_index_summary.md (legitimate DEWEY-2 SWR-rebuild
churn, v2 built 2026-06-11T18:35Z — commit it as data). Committing these
separately keeps advisor history clean of product code, per the DOCS-1
precedent (0829ffb).

1. Run: git status --short
   STOP unless EXACTLY these four modified files appear and nothing else:
   ROLLING_LOG.md
   docs/golden-drive-execution-plan-2026-06-09.md
   docs/persona-constitution-2026-06-10-DRAFT.md
   backend/data/dewey_image_index_summary.md
2. Stage exactly those four paths by name. No `git add -A`.
3. One commit, message exact:
   DOCS-2: day-3 advisor docs + dewey index-summary churn
4. Verify (paste verbatim):
   git status --short
   git show --stat HEAD

Report begins "Executor: Codex" with both outputs. Expect 4 files in the stat
and a clean worktree after.
```

## DEWEY-7 — Video snaps end-to-end through the chat door (advisor diagnosis 2026-06-11 night)

```
WORK ORDER DEWEY-7 (advisor diagnosis 2026-06-11 night) — video snaps become
first-class media answers through Dewey's CHAT door. Rungs R1-R4. One commit
per rung. Stopping on a rung is SUCCESS. PLAN MODE: plan first, execute after
approval.

AUDIENCE NOTE (every line of this order): a human being will read this code
six months from now and must understand what was done and why without asking
you. Plain names, WHY comments citing DEWEY-7 and the rung. Best practices,
no shortcuts. Fail loud. Don't lie. Leave the why.

WHY: Dewey is the historian who shows a younger generation what these games
LOOKED like in motion (Greg: "what does Pac-Man look like with gameplay?").
Advisor evidence tonight: the drive holds 10,821 video snaps under
LaunchBox\Videos (100% .mp4, 114 GB, foldered by platform; Arcade MAME
2,576). Three of four layers ALREADY speak video: the gateway static-mounts
/api/launchbox/video (server.js:223-224; express.static answers Range, so
seeking works), the gateway resolver builds a video manifest and returns
videos/primaryVideo (READ ONLY here), and the panel already renders <video>
cards (DeweyPanel.jsx ~:329 and ~:2121) fed by deweyMediaUtils normalization.
The CHAT door is the gap, by DEWEY-6's own design: the deliberate fence
"video resolution is not enabled in this release"
(_media_resolution_supported, dewey_chat.py ~:1025-1026, guidance branch
~:1035-1040). This order replaces the fence with the real thing. Greg's live
test tonight hit the fence verbatim ("I can't show video here") — proof the
target is exact.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- tools/build_dewey_image_index.py — entry shape (title_key /
  image_type_key / relative paths), manifest + dialect versioning
  (dewey-launchbox-media-v1), exclusion rules (DEWEY-2).
- backend/services/dewey_image_index_maintenance.py — the SWR staleness
  check: WHICH mtimes it watches today (it must learn the Videos root in R1).
- backend/routers/dewey_chat.py — _media_resolution_supported (~:1025),
  _build_grounded_media_context (~:1029), _build_media_reply (~:976),
  _resolve_local_images (~:773), _resolve_media_request_images (~:874),
  _resolve_turn_gallery_images (~:938), the media search-term map entry
  '"video": "screenshot gameplay"' (~:142), the SSE done payload
  (~:1979-1989), the non-streaming response construction (~:2312), and the
  route's declared response model.
- backend/services/dewey_intent_classifier.py (READ ONLY): the media-type
  map "video" (~:62) and _detect_media_type_from_message (~:374-375)
  already emit video — zero classifier changes in this order.
- gateway/services/launchboxIndex.js buildVideoUrl (~:1094-1096): the URL
  grammar /api/launchbox/video/<encoded segments> that backend URLs must
  match byte-for-byte (cross-language pin; SAM-3 filename-pin precedent).
- frontend/src/panels/dewey/deweyMediaUtils.js — normalizeResolvedAsset and
  buildGalleryItemsFromImageUrls (objects with videoUrl ALREADY normalize to
  video cards); DeweyPanel.jsx SSE gallery handling (~:1043-1050).
- Tests: tests/backend/test_dewey_image_index_builder.py,
  backend/tests/test_dewey_media_intent.py,
  tests/frontend/deweyMediaUtils.test.js, and the historian prompt pin suite
  (locate by grep; DEWEY-6 repointed it).

SCOPE FENCES:
- gateway/ is READ ONLY for this order (the resolver and the static mount
  already work; DEWEY-10 owns its fixes).
- backend/services/dewey_intent_classifier.py READ ONLY.
- configs/title_aliases.json UNTOUCHED (DEWEY-10's territory).
- Web fallback stays image-only. NO video transcoding, NO thumbnail
  generation, NO new player UX — the existing card/viewer video behavior is
  the spec.
- Existing tests IMMUTABLE except content-pin tests for prompt/reply strings
  this order changes — enumerate each one in the report (DEWEY-6 lesson).
  Any other test edit: flag and STOP.
- Cross-suite coverage rule every rung: run the suites of every file you
  touch, cross-panel.

R1 — the media index grows a video tree
1. Extend the builder to walk <AA_DRIVE_ROOT>\LaunchBox\Videos\<platform>\
   *.mp4 (extension whitelist .mp4; same title normalization as images;
   platform recorded; relative path stored; Cache/temp exclusions mirrored).
   Entries join the same index keyed (title_key, "video") so existing
   (title, media_type) lookups work unchanged. Bump the manifest version and
   dialect note (WHY comment citing DEWEY-7 R1).
2. The SWR maintenance staleness check learns the Videos root (WHY: the
   video tree must rebuild when snaps are added — same contract images have).
3. Tests (fixture tree, fake platforms/titles): video entries keyed
   correctly; image entries for the fixture IDENTICAL to a pre-change build
   (no-regression pin); staleness triggers on a Videos mtime change.
Verify (paste verbatim):
  python -m pytest tests/backend/test_dewey_image_index_builder.py backend/tests/test_dewey_media_intent.py -q
Commit: "DEWEY-7 R1: media index grows a video tree; image entries unchanged"

R2 — the chat door resolves video honestly
1. Retire the fence: _media_resolution_supported and the ~:1035-1040
   unavailable-guidance branch (WHY comment: the release gap DEWEY-6
   described is now closed by DEWEY-7). Video media requests resolve through
   the index at (title_key, "video"), producing
   /api/launchbox/video/<platform>/<filename> URLs that match gateway
   buildVideoUrl byte-for-byte — add a cross-language URL-grammar pin test
   quoting launchboxIndex.js.
2. _build_grounded_media_context speaks video states: ok ("a gameplay snap
   will play in the gallery"), miss (honest, NAMES the game), unavailable
   (index missing). _build_media_reply gains video wording. The ~:142
   search-term map: video asks resolve the snap FIRST, then fall back to
   gameplay/cabinet stills as labeled local alternates (DEWEY-5
   localAlternateUsed pattern) when no snap exists.
3. Tests: ok/miss/unavailable for video requests; alternates labeled; the
   reply NEVER claims a video that is not attached.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_media_intent.py -q
Commit: "DEWEY-7 R2: chat door resolves video snaps with ok/miss/unavailable honesty"

R3 — the payload carries video first-class
1. Add gallery_media (list of objects: kind, url, videoUrl, poster, type,
   platform, source='local') BESIDE gallery_images in BOTH the SSE done
   payload and the non-streaming response (response_model exclude_none —
   SAM-6 precedent; old clients see no shape change). gallery_images stays
   exactly as-is for images.
2. Poster: the first local gameplay/cabinet still for the title when the
   image index has one; otherwise omit (existing utils fall back cleanly).
3. Frontend: the SSE/done handler passes gallery_media entries through the
   EXISTING buildGalleryItemsFromImageUrls -> normalizeResolvedAsset path
   (objects already supported), merged with gallery_images strings. Card and
   viewer behavior comes from the existing video rendering — no new UX.
4. Tests: backend payload-shape pins (SSE + JSON); frontend
   deweyMediaUtils.test.js object passthrough + poster fallback.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_media_intent.py -q
  npm test -- tests/frontend/deweyMediaUtils.test.js --runInBand
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-7 R3: chat payload carries video first-class; panel plays it through the existing card"

R4 — the prompt tells the truth about motion; Greg's asks become law
1. Prompt layer: replace the video-honesty instruction with
   reference-what-you-show extended to motion (when status is ok, speak as
   the historian presenting the snap; never promise media that is not
   attached). Remove the dead "not enabled in this release" wording
   everywhere it appears.
2. Transcript pins (verbatim phrasings): "what does Pac-Man look like with
   gameplay?" -> ok + a video entry in gallery_media; "Can you show me
   gameplay of Pac-Man?" -> same; a fixture snapless title -> honest miss
   naming the game; index unavailable -> honest unavailable.
3. Prompt-content pins updated per the authorized class only — enumerate.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_media_intent.py -q
  python -m pytest backend/tests -k "dewey" -q
  plus cross-suite grep results
Commit: "DEWEY-7 R4: prompt speaks video truthfully; gameplay asks pinned from Greg's transcripts"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## DEWEY-10 — Subject continuity, the junk-title firewall, provenance coherence (advisor diagnosis 2026-06-11 night, from Greg's live transcript)

```
WORK ORDER DEWEY-10 (advisor diagnosis 2026-06-11 night) — pronoun and
garbled media asks resolve from the conversation's ACTIVE SUBJECT; fabricated
titles die at a firewall; the web fallback honors its matched-game contract;
every media card tells ONE provenance story. Rungs R1-R4. One commit per
rung. Stopping on a rung is SUCCESS. PLAN MODE. Runs AFTER DEWEY-7 in this
batch.

AUDIENCE NOTE (every line of this order): a human being will read this code
six months from now and must understand what was done and why without asking
you. Plain names, WHY comments citing DEWEY-10 and the rung. Best practices,
no shortcuts. Fail loud. Don't lie. Leave the why.

WHY — the live failure (Greg's panel, 2026-06-11 ~8:31 PM; screenshot held by
the advisor): Turn 1, "Well, I'm just wondering, what does a packmate cabinet
look like?" — the LLM reply resolved the STT garble ("Ah, Pac-Man!") but the
media pipeline attached NOTHING: the deterministic extractor knows no
"packmate", and active_subject arrived empty. Turn 2, "Can you show me
gameplay of that?" — the backend chat door correctly declined (no resolvable
title), but the frontend fast path called the gateway resolver with the raw
message, and the gateway's NO-MATCH branch ran the WEB fallback on the
unmatched pronoun query, shipping a Wikimedia screenshot of a Wikipedia
article about Eckersdorf, Bavaria as found:true/'web' — the card title
composed "that screenshot", its provenance text contradicted itself (WEB
badge + "local artwork index" captions), and the chip system dutifully
offered "LoRa: Find 'that screenshot' in Library". The plumbing for the fix
ALREADY EXISTS: _extract_media_game_title falls back to active_subject
(~:405-407) — it has simply never been fed in normal conversation.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/routers/dewey_chat.py: the chat request model — establish whether
  it already carries active_subject (the helpers _normalize_active_subject
  ~:651 and _build_active_subject_context ~:669 expect one; the handoff
  model in routers/dewey.py :136 carries the field); history handling;
  _media_request_from_verdict (~:1016).
- backend/services/dewey_intent_classifier.py: _extract_media_game_title
  (~:392-409; note the existing active_subject fallback ~:405-407),
  _classify_media (~:454).
- frontend/src/panels/dewey/DeweyPanel.jsx: chat request construction; the
  fast-path gate (~:926-932, isDeweyMediaIntent / shouldUseGallery); where
  resolve results and chat galleries land (the panel's candidates for
  remembering the active subject).
- gateway/routes/deweyResolve.js: the no-subject-match branch (~:266-312)
  where webFallbackAttempted is set WITHOUT a matched game, versus the
  matched-game web gate DEWEY-5 installed (~:331+).
- frontend/src/panels/dewey/deweyMediaUtils.js:
  buildGalleryItemsFromResolveResult title composition
  ("${title} ${mediaLabel}"), the description/eraDescription source
  branches, isWebMediaSource.
- configs/title_aliases.json and BOTH its consumers (gateway
  titleAliasResolver.js; backend alias consumption via sam_title_resolution /
  apply_title_alias) — LORA-8 designed this file as Greg's human-editable
  STT-garble ledger.
- Tests: gateway/tests/dewey_resolve_route.spec.js,
  gateway/tests/dewey_media_resolver.spec.js,
  backend/tests/test_dewey_media_intent.py,
  tests/frontend/deweyMediaUtils.test.js, and the LoRa fence
  gateway/tests/launchbox_ai.compat.spec.js (must stay green, untouched).

SCOPE FENCES:
- NOTHING under gateway/gems/aa-lora/ or gateway/routes/launchboxAI.js.
- NO resolver consolidation (RESOLVER-1 is post-wave; this order only gates
  and threads what exists).
- Build on DEWEY-7's landed machinery; do not duplicate it.
- configs/title_aliases.json: EXACTLY ONE additive entry (R4's "packmate"
  family); nothing else in the file moves.
- Existing tests IMMUTABLE except reply/label content-pins this order
  changes — enumerate each; any other test edit: flag and STOP.
- Cross-suite coverage rule every rung.

R1 — the panel remembers and sends the subject
1. DeweyPanel tracks the conversation's active subject DETERMINISTICALLY:
   set from the most recent successful media resolve (resolveResult.game
   title/platform) or chat gallery attach for a resolved title; cleared on
   panel reset/new session. No LLM inference, ever (WHY comment).
2. Send it with every chat request in the field the backend helpers already
   expect. Re-read the request model first: if the field exists, wire it; if
   it does not, add it optional with exclude_none and note that in the
   report.
3. Backend fallback: when a request carries no subject, derive one from
   recent history turns via the EXISTING deterministic extractors (most
   recent resolvable title), feeding the same active_subject parameter the
   classifier already accepts.
4. Tests: subject threads end-to-end; "Can you show me gameplay of that?"
   WITH an active Pac-Man subject yields media_request game_title "Pac-Man"
   (the ~:405 fallback finally fires in a live flow); no subject + no title
   still yields None.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_media_intent.py -q
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-10 R1: the panel feeds Dewey's active subject; pronoun asks resolve deterministically"

R2 — the junk-title firewall + the web-fallback contract (the Eckersdorf killer)
1. Gateway resolve: when the extracted query reduces to pronouns/articles/
   media words only ("that", "it", "this", "the game", and kin — enumerate
   the list in ONE named constant with a WHY), return the honest no-match
   shape immediately: NO web fallback, NO synthesized game object,
   found:false with the existing honest-fallback reply fields. WHY comment:
   a pronoun is not a title; a fabricated title poisons every downstream
   consumer (cards, chips, handoffs).
2. Enforce DEWEY-5's contract at the no-match branch (~:266-312): the web
   fallback REQUIRES a locally matched game that lacks local media. An
   unmatched query never reaches the web. The matched-game branch (~:331+)
   keeps its existing behavior, pinned.
3. Tests (gateway specs): the Eckersdorf transcript pinned — "Can you show
   me gameplay of that?" with no subject -> no web call (mock asserts), no
   junk game object, honest reply fields; matched-game-without-local-media
   web behavior unchanged.
Verify (paste verbatim):
  npm test -- gateway/tests/dewey_resolve_route.spec.js gateway/tests/dewey_media_resolver.spec.js --runInBand
  npm test -- gateway/tests/launchbox_ai.compat.spec.js --runInBand
Commit: "DEWEY-10 R2: pronouns are not titles; the web fallback honors the matched-game contract"

R3 — one provenance story per card
1. deweyMediaUtils (and any DeweyPanel description builder): badge,
   description, and viewer caption derive from ONE source-of-truth check per
   asset (isWebMediaSource), so a web asset can never carry "local
   Dewey/LaunchBox artwork index" or "local cabinet artwork" wording, and a
   local asset never carries web wording.
2. Title-composition guard: gallery card titles compose from RESOLVED game
   titles only; a no-title result renders the honest fallback card title,
   never "<pronoun> <mediaLabel>".
3. Tests (frontend): the contradiction case pinned (web asset -> web wording
   in badge AND caption); the composition guard.
Verify (paste verbatim):
  npm test -- tests/frontend/deweyMediaUtils.test.js --runInBand
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-10 R3: every media card tells one provenance story"

R4 — the teachable garble + the honest ask-back
1. configs/title_aliases.json: add the "packmate" -> Pac-Man entry (this is
   the file's designed purpose — Greg's STT-garble ledger). One entry,
   additive. Cross-language pin: backend AND gateway alias consumers resolve
   it identically.
2. Chat door: a media ask with NO resolvable title and NO active subject
   produces an in-reply clarifying question in Dewey's voice ("Which game
   should I pull from the archive?") — no card, no chips from junk; the
   grounded context names the reason so the model cannot improvise media.
3. Transcript pins (verbatim, Greg 2026-06-11 ~8:31 PM): "Well, I'm just
   wondering, what does a packmate cabinet look like?" -> resolves Pac-Man,
   cabinet art attaches (ok); "Can you show me gameplay of that?" as the
   follow-up turn -> resolves from the subject (and with DEWEY-7 landed, the
   snap plays).
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_media_intent.py -q
  npm test -- gateway/tests/dewey_resolve_route.spec.js gateway/tests/dewey_media_resolver.spec.js gateway/tests/launchbox_ai.compat.spec.js --runInBand
Commit: "DEWEY-10 R4: packmate teaches the ledger; titleless asks ask back honestly"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## DEWEY-11 — TTS keeps pace with the text (advisor diagnosis 2026-06-11 night)

```
WORK ORDER DEWEY-11 (advisor diagnosis 2026-06-11 night) — Dewey's voice
starts with the first sentence instead of after the last. Pipelined,
cancellable, honest about failures. Rungs R1-R3. One commit per rung.
Stopping on a rung is SUCCESS. PLAN MODE.

AUDIENCE NOTE (every line): a human being will read this code six months from
now and must understand what was done and why without asking you. Plain
names, WHY comments citing DEWEY-11 and the rung. Best practices, no
shortcuts. Fail loud. Don't lie. Leave the why.

WHY (Greg, live, 2026-06-11 night): "when the words are produced on screen,
the voice is really lagging behind." The pipeline is serial today: the panel
speaks ONLY after the full SSE reply lands (DeweyPanel.jsx ~:1138-1148),
sending the whole trimmed text (6 sentences / 700 chars,
buildDeweySpeechText ~:157-175) to /api/voice/tts, which proxies through a
Supabase Edge Function to ElevenLabs; ttsClient.js then buffers the COMPLETE
MP3 (`await response.blob()` ~:572) before the first word plays. Total
perceived lag = text-stream time + full cloud synthesis + full download.
DEWEY-6's warmer, longer replies amplified it. The fix is pipelining, not a
faster engine: speak the first completed sentence while the rest still
streams; synthesize the next chunk while the current one plays. ElevenLabs
bills per character, so chunked requests cost the same money; only the
per-call overhead changes, and it is paid in parallel with playback.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- frontend/src/services/ttsClient.js: speak() end-to-end (~:428-785) —
  reservation tokens (reserveSpeechRequest ~:378), stopSpeaking ~:267,
  isSpeaking ~:321, the circuit breaker (~:47-136), browser fallback
  (speakWithBrowserVoice ~:804), signalSpeakingMode ~:199 (the cabinet
  speaking-light POST), isRapidDuplicateSpeech ~:255, speakAsDewey ~:918.
- frontend/src/panels/dewey/DeweyPanel.jsx: DEWEY_TTS_MAX_SENTENCES /
  DEWEY_TTS_MAX_CHARS (~:28-29), trimSpeechToLength / buildDeweySpeechText
  (~:157-175), streamDeweyChat call + SSE accumulation and done handling
  (~:454, ~:1100-1150), the speak-at-end site (~:1138-1148), voiceEnabled
  state (~:571), the unmount stopSpeaking effect (~:694-698).
- backend/routers/tts.py (READ ONLY): the proxy contract — text max 5000,
  voice_profile resolution, eleven_turbo_v2 default.
- tests/frontend/ — existing test conventions (jsdom, mocks).

SCOPE FENCES:
- backend/ and gateway/ UNTOUCHED — this is a frontend-only order.
- The one-shot speak() contract and every other panel's speech path
  (speakAsLora/Vicky/Doc/Sam/Blinky) UNCHANGED — the queue is NEW, additive
  API, consumed by Dewey only in this order. Other panels adopt it inside
  their own plans (per-panel independence is the house architecture).
- No new dependencies; no MediaSource engineering — per-sentence chunks are
  small enough that blob-per-chunk playback is the simple, auditable answer.
- The 6-sentence/700-char speech cap is a PRODUCT choice and stands; the
  queue chunks WITHIN it.
- Voice IDs, the Supabase proxy, and quota handling untouched.
- Existing tests IMMUTABLE; new specs only. Flag any edit and STOP.

R1 — a speech queue in ttsClient.js (additive)
1. New export createSpeechStream(options) (voice options = speak()'s):
   accepts text chunks via enqueue(chunkText), plays them strictly in order;
   fetches chunk N+1's audio WHILE chunk N plays (pipeline depth 1 is
   enough); finish() marks no-more-chunks; cancel() stops fetches + playback
   immediately.
2. One reservation token covers the WHOLE stream: stopSpeaking() cancels the
   entire queue (extend the existing token mechanism, do not fork it);
   isSpeaking() true from first chunk playback until queue end.
3. signalSpeakingMode: ON once at first chunk playback start, OFF once at
   queue end/cancel — never per chunk (WHY: the cabinet speaking light must
   not flap between sentences).
4. Failure honesty: per-chunk provider failures hit the existing circuit
   breaker; on failure/bypass mid-queue, REMAINING chunks continue through
   the browser voice (same continuation, no dead air, no restart of already
   spoken chunks); duplicate suppression keys per stream, not per chunk.
5. Tests (new spec file): strict ordering; pipelined prefetch (chunk 2
   fetched during chunk 1 playback — mock timers); cancel mid-queue stops
   everything; provider-fail mid-queue continues in browser voice; light
   signal exactly ON-once/OFF-once; one-shot speak() behavior pinned
   unchanged.
Verify (paste verbatim):
  npm test -- tests/frontend/ttsClient.speechStream.test.js --runInBand
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-11 R1: pipelined speech queue beside one-shot speak; cancel, light, and fallback semantics preserved"

R2 — Dewey speaks while he types
1. Sentence chunking on the live SSE accumulation: chunk 1 = the first
   completed sentence (or first ~160 chars at a word boundary, whichever
   comes first); later chunks = complete sentences as they stream, grouped
   2-3 per chunk. Sentence boundary = simple documented heuristic
   ([.!?] + space + capital/quote); perfect detection is NOT required and
   over-engineering it is out of scope (WHY comment says so).
2. The existing speech shaping maps onto the queue: filler trim applies to
   chunk 1 only; the 6-sentence/700-char cap counts ACROSS the queue — stop
   enqueueing at the cap exactly as buildDeweySpeechText trims today.
3. Lifecycle: a new user send, voice toggle off, STT listening start, or
   panel unmount cancels the queue via the existing stopSpeaking paths;
   voiceEnabled gates enqueueing at the source.
4. The legacy speak-at-end call is REMOVED for Dewey (the queue replaces
   it); media-only turns (no reply text) stay silent as today.
5. Tests: chunker unit tests (boundaries, the 160-char first-chunk rule, cap
   enforcement); integration with mocked stream: first TTS request issued
   BEFORE stream completion; cancel-on-new-send pinned.
Verify (paste verbatim):
  npm test -- tests/frontend/ttsClient.speechStream.test.js tests/frontend/deweySpeechChunker.test.js --runInBand
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-11 R2: Dewey speaks from the first sentence; chunked within the existing speech cap"

R3 — observability + the latency pin
1. __AA_TTS_DIAGNOSTICS__ gains queue state: chunks enqueued/fetched/played,
   stream active, first-audio latency ms (time from first enqueue to first
   playback start), correlated with the turn like the existing timing logs.
2. Console timing line per turn (one line, debug level) so a slow night is
   diagnosable from the browser console without code changes.
3. Pin: a mocked three-paragraph reply (Greg's de-stilted Pac-Man shape)
   begins audible playback while later sentences are still arriving.
Verify (paste verbatim):
  npm test -- tests/frontend/ttsClient.speechStream.test.js tests/frontend/deweySpeechChunker.test.js --runInBand
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-11 R3: speech queue diagnostics; first-audio latency pinned ahead of stream completion"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## BUILD-1 — Frontend dist rebuild (RUN DIRECT — no plan mode)

```
WORK ORDER BUILD-1 — frontend production build artifact refresh. Build only;
no source changes. RUN DIRECT.

WHY (2026-06-11 night): the gateway serves the panel SPA from frontend/dist
(server.js ~:288-337, express.static + SPA shell). Tonight's frontend work —
DEWEY-10's panel/provenance half and the entire DEWEY-11 speech pipeline —
lives in frontend/src only; the running appliance cannot show or speak any of
it until dist is rebuilt. dist is a tracked build artifact in this repo
(commit precedent: 0913a67, 8dda55e).

1. git status --short — STOP unless the ONLY dirty file is
   docs/golden-drive-execution-plan-2026-06-09.md (expected advisor text).
2. cd frontend && npx vite build 2>&1 | findstr /i "error"
   Expect NO matches (findstr exit 1). STOP on any error line.
3. Stage EXACTLY the build output: git add frontend/dist
   Never stage the plan doc or anything else.
4. One commit, message exact:
   BUILD-1: rebuild frontend dist — DEWEY-10 panel + DEWEY-11 speech pipeline go live
5. Verify (paste verbatim):
   git status --short
   git show --stat HEAD

Report begins "Executor: Codex" with both outputs. Expect only dist files in
the stat and only the plan doc left dirty after.
```

## DEWEY-8 — Trivia stays fresh by default; the GUI tells the truth about it (advisor diagnosis 2026-06-11 night, refreshed)

```
WORK ORDER DEWEY-8 (advisor diagnosis 2026-06-11 night, refreshed) — the
trivia cadence runs by default and the panel shows honest freshness.
Rungs R1-R3. One commit per rung. Stopping on a rung is SUCCESS. PLAN MODE.

AUDIENCE NOTE (every line): a human being will read this code six months
from now and must understand what was done and why without asking you.
Plain names, WHY comments citing DEWEY-8 and the rung. Best practices, no
shortcuts. Fail loud. Don't lie. Leave the why.

WHY: Greg wants Dewey's trivia "constantly refreshing or weekly." The
engine is REAL (news-headline rule-based + AI generation, 30-day expiry
pool) and TriviaScheduler has a full start/stop lifecycle — but
start_trivia_scheduler() is deliberately COMMENTED OUT at backend startup
(app.py ~:568-569) while stop_trivia_scheduler() still runs at shutdown
(~:598-599, ~:1053-1055). Net effect: the cadence never runs. The GUI shows
no freshness truth. The once-stubbed GET /trivia/collection-questions has
since become real and tested — the old tracker text predates that, so R3
verifies and pins instead of building.

Re-read FIRST; STOP on mismatch (anchor by names; line numbers drift):
- backend/app.py: the commented start block (~:568-569) AND its surrounding
  comment. REPORT the recorded reason it was disabled BEFORE enabling
  anything. If the reason is load-bearing and unresolved (startup hang,
  provider hammering), STOP and report instead of enabling.
- backend/services/dewey/trivia_scheduler.py: TriviaScheduler end-to-end —
  interval default, threading/async model, failure handling,
  get/start/stop_trivia_scheduler (~:317-341), drive-root fallback (~:21).
- backend/routers/dewey.py: the scheduler admin/status routes (~:817-884)
  — exact status payload shape; the real GET /trivia/collection-questions
  (~:440).
- backend/routers/dewey_chat.py: POST /trivia/collection (~:2361) —
  establish whether both endpoints draw from the same pool/source.
- backend/tests/test_dewey_collection_trivia.py — existing pins.
- frontend/src/panels/dewey/trivia/TriviaExperience.jsx — where freshness
  fits without redesign.

SCOPE FENCES:
- Do NOT touch trivia GENERATION quality, prompts, or the 30-day expiry
  semantics — cadence and truth-telling only.
- No news-panel redesign; the freshness surface is small and additive.
- The scheduler must NEVER block or delay backend startup, must start
  idempotently (double-init = no second scheduler), and stays OFF in tests
  unless a test opts in.
- gateway/ untouched. Restore dist churn before commit (BUILD-2 follows
  the batch as a separate run-direct artifact commit).
- Existing tests IMMUTABLE; new pins only. Flag any edit and STOP.
- Cross-suite coverage rule every rung.

R1 — the cadence runs by default, honestly
1. Wire start_trivia_scheduler() into backend startup, gated by
   DEWEY_TRIVIA_REFRESH_ENABLED (default ON), cadence from the scheduler's
   existing interval configuration (do not invent new config shapes). WHY
   comment citing DEWEY-8 R1 AND the original disable reason you found.
2. Failure honesty: a failed refresh logs loudly with cause + next
   attempt; it never crashes startup or kills the loop.
3. Tests: default-on wiring with env-off respected; idempotent start;
   startup not blocked; failure path logs and continues.
Verify (paste verbatim):
  python -m pytest backend/tests/test_dewey_collection_trivia.py -q
  python -m pytest backend/tests -k "trivia" -q
Commit: "DEWEY-8 R1: trivia cadence on by default; disable reason resolved and recorded"

R2 — the GUI tells the freshness truth
1. TriviaExperience shows "Trivia refreshed <relative time>" from the
   existing scheduler status route, with honest never-run/disabled states,
   in the panel's existing visual language.
2. If the status payload lacks a last-run timestamp, add it to the
   EXISTING status route (additive, exclude_none) — no new endpoint.
3. Tests: backend status-shape pin; frontend render states (fresh /
   never-run / disabled).
Verify (paste verbatim):
  python -m pytest backend/tests -k "trivia" -q
  cd frontend && npx vite build 2>&1 | findstr /i "error"
  (no error matches; restore dist churn before commit)
Commit: "DEWEY-8 R2: trivia freshness visible and honest in the panel"

R3 — one trivia truth, pinned
1. Establish that GET /trivia/collection-questions (dewey.py ~:440) and
   POST /trivia/collection (dewey_chat.py ~:2361) draw from the same pool
   and cannot drift: if they already converge, PIN it; if they diverge,
   converge via delegation — never copied logic.
2. Pin the 30-day expiry behavior unchanged under the new cadence
   (refresh adds; expiry retires; no pool wipe).
Verify (paste verbatim):
  python -m pytest backend/tests -k "trivia or collection" -q
  plus cross-suite grep results
Commit: "DEWEY-8 R3: one trivia source of truth; expiry semantics pinned under the cadence"

Report per standing rule 9, every rung: verbatim outputs, git status --short,
git diff --check, changed-file accounting, anything contradicting the order.
```

## DOCS-3 — Night-3 advisor docs housekeeping (RUN DIRECT — no plan mode)

```
WORK ORDER DOCS-3 — advisor docs housekeeping. Docs only; no product code.
RUN DIRECT.

WHY (2026-06-11 ~midnight): the night session wrote its full record +
tomorrow's opening checklist into ROLLING_LOG.md and accumulated tonight's
order texts, tracker flips, conduct notes, and new rows in this plan doc.
Commit them deliberately, separate from product code (DOCS-1/2 precedent).

1. Run: git status --short
   STOP unless EXACTLY these two modified files appear and nothing else:
   ROLLING_LOG.md
   docs/golden-drive-execution-plan-2026-06-09.md
2. Stage exactly those two paths by name. No `git add -A`.
3. One commit, message exact:
   DOCS-3: night-3 session record + Dewey-wave order texts and tracker state
4. Verify (paste verbatim):
   git status --short
   git show --stat HEAD

Report begins "Executor: Codex" with both outputs. Expect 2 files in the
stat and a clean worktree after.
```

## DEWEY-9 — F9 front-desk polish, runtime-subject seeding, chip + handoff hardening (advisor diagnosis 2026-06-11, REVISED 2026-06-12 after Greg's live F9 proof)

```
WORK ORDER DEWEY-9 — F9 front-desk polish, runtime-subject seeding, chip +
/handoff hardening, riders. R1–R4, ONE COMMIT PER RUNG. Stopping on a rung is
SUCCESS. You will be run in PLAN MODE: produce your rung-by-rung plan first;
execute after approval.

AUDIENCE NOTE (applies to every line you write): a human being will read this
code and must understand what was done and why without asking you. Favor plain
names and small functions over cleverness; every non-obvious line carries a
WHY comment citing DEWEY-9 and the rung.

WHY (2026-06-12): Greg pressed F9 this morning and the Dewey HUD appeared and
worked — the F9 door is an Electron sidecar (frontend/electron/main.cjs) that
loads the SPA in overlay mode, registers a global F9 shortcut, AND consumes
/ws/hotkey with cross-source echo dedup. The quarantined HotkeyOverlay.jsx
was its predecessor and is dead code. What remains: (a) the reveal feels
laggy — Electron throttles hidden renderers by default, the expanded-toggle
path reloads the whole SPA, and the first reveal races hydration; Greg asked
for a visible "spinning up" expectation frame; (b) the overlay does not know
what game is on screen even though runtime state is readable; (c) the
Sam/scores chip is registry-disabled — the last non-renderable specialist;
(d) POST /api/local/dewey/handoff path-joins an unvalidated target — a
path-traversal hole; (e) the DEWEY-6/8 riders below.

RE-READ FIRST; STOP ON MISMATCH (line numbers drift — anchor by names too):
- frontend/electron/main.cjs — createWindow() webPreferences (~:142),
  resetToCompactDeweyShell() (~:110), toggleHud() show path (~:255-270).
- frontend/src/panels/dewey/DeweyPanel.jsx — overlay-mode handling and the
  DEWEY-10 active-subject state (the panel tracks and SENDS activeSubject).
- backend/routers/runtime_state.py — prefix /api/local/runtime (:14), GET
  /state (:71); payload fields frontend / mode / game_title.
- gateway/server.js ~:200 — the generic /api/local proxy (no new gateway
  route is needed; verify the proxy actually forwards this path).
- backend/services/dewey_intent_classifier.py — specialist registry; locate
  the scores/Sam entry carrying chipRenderable False.
- backend/routers/dewey.py :464-495 — save_handoff writes
  drive_root/"handoff"/handoff.target with no target validation.
- backend/routers/dewey_chat.py ~:2378-2382 — the R3a-surviving filler
  magic-string overwrites (DEWEY-6 row deviation note).
- backend/services/dewey/collection_trivia.py — currently NO module
  docstring.
- frontend/src/components/HotkeyOverlay.jsx + HotkeyOverlay.css — grep the
  whole frontend tree first to prove zero imports outside the file itself;
  STOP if any consumer appears.

R1 — F9 REVEAL RESPONSIVENESS (electron main + panel boot frame):
1. main.cjs webPreferences: add backgroundThrottling: false. WHY comment:
   hidden-renderer throttling was the reveal lag under game-frontend GPU
   load (DEWEY-9 R1, 2026-06-12).
2. The show path that recovers from an expanded state reloads the SPA
   synchronously with the reveal (resetToCompactDeweyShell → loadURL).
   Restructure so reloads happen at HIDE time (next show is always warm) or
   behind the boot frame — pick the simpler, record the choice in a WHY.
3. Boot/expectation frame (Greg's ask: "a countdown screen or something"):
   in DeweyPanel overlay mode, render an instant CSS-only frame in Dewey's
   voice (e.g. "ARCHIVE SPINNING UP…") that paints BEFORE any data
   hydration and is replaced when the panel is interactive. No network wait
   may precede first paint.
4. Reveal diagnostics: console-log reveal→first-paint milliseconds in
   main.cjs. Logs only; no UI surface.
SCOPE FENCE: do not touch the one-shot speak()/TTS paths, the WS dedup
logic, window bounds/opacity values, or start-aa.bat (overlay auto-start at
boot is BOOT-1, a design row — explicitly NOT yours).

R2 — F9 SEEDS DEWEY'S ACTIVE SUBJECT FROM RUNTIME STATE:
1. On overlay reveal and on overlay-mode mount, DeweyPanel fetches
   GET /api/local/runtime/state through the existing generic proxy.
2. Seed ONLY when mode === "in_game" AND game_title is non-empty: set the
   DEWEY-10 active subject through the panel's EXISTING subject setter — do
   not invent a parallel path. WHY: press F9 during Galaga → Dewey already
   knows (DEWEY-9 R2).
3. idle / browse / unknown / missing title → leave the subject untouched.
   No fake subjects, ever.
4. Reveal signal: main.cjs notifies the page on show via
   webContents.executeJavaScript dispatching a named CustomEvent
   ("aa:overlay-revealed"). No preload script, no nodeIntegration change.
   The panel listens only in overlay mode.
TESTS REQUIRED: frontend tests pinning seed-on-in_game, no-seed-on-idle,
no-seed-on-missing-title (mock fetch), placed beside the existing Dewey
panel contract tests.

R3 — CHIP + HANDOFF HARDENING (backend, plus the chip's frontend wiring):
1. Sam/scores chip: flip chipRenderable to True for the scores specialist in
   dewey_intent_classifier.py and wire the frontend chip routing exactly the
   way the other renderable specialists are wired (PANEL_TARGET_MAP truth).
   WHY cites DEWEY-9 + the May audit (SAM was the last non-renderable
   target).
2. save_handoff (dewey.py :464): validate handoff.target against the real
   panel-target set (derive from the registry rather than a hand-typed list
   if practical); reject anything else with 400 and an honest message;
   NEVER path-join unvalidated input. Require x-scope: state on the POST
   (write-guard parity). Tighten HandoffRequest field sanity (target/summary
   length caps).
3. Headline prompt-injection sanitization: where news headlines enter
   Dewey's prompt context, neutralize instruction-shaped content using the
   existing house sanitizer pattern if one exists; otherwise one small named
   function with a WHY. Pin a test: a headline carrying an instruction-
   shaped string arrives in context inert — rendered as quoted data, never
   followed as a rule.
4. Dewey voice-ID pin: VERIFY the 2026-06-03 regression pins
   (backend test_tts_voice_profiles.py + gateway tts.dewey_profile.spec.js)
   still cover both doors. If covered, report "already pinned" and change
   NOTHING — do not write a duplicate test.
TESTS REQUIRED: traversal attempt (target "../outside") → 400 AND no file
created outside drive_root/handoff; a valid target lands the file exactly
as before (backward-compat pin); the chip flip pinned in the registry test
pattern already used by the other specialists.

R4 — RIDERS (small, one commit):
1. Delete the filler magic-string overwrites at dewey_chat.py ~:2378-2382
   (DEWEY-6 R3a deviation; behaviorally inert per pinned tests — re-run the
   pinned suite and cite it in the report to prove inertness held).
2. Add the module docstring to backend/services/dewey/collection_trivia.py
   citing DEWEY-8: both collection-trivia routes delegate here; ~225
   duplicated lines were deleted 2026-06-11; 30-day expiry + convergence
   are the contracts under test.
3. Delete frontend/src/components/HotkeyOverlay.jsx and HotkeyOverlay.css
   after the grep-proof of zero imports (STOP if any). Commit body WHY:
   replaced by the Electron sidecar (DEWEY-9 diagnosis revision
   2026-06-12).

TEST AUTHORIZATION: the new tests named above. EXISTING TESTS ARE IMMUTABLE
LAW except these pre-authorized classes, each of which MUST be explicitly
enumerated in your report if touched: (a) Dewey panel contract tests
extended for the boot frame / seeding, (b) any test that pins the exact
filler strings deleted in R4-1, (c) prompt-pin tests IF R3-3 changes
prompt-adjacent context text. Any OTHER test edit = STOP and report. Flag
EVERY off-list file you touch, test or not.

VERIFY (paste verbatim; all green before each commit):
node --check frontend/electron/main.cjs
python -m py_compile backend/routers/dewey.py backend/routers/dewey_chat.py backend/services/dewey_intent_classifier.py backend/services/dewey/collection_trivia.py
python -m pytest backend/tests -k "dewey" -q
npm test -- tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/deweyMediaUtils.test.js --runInBand
npm test -- gateway/tests/dewey_resolve_route.spec.js gateway/tests/tts.dewey_profile.spec.js --runInBand
PLUS (the CHUCK-2 coverage rule): grep the backend, gateway, and frontend
test trees for suites importing ANY file you touched and run those too —
name every suite you ran in the report.

COMMITS (messages exact):
R1: DEWEY-9 R1: F9 reveals fast and honestly - throttling off, warm reloads, archive boot frame
R2: DEWEY-9 R2: F9 seeds Dewey's subject from runtime state - press F9 during a game, Dewey knows
R3: DEWEY-9 R3: Sam chip renders; handoff door validates its target; headlines arrive inert
R4: DEWEY-9 R4: riders - filler overwrites deleted, trivia convergence documented, dead overlay retired

Report per standing rule 9 ("Executor: Codex"), one report per rung,
enumerating every touched file and every test added or changed.
```

## LORA-9 — Big Box launch speaks on the panel surface; already-open answered honestly (advisor diagnosis 2026-06-12 morning)

```
WORK ORDER LORA-9 — visible Big Box launch feedback + an honest
already-running answer. ONE commit. You will be run in PLAN MODE: plan
first; execute after approval.

AUDIENCE NOTE: a human being will read this code and must understand what
was done and why without asking you; WHY comments cite LORA-9.

WHY (2026-06-12, Greg's live report + screenshot): Greg pressed the LB
toolbar button with the chat drawer closed. LoRa announced the launch ONLY
into the closed chat transcript, then went deliberately silent (the
launchPegasus success path is quiet by design). BigBox cold boot loads the
whole ~9.3k-game library, so for a minute nothing visibly happened — "even
I'm the one who created this program and I didn't know what was going on."
The panel already owns the answer: showToast/lora-toast renders on the
panel surface regardless of drawer state, and GAME launches already use it.
Only this button skips it. Our HTTP path returns in milliseconds
(launchbox.py:927 spawns BigBox detached); the wait is BigBox's own boot —
SAY SO honestly instead of pretending speed.

RE-READ FIRST; STOP ON MISMATCH:
- frontend/src/panels/launchbox/LaunchBoxPanel.jsx — showToast (~:1287-1292),
  launchPegasus (~:2705-2744), the lora-toast render (~:3817).
- backend/routers/launchbox.py — launch_launchbox_app (:927-1020); psutil
  is ALREADY imported in this module (reuse it; add no dependency).

REQUIRED CHANGES:
1. showToast grows an optional second parameter durationMs defaulting to
   the current 2000. Additive only — zero existing callers change behavior.
   WHY: boot-expectation toasts must outlive the 2s default (LORA-9).
2. launchPegasus shows a toast IMMEDIATELY on click:
   "Launching Big Box — cold start can take a minute" (~7000ms), keeping
   the existing chat message as the transcript record. Every failure path
   (non-ok response, timeout, network error) ALSO toasts:
   "Big Box launch failed — check the chat for details."
3. Backend already-running guard in launch_launchbox_app: BEFORE spawning,
   scan process names (psutil.process_iter) for the basenames of the
   executable candidates the route already builds (BigBox.exe /
   LaunchBox.exe). If one is running: return success:true with
   already_running:true and message "Big Box is already open." and DO NOT
   spawn a second instance. FAIL OPEN with a WHY comment: any exception in
   the check falls through to the normal spawn — a broken check must never
   block a launch (LORA-9).
4. Panel: when the response carries already_running, toast
   "Big Box is already open" at the normal duration instead of the boot
   line.
SCOPE FENCE: do not touch launchGame or its toasts, loraState, the voice
path, or the RetroFE route. No gateway changes. No new dependencies.

TESTS REQUIRED:
- Backend: (a) already-running short-circuits the spawn (mock psutil; assert
  Popen NOT called; already_running:true in the response), (b) a failing
  process check falls through to the spawn (the fail-open pin), (c) the
  normal path's response shape is backward-compatible.
- Frontend: launchPegasus fires the immediate toast and the failure-path
  toast (existing panel test pattern, mock fetch).

TEST AUTHORIZATION: the new tests above. Existing tests are immutable; flag
any off-list test edit explicitly in the report.

VERIFY (paste verbatim; all green before the commit):
python -m py_compile backend/routers/launchbox.py
python -m pytest backend/tests -k "launchbox" -q
npx esbuild frontend/src/panels/launchbox/LaunchBoxPanel.jsx --bundle --format=esm --outfile=%TEMP%/lora-panel-check.js --log-level=error --loader:.woff2=file --loader:.woff=file --loader:.png=file --loader:.svg=file
(VERIFY LINE AMENDED 2026-06-12 after Codex's correct STOP: the bare
command fails on PRE-EXISTING launchbox.css font URLs — loader flags
added; advisor confirmed exit 0 against the real tree. The flaw was the
verify command, not the code.)
PLUS (coverage rule): grep the test trees for suites importing
launchbox.py routes or LaunchBoxPanel.jsx and run those too — name every
suite you ran in the report.

COMMIT (message exact):
LORA-9: Big Box launch speaks on the panel surface; already-open answered honestly

Report per standing rule 9.
```

## BUILD-3 — Frontend dist rebuild (RUN DIRECT — no plan mode)

```
WORK ORDER BUILD-3 — frontend dist rebuild + commit. RUN DIRECT.

WHY (2026-06-12): the gateway serves the SPA from TRACKED frontend/dist
(server.js ~:288-337; precedent BUILD-1 8ccf34f / BUILD-2 d907fc3).
DEWEY-9's boot frame, subject seeding, and Sam chip plus LORA-9's toast are
invisible until a dist rebuild lands.

1. Build the frontend with the SAME script BUILD-1/2 used (check
   package.json; say which script you ran).
2. git status --short — expect frontend/dist/* changes PLUS exactly these
   known-dirty carry files (advisor docs awaiting DOCS-4 + test-run churn):
   ROLLING_LOG.md, docs/golden-drive-execution-plan-2026-06-09.md,
   backend/data/dewey_image_index_summary.md. STOP if any OTHER source
   file is dirty. (AMENDED 2026-06-12 pre-issue: the original "only dist"
   wording would have forced a false STOP on the advisor's own dirty docs —
   the DOCS-2 lesson, fixed at the source this time.)
3. Stage frontend/dist only. One commit, message exact:
   BUILD-3: rebuild frontend dist - F9 boot frame, runtime-subject seeding, Big Box launch toast live
4. Verify (paste verbatim): git show --stat HEAD
   Then grep the new bundle files for one marker per feature (the boot-frame
   string; the Big Box toast string) and paste the matching bundle
   filenames.

Report per standing rule 9.
```

## THE DEWEY LIVE-PLAY STACK — design plan (advisor + Greg, 2026-06-12 midday)

**Greg's ratifying words:** "If we're gonna do it, let's do it right… Dewey can actually be a
coach from time to time in certain games… let's build in the pause capability for the whole
Arcade Assistant library… a game changer, for real."

**The ladder — four capabilities, each independently shippable, each making the next one
better. Build strictly in this order:**

### Rung 1 — AWARE (RUNTIME-1, order-ready)
Dewey knows WHAT GAME is running, instantly and deterministically, for every launch path.
The plugin already delivers title/platform/game_id on every start (PROVEN: F-Zero GX,
2026-06-12 11:14 AM); the handler stamps runtime state, exit clears it, the F9 seeder gets a
freshness gate, and Dewey's chat context gets the grounded line. No model, no cost, no
latency. THE FOUNDATION: every later rung cites this truth instead of guessing.
- Status: diagnosis complete, precondition passed, order ready to issue on Greg's word.

### Rung 2 — QUIET (PAUSE-1, GO from Greg — full library scope)
F9 freezes the room: the game pauses (or at minimum goes silent), the mic hears only the
player, and the screen holds still.
- Mechanism (diagnosed from live configs): native pause-on-focus-loss settings flipped per
  emulator THROUGH WIZ'S GUARDED MACHINERY (RetroArch already true; Dolphin's flag exists,
  currently False; audit covers dolphin/cemu/pcsx2/ppsspp/duckstation/rpcs3/yuzu/redream +
  Chuck's mame/model2/supermodel/teknoparrot) + ONE overlay rung: main.cjs takes focus on
  reveal (inverting the deliberate no-focus choice — with pause-as-goal, focus IS the
  trigger) and yields on hide.
- Emulators without a native setting become NAMED honest gaps (the Wiz certified-set
  idiom); a per-app audio-mute fallback is a separate audited question (new dependency).
- One small ruling needed: RetroArch's accidental input_audio_mute="f9" collision — keep
  (instant silence on summon, charming) or rebind (one canonical behavior). Advisor lean:
  keep for v1, note in the lane.
- WHY BEFORE VISION: a paused frame is a STABLE screenshot; a silent room is a CLEAN mic.
  Rung 3 and 4 quality depend directly on this rung.

### Rung 3 — EYES (DEWEY-13)
On request — never ambient — Dewey captures the screen and tells you what he sees.
- REUSE, NOT INVENTION: vision_score_service.py already does capture (mss, window-targeted)
  → Gemini Vision (httpx, base64 inline) → parsed reply, for Sam's scores. Dewey's version
  is the same pipe with a historian prompt.
- New pieces: a deterministic "look at the screen" intent + capability action in the
  DEWEY-6 classifier; ad-hoc capture door (capture_screen() reusable); CROP THE OVERLAY
  from the shot (fixed ~420×700 bottom-right rect); provenance line ("from a live look just
  now"); deflection rights retained; screenshots expire.
- Privacy fence: capture ONLY on explicit ask; the screen can contain anything.
- Cost: one Gemini Vision call per look (~1-3s) on the existing key.

### Rung 4 — COACH (COACH-1, the game changer)
"Dewey, I'm stuck — look." The pause holds the frame; Dewey looks, combines what he SEES
(rung 3) with what he KNOWS (rung 1's title + LaunchBox metadata + Gemini's deep game
knowledge) and coaches: the boss pattern, the route, what that meter means, what to try next.
- V1 COACHING MODEL (advisor recommendation): PAUSED-FRAME COACHING — the player summons
  Dewey mid-game; the world freezes; the conversation happens over the frozen frame;
  unpause and try it. This is conversational, cheap (one look per ask), achievable NOW, and
  the pause paradox works FOR us — coaching happens in the time-stop, like a corner man
  between rounds.
- LIVE COMMENTARY (continuous watching, real-time tips) is explicitly v2+: continuous
  capture cost, latency, and talking-over-gameplay UX all unsolved; do not let it block v1.
- SCOPE HONESTY (Greg's "maybe not all 10,000 games" instinct, formalized): coaching is
  ALWAYS best-effort-with-honesty ("here's what I can tell from this screen"), never a
  per-game guarantee. On top of that, a small CURATED COACH-CERTIFIED starter set — games
  proven on the office bench to coach well (clear HUDs, well-known classics — Pac-Man,
  Galaga, SF2-class fits Gemini's knowledge best) — gets advertised confidently; everything
  else gets the honest qualifier. Echoes the Wiz certified-lanes idiom exactly.
- TEACHABLE KNOWLEDGE (house pattern): a human-editable per-game coach-notes ledger
  (configs/title_aliases.json precedent) so Greg can teach Dewey cabinet-specific wisdom
  ("our Galaga's fire button is sticky — tap, don't hold") that outranks model knowledge.
- BENCH-1 SYNERGY: the whole stack is provable AT THE OFFICE DESK — launch, F9, pause,
  look, coach — no cabinet required.

### Cross-cutting principles (all rungs)
- Deterministic first: runtime truth answers before any model is consulted.
- Honest provenance on every answer class (runtime truth / live look / model knowledge /
  Greg's coach notes).
- Persona intact: Dewey's deflections remain the voice for anything the stack can't answer.
- Every order written for the weaker post-transition reviewer: verbatim verifies, pins,
  STOPs.

### DISCUSSION AGENDA — Greg's rulings needed before orders are drafted
1. Coaching trigger etiquette: on-demand only, or may Dewey OFFER ("want a tip?") — front-
   desk/customer context matters.
2. The RetroArch F9-mute collision: keep or rebind.
3. Coach-certified starter set: advisor proposes ~10 office-bench-provable classics, Greg
   curates.
4. Vision capture scope: game display only — confirm single-display capture is correct for
   the cabinets (multi-monitor dev PC is the edge case).
5. Sequencing confirmation: RUNTIME-1 order fires now; PAUSE-1 audit order next; EYES and
   COACH orders drafted after the pause wave lands (but designed NOW, while the strong
   advisor is here).

## RUNTIME-1 — Game truth reaches runtime state from every launch path (advisor diagnosis 2026-06-12, proof: F-Zero GX)

```
WORK ORDER RUNTIME-1 — the cabinet's game truth flows: plugin events stamp
runtime state; exits clear it; the F9 seeder gains a freshness gate; Dewey's
chat is grounded in the truth. R1–R4, ONE COMMIT PER RUNG. Stopping on a rung
is SUCCESS. You will be run in PLAN MODE: produce your rung-by-rung plan
first; execute after approval.

AUDIENCE NOTE (applies to every line you write): a human being will read this
code and must understand what was done and why without asking you. Plain
names, small functions; every non-obvious line carries a WHY citing RUNTIME-1
and the rung.

WHY (2026-06-12, advisor diagnosis from Greg's live F9 field tests): the
LaunchBox plugin posts /api/game/start and /api/game/stop for EVERY launch
(BigBox-direct included) — proven live: start_count=2, "F-Zero GX" /
Nintendo GameCube / game_id received 15:14:27Z while runtime state sat at
mode="browse". game_lifecycle.py consumes these events for Blinky lighting
and score tracking but NEVER stamps update_runtime_state — so Dewey's F9
subject seeding (DEWEY-9 R2) and any "what game am I playing?" ask are blind
to BigBox-direct launches, and nothing EVER resets the state on game exit
(field evidence: a June-10 in_game stamp lingered for days; an orphaned
April file claimed "Magical Beat" for two months). Dewey's honest deflection
is correct behavior — this order gives him truth to cite instead.

RE-READ FIRST; STOP ON MISMATCH (anchor by names, line numbers drift):
- backend/routers/game_lifecycle.py — game_start (~:756, GameStartRequest
  has game_name/game_id/platform/rom_name), game_stop (~:832, takes no
  payload).
- backend/services/runtime_state.py — update_runtime_state(partial,
  drive_root) merge semantics; DEFAULT_STATE field names (frontend, mode,
  system_id, game_title, game_id).
- backend/routers/scorekeeper.py ~:291 — the existing freshness convention
  ("runtime_state is considered fresh if mode=='in_game' and updated within
  FRESHNESS_SECONDS"): read the actual constant name and value; cite both
  in your WHY comments.
- frontend/src/panels/dewey/deweyOverlayRuntimeSubject.js — the DEWEY-9 R2
  helper (runtimeStateToOverlaySubject currently trusts mode alone).
- backend/routers/dewey_chat.py — the grounded-context assembly that the
  DEWEY-6 wave built (where deterministic context is injected before the
  model call). Find the injection point by reading, not guessing.
- backend/routers/runtime_state.py — the read router (GET /api/local/
  runtime/state) — DO NOT CHANGE IT.

R1 — STAMP ON START, CLEAR ON STOP (backend/routers/game_lifecycle.py):
1. In game_start, after the existing lifecycle work, stamp:
   update_runtime_state({frontend: "launchbox", mode: "in_game",
   game_title: <request.game_name>, system_id: <request.platform>,
   game_id: <request.game_id>}, <drive_root from request.app.state — match
   how the launch routes pass it>). Wrap in try/except with a logged
   warning: the stamp must NEVER fail the lifecycle event (Blinky/score
   tracking continue regardless). WHY comment cites RUNTIME-1 R1 + the
   F-Zero GX proof date.
2. In game_stop, stamp mode: "browse" and explicitly clear game_title,
   game_id, system_id to None (the never-resets-on-exit fix — WHY cites the
   lingering June-10 stamp). Same non-fatal wrapper.
3. game_stop currently takes no request object — if drive_root plumbing
   requires adding `request: Request`, do it the way sibling routers do;
   no behavior change beyond the stamp.
TESTS (place beside the existing lifecycle tests; follow their fixture
style): (a) start stamps the five fields; (b) stop clears to browse/None;
(c) a stamping exception does NOT fail the lifecycle response (fail-open
pin); (d) the existing lifecycle behaviors (LED + score tracking paths)
unchanged — run the full existing lifecycle suite.

R2 — FRESHNESS GATE IN THE F9 SEEDER (frontend
deweyOverlayRuntimeSubject.js):
1. runtimeStateToOverlaySubject additionally requires a parseable
   last_updated within DEWEY_RUNTIME_FRESHNESS_MS, a new named constant set
   to 24 HOURS, with this WHY (write it as given): marathon sessions are
   real and elapsed time is not updated mid-game, so the gate is deliberately
   generous — it exists to kill orphaned/stale state (the April "Magical
   Beat" file lied for two months), not to time out long play sessions
   (RUNTIME-1 R2; freshness precedent: scorekeeper FRESHNESS_SECONDS).
2. Missing/unparseable last_updated → no seed (conservative).
3. R1's stop-clear is the primary hygiene; this gate is the crash/orphan
   backstop — say so in the module docstring.
TESTS (extend tests/frontend/deweyOverlayRuntimeSubject.test.js): fresh
in_game seeds; 25-hour-old in_game does NOT; missing last_updated does NOT;
existing cases untouched.

R3 — DEWEY'S CHAT KNOWS THE TRUTH (backend):
1. Add ONE backend helper beside the existing runtime-state service code
   (e.g. get_fresh_runtime_game(drive_root) -> Optional[dict]): returns
   {title, platform, started_at} ONLY when mode=="in_game", game_title
   non-empty, AND last_updated within the same 24h freshness window
   (mirror R2's constant + WHY; one rule, two doors).
2. In dewey_chat.py's grounded-context assembly, when the helper returns
   truth, inject one plainly-labeled context line (match the existing
   deterministic-context style the DEWEY-6 wave established), semantically:
   "Cabinet runtime truth: the player is currently in-game: <title>
   (<platform>)." When the helper returns None, inject NOTHING — Dewey's
   existing honest deflection IS the correct absent-state behavior (pin it
   stays).
3. Scope fence: no prompt-file rewrite; this is context injection only. Do
   not touch the media resolution path, the classifier, or the SSE contract.
TESTS: helper returns truth only under all three conditions (mode/title/
freshness — three negative cases); context assembly carries the line when
fresh and omits it when absent/stale (assert at the context level, no live
LLM calls; follow the existing dewey_chat context test pattern).

R4 — DIST REBUILD (live-effect gate for R2):
1. Build the frontend with the same script BUILD-1/2/3 used.
2. git status --short — expect frontend/dist/* changes PLUS the known-dirty
   carry files only (ROLLING_LOG.md, the plan doc,
   backend/data/dewey_image_index_summary.md). STOP if any OTHER source
   file is dirty.
3. Stage frontend/dist only. Commit (exact):
   RUNTIME-1 R4: rebuild frontend dist - freshness-gated F9 seeding live

TEST AUTHORIZATION: the new tests named above. EXISTING TESTS ARE IMMUTABLE
LAW except these pre-authorized classes — enumerate explicitly in your
report if touched: (a) deweyOverlayRuntimeSubject.test.js extensions (R2),
(b) lifecycle-suite fixtures IF adding request plumbing to game_stop
requires updating existing call fixtures (flag each), (c) dewey_chat
context-assembly test extensions (R3). Any OTHER test edit = STOP and
report. Flag EVERY off-list file you touch.

VERIFY (paste verbatim; all green before each commit):
python -m py_compile backend/routers/game_lifecycle.py backend/services/runtime_state.py backend/routers/dewey_chat.py
python -m pytest backend/tests -k "lifecycle or game_lifecycle" -q
python -m pytest backend/tests -k "dewey" -q
python -m pytest backend/tests -k "scorekeeper" -q   (the freshness convention's home suite — cross-coverage rule)
npm test -- tests/frontend/deweyOverlayRuntimeSubject.test.js tests/frontend/deweyPanelA1Contracts.test.js --runInBand
PLUS the coverage rule: grep the test trees for suites importing ANY file
you touched and run those too — name every suite you ran in the report.

COMMITS (messages exact):
R1: RUNTIME-1 R1: plugin lifecycle events stamp the cabinet's runtime game truth; exits clear it
R2: RUNTIME-1 R2: F9 seeding trusts only fresh runtime truth - orphaned state seeds nothing
R3: RUNTIME-1 R3: Dewey's chat cites the live game truth when fresh, stays honest when absent
R4: RUNTIME-1 R4: rebuild frontend dist - freshness-gated F9 seeding live

Report per standing rule 9 ("Executor: Codex"), one report per rung,
enumerating every touched file and every test added or changed.
```

## RUNTIME-1b — The backend speaks the plugin's dialect; the truth block teaches its own use (advisor diagnosis 2026-06-12 afternoon, 422 live-reproduced)

```
WORK ORDER RUNTIME-1b — two rungs, one commit each. PLAN MODE. Stopping on
a rung is SUCCESS.

AUDIENCE NOTE: a human reads this code; every non-obvious line carries a
WHY citing RUNTIME-1b.

WHY (2026-06-12 afternoon, evidence chain in the rolling log): Greg's
acceptance failed three times because the LaunchBox plugin's game-start
post sends the game title in a field named `title` (plugin/src/Plugin.cs
:139-149) while GameStartRequest REQUIRES `game_name` — FastAPI returns
422 BEFORE the handler runs, so the RUNTIME-1 stamp (and the endpoint's
pre-existing LED bridging, score-tracking bridge, and marquee push) have
NEVER executed for a plugin-reported start. The advisor live-reproduced
the 422 by replaying the exact captured payload. The stop post carries no
validated payload and always succeeds — which is why exits clear while
starts never stamp. Fix the contract on the BACKEND side (the installed
DLL stays untouched — no rebuild, no reinstall).

RE-READ FIRST; STOP ON MISMATCH:
- backend/routers/game_lifecycle.py — GameStartRequest (~:48-59,
  game_name required today), game_start (~:780), the R1 stamp call.
- plugin/src/Plugin.cs :139-149 — the REAL payload shape (read-only
  reference): {game_id, platform, title, source, timestamp}. Note what is
  ABSENT: game_name, rom_name, tags, emulator.
- backend/routers/dewey_chat.py — _build_runtime_truth_context_for_prompt
  (~:1618) from R3.

R1 — ACCEPT THE PLUGIN'S DIALECT (game_lifecycle.py):
1. GameStartRequest: make game_name Optional; add title: Optional[str];
   add a model-level validator (match the pydantic style already used in
   this codebase) that REQUIRES at least one of game_name/title and
   normalizes game_name = game_name or title. WHY comment: the installed
   plugin has always sent `title`; the 422 ate every plugin start
   (RUNTIME-1b, 2026-06-12).
2. No other behavior change: the handler keeps reading payload.game_name
   (now normalized).
3. THE PIN TEST that was always missing — post this VERBATIM payload
   (captured live from the plugin today) and assert HTTP 200, the
   lifecycle response succeeds, AND runtime state is stamped
   in_game/"F-Zero GX"/"Nintendo GameCube":
   {"game_id": "fabae682-75f0-4703-8360-d86c8779531b",
    "platform": "Nintendo GameCube", "title": "F-Zero GX",
    "source": "launchbox", "timestamp": 1781287942}
   Add the negative pin: a payload with NEITHER game_name NOR title still
   422s. Existing game_name-shaped tests must pass unchanged.

R2 — THE TRUTH BLOCK TEACHES ITS OWN USE (dewey_chat.py):
1. Extend the CABINET RUNTIME TRUTH block with one guidance line after
   the truth line, semantically: "If the player asks what game they are
   playing, what is running, or refers to 'this game', answer from this
   runtime truth." (Match the block's existing style.)
2. Extend the existing context-assembly test to pin the guidance line
   rides with the block and is ABSENT when the block is absent.

TEST AUTHORIZATION: the tests named above; existing tests immutable; flag
any off-list edit explicitly.

VERIFY (paste verbatim; all green before each commit):
python -m py_compile backend/routers/game_lifecycle.py backend/routers/dewey_chat.py
python -m pytest backend/tests -k "lifecycle or game_lifecycle" -q
python -m pytest backend/tests -k "dewey" -q
PLUS the coverage rule: grep the test trees for suites importing touched
files and run those too — name them in the report.

COMMITS (exact):
R1: RUNTIME-1b R1: the start door speaks the plugin's dialect - the 422 that ate every plugin start is dead
R2: RUNTIME-1b R2: the runtime truth block teaches its own use

Report per standing rule 9. Backend restart required for live effect.
```

## SUMMON-2 — The summon key becomes backslash; the button arms the historian (Greg's ruling 2026-06-12 ~4:45 PM)

```
WORK ORDER SUMMON-2 — migrate the Dewey summon from F9 to BACKSLASH (\),
end to end, and make the summon ARM the mic, not just reveal the panel.
R0–R5, ONE COMMIT PER RUNG (R0 commits only its evidence note). Stopping
on a rung is SUCCESS. PLAN MODE.

AUDIENCE NOTE: a human reads every line; WHY comments cite SUMMON-2.

WHY (Greg's ruling, 2026-06-12: "I vote for this. \ … it's a definite
decision … does not interfere with any other emulators, and it's a
seldom used key"): F9 was contested territory — five emulator-native
collisions surfaced in ONE afternoon (RetroArch mute, Dolphin
screenshot, Supermodel volume, MAME frameskip, PCSX2 toggles). Backslash
passed the ratified filter: not typed by customers (voice-first ruling),
not in the MAME/encoder player map, not OS-owned, present on the K400
Plus that ships with every cabinet, single press. Migration frees F9
BACK to the emulators (no unbind wave needed). Known accepted cost
(Greg's, knowingly): a global hotkey consumes \ machine-wide — path
typing on the dev box summons Dewey; "D for Dewey" lives on the future
physical button LABEL, wired to emit backslash.

R0 — THE CLEARING SWEEP (read-only; the SUMMON-1-AUDIT folded in):
1. Search EVERY lane's live config files (reuse the PAUSE-1-AUDIT lane
   map) for ANY binding of backslash in each lane's own grammar (e.g.
   RetroArch "backslash", MAME "BACKSLASH"/OEM codes, Qt "Keyboard/
   Backslash", Dolphin hotkey INI, yuzu/PCSX2/DuckStation configs,
   Supermodel/Model2 INI+README, TeknoParrot sampled profiles, Hypseus).
2. Also check OUR OWN actors: the backend hotkey listener (the service
   logging "[Hotkey] F9 pressed" — find and NAME its file + key config),
   main.cjs accelerators, the legacy scripts/aa_pause_overlay.ahk.
3. Also record the live MAME input map's verdict on backslash (player
   buttons + UI keys) — it must NOT be a player button anywhere.
4. STOP RULE: ANY backslash binding found anywhere = STOP and report
   before touching code (the ruling gets re-confirmed against evidence).
   [STOP EXECUTED CORRECTLY 2026-06-12 ~5:15 PM: Hypseus hypinput.ini:23
   KEY_CONSOLE = SDLK_BACKSLASH — a SERVICE/DEBUG toggle, not gameplay.
   ADVISOR DISPOSITION + Greg's resume authorization: the ruling STANDS;
   evict the squatter via R0.5 below. R0's commit message becomes:
   "SUMMON-2 R0: backslash clearing evidence - one Hypseus service-key
   collision, dispositioned"]
5. Deliverable: docs/audits/summon-2-clearing-2026-06-12/EVIDENCE.md
   (per-lane verdicts, file:line cites, the Hypseus finding + its
   disposition). Commit it alone.

R0.5 — EVICT THE HYPSEUS SQUATTER (one guarded drive-level line):
1. BACK UP W:\...\Emulators\Hypseus\Hypseus Singe\hypinput.ini to
   .aa\backups\<date>\ first (the bezel-incident precedent).
2. Rebind KEY_CONSOLE away from SDLK_BACKSLASH: use the documented
   disabled/none form if the Hypseus README (already read in R0)
   documents one; otherwise rebind to SDLK_END (unowned everywhere per
   the audits). Preserve the line's column grammar exactly.
3. Readback-verify the file parses (grammar unchanged, one value moved)
   and paste the diff of that one line in the report. WHY comment is
   not possible in this ini dialect if comments are unsupported — the
   evidence doc carries the WHY instead.
4. This is a DRIVE-LEVEL emulator config write authorized by Greg's
   resume block (outside the repo; no commit — the evidence doc records
   it; the PAUSE-1-WAVE's Hypseus lane inherits the note).

R1 — THE SIDECAR SPEAKS BACKSLASH (frontend/electron/main.cjs)
(AMENDED ~5:00 PM per advisor adjustment, codified here per rule 8):
1. globalShortcut: F9 → '\\'. QUIT CHORD: Shift+F9 → 'Ctrl+\\' — NOT
   Shift+\\: Shift+\ IS the pipe character (|), typed constantly in
   operator PowerShell; a global hotkey on it would silently quit the
   sidecar on every pipe. Ctrl+\\ is unowned and untyped.
2. REGISTRATION SELF-CHECK (electron is not installed in-repo — syntax
   checks cannot prove registration): after registering, call
   globalShortcut.isRegistered for BOTH accelerators and LOG the verdict
   loudly on both paths, with a WHY documenting the degradation chain:
   if registration fails, the backend-WS hotkey path still summons (the
   dedup is dual-source by design) — the log must say which path is live.
3. Add the symmetric 'aa:overlay-hidden' CustomEvent dispatch on the
   hide path, beside the existing 'aa:overlay-revealed' (one line; R4
   consumes it for disarm-on-hide).
4. Update every user-facing/log string honestly ("\\ to toggle,
   Ctrl+\\ to quit", the WS panel param stays dewey_overlay).
5. The backend-WS echo dedup logic is key-agnostic — verify, do not
   rewrite. WHY comments cite SUMMON-2 + the five-collision history.

R2 — THE BACKEND LISTENER SPEAKS BACKSLASH:
1. From R0's findings, migrate the backend hotkey listener's key
   (config or constant) F9 → backslash; its WS event payload key name
   updates with it. The lifecycle-proof/hotkey plumbing is otherwise
   untouched. PRE-AUTHORIZED (codified ~5:00 PM): if the key name also
   surfaces in the GATEWAY hotkey bridge (the sidecar connects via
   ws://8787/ws/hotkey), that gateway file is IN scope — do not STOP
   for that expected location; enumerate it in the report.
2. If the listener's key is env/config-driven, change the DEFAULT and
   document the knob; if hardcoded, a named constant with a WHY.
TESTS: whatever pattern its existing tests use — pin the new key;
negative-pin that F9 no longer triggers.

R3 — EVERY ADVERTISED F9 BECOMES \ (GUI is the spec):
1. Sweep frontend/src, prompts/, backend user-facing strings, and
   README-class docs for user-visible "F9" summon references (NOT the
   plan doc / rolling log / audits — advisor records keep their
   history). Update each to the backslash summon truthfully.
2. Enumerate every changed string in the report.

R4 — THE SUMMON ARMS THE HISTORIAN (overlay mic auto-arm):
1. In DeweyPanel overlay mode, on the 'aa:overlay-revealed' event (the
   DEWEY-9 R2 wiring), ALSO start voice capture through the EXISTING
   voice-recording machinery — exactly as if the user pressed the talk
   control. Fail-soft: if mic permission/capture fails, the panel stays
   usable (today's behavior), one console warn.
2. Auto-arm applies ONLY to overlay mode; the browser-tab panel is
   untouched.
3. WHY: press-and-speak is the ratified summon UX; full value lands
   with the PAUSE wave (clean audio) — note this in the comment.
4. DISARM-ON-HIDE (codified ~5:00 PM): on 'aa:overlay-hidden' (R1's
   new dispatch), STOP/cancel any active voice capture — the mic must
   never keep listening behind a hidden overlay. Overlay mode only.
TESTS: overlay-mode reveal arms capture (mock the recorder hook);
HIDE disarms it; non-overlay mode does neither; capture failure does
not break the panel.

R5 — DIST REBUILD (frontend changed): same shape as BUILD-3/RUNTIME-1
R4 (known-dirty carry files allowed; STOP on any OTHER dirty source).
Commit message exact:
SUMMON-2 R5: rebuild frontend dist - backslash summon + arm-on-summon live

TEST AUTHORIZATION: tests named above; existing tests immutable except
(a) any test pinning the literal F9 key/strings touched by R1-R3 —
enumerate each explicitly; (b) Dewey panel contract tests extended for
R4. Any OTHER test edit = STOP.

VERIFY (paste verbatim; all green before each commit):
node --check frontend/electron/main.cjs
python -m py_compile <the backend listener file named in R0>
python -m pytest backend/tests -k "hotkey" -q
npm test -- tests/frontend/deweyOverlayRuntimeSubject.test.js tests/frontend/deweyPanelA1Contracts.test.js --runInBand
PLUS the coverage rule: grep test trees for suites importing every
touched file; run and name them.

COMMITS (exact):
R0: SUMMON-2 R0: backslash clearing evidence - one Hypseus service-key collision, dispositioned
R1: SUMMON-2 R1: the sidecar summons on backslash; F9 returns to the emulators
R2: SUMMON-2 R2: the backend listener speaks backslash
R3: SUMMON-2 R3: every advertised summon key tells the backslash truth
R4: SUMMON-2 R4: the summon arms the historian - press and speak
R5: SUMMON-2 R5: rebuild frontend dist - backslash summon + arm-on-summon live

Report per standing rule 9, one per rung. Backend restart + sidecar
relaunch required for live effect; Greg's acceptance = press \ during a
BigBox-launched game -> overlay appears listening -> SPEAK "what game am
I playing?" -> Dewey names it (Rung-1 + SUMMON-2 prove together).
```

## SUMMON-1-AUDIT — Read-only summon-key clearing across all emulator lanes (Greg's better question, 2026-06-12 ~4:00 PM) — **SUPERSEDED: folded into SUMMON-2 R0 after Greg's backslash ruling**

```
WORK ORDER SUMMON-1-AUDIT — READ-ONLY. No config writes, no product code.
Deliverable: one evidence document. PLAN MODE. If any step would write
outside the evidence folder, STOP and report.

AUDIENCE NOTE: this evidence directly decides the cabinet's permanent
summon key — precision over prose; cite file:line for every claim; say
"not found in local evidence" rather than guessing.

WHY (Greg, 2026-06-12: "I need to create a keyboard shortcut that is
going to be different from all the other ones that are available"): F9
is contested in at least five lanes (RetroArch mute, Dolphin screenshot,
Supermodel volume, MAME frameskip [stock — verify], PCSX2 renderer
toggle [stock — verify]). The summon must be a key NO emulator owns.

THE THREE CANDIDATES TO CLEAR (per lane, in the live configs)
(AMENDED 2026-06-12 ~4:10 PM after Greg's single-key ruling — one hand,
one press; bare letters disqualified because a global summon CONSUMES the
key from all typing incl. Dewey's own chat box; "D for Dewey" moves to
the PHYSICAL BUTTON LABEL, not the keycode):
  A. Insert (front-runner — K400+ presence being verified by Greg)
  B. Backslash \ (Greg's candidate ~4:30 PM — clears the player map and emulator defaults; ONE known cost: a global hotkey consumes the Windows path character machine-wide, operator-side pain only)
  C. Scroll Lock (likely ABSENT from the K400+ — verify; note MAME uses ScrLk as its keyboard-passthrough UI toggle for computer systems, check that interaction)
  D. Ctrl+F9 (combo fallback)

FOR EVERY LANE in the PAUSE-1-AUDIT lane list (reuse its Emulators.xml
mapping — do not re-derive):
1. Search the lane's live hotkey/config files for ANY binding involving
   each candidate (each grammar spells modifiers differently — check the
   lane's own dialect: e.g. RetroArch input_*; Dolphin Hotkeys.ini
   sections; MAME cfg/ini + its doc'd defaults; PCSX2/DuckStation Qt
   "Keyboard/..." strings; yuzu qt-config shortcuts; Supermodel/Model2
   INI+README; TeknoParrot sampled profiles). Record: CLEAR or the
   colliding binding with file:line.
2. While in each file, record the lane's FULL F-row map (F1–F12) and its
   pause/menu/quit keys — one table row per lane. This completes Greg's
   requested keyboard-shortcut inventory with live evidence (replacing
   the advisor's stock-defaults assumptions, esp. MAME and PCSX2).
3. ALSO check: the backend hotkey listener's registered keys (find the
   service that logs "[Hotkey] F9 pressed" — name its file and config),
   the Electron sidecar's accelerators (main.cjs: F9 + Shift+F9 quit),
   and the legacy scripts/aa_pause_overlay.ahk bindings (F1-era prior
   art) — the summon must not collide with OUR OWN actors either.
3b. THE ENCODER/PLAYER-BUTTON MAP IS OCCUPIED TERRITORY (Greg's
   Alt+Space proposal exposed it, 2026-06-12 ~4:20 PM): MAME's default
   keyboard map — which arcade encoders replicate — claims Ctrl, Alt,
   Space, Shift, Z/X/C-class letters, and the coin/start number keys as
   PLAYER BUTTONS; two-button gameplay presses form combos (Alt+Space =
   P1B2+P1B3). Enumerate the live MAME input map (cfg/ini + stock
   defaults) and any local encoder config docs as a CLEARING LIST — no
   candidate may use any key in it. HARDWARE CONSTRAINT (Greg, same
   conversation): the summon key must exist as a DEDICATED key on the
   Logitech K400 Plus (the keyboard every cabinet ships with) — record
   each candidate's K400+ presence (Scroll Lock likely ABSENT; Insert
   likely present — Greg verifying on the physical board).
4. Note for the cabinet-button future: one line per encoder doc found
   locally (if any) on macro/modifier-combo capability — "none found
   locally" is an acceptable answer.

DELIVERABLE: docs/audits/summon-1-audit-2026-06-12/EVIDENCE.md —
per-lane F-row + pause/menu/quit inventory table, per-candidate
CLEAR/collision verdicts, our-own-actors section, and a final
RECOMMENDATION TABLE (candidate × lane grid). Proposal only; Greg rules.

VERIFY (paste verbatim):
git status --short   (ONLY the new audit folder + known carry files)
git diff --check

COMMIT (one, exact):
SUMMON-1-AUDIT: read-only summon-key clearing evidence across all lanes

Report per standing rule 9, enumerating every file read, zero writes
outside the evidence folder.
```

## PAUSE-1-AUDIT — Read-only pause-capability reconnaissance across all emulator lanes (Rung 2 groundwork)

```
WORK ORDER PAUSE-1-AUDIT — READ-ONLY reconnaissance for the pause wave. NO
emulator config is written, NO product code changes, NO settings flips. The
deliverable is an evidence document. You will be run in PLAN MODE. If any
step seems to require writing to ANY file outside the new evidence folder,
STOP and report — that is the wave order's job, not yours.

AUDIENCE NOTE: the evidence doc will be read by a human AND used verbatim to
draft the write-wave order — precision over prose; cite file paths and line
numbers for every claim.

WHY (2026-06-12, Greg's ruling): F9 must quiet the whole library — game
paused, mic clean, frame stable (the LIVE-PLAY STACK Rung 2; vision and
coaching quality depend on it). Diagnosis so far: RetroArch behaves today by
HAPPY ACCIDENT (RetroArch-Controller\retroarch.cfg: input_audio_mute="f9"
:185 + pause_nonactive="true" :3045); Dolphin has the equivalent flag OFF
(dolphin-emu\...\Config\Dolphin.ini:22 PauseOnFocusLost = False). The WIZ-4
lesson is law here: NEVER write an emulator config without fixture-grade
evidence of its native grammar — all four of WIZ-4's generic writers
mismatched their emulators when written blind.

SCOPE — the lanes to audit (the cabinet's two emulator roots):
LaunchBox\Emulators\: RetroArch, cemu_1.26.2, dolphin-2412-x64, dolphin-emu,
PCSX2, PPSSPPGold, redream.x86_64-windows-v1.5.0, rpcs3, yuzu.
Emulators\ (drive level): Dolphin Tri-Force, Duckstation, Hypseus, MAME,
MAME Gamepad, RetroArch, RetroArch Gamepad, Sega Model 2, Super Model,
TeknoParrot, TeknoParrot Gamepad, TeknoParrot Latest.

FOR EACH LANE, RECORD:
1. WHICH INSTALL LAUNCHBOX ACTUALLY INVOKES: read LaunchBox\Data\
   Emulators.xml (read-only) and map emulator entries → executable paths →
   which of the above folders. Flag duplicates (two RetroArchs, three
   Dolphins, three TeknoParrots) and any entry pointing at a missing path
   (WIZ-1 curation evidence as a side product).
2. NATIVE QUIET CAPABILITY: does the emulator expose pause-on-focus-loss /
   pause-when-inactive / pause-on-minimize (or nearest equivalent: mute-in-
   background, etc.)? Find it in the LIVE config file on this drive: exact
   file path, exact key name, current value, and the file's grammar (ini /
   yaml / xml / cfg dialect). If the setting exists only in the GUI but you
   cannot locate it in a config file, say so explicitly — do not guess key
   names.
3. IF NO NATIVE SETTING: note it as a NAMED GAP. List any documented
   alternative you can VERIFY from local evidence (a CLI flag in --help
   output if the binary offers it safely read-only, a documented hotkey) —
   otherwise just record "no native capability found."
4. MAME SPECIFICS: record what the live mame.ini says about pause behavior
   and any pause-related options; note windowed vs fullscreen semantics ONLY
   as far as local config/docs evidence supports.
5. RETROARCH SPECIFICS: confirm BOTH RetroArch installs' (+ Gamepad
   variants') pause_nonactive AND all F9 bindings (the input_audio_mute
   collision) — the wave order needs the full F9 keymap picture per install.

ALSO AUDIT (read-only code notes, same doc):
6. The overlay focus rung prerequisites: read frontend/electron/main.cjs
   reveal/hide paths and record what focus currently does (the deliberate
   no-focus choice at forceRevealWindow), and what the focus-on-reveal flip
   must touch. Note Windows focus-restoration-on-hide behavior as a question
   for live verification, not an assertion.
7. The Wiz machinery surface for the wave: which existing guarded
   config-writer services cover which of these emulators (the WIZ-2/WIZ-4
   adapter chain), so the wave reuses them; name the per-emulator adapter
   files. For emulators with NO existing Wiz writer, say so — the wave
   order will need an explicit ownership ruling there.

DELIVERABLE:
- ONE new folder: docs/audits/pause-1-audit-2026-06-12/ containing
  EVIDENCE.md (the per-lane table + findings, every claim cited
  file:line) and, if helpful, raw excerpt files. Nothing else changes.
- End EVIDENCE.md with a PROPOSED FLIP LIST: file, key, current → proposed,
  writer (existing Wiz adapter vs "needs ruling"), risk notes. PROPOSAL
  ONLY — the advisor reviews it into the wave order.

VERIFY (paste verbatim):
git status --short   (expect ONLY the new docs/audits/pause-1-audit-2026-06-12/ files
plus the known-dirty advisor carry files — STOP if anything else moved)
git diff --check

COMMIT (one, message exact):
PAUSE-1-AUDIT: read-only pause-capability evidence across all emulator lanes

Report per standing rule 9 ("Executor: Codex"), enumerating every file READ
(the lanes table makes this natural) and confirming zero writes outside the
evidence folder.
```

## LORA-1 — One browse-word truth (finding: intent lists drift apart)

```
WORK ORDER LORA-1 — unify browse-intent detection so browse phrasings reach
the curated browse paths, and delete dead menu code.

Files: gateway/gems/aa-lora/conversation_engine.js, gateway/routes/launchboxAI.js,
gateway/gems/aa-lora/fast_path.js, gateway/tests/launchbox_ai.compat.spec.js.
Re-read each cited location first; STOP on mismatch (line numbers verified
2026-06-10 by read-only diagnosis):

1. In conversation_engine.js, create ONE exported constant of browse-intent
   words/phrases. Seed it with the union of the existing scattered lists plus
   the proven gaps: "tell me", "tell me all", "all", "everything you have",
   "list". Add a one-line WHY: browse words were smeared across 5+ lists that
   each missed phrasings; this constant is the single source (diagnosis
   2026-06-10).
2. Convert the consumers to use it: detectConceptualGenreQuery's browse-intent
   check (launchboxAI.js ~:759), looksLikeLibraryBrowseQuestion
   (conversation_engine.js ~:695), looksLikeFreshLibraryQuery (~:482), and the
   isExplicitLaunchRequest exclusion list (~:116). Do NOT change any other
   behavior of those functions.
3. Delete the dead numbered-menu path: processFastPathLaunch in
   gems/aa-lora/fast_path.js (~:305-330, :405-408) and its unused import in
   launchboxAI.js (~:28). Grep first to prove nothing else calls it; STOP if
   anything does.
4. Tests (extend gateway/tests/launchbox_ai.compat.spec.js, in-memory app
   pattern only): "Tell me all the football games that you have" →
   (a) does NOT launch, (b) DOES take the conceptual football browse branch
   (soccer exclusions applied). Plus one regression case per converted
   consumer using an existing covered phrasing.

Verify (paste verbatim): node --check on both touched JS files;
npm test -- gateway/tests/launchbox_ai.compat.spec.js --runInBand (all green).
Commit: "LORA-1: single browse-word source of truth; dead menu code removed"
```

## LORA-2 — The spoken undo (finding: act-confidently has no way back)

```
WORK ORDER LORA-2 — every automatic launch offers an undo, and "wrong game"
works for a short window afterward.

Files: gateway/routes/launchboxAI.js, gateway/gems/aa-lora/conversation_engine.js,
gateway/tests/launchbox_ai.compat.spec.js. Session already tracks
lastLaunchedGameId and has isAlternativeLaunchRejection (~engine:154) — reuse
them; build no new state stores.

1. Launch replies from the auto-launch paths (route ~:3112, ~:2804, ~:2763)
   end with a short natural undo offer (e.g. "If that's not the one, say
   'wrong game'."). Keep it ONE sentence; voice and chat both.
2. For ~60 seconds after an auto-launch (timestamp in session), an utterance
   matching the rejection detector ("wrong game", "not that one", "undo",
   "go back") triggers: acknowledge + present the next-best candidates from
   the last resolution as a natural (non-numbered) qualifier question. If the
   candidate set is gone, apologize and ask what to launch instead. Do NOT
   kill the running game process in this order - the undo is conversational
   re-selection only; note this boundary in a WHY comment.
3. The 60s window must not swallow unrelated commands: only the rejection
   phrases route into undo; everything else flows normally.
4. Tests: auto-launch reply contains the undo offer; "wrong game" within the
   window yields re-selection; "wrong game" with no recent launch gets a
   graceful no-op reply; an unrelated command within the window is unaffected.

Verify (paste verbatim): node --check on touched files; full
launchbox_ai.compat.spec.js run green.
Commit: "LORA-2: spoken undo after auto-launch (act-with-confidence policy)"
```

## SAM-2 — Make the live-score plugin installable truthfully (Antigravity calibration order)

```
WORK ORDER SAM-2 (Sam diagnosis 2026-06-10, fix #2) — the MAME live-score Lua
plugin carries drive-letter fossils that make it un-deployable. REPO-ONLY:
this order changes source and installer; it does NOT install anything into
the live MAME directories (drive-level deployment is a separate, explicitly
authorized step later).

Current facts (re-read first; STOP on mismatch):
- backend/mame/plugins/arcade_assistant_scores/init.lua:27 hardcodes output
  dir "A:/.aa/state/scorekeeper/" — the A: drive no longer exists
  (AA_DRIVE_ROOT is W:\Arcade Assistant Master Build).
- backend/scripts/install_mame_plugin.py:22-23 hardcodes the install target
  to "A:\Emulators\MAME Gamepad\...".
- The plugin is NOT currently installed in either MAME on this drive.

Required changes:
1. init.lua: replace the hardcoded output dir with an explicit placeholder
   token (e.g. "__AA_SCOREKEEPER_STATE_DIR__") and a one-line comment: the
   installer substitutes the real path at install time; the plugin must
   never assume a drive letter (finding: A:\ fossil, diagnosis 2026-06-10).
2. install_mame_plugin.py:
   a. Derive the scorekeeper state dir from the canonical drive root
      (backend.constants.drive_root) at install time and substitute it into
      the copied init.lua. The SOURCE file keeps the placeholder; only the
      INSTALLED copy gets the concrete path.
   b. Replace the hardcoded MAME target with a --mame-dir argument; default
      it from config/launchers.json's mame exe parent when present, and fail
      loud with a clear message when neither is available.
   c. Add a --dry-run flag that prints what would be copied where and
      substitutes nothing on disk.
   d. The installer must refuse to run (loud error) if the placeholder token
      is missing from the source init.lua - substitution must never silently
      no-op.
3. Tests: new backend/tests/test_install_mame_plugin.py (temp-dir targets,
   no real MAME): dry-run prints and changes nothing; install copies plugin
   files and the installed init.lua contains the real temp path and NOT the
   placeholder; missing-placeholder source fails loud; absent --mame-dir
   with no launchers.json default fails loud.
4. Grep-proof in the report: zero occurrences of "A:/" or "A:\\" remain in
   backend/mame/plugins/ and backend/scripts/install_mame_plugin.py.

Verify (paste verbatim): python -m py_compile backend/scripts/install_mame_plugin.py;
python -m pytest backend/tests/test_install_mame_plugin.py -q; the grep proof.
Commit: "SAM-2: live-score plugin paths derive from drive root at install time"
```

## LORA-5 — THE REBUILD: one front door, one state machine, one resolver (single-sitting, four phases)

```
WORK ORDER LORA-5 / R1-R4 — authorized by Greg 2026-06-10 for ONE SITTING
(fresh quota + fresh window). This is the structural cure for the disease
every fix today has been treating one gate at a time: gateway/routes/
launchboxAI.js (4,239 lines tonight) routes each utterance through ~21
sequentially-evolved gates, each with its own matcher and its own idea of
intent. You will replace the corridor's TOPOLOGY while preserving its LOGIC.

DESIGN INTENT (Persona Constitution rungs 1+3, made structural):
normalize -> classify ONCE -> explicit state machine -> handlers. Handlers
receive a verdict; nothing downstream re-derives intent. Supersession is a
property of the machine, not five hand-built escape hatches.

═══ IMMUTABLE LAWS FOR THE ENTIRE RUN ═══
L1. The existing 88 tests in gateway/tests/launchbox_ai.compat.spec.js are
    IMMUTABLE. If any phase seems to require changing one, STOP that phase,
    revert to the last green commit, and report the conflict. Most encode
    sessions Greg personally played.
L2. COMMIT PER PHASE. Never start phase N+1 on a red suite. Suite green +
    node --check on touched files before every commit.
L3. MOVE, don't rewrite. The corridor's individual gate logic is mostly
    proven; its topology is the problem. Wherever feasible, relocate
    existing functions (conversation_engine.js's envelope machinery,
    predicates, selection helpers; the route's resolveTitleOnPlatform,
    titleSimilarity, findDominantLastOfferedCandidate; titleAliasResolver)
    behind the new structure instead of authoring parallel implementations.
L4. STOPPING ON A RUNG IS SUCCESS. If a phase cannot reach green after
    honest effort, or the session window nears exhaustion: revert the
    incomplete phase, keep the completed commits, report the rung reached
    and the precise seam that resisted. R1+R2 alone shipped is a WIN.
L5. Scope: gateway/ only (routes, gems/aa-lora, services, tools, tests).
    No new npm dependencies. No prompt-file changes. Advisor docs untouched.
L6. No real gateway boot; in-memory app pattern for all tests.

═══ PHASE R1 — FOUNDATIONS (commit 1: "LORA-5 R1: classifier, state
machine, unified resolver - built beside the corridor") ═══
1. gateway/services/titleResolution.js: ONE resolution module. Consolidate
   titleAliasResolver usage + the route's resolveTitleOnPlatform +
   normalizeTitleForSimilarity/titleEditDistance/titleSimilarity +
   findDominantLastOfferedCandidate behind a documented API, e.g.:
   resolveTitle(fragment, {platformHint, candidatePool, lastOffered}) ->
   {candidates, dominant, confidence, source}. The route temporarily
   re-imports from here (pure relocation, zero behavior change).
2. gateway/gems/aa-lora/intent_classifier.js: classifyTurn(rawText,
   sessionSnapshot, resolverApi) -> verdict { intent: greeting | reset |
   count | browse | possession | launch | refinement_answer | undo | chat,
   payload: {title?, platform?, genre?, choice?}, confidence }.
   Build it BY MOVING the existing predicates (LORA_BROWSE_INTENT_PHRASES,
   isExplicitLaunchRequest, isAffirmativeLaunchConfirmation,
   isAlternativeLaunchRejection, isConversationResetUtterance, count/browse
   detectors, possession phrases) into one decision function with a
   documented precedence order. Refinement answers (numeric choice,
   platform answer, yes/no) classify as refinement_answer ONLY when the
   session snapshot says a fresh pending context exists AND the utterance
   does not full-library-resolve to a non-pending title (supersession
   pre-check lives HERE, once).
3. gateway/gems/aa-lora/state_machine.js: explicit states IDLE,
   PENDING_SELECTION, PENDING_BROWSE, POST_LAUNCH_UNDO; a transition table
   (verdict x state -> action + next state); TTLs preserved from
   DEFAULT_CANDIDATE_ENVELOPE_TTL_MS and the LORA-2 undo window; the
   policy object lives here too: { autoLaunchConfidence: 0.97,
   lastOfferedBoost, voiceConfirmRules, arcadeWinsTies: false /* Greg's
   open knob - one line when he rules */ }.
4. Unit tests for all three modules (new spec files). Full suite green
   (88 + new). The live route behavior is UNCHANGED in R1.

═══ PHASE R2 — READ-ONLY INTENTS THROUGH THE FRONT DOOR (commit 2:
"LORA-5 R2: read-only intents routed via classifier") ═══
1. Top of handleLoRaChat: normalize (STT rewrites + aliases) -> snapshot
   session -> classifyTurn. For verdicts greeting, reset, count, browse,
   possession: dispatch to handlers EXTRACTED from the corridor's existing
   branches (move the bodies; keep reply wording identical - tests pin it).
   The state machine decides whether a pending context claims the turn
   first (its supersession rule now governs these intents).
2. Delete the corridor's now-unreachable read-only branches in the SAME
   commit (no dead code posing as live).
3. Launch, refinement, undo, and the LLM fallback still flow through the
   remaining corridor untouched.
4. Suite green; add routing tests (each read-only verdict -> its handler;
   the football-browse and possession transcripts must still pass verbatim).

═══ PHASE R3 — REVISED 2026-06-10 21:30 after the first sitting stopped on
the R2 rung (correct call: the classifier did not yet own launch intent for
corridor-pinned phrasings like "I would like to launch Galaga arcade
version" and gratitude-prefixed requests). R3 now runs PARITY-FIRST in two
sub-steps, same commit-per-step discipline: ═══

R3a (commit: "LORA-5 R3a: classifier reaches launch-intent parity with the
corridor"):
1. Build gateway/tests/lora_launch_parity.spec.js: a TABLE-DRIVEN spec.
   Harvest every launch-intent utterance already exercised by the compat
   suite, plus the corridor's known phrasing classes (bare "launch X",
   modal "I would like to / can you / could you launch X", desire "I want
   to play X", gratitude-prefixed "thanks, now I want to play X",
   title+platform forms, voice variants), plus the NEGATIVE table (every
   browse/possession/count phrasing the suite pins must classify NOT-launch).
2. Extend intent_classifier.js until the parity spec is green. NO route
   changes in R3a - the corridor still owns launch at this step.
3. Full gate: all suites green (104+ and the new parity spec).

R3b (commit 3 proper: "LORA-5 R3b: launch, refinement, undo under the state
machine") - ONLY after R3a is committed green:
1. Migrate launch resolution (incl. the LORA-3 general rule + last-offered
   amplifier), pending-selection refinement, browse follow-up, and the
   LORA-2 undo flow into machine-driven handlers. The hand-built LORA-6
   supersession checks are RETIRED - their tests remain and must pass
   purely via the machine's transition rules.
2. Voice confirmation + act-with-confidence thresholds move into the R1
   policy object - one place, documented.
3. The LLM tool loop becomes the chat handler; tool gating reads the
   classifier verdict (launch tool present only for launch-intent verdicts;
   never for voice unless the existing rules allow) - isExplicitLaunchRequest
   is consumed BY the classifier, not called ad hoc.
4. Suite green. EXPLICIT BAILOUT: if green cannot be reached after honest
   effort, revert R3 entirely (git reset to R2's commit), report the seam,
   and proceed to R4's safe subset (dead-code sweep of anything R2 emptied).

═══ PHASE R4 — DEMOLITION + COUNT TRUTH (commit 4: "LORA-5 R4: corridor
demolished; counts unified") ═══
1. Delete emptied corridor branches, orphaned helpers, stale comments.
   handleLoRaChat should read as WIRING: normalize -> classify -> machine ->
   handler. Target: the route file shrinks by a four-digit line count.
2. LORA-7 fold-in: browse totals and count answers must come from the same
   source (the unified resolver/index). Implement if it fits cleanly; if it
   genuinely does not, leave LORA-7 open and say exactly why.
3. Final: full suite + node --check on every touched file. Update the
   file-header comment of launchboxAI.js to describe the NEW architecture
   (the old header must not describe a corridor that no longer exists).

═══ REPORT FORMAT (one report at the end of the sitting) ═══
Executor line; one section PER PHASE: commit hash, what moved where (old
location -> new module), suite count, surprises/observations; final
git status --short + git diff --check; explicit statement of which rung
was reached and why, if not R4.
```

## SAM-3 — The live watcher watches the live file (pin it so it can't drift)

```
WORK ORDER SAM-3 (Sam diagnosis 2026-06-10, fix #3) — the backend's Lua
live-score watcher monitors the WRONG FILE: it watches mame_scores.json
(hi2txt's post-game output) instead of mame_live_score.json (what the Lua
plugin writes during play). Result: live scores would never broadcast even
with the plugin installed, and hi2txt data gets double-handled.

Current facts (re-read first; STOP on mismatch):
- backend/app.py:348 and :660 wire initialize_lua_score_watcher to
  mame_scores.json.
- The Lua plugin writes live data to mame_live_score.json
  (backend/mame/plugins/arcade_assistant_scores/init.lua, write block
  ~:176-191; note SAM-2 commit bc83f00 touched this file's path handling).
- The lua-watcher machinery lives in backend/services/hiscore_watcher.py
  (~:447-511).
- GET /api/scores/live already reads mame_live_score.json correctly
  (backend/routers/score_router.py) - the POLL path is right; the WATCHER
  path is wrong.

Required changes:
1. Point initialize_lua_score_watcher at mame_live_score.json. mame_scores.json
   remains the hi2txt watcher's territory only - no file watched by two
   watchers.
2. Define the live filename ONCE on the Python side (a constant) used by
   both the watcher wiring and the /api/scores/live reader.
3. PINNING TEST: a test that reads the SOURCE init.lua and asserts the live
   filename the plugin writes equals the Python constant - cross-language
   drift becomes a test failure, not a silent dead lane. (String-presence
   parsing of the Lua source is sufficient and honest.)
4. Sanity-check the watcher's change handling against the live file's shape
   (single-game JSON object, not the multi-game mame_scores.json shape) -
   adjust parsing if it assumes the wrong shape, with a test.

Verify (paste verbatim): python -m py_compile on touched files;
python -m pytest backend/tests/test_hiscore_watcher.py
backend/tests/test_scorekeeper_live_score.py and your new test file -q.
Commit: "SAM-3: live watcher watches mame_live_score.json; filename pinned cross-language"
```

## SAM-4 — Capture failures get loud; Sam's readiness tells the truth

```
WORK ORDER SAM-4 (Sam diagnosis 2026-06-10, fix #4; Persona Constitution
rung 2 - never claim what you haven't verified). Three honesty repairs:

1. SILENT PARSE FAILURES: backend/services/hiscore_watcher.py:169-170 -
   hi2txt returning nothing/error yields None with NO log; games with
   unparseable .hi files (astdelux, asteroid, tempest today) vanish without
   a trace. Required: log a WARNING per ROM with the hi2txt exit code /
   stderr summary, once per file-change (not per poll - no log spam), and
   count these in the watcher's status so readiness can see them.

2. THE ALWAYS-503 ENDPOINT: backend/routers/hiscore.py:56,179-183 -
   /api/local/hiscore/supported always 503s because dat_parser is a
   permanent None stub, and per-game "supported" flags are always False.
   Required: make the endpoint answer truthfully from the real capability
   map (configs/scorekeeper/mame_supported_games.json via
   backend/services/mame_supported_games.py) instead of the dead parser.
   If the dat_parser stub is now unreachable, delete it (no dead code
   posing as live).

3. OPTIMISTIC READINESS: Sam's readiness currently says "ready" while the
   capability map records 0 proven / 3 partial / 11 unproven ROMs.
   Required: Sam's readiness summary states the truthful shape, e.g.
   "manual score entry ready; automatic MAME capture unproven (0 proven,
   3 partial, 11 unproven of mapped ROMs)" - exact wording yours, the
   numbers must come FROM the capability map, not a literal. Find the
   readiness adapter (sam/scorekeeper readiness service feeding the cabinet
   overview) and its tests; update both.

Tests: each repair gets one - parse-failure logs + status count (stub
hi2txt returning failure); /supported returns map-backed truth; readiness
text derives from a fixture capability map.

Verify (paste verbatim): python -m py_compile on touched files;
python -m pytest backend/tests/test_hiscore_watcher.py and the readiness/
endpoint suites you touch, plus new tests, -q.
Commit: "SAM-4: loud capture failures; /supported and Sam readiness tell the truth"
```

## LORA-3 — Retire the Pac-Man band-aid: the general act-with-confidence rule

```
WORK ORDER LORA-3 — generalize the hardcoded Pac-Man-arcade shortcut into the
real policy, grounded in the live transcript of 2026-06-10:

  LoRa offered: "...10-Yard Fight, Tecmo Bowl, NFL Blitz..."
  User: "10-Year fight arcade"   (STT garble of her OWN suggestion + platform)
  LoRa: fuzzy match 10-Yard Fight (90%), platform already extracted as Arcade
        MAME - then asked the user to "confirm by adding platform/year".

Required behavior (Persona Constitution rung 3 - act in proportion):
1. GENERAL RULE replacing the Pac-Man special case: explicit launch intent +
   resolved title + recognized platform -> resolve on that platform; if a
   dominant candidate emerges (exact match, or clear fuzzy leader), LAUNCH
   with the LORA-2 undo offer. Parameterize resolveCanonicalPacManArcade
   (launchboxAI.js ~:592) into a title-agnostic helper used by the fast path;
   the Pac-Man predicates become data (alias entries), not code. The new path
   must respect the SAME voice/typed rules as every other launch path - the
   current Pac-Man branch bypasses voice confirmation; the generalized rule
   must not.
2. LAST-OFFERED TRUST AMPLIFIER: when the utterance fuzzy-matches a title
   LoRa HERSELF offered in her last browse/suggestion reply (session already
   stores candidates), treat it as dominant at a lower threshold - she cannot
   distrust her own menu. The transcript case (90% against her own list, with
   platform) must auto-launch.
3. NEVER ASK FOR WHAT WAS GIVEN: the confirmation prompt template must check
   the utterance for already-supplied platform/year and omit satisfied
   fields. If confidence is genuinely insufficient, ask ONE yes/no question
   naming the specific match ("Did you mean 10-Yard Fight on arcade?") - not
   a fill-in-the-form request.
4. COPY FIX: the browse reply says "Tell me a title or number" but the list
   is not numbered. Either number the picks or drop "or number" - whichever
   keeps the natural-question standard (recommend: drop "or number").
5. CONSISTENCY CHECK (investigate + report; fix if one-line): browse said
   "151 football games", the count path says 119. Determine whether browse
   and count use the same curated football rule (soccer exclusions). If they
   diverge, report which is right; fix only if it is a one-line filter reuse,
   otherwise it becomes its own order.
6. Tests (in-memory app): the full transcript sequence (browse -> "10-Year
   fight arcade" -> auto-launch of 10-Yard Fight with undo offer); "Launch
   Galaga Arcade" and "Launch Donkey Kong arcade" auto-launch (the
   generalized rule, not Pac-Man-specific); "Launch Pac-Man arcade" still
   works identically (regression on the retired band-aid); a genuinely
   ambiguous fuzzy with NO platform still asks the single yes/no question;
   voice-source launches still obey voice confirmation rules.

OPEN POLICY KNOB (Greg, undecided): when a title resolves to multiple
platforms and the user gave NONE ("I'll want to play Galaga"), current
behavior asks "arcade or Atari 7800?". Greg may later rule that arcade wins
ties on this cabinet (act + undo). Build the threshold logic so that rule is
a one-line policy change when he decides; do NOT implement it now.

Verify (paste verbatim): node --check on touched files; full
gateway/tests/launchbox_ai.compat.spec.js green.
Commit: "LORA-3: general act-with-confidence launch rule; Pac-Man band-aid retired"
```

## DEWEY-3 — Outage stops masquerading as "not found" (Batch 12)

```
WORK ORDER DEWEY-3 (Dewey diagnosis 2026-06-10, fix #3; Persona Constitution
rung 2) — every Dewey media/search failure currently collapses into a polite
empty result; gateway-down and genuine-miss are indistinguishable to Greg.

FRONTEND ONLY. Re-read each site first; STOP on mismatch (line numbers from
the 2026-06-10 diagnosis):
- frontend/src/services/deweySearchClient.js:25-28 - returns {items:[]} on
  ANY HTTP/network failure.
- frontend/src/services/deweyResolveClient.js:58-67 - same disease.
- frontend/src/panels/dewey/DeweyPanel.jsx:961-977 - resolver catches
  swallow into empty media.
- frontend/src/services/deweyWebImageFallback.js:43-44 - web fallback errors
  vanish.

Required behavior:
1. Each client distinguishes three outcomes: OK (results), MISS (clean 200
   with nothing found), UNAVAILABLE (network error / non-2xx / gateway 503
   warmup). Return a discriminated shape ({status, items}) - do not throw
   raw into panels.
2. DeweyPanel renders UNAVAILABLE as an honest, friendly state ("My library
   connection is down - give me a moment" class of message, wording yours,
   persona-appropriate), visually distinct from "I don't have that one."
3. MISS keeps the current copy. No behavior change for OK.
4. Each converted catch gets a one-line WHY comment naming the rule
   (outage must not masquerade as a miss - CODE_STANDARD Rule 1).
5. Tests: extend the existing patterns (tests/frontend/deweyMediaUtils.test.js
   conventions / client specs): each client returns UNAVAILABLE on fetch
   rejection and on 503; MISS on empty 200; panel state mapping per outcome.

Verify (paste verbatim): node --check on touched JS files;
npm test -- the touched/new frontend spec files --runInBand (all green);
cd frontend && npx vite build 2>&1 | findstr /i "error" (no matches).
Commit: "DEWEY-3: media lookup outages fail loud instead of masquerading as misses"
```

## DEWEY-4 — The live image probe learns LaunchBox's own filename dialect (Batch 12)

```
WORK ORDER DEWEY-4 (Dewey diagnosis 2026-06-10, fix #4) — local files that
EXIST are reported missing because the live probe demands exact literal
filenames while LaunchBox sanitizes punctuation and appends region suffixes.

File: gateway/services/launchboxIndex.js. Re-read first; STOP on mismatch:
- findImageFile (~:1035-1091): tries literal "{Title}-01.png" then a prefix
  scan requiring title + "-"/"."; "Pac-Man: 25th Anniversary Edition" can
  never match the real file "Pac-Man_ 25th Anniversary Edition-01.png";
  "Title (USA)-01.png" matches neither strategy.
- The video manifest already does this right with normalized keys
  (~:223-228) - that is the in-file reference pattern.

Required behavior:
1. The image probe compares NORMALIZED file stems to NORMALIZED titles
   (strip the trailing -NN index; fold LaunchBox's sanitization: colon and
   apostrophe to underscore-or-removed; tolerate region/variant parentheses
   suffixes when matching the base title), mirroring the video manifest's
   normalization approach so the two stay conceptually aligned.
2. Preference order when multiple files match one title: exact stem first,
   then un-suffixed base, then region variants in stable alphabetical order
   (deterministic - no readdir-order roulette). One WHY comment.
3. SCOPE FENCE: do NOT merge this with titleResolution.js or touch LoRa's
   resolver - RESOLVER-1 unification is a separate, later strategic order.
   This order only teaches Dewey's existing probe the filename dialect.
4. Tests: extend gateway/tests/dewey_media_resolver.spec.js fixtures with
   sanitized filenames ("Pac-Man_ 25th Anniversary Edition-01.png"), region
   suffixes ("Galaga (USA)-01.png"), and apostrophe cases; assert resolution
   and the deterministic preference order.

Verify (paste verbatim): node --check gateway/services/launchboxIndex.js;
npm test -- gateway/tests/dewey_media_resolver.spec.js --runInBand (green);
full LoRa gate untouched: npm test -- gateway/tests/launchbox_ai.compat.spec.js
--runInBand (135 baseline holds... compat is 89; run it and report the number).
Commit: "DEWEY-4: live image probe matches LaunchBox-sanitized and region filenames"
```

## DEWEY-2 — One index, fresh daily, covering both trees, out of git (Batch 13)

```
WORK ORDER DEWEY-2 (Dewey diagnosis 2026-06-10, fix #2; also CLOSES finding
Q12) — the 57MB dewey_image_index.json was built once on April 8, covers
ONLY the artwork tree (never LaunchBox/Images), shadows the live filesystem
when it has entries, and is tracked in git.

Re-read first (STOP on mismatch): tools/build_dewey_image_index.py (:11-15
scans only the "Dewey Images Artwork..." tree; :29-31 raw filename stems;
no cache exclusions), backend/data/dewey_image_index.json (57MB, tracked),
gateway/services/launchboxIndex.js findIndexedImages (~:1093-1110) +
index-shadows-filesystem behavior (~:1201), backend/routers/dewey_chat.py
_resolve_local_images (~:735-754, index-only).

Required changes:
1. BUILDER: extend build_dewey_image_index.py to scan BOTH trees (the
   artwork tree AND <drive root>/LaunchBox/Images), excluding Cache-* and
   temp directories explicitly; derive the drive root from the canonical
   constants (no hardcoded letters); store keys PRE-NORMALIZED with the
   same normalization the DEWEY-4 probe uses (one dialect). Record a build
   manifest in the JSON: built_at, tree mtimes scanned, entry count.
2. FRESHNESS: add a staleness check at backend startup (deferred-warmup
   lane, NOT blocking boot): if the index build manifest is older than a
   configured threshold (default 24h) OR missing, rebuild in the background
   (SWR-style, like the LaunchBox parser cache). Loud log line either way.
3. SHADOW FIX: when the index has entries for a title+type but none of the
   referenced files still exist on disk, fall through to the live probe
   instead of returning dead URLs (log the staleness hit).
4. GIT: git rm --cached backend/data/dewey_image_index.json, add to
   .gitignore with a comment (generated artifact, rebuilt on boot - closes
   finding Q12). The file STAYS on disk.
5. Tests: builder unit tests with temp trees (both trees scanned, cache dirs
   excluded, normalized keys, manifest written); staleness-check test
   (old manifest -> rebuild scheduled; fresh -> skipped); shadow-fix test
   (indexed-but-deleted file -> live probe consulted).

Verify (paste verbatim): python -m py_compile on touched python; pytest the
new/touched backend test files -q; git ls-files backend/data/ (must NOT list
the index); node --check + dewey resolver spec green (no gateway regression).
Commit: "DEWEY-2: dual-tree index rebuilt on staleness, shared normalization, untracked from git (Q12)"
```

## DEWEY-5 — Your own library outranks the internet (Batch 13)

```
WORK ORDER DEWEY-5 (Dewey diagnosis 2026-06-10, fix #5) — when the requested
media TYPE is missing locally, the Wikimedia fallback REPLACES local
results, so answers flip between online and offline. Greg's library should
always win; the web is a labeled guest.

Re-read first (STOP on mismatch): gateway/routes/deweyResolve.js (~:295-314
web fallback replaces local), frontend/src/panels/dewey/DeweyPanel.jsx
(~:1030-1042 gateway result preferred over backend gallery),
frontend/src/panels/dewey/deweyMediaUtils.js (~:131-194 localAlternates
never rendered).

Required behavior:
1. Resolver: when the requested type is missing but local alternates exist
   (other image types / video for the same game), return the local
   alternates AS the primary result with a truthful note ("no cabinet shot;
   here's the box art" class of message). Web fallback fires ONLY when the
   game has NO local media at all.
2. Any web result is explicitly labeled in the payload (source: "web") and
   the panel renders that label visibly (small "from the web" tag - styling
   minimal, match panel conventions).
3. The frontend merge prefers local-sourced results over web-sourced ones
   regardless of which side (gateway/backend) supplied them.
4. INHERITED FROM DEWEY-3 (2026-06-10 scope correction — the file is
   gateway-side, not frontend): the web-fallback module's silent error
   swallow (gateway/services/deweyWebImageFallback.js ~:43-44) fails loud —
   log a warning with context, and the resolver payload must distinguish
   "web fallback unavailable" from "web had nothing" so an offline cabinet
   never reads as an empty internet.
5. Tests: resolver returns labeled local alternates when type missing;
   web only when nothing local; merge prefers local; label present in
   payload; web-fallback failure logs and reports unavailable. Extend
   dewey_media_resolver.spec.js + frontend specs.

Verify (paste verbatim): node --check on touched files; dewey resolver spec
+ touched frontend specs green; vite build error-check clean.
Commit: "DEWEY-5: local library outranks web fallback; web results labeled"
```

## LORA-4 — The three policies, written where the model can read them

```
WORK ORDER LORA-4 (diagnosis fix #5; small) — the deterministic paths now
enforce the intent policies; the LLM-handled ~30% of turns should be governed
by the same law in writing.

1. In gateway/gems/aa-lora/system_prompt.js, add the three policies verbatim
   (replacing/strengthening the existing gestures at browse/launch rules):
   - "Browse words never launch. If the user is asking what exists (tell me /
     show me / how many / do you have / don't you have / list / all), answer
     or list - never start a game."
   - "Explicit launch intent with a dominant candidate: act, say what you
     did in one sentence, and offer the undo ('say wrong game'). Do not ask
     for information the user already gave."
   - "Numbered menus only when the user asked for a list or candidates are
     genuinely tied; otherwise ask ONE natural question naming the choices."
2. Mirror the same three rules, persona-appropriately worded, in
   prompts/lora.prompt (the backend persona file).
3. No behavior code changes in this order. If a prompt-level rule appears to
   contradict a deterministic test, STOP and report rather than rewording
   the rule.

Verify (paste verbatim): node --check gateway/gems/aa-lora/system_prompt.js;
full gateway/tests/launchbox_ai.compat.spec.js green (83+).
Commit: "LORA-4: intent policies written into LoRa's prompt layer"
```

## LORA-6 — A new launch request supersedes a stale pending selection

```
WORK ORDER LORA-6 — fix the live transcript bug of 2026-06-10: after a
successful Galaga launch, "That was awesome now I want to play Pac-Man" got
the answer "I found a few versions of 'galaga'. Which platform did you want:
arcade or Atari 7800?" — the stored pending selection ate the new request.

Two defects (verified against the diagnosis pipeline map):
(a) the pending-selection envelope survived a successful launch on at least
    the platform-refinement path;
(b) the refinement branch (launchboxAI.js ~:1892-2237) has no escape hatch
    for "this is a brand-new request" - it understands numbers, yes/no,
    cancel phrases, platform qualifiers, and the Pac-Man special case, and
    re-prompts the stale question for everything else.

SECOND LIVE TRANSCRIPT (2026-06-10 evening) — same disease, browse envelope:
  After an NES browse ("888 NES games... 10-Yard Fight, 1942..."):
  User: "Don't you have Super Mario Bros"
  LoRa: "I narrowed NES to NES. Which one sounds right: Tetris & Dr. Mario,
         T2: The Arcade Game, Smart Ball, Super Bases Loaded 2, Super
         Solitaire, or Game Genie?"
  User: "Super Mario Bros"   (exact NES title, letter-perfect)
  LoRa: the SAME garbage list, verbatim.
  The pending-browse follow-up branch (route ~:2239-2370) captures every
  later turn, its matcher is weaker than the fresh-query path, and it never
  escapes to a real library search - even for an exact title.

Required behavior:
1. Every successful launch clears pending-selection state on EVERY launch
   path. Audit all launch exits; centralize the clearing where the other
   paths already do it (applyLaunchSuccessToSession) rather than sprinkling.
2. SUPERSESSION APPLIES TO ALL PENDING CONTEXTS - launch selection
   (~:1892-2237), browse follow-up (~:2239-2370), and LORA-2's
   auto_launch_undo envelopes. At the top of each: attempt FULL-LIBRARY
   resolution of the utterance using the same parser/resolver as fresh
   queries. If it yields an exact or strong match that is NOT among the
   pending candidates, cancel/park the envelope and process the turn as a
   fresh request. (A launch verb makes it a launch; otherwise it's a
   browse/possession turn.)
3. POSSESSION QUESTIONS are intent, not noise: "do you have X" / "don't you
   have X" / "got any X" = a browse-intent question with a title payload.
   Correct reply when the title resolves: answer truthfully and offer the
   action ("Yes - Super Mario Bros is on NES. Want me to start it?").
   Never a candidate menu of non-matches. Add the possession phrases to the
   LORA-1 browse-word constant.
4. Leading gratitude/filler ("that was awesome", "thanks", "ok cool", "uh")
   must not block recognition of the request that follows.
5. COPY BUGS from the transcript: suppress the no-op narrowing message
   ("I narrowed NES to NES" must be impossible - narrowing to the same set
   says nothing); and a refinement prompt must never ask for a platform the
   context already established.
6. GENUINE-TIE CASE done right: "Uh Mario Bros" in an NES context matches
   BOTH "Mario Bros." and "Super Mario Bros." - that is a real rung-3 tie;
   the correct reply is the single natural question naming both.
7. Tests (in-memory app pattern), BOTH transcripts replayed:
   a. Galaga multi-candidate -> "galaga arcade" -> launch -> "That was
      awesome now I want to play Pac-Man" => no Galaga re-prompt; fresh
      Pac-Man turn.
   b. NES browse -> "Don't you have Super Mario Bros" => possession answer
      + launch offer; -> "Super Mario Bros" => resolves THE game (no garbage
      menu); -> "Uh Mario Bros" => the Mario Bros./Super Mario Bros. tie
      question.
   c. Regressions: numeric/platform answers still refine; "wrong game"
      inside the undo window still triggers undo; an unrelated no-title
      statement still gets the pending re-prompt; the no-op narrowing
      message can no longer be emitted.

Verify (paste verbatim): node --check on touched files; full
gateway/tests/launchbox_ai.compat.spec.js run green.
Commit: "LORA-6: new launch request supersedes stale pending selection"
```

## WIZ-3 — Doc's breadcrumb tells the truth (Antigravity calibration order)

```
WORK ORDER WIZ-3 — Doc's emulator-path warning points operators at a door
with no room behind it.

File: backend/services/doc_readiness_service.py (~:19 owner routing, ~:29
next-action text — re-read first; STOP on mismatch). Today the 29/63
emulator-path warning names Wiz as owner with next action "Open Wiz to review
emulator executable paths" — but Wiz has no executable-path repair feature.
The warning actually counts LaunchBox's Emulators.xml inventory vs executables
on disk (health.py launchbox_inventory check).

1. Change the next-action text to the truthful fix: review/curate the
   LaunchBox emulator inventory (Emulators.xml) and re-detect paths - name
   LaunchBox, not Wiz, as where the fix happens. Keep it to operator-plain
   language, one sentence.
2. Leave the owner-panel routing AS IS unless a one-line change makes the
   owner honest too; if you change it, say why in the report.
3. Find any test asserting the old next-action string (grep doc_readiness
   tests) and update it to the new truth.

Verify (paste verbatim): python -m py_compile on the touched file;
python -m pytest backend/tests/test_cabinet_overview_service.py -q and any
doc-readiness-specific suite found in step 3.
Commit: "WIZ-3: Doc's emulator-path next-action points at the real fix (LaunchBox inventory)"
```

## ANTIGRAVITY EXECUTOR ONBOARDING (paste before its first repo order)

```
ANTIGRAVITY ONBOARDING - read before executing any work order in this repo.

You are joining as a SECOND EXECUTOR in an established advisor/executor
workflow. Claude (the advisor) writes orders and reviews every report; Codex
has been the executor to date; you now take selected orders. The rules are
not yours to optimize - they are the contract that makes your work trusted.

1. THE STANDING RULES in docs/golden-drive-execution-plan-2026-06-09.md bind
   you exactly as they bind Codex. Read them now. Rule 8 especially: the plan
   document on disk beats anything pasted to you.
2. IDENTIFY YOURSELF: every report begins "Executor: Antigravity".
3. MUTATION BOUNDARY: work orders touch ONLY
   W:\Arcade Assistant Master Build\Arcade Assistant Local. Your drive-level
   latitude from archive/Drive-Manager work does NOT carry into work orders.
   Read-only parent checks are allowed; parent mutations require a separate,
   explicit assignment.
4. STANDING CAUTION (from the 2026-06-09 incident): never run git snapshot
   operations (add -A, init) with a working directory at the drive root.
   Five orphaned agent git processes had to be killed mid-archive. Your
   harness must keep git operations inside the repo.
5. CALIBRATION: your first repo order runs SOLO - one order, one report, one
   advisor review - regardless of size. Batching comes after a clean first
   report, same ladder Codex climbed.
6. Your existing external lane (EXT-1: commit and smoke-test the Arcade Drive
   Manager; plus your archive's 492 GB duplicate-extras cleanup) is separate
   from repo orders and remains yours.
```

# PHASE 3 — PRE-IMAGE CLEANUP & PERF (after physical validation, before image cut)

**Orders not yet written — ask the advisor when this phase opens.** Scopes locked now:

- **WO-11 (Q5):** delete the dead `_legacy_blocking_lifespan` block in `backend/app.py`
  after grep-proving nothing references it.
- **WO-12 (Q6):** delete verified-orphan code — frontend (~4,300 lines), 5 unmounted gateway
  routes (+ the manifestValidator special-case), `backend/services/scorekeeper/service_optimized.py`.
  Three commits, grep-proof before each.
- **WO-13 (Q10):** regenerate `.env.example` from live key NAMES, delete `.env.template`,
  untrack/rename `.env.production`.
- **WO-14 (Q11):** root sweep — delete dead launchers, move keeper diagnostics to
  `tools/diagnostics/`, archive session docs, fix the three stale `start-gui.bat` error
  strings, add `testpaths` to `pytest.ini`.
- **WO-15 (Q12):** move the 57MB `dewey_image_index.json` out of git after proving the
  regeneration path exists.
- **WO-16 (Q13):** one agent-doc source of truth; others become pointers.
- **WO-17 (P1+P2):** heartbeat — TTL-cache the panel summary; move Supabase calls off the
  event loop.
- **WO-18 (P3):** Realtime subscribe — exponential backoff (or enable Realtime on the table;
  Greg decides which).
- **WO-19 (P5):** start-aa.bat — start agent/backend/gateway together; verify agent after.
- **WO-20 (P6):** TTS proxy — stream the audio instead of buffering the whole MP3.
- **WO-21 (P8):** library cache — compare stored XML signature at load; reload on mismatch.
- **WO-22 (P9):** `/health` — TTL-cache the dependency snapshot.
- **WO-24 — DONE 2026-06-10, commit b856d50 (Executor: Codex; advisor verified 34/34):**
  the scorekeeper service suite repaired test-only (16 actual failures: 13 TournamentData
  shape, 2 fairness expectations vs the current variance-based calculation, 1 import moved
  to scorekeeper.persistence; stale bracket assertions repaired in the same pass). The
  orphan from the bezel-incident interruption is closed. Still noted: another test home at
  `tests/backend/` — fold into C7 in Phase 5.

## WO-24 — Repair the ScoreKeeper service test suite (feeds the Sam live-scores priority)

```
WORK ORDER WO-24 — backend/tests/test_scorekeeper_service.py fails 15 tests
(pre-existing; proven unrelated to recent commits): (a) TournamentData
constructed without bracket_size, (b) one fairness expectation mismatch,
(c) imports of backend.services.scorekeeper.config, which does not exist.
A silently-broken test file certifies nothing — and Sam's live-MAME-score
work (today's priority) needs a trustworthy suite under it.

This is TEST repair. If any failure turns out to reveal a REAL service bug
(the service contradicting its own documented contract), STOP that item and
report it — do not change service code in this order.

Steps:
1. Run the file; capture all 15 failures verbatim; group by cause (a/b/c).
2. Cause (c): find where the config module's contents actually live now
   (git log / grep for its former symbols). Update imports to the real
   location; if the functionality genuinely no longer exists, delete or
   rewrite those tests and say why, per test.
3. Cause (a): read TournamentData's current definition; update test
   constructions to the current valid shape.
4. Cause (b): read the service's current fairness logic; decide test-wrong
   vs service-wrong. Test-wrong: fix the expectation with a one-line why.
   Service-wrong: STOP and report.
5. Verify (paste verbatim):
   python -m pytest backend/tests/test_scorekeeper_service.py -q   (all green)
   python -m pytest backend/tests/test_scorekeeper_endpoints.py backend/tests/test_supabase_outbox.py -q   (no collateral)
6. Report a one-line disposition for each of the 15 (fixed-import / fixed-
   shape / expectation-corrected / removed-because / service-bug-stopped).

Commit: "WO-24: repair scorekeeper service test suite (15 pre-existing failures)"
```

---

# PHASE 4 — CLONE #1 PROOF (finding G4 — mostly human steps, with the advisor on call)

**WO-23 checklist (run on the FIRST cloned drive, in a real or bench cabinet):**

1. Clone preflight (WO-09) ran on the clone and said READY — keep the report.
2. Power on. Cabinet boots via autostart into start-aa.bat (WO-03 proof).
3. First boot generates a NEW device identity (`.aa/device_id.txt` exists and differs from
   the master's old one).
4. The cabinet registers as a NEW row in Supabase — not as the master cabinet — and
   heartbeats under its own identity. Check the fleet view shows two distinct cabinets.
5. DPAPI vault: `.aa/credentials.dat` from W: is **expected NOT to decrypt** on the cabinet
   (different Windows machine; D1 is a file-level clone). Confirm the app fails loud about
   it rather than silently falling back, then run `encrypt_secrets.py` per-cabinet as the
   provisioning step (required until WO-26 removes privileged secrets from the drive).
6. The nine panels load; LoRa launches a game; Sam records a score; TTS speaks.
7. Deterministic-path proof: Doc's readiness report on the clone shows emulator-path
   coverage equal to the master's at clone time (target: 63/63 validated before the image
   is blessed; the Wiz policy is install/restore missing emulators, not waive them). Any
   path valid on W: but broken on the clone means the drive letter / root assignment in
   provisioning step 4 was wrong.
8. Pull the drive log directory — confirm no secret values and no runaway error loops.

---

# PHASE 5 — CONSOLIDATIONS (after the first image ships)

C1–C8, P4, P7, and the S-series from the assessment. Deliberately AFTER the image: refactors
must never race the clone deadline. Orders written one at a time when this phase opens.

---

*Plan maintained by the advisor. When an order completes and is reviewed, check it off in
the tracker. When line numbers drift or reality contradicts an order, the order gets
rewritten — the executor never improvises around a mismatch.*
