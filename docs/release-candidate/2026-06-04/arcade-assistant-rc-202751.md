# Arcade Assistant Release Candidate Checklist - 2026-06-04 20:27:51

**Verdict:** NEEDS ATTENTION
**Branch:** `codex/git-discipline-2026-06-04`
**Commit:** `d3cbceb`
**Report:** `docs/release-candidate/2026-06-04/arcade-assistant-rc-202751.md`
**Latest Appliance Preflight:** `docs/preflight/2026-06-04/appliance-preflight-202658.md`
**Preflight Verdict:** `NEEDS ATTENTION`

## Summary

- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.
- This report is suitable for release-candidate planning, not final customer ship approval.
- Controller Wizard voice casting is deferred; current `voice_profile: "wiz"` remains unchanged.

## Blockers

None.

## Warnings

- .env.production: contains a public/read-only Supabase-style JWT; review before cloning
- Latest appliance preflight needs attention; review its warnings before RC use.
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
## codex/git-discipline-2026-06-04
 M backend/services/cabinet_overview_service.py
 M backend/tests/test_cabinet_overview_service.py
 D frontend/dist/assets/Assistants-bb6f3fc4.js
 D frontend/dist/assets/CabinetHighScoresPanel-8195158b.js
 D frontend/dist/assets/ConsoleWizardPanel-30866a20.js
 D frontend/dist/assets/ContentDisplayManager-f6de7809.js
 D frontend/dist/assets/ControllerChuckPanel-b15c2942.js
 D frontend/dist/assets/ControllerChuckPanel-df781ff9.js
 D frontend/dist/assets/ControllerPanel-f2fe0afa.js
 D frontend/dist/assets/DeweyPanel-13296835.js
 D frontend/dist/assets/EngineeringBaySidebar-1612475f.js
 D frontend/dist/assets/GunnerPanel-0dd344d8.js
 D frontend/dist/assets/LEDBlinkyPanelWrapper-52e3f2c4.js
 D frontend/dist/assets/LaunchBoxPanel-77e93c70.js
 D frontend/dist/assets/MarqueeDisplay-3d82432a.js
 D frontend/dist/assets/MarqueeDisplayV2-7914eaec.js
 D frontend/dist/assets/MarqueeMedia-57d9ea1e.js
 D frontend/dist/assets/MarqueeText-d6020c22.js
 D frontend/dist/assets/ScoreKeeperPanel-1a5fadfa.js
 D frontend/dist/assets/SystemHealthPanel-37e04bac.js
 D frontend/dist/assets/SystemHealthPanel-b177518a.css
 D frontend/dist/assets/VoicePanel-313e0bcb.js
 D frontend/dist/assets/index-46502e26.js
 D frontend/dist/assets/ttsClient-55ee9c90.js
 D frontend/dist/assets/useGemSpeech-3ba70a5f.js
 M frontend/dist/index.html
 M frontend/src/panels/system-health/SystemHealthPanel.jsx
 M frontend/src/panels/system-health/docContextAssembler.js
 M frontend/src/panels/system-health/system-health.css
 M package.json
 M register_cabinet.py
 M scripts/preflight_appliance.py
 M tests/frontend/cabinetOverviewContracts.test.js
?? docs/preflight/2026-06-04/appliance-preflight-202440.md
?? docs/preflight/2026-06-04/appliance-preflight-202658.md
?? docs/release-candidate/
?? frontend/dist/assets/Assistants-a32a6188.js
?? frontend/dist/assets/CabinetHighScoresPanel-2646e431.js
?? frontend/dist/assets/ConsoleWizardPanel-a82f49da.js
?? frontend/dist/assets/ContentDisplayManager-ea75724a.js
?? frontend/dist/assets/ControllerChuckPanel-7e135ef6.js
?? frontend/dist/assets/ControllerChuckPanel-7ed149d0.js
?? frontend/dist/assets/ControllerPanel-8df825c6.js
?? frontend/dist/assets/DeweyPanel-8dfeb41a.js
?? frontend/dist/assets/EngineeringBaySidebar-ece663d1.js
?? frontend/dist/assets/GunnerPanel-d392be35.js
?? frontend/dist/assets/LEDBlinkyPanelWrapper-5ff8b4ab.js
?? frontend/dist/assets/LaunchBoxPanel-439011b3.js
?? frontend/dist/assets/MarqueeDisplay-5ffb6165.js
?? frontend/dist/assets/MarqueeDisplayV2-f5c67f32.js
?? frontend/dist/assets/MarqueeMedia-0c6ed245.js
?? frontend/dist/assets/MarqueeText-614b0c05.js
?? frontend/dist/assets/ScoreKeeperPanel-6dce93ca.js
?? frontend/dist/assets/SystemHealthPanel-63ee936e.js
?? frontend/dist/assets/SystemHealthPanel-e12be45b.css
?? frontend/dist/assets/VoicePanel-1527d2c5.js
?? frontend/dist/assets/index-9f13fa80.js
?? frontend/dist/assets/ttsClient-3bdc6dac.js
?? frontend/dist/assets/useGemSpeech-fa3ad21f.js
?? scripts/release_candidate_check.py
?? tests/test_release_candidate_check.py
```
