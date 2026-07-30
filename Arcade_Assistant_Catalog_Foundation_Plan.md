# Arcade Assistant Catalog Foundation Plan

**Created:** 2026-07-29
**Status:** Active foundation work — LED Blinky repair is paused behind this plan
**Purpose:** Single durable source of truth for the Shared Catalog Core that will accelerate discovery across all personas without becoming a new source of truth or control surface.

---

## Architecture Decision

Build **one logical Shared Catalog Core** with four layers:

1. **Portable golden-drive catalog** — pure, shareable game/ROM/platform identity and metadata
2. **Cabinet-local installation/hardware overlay** — this cabinet’s installed games, paths, emulators, capabilities
3. **Persona-scoped read-only projections** — each persona receives only its allowlisted view
4. **Existing persona services retain all write and action authority**

The catalog accelerates discovery.
It never directly launches software, changes configuration, or controls hardware.

---

## Permanent Execution Safeguards

These rules apply to every session below:

- Written plan before every coding session
- Maximum three touched files per execution slice unless separately cleared
- Human-readable code and human-readable/audible status
- No source-of-truth replacement during shadow mode
- No deletion of legacy paths until proven parity and rollback
- No physical cabinet commands without an explicit acceptance step
- No commit, push or production deployment without its own checkpoint

---

## Nine Focused Sessions

### Session 1 — Establish the baseline

Measure identical cold and warm operations on the deterministic and fast builds:

- Exact game lookup
- Natural-language game search
- Alias and clone resolution
- Selection-to-process-spawn timing
- Emulator-resolution timing
- Representative Dewey, Sam and Blinky queries

This determines precisely where the latency exists before we change anything.

**Outcome required:** Measured baseline numbers that justify every later optimization.

---

### Session 2 — Freeze the contracts

Define the shared identities and classify every field:

- `core_game_id`
- Source/LaunchBox game ID
- Platform and canonical ROM alias
- Cabinet ID
- Actor/profile ID
- Logical-control ID
- Device model and cabinet-local device-instance ID
- Session ID
- Source revision, schema version, provenance and content hash

Every field is classified as one of:

- Portable/global
- Customer/tenant-private
- Cabinet-local
- Prohibited from synchronization

Absolute paths, hardware wiring, HID identifiers, BIOS details and secrets remain local.

**Outcome required:** Locked field taxonomy that cannot be violated by later sessions.

---

### Session 3 — Build the catalog in shadow mode

Preferred storage is local SQLite with indexed tables and FTS5, using Python’s standard library and no new dependency — subject to verification during execution.

Requirements:

- Built entirely from existing authoritative sources
- Atomic generation
- Versioned schema
- Source hashes and provenance
- Last-known-good snapshot
- Corruption detection
- Rebuildable at any time
- Non-blocking background refresh
- Existing resolvers remain authoritative

No persona switches to it yet.

**Outcome required:** A complete, versioned, rebuildable shadow catalog that is never consulted by live personas.

---

### Session 4 — Add the cabinet-local overlay

Join portable identities to this cabinet’s:

- Installed game availability
- LaunchBox ID
- ROM location
- Emulator/core and executable
- Working directory
- Score support
- Control capabilities
- Lighting-profile availability
- Gun support

This overlay is regenerated after cloning or when relevant source files change.
It is never uploaded as the portable catalog.

**Outcome required:** Cabinet-specific overlay that can be regenerated cleanly on every clone.

---

### Session 5 — Generate persona projections

Each persona receives only its allowlisted view:

1. **LaunchBox Laura** — search, availability and launch identity
2. **Dewey** — titles, aliases, knowledge and media relationships
3. **Scorekeeper Sam** — score-bearing game and session references
4. **LED Blinky** — ROM identity, logical controls and lighting profiles
5. **Controller Chuck** — logical cabinet-control truth
6. **Controller Wizard** — logical controls plus emulator applicability
7. **Gunner** — supported games, gun models and capability references

All existing persona stores, constitutions, permissions, preview flows and rollback systems remain unchanged.

**Outcome required:** Read-only projections that never grant write or action authority.

---

### Session 6 — Shadow comparison and security verification

Every new result runs beside the legacy result.

Required gates:

- 100% accounting for installed LaunchBox games
- No silent ROM or alias collisions
- No absolute paths in portable exports
- No cross-persona private-data leakage
- No cross-customer or cross-cabinet leakage
- Stale authorization fails closed
- Stale read-only data is visibly marked
- Corrupt index falls back to the last-known-good copy or legacy resolver
- Offline operation succeeds
- Retrieved catalog content cannot authorize actions or alter persona instructions

The security audit also flagged the existing permissive LoRa session storage.
That must be corrected before any shared catalog information is synchronized through SaaS.

**Outcome required:** Proven parity + security gates green before any canary traffic.

---

### Session 7 — Performance and canary cutover

Provisional warm-path targets:

- Exact identity lookup: p95 ≤ 25 ms
- Full catalog search: p95 ≤ 100 ms
- Launch-plan resolution: at least 5× faster than baseline or ≤ 50 ms
- No UI blocking during rebuild
- No additional delay before process spawn

Cutover order:

1. LaunchBox Laura and Dewey read-only queries
2. Sam and Blinky read-only queries
3. Indexed launch resolution
4. Chuck, Wizard and Gunner read-only projections
5. Hardware-facing use only after local re-resolution is proven

Every cutover retains the legacy fallback.

**Outcome required:** Measured performance wins and safe, reversible cutovers.

---

### Session 8 — Golden-drive acceptance

Test a clean clone as though it were a newly sold cabinet:

- Portable catalog hash remains identical
- New cabinet identity is created
- Local overlay rebuilds correctly
- No originating owner data survives
- No originating hardware identity survives
- 2P and 4P cabinet gates work
- Offline search and launching work
- Persona queries remain fast
- Missing hardware fails clearly
- Rollback restores the legacy lookup path

**Outcome required:** A sealed Golden Drive that behaves correctly for a brand-new customer cabinet.

---

### Session 9 — Return to LED Blinky

Once the catalog passes, resume the LED legend repair using indexed identities:

- Audit installed MAME games automatically
- Resolve clones and aliases reliably
- Apply the Start/Coin white cabinet policy
- Preserve explicit per-game designs
- Preview counts and conflicts
- Publish through existing atomic LEDBlinky transactions
- Verify Galaga and a representative physical sample

**Outcome required:** LED Blinky work resumes on a faster, more reliable identity foundation.

---

## Current Position

- The active LED repair is **paused** behind this Catalog Foundation.
- The first executable session is **Session 1 — Establish the baseline** (read-only latency measurement and contract inventory).
- All permanent safeguards remain in force.

This document is the permanent hand-off for the Catalog Foundation work.
Re-load it at the start of every related conversation.
