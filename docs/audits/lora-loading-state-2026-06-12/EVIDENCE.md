# LORA-10-AUDIT Evidence: LoRa Loading-State Machine

Executor: Codex
Order: LORA-10-AUDIT
Execution date: 2026-06-13
Work-order folder date: 2026-06-12
Mode: read-only evidence sweep, with this evidence file as the only allowed write

## Scope And Guardrails

- Read first: `CODE_STANDARD.md`, then local `docs/golden-drive-execution-plan-2026-06-09.md` section `LORA-10-AUDIT`.
- NotebookLM check: no newer LORA-10 guidance was available in the checked notebooks; the local plan doc and live tree govern.
- Product code, tests, config, runtime state, services, emulators, and `frontend/dist` were not changed.
- No service start/stop/restart, emulator launch, or live runtime test was performed.
- Known pre-existing dirty files are out of scope: `ROLLING_LOG.md` and `docs/golden-drive-execution-plan-2026-06-09.md`.

## Evidence Anchors

Primary file: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`

- Timeout and retry constants: lines 61, 63.
- LocalStorage page cache key/read/write: lines 64, 1134-1175.
- State variables: `gamesReloadToken` line 1357, `loading` line 1361, `error` line 1362, `startupWarmup` line 1363, `hasLoadedOnce` line 1366, `loadedLibraryPageCacheKey` line 1367.
- Cache hydrate effect: lines 1487-1500. It sets the current cache key, clears warmup/error, and clears loading when a cached page exists for the current key.
- Warmup tick effect: lines 1502-1508. It returns early when `hasLoadedOnce` is true.
- Warmup auto-retry effect: lines 1510-1516. It returns early when `hasLoadedOnce` is true or the warmup status is `error`.
- Main `/games` fetch effect: lines 1657-1803.
- Fetch timeout abort: lines 1661-1664.
- First-load warmup preflight: lines 1705-1712, gated by `!hasLoadedOnceRef.current`.
- Non-OK response warmup hijack: lines 1721-1729.
- Success path: lines 1736-1745 writes cache, sets `hasLoadedOnce`, and sets `loadedLibraryPageCacheKey`.
- Catch warmup hijack: lines 1752-1757.
- Catch timeout/failed-fetch/settling gates: lines 1759-1770, all gated by `!hasLoadedOnceRef.current`.
- Post-first-load hard-error branch: lines 1771-1774, excluding `AbortError`.
- Finally clears loading: lines 1776-1780.
- Fetch dependencies include `gamesReloadToken` and `libraryPageCacheKey`: lines 1791-1803.
- Manual refresh bumps `gamesReloadToken`: lines 1807-1822.
- Retry button hard reload handler: lines 2558-2561.
- Filter handlers change platform/genre/year/search: lines 2568-2583.
- Stale key derivation and blanking: lines 2612-2615.
- Render gates: lines 3273-3276.

Backend/gateway platform filter anchors:

- `/api/launchbox/games` route forwards normalized platform to parser: `backend/routers/launchbox.py` lines 2790-2833.
- Parser paginated filter resolves to live canonical platform before exact casefold match: `backend/services/launchbox_parser.py` lines 753-762.
- JSON cache path follows the same resolver/canonical match shape: `backend/services/launchbox_json_cache.py` lines 281-293.
- Sega family alias includes `32x` as a token: `backend/services/platform_names.py` lines 200-204.
- `resolve_platform_filter` returns a live canonical platform or a matched-empty result for `All`: `backend/services/platform_names.py` lines 300-317.

## Top-Level Verdicts

| Item | Verdict | Evidence |
| --- | --- | --- |
| TIMEOUT-ABORT stranding path | DEFECT, CONFIRMED | Post-first-load stale fetch can abort at lines 1661-1664; catch timeout branch at lines 1759-1763 requires `!hasLoadedOnceRef.current`; hard-error branch at lines 1771-1774 excludes `AbortError`; finally clears loading at lines 1776-1780. With `libraryResultsStale=true`, render falls through to an empty grid. |
| RESTART-WINDOW stranding path | DEFECT, CONFIRMED | Post-first-load failed `/games` can set `startupWarmup` at lines 1721-1729 or 1752-1757. Warmup render gates at lines 3274-3275 require `!hasLoadedOnce`, and retry effects at lines 1503 and 1511 also require `!hasLoadedOnce`, so no countdown and no auto-retry are armed. |
| Stale hard-error wall | PROVEN-ON-PAPER | Post-first-load non-abort catch at lines 1771-1774 sets `error`; `showBlockingError` includes `libraryResultsStale` at line 3276. This lane has a visible retry button at lines 3347-3348. |
| LocalStorage boot-cache escape | PROVEN-ON-PAPER | Cache hydrate reads the current `libraryPageCacheKey` at lines 1488-1490 and sets `loadedLibraryPageCacheKey` at line 1495, which makes `libraryResultsStale=false` for cached current-key pages. |
| 32X strict-platform-equality hypothesis | REFUTED ON PAPER | Live `/games` path resolves platform names before equality checks. Strict-equality grep found only unrelated resolver/index lines, not the live `/games` platform filter path. Details below. |
| Existing test coverage for the stranding paths | DEFECT, COVERAGE GAP | `tests/frontend/launchboxLibraryFilterFreshness.test.js` statically asserts stale blanking and blocking load/error strings only; no test renders LaunchBoxPanel or drives timeout/warmup stale states. |

## Stranding Path Proofs

### Path 1: TIMEOUT-ABORT After First Load

Verdict: DEFECT, CONFIRMED.

State entry:

1. A prior successful load sets `hasLoadedOnceRef.current = true`, `hasLoadedOnce = true`, and `loadedLibraryPageCacheKey = oldKey` at lines 1738-1742.
2. A filter/search/sort/page change changes `libraryPageCacheKey`; line 2612 computes `libraryResultsStale = true`.
3. Line 2614 blanks `visibleGames` to `[]`, correctly avoiding stale data.
4. Fetch starts and `loading=true` at line 1666.
5. The 10 second timeout aborts the controller at lines 1661-1664.
6. In catch, if the warmup probe at lines 1752-1757 returns null, the timeout branch at lines 1759-1763 is skipped because `hasLoadedOnceRef.current` is true.
7. The hard-error branch at lines 1771-1774 is skipped because `AbortError` is excluded.
8. Finally clears `loading=false` at lines 1776-1780.

Terminal render:

- `showWarmupLoad=false`: line 3274 requires `!hasLoadedOnce`.
- `showStartupProblem=false`: line 3275 requires `!hasLoadedOnce`.
- `showBlockingLoad=false`: line 3273 requires `loading`, now false.
- `showBlockingError=false`: line 3276 requires `error`, still null.
- Render falls through to the grid frame with `visibleGames=[]`.

Exit path: no automatic exit. No interval is armed, no visible retry is rendered, and no state changes unless the operator changes another filter/search/page or hard reloads externally.

### Path 2: RESTART-WINDOW Warmup After First Load

Verdict: DEFECT, CONFIRMED.

State entry:

1. A prior successful load means `hasLoadedOnce=true`.
2. A filter change makes `libraryResultsStale=true`.
3. The `/games` request fails while backend/gateway warmup health is available.
4. The non-OK response branch sets `startupWarmup` and returns at lines 1721-1729, or the catch probe does the same at lines 1752-1757.
5. Error stays null and finally clears `loading=false`.

Terminal render and recovery:

- Warmup UI does not render because line 3274 requires `!hasLoadedOnce`.
- Startup-problem UI does not render for warmup error status because line 3275 also requires `!hasLoadedOnce`.
- The countdown tick effect does not run because line 1503 returns when `hasLoadedOnce` is true.
- The auto-retry effect does not run because line 1511 returns when `hasLoadedOnce` is true.
- Blocking load and blocking error are false when `loading=false` and `error=null`.

Exit path: no automatic exit. The stale blank can persist until manual filter churn or hard reload.

## Reachable State Matrix

The matrix compresses equivalent values by render behavior:

- `startupWarmup=warm` means any non-error warmup status.
- `startupWarmup=error` means `startupWarmup.status === 'error'`.
- `error=set` means any truthy UI error string.
- `stale=true` is only reachable when `hasLoadedOnce=true`, because line 2612 defines stale as `hasLoadedOnce && loadedLibraryPageCacheKey !== libraryPageCacheKey`.

| ID | hasLoadedOnce | loading | error | startupWarmup | libraryResultsStale | Reachability | Render Outcome | Terminal Exit Path | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | false | true | null | null | false | Initial cache miss or first fetch start, lines 1657-1667 | Blocking load, line 3273 | Fetch success, warmup, or error | PROVEN-ON-PAPER |
| S2 | false | true | null | warm | false | First-load retry fetch can start while warmup state remains set | Warmup frame wins before blocking load, lines 3274 and 3278 | Auto-retry remains armed while warmup remains non-error | PROVEN-ON-PAPER |
| S3 | false | false | null | warm | false | First-load health/warmup response, lines 1705-1712, 1721-1729, or 1752-1757 | Warmup countdown frame, lines 3274 and 3278-3296 | Tick and retry intervals, lines 1502-1516 | PROVEN-ON-PAPER |
| S4 | false | false | null | error | false | First-load warmup health can report startup error | Startup problem wall, lines 3275 and 3299-3310 | Retry button hard reload, lines 3305-3306 and 2558-2561 | PROVEN-ON-PAPER |
| S5 | false | false | set | null | false | First-load hard error after startup settling path is not taken | Blocking error wall, lines 3276 and 3327-3353 | Retry button hard reload, lines 3347-3348 and 2558-2561 | PROVEN-ON-PAPER |
| S6 | true | false | null | null | false | Successful first load or current-key cache hydrate, lines 1487-1500 and 1736-1745 | Normal grid | Filter/search/page/sort changes or refresh trigger a new request | PROVEN-ON-PAPER |
| S7 | true | true | null | null | true | Post-first-load key change starts fetch, lines 1665-1667 and 2612-2615 | Blocking load, line 3273 includes `libraryResultsStale` | Success, hard error, timeout, or warmup | PROVEN-ON-PAPER |
| S8 | true | false | set | null | true | Post-first-load non-abort error, lines 1771-1774 | Blocking error wall, line 3276 includes `libraryResultsStale` | Retry button hard reload | PROVEN-ON-PAPER |
| S9 | true | false | null | null | true | Post-first-load timeout AbortError after warmup probe returns null | Empty grid: no warmup, no load, no error, `visibleGames=[]` | None automatic; external filter change or hard reload only | DEFECT |
| S10 | true | false | null | warm | true | Post-first-load restart-window warmup hijack, lines 1725-1728 or 1752-1757 | Empty grid: warmup hidden by `!hasLoadedOnce`, no error | None automatic; retry interval blocked by line 1511 | DEFECT |
| S11 | true | false | null | error | true | Post-first-load warmup/status error set in stale world | Empty grid: startup problem hidden by `!hasLoadedOnce` | None automatic; startup-problem retry hidden | DEFECT |
| S12 | true | true | null | warm | true | User changes filter again while stuck warmup remains set | Blocking load, because line 3273 sees stale+loading | Fetch outcome; no auto-retry unless another state change occurs | NEEDS-LIVE-PROOF |
| S13 | true | false | set | null | false | Current key has cached/grid data, then post-first-load hard error occurs | Normal grid; blocking error hidden because not first-load or stale | Manual refresh/filter/search can retry; stale blank not present | PROVEN-ON-PAPER |
| S14 | true | false | null | warm | false | Current key has grid data, then warmup hijack occurs | Normal grid; warmup hidden because `hasLoadedOnce=true` and not stale | No auto-retry, but visible data remains; not the blank-grid defect | NEEDS-LIVE-PROOF |

Unreachable by definition:

- Any row with `hasLoadedOnce=false` and `libraryResultsStale=true` is unreachable because line 2612 requires `hasLoadedOnce`.
- Most `loading=true` plus `error=set` rows are transiently erased by line 1667 before the render gates matter.

Defect rows requiring fixes: S9, S10, S11.

## Recovery Machinery Inventory

| Mechanism | Evidence | Works For | Fails For |
| --- | --- | --- | --- |
| LocalStorage page cache hydrate | Lines 1487-1500 | Cached current-key pages; clears stale by setting `loadedLibraryPageCacheKey` | Cache miss for a new filter/search key |
| Loading overlay | Line 3273 | First load and stale fetch while `loading=true` | Terminal states after `finally` sets `loading=false` |
| Warmup countdown frame | Lines 3274 and 3278-3296 | First-load non-error warmup | Post-first-load stale warmup, because `!hasLoadedOnce` is false |
| Startup problem wall | Lines 3275 and 3299-3310 | First-load warmup error | Post-first-load stale warmup error |
| Warmup countdown tick | Lines 1502-1508 | First-load warmup | Post-first-load stale warmup |
| Warmup auto-retry | Lines 1510-1516 | First-load non-error warmup; increments `gamesReloadToken` | Post-first-load stale warmup; any warmup status `error` |
| `gamesReloadToken` fetch dependency | Lines 1800-1801 | Manual refresh and first-load auto-retry | Not reached by S9/S10/S11 because no retry interval is armed |
| Manual refresh button | Lines 1807-1822 and 3394 | Visible grid path | Not visible in the silent blank-grid terminal if no usable grid actions are exposed |
| Retry hard reload | Lines 2558-2561, 3305-3306, 3347-3348 | Visible startup problem and error walls | Not visible in S9/S10/S11 |
| Filter/search/page changes | Lines 2568-2583, 2620-2624 | Operator can cause another fetch | Not an explicit recovery path from a blank with no state explanation |

## Test Coverage Inventory

Existing relevant tests:

- `tests/frontend/launchboxLibraryFilterFreshness.test.js` lines 1-22 reads `LaunchBoxPanel.jsx` as text and asserts:
  - `loadedLibraryPageCacheKey`
  - `setLoadedLibraryPageCacheKey(libraryPageCacheKey)`
  - `libraryResultsStale`
  - stale results blank to `[]`
  - `showBlockingLoad` includes `libraryResultsStale`
  - `showBlockingError` includes `libraryResultsStale`
- `tests/frontend/launchboxBigBoxLaunchFeedback.test.js` lines 1-48 also reads `LaunchBoxPanel.jsx` as text, but covers Big Box launch feedback wiring, not LoRa loading states.
- Grep found React render tests under `frontend/src/__tests__/ConsoleWizardPanel.test.jsx`; no LaunchBoxPanel render/state-machine test was found.

Uncovered paths:

- Post-first-load stale fetch timeout abort with `AbortError`.
- Post-first-load stale fetch failure with warmup health available.
- Post-first-load stale warmup status `error`.
- Post-first-load stale hard error wall as an actual rendered path, not only a source string.
- Rapid filter A->B cancellation/race where an old fetch must not mark the new key loaded.
- Cached current-key hydrate followed by backend failure, to prove cache masks the failure intentionally rather than blanking.

Coverage verdict: DEFECT, COVERAGE GAP. The source-contract test proves a303c83's honest stale blanking, but it does not prove every terminal stale state has a visible exit.

## 32X Strict-Equality Rule-Out

Command used:

```powershell
rg -n "platform\s*(===|==)\s*platform|platform\s*(===|==)|\['platform'\]\s*(===|==)|\.platform\s*(===|==)|g\.platform\s*(===|==)|game\.platform\s*(===|==)|entry\.platform\s*(===|==)" backend/routers/launchbox.py backend/services/launchbox_parser.py backend/services/launchbox_json_cache.py backend/services/platform_names.py gateway/services/launchboxIndex.js gateway/services/platformResolver.js gateway/tools/launchbox.js gateway/routes/launchboxAI.js -S
```

Output:

```text
gateway/routes/launchboxAI.js:986:    ? platforms.filter(platform => typeof platform === 'string' && rule.platformPattern.test(platform))
gateway/services/platformResolver.js:52:    ? metadata.platforms.filter((platform) => typeof platform === 'string' && platform.trim())
gateway/services/platformResolver.js:250:      platforms: platformsPayload.filter((platform) => typeof platform === 'string' && platform.trim()),
gateway/services/platformResolver.js:298:    ? metadata.platforms.filter((platform) => typeof platform === 'string' && platform.trim())
gateway/services/launchboxIndex.js:309:  if (!existing.some(candidate => candidate.filename === entry.filename && candidate.platform === entry.platform)) {
```

Disposition:

- None of the grep hits are the live `/api/launchbox/games` filter path.
- `gateway/services/launchboxIndex.js:309` deduplicates video candidates by filename/platform; it does not filter the library query.
- `gateway/services/platformResolver.js` hits are input list filtering, not raw query equality.
- `gateway/routes/launchboxAI.js:986` tests a platform pattern against platform names for prompt resolution, not `/games` filtering.
- The live `/games` backend path normalizes or resolves before exact canonical matching; the exact match is against a live platform list after resolution, not against an unvalidated raw query.

Verdict: strict raw-query equality is not the cause of the LoRa stale blank-grid stranding defect. No backend/gateway 32X fix belongs in LORA-11.

## Three-Generation Interaction Map

| Generation | Purpose | Evidence | Interaction Finding |
| --- | --- | --- | --- |
| June-7 first-load warmup/countdown | Hide cold-start failures behind a warmup frame and auto-retry | Warmup effects lines 1502-1516; warmup gates lines 3274-3275; fetch warmup paths lines 1705-1712, 1721-1729, 1752-1757 | Correct for first load, but hard-gated on `!hasLoadedOnce`, so it cannot recover a stale blank after a prior successful load. |
| June-7 localStorage page cache | Serve recently cached library pages quickly | Cache read/write lines 1134-1175; hydrate effect lines 1487-1500 | Correctly clears the stale flag when the current key is cached. It does not help a cache miss for a new filter/search key. |
| a303c83 staleness blanking | Stop lying by showing old all-games data under a new selected filter | `loadedLibraryPageCacheKey` state line 1367; stale flag/visible games lines 2612-2615; blocking load/error gates lines 3273 and 3276 | Correctly blanks stale data and extends load/error walls, but did not extend timeout catch, warmup UI, startup-problem UI, or retry effects. This exposes pre-existing no-exit states as visible blank grids. |

## Proposed Fix Shape Formed Before Reading LORA-11

The minimal fix should complete the stale-as-first-load symmetry introduced by a303c83:

1. Add a ref mirror for `loadedLibraryPageCacheKey`, because catch handlers need closure-stable truth about whether the request still lacks current-key data.
2. In the active fetch closure, compute a current-request stale/empty condition such as `staleForThisFetch = loadedLibraryPageCacheKeyRef.current !== libraryPageCacheKey`.
3. Treat `!hasLoadedOnceRef.current || staleForThisFetch` as the recovery condition in catch branches for timeout abort, failed fetch, and first-load-style settling failures.
4. Change warmup tick and auto-retry effects from first-load-only to first-load-or-stale, using a derived condition like `needsBlockingLibraryRecovery = !hasLoadedOnce || libraryResultsStale`.
5. Change `showWarmupLoad` and `showStartupProblem` to render for first-load-or-stale.
6. Keep the existing post-first-load non-abort hard-error wall behavior; line 3276 already includes stale for blocking errors.
7. Add tests for stale timeout abort, stale warmup/restart-window, stale warmup error, stale hard-error wall, current-key cache hydrate, and A->B cancellation/race.
8. Do not change backend/gateway/platform resolver behavior for 32X in this order.

## LORA-11 Draft Agree/Disagree

The staged `LORA-11` draft was read only after forming the proposed fix shape above.

Agree:

- The draft's `loadedLibraryPageCacheKeyRef` and `staleForThisFetch` approach matches the audit fix shape.
- Expanding the catch branch gates from `!hasLoadedOnceRef.current` to first-load-or-stale directly addresses S9.
- Expanding the warmup tick and retry effects to include stale directly addresses S10.
- Expanding `showWarmupLoad` and `showStartupProblem` to include stale directly addresses S10 and S11.
- Leaving the success path, cancellation return, selected-index reset, and cache behavior alone is the right blast-radius limit.
- The draft correctly keeps 32X/platform reconciliation out of LORA-11.

Amend:

- Add an explicit test or assertion for stale `startupWarmup.status === 'error'` rendering the startup-problem wall. The state matrix identifies this as S11, a separate no-exit stale terminal state.
- When adding the ref mirror, update it at every site that mutates `loadedLibraryPageCacheKey`, including cache hydrate and fetch success, and consider a small comment explaining why React state is not enough inside the catch closure.
- If the tests remain source-contract tests, they should pin the exact predicates; if feasible, a mounted/fake-timer test is stronger because the defect is a runtime state combination.

Disagree:

- No material disagreement. The LORA-11 draft is consistent with this audit after adding the explicit S11 coverage note.

## Defect Fix List

Only these defect rows need product fixes:

- S9 TIMEOUT-ABORT: use current-key stale truth inside the catch and route stale aborts into warmup/error recovery instead of falling through with `error=null`.
- S10 RESTART-WINDOW warmup: allow stale warmup to render and arm the retry interval.
- S11 stale warmup error: allow stale warmup error to render the startup-problem wall with the existing retry button.
- Test coverage gap: add tests that cover the stale terminal states and A->B race.

No proposed fix for 32X/platform filtering in LORA-11.

## Verification

Pre-commit changed-file accounting, before staging:

```text
 M ROLLING_LOG.md
 M docs/golden-drive-execution-plan-2026-06-09.md
?? docs/audits/lora-loading-state-2026-06-12/
```

`git diff --check` was run after marking the new evidence file intent-to-add so the untracked file was included in whitespace checks.

```text
warning: in the working copy of 'ROLLING_LOG.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'docs/golden-drive-execution-plan-2026-06-09.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'docs/audits/lora-loading-state-2026-06-12/EVIDENCE.md', LF will be replaced by CRLF the next time Git touches it
```

Exit code: 0.
