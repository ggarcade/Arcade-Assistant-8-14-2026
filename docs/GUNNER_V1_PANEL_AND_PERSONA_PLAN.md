# Gunner V1 Panel And Persona Plan

Date: 2026-05-27

This is the next-session handoff for Gunner. It captures what the live GUI promises, what is actually wired, and the V1 boundary needed before we promote Gunner as a customer-safe light-gun assistant.

## V1 Scope Decision

Gunner V1 should own light-gun setup, diagnosis, calibration, and light-gun profile edits. Unlike LED Blinky, Gunner may be profile-aware in V1 because handedness, sensitivity, height, distance from screen, and P1/P2 assignment affect aim.

The scope guard:

- Vicky owns profile identity and the active session/seat map.
- Gunner reads the active profile and seat map.
- Gunner writes only the `gunner` namespace or explicitly sanctioned light-gun config files.
- Gunner does not own LaunchBox platform routing, cabinet button mappings, handheld/gamepad mappings, LED output, or cross-cabinet health.

## Current GUI Audit

Primary mounted panel:

- `frontend/src/components/gunner/GunnerPanel.jsx`
- Mounted for `agent=gunner`, `agent=lightguns`, and `agent=light-guns`
- The old `frontend/src/panels/lightguns` panel is retired; only `GunnerVoiceControls.jsx` remains there.

Visible tabs:

- Devices
- Calibration
- Profiles
- Retro Modes
- Chat drawer through `EngineeringBaySidebar`

What is genuinely wired:

- Devices tab calls `GET /api/local/gunner/devices`.
- Scan failures show a local alert.
- Mock devices are filtered unless `VITE_MOCK_HARDWARE` is enabled.
- Chat drawer uses `/api/local/gunner/chat`.
- Read-only context assembler fetches devices, profiles, registry, modes, and advice.
- Dewey handoff context can be carried by URL query and shown in the drawer.

What is placeholder or misleading:

- Calibration tab is local UI state only and logs "backend wiring pending."
- Calibration UI shows 5 steps, but backend full calibration expects 9 points.
- Profiles tab uses hardcoded Time Crisis, House of the Dead, Duck Hunt, and Virtua Cop sample data.
- Profiles "Save Profile" does not call the backend.
- Profiles "Sync to Gun" does not call a real hardware sync; `/api/local/gunner/profile/apply` is only a legacy acknowledgement stub.
- Retro Modes tab uses static frontend data and does not call `GET /api/local/gunner/modes`.
- Retro "Apply Mode" and "Optimize for Fleet" are not wired.
- Sensor Grid defaults to four "optimal" sensors even when no sensor data has been read.
- Connection Matrix is a static diagram.
- Header MAC address and Fleet Status are hardcoded placeholders.

## Built Backend Surface

Main routes:

- `/api/local/gunner/*`: modern Gunner device, calibration, profile, tendencies, advice, registry, modes, chat, and test routes.
- `/api/local/lightguns/*`: separate light-gun config preview/apply/restore routes with safer diff and backup semantics.

Built capabilities:

- Device scan through `detector_factory()`.
- Hardware registry through `backend/services/gunner/hardware.py`.
- Hardware advice through `/api/local/gunner/advice`.
- Retro mode registry through `/api/local/gunner/modes`.
- Point capture through `/api/local/gunner/calibrate/point`.
- Full 9-point calibration through `/api/local/gunner/calibrate`.
- Streaming calibration progress through `/api/local/gunner/calibrate/stream`.
- Local per-user/per-game calibration profile store under `.aa/state/gun_profiles`.
- Tendency preview/apply to `profiles/<profile_id>/tendencies.json`.
- Separate sanctioned light-gun calibration/profile preview/apply/restore under `/api/local/lightguns`.
- Gunner chat prompt and knowledge pack.

Current test coverage:

- `backend/tests/test_gunner_service.py` covers the service layer heavily.
- There are voice NLP tests that mention Gunner context.
- I did not find dedicated frontend Gunner panel tests.
- I did not find focused route tests for the mounted panel flows.

## Built Versus Needed Summary

