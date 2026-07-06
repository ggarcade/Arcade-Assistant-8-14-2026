# Backend Startup Audit — Findings

**Date:** 2026-06-13. **Branch:** chore/golden-prep-2026-06. **HEAD:** 5ea1737 (SAM-EXTRACT R4).
**Scope:** evidence-only investigation of the Arcade Assistant backend startup sequence. **No code, config, or database was changed. No commits.** The "G&G Arcade Website" was not accessed.
**Method:** read the real startup code (`backend/app.py`, `backend/startup_manager.py`, the router and service modules each startup step calls), plus the empirical timing log the backend writes to itself and the on-disk cache fingerprints. Six subsystem deep-reads, then independent advisor verification of the load-bearing numbers.

---

## The short version (read this first)

The backend startup is **already engineered the right way.** It does not make the user wait while it boots. The server answers its first web request in about **three-tenths of a second**, and all the heavy work — parsing the game library, indexing the artwork — is pushed into the background and cached so the next boot is fast.

What the owner is seeing ("open a panel, nothing's ready") is **not a broken backend.** It's two honest gaps:

1. **The front door opens before the background warm-up finishes.** The web page loads instantly, but the game library and Dewey's media may still be warming up behind it. The backend already publishes a "ready" signal; the UI just doesn't wait for it.
2. **A few steps on the "ready" path are slower than they need to be** — chiefly a full scan of the artwork/video folders on the W: drive that runs on *every* startup, even when nothing changed.

So the answer to "gate the door, or make it faster, or both" is: **primarily gate the door** (low risk, the signal already exists), and **optionally** clean up two or three specific slow steps later (a separate, careful job). Do not "optimize" the big items — the library parse and media rebuild are already deferred and cached, and meddling with them adds risk for no real gain.

The single best thing to measure first is the **Dewey media-folder scan that runs on every boot.** It is the prime suspect for the occasional multi-minute "stuck" feeling, and it is the one slow step that is both large and unnecessary on a normal warm start.

---

## 1. Startup Inventory

The backend starts in three layers. Think of it like a restaurant: the doors open immediately (layer 0), the kitchen does a quick check (layer 1), and the prep cooks keep working in the back after the doors are already open (layer 2). The "OPEN" sign — the backend's `ready` flag — only flips on after the prep work that's wired into the critical path finishes.

### Layer 0 — Doors open (instant, ~0 ms)
The lifespan handler (`backend/app.py:1041`) sets up the readiness flags and kicks off the warm-up as a *background* task, then immediately lets the web server start answering requests (`app.py:1048-1052`). Two singletons are built when the code first loads: the LED hardware controller (in safe/virtual mode by default — see below) and the Supabase client object (no network call, just reads settings).

### Layer 1 — Quick kitchen check (~0.27 seconds, measured)
The backend writes its own timing log to `.aa/logs/startup-times.jsonl`. Every recent boot shows this layer taking **0.26–0.30 seconds.** It is: a quarter-second deliberate pause to let the network sockets settle (`app.py:969`), a check that a configuration file is valid (`app.py:977`), reading a few settings (`app.py:980`), and loading small JSON state files plus creating folders (`app.py:984`). All local, all fast.

> **Important measurement caveat:** that 0.27-second number is written *before* the background prep work runs (`app.py:990` vs `:992`). **It does not include the prep work in Layer 2, which is where the real wait lives.** The console line "Backend fully ready in X s" has the true total; the JSON log does not.

### Layer 2 — Prep cooks in the back (the real wait)
After the quick check, the warm-up *waits on* a chain of about eleven services (`app.py:880-906`) before flipping the `ready` flag. **The critical distinction is which of these block "ready" and which run fully in the background.**

The table below is the heart of this audit. "Blocks READY?" is the column that matters: a *Yes* means the cabinet's `ready` flag waits for it; a *No (background)* means it keeps warming up *after* the cabinet already reports ready.

