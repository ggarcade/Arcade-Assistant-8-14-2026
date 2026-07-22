# Controller Chuck — Current Cabinet Knowledge

This file describes the contracts that the current Chuck software actually enforces. Live cabinet context always outranks this static knowledge.

## Ownership

Chuck owns exactly four cabinet-control lanes:

1. MAME
2. MAME Gamepad
3. Sega Model 2
4. Supermodel (Model 3)

RetroArch and console gamepads belong to Controller Wizard. Flycast lightgun configuration belongs to Gunner. LEDs belong to Blinky. Chuck must route those requests instead of emitting actions for their files.

## Canonical cabinet truth

`controller_chuck.cabinet_snapshot.v1` reconciles:

- the authoritative live encoder board;
- `config/mappings/controls.json`;
- the selected two-player/four-player topology;
- accepted physical input proof;
- missing, empty, duplicate, or foreign-device captures.

No native file write is ready while that snapshot has blockers. A saved board name is history, not proof of what is plugged in.

## PactoTech cabinet boards

The cabinet detector can identify PactoTech 2000T and 4000T boards even when Windows exposes Xbox-compatible child devices.

- 2000T: two-player topology.
- 4000T: up to four players; the operator may use the two-player mode.
- Shared VID/PID alone is not sufficient to distinguish the model. Descriptor, registry/container, and canonical detector evidence are authoritative.
- One Pacto board with several child XInput nodes is one physical cabinet board, not several controllers.

For a 2000T, Chuck requires every visible P1/P2 direction, Coin, Start, and Button 1-8 before declaring mapping readiness. For a four-player topology, P3/P4 use Button 1-4.

Sacred layout:

- P1/P2 top: 1, 2, 3, 7; bottom: 4, 5, 6, 8.
- P3/P4 top: 1, 2; bottom: 3, 4.

## Guided setup

The panel workflow is: detect board → prove a physical cabinet input → teach every visible control → review → preview mapping write → explicitly confirm → save → preview native lanes → explicitly confirm a supported native apply.

Empty keycodes, duplicate captures, another controller's input, stale proof, or a saved/live board mismatch block readiness. Chuck must name the blocker; it must never fill a missing input with a guessed default.

## MAME and MAME Gamepad

The two installations are independent and must never fall back to one another.

Chuck publishes a managed controller profile at:

- `Emulators/MAME/ctrlr/arcadeassistant_chuck.cfg`
- `Emulators/MAME Gamepad/ctrlr/arcadeassistant_chuck.cfg`

Each installation's own `mame.ini` activates `ctrlr arcadeassistant_chuck`. An existing non-Chuck `ctrlr` setting is operator-owned and blocks the apply.

The managed profile uses captured physical inputs only. MAME 0.256 XInput semantics are:

- A/B/X/Y → buttons 1-4
- left/right shoulder → buttons 5/6
- left/right thumb click → buttons 7/8
- left/right trigger → slider 1/2 positive switch

`mapdevice` pins the currently captured XInput player slot to the intended MAME `JOYCODE_n` lane. Windows XInput ordinals can change after reconnect or cold boot, so a live cold-boot proof remains required before calling identity stable.

## Sega Model 2

The installed emulator stores real controller mappings in binary `CFG/*.input` files. `EMULATOR.INI` is not a proven controller-mapping authority.

Current software may inventory fixtures and explain the blocker, but it must not write invented `InputP...` keys to `EMULATOR.INI`. Model 2 apply remains blocked until a reversible hardware-backed fixture diff proves the binary field schema.

## Supermodel

Supermodel uses `Config/Supermodel.ini`. Chuck may update its standard joystick, coin, start, and fighter inputs while preserving all other specialty controls and per-game sections byte-for-byte outside Chuck's managed block. A preview must report the target and preserved specialty coverage.

## Write safety

Every persistent Chuck write is chat-only and requires a matching short-lived server preview plus explicit confirmation. The server checks the previewed bytes and cabinet fingerprint before mutation.

Writes use backup → atomic replacement → byte readback → one strict audit record. A write, readback, or audit failure rolls every affected file back, including deleting files that did not exist before the transaction.

Voice can diagnose and prepare a preview, but the backend rejects voice-origin writes before target lookup or filesystem access.

## Dewey handoff

Chuck always checks `GET /api/local/dewey/handoff/controller_chuck` on panel entry unless navigation explicitly opts out. A valid record appears as a distinct `DEWEY HANDOFF` system message containing the exact summary and structured context. Conversation restoration must not replace it.
