# Arcade Assistant Catalog Foundation — Session 1 Baseline

Date: 2026-07-30
Scope: measurement and light contract inventory only

## Session guardrails

- No catalog, indexer, SQLite, FTS, schema, projection, or structural change was made.
- No source-of-truth path was replaced.
- No physical cabinet command or game process was run.
- The process-spawn measurement replaced only the final launch wrapper with an in-memory PID marker.
- No production code path was modified.
- Temporary timing instrumentation was removed after measurement.

## Architecture boundary

The accepted direction is one logical Shared Catalog Core with four layers:

1. Portable golden-drive catalog
2. Cabinet-local installation and hardware overlay
3. Persona-scoped read-only projections
4. Existing persona services retain all write and action authority

The catalog accelerates discovery. It never launches software, changes
configuration, or controls hardware.

NotebookLM architecture context did not define repository/runtime labels named
“deterministic build” and “fast build.” For this baseline only, the operational
mapping was:

- **Deterministic:** current Python/FastAPI LaunchBox parser, exact resolver
  helpers, and direct source-faithful side resolvers.
- **Fast:** current Node gateway in-memory LaunchBox index plus existing
  pre-resolved/cached backend paths. Persona routes that do not use the gateway
  were measured separately under both labels through their identical current
  backend path.

This measurement definition does not change the approved architecture.

## C-drive handoff findings

The final approximately 600 lines of the current C-drive Arcade Assistant
handoff log were read before measurement. The current behavior relevant to this
baseline was:

> newer launch events regressed from `Game Launch: puckman (MAME)` to
> `Game Launch: 59979116-35d4-4384-95f9-4e07799696e6 (MAME)`

> the GUID is a LaunchBox game id, not a MAME ROM alias

> `backend/routers/led.py` now resolves `gameId`, `game_id`, `id`, or a
> GUID-shaped `rom` through the LaunchBox parser

> lifecycle runtime state now stamps `rom_name`, `game_rom`, `platform`,
> `emulator`, and `launchbox_game_id`

> Blocking catalog/file work was moved off the API event loop and the two
> preset status checks share one catalog scan.

## Method

- Timer: Python `perf_counter_ns`; Node `performance.now`.
- Cold: 10 independent fresh runtime processes per operation. Language-module
  import was outside the timer. Required parser/index initialization inside the
  operation was included.
- Warm: one untimed prime followed by 30 calls in the same initialized process.
- Reported value: median milliseconds. The table includes p95 observations where
  material.
- Generic and persona queries came from existing routes or tests:
  - Exact: `Pac Man` + `Arcade MAME`
  - Natural language: `Show me the Pac-Man cabinet`
  - Alias: `Ms Packman`
  - Clone: `pacman` → `puckman`
  - Dewey: `Can you show me gameplay of Pac-Man?`
  - Sam: `what's the high score on Galaga?`
  - Blinky: `What is the Neo Geo Natural Fit status?`
- Selection-to-spawn used Pac Man LaunchBox GUID
  `59979116-35d4-4384-95f9-4e07799696e6`. It followed the current direct MAME
  path through ROM resolution and command construction, then replaced
  `_launch_with_stderr_trap` at the `subprocess.Popen` handoff with an in-memory
  PID marker.
- Some deterministic samples overlapped read-only gateway scans of the same
  drive. Medians and p95 values retain the observed I/O contention.

## Current contract inventory

### Exact game lookup

- Python call path:
  `backend/routers/launchbox.py::resolve_game_endpoint` →
  `LaunchBoxParser.get_all_games` → `_filter_games` →
  `_find_exact_matches`.
- Fast call path:
  `gateway/services/launchboxIndex.js::resolveExactCatalogEntry`, using
  `platformTitleIndex`.
- Identity: normalized `title` + canonical `platform`; LaunchBox `id`/GUID
  remains the unique record ID.
- Measured record: `Pac Man`, `Arcade MAME`, GUID
  `59979116-35d4-4384-95f9-4e07799696e6`.

### Natural-language game search

- Python call path:
  `backend/services/dewey_intent_classifier.py::classify` extracts the title;
  current LaunchBox exact resolver helpers identify the Arcade MAME record.
- Fast call path:
  `gateway/services/launchboxIndex.js::extractSubjectMatch` → normalized query,
  platform hints, `lookupGame`, and sorted-title scan.
