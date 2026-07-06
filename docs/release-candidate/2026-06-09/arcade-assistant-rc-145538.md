# Arcade Assistant Release Candidate Checklist - 2026-06-09 14:55:38

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/appliance-readiness-2026-06-08`
**Commit:** `0913a67`
**Report:** `docs/release-candidate/2026-06-09/arcade-assistant-rc-145538.md`
**Latest Appliance Preflight:** `docs/preflight/2026-06-08/appliance-preflight-173413.md`
**Preflight Verdict:** `READY TO COMMIT`

## Summary

- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.
- This report is suitable for release-candidate planning, not final customer ship approval.
- Controller Wizard voice casting is deferred; current `voice_profile: "wiz"` remains unchanged.

## Blockers

None.

## Warnings

- Working tree has uncommitted changes; review before treating this as an RC snapshot.

## Panel Validation Matrix

| Panel | Software | Dry Run | Physical Clone | Note |
| --- | --- | --- | --- | --- |
| Doc | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Cabinet overview and preflight are software-verifiable; cloned-cabinet behavior is still deferred. |
| Vicky | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Active actor, consent, and voice transcript flows can be dry-run; real mic/room behavior waits for cabinet proof. |
| LoRa | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Launch context and SAM handoff can be tested locally; cloned-cabinet launch reliability is unknown. |
| Dewey | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Local LaunchBox media lookup can be dry-run; cabinet display/voice timing remains physical proof. |
| SAM | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | MAME score/tournament evidence can be dry-run in the office; cabinet tournament flow remains unknown. |
| Chuck | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Readiness, catalog, and config safety are testable; live encoder proof waits for cloned hardware. |
| Wiz | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Controller Wizard config previews can be dry-run; voice casting is explicitly deferred. |
| Blinky | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | LED contracts can be checked; actual device output remains not measured until cabinet testing. |
| Gunner | `software_verified` | `dry_run_verified` | `physical_validation_unknown` | Retro Shooter readiness logic is testable; physical HID/calibration proof is deferred. |

## Dry-Run Acceptance

- SAM/LoRa: office MAME launch, score baseline, tournament binding, pending winner review.
- Chuck/Wiz: controller config previews, mapping file validation, and voice-write rejection.
- Dewey: LaunchBox title/media/video snap lookup with inline response behavior.
- Vicky: active actor, consent, visible transcript, and TTS/STT readiness context.
- Gunner/Blinky: report not measured unless real hardware evidence exists.

## Deferred Physical Validation

- `physical_validation_unknown`: Vicky microphone and room timing on the cloned cabinet.
- `physical_validation_unknown`: LoRa launch reliability from cloned drive paths.
- `physical_validation_unknown`: Dewey media playback on the cabinet display/audio stack.
- `physical_validation_unknown`: SAM MAME score observation during real cabinet play.
- `physical_validation_unknown`: Chuck live encoder input proof.
- `physical_validation_unknown`: Wiz handheld/gamepad physical capture.
- `physical_validation_unknown`: Blinky live LED output.
- `physical_validation_unknown`: Gunner Retro Shooter HID detection and calibration.

## Git Status

```text
## codex/appliance-readiness-2026-06-08
 M ROLLING_LOG.md
?? docs/release-readiness/2026-06-09-red-to-green-clone-closure.md
```
