# OVERLAY-1-AUDIT Evidence: Dewey Overlay Visible At Boot

Executor: Codex
Order: OVERLAY-1-AUDIT
Execution date: 2026-06-13
Work-order folder date: 2026-06-12
Mode: read-only evidence sweep, with this evidence file as the only allowed write

## Scope And Source Of Truth

- `CODE_STANDARD.md` was read first.
- Local order source: `docs/golden-drive-execution-plan-2026-06-09.md`, section `OVERLAY-1-AUDIT`.
- NotebookLM check: Architecture Master Index, Master Project Log, and Dewey notebook did not contain newer `OVERLAY-1-AUDIT` guidance. The local plan doc governs.
- Starting branch and HEAD matched the order preamble: `chore/golden-prep-2026-06`, `1a46a99`.
- Known dirty files at start were the advisor docs only: `ROLLING_LOG.md` and `docs/golden-drive-execution-plan-2026-06-09.md`.
- No services were started, stopped, or restarted. No emulator was launched. No product code, tests, config, runtime state, or `frontend/dist` files were edited.

## Observed Log Block

Evidence file: `.aa\logs\dewey-overlay.log`

```text
============================================================
[INFO] Dewey overlay wrapper starting at Fri 06/12/2026 21:38:55.26
[INFO] Repo: W:\Arcade Assistant Master Build\Arcade Assistant Local
[INFO] Drive root: W:\Arcade Assistant Master Build
[INFO] Identity root: W:\Arcade Assistant Master Build\Arcade Assistant Local
[INFO] Electron: W:\Arcade Assistant Master Build\Arcade Assistant Local\frontend\node_modules\.bin\electron.cmd
[INFO] Entry: W:\Arcade Assistant Master Build\Arcade Assistant Local\frontend\electron\main.cjs

[Dewey] HUD overlay created - \ to toggle, Ctrl+\ to quit
[Dewey] summon global shortcut \ LIVE (registerReturned=true, isRegistered=true) Backend-WS hotkey path remains available if the Electron accelerator is not live.
[Dewey] quit global shortcut Ctrl+\ LIVE (registerReturned=true, isRegistered=true)
[Dewey] Hotkey WS connected: ws://127.0.0.1:8787/ws/hotkey?device=2b090030-c657-4fa7-9736-3277f595b087&panel=dewey_overlay
[Dewey] HUD hidden (source=overlay_close_button, wasExpanded=false)
```

The log contains no `[Dewey] HUD shown (...)` line and no `[Dewey] Existing overlay instance activated and reset to Dewey` line in this block. That matters because the explicit reveal/toggle path logs `HUD shown` from `frontend/electron/main.cjs` line 287, and the duplicate-instance activation path logs at line 458.

## Mechanism Reconstruction

Verdict: DEFECT, CONFIRMED.

The overlay became visible because `start-aa.bat` now starts the Electron sidecar during boot, and `frontend/electron/main.cjs` creates a top-level `BrowserWindow` without any startup hidden option or startup hide call.

Sequence:

1. `start-aa.bat` defines `DEWEY_OVERLAY_ENTRY` and `DEWEY_OVERLAY_LOG` at lines 16-17, checks `scripts\run-dewey-overlay.bat --check` at lines 135-140, then calls `:ensure_dewey_overlay` at lines 173-174.
2. `:ensure_dewey_overlay` starts the sidecar when the process is not already running: `start "AA-DeweyOverlay" /min %ComSpec% /c call "%REPOROOT%scripts\run-dewey-overlay.bat"` at line 232, then waits up to 15 seconds for a process whose command line contains `frontend\electron\main.cjs` at lines 253-270.
3. `scripts/run-dewey-overlay.bat` writes the wrapper evidence block to `.aa\logs\dewey-overlay.log` at lines 59-66 and runs Electron with `frontend\electron\main.cjs` at line 69.
4. `frontend/electron/main.cjs` takes a singleton lock at lines 16-21, then `app.whenReady()` calls `createWindow()`, `registerShortcuts()`, and `connectHotkeyBridge()` at lines 461-479.
5. `createWindow()` constructs the `BrowserWindow` at lines 132-150. The options include `alwaysOnTop`, `skipTaskbar`, `transparent`, `opacity`, and `backgroundThrottling: false`, but there is no `show: false` option in the constructor.
6. The sidecar's tracked startup state says `let isVisible = true` at line 45. There is no startup call to `win.hide()` or `win.setIgnoreMouseEvents(true)` before the constructor-created window is available on screen. The only hide call is inside the visible-state branch of `toggleHud()` at lines 249-252.
7. The observed log line `[Dewey] HUD overlay created - \ to toggle, Ctrl+\ to quit` is produced by `createWindow()` at line 187.
8. The shortcut registration lines in the log are produced by `registerShortcuts()` lines 402-419 and `logShortcutRegistrationVerdict()` lines 422-443.
9. The WebSocket connection line is produced by `connectHotkeyBridge()` line 363 after it builds the gateway URL at lines 190-205.
10. The final observed line `[Dewey] HUD hidden (source=overlay_close_button, wasExpanded=false)` is produced by the hide branch at line 268. The source value `overlay_close_button` comes from `handleOverlayCommand(...__overlay_cmd=hide...)`, which calls `toggleHud('overlay_close_button')` at lines 308-314.

Important negative evidence:

- The observed log block has no `HUD shown` line, so there is no proof of a global-shortcut or backend-WS reveal event during boot.
- The observed log block has no duplicate-instance activation line, so there is no proof that a second sidecar launch made the window visible.
- The code path that best explains the field report is the constructor-created window plus `isVisible=true`, not a later summon event.

## Visibility Path Enumeration

| Path | Code Evidence | Condition | Observed In 21:38 Block | Finding |
| --- | --- | --- | --- | --- |
| Initial window creation | `BrowserWindow` constructor at `frontend/electron/main.cjs` lines 132-150; `isVisible=true` at line 45; no `show: false`; `createWindow()` called at line 477 | Any successful sidecar process start | Yes: `HUD overlay created` | Primary mechanism for boot-visible overlay |
| Explicit reveal helper | `forceRevealWindow()` calls `win.setAlwaysOnTop`, `win.show()`, and `win.moveTop()` at lines 99-104 | Called from toggle show branch after a 50 ms timer | No `HUD shown` line | Not the observed boot mechanism |
| Toggle hide branch | `toggleHud()` hides when `isVisible` is true at lines 249-268 | Backslash, backend WS, or close-button hide while sidecar state says visible | Yes: close button hide line | Confirms the operator closed an already visible overlay |
| Toggle show branch | `toggleHud()` sets mouse events false, bounds, then calls `forceRevealWindow()` and dispatches `aa:overlay-revealed` at lines 269-291 | Backslash or backend WS while sidecar state says hidden | No | Preserved summon path, not the boot cause |
| Global shortcut | Backslash registered at lines 402-405; shortcut self-check logged at lines 422-443 | Operator presses backslash and Electron accelerator is live | No `HUD shown` line | Can reveal after hidden; not proven during boot |
| Backend WS hotkey | Sidecar connects to `/ws/hotkey` at lines 190-205 and handles `hotkey_pressed` at lines 375-384 | Gateway/backend broadcasts a hotkey event while sidecar is connected | No `HUD shown` line | Fallback reveal path, not observed during boot |
| Close-button hide | URL command parser handles `__overlay_cmd=hide` at lines 295-315 | Renderer navigates/opens a hide command, usually from close button | Yes | Hide path only; it did not cause visibility |
| Expand command | `__overlay_cmd=expand` applies full bounds, enables mouse events, loads target, focuses, and sets `isVisible=true` at lines 317-330 | Renderer opens an expand handoff target | No | Can make an already visible overlay interactive/full screen; hidden-state unhide behavior needs live proof because no `show()` call appears |
| Second-instance handler | Existing instance resets, enables mouse events, moves top, focuses, and sets `isVisible=true` at lines 449-458 | A second Electron process is launched while the singleton is already held | No duplicate line | Candidate activation path; not observed in this boot block |
| Load retry | `did-fail-load` retries `win.loadURL()` at lines 160-168 | Gateway is not ready yet | Not present in log | Reloads content only; no show/hide/focus call |
| Lifecycle cleanup | `will-quit` unregisters shortcuts and closes WS at lines 482-493; `window-all-closed` quits at lines 495-497 | App exits | Not relevant | Does not show overlay |

