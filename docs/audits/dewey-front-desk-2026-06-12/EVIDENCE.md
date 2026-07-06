# DEWEY-14-AUDIT Evidence - Dewey Front Desk Chain

Executor: Codex
Date: 2026-06-12
Repo: `W:\Arcade Assistant Master Build\Arcade Assistant Local`
Branch: `chore/golden-prep-2026-06`
Baseline HEAD: `4361608`

## Scope Fence

This audit is read-only for product code, runtime state, services, emulators,
plugin DLLs, configuration, and `frontend/dist`.

Only this evidence artifact was written:

`docs/audits/dewey-front-desk-2026-06-12/EVIDENCE.md`

No service was started, stopped, or restarted by this audit. No emulator was
launched. No DLL, runtime-state file, environment file, installer, or
`frontend/dist` file was edited.

## Source Of Truth Guard

- `CODE_STANDARD.md` was read first. Binding rules applied here: fail loud,
  do not lie, leave the why, and verify before claiming.
- The local plan doc was reread as source of truth:
  `docs/golden-drive-execution-plan-2026-06-09.md`.
- Standing Rules were checked at lines 68-134, including rule 8 plan-doc
  precedence, rule 9 report shape, and rule 10 evidence basis and blast radius.
- The DEWEY-14-AUDIT order was checked at lines 3241-3345.
- NotebookLM was queried for the relevant fresh DEWEY-14 thread. The checked
  notebooks did not contain the current DEWEY-14/backslash/runtime thread, so
  the local plan and rolling log governed.
- Starting state was confirmed with `pwd`, `git branch`, and
  `git status --short`. The only dirty files at baseline were:
  `ROLLING_LOG.md` and `docs/golden-drive-execution-plan-2026-06-09.md`.

## Evidence Basis

Every verdict below is based on one or more of:

- repo source with file and line evidence;
- tracked launcher/package evidence;
- static `frontend/dist` artifact inspection;
- read-only runtime-state file inspection;
- read-only LaunchBox plugin file/hash/log inspection;
- read-only process inspection.

Anything that requires a live operator action, a physical key press, microphone
capture, live Electron accelerator registration, live LaunchBox startup, or
backend/gateway process state is marked `NEEDS-LIVE-PROOF`.

## Blast Radius

The audit touched only documentation evidence. Product behavior remains exactly
as it was before this audit. The proposed fixes list is advisory for DEWEY-15
and was not implemented here.

## Verdict Key

- `PROVEN-ON-PAPER`: source, tracked artifacts, and/or existing tests prove the
  chain link as written, but no new live execution is implied.
- `NEEDS-LIVE-PROOF`: source is present, but the link depends on current
  machine/process/operator state and must be verified live.
- `DEFECT`: the repo/runtime evidence disagrees with the intended chain, or the
  chain has a concrete gap.

## Per-Link Verdict Matrix

