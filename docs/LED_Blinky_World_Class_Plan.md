# LED Blinky World-Class Plan

## Purpose

This document is the master roadmap for LED Blinky work. It defines which source owns each decision, the order of future delivery, and the evidence required to close Session 1.

## Authority hierarchy

The layers have separate responsibilities and must not override one another:

1. **Controller Chuck `controls.json` - encoder-board input authority.** Chuck's completed wizard owns the proven physical-input legend used by MAME and the other Chuck-owned arcade lanes. No LED workflow may rewrite or reconcile this file.
2. **Wizard `led_channels` - LED-board endpoint and eligibility authority.** This is the immutable source of truth for which LED endpoints exist and are eligible. A downstream layer must not add, rename, infer, or enable an endpoint.
3. **Cabinet bindings - evidence only.** Version 3 bindings attest that the current Chuck inputs and current LED endpoints were physically observed together. They are cabinet-specific proof, not a third calibration or reconciliation authority.
4. **Cabinet coordination - portable game intent.** The coordination layer stores only logical actions, logical controls, colors, and voice labels. On each cabinet it compiles that intent through the current Chuck and LED calibrations without changing either base legend.
5. **Commercial Preferences, revision 8 - neutral-color source.** Revision 8 supplies the neutral colors used by the experience. It does not define endpoint eligibility or semantic bindings.

Conflict rule: Chuck wins physical input questions, `led_channels` wins LED endpoint and eligibility questions, cabinet evidence may only report agreement or drift, coordination owns portable per-game intent, and Commercial Preferences revision 8 wins neutral-color questions. Unresolved conflicts stop implementation until the owning source is clarified.

## Cabinet coordination delivery

**Software status: IMPLEMENTED; physical acceptance remains open.**

- Portable schema: `cabinet_layout_intent.v1`; hardware codes, device identities, and LED channels are rejected.
- Modes: Lighting Only and Gameplay + Lighting.
- Player bounds: one through four players; P3/P4 are limited to Buttons 1-4, Start, and Coin.
- Safety: reviewed preview, owner-separated changes, exact before/after transaction journal, readback, rollback, idempotency, interrupted-write recovery, and human-readable plus audible status.
- Clone rule: portable intents survive factory seal; cabinet UUIDs, evidence, channel maps, receipts, and active cabinet state do not.
- Emulator truth: MAME is the currently proven end-to-end per-ROM lane. MAME Gamepad and Supermodel remain fail-closed in the neutral coordinator until their per-game adapters are proven. Model 2 remains blocked because its native binary `CFG/*.input` format lacks hardware proof.
- The original Controller Chuck and LED Blinky wizards remain separate because they calibrate separate physical boards.

## Ordered roadmap

Each phase depends on the prior phase being stable and evidenced.

1. **Stabilization and provenance**
   - Close Session 1 with reproducible bindings, tests, runtime identity, hashes, owner/Photon confirmation, and a traceable commit.
   - Preserve the authority boundaries above.
2. **Animation freedom**
   - Add expressive animation behavior within the authorized endpoints, bindings, and safety limits.
   - Keep deterministic fallbacks and avoid coupling animation choices to endpoint discovery.
3. **Language and game knowledge**
   - Interpret natural-language intent and game context, then resolve it through existing bindings.
   - Knowledge may improve selection; it may not invent endpoints or bypass eligibility.
4. **Opt-in profile**
   - Add explicit, reversible personalization only after informed opt-in.
   - Keep a complete non-profile experience and define retention, reset, and deletion behavior before launch.
5. **Per-game V2**
   - Build per-game behavior on the stabilized knowledge and opt-in profile layers.
   - Treat V2 as an extension of the same authority model, not a parallel configuration system.

## Session 1 charter

**Status: OPEN**

### Objective

Make the reference two-player cabinet's physical lighting and restoration trustworthy enough to support every later roadmap phase.

### In scope

- Complete the 28-control marry pass and save `config/mappings/cabinet_bindings.json` as evidence-only version 3.
- Remove `cabinet_binding_missing` so Natural Fit preview and Apply are no longer fail-closed.
- Eliminate the normal Design Mode clear-output race without changing Physical Try ownership.
- Prove post-Try restoration for all 16 player buttons, P2 Button 6, P2 Button 8, the full-RGB trackball, and both players' Start/Coin buttons.
- Preserve the passing LED Blinky frontend and backend test baseline.
- Obtain explicit owner photon confirmation and record the closing evidence.

### Out of scope

- New animation capabilities.
- New language or game-knowledge behavior.
- Profiles or implicit personalization.
- Per-game V2 behavior.
- Four-player physical output.
- Commercial LEDBlinky ownership, service-role, or identity changes.
- Any inferred, renamed, or newly enabled LED endpoint.

### Closure evidence

Session 1 remains open until every item below is filled with reviewable evidence.

| Required evidence | Placeholder |
| --- | --- |
| Binding evidence | **OPEN -** `[links, report, or captured mapping evidence]` |
| Tests | **OPEN -** `[commands, environment, results, and timestamp]` |
| Owner photon confirmation | **OPEN -** `[confirmation, owner, and timestamp]` |
| PID | **OPEN -** `[runtime process ID and capture timestamp]` |
| Hashes | **OPEN -** `[artifact/file names, algorithms, and digest values]` |
| Commit | **OPEN -** `[closing commit SHA; not yet recorded]` |

### Closure rule

Session 1 may be marked **CLOSED** only when all six evidence fields are complete, internally consistent, and reviewed. A partial pass, verbal assumption, or planned follow-up is not closure.

### Exact next physical session

1. Load the implemented backend/frontend through the normal controlled restart; this will clear the old in-memory 0/28 listener.
2. Start a fresh two-player marry and complete all 28 controls without skips.
3. Finish and save the evidence-only version-3 binding, then verify the shared legend.
4. Preview one deliberately visible two-player MAME layout and confirm the owner-separated Chuck, Blinky, and coordinator changes.
5. Apply once, confirm the real photons with the owner, and verify neutral DEFAULT restoration after the bounded try, including P2 Buttons 6/8, trackball, and both Start/Coin controls.
6. Record PID, hashes, owner confirmation, tests, binding evidence, and the closing commit before marking Session 1 closed.

An actual PactoTech 4000T cabinet still requires its own 48-control marry and P3/P4 photon/restoration acceptance. Software support is not physical proof.
