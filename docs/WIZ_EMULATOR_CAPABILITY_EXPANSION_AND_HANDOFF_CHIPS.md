# Wiz Emulator Capability Expansion And Handoff Chips

Session note date: 2026-05-27

## Purpose

This is the next-session plan for Console Wizard, also called Wiz or Control-A-Wizard in conversation.

The immediate priority is not Dewey-style handoff chips. The immediate priority is expanding Wiz's situational awareness and safe configuration-file capability beyond the current PCSX2-only AI capability surface, but only for the emulator domains Wiz actually owns on the Console Wizard panel.

The Dewey chip system is worth copying later, but it should come after the emulator capability registry is broadened.

## Current State

- The Wiz PCSX2 v3 capability orchestrator is implemented.
- `wizard_capability_action` is the safe action envelope.
- PCSX2 has deterministic preview, apply, restore, validation, backup, rollback, hash, TTL, and process-lock semantics.
- Wiz-specific mode inversion is now durable: regular chat is the only preview/apply/restore action surface.
- Wiz Diagnostic Mode/voice is hands-free brainstorming and triage. It preserves the same drawer/session/history but must not queue or execute config actions, including read-only preview cards.
- Session audience is fixed at session start as `master_prep` or `customer`.
- The AI-facing capability registry is compact and inference-driven across the default Wizard-owned emulator set.
- Cabinet-specific divergences stay registry-explicit; long per-emulator prose stays out of the registry.
- Update: v1 executable capability actions now exist for all default Wizard-owned lanes. Generic patch lanes require exact reviewed flat key/value patches; Dolphin and Cemu remain structured guarded lanes that cannot be bypassed by AI action cards.

## Wizard-Owned Emulator Target Set

For the next session, expand Wiz only across the default-visible Wizard-owned console, handheld, and gamepad emulator domains. Do not expand Wiz to every Arcade Assistant emulator.

The current default Wizard-facing set is:

- RetroArch
- Dolphin
- Cemu
- PCSX2
- RPCS3
- Redream
- DuckStation
- PPSSPP
- Yuzu
- Xenia
- Vita3K

Chuck-owned or arcade-facing domains stay out of Wiz's write surface, including MAME, MAME gamepad, Model 2, Supermodel, Demul, Naomi, Atomiswave, Daphne, Daffy, Hypseus, and TeknoParrot. Those should route or remain hidden according to the existing domain policies.

## Implemented Direction

Build a registry-driven Wiz capability surface for the Wizard-owned emulator set.

The user-visible goal:

> When the customer asks, "What can you do for configuration files?", Wiz should answer from the live capability registry and describe the Console Wizard-owned emulator lanes, not just PCSX2.

The technical goal:

> Every emulator lane gets an explicit access tier before it is exposed to the model. Wiz can only offer writes for lanes that already have backend-owned safety semantics.

## Capability Tiers

Each emulator capability resolves into one of these tiers:

- `inspect`: Wiz can read and describe config state, paths, process blockers, and current support status.
- `preview`: Wiz can generate or display a proposed config change without writing, but only in regular chat.
- `apply_restore`: Wiz can preview, require confirmation, apply through a backend-owned route, validate, back up, and restore, but only in regular chat.
- `guarded_apply_restore`: structured lane with route-specific proof, process or environment gates, backup, and restore.
- `route_only`: Wiz must hand off to the owning Gem.
- `hidden_audit`: Wiz may retain backend truth for diagnostics, but the lane is not part of the default customer-facing answer.

Do not add a broad "write arbitrary emulator config" path. That would weaken the safety architecture that made PCSX2 acceptable.

## Registry Expansion Plan

1. Keep `pcsx2.keyboard_sdl_pad1` as the proven executable capability pattern.
2. Add compact registry entries for the default Wizard-owned emulator set.
3. Derive registry entries from backend domain policy data where possible:
   - classification
   - ownership lane
   - default visibility
   - controller config read support
   - controller config preview support
   - controller config write support
   - dedicated route availability
   - process lock requirements
   - known blocker or reason