| Link | Verdict | Evidence | Why |
| --- | --- | --- | --- |
| Electron summon and quit registration | `NEEDS-LIVE-PROOF` | `frontend/electron/main.cjs:37-38`, `frontend/electron/main.cjs:402-419`, `frontend/electron/main.cjs:422-443` | Source registers `\` for summon and `Ctrl+\` for quit, and logs a self-check verdict. Actual accelerator liveness depends on the Electron sidecar being running and able to own the global shortcut on the live Windows desktop. |
| Electron overlay hidden/revealed dispatch | `PROVEN-ON-PAPER` | `frontend/electron/main.cjs:215-291` | Source deduplicates global-shortcut/backend-WS events, dispatches `aa:overlay-hidden` and `aa:overlay-revealed`, and logs hidden/shown transitions with source detail. |
| Electron hotkey WebSocket client | `NEEDS-LIVE-PROOF` | `frontend/electron/main.cjs:190-205`, `frontend/electron/main.cjs:352-395` | Source builds `/ws/hotkey?device=...&panel=dewey_overlay`, logs connection/close/error, and toggles on `hotkey_pressed`. Live proof requires gateway/backend processes and sidecar connectivity. |
| Backend keyboard listener | `NEEDS-LIVE-PROOF` | `backend/services/hotkey_manager.py:16-32`, `backend/services/hotkey_manager.py:53-102`, `backend/routers/hotkey.py:247-260` | Source default hotkey is `\`, but listener startup is gated by `V2_HOTKEY_LAUNCHER=true` and may require administrator privilege. |
| Backend sidecar bootstrap | `NEEDS-LIVE-PROOF` | `backend/routers/hotkey.py:38-85`, `backend/routers/hotkey.py:137-181`, `backend/routers/hotkey.py:235-244` | Source can start `frontend/electron/main.cjs` through `frontend/node_modules/.bin/electron.cmd` or PATH `electron`, then broadcasts `hotkey_pressed`. Live proof requires the backend listener to be enabled and the local Electron runtime to start successfully. |
| Gateway hotkey bridge | `NEEDS-LIVE-PROOF` | `gateway/ws/hotkey.js:23-29`, `gateway/ws/hotkey.js:90-120`, `gateway/ws/hotkey.js:185-232`, `gateway/server.js:41`, `gateway/server.js:428-433` | Source wires `/ws/hotkey`, requires identity, connects to backend `/api/hotkey/ws`, and asks backend to bootstrap the overlay if no frontend client exists. It is also gated by `V2_HOTKEY_LAUNCHER=true`. |
| Production launcher starts Dewey overlay | `DEFECT` | `start-aa.bat:147-163`, `start-aa.bat:190-204`; `scripts/install_autostart.ps1:7-16`; `frontend/package.json:11`, `frontend/package.json:23` | The production launcher starts backend/gateway/browser UI and explicitly prints `Overlay: Dewey Electron overlay is launched separately`. Autostart points at `start-aa.bat`. The frontend has an Electron dev script and dependency, but the production launcher does not start it. |
| Clone dependency truth for Electron | `PROVEN-ON-PAPER` with stale-order note | `frontend/package.json:11`, `frontend/package.json:23`; local `frontend/node_modules/.bin/electron.cmd` exists; root `package.json:6-39` has no Electron script | The older premise that Electron is absent from package metadata is stale for `frontend/package.json`. A fresh clone that runs `npm run install:all` should install frontend Electron. The remaining defect is launch orchestration, not missing package metadata. |
| Served `frontend/dist` SUMMON-2 markers | `PROVEN-ON-PAPER` | `frontend/dist/assets/DeweyPanel-b761dc4a.js`; `frontend/dist/assets/DeweyPanel-cff4d3ef.css`; `frontend/dist/index.html` | Static dist contains the boot frame class, `DEWEY HUD`, `ARCHIVE SPINNING UP...`, `aa:overlay-revealed`, `aa:overlay-hidden`, and voice-arm warning strings. File timestamps for the DeweyPanel assets were 2026-06-12 18:16:13 local. |
| Dist runtime freshness in a live browser/overlay | `NEEDS-LIVE-PROOF` | `frontend/dist/index.html` and the DeweyPanel dist assets above | Static files are fresh on disk, but each live browser tab or Electron renderer must hard reload or relaunch to prove it is serving these exact artifacts. |
| Runtime truth drive-level state | `PROVEN-ON-PAPER` for current file read | `W:\Arcade Assistant Master Build\.aa\state\runtime_state.json` | Read-only contents show `mode: browse`, `platform: Sega Dreamcast`, `rom_name: Spider-Man (USA)`, and `last_updated: 2026-06-12T19:51:59.618762+00:00`. This is not an in-game truth row, so Dewey should not answer current-game truth from it. |
| April orphan trap | `PROVEN-ON-PAPER` | `.aa/state/runtime_state.json`; `backend/services/runtime_state.py:74-112`; `backend/routers/game_lifecycle.py:44-53`; `backend/tests/test_runtime_state_fresh_game.py:64-105` | Repo-local orphan still contains the old April `Magical Beat` in-game row, but runtime truth requires an explicit drive root, `mode: in_game`, nonempty title, and a fresh timestamp within 24 hours. Tests pin stale and legacy-field rejection. |
| Runtime truth prompt injection | `PROVEN-ON-PAPER` | `backend/routers/dewey_chat.py:1592-1600`, `backend/routers/dewey_chat.py:1618-1639`, `backend/routers/dewey_chat.py:2564-2570`; `backend/tests/test_dewey_router.py:208-242` | Dewey prompt gets a cabinet runtime truth block only when `get_fresh_runtime_game` returns a fresh in-game title. Tests pin that fresh truth is appended. |
| LaunchBox plugin double-install hash check | `PROVEN-ON-PAPER` for active file count; `DEFECT` for runtime/source drift | Active DLL: `W:\Arcade Assistant Master Build\LaunchBox\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll`; missing path: `W:\Arcade Assistant Master Build\LaunchBox\Core\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll`; active DLL SHA256 `9CDEBBB56CD62D8A9F2ADE1DFC82D7EC9085315FD9762753B2C8418690164746` | Only one active `ArcadeAssistantPlugin.dll` was found under LaunchBox, so the old two-path hash comparison has no second active DLL. However the installed plugin log shows repeated startup, and repo plugin source does not match the installed DLL behavior. |
| LaunchBox plugin repo/runtime truth | `DEFECT` | `launchbox-plugin/ArcadeAssistant/ArcadeAssistantPlugin.cs:14-15`, `launchbox-plugin/ArcadeAssistant/ArcadeAssistantPlugin.cs:50-83`, `launchbox-plugin/ArcadeAssistant/LaunchServer.cs:18-44`; `W:\Arcade Assistant Master Build\LaunchBox\Logs\ArcadeAssistant.log` | Repo source exposes a 31337 launch server and does not match installed log behavior showing a 9999 HTTP bridge plus lifecycle proof/game-start notifications. This violates the repo/runtime truth standard until the installed DLL source and deployment path are reconciled. |
| Voice-arm predicates | `PROVEN-ON-PAPER` | `frontend/src/panels/dewey/deweyOverlayVoiceArm.js:1-35`; `tests/frontend/deweyOverlayVoiceArm.test.js:17-52` | Predicate logic is explicit and tested: overlay mode, voice enabled, speech supported, websocket connected, not already recording, not transcribing, and not responding. Hide disarms only overlay recording/listening/auto-arm states. |
| Voice-arm live recording signal | `NEEDS-LIVE-PROOF` | `frontend/src/panels/dewey/DeweyPanel.jsx:859-890`, `frontend/src/panels/dewey/DeweyPanel.jsx:926-937`, `frontend/src/panels/dewey/DeweyPanel.jsx:1316-1368` | Source displays `Listening...`, logs SUMMON-2 R4 failures, and disarms on hide. Actual microphone permission, recording, and transcript behavior require a live overlay session. |

## Detailed Evidence

### Electron Summon Chain

`frontend/electron/main.cjs` is the sidecar entrypoint. It documents the intended
contract at lines 1-11: `\` toggles the overlay, `Ctrl+\` quits, and the
backend hotkey bridge is a fallback path.

Key source facts:

- `frontend/electron/main.cjs:37-38` defines
  `DEWEY_SUMMON_ACCELERATOR = '\\'` and
  `DEWEY_QUIT_ACCELERATOR = 'Ctrl+\\'`.
- `frontend/electron/main.cjs:187` logs:

```text
[Dewey] HUD overlay created - \ to toggle, Ctrl+\ to quit
```

- `frontend/electron/main.cjs:215-248` deduplicates hotkey events across
  sources.
- `frontend/electron/main.cjs:249-291` dispatches hidden/revealed events and
  logs:

```text
[Dewey] HUD hidden (source=..., wasExpanded=...)
[Dewey] HUD shown (source=..., revealWindowMs=...)
```

- `frontend/electron/main.cjs:402-419` registers global shortcuts.
- `frontend/electron/main.cjs:422-443` logs the liveness verdict for each
  shortcut:

```text
[Dewey] summon/toggle global shortcut \ LIVE|NOT LIVE (registerReturned=..., isRegistered=...)
[Dewey] quit global shortcut Ctrl+\ LIVE|NOT LIVE (registerReturned=..., isRegistered=...)
```

Live acceptance must look for those exact lines from the Electron sidecar
console. If either shortcut is `NOT LIVE`, the failure localizes to the Electron
accelerator link, while the backend-WS fallback may still work.

### Backend Hotkey And Bootstrap Chain

`backend/services/hotkey_manager.py:16-17` moves the default summon key back to
backslash:

```python
DEFAULT_SUMMON_HOTKEY = "\\"
```

`backend/services/hotkey_manager.py:24-32` reads runtime knobs:
`HOTKEY_OVERLAY`, `HOTKEY_TRIGGER`, `HOTKEY_METHOD`, `HOTKEY_SUPPRESS`, and
`HOTKEY_DEBOUNCE_MS`.

`backend/services/hotkey_manager.py:53-102` registers the key listener and logs:

```text
[Hotkey] Listening for \ key presses ...
```

`backend/services/hotkey_manager.py:104-131` debounces and logs:

```text
[Hotkey] \ pressed - triggering callbacks
```

`backend/routers/hotkey.py:247-260` starts that manager only if
`V2_HOTKEY_LAUNCHER=true`; otherwise it logs `hotkey_service_disabled`.

`backend/routers/hotkey.py:38-85` implements sidecar bootstrap. It is enabled
unless `AA_HOTKEY_BOOT_DEWEY_OVERLAY` is false, is Windows-only, has a
three-second throttle, and tries:

1. `frontend/node_modules/.bin/electron.cmd frontend/electron/main.cjs`
2. `electron frontend/electron/main.cjs`

`backend/routers/hotkey.py:137-181` calls bootstrap if a hotkey event occurs
with no active WS client, then broadcasts:

```json
{"type":"hotkey_pressed","key":"\\","timestamp":"..."}
```

`backend/routers/hotkey.py:189-244` exposes read-only health plus diagnostic
trigger/prune/bootstrap endpoints. The diagnostic trigger and bootstrap endpoint
are useful for operator acceptance, but were not called by this audit.

### Gateway Hotkey Bridge

`gateway/server.js:41` imports the hotkey bridge, and
`gateway/server.js:428-433` initializes it and allows `/ws/hotkey`.

`gateway/ws/hotkey.js:23-29` gates the bridge behind
`V2_HOTKEY_LAUNCHER=true` and logs:

```text
[HotkeyBridge] Feature disabled (V2_HOTKEY_LAUNCHER=...)
```

when disabled.

When enabled:

- `gateway/ws/hotkey.js:37-44` accepts only `/ws/hotkey` and requires device
  identity.
- `gateway/ws/hotkey.js:47-62` logs frontend client connection and sends a
  `connected` message.
- `gateway/ws/hotkey.js:90-120` connects to backend `/api/hotkey/ws` and logs:

```text
[HotkeyBridge] Connected to backend hotkey service
```

- `gateway/ws/hotkey.js:185-214` asks the backend to bootstrap the overlay if
  no frontend hotkey client is connected, logging bootstrap success, skip, or
  failure.

### Tracked Launcher Truth

The production launcher is `start-aa.bat`.

Evidence:

- `start-aa.bat:147-151` starts FastAPI and the gateway.
- `start-aa.bat:162-163` opens `http://127.0.0.1:8787/assistants`.
- `start-aa.bat:190-204` prints the final banner, including:

```text
Overlay:  Dewey Electron overlay is launched separately
```

- `scripts/install_autostart.ps1:7-16` installs an autostart task that points
  to `start-aa.bat`.
- `start-arcade-assistant.bat:7-12` identifies itself as a legacy wrapper, and
  `start-arcade-assistant.bat:26` calls `start-aa.bat`.
- Root `package.json:6-39` has no Electron script.
- `frontend/package.json:11` has `electron:dev`.
- `frontend/package.json:23` declares `electron` as a frontend dev dependency.
- Local read-only inspection found `frontend/node_modules/.bin/electron.cmd`.
- A read-only process scan for a non-shell process with `main.cjs` in the
  command line returned no Dewey sidecar process at audit time.

Verdict: launch orchestration is defective. The sidecar can be started manually
or by the backend/gateway bootstrap path, but production startup does not bring
it up directly.

### Dist Freshness

Tracked dist files exist under `frontend/dist`, including:

- `frontend/dist/index.html`
- `frontend/dist/assets/DeweyPanel-b761dc4a.js`
- `frontend/dist/assets/DeweyPanel-cff4d3ef.css`

Read-only grep of `frontend/dist` found:

- CSS boot-frame classes in `DeweyPanel-cff4d3ef.css`, including
  `dh-overlay-boot-frame`.
