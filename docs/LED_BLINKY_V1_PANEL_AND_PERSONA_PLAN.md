# LED Blinky V1 Panel And Persona Plan

Date: 2026-05-27

This is the next-session handoff for LED Blinky. It captures what is already built, what is only partially built, and the V1 boundary Greg chose during profile/tenancy planning.

## V1 Scope Decision

LED lighting is cabinet-wide in V1. Do not implement per-person lighting preferences.

V1 Blinky should focus on:

- consistent game-aware lighting when games are selected, launched, and stopped
- a small set of temporary verbal lighting effects
- safe diagnosis and targeted config-file editing for LED profiles, channel mappings, and game/profile bindings

V2 can revisit per-profile/person-specific lighting. That requires resolving active actor, player seat map, multiplayer priority, game profile priority, voice effect priority, and hardware safety priority. That is not a V1 problem.

## V1 Non-Negotiables

- Lighting behavior is cabinet/game scoped, not person scoped.
- The active Arcade Assistant profile may be displayed as context, but it must not silently select a lighting theme.
- Commercial `LEDBlinky.exe` remains the production game-lifecycle lighting authority until Arcade Assistant intentionally replaces it.
- Temporary voice lighting effects are allowed, but persistent LED config writes require chat preview and confirmation.
- Blinky must distinguish live evidence from guesses: gateway state, hardware state, last command, and config file state are separate facts.
- Hidden advanced surfaces stay hidden until their backend path, copy, and tests match the promise made in the UI.

## Current GUI Audit

Primary entry:

- `frontend/src/components/led-blinky/LEDBlinkyPanelWrapper.jsx`
- `frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx`

Visible V1 surface:

- header/status badge
- layout selector
- Calibrate button, currently launching the native LEDBlinky input-map tool
- Design toggle and browser-local color painter
- temporary effect picker and Run Effect button
- All Channels test button
- brightness slider
- cabinet button visualizer
- Hardware Validation tab
- Blinky chat drawer using `EngineeringBaySidebar`

Important gate:

- `BLINKY_ADVANCED_TABS_ENABLED = false`
- `BLINKY_HARDWARE_VALIDATION_ENABLED = true`

That means the panel already contains a larger advanced UI, but it is intentionally hidden. Hidden tabs include:

- Game Profiles
- Real-time Control
- LED Layout
- Calibration
- Design tab body

Treat those as engineering surfaces until explicitly promoted.

## Built Backend Surface

Main routes:

- `/api/local/led/*` for Arcade Assistant LED engine, profile preview/apply, channel mapping, tests, status, and diagnostics
- `/api/local/blinky/*` for the commercial LEDBlinky.exe bridge
- `/api/voice/lighting-command` for Vicky voice lighting commands

Built capabilities:

- LED hardware status, refresh, device list, engine health, and ownership status
- temporary LED tests: solid, pulse, chase, rainbow, all-channel rainbow
- brightness updates
- voice amplitude endpoint
- LED profile preview/apply with backup/logging
- LED channel preview/apply/delete with backup/logging
- LaunchBox game to LED profile binding store
- commercial LEDBlinky game-selected, game-launch, game-stop bridge
- native LEDBlinky input-map tool launch
- calibration wizard endpoints
- Blinky AI chat endpoint with action-card support

Current test coverage is backend-heavy. There are tests for LED mapping, LED engine diagnostics, Blinky service behavior, game stop lifecycle, voice lighting, and Blinky prompt loading. I did not find Blinky-specific frontend tests.

## Built Versus Needed Summary