| Startup step | What it actually does | Where | Rough cost | Blocks READY? | If it fails |
|---|---|---|---|---|---|
| 1-second settle pause | Deliberate wait so the web server can answer health checks before prep starts | app.py:887 | ~1.0 s fixed | **Yes** | n/a |
| ScoreKeeper services | Creates local score/leaderboard files (no network) | app.py:635, called :895 | fast | **Yes** | logged, continues |
| **LaunchBox library parse + prewarm** | Reads ~47 game-data XML files (~48 MB, ~9,889 games), matches artwork, builds a search index | app.py:702, services/launchbox_parser.py | **Cold: ~362 s (recorded). Warm: ~2–5 s** | **No (background threads)** | falls back to cached/mock data |
| Blinky LED pattern preload | Parses the game XMLs again to map games → light patterns | app.py:736, services/blinky/resolver.py | ~2–10 s on the cabinet | **No (background)** | uses generic patterns |
| Hotkey listener | Registers the keyboard "summon" key — **off by default** | app.py:754, routers/hotkey.py:247 | fast / skipped | Yes (trivial) | logged, continues |
| LaunchBox auto-revalidate | Watches game files for changes — **disabled** | app.py:786 | none (off) | No | n/a |
| **Plugin preflight** | Asks the separate LaunchBox plugin program (on localhost) if it's alive | app.py:795, called :900 | **up to ~6 s if the plugin is closed** (retries with backoff) | **Yes** | marks plugin unavailable |
| **Cabinet registration** | Records this cabinet in the Supabase fleet database | app.py:828, services/cabinet_registration.py | **3–10+ network round-trips, no time limit** | **Yes** | logged, continues |
| **Dewey media-index check** | *Decides* whether the artwork index is stale by scanning the W: media folders | app.py:902, services/dewey_image_index_maintenance.py | **scans ~252,000+ files every boot — see below** | **Yes (the check)** | logged, continues |
| Dewey index *rebuild* | If stale, re-scans everything and writes a 119 MB index file | same module | **minutes (cold)** | **No (background)** | index stays stale |
| Panel-config live sync | Opens a live Supabase connection to catch settings changes | app.py:856, called :903 | fast (connect is on a side thread) | No (background) | uses last-known settings |
| Dewey trivia scheduler | Starts the background trivia refresh timer | app.py:236, called :906 | fast | No (background) | serves existing trivia |

**Hardware detection at startup: there is none.** This is worth stating plainly because it's a common assumption. No USB scan, no LED-Wiz/PacDrive probe, no light-gun probe, no game-controller enumeration happens at boot. All of that is done lazily, only when a hardware panel is opened (`services/usb_detector.py`, `services/gamepad_detector.py`). The one hardware-touching path — LED device enumeration — is **disabled by default** (`AA_DISABLE_NATIVE_LED=1`, `services/led_hardware.py:60`), running a safe virtual device instead, specifically because real USB-HID enumeration has a documented hang risk.

---

## 2. Dependency Graph — what waits on what

There are really only two chains that matter: the chain that holds up the `ready` flag, and the work that runs free in the background.

### The "READY" critical path (these run in order, and the flag waits for all of them)
In sequence: doors open → a 0.25-second pause → config check → read settings → load state files → a 1-second pause → ScoreKeeper files → **plugin preflight (up to ~6 seconds if the plugin is closed)** → **cabinet registration (3–10+ Supabase round-trips, no time limit)** → **Dewey media-folder staleness scan (~252,000+ files on W:)** → the READY flag flips ON.

The fixed pauses add ~1.25 seconds. The local steps add a fraction of a second. **The three variable, potentially slow steps on this path are: plugin preflight, cabinet registration, and the Dewey media-folder scan.** Everything heavy that you'd *expect* to be slow — the library parse, the artwork rebuild — is deliberately **not** on this path.

### Runs free in the background (does NOT hold up READY)
The LaunchBox library parse, the Blinky pattern preload, the Dewey index rebuild, the heartbeat loop, the live panel-config sync, and trivia generation all run on their own threads/tasks. They keep warming up after the cabinet reports ready. **This is the correct design** — and it's also why a panel can look empty right after "ready": its data source may still be warming.

### Hard ordering requirements (genuinely required)
- **Settings/state must load before anything uses them.** The drive location is established in Layer 1 and consumed everywhere after; this ordering is real and correct.
- **Cabinet registration must run before the heartbeat starts.** Registration sets the cabinet's identity (an environment value) that the heartbeat reads. The code honors this (`app.py:834` before `:848`).

### Hidden dependencies (the data-flow couplings, not obvious from reading order)
- **"Ready" does not mean "all services succeeded."** Every background service swallows its own failures (logs a warning and continues). So the cabinet can report `ready` while, say, cabinet registration silently failed. Those failures land in a separate field (`startup_errors`) exposed by the detailed health endpoint, not in the top-level `ready` flag. This is a deliberate choice — a Supabase outage must never stop the cabinet from serving — but it means *ready is necessary but not sufficient* for full health.
- **The library XML is parsed in two unrelated places** — once for the game list, once for LED patterns. Both are background, so it's duplicated work, not a blocker.
- **The warm fast-path only exists if the cabinet is "on a drive."** The library cache and image cache are only written when a runtime drive check passes; in an environment where that check fails, every boot would be a cold parse.

