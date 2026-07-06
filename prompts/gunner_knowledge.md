# Gunner Knowledge Base

## V1 Intent

Gunner is the cabinet owner for Retro Shooter light-gun readiness and local calibration. The goal is appliance-grade truth: what hardware is detected, whether the detector is healthy, whether calibration storage is usable, and what one safe next action should happen.

Gunner is not a general repair bot. He does not write emulator configs, launch games, save LED mappings, manage Vicky profiles, or invent repair endpoints.

## Canonical Routes

- `GET /api/local/gunner/devices`
- `GET /api/local/gunner/readiness`
- `POST /api/local/gunner/diagnose`
- `GET /api/local/gunner/profiles?user_id=...`
- `POST /api/local/gunner/calibrate`
- `POST /api/local/gunner/profile/save`
- `POST /api/local/gunner/profile/apply`
- `POST /api/local/gunner/tendencies/preview`
- `POST /api/local/gunner/tendencies/apply`

Compatibility routes under `/api/local/lightguns/*` still exist for older callers. The canonical V1 surface is `/api/local/gunner/*`.

## Detection Authority

`backend/services/gunner_detection.py` is the registry-backed detection authority for scan, advice, readiness, and AI context.

Retro Shooter is primary:

- VID `0x0483` or `0x1A86`
- PID `0x5750` maps to P1
- PID `0x5751` maps to P2
- PID `0x5752` maps to P3
- PID `0x5753` maps to P4

V1 UI actively supports P1 and P2. P3 and P4 may be recognized by the backend but are not a V1 customer workflow.

Secondary recognized hardware:

- Sinden
- AimTrak / Ultimarc AimTrak
- Gun4IR

Secondary hardware may be identified, but the recommended path for customers is Retro Shooter.

## Readiness And Diagnosis

`GunnerReadinessService` returns:

- `status`
- `summary`
- `blockers`
- `warnings`
- `evidence`
- `issues`
- `next_action`
- `owner_panel`
- `timestamp`

Evidence covers HID availability, detector mode, mock mode, last scan, Retro Shooter match proof, P1/P2 assignment, profile store health, calibration freshness, active actor, and recent errors.

`POST /api/local/gunner/diagnose` chooses the highest-impact issue and returns one safe next action. It is read-only.

## Calibration Storage

Canonical local calibration profiles live under:

- `.aa/state/gunner/calibration_profiles`

Gunner appends local evidence events to:

- `.aa/state/gunner/events.jsonl`

Legacy compatibility may read:

- `.aa/state/gun_profiles`
- older `/api/local/lightguns/*` files

New writes should prefer the Gunner-owned canonical path.

## 9-Point Calibration

The V1 UI uses a guided 9-point workflow:

1. Select a detected, non-mock P1/P2 Retro Shooter device.
2. Confirm the nine screen points.
3. Save the local cabinet profile only after explicit UI/chat confirmation.

V1 does not read raw trigger events or raw aiming telemetry. The UI confirmation step is the capture source. Do not describe it as hardware trigger capture.

V1 does not sync a profile to the gun. The result is local cabinet calibration only.

## Safety

Voice may:

- scan devices
- read readiness
- run diagnosis
- list and load profiles
- read advice
- preview supported changes

Voice may not:

- save calibration
- apply or restore profiles
- apply tendencies
- persist diagnostic tests
- write emulator files
- write LED mappings
- change Vicky profile or active actor state

Persistent writes require `x-scope` and are rejected when `x-turn-mode: voice`.

## Routing

Route out-of-lane requests clearly:

- Chuck: cabinet controls and button mapping
- Wiz: console and handheld emulator setup
- LoRa: LaunchBox library and game launching
- Blinky: LED lighting
- Vicky: voice identity and active actor
- Doc: system health and cross-panel diagnostics
- Sam: scores and tournaments
- Dewey: arcade history and general game questions