4. Expose compact capability summaries to the prompt instead of long per-emulator descriptions.
5. Use capability IDs consistently:

```text
{emulator}.{domain}_{input_or_adapter}_{profile}
```

Examples:

```text
pcsx2.keyboard_sdl_pad1
dolphin.gcpad_xinput_player1
cemu.controller_profile_player1
retroarch.autoconfig_gamepad_player1
duckstation.controller_sdl_player1
ppsspp.controls_gamepad_player1
```

The current registry IDs are intentionally cabinet-specific and compact: `retroarch.cfg_autoconfig`, `dolphin.gcpadnew`, `cemu.controller_profile`, `pcsx2.keyboard_sdl_pad1`, `rpcs3.pad_yaml`, `redream.controller_cfg`, `duckstation.controller_ini`, `ppsspp.controls_ini`, `yuzu.controller_ini`, `xenia.input_toml`, and `vita3k.controls_yaml`.

## Safe Capability Discovery Language

Replace the PCSX2-only discovery answer with registry-aware language.

Master-prep target:

> I can inspect the Console Wizard-owned emulator config lanes and safely preview or apply changes where the backend has a protected route. PCSX2 is fully wired now; Dolphin, Cemu, RetroArch, DuckStation, PPSSPP, RPCS3, Redream, Yuzu, Xenia, and Vita3K should be reported by their current support tier.

Customer target:

> I can help with controller configuration for the console and handheld emulators on this panel. I will show a preview first, and only write changes for emulator lanes that are safely wired for apply and backup.

Voice target:

> I can check the console and handheld emulator config lanes. Switch to chat for previews or writes.

## Backend Rules

- Writes remain backend-owned.
- Chat confirmation remains required.
- Voice/Diagnostic Mode preview/apply/restore rejection remains enforced at the backend.
- Process-lock checks remain per emulator.
- Backups are created before writes.
- Restore references must come from actual backend apply results.
- Readable and route-only registry entries must reject writes at the handler.
- A capability that is not registered cannot be guessed by the model.

## Emulator Lane Audit

Use this as the starting audit list next session:

- PCSX2: already structured through the v3 capability path.
- Dolphin: has structured controller-config preview, apply, backup, and restore services. Confirm how it should enter the capability registry.
- Cemu: has structured controller-profile preview and apply-plan routes. Confirm restore and validation semantics before exposing apply.
- RetroArch: has generator and generic writer support. Confirm whether its current path is safe enough for `apply_restore` or should start as `preview`.
- DuckStation, PPSSPP, RPCS3, Redream, Yuzu, Xenia, Vita3K: renderer lanes exist in the Console Wizard panel. Confirm backend route support and classify each as `inspect`, `preview`, or `apply_restore`.
- Citra and Flycast variants: keep out of the default Wizard answer unless domain policy says they are visible and Wizard-owned.

## Frontend Work

- Update `frontend/src/panels/console-wizard/wizCapabilityConstitution.js` so the AI-facing registry is not hardcoded to PCSX2 only.
- Add a helper that merges static constitution rules with live `cabinetContext` and `emulators` data.
- Keep the prompt payload compact:
  - write-ready emulator names
  - preview-only emulator names
  - inspect-only emulator names
  - route-only domains
  - blockers
- Update `assembleWizContext()` so capability discovery can answer from registry categories.
- Keep `recentTurns` and mode-tagged history unchanged.

## Backend Work

- Add or extend a registry endpoint/helper that returns Wiz capability entries by emulator lane.
- Map existing Console Wizard domain policy into the access tiers above.
- Add enforcement tests proving route-only and readable tools cannot write.
- Add tests proving Chuck-owned arcade domains do not become Wiz-writable.
- For every new `apply_restore` lane, verify:
  - preview hash or plan hash
  - explicit confirmation
  - process lock
  - target path allowlist
  - backup creation
  - validation
  - restore