### What's genuinely independent (could, in principle, run side-by-side)
On the critical path, the plugin preflight, cabinet registration, and Dewey staleness scan **do not depend on each other's results.** They currently run one after another. They are the candidates for "run at the same time" — with the caveats in the risk section below.

---

## 3. Risk Assessment

### Parallelization — running the independent "ready"-path steps at the same time
- **Race conditions:** the three independent steps (plugin probe, cabinet registration, Dewey scan) touch different systems (a localhost program, Supabase, the filesystem), so running them together is *relatively* safe. **But** there is a real shared-resource trap: cabinet registration writes the cabinet's identity that the heartbeat (and other services) later read. As long as registration still completes before the heartbeat starts, parallelizing the *other* two around it is low-risk. Parallelizing registration *itself* with things that read its identity would be a genuine race.
- **How hard to detect:** these bugs are the nasty kind — intermittent, timing-dependent, and they'd only show on certain machines or under certain Supabase latencies. Hard to reproduce, hard to trust.
- **Honest verdict:** there's a modest, real win here (shave the plugin-preflight and Dewey-scan time by overlapping them), but it is *not* zero-risk, and the bigger win (the readiness gate) makes it mostly unnecessary.

### Lazy loading — deferring work to first use
- The backend **already does this** for the biggest item: the game library is explicitly "deferred to lazy load on first request" and prewarmed in the background. Hardware detection is also already lazy.
- **The trap with lazy loading is moving the wait, not removing it:** if the library prewarm were turned off, the *first user* to open the LoRa panel would pay the full cold-parse cost (potentially minutes) inside their request. The current design avoids exactly that by prewarming in the background. Recommendation: **do not make anything *more* lazy** — that would transfer latency onto a real user.
- **Empty-data risk:** during the deferred warm-up, panels can show empty/partial data (no games yet, missing artwork). This is the visible symptom the owner reported, and it's a UI-honesty problem (show "still loading"), not a data-correctness bug.

### Caching — pre-computing expensive results
- **Caching already exists and is doing its job.** The library parse persists a 22.76 MB cache (valid for 7 days) plus a 14.49 MB search-vector cache and a 5.13 MB image cache. The Dewey media index persists a 119 MB index file. A warm boot loads these instead of recomputing — turning a ~362-second parse into ~2–5 seconds.
- **Invalidation is the risk, and it's already partly mishandled.** The Dewey index decides "is my cache stale?" by **walking the entire media tree on every boot** (~252,000+ files on the W: drive) — that staleness *check itself* is expensive, and it runs even when the cache is fresh and only minutes old. That is the clearest example in the whole startup of "the cache check costs more than it should."
- **Stale-data risk:** the library cache has a 7-day age limit and a file-change detector (currently off). If game files change and nothing forces a refresh, the cabinet can serve a slightly stale library until the cache ages out. Acceptable for an appliance, worth knowing.

### Deferral — running non-critical services after "core ready"
- Most of this is **already deferred correctly.** The question is whether some steps *currently on the ready path* could move *off* it.
- **Safe to consider moving off the ready path:** the plugin preflight (it only fills in a diagnostic field — the plugin is rediscovered lazily anyway) and the Dewey staleness scan (the rebuild is already background; only the *decision* blocks). Moving these off the path would make `ready` flip sooner with no loss of function.
- **Must stay on the ready path / stay loud:** nothing here is truly critical *to serving*, but cabinet registration failing silently means the fleet dashboard quietly loses this cabinet. That's a "fail-loud" concern (the system's own coding standard, Rule 1): the failure is logged but not surfaced prominently.

### Two honesty notes found along the way (the cabinet's own standard, Rule 2: "the code must not lie")
- The library parser's own comments claim it parses "in under 3 seconds for 14,000 games." The cabinet's recorded cold parse was **362 seconds for 9,889 games.** The comment is stale and misleading.
- There are **two dead, leftover copies of startup logic** in `app.py` (a `_legacy_blocking_lifespan` around line 281/415-523, and a near-duplicate registration block around line 548-590) that are not wired into the live startup. They mirror real startup code and could mislead the next reader. Cleanup candidates — not touched here.

---

## 4. Honest Recommendation