- Identity: spoken/free-text title, curated aliases, normalized title key,
  platform hints, then LaunchBox record.

### Alias resolution

- Shared alias source: `configs/title_aliases.json`.
- Python call path:
  `backend/services/sam_title_resolution.py::apply_title_alias` → LaunchBox
  exact resolver.
- Fast call path: gateway title aliases are registered by
  `getTitleIndexAliases`, then read by `lookupGame`.
- Measured mapping: `Ms Packman` → `Ms. Pac-Man`.

### Clone resolution

- Main Python `Game` objects and gateway snapshot records do **not** carry
  `CloneOf`, `cloneof`, or `romof`.
- Current clone call path exists only in
  `backend/services/natural_fit.py::NaturalFitService._machine_index` →
  `_resolved_machine`.
- Source: `<DRIVE_ROOT>/LEDBlinky/LEDBlinkyMinimizedMame.xml`.
- Identity: lowercase MAME ROM key plus `cloneof`/`romof` ancestry.
- Measured mapping: `pacman` → parent `puckman`.

### Selection to process-spawn boundary

- API route: `backend/routers/launchbox.py::launch_game` resolves the selected
  LaunchBox GUID with `LaunchBoxParser.get_game_by_id`.
- Current direct arcade path:
  `backend/services/launcher.py::GameLauncher._launch_direct` →
  `_resolve_rom_path` → `_build_mame_command` →
  `_launch_with_stderr_trap` → `subprocess.Popen`.
- Identity: LaunchBox GUID, `platform`, `rom_path`/`application_path`; the MAME
  command uses ROM stem `puckman`.
- The final process call was mocked. The plugin-first route and existing
  persona services retain launch authority.

### Emulator resolution

- Deterministic LEDBlinky name resolver:
  `backend/services/launchbox_emulator_resolver.py::LaunchBoxEmulatorResolver.resolve`;
  it reparses `<DRIVE_ROOT>/LaunchBox/Data/Emulators.xml` on every call.
- Cached launch resolver:
  `backend/services/emulator_detector.py::EmulatorDetector.detect_launchbox_emulators`
  → `backend/models/emulator_config.py::EmulatorConfig.get_emulator_for_platform`.
- Identity: LaunchBox emulator GUID
  `dde5b48c-ae79-439f-bbd1-0a53e21941f3`, platform `Arcade MAME`, emulator
  definition/path, platform mapping, and default flag.
- Deterministic result: `MAME`.
- Cached fast result: `MISS` for exact platform `Arcade MAME`.

### Dewey

- Real surface: `POST /api/local/dewey/chat`.
- Call path:
  `backend/routers/dewey_chat.py::dewey_chat` →
  `backend/services/dewey_intent_classifier.py::classify`; title resolution
  uses the current LaunchBox paths above.
- Fast Dewey surface: gateway subject extraction through
  `extractSubjectMatch`.
- Query: `Can you show me gameplay of Pac-Man?`.
- Identity: `rawTitle`, `normalizedTitle`, `game_title`, media intent/type,
  then title/platform record.
- External model generation and remote image lookup were excluded; this
  baseline measures local intent/title discovery.

### Sam

- Real read surface: `GET /api/local/scorekeeper/highscores/game`.
- Query front door: `backend/services/sam_intent_classifier.py::classify`.
- Data path:
  `backend/routers/scorekeeper.py::load_high_scores_index(..., regenerate_if_stale=False)`
  and case-insensitive title/game-ID scan.
- Identity: spoken `rawTitle`, shared title alias, score `game_title`, optional
  `game_id`, `game_rom`, and `system`.
- The installed `high_scores_index.json` was older than `scores.jsonl`; every
  measured call rebuilt the score index in memory. No file was written.

### Blinky

- Real surface: `POST /api/local/blinky/chat`.
- Call path:
  `backend/services/blinky_chat_service.py::classify_neo_geo_natural_fit_intent`
  → `backend/services/natural_fit.py::NaturalFitService.status`.
- Status reparses the approximately 7 MB LEDBlinky MAME XML and installed
  LaunchBox game inventory every call.
- Identity: cabinet ID, preset IDs, LaunchBox platform/application path/ROM
  stem, MAME ROM key, `cloneof`/`romof`, controls, players, and source file.
- Query: `What is the Neo Geo Natural Fit status?`.
- This was read-only; no LEDBlinky action or physical command ran.

### Identity field summary

Present and active:

- LaunchBox `id` / `gameId` / `game_id` / `launchbox_game_id`
- `title`, normalized title, and curated aliases
- `platform` and platform aliases/hints
- `rom`, `rom_name`, `game_rom`, `rom_path`, and
  `application_path` / `ApplicationPath`
- ROM stem, for example `puckman`
- `emulator_id` / `emulatorId`, emulator title/path, and platform mapping
- LaunchBox `DatabaseID`, normalized by the gateway as `databaseId`, but not
  used as a measured lookup key
- Scorekeeper `game_id`, `game_title`, `game_rom`, and `system`
- Natural Fit `cloneof`, `romof`, controls, players, and source file

Not present in the measured current paths:

- `core_game_id`

## Results

All values are median milliseconds; every row used 10 cold and 30 warm samples.

| Operation | Build | Cold ms | Warm ms | Variance / bottleneck |
|---|---:|---:|---:|---|
| Exact lookup | deterministic | 305.33 | 139.46 | cold p95 337.54; warm p95 147.48; full visible-game/platform scan |
| Exact lookup | fast | 66,105.59 | 0.1318 | cold p95 67,590.60; common gateway index/media startup dominates |
| Natural-language search | deterministic | 328.83 | 138.08 | cold p95 348.96; warm p95 144.62 |
| Natural-language search | fast | 66,801.91 | 17.37 | cold p95 68,323.22; warm p95 21.24; one 358.51 ms first-run outlier |
| Alias resolution | deterministic | 310.18 | 135.93 | cold p95 342.68; warm p95 142.63 |
| Alias resolution | fast | 66,105.64 | 0.5136 | cold p95 67,590.65; warm p95 0.8205 |
| Clone resolution | deterministic | 511.99 | 0.0015 | cold p95 551.56; 7 MB XML parse; warm is dictionary/ancestry walk |
| Clone resolution | fast | 466.11 | 0.0015 | cold p95 501.46; same Natural Fit fallback, not gateway data |
| Selection → process-spawn boundary | deterministic | 115.37 | 1.274 | cold p95 128.46; parser cache load dominates |
| Selection → process-spawn boundary | fast | 2.908 | 1.363 | cold p95 3.629; pre-resolved game record; final process call mocked |
| Emulator resolution | deterministic | 5.777 | 5.406 | warm p95 61.00 under drive contention; XML reparsed every call; returns `MAME` |
| Emulator resolution | fast | 6.958 | 0.0007 | cold p95 7.334; cached lookup is tiny but returns `MISS` |
| Dewey query | deterministic | 323.97 | 139.94 | cold p95 366.96; warm p95 159.86 |
| Dewey query | fast | 66,462.16 | 17.77 | cold p95 67,950.83; warm p95 26.66; one 343.37 ms first-run outlier |
| Sam query | deterministic | 10.189 | 7.753 | cold p95 12.506; warm p95 8.994; stale score index rebuilt in memory |
| Sam query | fast | 9.525 | 6.858 | cold p95 10.397; warm p95 8.034; same backend path |
| Blinky query | deterministic | 5,474.44 | 5,633.47 | cold p95 5,680.90; warm p95 5,803.89; no warm cache |
| Blinky query | fast | 5,144.92 | 5,233.50 | cold p95 5,225.30; warm p95 5,339.08; same backend path |

## Analysis

The largest latency is not lookup itself. The fast gateway’s cold initialization
is approximately 66 seconds because startup couples the game index to
knowledge/image/video-media manifest work; after initialization, exact and alias
lookups are sub-millisecond and natural-language subject extraction is roughly
17–18 ms median. The largest recurring request latency is Blinky Natural Fit
status at roughly 5.1–5.6 seconds on both builds because it reparses cabinet
metadata on every call. The deterministic LaunchBox path spends roughly
115–330 ms on cold parser/cache loading and visible-game scans, while warm
exact/title work remains about 136–140 ms due to full-list/platform filtering
rather than a direct title map. Clone ancestry becomes effectively free only
after its 7 MB XML has been parsed. The launcher boundary itself is about
1.3 ms warm. The cached emulator lookup is computationally negligible but
currently fails the `Arcade MAME` identity contract, so its speed is not usable
success.

## Session 1 outcome

This baseline establishes the measured costs and current identity boundaries
that later Catalog Foundation work must justify. It does not authorize Session
2 taxonomy, schema, indexing, projection, or implementation work.
