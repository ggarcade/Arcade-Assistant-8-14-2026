# LORA-12-AUDIT Evidence: LoRa Menu Behavior Field Audit

Date: 2026-06-13
Order: LORA-12-AUDIT
Repository context: Arcade Assistant Local / AI-Hub
Branch at audit: `chore/golden-prep-2026-06`
HEAD at audit: `33e6da8`
Supabase ref: `zlkhsxacfyxsctqpvbsh`

## Advisor Pre-Audit Reference

This audit implements the supplied work order:

`LORA-12-AUDIT - LoRa library menu behavior, post-fix build. READ-ONLY AUDIT. ONE RUNG. PLAN MODE.`

The work order says LORA-11 stale-filter recovery and OVERLAY-1 overlay boot visibility landed before this audit. Greg's original "menus not cooperating" report was against the pre-fix build. This document audits the current build so Greg can retest against live code truth instead of assumptions.

## Preflight Evidence

Commands run before file edits:

```text
pwd
W:\Arcade Assistant Master Build\Arcade Assistant Local

git branch
* chore/golden-prep-2026-06
  codex/2026-04-23-baseline
  codex/appliance-readiness-2026-06-08
  codex/git-discipline-2026-06-04
  lora-redesign
  main
  master
  sync-master
  v1-persona-split
  valentines-day

git rev-parse --short HEAD
33e6da8

git status --short
 M ROLLING_LOG.md
 M docs/golden-drive-execution-plan-2026-06-09.md
?? %TEMP%/
```

The `%TEMP%/` directory was pre-existing accepted scratch output and was not cleaned.

NotebookLM context:

- LoRa notebook: no source-specific LORA-11, OVERLAY-1, or Greg acceptance conflict was returned. It confirmed LoRa parses LaunchBox platform XML data through backend/cache-backed library services and supports search/filter by title, genre, platform, release year, and player count.
- Architecture notebook: standard LoRa UI library requests should use paginated `GET /api/launchbox/games` and server-side filtering; the browser routes through the gateway to the backend. The audit found no instruction conflict with a local read-only evidence document.

## 1. Menu State Machine Inventory

### Filter And Page State

Live filter/page declarations in `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`:

| State | Declaration | Setter call sites | Reset/clear conditions |
| --- | --- | --- | --- |
| `platformFilter` | `LaunchBoxPanel.jsx:1437` | dropdown handler `2671-2673`; excluded-platform guard `2725-2728`; sidebar All Games `3547-3548`; sidebar platform buttons `3554-3558` | All Games button sets platform to `All` at `3548`; excluded LoRa-specialized platforms are forced to `All` at `2725-2728`. |
| `genreFilter` | `LaunchBoxPanel.jsx:1438` | dropdown handler `2675-2677`; sidebar All Games `3547-3548` | All Games button sets genre to `All` at `3548`. |
| `yearFilter` | `LaunchBoxPanel.jsx:1439` | decade dropdown handler `2679-2681` | No global clear path found; dropdown can choose `All` through `3622-3625`. |
| `sortBy` / `sortOrder` | `LaunchBoxPanel.jsx:1440-1441` | sort handler `2683-2687` | Sort change sets order to `desc` for year and `asc` otherwise at `2685-2686`. |
| `searchQuery` / `debouncedSearchQuery` | `LaunchBoxPanel.jsx:1442-1443` | search input handler `2667-2669` | No global clear path found; user clears the input manually at `3482-3488`. |
| `currentPage` | `LaunchBoxPanel.jsx:1444` | previous/next handlers `2648-2654`; filter/search/sort reset `2719-2723` | Every platform/genre/year/sort/search change resets to page 1 and selected card 0 at `2719-2723`. |

No live `filterLetter`, `letterFilter`, `setLetter`, `filterSpecial`, `specialFilter`, `setSpecial`, or "letter bar" state was found in `LaunchBoxPanel.jsx`, `useVoiceRecording.js`, `conversation_engine.js`, `parsers.js`, `launchboxAI.js`, or `gateway/tools/launchbox.js`. The scoped grep returned no matches.