- JS markers in `DeweyPanel-b761dc4a.js`, including `DEWEY HUD`,
  `ARCHIVE SPINNING UP...`, `aa:overlay-revealed`, `aa:overlay-hidden`,
  `Listening`, and the SUMMON-2 R4 voice-arm warning strings.

The DeweyPanel dist JS and CSS files had local LastWriteTime
`2026-06-12 18:16:13`.

Static verdict: dist is fresh on disk for SUMMON-2 markers. Live verdict still
requires a hard browser reload or Electron renderer relaunch.

### Runtime Truth Chain

Drive-level runtime state was read from:

`W:\Arcade Assistant Master Build\.aa\state\runtime_state.json`

Read-only metadata:

- Length: 612 bytes
- LastWriteTime: 2026-06-12 15:51:59 local
- LastWriteTimeUtc: 2026-06-12 19:51:59 UTC

Read-only contents:

```json
{
  "version": 1,
  "frontend": "launchbox",
  "mode": "browse",
  "system_id": null,
  "game_title": null,
  "game_id": null,
  "player": null,
  "elapsed_seconds": null,
  "last_updated": "2026-06-12T19:51:59.618762+00:00",
  "panel": "launchbox",
  "platform": "Sega Dreamcast",
  "launchbox_game_id": "518ccffb-8a80-4f64-a170-254b0a12f2e5",
  "player_id": null,
  "player_name": null,
  "session_owner": null,
  "launched_at": "2026-06-10T16:58:47.438520+00:00",
  "launch_method": "direct",
  "method_used": "direct",
  "game_rom": "Spider-Man (USA)",
  "rom_name": "Spider-Man (USA)"
}
```