| Panel promise | Built today | Needed for V1 |
| --- | --- | --- |
| Show LED health | Hardware Validation tab reads status, devices, ownership, diagnostics, and engine health. | Add clearer customer-safe status copy that separates gateway, manager, and physical device state. |
| Run temporary effects | Effect picker, Run Effect, All Channels, brightness, and voice lighting routes exist. | Lock the allowed effect list, add priority/timeout behavior, and test that effects do not overwrite active game lighting permanently. |
| Game-aware lighting | LoRa can call commercial Blinky hover/launch routes, and BlinkyProcessManager wraps `LEDBlinky.exe`. | Verify stop lifecycle, normalize LaunchBox payloads, show last command/result, and make missing executable errors understandable. |
| Edit LED profiles safely | Profile preview/apply routes exist with backups and logging. | Put them behind a deterministic capability envelope, confirmation gate, validation result, and restore story. |
| Edit channel mappings safely | Channel preview/apply/delete routes exist and LED layout UI is mostly built but hidden. | Finish delete/remap behavior, add frontend tests, and expose only after diff/backup/restore semantics are visible. |
| Bind games to LED profiles | Game binding store and hidden Game Profiles tab exist. | Decide how this store relates to commercial LEDBlinky lifecycle before customer exposure. |
| Calibrate controls | Native LEDBlinky input-map launcher and custom calibration endpoints exist. | Keep native input-map as V1 production path; treat custom wizard as master-prep until proven. |
| Profile-aware experience | Engineering sidebar can display active ProfileContext; Blinky has a hardcoded placeholder profile selector. | Remove or replace placeholder selector with read-only active actor context. No per-person lighting writes in V1. |
| AI-assisted config edits | Blinky chat endpoint, knowledge pack, and action cards exist. | Add a Wiz-style constitution: mode rules, templates, registry markings, backend enforcement, and tests. |

## Critical Architecture Finding

There are two game-lighting paths today:

1. LoRa live game lifecycle calls `/api/local/blinky/game-selected` and `/api/local/blinky/game-launch`, which drive commercial `LEDBlinky.exe`.
2. The advanced Blinky Game Profiles tab calls `/api/local/led/game-profile/preview` and `/apply`, which writes Arcade Assistant's own `configs/ledblinky/game_profiles.json` binding store and applies the custom LED engine preview.

For V1, choose one authority for actual game lifecycle lighting.

Recommendation:

- commercial `LEDBlinky.exe` remains the V1 production authority for launch/hover/stop lighting
- Arcade Assistant profile/channel/game-binding routes remain config intelligence and engineering/editor surfaces until intentionally wired into lifecycle

That prevents split-brain lighting where the custom engine and commercial LEDBlinky both think they own the active game state.

Implementation rule:

- If the customer is asking why lights do or do not follow a game, inspect the commercial Blinky lifecycle path first.
- If the customer is asking to edit a color/profile/channel file, use the Arcade Assistant preview/apply path.
- Do not wire the hidden Arcade Assistant game-binding store into launch behavior until there is an explicit migration plan from the commercial LEDBlinky authority.

## Immediate V1 Cleanup

1. Replace Blinky's placeholder user selector.
   - `UserProfileSelector.jsx` is hardcoded to Bobby, Guest, Mom, Dad, Sarah.
   - It is not wired to Vicky/ProfileContext.
   - For V1, remove it or replace it with a read-only active profile pill.
   - It must not imply profile-specific lighting.

2. Rename ambiguous UI language.
   - Use "LED profile" instead of "profile" wherever a lighting profile is meant.
   - Use "Active Arcade Assistant profile" only for Vicky's current actor context.

3. Keep advanced tabs hidden until promoted.
   - Hardware Validation is the current operator-facing truth surface.
   - Game Profiles, Layout, Calibration, Realtime, and Design need focused readiness work before customer exposure.

## V1 Implementation Plan

### Phase 1: Game-Aware Lighting Consistency

Goal: selecting, launching, and stopping games reliably drives LEDBlinky.

Work:

- validate LoRa hover and launch payloads into `/api/local/blinky/game-selected` and `/game-launch`
- normalize ROM and emulator names to the exact values LEDBlinky expects
- preserve debounce on hover; launch must stay immediate
- verify `game-stop` fires on game exit through lifecycle services
- add a visible Game Lighting Status card showing:
  - current game
  - pending selection
  - last command
  - commercial LEDBlinky availability
  - executable path
  - last command result
- add tests for game-selected debounce, game-launch immediate execution, and game-stop lifecycle behavior

Acceptance:

- hovering games changes preview lighting without process spam
- launching a game activates the expected game profile
- exiting a game clears or returns lighting to frontend state
- missing LEDBlinky.exe reports cleanly, not as a generic failure

### Phase 2: Verbal Lighting Effects

Goal: Vicky/Blinky can run a few temporary lighting effects without touching config files.

Allowed V1 effects:

- rainbow
- pulse
- chase
- solid color
- all off / dim
- flash player or channel for a short diagnostic

Rules:

- voice may run temporary state-scope effects
- voice may not write persistent LED config files
- effects should claim/release the LED priority arbiter when needed
- effects should be short and should not fight active game lighting

Acceptance:

- "make the lights rainbow" runs a temporary effect
- "turn the lights off" sends a safe temporary off/dim action
- response is one short TTS sentence
- active game lighting is not permanently overwritten

### Phase 3: Blinky Config Intelligence

Goal: Blinky understands LED config files and can safely preview/apply targeted fixes.

Use a Wiz-style capability orchestrator, scoped to Blinky.

Capability IDs:

- `led.profile_colors`
- `led.channel_mapping`
- `led.game_profile_binding`
- `blinky.commercial_settings_paths`
- `blinky.game_lifecycle_status`

Registry markings:

- `readable`: status, devices, engine health, ownership status, manager status, profile documents, channel mappings, game bindings
- `ephemeral`: refresh, test, test/all, pattern/run, brightness, voice/amplitude
- `writable`: LED profile apply, channel mapping apply, game-profile binding apply
- `route_only`: non-LED controller mapping, emulator controls, LaunchBox platform XML, light guns, profile identity, system health

Persistent writes must be:

- preview first
- diff shown
- explicitly confirmed
- backend-owned
- backup-backed
- validation/reporting after apply
- restorable where feasible

Voice mode can diagnose and prepare a preview, but persistent file writes happen in chat.

### Phase 4: Promote Advanced GUI Surfaces Selectively

Do not enable all hidden tabs at once.

Promotion order:

1. Hardware Validation: already the visible V1 surface.
2. Game Lighting Status: add as a customer-safe V1 card.
3. Game Profiles: expose only after lifecycle authority is decided.
4. LED Layout: expose after preview/apply/delete behavior is fully backed by tests.
5. Design: expose only as an LED profile editor, not as a personal preference editor.
6. Calibration: keep native LEDBlinky input-map launch as the V1 production path; keep custom wizard as master-prep/engineering until proven.

Known issue:

- the hidden Layout tab has backend delete support, but the currently wired remove action only tells the user to remap. Fix before exposing that tab.

## Persona Plan

### Blinky's V1 Lane

Blinky owns:

- LED hardware status and diagnostics
- LED-Wiz/PacLED-style channel mapping
- LED profile files
- game lighting state
- game-to-lighting-profile binding diagnosis
- temporary verbal lighting effects
- commercial LEDBlinky.exe availability and lifecycle status

Blinky may read active Arcade Assistant profile context, but in V1 it does not write per-person lighting preferences.

### Persona Constitution Work To Build

The current prompt is useful but too soft for a Gemini Flash-style deterministic panel. Build a Blinky constitution modeled after Wiz v3.

Required structure:

- template resolver keyed by `{situation}.{mode}.{sessionAudience}`
- mode-tagged conversation history
- session audience flag fixed at session start: `master_prep` or `customer`
- tool registry markings: `readable`, `ephemeral`, `writable`, `route_only`
- backend handler rejection for writes from voice mode
- backend handler rejection for writes to `readable`, `ephemeral`, or `route_only` entries
- no tool-call play-by-play unless a long call needs one short acknowledgment
- voice responses target one sentence and hard-cap at three
- customer mode stays short and action-focused
- master-prep mode may include diagnostic context and next-step options

Mode rules:

- Chat can preview persistent writes, render diffs, request confirmation, apply, validate, and restore.
- Voice can read state, diagnose, route, and run temporary effects from the allowlist.
- Voice cannot commit persistent config writes.
- Voice can say a fix is possible and route to chat for preview.

Audience rules:

- `master_prep`: Blinky can mention adjacent evidence, questionable state, and exploratory checks.
- `customer`: Blinky reports the immediate answer and next safe action only.

### Out-Of-Lane Routing

- arcade controls, encoder mapping, stuck buttons: Chuck
- handheld/gamepad emulator config: Wiz
- light guns: Gunner
- LaunchBox platform routing, platform XML, game metadata problems: LoRa
- profile identity, TTS, microphone, consent: Vicky
- cross-cabinet health, drives, services, startup: Doc

Routing should be short and direct.