## Sidecar Launch Path Enumeration

| Launch Path | Code Evidence | Condition | Duplicate Behavior |
| --- | --- | --- | --- |
| Production boot path: `start-aa.bat` -> wrapper | `start-aa.bat` lines 135-140 checks wrapper; lines 173-174 ensure overlay; lines 222-242 reuse or start `AA-DeweyOverlay`; lines 244-270 detect/wait by `frontend\electron\main.cjs` command line | Normal `start-aa.bat` boot after gateway listener answers | `start-aa.bat` tries to reuse an existing process first. If a race still launches a duplicate, Electron singleton code handles it. |
| Wrapper direct path | `scripts/run-dewey-overlay.bat` resolves repo/drive roots at lines 9-17, resolves Electron/entry/log at lines 19-24, validates entry/runtime at lines 26-48, writes log and calls Electron at lines 59-71 | Called by `start-aa.bat` or manually by operator | Wrapper itself does not prevent duplicates; line 67 says Electron owns duplicate protection. |
| Electron singleton lock | `app.requestSingleInstanceLock()` at line 16; duplicate process logs and exits at lines 17-21; primary receives `second-instance` at lines 449-458 | Any second sidecar process while one is already running | Duplicate process exits; existing process is activated/reset by the primary handler. |
| Backend direct bootstrap | `backend/routers/hotkey.py` `_ensure_dewey_overlay_sidecar()` lines 38-85 starts Electron detached with either local `electron.cmd` or `electron`; stdout/stderr go to `DEVNULL` at lines 77-78 | Hotkey event when no backend WS clients exist, or manual `/api/hotkey/bootstrap-overlay` | Does not write `.aa\logs\dewey-overlay.log` because it bypasses the wrapper; duplicate handling falls to Electron singleton. |
| Backend hotkey emit bootstrap | `_emit_hotkey_event()` boots overlay when `len(active_connections) == 0` at lines 158-167, then emits `hotkey_pressed` at lines 172-175 | Backend hotkey manager or trigger endpoint emits while no direct backend WS clients are connected | Can race with `start-aa.bat`, but only if a hotkey/diagnostic event occurs during boot. |
| Backend manual trigger | `/api/hotkey/trigger` calls `_emit_hotkey_event(apply_activity_guard=False)` at lines 212-218 | Operator/developer hits diagnostic endpoint | Can start overlay if no active backend WS clients. |
| Backend manual bootstrap | `/api/hotkey/bootstrap-overlay` calls `_ensure_dewey_overlay_sidecar()` at lines 235-244 | Operator/developer hits diagnostic endpoint | Can launch a duplicate; Electron singleton handles it. |
| Backend keyboard listener | Startup event starts the manager only when `V2_HOTKEY_LAUNCHER=true` at lines 250-260 | Env flag enabled and backend starts successfully | If enabled, hotkey events can trigger the backend emit/bootstrap path. |
| Gateway hotkey bridge | `gateway/server.js` initializes the hotkey bridge at line 428; `gateway/ws/hotkey.js` enables it only when `V2_HOTKEY_LAUNCHER === 'true'` at lines 23-29; bridge connects backend WS at lines 90-145 | Gateway V2 hotkey bridge enabled | Gateway does not start Electron directly. It calls backend `/api/hotkey/bootstrap-overlay` when it receives a `hotkey_pressed` event and has zero frontend clients at lines 185-220. |

During a no-input `start-aa.bat` boot, the code path that should execute is the production boot path. The backend/gateway bootstrap paths require a hotkey event or diagnostic endpoint. The observed log block contains one wrapper start and no duplicate-instance log, so the local evidence does not show a second launch during the incident.

## Input Behavior

Compact bounds:

- `WINDOW_WIDTH = 420`, `WINDOW_HEIGHT = 700`, `MARGIN_RIGHT = 24`, and `MARGIN_BOTTOM = 48` are defined at `frontend/electron/main.cjs` lines 28-32.
- `getCompactBounds()` positions the compact overlay at `workArea.x + workArea.width - WINDOW_WIDTH - MARGIN_RIGHT` and `workArea.y + workArea.height - WINDOW_HEIGHT - MARGIN_BOTTOM` at lines 73-80.
- Result: compact mode covers a 420 x 700 rectangle in the bottom-right work area, inset 24 px from the right edge and 48 px from the bottom edge of the display nearest the cursor.

Always-on-top and fullscreen behavior:

- Constructor sets `alwaysOnTop: true` and `skipTaskbar: true` at lines 139-140.
- After creation, `win.setAlwaysOnTop(true, 'screen-saver')` at line 153 floats it above fullscreen apps when possible.
- `win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true })` at line 155 keeps it visible across workspaces/fullscreen contexts.

Focus behavior:

- `forceRevealWindow()` intentionally does not call `win.focus()` at lines 103-106.
- The expand command does call `win.focus()` at line 327.
- The second-instance handler calls `win.focus()` at line 456.
- The constructor options do not include `focusable: false`, `show: false`, or a startup no-focus option. No local evidence proves focus state during the observed boot; only visibility and click interception are proven from code and the close-button log.

Mouse behavior:

- Hide branch sets `win.setIgnoreMouseEvents(true)` then `win.hide()` at lines 249-252.
- Show branch sets `win.setIgnoreMouseEvents(false)` at line 271 before showing.
- Expand command sets `win.setIgnoreMouseEvents(false)` at line 324.
- Second-instance handler sets `win.setIgnoreMouseEvents(false)` at line 454.
- There is no startup `win.setIgnoreMouseEvents(true)` before the window is created visible.

Conclusion:

- On boot, the compact overlay is a transparent, frameless, always-on-top window in the bottom-right 420 x 700 display region.
- Because startup has no `show:false`, no startup `hide()`, and no startup `setIgnoreMouseEvents(true)`, it can receive clicks in that region until hidden.
- The log line `HUD hidden (source=overlay_close_button, wasExpanded=false)` proves the overlay received the operator's close-button interaction after becoming visible.

## Existing Coverage And Gaps

Existing tests:

- `tests/test_preflight_appliance.py` lines 268-277 statically pins that `start-aa.bat` checks and starts the Dewey overlay sidecar and names `dewey-overlay.log`.
- `tests/test_preflight_appliance.py` lines 280-293 statically pins wrapper fail-loud behavior and log path.
- `tests/test_preflight_appliance.py` lines 296-301 statically pins stop-script overlay cleanup.
- `tests/frontend/deweyPanelA1Contracts.test.js` lines 52-60 pins boot-frame strings and overlay reveal/hidden event strings.
- `tests/frontend/deweyPanelA1Contracts.test.js` lines 70-78 pins backslash and Ctrl+backslash accelerators.
- `tests/frontend/deweyPanelA1Contracts.test.js` lines 81-90 pins overlay voice arm/disarm wiring by source string.
- `tests/frontend/deweyOverlayVoiceArm.test.js` lines 17-53 tests the pure arm/disarm predicates.

Coverage gaps:

- No test pins `BrowserWindow` startup as hidden.
- No test pins initial `isVisible=false`.
- No test rejects constructor-created boot visibility.
- No test distinguishes boot-start hidden behavior from summon-triggered reveal behavior.
- No test covers duplicate second-instance behavior preserving hidden-at-boot design.

## Remediation Plan Only

The fix order should make boot launches hidden until summon, while preserving summon, quit, arm-on-summon, boot frame, backend-WS fallback, and singleton behavior.

Recommended implementation shape:

1. In `frontend/electron/main.cjs`, add explicit launch intent:
   - `start-aa.bat` / `scripts/run-dewey-overlay.bat` boot path should launch with a hidden-start intent such as `--start-hidden` or `AA_DEWEY_OVERLAY_START_HIDDEN=1`.
   - Backend hotkey bootstrap path should launch with a reveal-on-ready intent, because that path is a summon fallback when the sidecar was not already live.
   - Manual diagnostic bootstrap should report which intent it used.