## Prompt Work

- Update capability discovery templates to be registry-category driven.
- Preserve deterministic routing:
  - MAME, Neo Geo, Naomi, Atomiswave, arcade platform: Chuck
  - light guns: Gunner
  - LEDs or lighting: Blinky
  - LaunchBox platform routing or platform XML: LoRa
  - cross-cabinet system health: Doc
- Continue suppressing tool-call play-by-play.
- Keep voice responses short.
- Make Wiz say "I can inspect or preview that" when a lane is not write-ready, instead of implying it can apply changes.

## Dewey Handoff Chip Pattern

Dewey currently provides the model for later Wiz handoff chips:

- `buildHandoffSummary()` creates a short two-sentence handoff summary capped around 200 characters.
- `sendHandoffToServer()` posts `{ target, summary, timestamp }` to `/api/local/dewey/handoff`.
- `handleOpenPanel()` interrupts speech, saves the handoff, and navigates to `/assistants?agent={panelId}&context={encodedSummary}`.
- The UI renders a handoff section with a quote and clickable helper chips.
- Overlay mode expands before navigation.

For Wiz, the later version should use the same UI pattern but a richer payload:

- Target Gem: Chuck, Gunner, Blinky, LoRa, or Doc.
- Trigger reason: deterministic route trigger reason.
- Recent mode-tagged turns: capped at 10.
- Detected artifacts: config files, running processes, controller devices.
- Blocked actions: rejected write attempts or route-only capability attempts.
- Current diagnosis.
- Recommended next action.

Use the v3 handoff payload shape already locked in `backend/services/wiz_constitution.py` as the schema source.

## Handoff Chip Deferral

Do not implement Wiz handoff chips before the emulator capability registry is expanded.

Reason:

- The customer-facing issue right now is that Wiz under-reports its configuration-file scope.
- Handoff chips are valuable, but they do not solve the "Wiz only says PCSX2" problem.
- Implementing chips first risks polishing routing while the core capability answer is still too narrow.

## Acceptance Criteria For Next Session

- Asking "what can you do for configuration files?" produces a registry-driven answer across the default Wizard-owned emulator set.
- The answer distinguishes `apply_restore`, `preview`, and `inspect` lanes.
- PCSX2 remains fully wired and safe.
- Dolphin and Cemu are only marked write-ready if their structured routes satisfy the same safety expectations.
- No Chuck-owned arcade domain becomes Wiz-writable.
- Voice still cannot write.
- The prompt does not list every raw registry entry unless the customer asks for detail.
- Customer-mode answers stay short and action-focused.
- Master-prep answers can expose more diagnostic context.

## Test Plan

- Backend: registry entries are generated with the correct access tier.
- Backend: write attempts against `readable`, `preview`, `route_only`, and unknown capability IDs are rejected.
- Backend: Chuck-owned arcade domains cannot be made writable through Wiz capability actions.
- Backend: every new write-ready lane has preview, confirmation, backup, validation, and restore tests.
- Frontend: capability discovery summarizes by category, not by dumping the full registry.
- Frontend: `assembleWizContext()` includes compact registry categories.
- Frontend: mode-tagged history and session audience behavior remain unchanged.
- Prompt regression: "MAME" routes to Chuck.
- Prompt regression: "light gun" routes to Gunner.
- Prompt regression: "LaunchBox platform XML" routes to LoRa.
- Manual: with the 8BitDo controller connected, ask Wiz what controller is connected, then ask what config files it can handle.
- Manual: ask in voice "can this be fixed?" and confirm Wiz routes to chat preview without offering a verbal write.

## Recommended Order

1. Build the registry expansion and discovery answer first.
2. Classify emulator lanes conservatively.
3. Wire additional preview/apply actions only where backend safety already exists.
4. Add tests for route boundaries.
5. Return later for Dewey-style Wiz handoff chips.