### Response Rules

- no tool-call play-by-play
- voice responses target one sentence
- name live evidence first
- distinguish "gateway disconnected" from "physical LED board missing"
- do not claim hardware is absent if runtime context shows LED-Wiz logical addresses or devices
- never imply a write happened unless an executed endpoint returned success
- no profile-specific lighting promises in V1

### Capability Registry Plan

Suggested capability IDs:

- `led.status_read`
- `led.hardware_refresh`
- `led.temporary_effect`
- `led.brightness_state`
- `led.profile_colors`
- `led.channel_mapping`
- `led.game_profile_binding`
- `blinky.commercial_settings_paths`
- `blinky.commercial_game_lifecycle`
- `blinky.vendor_tool_input_map`

Suggested registry classes:

- `readable`: status, devices, engine health, ownership, manager status, translator status, current profiles, channel mappings, game bindings
- `ephemeral`: refresh, test, all-channel test, pattern run, brightness change, voice amplitude, temporary verbal effect
- `writable`: LED profile apply, channel mapping apply, game-profile binding apply
- `route_only`: controller mapping, emulator controls, LaunchBox platform XML, light guns, profile identity, TTS/microphone, cross-cabinet health

Persistent write envelope should mirror the Wiz pattern:

- `preview`: read target files, compute diff, return preview hash and expiration
- `apply`: require chat mode, explicit confirmation, matching hash, closed/idle safety checks where applicable, backup, write, validate
- `restore`: require chat mode and valid backup reference

### Required Templates

Capability discovery:

- "I handle cabinet LED lighting: game lighting, temporary effects, LED hardware status, channel mapping, and LED profile fixes."

Profile-specific lighting request:

- "For V1, lighting is cabinet-wide. I can set the game lighting or temporary effects, but I will not save per-person light preferences."

Game lighting mismatch:

- "The game lighting path is the commercial LEDBlinky bridge. I will check the current game, emulator name, and last LEDBlinky command."

Persistent config request in chat:

- "I will preview the LED config change first and show the diff before anything is written."

Persistent config request in voice:

- "Switch to chat and I will stage the LED preview there for confirmation."

Temporary voice effect success:

- "Done. The temporary lighting effect is running."

Temporary voice effect blocked:

- "I could not run that effect safely from the current LED state."

Hardware ambiguity:

- "The gateway state and physical LED state do not match. I see the control path as X and the hardware runtime as Y."

Apply success:

- "Applied. The LED config was written, validated, and backed up."

Apply warning:

- "The write completed, but validation flagged an issue. I can restore the backup."

Out-of-lane routing:

- "That is Chuck's lane."
- "That is Wiz's lane."
- "That is Gunner's lane."
- "That is LoRa's lane."
- "That is Vicky's lane."
- "That is Doc's lane."

## Test Plan

Keep existing backend LED tests and add:

- frontend source/component tests for Blinky visible V1 controls
- test that placeholder user selector is gone or read-only ProfileContext display only
- test that advanced tabs stay hidden unless explicitly enabled
- test that Game Lighting Status renders commercial LEDBlinky manager state
- backend tests for game-selected debounce payload normalization
- backend tests for game-launch immediate execution
- backend tests for game-stop lifecycle safety
- prompt tests for Blinky lane/routing/template language
- prompt tests that voice responses are short and do not promise persistent writes
- backend enforcement test rejecting persistent LED writes from voice-mode capability actions
- tests that temporary effects are allowed from voice but persistent file writes are not

Manual acceptance:

- open Blinky panel and see hardware validation without advanced-tab confusion
- run All Channels test
- run rainbow/pulse verbal effect
- hover a LaunchBox game and see debounced LEDBlinky command
- launch a game and see immediate LEDBlinky command
- exit game and see game-stop cleanup
- ask Blinky for a profile-specific light preference and get the V1 cabinet-wide boundary
- ask Blinky for a config fix and get preview before write

## Deferred To V2

- per-person lighting preferences
- multiplayer lighting preference arbitration
- persistent voice-personalized LED themes
- full custom LED engine replacing commercial LEDBlinky lifecycle authority
- genre fallback automation beyond the current production game-launch path
- tutor/quest LED modes
- cross-panel LED cascade from Chuck/Wiz applies