This file currently says browse mode, so it must not produce an in-game Dewey
truth answer.

Repo-local orphan was also read:

`.aa/state/runtime_state.json`

Read-only metadata:

- Length: 291 bytes
- LastWriteTime: 2026-04-04 13:54:01 local

Read-only contents:

```json
{
  "version": 1,
  "frontend": "launchbox",
  "mode": "in_game",
  "system_id": "Taito Type X",
  "game_title": "Magical Beat",
  "game_id": "54e42ccd-5fbb-40b5-95e7-ae54e78bdc80",
  "player": null,
  "elapsed_seconds": null,
  "last_updated": "2026-04-04T17:54:01.314367+00:00"
}
```

The April orphan is ruled out by source:

- `backend/services/runtime_state.py:74-88` requires a fresh timestamp within
  24 hours and explains the April orphan trap.
- `backend/services/runtime_state.py:91-112` returns game truth only with an
  explicit drive root, `mode == "in_game"`, nonempty `game_title`, and fresh
  timestamp.
- `backend/routers/runtime_state.py:18-30` resolves the drive root without CWD
  fallback.
- `backend/routers/game_lifecycle.py:44-53` skips runtime stamping if
  `request.app.state.drive_root` is missing because fallback roots caused the
  April orphan.
- `backend/routers/game_lifecycle.py:72-105` accepts both `game_name` and the
  plugin `title` alias for game-start requests.
- `backend/routers/game_lifecycle.py:868-879` stamps `mode: in_game` on game
  start.
- `backend/routers/game_lifecycle.py:902-912` stamps browse mode and clears game
  fields on game stop.
- `backend/tests/test_game_lifecycle_runtime_state.py:53-178` pins start, title
  alias, stop, and missing-drive-root behavior.
- `backend/tests/test_runtime_state_fresh_game.py:16-105` pins fresh, browse,
  missing-title, stale, explicit-drive-root, and legacy-field behavior.

Dewey prompt integration:

- `backend/routers/dewey_chat.py:1592-1600` refuses runtime truth if request
  drive root is missing.
- `backend/routers/dewey_chat.py:1618-1639` builds the cabinet runtime truth
  prompt block only for fresh in-game truth.
- `backend/routers/dewey_chat.py:2564-2570` appends that context to chat.
- `backend/tests/test_dewey_router.py:208-242` pins fresh runtime truth prompt
  inclusion.

Frontend overlay subject seeding:

- `frontend/src/panels/dewey/deweyOverlayRuntimeSubject.js:1-43` reads
  `/api/local/runtime/state`, requires `mode: in_game`, nonempty title, and a
  fresh timestamp.