**a. Is the startup slow because it's wasteful, or because it's correct?**
**Mostly correct, with a few genuinely wasteful spots.** The architecture is right: serve immediately, defer the heavy work, cache it, lazy-load the rest. The big slow things (the 6-minute cold library parse, the multi-minute media rebuild) are correctly off the critical path and only happen cold. **But three steps on the "ready" path are slower than they need to be:** the Dewey media-folder scan that runs on every boot (the worst offender — it's large *and* unnecessary on a warm start), the plugin preflight's up-to-6-second wait when the plugin is closed, and cabinet registration with no time limit. Those are the "wasteful" minority inside an otherwise correct design.

**b. Are there any zero-risk wins?**
The one genuinely zero-risk win is **the readiness gate itself** — it's a frontend change that consumes a signal the backend already publishes; it touches no startup code. Among *backend* changes, true "zero-risk" is rare, but the lowest-risk candidates are well-isolated: trimming the Dewey staleness check so it doesn't re-scan a fresh index, and moving the plugin preflight off the ready path (the plugin is rediscovered lazily regardless). Parallelizing the independent ready-path steps is a *real* but *not* zero-risk win because of the cabinet-identity ordering trap — I would not call it safe without tests.

**c. Is a readiness gate the right primary solution? What defines "ready"?**
**Yes — this is the right primary solution, and it is low-risk because the backend already supports it.** The endpoint `GET /health` (`routers/health.py:626`) already returns exactly what a loading screen needs:
- `ready` (true/false) — the authoritative gate,
- `startup_status` ("warming_up" → "ready" → or "error"),
- `startup_error` — the reason if it failed,
- plus elapsed-time fields for a progress display.

The gate criterion is simply **`ready === true`.** The UI should poll `/health`, show a loading screen while "warming_up" (with the elapsed time as honest progress), serve the app when ready, and show the error if status is "error." **Two honest refinements:** (1) because background services swallow failures, a thorough gate should also glance at the `startup_errors` list in the ready payload so a silently-degraded cabinet isn't shown as perfectly healthy; (2) `ready` means "core is up" — the library and artwork may *still* be warming in the background after ready. If you want the gate to also wait for "the game library is loaded," that's a finer-grained signal the backend doesn't expose yet (the library prewarm is fire-and-forget, untracked by the ready flag). Decide whether "ready" should mean "serving" or "fully warm" — they are not the same moment today.

**d. If you profile one thing first, profile this:**
**The Dewey media-index staleness check** (`services/dewey_image_index_maintenance.py`, the `_scanned_root_drift` walk). Three reasons: it runs on **every** startup, even a warm one; it walks **~252,000+ files** on the W: drive and does so **synchronously on the main thread**, holding up the ready flag; and it is the prime suspect for the occasional multi-minute "stuck" feeling, especially right after the drive has been idle (cold filesystem cache). Measure its real wall-clock time on a warm boot. If it's the bottleneck the evidence suggests, it's also the highest-value, best-contained fix — but confirm with a number before changing anything. (Runner-up to profile: how many round-trips and how much latency cabinet registration actually incurs.)

**e. Field deployment — the Open WebUI (port 3000) vs. backend (port 8000) conflict:**
First, an evidence note: **this conflict is not in the shipped cabinet code at all.** The cabinet's own stack is the backend on port 8000 and a gateway on port 8787, and the gateway *already* prevents this exact class of bug internally — it answers unknown API paths with a real error *before* its catch-all serves the web page (`gateway/server.js`, the API guard precedes the SPA catch-all; this was added after the team hit precisely this "fake-200 for an unknown route" problem). There is **no Open WebUI reference anywhere in the repository.** So the 405 issue is a **deployment topology** problem: a second web app (Open WebUI's container on :3000) is bound where some client is sending cabinet API traffic, and Open WebUI's own catch-all swallows it.

The cleanest production-grade fix is **a reverse proxy with path-based routing** (nginx, Caddy, or Traefik in front): send `/api/local/*`, `/api/*`, and the websocket paths to the gateway on 8787, and everything else to Open WebUI on 3000. This makes **the path — not the port — the source of truth**, so neither app's catch-all can ever shadow the other's API. It simply extends, at the deployment level, the same discipline the gateway already enforces in its own code. Pair it with **binding the backend to localhost only** (it currently binds to all interfaces on :8000, `app.py:1244`, which leaves it reachable off-box and from any co-resident container) so that only the gateway can reach the backend. **Simplest fix of all:** if Open WebUI isn't actually needed on the cabinet, don't co-run it — it isn't part of the shipped stack, and removing it makes the conflict disappear entirely.

---

## Bottom line for the decision

**Gate the door, and move on.** The startup is slow in the places it *should* be slow (real work, already deferred and cached), and the cabinet already publishes the "ready" signal a loading screen needs. That's the honest, low-risk fix to the owner's actual complaint. Treat backend optimization as a *separate, optional* follow-up, and if you do it, start by measuring the Dewey media-folder scan — don't touch the library parse or the media rebuild, which are already doing the right thing. For the field port conflict, put a path-based reverse proxy in front and bind the backend to localhost — or drop Open WebUI from the cabinet if it isn't needed.

*Evidence-only audit. No source, config, or database was modified. No commits were made.*