| Panel promise | Built today | Needed for V1 |
| --- | --- | --- |
| Detect connected light guns | Real route and visible scan button exist. | Align legacy detector and registry detector, expose HID-missing vs no-device vs mock-mode states, and test the route. |
| Show sensor health | Sensor grid exists visually. | Replace hardcoded optimal sensors with real evidence or label the card as setup guidance. |
| Show connection path | Static connection matrix exists. | Keep as guidance or wire to real USB/hub/runtime status. Do not imply live status unless backed by data. |
| Calibrate guns | Backend supports point capture, full calibration, and SSE stream. | Wire Calibration tab to the backend, use a 9-point contract, save per active profile/game only after confirmation. |
| Manage profiles | Backend can list/load/save local calibration profiles. | Replace hardcoded frontend profiles with real backend data and define profile types clearly. |
| Sync to gun | Button exists. Backend `/profile/apply` is a stub. | Remove the claim or replace with a real vendor/hardware-specific apply path. |
| Retro modes | Backend mode registry and handlers exist. | Use backend mode data in the tab; treat mode apply as recommendation/config preview until real emulator binding exists. |
| Per-player preferences | Tendencies preview/apply exists. | Use Vicky ProfileContext and seat map, not hardcoded `guest`; writes must stay in Gunner namespace. |
| AI-assisted repair | Chat endpoint and EngineeringBay action cards exist. | Add deterministic Gunner constitution, capability registry, mode rules, and backend write enforcement. |

## Critical Architecture Findings

### 1. Two Backend Light-Gun Domains

`/api/local/gunner/*` and `/api/local/lightguns/*` both exist and overlap.

Recommendation:

- Use `/api/local/gunner/*` as the live panel API.
- Use the safer `/api/local/lightguns/*` preview/apply/restore semantics as the model for Gunner capability writes.
- Do not leave two public "profile apply" meanings. The current `/api/local/gunner/profile/apply` stub must be renamed, removed from customer paths, or replaced with a real capability.

### 2. Detector And Registry Are Not The Same Truth

The active device scan uses the legacy detector path. The richer multi-gun registry exists separately and includes more hardware models and feature metadata.

Recommendation:

- Make device scan, registry, and advice use one shared detection authority.
- If HID support is missing, return a clear degraded status instead of turning it into a generic scan failure.
- Mock mode should be explicit in both backend response and UI copy.

### 3. Profile Storage Is Split

Current stores:

- `.aa/state/gun_profiles` for calibration profile files.
- `profiles/<profile_id>/tendencies.json` for handedness/sensitivity.
- `configs/lightguns/profiles` for the `/lightguns` profile preview/apply path.

Recommendation:

- For V1, define three terms and keep them separate:
  - Actor tendency: handedness and default sensitivity for a person.
  - Calibration profile: measured aim points for a device/user/game.
  - Game override: mode or emulator-specific light-gun settings.
- The GUI should never call all of these simply "profile."

## V1 Implementation Plan

### Phase 1: Truthful Customer Surface

Goal: remove false readiness from the mounted panel.

Work:

- Replace hardcoded header MAC/fleet values with real cabinet/heartbeat data or remove them.
- Replace Sensor Grid defaults with "not measured" unless real sensor data exists.
- Add customer-safe copy for no device, HID missing, mock mode, and scan failure.
- Hide or mark Calibration, Profiles, and Retro Modes as engineering-only until wired, or wire the first production slice before customer exposure.
- Add frontend tests for scan success, scan empty, scan failure, and mock filtering.

Acceptance:

- The panel never says sensors are optimal without evidence.
- The panel never claims a profile was synced to hardware when only a stub was called.

### Phase 2: Device Detection Authority

Goal: one reliable source of truth for connected light-gun hardware.

Work:

- Decide whether legacy `USBDetector` or `MultiGunDetector` is the V1 authority.
- Prefer migrating `/api/local/gunner/devices` to the registry-backed detector if it can preserve existing response shape.
- Return detector status: mode, HID available, mock override, registry count, last scan time.
- Include VID/PID, model name, features, connected state, and confidence/source for each device.

Acceptance:

- Connected Sinden, AimTrak, Gun4IR, and Retro Shooter style devices identify consistently.
- Unknown devices are reported as unknown, not silently ignored, when safe to do so.
- Missing HID support is actionable.