- `frontend/src/panels/dewey/DeweyPanel.jsx:804-828` seeds overlay subject on
  mount and on `aa:overlay-revealed`.
- `tests/frontend/deweyOverlayRuntimeSubject.test.js:13-117` pins fresh in-game
  subject behavior and stale rejection.
- `tests/frontend/deweyPanelA1Contracts.test.js:63-68` pins the reveal-path
  runtime subject seed.

### LaunchBox Plugin Drift

Active plugin file:

`W:\Arcade Assistant Master Build\LaunchBox\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll`

Read-only metadata:

- Length: 62976 bytes
- LastWriteTime: 2026-04-27 15:18:55 local
- SHA256:

```text
9CDEBBB56CD62D8A9F2ADE1DFC82D7EC9085315FD9762753B2C8418690164746
```

Expected second double-install path:

`W:\Arcade Assistant Master Build\LaunchBox\Core\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll`

Read-only result: missing. `LaunchBox\Core\Plugins` was not present.

Recursive read-only search under `W:\Arcade Assistant Master Build\LaunchBox`
found exactly one active file named `ArcadeAssistantPlugin.dll`, plus backup DLLs
inside the same plugin folder:

- `ArcadeAssistantPlugin.dll.bak-20260427_141814`
- `ArcadeAssistantPlugin.dll.bak-20260427_152003`

Read-only log inspection:

`W:\Arcade Assistant Master Build\LaunchBox\Logs\ArcadeAssistant.log`

- Length: 194469 bytes
- LastWriteTime: 2026-06-12 18:41:11 local

The log tail showed repeated startup groups such as:

```text
Plugin starting...
Starting HTTP bridge on desired port 9999...
HTTP bridge started on port 9999
Plugin started successfully.
```

The same log also showed old lifecycle/game-start failures, including HTTP 422
and timeout entries. That supports why DEWEY-14 needed to disposition the plugin
chain rather than assuming runtime truth is wired.

Repo source mismatch:

- `launchbox-plugin/ArcadeAssistant/ArcadeAssistantPlugin.cs:14-15` declares
  `ArcadeAssistantPlugin : ISystemEventsPlugin, IDisposable`.
- `launchbox-plugin/ArcadeAssistant/ArcadeAssistantPlugin.cs:50-83` starts a
  LaunchServer and logs an API at port 31337.
- `launchbox-plugin/ArcadeAssistant/LaunchServer.cs:18-44` binds
  `http://127.0.0.1:31337/`.

The installed plugin log refers to a 9999 HTTP bridge and lifecycle
proof/game-start notifications, which are not represented by the inspected repo
source. That is a concrete repo/runtime drift defect.

### Voice Arm Predicates

`frontend/src/panels/dewey/deweyOverlayVoiceArm.js:1-18` requires all of these
before auto-arm:

- overlay mode;
- voice enabled;
- speech supported;
- WebSocket connected;
- not already recording;
- not transcribing;
- Dewey not responding.

`frontend/src/panels/dewey/deweyOverlayVoiceArm.js:21-35` disarms on hide only
in overlay mode and only when recording, auto-arm active, or listening.

Tests pin this behavior at `tests/frontend/deweyOverlayVoiceArm.test.js:17-52`.

`frontend/src/panels/dewey/DeweyPanel.jsx:859-890` sets the observable live UI
state to `Listening...` when recording starts and moves to transcribing when it
stops.

`frontend/src/panels/dewey/DeweyPanel.jsx:926-937` logs:

```text
[Dewey] SUMMON-2 R4 overlay voice auto-arm failed:
```

on voice-arm failure.

`frontend/src/panels/dewey/DeweyPanel.jsx:1316-1368` wires reveal/hide events to
auto-arm and disarm, and logs:

```text
[Dewey] SUMMON-2 R4 overlay voice disarm failed:
```

if hide disarm fails.

## Restart Matrix

