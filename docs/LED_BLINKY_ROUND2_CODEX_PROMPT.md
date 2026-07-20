# Codex Prompt — LED Blinky Round 2: Conversational Control & Self-Diagnosis

Paste everything below this line into Codex (plan mode first).

---

Work on `v2-clean` in `W:\Arcade Assistant Local`. Natural Fit Phase A is merged and
reviewed (`cef13e1c`); read `docs/NATURAL_FIT_MODE_SPEC.md` for the product rules that
remain law. This round makes the LED Blinky panel feature-complete on the AI side so
the same pattern can then be carried to Controller Chuck.

## Scope — four features, LED Blinky only

1. **Chat context injection.** Blinky's chat turns must carry: the current/last
   selected game (rom, title, platform — BlinkyProcessManager already tracks it),
   the active user profile (the panel's profile chips, e.g. Bobby), Natural Fit
   status, and the cabinet's player count. Goal: "make my fire button deep red for
   Galaga" resolves game and profile without interrogating the operator.
2. **Profile-scoped per-game lighting.** Extend per-game lighting storage and the
   `led.game_profile.read/apply` + `led.design.remember_game` capabilities with a
   user-profile dimension (profile × game), defaulting to the active profile.
   Explicit operator arrangements continue to outrank Natural Fit plans.
3. **Suggestion chips.** Seed the chat drawer with 4–6 example commands (e.g.
   "Light Galaga my way", "Sunset mode", "Why is button 5 dark?") so customers can
   see what is sayable. Follow the existing LED Blinky drawer patterns exactly.
4. **Technician playbook.** A composite diagnostic capability that runs the existing
   read-only checks (`led.roll_call` guidance, `led.channels.read`,
   `led.blinky_export.status`, `led.device_doctor`, `led.engine_health`) and returns
   a structured fault summary the chat can narrate, with repair suggestions mapped
   to existing repair capabilities (confirm-gated as today).

## Out of scope (do not touch)

- TTS repair (tracked separately), the backend event-loop/gateway stability
  investigation (separate task), auto-signature lighting for UnknownGames, art-matched
  browsing glow, AI Show attract mode, anything Neo Geo, any Controller Chuck feature.
- The wizards, `led_blinky_translator.py`'s InputMap ownership, LoRa launch paths,
  gateway, `.env`, protected files per CLAUDE.md.

## Invariants (same law as Round 1)

- Commercial LEDBlinky remains the physical-output authority.
- Every write flows preview → operator confirm; voice-origin writes fail closed.
- All AI calls route through Gemini via the Supabase proxy (gateway adapter).
- New capabilities join the existing capability constitution pattern
  (`capability_registry_for_prompt`), each with scope guards mirroring current routes.
- Transactional writes with backup + readback for any file mutation.
- No cascades; nothing auto-propagates.

## Acceptance

- Regression suites stay green and are run, not assumed:
  `test_led_blinky_translator.py`, `test_blinky_game_stop_lifecycle.py`,
  `test_retroarch_adapter.py`, `test_natural_fit.py`, `test_controller_cascade.py`,
  plus new focused tests for each feature (backend pytest + frontend `node --test`).
- `npx vite build` exits 0.
- Known pre-existing red tests (launcher runtime placeholders, game_lifecycle
  runtime state, gateway jest pair) are out of scope — do not "fix" them in passing.
- Report results in the standard completion format and **leave all changes
  uncommitted** — Claude performs the independent review and makes the commit,
  then Greg live-tests on the cabinet.

## Why this shape

This is the workflow that shipped Natural Fit in one night: spec with Greg's product
rules → Codex plan mode → implementation with invariants and tests → independent
Claude review → operator live test. Round 3 will apply the same pattern to Controller
Chuck, so keep every new mechanism (context injection, profile scoping, chips,
composite diagnostics) reusable rather than Blinky-hardcoded where reasonable.