2. In `frontend/electron/main.cjs`, make hidden boot explicit:
   - Initialize `isVisible` from launch intent instead of hard-coded `true` at line 45.
   - Add `show: false` to the `BrowserWindow` constructor for hidden-start launches near lines 132-150.
   - Set mouse pass-through for hidden-start launches before or immediately after creation, using the same `setIgnoreMouseEvents(true)` behavior currently used by the hide branch at line 250.
   - Keep `win.loadURL(GATEWAY_URL)` at line 158 so the renderer can hydrate while hidden.
   - Keep `backgroundThrottling: false` at lines 147-148 so the hidden renderer stays warm for reveal.

3. Preserve the existing reveal contract:
   - Keep the show branch's `forceRevealWindow()` and `aa:overlay-revealed` dispatch at lines 269-291.
   - Keep the hide branch's `aa:overlay-hidden` dispatch at lines 249-268.
   - Keep the close-button `__overlay_cmd=hide` command at lines 308-314.
   - Keep backslash and Ctrl+backslash registration at lines 402-419.

4. Preserve first-hotkey fallback when the sidecar is not running:
   - Either pass a reveal-on-ready launch intent from `backend/routers/hotkey.py` `_ensure_dewey_overlay_sidecar()` lines 59-80 when bootstrapped by a hotkey, or change the gateway/backend bridge to replay the pending hotkey after the new sidecar connects.
   - The current gateway fallback does not directly launch Electron; it asks backend `/api/hotkey/bootstrap-overlay` at `gateway/ws/hotkey.js` lines 201-204. The fix should preserve that separation.

5. Fix duplicate activation semantics:
   - The `second-instance` handler at lines 449-458 currently activates/focuses the existing overlay. For boot-reuse duplicate launches, the fix should not reveal a hidden overlay.
   - If second-instance reveal is still desired for an explicit summon fallback, pass an explicit command/source and log it. Do not let a plain duplicate boot start become a reveal.

6. Tests to add or extend:
   - Add a static Electron sidecar contract test that asserts hidden-start launch intent, `show: false` for hidden starts, initial hidden state, startup mouse pass-through, and no boot-path `focus()`.
   - Extend `tests/test_preflight_appliance.py` to assert `start-aa.bat` or `scripts/run-dewey-overlay.bat` passes the hidden-start intent while preserving `--check`, `AA-DeweyOverlay`, and `.aa\logs\dewey-overlay.log`.
   - Add or extend backend/gateway tests so hotkey bootstrap still produces a reveal-on-ready or replayed-hotkey path when no sidecar client is connected.
   - Keep existing `tests/frontend/deweyPanelA1Contracts.test.js` and `tests/frontend/deweyOverlayVoiceArm.test.js` passing; add assertions that `aa:overlay-revealed` still drives boot-frame dismissal, runtime subject seeding, and voice auto-arm.

Behaviors that must not regress:

- Backslash summon remains the canonical global shortcut.
- Ctrl+backslash still quits the overlay.
- Backend-WS fallback remains available when the Electron accelerator is not live.
- `aa:overlay-revealed` still fires on real reveals so Dewey's boot frame, runtime subject seeding, and voice auto-arm continue to work.
- `aa:overlay-hidden` still fires on hide so voice capture disarms.
- The renderer still loads in overlay mode at `/assistants?agent=dewey&mode=overlay`.
- Startup remains fail-loud if Electron or `frontend/electron/main.cjs` is missing.

## Verification

`git status --short` before staging:

```text
 M ROLLING_LOG.md
 M docs/golden-drive-execution-plan-2026-06-09.md
?? docs/audits/overlay-boot-reveal-2026-06-12/
```

`git diff --check` was run after marking this evidence file intent-to-add so the new Markdown was included:

```text
warning: in the working copy of 'ROLLING_LOG.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'docs/golden-drive-execution-plan-2026-06-09.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'docs/audits/overlay-boot-reveal-2026-06-12/EVIDENCE.md', LF will be replaced by CRLF the next time Git touches it
```

Exit code: 0.