| Change | Required operator action | Why |
| --- | --- | --- |
| `frontend/src/**` Dewey panel changes | Run frontend build, then hard reload browser tab and relaunch Electron overlay renderer if it was already open | Gateway serves `frontend/dist`; live renderers keep cached JS until reload. |
| `frontend/dist/**` served artifact changes | Hard reload browser tab and relaunch Electron overlay renderer | Dist is static served content. Existing renderers can keep old JS/CSS. |
| `frontend/electron/main.cjs` | Relaunch Dewey Electron sidecar | Main-process global shortcuts, permission handlers, and WS bridge are registered at Electron startup. |
| `backend/routers/hotkey.py` or `backend/services/hotkey_manager.py` | Restart FastAPI backend | Keyboard manager and routes live in backend process memory. |
| `gateway/ws/hotkey.js` or gateway WS wiring | Restart gateway | The bridge is initialized when the gateway process starts. |
| `V2_HOTKEY_LAUNCHER` | Restart backend and gateway | Both backend hotkey manager and gateway bridge read this env flag at process startup. |
| `HOTKEY_OVERLAY`, `HOTKEY_TRIGGER`, `HOTKEY_METHOD`, `HOTKEY_SUPPRESS`, `HOTKEY_DEBOUNCE_MS` | Restart backend | HotkeyManager reads these during construction/startup. |
| `AA_HOTKEY_BOOT_DEWEY_OVERLAY` | Restart backend | Backend bootstrap reads this env flag in the running backend process. |
| `FASTAPI_URL` for gateway bridge | Restart gateway | Gateway hotkey bridge reads backend URL when connecting. |
| `start-aa.bat` launcher logic | Rerun launcher after stopping prior launched processes as appropriate | The batch file only affects new process startup. |
| Scheduled autostart installer | Reinstall/update scheduled task, then test a fresh login/startup | Existing scheduled task action remains whatever was previously registered. |
| LaunchBox plugin DLL | Restart LaunchBox | LaunchBox loads plugin assemblies into its process. |
| Runtime state file data only | No code restart; trigger a new read path or reveal/chat after the state changes | Backend and frontend read the state file on request/reveal, subject to freshness gates. |

## Operator Acceptance Script

Run this only after the audit has been reviewed. Each step names the proof line
that localizes a failure.

1. Confirm repo and launcher baseline.

```powershell
cd /d "W:\Arcade Assistant Master Build\Arcade Assistant Local"
git status --short
.\start-aa.bat
```

Expected proof:

```text
[INFO] Starting FastAPI backend on 127.0.0.1:8000...
[INFO] Starting Gateway server on 127.0.0.1:8787...
Overlay:  Dewey Electron overlay is launched separately
```

If the overlay does not appear after this step, the failure localizes to the
known production-launcher defect, not to the overlay renderer.

2. Start the Dewey sidecar until DEWEY-15 fixes production launch orchestration.

```powershell
cd /d "W:\Arcade Assistant Master Build\Arcade Assistant Local\frontend"
npm run electron:dev
```

Expected Electron console proof:

```text
[Dewey] HUD overlay created - \ to toggle, Ctrl+\ to quit
[Dewey] summon/toggle global shortcut \ LIVE (registerReturned=..., isRegistered=...)
[Dewey] quit global shortcut Ctrl+\ LIVE (registerReturned=..., isRegistered=...)
```

If either shortcut prints `NOT LIVE`, the failure localizes to Windows/Electron
accelerator registration. The backend-WS path may still work if enabled.

3. Confirm backend/gateway hotkey bridge state.

Expected gateway proof if disabled:

```text
[HotkeyBridge] Feature disabled (V2_HOTKEY_LAUNCHER=...)
```

Expected backend/gateway proof if enabled:

```text
[HotkeyBridge] Connected to backend hotkey service
[Hotkey] Listening for \ key presses ...
```

If enabled proof is missing, localize to env/process startup before testing the
physical key path.

4. Press the physical backslash key with the sidecar running.

Expected Electron proof for the direct accelerator path:

```text
[Dewey] HUD shown (source=global_shortcut:\, revealWindowMs=...)
```

Expected Electron proof for backend-WS fallback path:

```text
[Dewey] Hotkey WS connected: ws://...
[Dewey] HUD shown (source=backend_ws:\, revealWindowMs=...)
```

Expected visual proof:

```text
DEWEY HUD
ARCHIVE SPINNING UP...
```

Hide proof:

```text
[Dewey] HUD hidden (source=..., wasExpanded=...)
```

5. Confirm voice arm only under eligible state.

