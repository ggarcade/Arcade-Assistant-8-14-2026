# Controller Chuck Round 3 — Prime Time Plan (PROPOSAL for Codex)

**Status:** Plan for Lead Architect implementation. Paste whole into Codex plan mode.
**Source:** Greg's product direction 2026-07-20 + codebase/drive evidence gathered by
the Claude execution agent. Sequencing: implement AFTER LED Blinky Round 2 lands and
passes independent review — Round 3 reuses Round 2's mechanisms.
**Prior art that remains law:** `docs/CONTROLLER_CHUCK_V1_PANEL_AND_PERSONA_PLAN.md`
(the intended GUI/persona design), `docs/audits/panels/controller-chuck-v2-audit.md`
(ranked findings F-01..F-22), `docs/NATURAL_FIT_MODE_SPEC.md` (sync doctrine, marry
pass), commit `cef13e1c` (Natural Fit implementation, reviewed PASS).

---

## 1. Mission

Make Controller Chuck prime-time: operating exactly the way the V1 GUI design intends
(preview → diff → confirm lanes, deterministic persona, Input Learn, cabinet status),
with a corrected arcade domain charter and the Round-2-style AI layer.

## 2. Domain charter — Greg's correction (2026-07-20)

**Chuck owns panel input for arcade games wherever they launch.** The lane is defined
by what the game is (arcade, played on the cabinet panel), not by which binary hosts it.

Live-drive evidence (`W:\LaunchBox\Data\Emulators.xml` platform defaults):

| Arcade platform | Games | Default emulator on this drive |
| --- | ---: | --- |
| Arcade MAME | 2607 | MAME (`Emulators\MAME\mame.exe`) |
| MAME High Scores | — | MAME |
| Sega Model 2 | 23 | Model 2 (`emulator_multicpu.exe`) |
| Sega Model 3 | 17 | Supermodel |
| **Sega Naomi** | 84 | **plain RetroArch** (`W:\Emulators\RetroArch\retroarch.exe`) |
| **Sammy Atomiswave** | 18 | **plain RetroArch** |
| **SNK Neo Geo MVS** | — | **plain RetroArch** |

Greg, verbatim intent: sometimes RetroArch is the better way to launch a particular
arcade system on this build — those systems still belong to Chuck.

Therefore Chuck's lanes become: **MAME, MAME Gamepad, Model 2, Supermodel,
RetroArch-Arcade (new)**. Boundaries unchanged elsewhere: Wiz keeps consoles
(including the separate `RetroArch-Controller` canonical stack), Gunner keeps the
entire Gun Build tree, Blinky keeps lighting.

**Supersedes stale doctrine:** the CHUCK-2/D7 note in `console_wizard_domains.py`
("non-gun Naomi/Atomiswave input stays in Wiz's RetroArch canonical configs") is
contradicted by the live build — these platforms launch via the PLAIN RetroArch
install, not the RetroArch-Controller stack. Update the domain rows and their audit
notes as part of this round.

> **CONFIRM WITH GREG before implementation:** the exact RetroArch-Arcade platform
> list. Drafted: Sega Naomi, Sammy Atomiswave, SNK Neo Geo MVS. Candidates he may
> want added or excluded: SNK Neo Geo AES / Neo Geo CD (same hardware family, also
> plain-RetroArch on this drive), Touhou Project. One-glance table review.

## 3. Foundation already delivered (do not rebuild)

From the Natural Fit round (`cef13e1c`): marry-pass reconciliation preview/apply into
`controls.json`; explicit Configure All (no silent cascade; LED leg retired); MAME XML
forced to `Emulators/MAME/cfg/default.cfg` (stale-baseline `mame.ini` poisoning dead);
voice-origin writes fail closed on Chuck and Blinky routes; four-lane discovery
restriction; `cabinet_bindings.json` evidence record with cabinet identity + hashes.
Per-game arcade remaps are Natural Fit's mechanism — Chuck surfaces its status
read-only and links to the Blinky panel's Natural Fit tab; do not duplicate it.

## 4. Round 3 work items

### A. RetroArch-Arcade lane (the new capability — audit F-03's P0 answer)

> **IMPLEMENTATION STATUS (2026-07-20, commit `e72b6458`):** v1 of this work item was
> implemented by the Claude execution agent with Greg's explicit authorization while
> Round 2 was in flight (backend only; zero Round 2 files touched). Delivered:
> `backend/services/retroarch_arcade_lane.py` (deterministic P1/P2 pad pinning derived
> from controls.json capture topology — the encoder presents as XInput pads, so
> RetroArch autoconfigures the RetroPad and player ORDER is the thing to pin; loud
> validation names the Cabinet Marry Pass as the cure for capture defects), adapter
> injection into chuck-owned launch overrides only, four guarded routes
> (`/api/local/controller/retroarch-arcade/*`), 10 tests + full regression sweep
> (87 green), live-smoked on the cabinet. Codex: steps 1–3 below are satisfied for
> pad pinning; remaining for this item = per-core arcade button arrangements once
> marry-proven capture data exists, and the closed-loop Naomi physical test (step 4).

