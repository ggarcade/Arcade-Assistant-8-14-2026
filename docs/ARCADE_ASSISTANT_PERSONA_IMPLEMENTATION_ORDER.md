# Arcade Assistant Persona Implementation Order

Date: 2026-05-27
Status: Working roadmap

This file records the agreed order for finishing the Arcade Assistant panels and personas. The purpose is to preserve pace across sessions: when a new session starts, this document should be enough to recover the current plan without replaying the whole discussion.

## Copy-Paste Order

1. Controller Wiz
2. Controller Chuck
3. Dewey
4. Vicky Voice
5. LaunchBox LoRa
6. ScoreKeeper Sam
7. LED Blinky
8. Gunner
9. Doc
10. Final Integration / QA

## Why This Order

The order prioritizes current context first, then shared controller architecture, then the cross-Gem routing and identity foundations, then the game launch lifecycle, then the dependent systems.

Controller Wiz goes first because the current work is already in his lane: handheld/gamepad emulator configuration, PCSX2 capability orchestration, mode-aware preview/apply/restore behavior, and future emulator expansion.

Controller Chuck goes second because he owns the arcade cabinet and control-panel mapping truth. Wiz and Chuck share the same broad control-configuration problem from different physical-input directions, so finishing them back to back preserves context.

Dewey goes third because his handoff-chip system is the best existing model for cross-Gem routing. Once Chuck and Wiz are squared away, Dewey should become the template for how the rest of the Gems route customers without restarting intake.

Vicky Voice goes fourth because voice, TTS/STT, consent, active actor identity, and the tenancy/profile contract affect nearly every panel. Vicky should provide the active profile signal, not take on every profile-specific feature.

LaunchBox LoRa goes fifth because she owns the launch and platform-routing spine. LoRa feeds the game context that ScoreKeeper Sam and LED Blinky need.

ScoreKeeper Sam goes sixth because Sam depends on LoRa for game/session context and Vicky for actor identity. His V1 should focus on reliable score capture, proof handling, review workflows, and safe scoreboard writes.

LED Blinky goes seventh because V1 lighting should follow cabinet/game context, not per-person profile preferences. Blinky can be made reliable after LoRa's launch lifecycle is stable.

Gunner goes eighth because light-gun setup is important but more isolated. He benefits from the established routing, voice, and profile conventions but should not block the core control, launch, score, and lighting path.

Doc goes ninth because he is the cross-cabinet diagnostician. He needs stable signals from the other panels before his persona and diagnostic mode can be made useful without major rework.

Final Integration / QA comes last because the full promise only appears when routing, voice/chat mode behavior, active profile identity, capability envelopes, backups, validation, handoffs, and customer/master-prep phrasing all work together.

## Detailed Roadmap

### 1. Controller Wiz

Goal: Finish handheld/gamepad emulator configuration.

Primary work:

- Ship the PCSX2 capability orchestrator with preview, apply, restore, validation, backup, hash checks, and PCSX2-closed gating.
- Preserve the voice/chat mode split: voice diagnoses and prepares; chat previews and writes.
- Add deterministic response templates for customer and master-prep sessions.
- Expand the capability plan beyond PCSX2 into the emulator set Wiz actually owns, without claiming all emulators in Arcade Assistant.
- Support per-emulator gamepad preference workflows, such as reversing A/B for RetroArch NES without changing the global cabinet map.

Produces:

- A safe emulator-controller write lane.
- A repeatable capability pattern for future Wiz-owned emulator configs.
- A clear customer explanation of what Wiz can and cannot edit.

Exit criteria:

- PCSX2 path works end to end.
- The emulator expansion plan is documented.
- Voice cannot write.
- Chat writes are preview-gated and restorable.
- Wiz routes arcade/control-panel, light-gun, lighting, LaunchBox, and system-health requests to the correct Gem.

### 2. Controller Chuck

Goal: Finish arcade cabinet and control-panel mapping truth.

Primary work:

- Harden the cabinet/control-panel mapping model.
- Make Chuck's sync output the trusted source for arcade-style controls.
- Ensure Wiz can read from or align with Chuck where appropriate without overwriting Chuck-owned mappings.
- Add customer-safe templates for mapping conflicts, sync decisions, and out-of-lane requests.

Produces:

- A stable physical-control foundation for cabinet play.
- Clear ownership boundaries between Chuck and Wiz.

Exit criteria:

- Arcade/control-panel mappings are previewable, explainable, and safely writable.
- Chuck owns cabinet controls; Wiz owns handheld/gamepad emulator config.
- Cross-routing between Chuck and Wiz is obvious to the customer.

### 3. Dewey

Goal: Use Dewey as the model for cross-Gem handoff chips and routing.

Primary work:

- Audit Dewey's existing chip/handoff system.
- Define the shared handoff payload shape for all Gems.
- Keep Dewey as coordinator and router, not the owner of specialist writes.
- Make handoff chips carry enough context that the receiving Gem does not restart intake.

Produces:

- A reusable routing and handoff pattern.
- The customer-facing chip behavior that other panels can copy.

Exit criteria:

- Dewey can package recent turns, detected artifacts, blocked actions, diagnosis, and recommended next action.
- Other personas can adopt the same handoff model later without redesigning it.

### 4. Vicky Voice

Goal: Stabilize voice, TTS/STT, active actor identity, and profile/tenancy contract.

Primary work:

- Fix premature microphone cutoff and TTS flow issues.
- Clarify the V1 tenancy contract: active actor follows the Arcade Assistant experience.
- Keep profile identity practical: active person, preferences, score ownership, and panel highlighting.
- Avoid V1 scope creep into every possible per-profile customization.

Produces:

- A reliable voice entry point.
- A stable active profile signal for LoRa, Sam, Wiz, Chuck, and other panels.

Exit criteria:

- Vicky can set or confirm the active actor.
- Other panels can read the active actor.
- Voice mode follows short-response rules.
- The tenancy file is useful without becoming a multi-year profile system.

### 5. LaunchBox LoRa

Goal: Finish LaunchBox routing, platform XML awareness, and game launch context.

Primary work:

- Make LoRa reliable around platform routing, emulator entries, launch metadata, and LaunchBox XML diagnostics.
- Keep LoRa from editing emulator-specific config owned by Wiz, Chuck, Gunner, or Blinky.
- Emit useful game/session context for Sam and Blinky.

Produces:

- Stable game launch and platform context.
- A reliable source of "what game/platform is active or being launched."

Exit criteria:

- LoRa can diagnose LaunchBox routing issues.
- LoRa routes emulator config issues to the right Gem.
- Sam and Blinky can depend on LoRa's launch context.

### 6. ScoreKeeper Sam

Goal: Make scoring useful, safe, and tied to the active actor and game context.

Primary work:

- Tie score records to Vicky's active actor.
- Use LoRa's game/platform context.
- Define what Sam can prove automatically versus what needs customer review.
- Keep score writes safe, auditable, and restorable where practical.

Produces:

- Practical score tracking for V1.
- Clear behavior for single-player and multiplayer score attribution.

Exit criteria:

- Sam can show and update the right player's records.
- Score writes are confirmation-gated where needed.
- Sam does not overclaim live score extraction for unsupported games.

### 7. LED Blinky

Goal: Make lighting reliable across games and cabinets without per-person lighting preferences in V1.

Primary work:

- Focus on game-aware lighting and verbal lighting effects.
- Read the relevant LED Blinky configuration state.
- Add safe editing only for clearly owned lighting config files.
- Avoid profile-specific lighting in V1 unless it turns out to be trivial.

Produces:

- Lighting that follows the game/cabinet context.
- A Blinky persona that can explain and safely adjust lighting configuration.

Exit criteria:

- Blinky works consistently for game profiles.
- Verbal lighting effects are available.
- Profile-specific lighting is explicitly deferred to V2 unless proven small.

### 8. Gunner

Goal: Finish light-gun diagnostics and configuration around the GUI's intended promise.

Primary work:

- Audit what Gunner's panel already exposes.
- Map GUI promises to implemented backend behavior.
- Add safe capability lanes for light-gun calibration/configuration where appropriate.
- Route non-light-gun requests out clearly.

Produces:

- A focused light-gun assistant.
- A clear implementation gap list for any remaining light-gun work.

Exit criteria:

- Gunner can identify light-gun setup state.
- Gunner can explain and preview supported fixes.
- Unsupported light-gun behavior is documented rather than hand-waved.

### 9. Doc

Goal: Turn Doc into the cross-cabinet system-health diagnostician.

Primary work:

- Add diagnostic mode to Doc's GUI.
- Define what system-health signals Doc can read.
- Make Doc route specialist repairs to the correct Gem instead of editing out of lane.
- Use the established handoff-chip pattern.

Produces:

- A practical system-health panel.
- The final cross-Gem routing layer.

Exit criteria:

- Doc can diagnose broad cabinet health.
- Doc can package handoffs to specialist Gems.
- Doc does not become an unsafe universal editor.

### 10. Final Integration / QA

Goal: Verify the Arcade Assistant experience as one local system.

Primary work:

- Test voice and chat mode behavior across all personas.
- Test master-prep versus customer session phrasing.
- Test active actor/profile propagation.
- Test handoff chips and payloads.
- Test capability preview, apply, backup, validation, and restore flows.
- Test out-of-lane routing for each Gem.

Produces:

- The V1 release candidate.
- A final acceptance checklist for cabinet/customer use.

Exit criteria:

- Customers can move across panels without losing context.
- Writes are owned, gated, backed up, and restorable.
- Each persona knows its lane.
- V1 features are complete without drifting into V2 scope.

## Scope Decisions To Preserve

- Per-person LED lighting is V2 unless later proven very small.
- Vicky owns active actor/profile identity; she does not own every profile-specific preference.
- Wiz owns handheld/gamepad emulator configuration.
- Chuck owns arcade cabinet/control-panel mappings.
- LoRa owns LaunchBox routing and platform XML diagnostics.
- Sam owns scorekeeping and score evidence workflows.
- Blinky owns lighting configuration and effects.
- Gunner owns light-gun setup.
- Doc owns cross-cabinet diagnosis and routes specialist repairs.
- Dewey owns coordination and handoff behavior, not specialist writes.

## Existing Roadmap Docs

- `docs/WIZ_EMULATOR_CAPABILITY_EXPANSION_AND_HANDOFF_CHIPS.md`
- `docs/LED_BLINKY_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/GUNNER_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/DOC_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/CONTROLLER_CHUCK_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/LAUNCHBOX_LORA_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/SCOREKEEPER_SAM_V1_PANEL_AND_PERSONA_PLAN.md`
- `docs/DEWEY_V1_PANEL_AND_PERSONA_PLAN.md`
