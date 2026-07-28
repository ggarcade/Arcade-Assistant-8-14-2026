# LEDBlinky Design Try Repair - State of the Union

Date: 2026-07-28
Authoritative repository baseline: `ed8bc25a`
Working branch: `v2-clean`

## Outcome

The physical design Try path now sends the vendor CLI the path relative to
`W:\LEDBlinky\lwa`, which is the path form LEDBlinky actually resolves. The
previous form included an extra `lwa/` prefix, so LEDBlinky looked beneath
`W:\LEDBlinky\lwa\LWA\...`, logged a load failure, returned exit code 0, and
the application incorrectly reported that the Try was running.

The backend now binds the exact managed asset path to its expected SHA-256
under the LED mutation lease, converts it to the vendor-relative CLI path,
checkpoints `LEDBlinky.log`, and treats a fresh matching `LWAX File Not Found`
or `Unable to load` record as a failed start even when the vendor process
returns 0. A failed start follows the existing neutral-DEFAULT restore path,
does not report `running`, and does not schedule a TTL task.

The Trackball is exposed in Design only when the authoritative wizard map
provides a complete, non-aliased RGB triplet. It can be painted, included in a
draft, and targeted by effects under that capability. The existing screen-only
Try remains screen-only.

The frontend now keeps design edits locked only while a real cabinet Try ID is
owned, preserves Stop/retry recovery for uncertain outcomes, and presents the
primary vendor failure before any restore context.

## Verification

- Relevant backend suite: 148 passed.
- Focused LED frontend suite: 59 passed.
- Production Vite build: 225 modules; the gateway serves the same asset hashes
  as `frontend/dist`.
- Python compilation and `git diff --check`: passed.
- The replacement backend is HTTP-ready on PID 26872, started
  `2026-07-28 09:43:55 -04:00`.
- Physical Try status is `idle` with no Try ID.
- No physical animation or other LED hardware command was sent during this
  repair or its verification.

Broader repository collection still encounters unrelated baseline test/import
contradictions, and the repository has no ESLint configuration. Those failures
were not changed or papered over.

## Live Cabinet Invariants

- `W:\LEDBlinky\Settings.ini`: exactly one
  `LightPlayerStartCoin=1`.
- LEDBlinky: canonical PID 25580, started
  `2026-07-27 23:24:41 -04:00`.
- Commercial preferences: revision 8, global draft
  `cabinet-default-neutral-20260727`, zero effects, and no compiled animation.
- `W:\configs\ledblinky\led_channels.json`: unchanged timestamp
  `2026-07-17 22:57:28.3383144 -04:00`; SHA-256
  `CEE9EA0E6571E9139F08931A5C94E48D45178B99E3D23837670515A302E4B094`.
- The vendor log remains at `2026-07-28 08:53:29 -04:00`; all six managed-load
  error records predate this repair and no new error was generated.

## Remaining Owner Acceptance

1. Paint P1 red, P2 green, and utilities/Trackball blue, then use
   **Try on cabinet - 15s**.
2. Confirm the three physical regions use the intended colors and that the
   cabinet returns to neutral DEFAULT.
3. Repeat after using the top-level solid-red command to demonstrate that both
   paths address the same controls.
4. Confirm actual photon colors for all 16 player buttons, A1/A2, mouse
   buttons, start/coin, and which four illuminated P2 buttons are called 1-4.

LWAX controller IDs 1/2/3 are unchanged from authoritative HEAD `ed8bc25a`.
The installed vendor examples do not independently settle multi-controller
indexing, so the owner-observed three-region test remains the acceptance gate.

## Repository and Scope

The authoritative wizard file and the repository stub were not modified. No
neutral default was republished. No branch switch or remote push was performed.
