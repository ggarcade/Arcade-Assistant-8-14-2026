# ORDER LORA-ALLGAMES-CLEAR-01 — make All Games actually clear all filters

**Mode:** PLAN MODE (re-read, plan, STOP on any mismatch before editing).
**One commit. ≤ 3 files. Hazard class: frontend UI state (low — no backend changes).**
**Executor first read:** `CODE_STANDARD.md` (fail loud, don't lie, leave the why).

---

## WHY (the finding)

The sidebar "All Games" button at `LaunchBoxPanel.jsx:3556` resets `platformFilter` to `'All'` and `genreFilter` to `'All'`, but **ignores** `searchQuery`, `yearFilter`, `sortBy`, and `sortOrder`. After a user searches for "pac" and then clicks "All Games", the platform and genre badges clear but the search text remains active — the grid still shows only search results while the sidebar highlights "All Games." This is a **lie**: the UI says "All Games" but the data says "search results for pac."

The same evidence file (LORA-12-AUDIT §3, line 155) flags this as LATENT: "if search or decade is active, All Games does not clear it, so the page can still look filtered while the sidebar says All Games."

Additionally, the filter bar (platform/genre/year/sort dropdowns at lines 3612–3631 and search input at 3482–3488) has **no "Clear All Filters" affordance**. Once a user has combined platform + genre + year + search, the only way to clear all four is to manually reset each one (or click All Games for only two of them). An explicit reset button next to the search bar is the standard UX pattern.

## EVIDENCE BASIS (live-tree reads, HEAD 7e58e38)

- `LaunchBoxPanel.jsx:3554-3561` — sidebar All Games button: `setPlatformFilter('All'); setGenreFilter('All')` — no `setSearchQuery`, `setYearFilter`, `setSortBy`, `setSortOrder`.
- `LaunchBoxPanel.jsx:1437-1444` — all filter state declarations: `platformFilter`, `genreFilter`, `yearFilter`, `sortBy`, `sortOrder`, `searchQuery`, `debouncedSearchQuery`, `currentPage`.
- `LaunchBoxPanel.jsx:2728-2731` — page/card reset effect on any filter change: `setCurrentPage(1); setSelectedGameIndex(0)`.
- `LaunchBoxPanel.jsx:3482-3488` — search input: no clear/X button, user must manually select and delete text.
- `LaunchBoxPanel.jsx:3612-3631` — filter dropdowns: no "Clear All" button adjacent.
- `LaunchBoxPanel.jsx:2675-2695` — filter change handlers: each resets only its own dimension.

## BLAST RADIUS (working behavior at risk + the fences that pin it)

- **At risk:** All Games button behavior change. **Fence:** the button currently resets platform and genre. This change adds search, year, and sort resets to the same click handler. Users who expected All Games to preserve search/year filters will see them cleared — this is the **correct** behavior (the button says "All Games," not "All Platforms and Genres"). The `currentPage` and `selectedGameIndex` reset already fires from the effect at line 2728-2731 because the filter state changes, so no separate page reset is needed.
- **At risk:** sort defaults. **Fence:** the reset goes to `sortBy='lastPlayed'` and `sortOrder='asc'`, which are the initial values declared at lines 1440-1441. This matches the component's initial mount state.
- **At risk:** the memoized `libraryPageCacheKey` that drives fetches. **Fence:** the key already includes all six filter dimensions (line 1446-1463), so clearing them all produces the correct cache key for the unfiltered first page.
- **At risk:** voice/chat browse paths. **Fence:** voice browse goes through `conversation_engine.js` and `launchboxAI.js`, which do NOT use `setPlatformFilter` or the sidebar — they are completely separate data flows. No change to those paths.

---

## CHANGES (scope-fenced)

### Change 1 — make All Games clear all filter state

File: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`.

Replace the All Games button's inline `onClick` handler (line 3556):

```jsx
onClick={() => { setPlatformFilter('All'); setGenreFilter('All') }}
```

With:

```jsx
onClick={() => {
  // WHY(LORA-ALLGAMES-CLEAR-01): the old handler only cleared platform
  // and genre, leaving search/year/sort active while the sidebar said
  // "All Games." That was a lie (Rule 2). Clear all filter dimensions
  // so "All Games" means all games.
  setPlatformFilter('All')
  setGenreFilter('All')
  setYearFilter('All')
  setSortBy('lastPlayed')
  setSortOrder('asc')
  setSearchQuery('')
}}
```

### Change 2 — add a "Clear Filters" button to the filter bar

File: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`.

Add a new memoized handler near the other filter handlers (~line 2695):

```jsx
const handleClearAllFilters = useCallback(() => {
  // WHY(LORA-ALLGAMES-CLEAR-01): provides an explicit affordance to reset
  // all filter dimensions from the filter bar, not just the sidebar. This
  // is the standard UX pattern for combined multi-filter interfaces.
  setPlatformFilter('All')
  setGenreFilter('All')
  setYearFilter('All')
  setSortBy('lastPlayed')
  setSortOrder('asc')
  setSearchQuery('')
}, [])
```

Add a conditional "Clear Filters" button in the filter bar area. After the sort dropdown (after line ~3631), render a clear button only when any filter is active:

```jsx
{(platformFilter !== 'All' || genreFilter !== 'All' || yearFilter !== 'All' || searchQuery || sortBy !== 'lastPlayed') && (
  <button
    type="button"
    className="lora-clear-filters-btn"
    onClick={handleClearAllFilters}
    aria-label="Clear all filters"
  >
    Clear Filters
  </button>
)}
```

### Change 3 — add minimal CSS for the clear button

File: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` (inline style) OR `frontend/src/panels/launchbox/LaunchBoxPanel.css`.

Check which pattern the existing filter bar uses. If the dropdowns are styled with a `.lora-filter-select` class in the CSS file, add the clear button style there:

```css
.lora-clear-filters-btn {
  background: transparent;
  border: 1px solid rgba(200, 255, 0, 0.3);
  color: #c8ff00;
  font-size: 0.75rem;
  padding: 4px 10px;
  border-radius: 4px;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s;
  white-space: nowrap;
}

.lora-clear-filters-btn:hover {
  background: rgba(200, 255, 0, 0.1);
  border-color: rgba(200, 255, 0, 0.6);
}
```

### Change 4 — new test to pin the behavior

File: `tests/frontend/launchboxAllGamesClear.test.js` (new).

Source-contract test style (matching the existing `launchboxLibraryFilterFreshness.test.js` pattern). Cases:

1. **THE PIN:** All Games onClick handler contains `setSearchQuery('')` — proves search is cleared.
2. All Games onClick handler contains `setYearFilter('All')` — proves decade is cleared.
3. All Games onClick handler contains `setSortBy('lastPlayed')` — proves sort is reset.
4. All Games onClick handler contains `setSortOrder('asc')` — proves sort order is reset.
5. `handleClearAllFilters` handler exists and contains all 6 state resets.
6. "Clear Filters" button exists in the JSX with `onClick={handleClearAllFilters}`.

---

## DESIGN DECISIONS

**D-CLEAR-01: Reset sort to `lastPlayed/asc`, not `title/asc`.**
The component initializes with `sortBy='lastPlayed'` and `sortOrder='asc'` at lines 1440-1441. "All Games" should return to the same state as a fresh mount, not a different default.

**D-CLEAR-02: Clear search text, not just debounced query.**
Clearing `searchQuery` (the controlled input value) also clears `debouncedSearchQuery` after the 300ms debounce window, which is what the fetch effect reads. Clearing the input text directly gives the user immediate visual feedback that the search was reset.

**D-CLEAR-03: Show "Clear Filters" only when filters are active.**
Avoids a permanent button that does nothing on the default view. The condition checks all four filter dimensions plus sort — any deviation from defaults shows the button.

---

## STOP-on-mismatch (halt the order and report)

- `setPlatformFilter('All'); setGenreFilter('All')` is not the current All Games handler at line ~3556.
- Filter state declarations (`platformFilter`, `genreFilter`, `yearFilter`, `sortBy`, `sortOrder`, `searchQuery`) are not at lines ~1437-1444.
- The filter dropdowns are not at lines ~3612-3631.
- HEAD is not `7e58e38`.

## Verify (paste verbatim)

```
npx jest tests/frontend/launchboxAllGamesClear.test.js tests/frontend/launchboxLibraryFilterFreshness.test.js tests/frontend/launchboxLibraryFilterRecovery.test.js --verbose
```

(Cross-suite: includes both existing filter test suites to verify no regressions, plus the new test.)

## Commit (one commit)

```
LORA-ALLGAMES-CLEAR-01: make All Games clear all filter dimensions + add Clear Filters button

All Games sidebar button now resets search, year, sort, platform, and genre
(was only platform + genre — a lie per Rule 2). New "Clear Filters" button
appears in the filter bar when any non-default filter is active. Source-contract
test pins the six-dimension reset.
```

## Out of scope (do NOT do in this order)

- Do not implement a "starts with letter" filter (product gap, separate feature).
- Do not modify voice/chat browse paths in `conversation_engine.js` or `launchboxAI.js`.
- Do not change the backend `/games` endpoint.
- Do not modify the LORA-11 recovery paths or the fetch-success ref mirror (already fixed in LORA-13).
- Do not add a mounted React component test (infrastructure not set up; source-contract only).
- Do not change `frontend/dist` build output.