### Data, Loading, And Stale State

Relevant data/loading declarations:

- `games`, `totalGames`, and `gamesReloadToken`: `LaunchBoxPanel.jsx:1422-1424`.
- `platforms`, `genres`, `stats`: `LaunchBoxPanel.jsx:1425-1427`.
- `loading`, `error`, `startupWarmup`: `LaunchBoxPanel.jsx:1428-1430`.
- `hasLoadedOnce`, `loadedLibraryPageCacheKey`: `LaunchBoxPanel.jsx:1433-1434`.
- `loadedLibraryPageCacheKeyRef`: `LaunchBoxPanel.jsx:1544-1546`.
- `libraryResultsStale`: `LaunchBoxPanel.jsx:1578-1581`.

Complete UI filter chain:

1. User action changes state:
   - Search input renders at `3480-3489` and calls `handleSearchQueryChange` at `3486`.
   - Platform dropdown renders at `3612-3616` and calls `handlePlatformFilterChange`.
   - Genre dropdown renders at `3617-3621`.
   - Decade dropdown renders at `3622-3626`.
   - Sort dropdown renders at `3627-3631`.
   - Sidebar All Games calls `setPlatformFilter('All')` and `setGenreFilter('All')` at `3547-3548`.
   - Sidebar platform buttons call `setPlatformFilter(plat)` at `3554-3558`.
2. State feeds `libraryPageCacheKey`:
   - `buildLibraryPageCacheKey` includes page, search, platform, genre, year, sort, and order at `1151-1160`.
   - It adds platform, genre, year, and search query parameters at `1171-1181`.
   - The memoized key is built from current page/search/filter/sort values at `1446-1463`.
3. Fetch effect runs:
   - Fetch effect starts at `1748-1752`.
   - It sets `loading=true` and clears `error` at `1752-1754`.
   - It builds `/games` params with page/limit/sort/exclusion at `1774-1780`.
   - It sends platform at `1782-1783`, genre at `1785-1786`, year range at `1788-1792`, and search at `1794-1795`.
   - It fetches `${LOCAL_LAUNCHBOX_API}/games?...` at `1808-1812`.
4. Success updates page data:
   - On success it writes cache, sets `games`, `totalGames`, `loadedLibraryPageCacheKey`, `hasLoadedOnce`, clears startup warmup, and clears error at `1829-1837`.
5. Render updates:
   - `visibleGames` is `[]` while `libraryResultsStale` is true, otherwise current page games at `2709-2715`.
   - `libraryCards` mirrors `visibleGames` at `3321`.
   - Cards render at `3635-3667`.
   - Empty visible cards render "No games match your filters" at `3668-3671`.

Voice recording ownership check:

- `useVoiceRecording.js` owns capture/transcription only. Its audit-relevant lines mention purpose and safety at `4-8`, and microphone capability errors at `271-275`. It has no filter/menu state references.

## 2. LORA-11 Recovery Lane Verification

Grep output for LORA-11 comments in `LaunchBoxPanel.jsx`:

```text
1544:  // WHY(LORA-11): the fetch closure needs the loaded key to compute stale-for-this-fetch.
1562:          // WHY(LORA-11): ref mirror at fetch-success site - keeps the closure truth
1565:    // WHY(LORA-11): ref mirror at hydrate site - the fetch closure's staleForThisFetch
1578:  // WHY(LORA-11): hoisted above the warmup effects so both can read it.
1584:    // WHY(LORA-11): the recovery loop must also serve the stale-blanked world.
1595:    // WHY(LORA-11): same symmetry - the auto-retry must fire for stale-blanked grids,
1755:      // WHY(LORA-11): compute stale-for-this-fetch from the ref, not React state.
1852:        // WHY(LORA-11): each gate adds `|| staleForThisFetch` so a stale-blanked grid
2710:  // NOTE(LORA-11): libraryResultsStale is declared above the warmup effects (~line 1511)
3373:  // WHY(LORA-11): showWarmupLoad and showStartupProblem gain the same
```

Lane verdicts:

| Lane | Evidence | Verdict |
| --- | --- | --- |
| Loaded-key ref declaration | `loadedLibraryPageCacheKeyRef` exists at `1544-1546`; `staleForThisFetch` reads it at `1755-1760`. | REACHABLE |
| Hydrate ref mirror | Cache hydrate effect runs when key differs and `readLibraryPageCache(libraryPageCacheKey)` returns data at `1557-1560`; it sets the ref at `1564` and `1567`. | REACHABLE |
| Fetch-success ref mirror | The comment at `1562-1564` says fetch-success, but those lines are inside the cache-hydrate effect. The actual fetch-success block at `1829-1837` sets state but does not assign `loadedLibraryPageCacheKeyRef.current`. | DEAD / MISPLACED |
| Stale flag hoist | `libraryResultsStale` is declared above warmup effects at `1578-1581`. | REACHABLE |
| Warmup tick loop | Effect at `1583-1592` allows first load or stale grid by guarding only `hasLoadedOnce && !libraryResultsStale`. | REACHABLE once `startupWarmup` is set |
| Auto-retry loop | Effect at `1594-1603` allows first load or stale grid and increments `gamesReloadToken`. | REACHABLE once `startupWarmup` is set |
| Timeout/network/generic catch gates | Catch gates at `1857-1868` include `|| staleForThisFetch`. | SYNTACTICALLY REACHABLE, but timeout recovery is disabled after an initial live fetch if the ref stayed null |
| Render gates | `showWarmupLoad`, `showStartupProblem`, and `showBlockingError` include `libraryResultsStale` at `3372-3379`. | REACHABLE |

Important defect finding:

The LORA-11 source-contract test claims "hydrate + fetch success" at `tests/frontend/launchboxLibraryFilterRecovery.test.js:36-41`, but it only counts occurrences of `loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey`. Both current assignments are in the cache-hydrate effect (`LaunchBoxPanel.jsx:1557-1567`), while fetch success (`1829-1837`) lacks the ref update. Therefore, after the first successful live fetch, `loadedLibraryPageCacheKeyRef.current` can remain `null`; a later filter/search request that times out as an `AbortError` does not satisfy `staleForThisFetch`, does not set `startupWarmup`, does not set `error`, and falls through to normal render with an empty `visibleGames` placeholder. This is an ACTIVE remaining defect path for post-initial timeout-abort after a menu state change.

## 3. Filter Interaction Matrix

| Interaction | Code path | Render result | Blank-grid risk |
| --- | --- | --- | --- |
| Select platform from dropdown, e.g. Sega Genesis | Dropdown `3612-3616` -> handler `2671-2673` -> key `1446-1463` -> param `1782-1783` -> fetch `1808-1812` -> success `1829-1837` -> cards `3635-3667`. | Correct on success; backend-driven paginated platform page. | ACTIVE on post-initial timeout-abort because fetch-success ref mirror is missing. |
| Click platform in sidebar | Sidebar button `3554-3558` directly sets `platformFilter`; same fetch/render chain as dropdown. | Correct on success. | ACTIVE on post-initial timeout-abort for the same ref-mirror reason. |
| Click genre tab/select, e.g. Action | Genre dropdown `3617-3621` -> handler `2675-2677` -> key `1446-1463` -> param `1785-1786` -> fetch/render chain. | Correct on success. | ACTIVE on post-initial timeout-abort. No literal genre tabs were found; current UI uses a select. |
| Click All Games | Sidebar All Games `3547-3548` sets platform and genre to `All`; page resets at `2719-2723`. | Clears platform and genre only. | LATENT: if search or decade is active, All Games does not clear it, so the page can still look filtered while the sidebar says All Games. |
| Choose All in platform or genre dropdown | Select options are built from `['All', ...]` at `2693-2695`; dropdowns render at `3612-3621`. | Clears only that one filter dimension. | ACTIVE on post-initial timeout-abort; otherwise clean. |
| Type in search box | Input `3482-3488` -> handler `2667-2669` -> debounce `1442-1443` -> key `1446-1463` -> param `1794-1795` -> fetch/render chain. | Correct for backend search on success. | ACTIVE on post-initial timeout-abort. |
| Voice/chat "Show me Sega games" | Voice hook sends transcript to panel chat; deterministic browse detection recognizes browse patterns at `conversation_engine.js:749-769`; route browse handler calls `fetchLibraryBrowseGames` at `launchboxAI.js:2200-2209`; platform browse fallback uses `3308-3321`. | Chat/browse response and pending browse session, not UI dropdown state mutation. | CLEAN for chat browse; no UI menu state update is expected in current code. Exact "Sega games" has coverage gaps versus arcade-specific tests. |
| Voice/chat "Show me games starting with P" | No letter/starts-with state or parser path was found. Browse extraction can treat free text as a search subject (`conversation_engine.js:758-775`) and backend browse uses `search` at `launchboxAI.js:865-873`. | Not a letter filter. It may become ordinary text search or AI fallback. | LATENT/UNSUPPORTED: no blank-grid path found, but the requested "starting with P" behavior is not implemented. |
| Rapid filter switching A -> B while A loads | Fetch cleanup sets `cancelled=true` and aborts stale request at `1882-1887`; catch returns early if cancelled at `1840-1843`; state reset to page/card 0 occurs at `2719-2723`. | Stale A should not overwrite B. | CLEAN for stale-overwrite race; ACTIVE if the live B request times out after an initial live fetch because of the missing fetch-success ref mirror. |