1. **Investigate before writing:** trace how Naomi/Atomiswave/NeoGeo-MVS launches
   actually flow (`backend/services/adapters/` arcade adapter, LoRa direct lane) and
   which RetroArch config surface the PLAIN install honors for panel input at launch
   (per-platform `--appendconfig` override like the bezel-era canonical machinery in
   `retroarch_adapter.py`, vs core remap files). Pick the surface the launch path
   provably consumes.
2. Generate panel input bindings for that surface from the SAME truth chain as every
   other lane: `controls.json` + marry-pass evidence (`cabinet_bindings.json` gates
   apply exactly as it gates Natural Fit).
3. Full lane semantics per V1 design: read current → structured preview/diff →
   fingerprint + 5-minute TTL → explicit confirm → transactional apply with backup +
   readback → restore. Never touch `RetroArch-Controller` (Wiz) or Gun Build paths —
   add tests that prove refusal.
4. Closed-loop acceptance: a Naomi title launched from LoRa steers from the panel.

### B. GUI to intended-design parity

1. Lane cards: preview → rendered diff → confirm for all five lanes; raw key/value
   patch editing hidden outside master-prep (V1 section 4).
2. Cabinet Control Status card: per-lane last-applied/verified badges with timestamps
   (baseline already records outcomes), marry-pass status + entry point, Natural Fit
   status read-only.
3. Re-verify audit P0/P1 findings against current HEAD and close what is still open —
   at minimum: F-01 (unknown boards fall through), F-02 (`known_encoders.json` dead),
   F-05 (three-way board identity mismatch), F-07 (MAME apply/validate divergence),
   F-12 (Sacred Button Law partial enforcement). Some F-numbers may already be fixed
   by `cef13e1c` — verify, do not assume, and say which in the report.

### C. Chat drawer standardization + AI layer (reuse Round 2 mechanisms)

1. Replace `ChuckSidebar` usage with the LED Blinky inline slide-out drawer pattern
   (CLAUDE.md active standardization: click-toggle mic, diagnosis toggle in the drawer
   header, opaque cyan-accent styling; reference implementation
   `LEDBlinkyPanelNew.jsx` lines ~451-502 + `useBlinkyChat.js`).
2. Context injection: connected board, saved-vs-live mapping state, marry/cascade/
   Natural Fit status, active game — same pattern as Round 2's Blinky context block.
3. Suggestion chips ("Why doesn't my joystick work in Galaga?", "Show my P2 mapping",
   "Configure all emulators").
4. Technician composite diagnostic over existing read routes (board sanity, input
   diagnostics, cascade status, lane status) returning a structured fault summary.
5. NL mapping edits stay confirm-gated through the existing preview/apply envelope
   (`chuck_capability_action` per V1 section 3 — verify the ExecutionCard contract
   matches what `EngineeringBaySidebar` executes; fix if still mismatched).

## 5. Invariants (same law as every round)

- `controls.json` is the single input truth; marry evidence gates hardware-affecting
  applies; wizard-generated files stay untouched.
- Every write: preview → confirm → transactional (backup, byte-exact readback,
  rollback); voice-origin writes fail closed; no silent cascades; no LaunchBox-shell
  launches; all AI through Gemini via the Supabase proxy.
- Do not modify: Gun Build tree, RetroArch-Controller canonical configs, LoRa launch
  policy, gateway, protected files per CLAUDE.md, `package.json` dependencies.
- Fighting-game and Natural Fit rules from `NATURAL_FIT_MODE_SPEC.md` remain law.

## 6. Acceptance

- Regression suites run and green: all Chuck/controller suites,
  `test_natural_fit.py`, `test_controller_cascade.py`, both voice-rejection suites,
  `test_retroarch_adapter.py` (Wiz's canonical stack must be provably untouched),
  `test_led_blinky_translator.py`, `test_blinky_game_stop_lifecycle.py`; new focused
  tests per work item; frontend `node --test` suites; `npx vite build` exit 0.
- Known pre-existing red tests (launcher runtime placeholders, game_lifecycle runtime
  state, gateway jest pair) remain out of scope.
- Physical acceptance (operator): MAME joystick steers post-reconcile; a Naomi title
  steers from the panel; Model 2 / Supermodel lanes preview and apply clean.
- Standard completion report; **leave all changes uncommitted** — Claude reviews
  independently and commits; Greg live-tests on the cabinet.

## 7. Open questions for Greg (answer before or during plan mode)

1. Final RetroArch-Arcade platform list (section 2 table).
2. Customer-mode exposure: are any lane apply controls customer-visible on cloned
   drives, or is Configure All master-prep only?
3. Should Neo Geo panel remaps stay deferred until Natural Fit Phase B (the spec's
   four-across decision), with Round 3 limited to correct default bindings?