Preconditions: overlay mode, voice enabled, speech supported, WebSocket
connected, not recording, not transcribing, and Dewey not responding.

Expected UI proof after reveal:

```text
Listening...
```

Expected failure proof if recording cannot arm:

```text
[Dewey] SUMMON-2 R4 overlay voice auto-arm failed:
```

Expected hide behavior: listening/recording stops. If it cannot stop, the proof
line is:

```text
[Dewey] SUMMON-2 R4 overlay voice disarm failed:
```

6. Confirm runtime truth through LaunchBox lifecycle.

Start a game from LaunchBox and inspect the plugin/backend proof. Expected
plugin proof after the plugin deployment is reconciled:

```text
Lifecycle proof start ... returned HTTP 200
Game start ... returned HTTP 200
```

Expected backend/runtime-state proof:

```json
{
  "mode": "in_game",
  "game_title": "<launched title>",
  "last_updated": "<fresh ISO timestamp>"
}
```

Then ask Dewey what game is being played. Expected answer must name the fresh
runtime truth title. If Dewey answers `Magical Beat` from April, the runtime
freshness/orphan guard failed. If no current game is answered while the runtime
file is fresh in-game, localize to Dewey prompt integration.

7. Recheck plugin double-install drift after any plugin work.

```powershell
Get-ChildItem -LiteralPath "W:\Arcade Assistant Master Build\LaunchBox" -Recurse -Filter "ArcadeAssistantPlugin.dll" |
  Select-Object FullName,Length,LastWriteTime
Get-FileHash -Algorithm SHA256 "W:\Arcade Assistant Master Build\LaunchBox\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll"
Test-Path "W:\Arcade Assistant Master Build\LaunchBox\Core\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll"
```

Expected proof today:

```text
Only W:\Arcade Assistant Master Build\LaunchBox\Plugins\ArcadeAssistant\ArcadeAssistantPlugin.dll is active
Core\Plugins copy is absent
SHA256 9CDEBBB56CD62D8A9F2ADE1DFC82D7EC9085315FD9762753B2C8418690164746
```

If both paths exist later, hash both DLLs and require exact match. Also require
plugin logs to identify the assembly path or single-load instance, because the
current log has repeated startup groups without enough load-source detail.

8. Confirm served dist markers if a stale UI is suspected.

```powershell
Select-String -Path "frontend\dist\assets\DeweyPanel-*.js" -Pattern "DEWEY HUD","ARCHIVE SPINNING UP","aa:overlay-revealed","aa:overlay-hidden"
Select-String -Path "frontend\dist\assets\DeweyPanel-*.css" -Pattern "dh-overlay-boot-frame"
```

Expected proof: each marker appears in the dist assets. If markers are present
but the UI does not show them, hard reload the browser tab or relaunch the
Electron renderer.

## Proposed Fix List For DEFECT Rows

1. DEWEY-15 must decide and implement one production sidecar launch policy:
   either start Dewey Electron explicitly from `start-aa.bat`, or make the
   backend/gateway bootstrap path the documented production entry with a live
   health check that proves it is armed. The current banner says the overlay is
   launched separately, so production launch does not meet the front-desk chain.

2. DEWEY-15 must reconcile LaunchBox plugin source, installed DLL, and logs.
   The repo source still represents a 31337 LaunchServer while the installed log
   shows a 9999 HTTP bridge and lifecycle notifications. Commit the actual
   source used to build the installed DLL, or replace the installed DLL with a
   build from tracked source.

3. Add explicit plugin load-source logging before trusting double-load evidence:
   assembly path, assembly version/hash, process id, and a startup instance id.
   This will make future repeated `Plugin starting...` groups localize to either
   duplicate load, restart, or normal LaunchBox event sequencing.

4. After plugin reconciliation, run the runtime-truth acceptance path with a
   fresh LaunchBox game start and require `Game start ... HTTP 200` plus a fresh
   `mode: in_game` runtime state. Current historical log entries include HTTP
   422 and timeout failures, so runtime truth cannot be accepted from source
   alone.

## Verification To Run After Writing This File

Required by DEWEY-14-AUDIT:

```powershell
git status --short
git diff --check
```

Changed-file accounting must show only this new audit folder plus the two
already-dirty advisor docs until the audit file is committed.
