# Natural Fit Mode — Ergonomic Button Remap + Lighting (PROPOSAL)

**Status:** Proposal for Lead Architect review — no code written.
**Source:** Greg's product direction, 2026-07-20 session (voice). Drafted by the Claude execution agent.
**Name:** "Natural Fit" mode (Greg's coinage).

---

## The idea in one sentence

For games that use fewer buttons than the panel has, remap the game's inputs to the
physically most comfortable buttons **and light those same buttons** — as an opt-in
mode with genre-aware exemptions.

## Product rules (Greg's law — not negotiable in implementation)

1. **It is a MODE.** Opt-in, per-cabinet toggle with per-game overrides and one-click
   revert. Default behavior of the cabinet does not change until the operator turns it on.
2. **Fighting games are untouchable.** Street Fighter / Mortal Kombat–class 6-button
   layouts are canon and stay exactly where they are. Genre = fighting → locked, always,
   even inside the mode. (Genre detection already exists: `normalize_genre()` /
   `GENRE_ANIMATION_CODES` in `backend/services/led_blinky_translator.py` maps
   fighting/beat-em-up variants.)
3. **Historical rationale (the WHY, for the pitch and the code comments):** the
   LEDBlinky-era default mappings assume the classic ~6-button panel. This cabinet is
   8 buttons per player — top row `1 2 3 7`, bottom row `4 5 6 8` (numbering per the
   LED Blinky panel visualizer / wired channel map). The bottom row and the extra
   buttons are ergonomic surplus the defaults know nothing about.
4. **Sparse games go low.** 1–2 button games (Galaga, Donkey Kong…): the action
   button(s) belong on the lower row where the hand naturally rests — not top-row
   button 1.
5. **Neo Geo 4-button games go four-across on the lower row.** Instead of the awkward
   6-button-era spread the defaults produce, A/B/C/D should sit in one straight line
   across the bottom.
   > **CONFIRMED BY GREG (owner decision, 2026-08-08):** the target is the full lower
   > row **4 · 5 · 6 · 8** (left→right) — A/B/C/D → physical buttons 4/5/6/8 with the
   > Red/Yellow/Green/Blue legend, exactly as implemented by the `neo_geo_mvs_4568`
   > preset. The "3-4-5 and 7" phrase in the original transcript was a voice-to-text
   > artifact and is obsolete.

## The load-bearing invariant

**Input remap and lighting must move together, from one shared truth.** Lighting the
comfortable button without remapping input to it illuminates a dead button; remapping
without relighting guides the player to the wrong button. Neither subsystem may
freelance. Concretely: one per-ROM plan document that BOTH Controller Chuck and LED
Blinky derive from.

## Technical sketch (for Architect judgment, not prescription)

- **Plan store:** `configs/natural_fit/plans.json` — per-ROM:
  `{ rom, emulator, moves: { "P1_BUTTON1": "physical:p1.button5", ... }, locked: bool, source: "ai|operator", approved_at }`.
  Written transactionally with backups like every other config on this drive.
- **Genre policy:** fighting (and any operator-added genres) → never planned, surfaced
  as "locked: canon layout" in UI.
- **Button-count source:** `W:\LEDBlinky\LEDBlinkyMinimizedMame.xml` (vendor per-ROM
  controls DB, already on disk) + LaunchBox platform/genre metadata. Sparse-game and
  Neo-Geo cohorts are enumerable offline.
- **Panel geometry source:** the wizard channel map (`configs/ledblinky/led_channels.json`)
  — already the cabinet's source of truth for what physically exists.
- **Writers:**
  - Controller Chuck → per-ROM MAME `cfg` (machinery proven in
    `backend/services/mame_config_generator.py`). Phase A is MAME-only; RetroArch
    console cores are a later phase with the same plan file.
  - LED Blinky → per-game profile via existing `led.game_profile.apply` +
    `led.design.remember_game` capabilities, lighting exactly the plan's physical targets.
- **AI's role (Gemini via the Supabase proxy, per architecture):** bulk-propose plans
  for the sparse/Neo-Geo cohorts; operator approves per-game or in bulk. Natural-language
  one-offs through the Blinky chat drawer ("put Galaga's fire on the lower row").
- **Rollout phases:** A = MAME 1–2 button games. B = Neo Geo 4-button (target row
  confirmed: 4 · 5 · 6 · 8, shipped as the `neo_geo_mvs_4568` preset). C = other
  non-fighting multi-button cases as appetite allows. Fighting: never.

## Sync model — Greg's amendment (2026-07-20, supersedes blind-cascade thinking)

1. **Recommended mapping order: LED Blinky first, then Controller Chuck.** The LED
   wizard captures the *physical* panel truth (which buttons exist, where, on which
   channels). Chuck's wizard then captures *input* truth and reconciles against the
   physical map.
2. **Reconciliation, not blind cascade.** Greg, verbatim intent: "I don't think there
   should be a cascade thing necessarily, because sometimes things are wired
   differently and we need to compensate for that." Propagation must be explicit,
   per-emulator, verifiable, and overridable per cabinet — never a silent fan-out.
3. The May 2026 cascade history (below) is empirical proof for this doctrine: the
   auto-cascade ran repeatedly, silently degraded every time, and nobody knew.
4. **The "marry" pass (Greg's mechanism, 2026-07-20) — the reconciliation made
   tangible.** After the LED Blinky map is defined, a second wizard pass binds input
   truth to physical truth by touch: the system lights one button at a time, the
   operator physically presses the lit button, and the encoder input captured at that
   moment is married to that LED channel / logical control. Output: a per-cabinet
   physical↔input↔LED binding record that tolerates ANY wiring variant, because the
   operator's finger — not inference — is the authority. This record is what Chuck's
   emulator writes derive from, and it doubles as Natural Fit's ground truth for
   "which physical button is where." (The LED calibration wizard already proves the
   light-one-port-at-a-time half; the marry pass adds input capture to the same loop.)

## Physical confirmation (2026-07-20, ~01:00)

Greg launched a real game on the cabinet after the InputMap label fix:

- **Per-game lighting was correct on the physical panel — the LED selection-to-light
  chain is CONFIRMED end to end** (LoRa → identity → LEDBlinky → hardware).
- **In the same launch, several buttons registered in-game but the joystick did not.**
  This is the predicted symptom of the severed Chuck pipeline: those buttons happen to
  sit on encoder defaults MAME already understands; the wizard-captured joystick
  mapping never reached MAME because Chuck's apply never triggers propagation. Treat
  this as field evidence elevating the foundation repair's priority — the cabinet
  currently plays only by coincidence of defaults.

## Foundation prerequisite — the Chuck wizard → emulator transfer is severed (evidence, 2026-07-20)

Greg's symptom: the Chuck setup wizard captures mappings perfectly, but nothing reaches
MAME/Flycast. Root causes found in `W:\state\controller\baseline.json` and the routers:

- **The cascade engine exists and is substantial** (`backend/services/controller_cascade.py`,
  `controller_baseline.py`, 21 emulator legs, job queue, status surfaces in
  `chuck_hardware.py`) — the NORTHSTAR cascade doc was implemented.
- **Chuck's apply path never enqueues a cascade job.** Only
  `routers/console.py` calls `enqueue_cascade_job` (preference-gated, currently
  `auto`). Newest job in history: **2026-05-27** — none since, despite wizard sessions.
- **When it did run (May 2026): every job degraded** — `led` leg failed on a stale
  manifest path (`W:\Arcade Assistant Master Build\LED\Blinky.exe` — pre-migration
  fossil; real vendor path is `W:\LEDBlinky\LEDBlinky.exe`), `mame` leg failed on a
  policy-manifest mismatch (`MAME config path not permitted: emulators/MAME/mame.ini`),
  and ~19 legs skipped with "No mapping provided".
- **Flycast is out of Chuck's lane BY DESIGN**: `chuck_config_writer.py` ("Demul/Flycast
  routes no longer belong to Chuck") and `console_wizard_domains.py` (CHUCK-2/D7:
  non-gun Naomi/Atomiswave input stays in Wiz's RetroArch canonical configs; light-gun
  Flycast belongs to Gunner). Repair = make that lane work and surface it, not add a
  Flycast writer to Chuck.

Repair order proposed for the Architect: (1) fix the two rotted path guards
(manifest LED exe path, MAME config sanction), (2) wire Chuck's apply to an
**explicit** sync action with per-leg verified status (per the amendment above — do
not just flip more auto-triggers on), (3) make the RetroArch-canonical lane's coverage
of Naomi/Flycast input visible in the UI so the operator can see where each system's
input truth lives. Natural Fit Phase A depends on this pipeline being trustworthy.

## Open questions for the Architect

1. Plan-file shape and where mode state lives (backend setting vs. `.aa` runtime config).
2. Interaction with already-saved per-game arrangements (e.g., the saved Flycast layout)
   — proposal: explicit operator arrangements always outrank Natural Fit plans.
3. Whether Chuck's console-side (RetroArch override cfgs) joins in Phase A or waits.
4. Per-profile ergonomics later (e.g., a left-handed player profile) — out of scope now,
   but the plan-file shape shouldn't preclude it.

## Related agreed direction (same session, separate builds)

Greg approved the AI/lighting feature slate: natural-language per-game/per-profile
lighting edits via the chat drawer (needs game+profile context injection and
profile-scoped game-profile storage), Blinky-as-technician diagnostics, auto-signature
lighting for `UnknownGames.dat` titles, art-matched browsing glow, chat suggestion
chips, and an idle "AI Show" attract tour (TTS repair is a prerequisite for narration
— tracked separately). Stability prerequisite for all hardware-heavy work: the
backend event-loop wedge / native LED-driver crash investigation (two incidents
2026-07-19/20, evidence in session memory).
