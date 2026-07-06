# ORDER READY-GATE-01 — add a startup readiness gate to the frontend

**Mode:** PLAN MODE (re-read, plan, STOP on any mismatch before editing).
**One commit. ≤ 3 files. Hazard class: frontend UI (low — no backend changes).**
**Executor first read:** `CODE_STANDARD.md` (fail loud, don't lie, leave the why).

---

## WHY (the finding)

The backend publishes a readiness signal at `GET /health` (`routers/health.py:626-662`). When the backend is still warming up, it returns `{ "status": "warming_up", "ready": false, "startup_elapsed_s": <int> }`. When it errors, it returns `{ "status": "error", "ready": false, "startup_error": "<reason>" }`. When ready, it returns `{ "status": "ok", "ready": true, ... }`.

The gateway proxies this at `GET /api/health` (`gateway/routes/health.js`), wrapping the backend response inside `fastapi.details`. But the frontend **never gates on this signal**. The React app renders immediately — panels can show empty data because background services (library parse, media index, search index) haven't finished yet. The owner's complaint ("open a panel, nothing's ready") is a **UI-honesty** problem: the frontend needs to wait for `ready === true` before showing the main application.

An existing `useBackendHealth` hook in `hooks/useBackendHealth.js` is **unusable** — it depends on `@tanstack/react-query` which is not in `frontend/package.json`. This order builds a zero-dependency readiness gate using only React 18 APIs already available.

## EVIDENCE BASIS (live-tree reads, HEAD 5eeee5c)

- `backend/routers/health.py:626-662` — `GET /health` returns `ready`, `startup_status`, `startup_error`, `startup_elapsed_s`.
- `gateway/routes/health.js:46-67` — gateway proxies backend health inside `fastapi.details`; also returns `fastapi.connected` boolean.
- `frontend/src/main.jsx:61-71` — renders `<App />` inside `<BrowserRouter>` immediately, no gate.
- `frontend/src/App.jsx` — has `<Suspense fallback={<PageLoader />}>` but `PageLoader` is just "Loading..." text with no readiness awareness.
- `frontend/src/hooks/useBackendHealth.js` — imports `@tanstack/react-query` (not in `package.json`); only used internally by `useChat` — not imported anywhere else.
- `frontend/package.json` — dependencies: `react`, `react-dom`, `react-router-dom`, `@supabase/supabase-js`. No `@tanstack/react-query`.
- `frontend/src/components/Home.jsx:14` — fetches `/api/health` on mount but doesn't gate rendering.

## BLAST RADIUS (working behavior at risk + the fences that pin it)

- **At risk:** time-to-first-render for the user. **Fence:** the gate shows a purpose-built loading screen with an animated progress indicator and elapsed time — not a blank screen. The user sees something immediately.
- **At risk:** overlay/marquee modes that may not need readiness. **Fence:** the gate only wraps the main `<App />` render in `main.jsx`; overlay mode (`?mode=overlay`) is handled inside `App.jsx` after mount and will still function — it already fetches its own data and handles loading states.
- **At risk:** the existing `PageLoader` component in App.jsx. **Fence:** `PageLoader` remains unchanged for lazy-load Suspense fallbacks. The readiness gate is a separate component above `App.jsx`.
- **At risk:** nothing in the backend. **Fence:** this order is 100% frontend. No backend, gateway, or test files are modified.

---

## CHANGES (scope-fenced)

### Change 1 — new `StartupGate` component
File: `frontend/src/components/StartupGate.jsx` (new).

A self-contained React component that:
- Polls `GET /api/health` every 2 seconds with a 5-second timeout per request.
- Extracts readiness from the nested response: checks `data.fastapi?.details?.ready === true` (the gateway wraps backend health in `fastapi.details`). Falls back to `data.fastapi?.connected === true` if details aren't present.
- Shows three states:
  - **Warming up:** animated loading screen with elapsed time counter (seconds), themed to match the existing arcade aesthetic (`#0a0e1a` background, `#c8ff00` accent — matching the existing `PageLoader` in App.jsx).
  - **Error:** shows `startup_error` from the backend response, with a retry button.
  - **Ready:** renders `children` (the main `<App />`).
- Uses only `useState`, `useEffect`, `useRef`, `useCallback` — no external dependencies.
- Error display extracts `data.fastapi?.details?.startup_error` when available.
- On unmount, aborts any in-flight fetch and clears the polling interval.
- WHY comments on the polling interval and timeout choices.

### Change 2 — wrap `<App />` in the gate
File: `frontend/src/main.jsx`.

Replace:
```jsx
          <App />
```

With:
```jsx
          <StartupGate>
            <App />
          </StartupGate>
```

Add the import at the top:
```jsx
import StartupGate from './components/StartupGate'
```

### Change 3 — test the gate behavior
File: `frontend/src/__tests__/StartupGate.test.jsx` (new).

Since the frontend has no test runner configured (no vitest/jest in `package.json`), this file should be a **manual verification script** that can be run with `node` or used as a reference. Alternatively, if `vitest` is available through the root workspace, use it. **Check `node_modules/.bin/vitest` existence first.** If no test runner is available, create the test file anyway as documentation of expected behavior, but do not fail the verify step on it.

Expected test cases (documentational if no runner):
1. Renders loading state initially (before first health response).
2. Renders children when `ready === true`.
3. Shows error state when backend reports `startup_error`.
4. Cleans up interval/abort on unmount.

---

## DESIGN DECISIONS

**D-GATE-01: Poll `/api/health`, not `/health` directly.**
The frontend is served by the gateway on port 8787. `/api/health` is the gateway route that proxies to the backend. Direct `/health` would 404 on the gateway.

**D-GATE-02: Check `fastapi.details.ready`, not `fastapi.connected`.**
`fastapi.connected` only means the gateway got an HTTP response from the backend — it's true even during `warming_up`. The authoritative readiness signal is `ready === true` inside the backend's response, which the gateway nests under `fastapi.details`.

**D-GATE-03: 2-second poll interval.**
Fast enough to feel responsive (the user sees the transition within 2s of readiness), slow enough to not spam a warming backend. The backend's `/health` endpoint is lightweight (~0ms when not ready, avoids the heavyweight `_build_summary_payload` until `ready === true`).

**D-GATE-04: No new dependencies.**
The frontend `package.json` has only 4 dependencies. Adding `@tanstack/react-query` for one polling call would be over-engineering. A simple `setInterval` + `fetch` + `AbortController` pattern is appropriate.

**D-GATE-05: Match existing aesthetic.**
The existing `PageLoader` in App.jsx uses `#0a0e1a` background and `#c8ff00` text. The gate should use the same palette for visual continuity. Use `Orbitron` font (already loaded in `index.html`) for the branding.

---

## STOP-on-mismatch (halt the order and report)

- `frontend/src/main.jsx` does not render `<App />` at line 66.
- `frontend/src/App.jsx` does not contain a `PageLoader` component.
- `GET /api/health` response shape does not include `fastapi.details.ready`.
- `frontend/package.json` has added `@tanstack/react-query` (if so, use the existing hook instead).
- HEAD is not `5eeee5c`.

## Verify (paste verbatim)

```
node -e "require('fs').readFileSync('frontend/src/components/StartupGate.jsx', 'utf8')" && node -e "require('fs').readFileSync('frontend/src/main.jsx', 'utf8')" && echo "Files readable"
```

(Since this is a frontend-only change with no test runner configured, verification is limited to file readability and manual review. If `vitest` is available, also run: `npx vitest run frontend/src/__tests__/StartupGate.test.jsx --reporter=verbose`)

## Commit (one commit)

```
READY-GATE-01: add startup readiness gate to block UI until backend reports ready

New StartupGate component polls /api/health and shows an animated loading
screen while the backend warms up.  Renders the main App only when
fastapi.details.ready === true.  No new dependencies.  Matches existing
arcade aesthetic (#0a0e1a/#c8ff00/Orbitron).
```

## Out of scope (do NOT do in this order)

- Do not modify the backend `/health` endpoint.
- Do not modify the gateway health route.
- Do not add Dewey index status to `/health` (separate concern).
- Do not install `@tanstack/react-query` or any new npm packages.
- Do not modify `useBackendHealth.js` (dead code, uses unavailable dependency).
- Do not add loading states to individual panels (they have their own).
- Do not change `App.jsx` beyond what's strictly needed for the gate integration (which is nothing — the gate wraps it from `main.jsx`).
