# LED Blinky World-Class Plan

## Purpose

This document is the master roadmap for LED Blinky work. It defines which source owns each decision, the order of future delivery, and the evidence required to close Session 1.

## Authority hierarchy

The layers have separate responsibilities and must not override one another:

1. **Wizard `led_channels` - endpoint and eligibility authority.** This is the immutable source of truth for which LED endpoints exist and are eligible. A downstream layer must not add, rename, infer, or enable an endpoint.
2. **Bindings - semantic mapping authority.** Bindings map meaning and intent to eligible wizard channels. They may reference only endpoints already authorized by `led_channels`.
3. **Commercial Preferences, revision 8 - neutral-color source.** Revision 8 supplies the neutral colors used by the experience. It does not define endpoint eligibility or semantic bindings.

Conflict rule: `led_channels` wins endpoint and eligibility questions, bindings win semantic-mapping questions, and Commercial Preferences revision 8 wins neutral-color questions. Unresolved conflicts stop implementation until the owning source is clarified.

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

- Complete the 28-control marry pass and save `config/mappings/cabinet_bindings.json` as version 2.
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