### Phase 3: Calibration Flow

Goal: make the Calibration tab real.

Work:

- Wire the tab to `/api/local/gunner/calibrate/stream`.
- Use a 9-point UI that matches backend validation.
- Select target device from detected devices, not hardcoded 1P/2P only.
- Attach active profile and seat assignment from Vicky/ProfileContext.
- Store calibration against `{profileId, seat, deviceId, gameOrMode}`.
- Treat point capture as stateful workflow data; saving calibration is the persistent write.
- Add cancel/reset/resume behavior.

Acceptance:

- A 9-point calibration can complete from the GUI and return accuracy.
- The saved calibration appears in the Profiles tab for the active user/game.
- Failed device validation does not lose the user's current step without explanation.

### Phase 4: Profiles And Game Overrides

Goal: replace sample profile UI with real light-gun configuration state.

Work:

- Replace `DEFAULT_PROFILES` with `listProfiles({ userId })`.
- Add load/save using real backend data.
- Rename UI sections:
  - "Player Tendencies"
  - "Calibration Profiles"
  - "Game Overrides"
- Remove or replace "Sync to Gun" until a true hardware/vendor apply exists.
- Add preview/apply/restore semantics for config-file writes using the `/lightguns` safety pattern.

Acceptance:

- The profile list reflects real saved profiles.
- Apply/write actions show a preview and require explicit confirmation.
- Restores are available for file-backed writes where feasible.

### Phase 5: Retro Modes And Emulator Boundaries

Goal: turn Retro Modes into recommendations and scoped config, not magic.

Work:

- Read mode list from `/api/local/gunner/modes`.
- Show which modes require recoil, pedal, IR, off-screen reload, or edge calibration.
- Add game-mode recommendations to calibration output.
- Defer emulator file writes until a specific capability exists for that emulator and path.
- Route LaunchBox routing/platform XML issues to LoRa.
- Route general emulator controller mapping to Wiz or Chuck based on device type.

Acceptance:

- Selecting Time Crisis, House of the Dead, Duck Hunt, etc. changes calibration advice.
- No emulator config is modified unless a typed capability owns that exact file.

## Persona Plan

Gunner needs the same deterministic treatment as Wiz v3.

### Gunner's V1 Lane

Gunner owns:

- light-gun device detection
- Sinden, AimTrak, Gun4IR, Retro Shooter style identification
- IR/sensor placement diagnosis
- point calibration workflows
- recoil/pedal/feature advice
- per-user/per-game light-gun calibration profiles
- light-gun-specific emulator binding diagnosis once exact capabilities exist
- light-gun config preview/apply/restore when backend-safe

Gunner does not own:

- arcade cabinet controls: Chuck
- handheld/gamepad emulator controls: Wiz
- LED output: Blinky
- LaunchBox platform routing or game metadata: LoRa
- profile identity, microphone, TTS consent: Vicky
- cross-cabinet health, drives, services, HID installation: Doc

### Constitution Work To Build

Required structure:

- template resolver keyed by `{situation}.{mode}.{sessionAudience}`
- mode-tagged conversation history
- session audience flag fixed at session start: `master_prep` or `customer`
- tool registry markings: `readable`, `ephemeral`, `writable`, `route_only`
- backend rejection for persistent writes from voice mode
- backend rejection for writes to `readable`, `ephemeral`, or `route_only` tools
- no tool-call play-by-play except one short acknowledgment for slow scans
- voice responses target one sentence and hard-cap at three
- customer mode stays short and practical
- master-prep mode may include diagnostic detail and adjacent observations

### Mode Rules

Chat mode:

- can preview persistent light-gun config writes
- can apply only after confirmation
- can restore where restore support exists

Voice/diagnosis mode:

- can read device state
- can guide physical calibration steps
- can run non-persistent diagnostic tests if explicitly allowed
- can prepare a preview in chat
- cannot commit persistent profile/config writes

### Capability Registry Plan

Suggested capability IDs:

- `gunner.devices_read`
- `gunner.detector_status_read`
- `gunner.registry_read`
- `gunner.hardware_advice_read`
- `gunner.retro_modes_read`
- `gunner.calibration_capture`
- `gunner.calibration_profile`
- `gunner.player_tendencies`
- `gunner.game_override`
- `gunner.diagnostic_test`
- `gunner.vendor_profile_sync`

Suggested registry classes:

- `readable`: devices, detector status, registry, advice, modes, saved profiles
- `ephemeral`: scan, point capture, diagnostic test, temporary calibration session
- `writable`: calibration profile save/apply, player tendency apply, game override apply
- `route_only`: cabinet controls, handheld controls, LEDs, LaunchBox routing, profile identity, system health

Persistent write envelope should mirror Wiz:

- `preview`: read target files, compute diff, return preview hash and expiration
- `apply`: require chat mode, confirmation, matching hash, backup, write, validate
- `restore`: require chat mode and valid backup reference

### Required Templates

Capability discovery:

- "I handle light-gun setup: device detection, calibration, saved aim profiles, sensor advice, recoil/pedal checks, and light-gun config fixes."

No gun detected:

- "I do not see a supported light gun right now. Check USB power and reconnect the gun, then scan again."

HID support missing:

- "The cabinet cannot read HID light-gun devices from this runtime yet. Doc should check the HID driver/runtime setup."

Mock mode detected:

- "This is mock light-gun data. It is safe for UI testing, but it does not prove a real gun is connected."

Calibration request in chat:

- "I will scan the gun first, then run the 9-point calibration and show the saved profile before writing it."

Calibration request in voice:

- "I can guide the calibration, but saving the profile needs chat confirmation."

Profile save request:

- "I will preview the Gunner profile change first and show the diff before anything is written."

Sync-to-gun request before real support:

- "That hardware sync path is not wired yet. I can save the calibration profile, but I will not claim it was pushed to the gun."

Out-of-lane routing:

- "That is Chuck's lane."
- "That is Wiz's lane."
- "That is Blinky's lane."
- "That is LoRa's lane."
- "That is Vicky's lane."
- "That is Doc's lane."

Apply success:

- "Applied. The Gunner config was written, validated, and backed up."

Apply warning:

- "The write completed, but validation flagged an issue. I can restore the backup."

## Test Plan

Keep existing `test_gunner_service.py` and add:

- backend route tests for `/api/local/gunner/devices`, `/registry`, `/modes`, `/advice`, `/calibrate`, `/calibrate/stream`, `/profile/save`, `/profile/load`
- backend tests for HID-missing, no-device, mock-mode, and unknown-device responses
- backend tests proving `/profile/apply` is not treated as real hardware sync unless implemented
- backend tests for tendency preview/apply with sanctioned path, backup, and diff
- backend tests for `/api/local/lightguns/profile/preview`, `/apply`, and `/restore` if those remain part of Gunner capability writes
- frontend tests for scan success, empty scan, scan failure, mock filtering, and real device card rendering
- frontend tests proving Calibration tab does not show a fake successful calibration unless backend returns success
- frontend tests proving Profiles tab renders backend profiles, not hardcoded sample data
- frontend tests proving Retro Modes tab reads backend modes
- prompt tests for routing, capability discovery, no-gun, mock-mode, voice-write rejection, and no play-by-play
- capability handler tests rejecting persistent writes from voice mode

Manual acceptance:

- open Gunner panel and scan with no gun connected
- scan with mock mode enabled and verify mock is labeled
- scan with real light gun connected and verify model/VID/PID/features
- run a 9-point calibration and save it to the active profile
- load the saved calibration profile
- ask Gunner to "sync to gun" and verify it does not claim unsupported hardware sync
- ask Gunner about LaunchBox routing and verify LoRa routing
- ask Gunner about LED behavior and verify Blinky routing

## Deferred To V2

- vendor-specific hardware sync for every gun family
- full recoil solenoid tuning UI
- live trigger/reload stream if no stable hardware event source exists in V1
- cloud/fleet calibration sync
- DemulShooter/MAME/Dolphin config writes beyond explicitly registered capabilities
- multiplayer arbitration beyond Vicky seat map plus P1/P2 calibration ownership
- automatic game override application before launch