## 4. Overlay Click-Through Confirmation

Current Electron overlay boot behavior is clean for menu clicks:

- `frontend/electron/main.cjs:149-154` documents OVERLAY-1 and creates the BrowserWindow with `show: false`.
- `frontend/electron/main.cjs:168-172` immediately calls `win.setIgnoreMouseEvents(true)` while the hidden overlay is born.
- `frontend/electron/main.cjs:289` sets `win.setIgnoreMouseEvents(false)` only in the reveal branch of `toggleHud`.
- `frontend/electron/main.cjs:268` restores click-through before hiding.

Verdict: CLEAN. On the current build, the Dewey overlay cannot intercept LoRa menu clicks at boot. It only receives mouse events after an explicit reveal path.

## 5. Existing Test Coverage

Focused test inventory:

| Test file | Test count | Filter/menu-specific coverage |
| --- | ---: | --- |
| `tests/frontend/launchboxLibraryFilterFreshness.test.js` | 1 | Source-contract check for stale all-games data, `libraryResultsStale`, blocking load/error gates. |
| `tests/frontend/launchboxLibraryFilterRecovery.test.js` | 14 | Source-contract checks for LORA-11 recovery structure. It misses the misplaced fetch-success ref update because it counts duplicate assignments without checking location. |
| `gateway/tests/platformResolver.spec.js` | 13 | Platform normalization for `filter_games`, `search_games`, random game, and platform aliases. |
| `gateway/tests/lora_launch_parity.spec.js` | 1 | Parameterized classifier cases include platform browse phrases such as "show me arcade games". |
| `gateway/tests/lora_intent_classifier.spec.js` | 7 | Intent separation for count, browse, possession, launch, pending controls. |
| `gateway/tests/launchbox_ai.compat.spec.js` | 85 | Broad LoRa chat compatibility, browse/count/platform resolution, and pending browse behavior. |

Focused Jest command:

```text
npm test -- tests/frontend/launchboxLibraryFilterFreshness.test.js tests/frontend/launchboxLibraryFilterRecovery.test.js gateway/tests/platformResolver.spec.js gateway/tests/lora_launch_parity.spec.js gateway/tests/lora_intent_classifier.spec.js gateway/tests/launchbox_ai.compat.spec.js
```

Result:

```text
Test Suites: 6 passed, 6 total
Tests:       150 passed, 150 total
Snapshots:   0 total
Time:        5.083 s
```

Observed console noise during passing tests included known Supabase/session-store warning/error logs from mocked or missing Supabase paths. No test failed.

Coverage gaps:

- No mounted React/fake-timer test simulates first live success -> filter change -> timeout-abort.
- No test proves `loadedLibraryPageCacheKeyRef.current` is updated inside the actual fetch-success block.
- No test exercises All Games while search or decade remains active.
- No test exercises a letter bar or starts-with-letter command because that behavior is absent.
- No browser/Electron test directly asserts boot overlay click-through; current proof is source audit.

## 6. Defect Summary

| Interaction | Verdict | Reason |
| --- | --- | --- |
| Platform dropdown | ACTIVE | Works on success, but post-initial timeout-abort can still strand stale blank results because the fetch-success ref mirror is missing. |
| Sidebar platform click | ACTIVE | Same fetch path as platform dropdown. |
| Genre select | ACTIVE | Same fetch path as platform dropdown. |
| All Games | LATENT | Clears platform and genre only; search/year can remain active. It also shares the timeout-abort stale-grid path if the resulting request times out. |
| Search box | ACTIVE | Same stale timeout-abort path after first live success. |
| Voice/chat "Show me Sega games" | CLEAN | Gateway browse path is separate from UI menu state and does not touch `platformFilter`; no blank-grid path found in chat browse handling. |
| Voice/chat "Show me games starting with P" | LATENT | No letter/starts-with behavior exists; no blank-grid path found, but the requested command is unsupported by deterministic menu code. |
| Rapid filter switching | LATENT | Cancelled stale request handling is present; the live request can still hit the timeout-abort defect. |
| Overlay boot click-through | CLEAN | `show:false` and boot-time `setIgnoreMouseEvents(true)` prevent click interception before summon. |

Overall verdict: NOT CLEAN. The current build fixes overlay boot click interception and has most LORA-11 recovery structure in place, but one LORA-11 lane is misplaced/dead: the fetch-success ref mirror is not in the fetch-success block. That leaves an active timeout-abort stale-grid defect after a successful live load followed by a filter/search/sort/page-changing request.

## Greg Acceptance Script

Run this on the live cabinet after a normal `start-aa.bat` boot and Ctrl+F5 hard reload of `http://127.0.0.1:8787/`.

1. Confirm Dewey overlay is not visible at boot. Expected: no overlay blocks LoRa clicks.
2. Open LaunchBox LoRa. Expected: the library loads or shows an honest warmup/error wall, not a silent blank.
3. Select a platform from the dropdown, such as Sega Genesis. Expected: the status may briefly load, then the grid shows only that platform or an honest error/warmup if the backend is unavailable.
4. Click a different platform quickly while the previous request is still loading. Expected: the old platform should not overwrite the new one.
5. Click All Games in the sidebar. Expected: platform and genre clear. If search or decade was active, clear those manually too; current code does not clear them through this button.
6. Pick a genre from the genre dropdown, such as Action. Expected: matching games render or an honest error/warmup appears.
7. Type `pac` in the search box. Expected: backend search results render after debounce, or an honest error/warmup appears.
8. Clear the search box. Expected: the unsearched filtered page returns after debounce.
9. Ask LoRa by voice or chat: `Show me Sega games`. Expected: LoRa should answer in chat with a browse/narrowing response. The UI platform dropdown is not expected to change.
10. Ask LoRa by voice or chat: `Show me games starting with P`. Expected: this is not a supported letter-filter command in the current deterministic menu code. Treat any non-letter-specific answer as a known coverage/product gap, not a new overlay or click issue.
11. Watch for the specific remaining defect: after the library has loaded once, switch filters during backend delay. If the grid returns to the normal panel with `No games match your filters` after a timeout instead of warmup/error/data, that reproduces the active LORA-12-AUDIT defect described above.

## Next Fix Order Seed

If Greg reproduces the active path, the next scoped fix should be LORA-13:

- Move/add `loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey` inside the actual fetch-success block next to `setLoadedLibraryPageCacheKey(libraryPageCacheKey)`.
- Replace the current source-contract duplicate-count test with a stricter source-location or behavioral test that proves fetch success updates the ref.
- Add a mounted or extracted-state test for first live success -> filter change -> timeout-abort -> warmup/error/data, never normal-panel placeholder.
- Decide whether All Games should clear search/year too; if yes, implement as a separate UI behavior fix with explicit copy and tests.
