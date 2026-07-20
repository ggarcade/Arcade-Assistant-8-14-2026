# Codex Prompt — Console Wizard Error + Chuck Topology Twin Alignment

Paste everything below this line into Codex (plan mode first).

---

Work on `v2-clean` in `W:\Arcade Assistant Local`. Two tasks, in order. Evidence
before edits on both. Commit your own work when done (no push, ever); Claude
reviews behind you after your completion report.

Already landed today — do NOT redo or touch:

- `758a403d` (yours) — live board awareness + provider restoration.
- `0b43f4b7` (Claude) — encoder_detector now splits same-VID/PID XInput devices
  per physical USB container; live basement fixture locked in
  `backend/tests/test_encoder_detector.py`.
- `21be3adf` (Claude) — sonnet-5 temperature strip generalized to a prefix
  constant in `drive_a_ai_client.py`.
- `d74c44ca` / `a18e8ff7` / `2e6d214b` (Claude) — gateway scoped-auth
  restoration, LED Blinky Round 2, dist rebuild.

## Task A — Align the Chuck topology twin with container-anchored grouping

`backend/services/chuck/input_detector.py` has `detect_pacto_topology()`
(~line 1935), consumed by `backend/routers/chuck_hardware.py`. It still uses
the older grouping style, so it can disagree with the canonical
`encoder_detector.py` lane that `0b43f4b7` just fixed. Two topology answers on
one cabinet is an appliance defect.

Spec:

1. Same-VID/PID XInput nodes must be split per physical composite device using
   the USB interface container anchor (`...&IG_xx\<container>&0&<port>`),
   exactly as `encoder_detector._partition_by_physical_device` now does.
   Reuse that logic — import it or lift it into a small shared helper module —
   rather than writing a second copy. Your call as architect which; do not
   fork the algorithm.
2. Single-anchor cabinets (the shipped appliance case) must produce
   byte-identical output to today.
3. PactoTech identity only via descriptor text or registry authority — never
   inferred from VID/PID alone. `045E:028E` is every XInput device on earth.
4. Mirror the three regression cases from `test_encoder_detector.py`:
   extra pad beside the board, two standalone pads, and the live basement
   fixture. The live cabinet's real node set (captured 2026-07-20 via
   `GET /api/hardware/arcade/boards`):

   ```
   USB\VID_045E&PID_028E\05D2FF333555373143187036
   HID\VID_045E&PID_028E&IG_01\A&3A0061BE&0&0000
   HID\VID_045E&PID_028E&IG_00\A&FDF4A31&0&0000
   USB\VID_045E&PID_028E&IG_00\9&26C9AADC&0&00
   USB\VID_045E&PID_028E&IG_01\9&26C9AADC&0&01
   ```

   Expected: one board, PactoTech 2000T, players 2, interfaces IG_00+IG_01,
   cabinet_authoritative.

Acceptance: every existing chuck_hardware / input_detector / encoder suite
green, plus your new twin tests. Run them, do not assume.

## Task B — Console Wizard error message

Greg sees an error on the Controller (Console) Wizard panel. Diagnose with
evidence, then fix only what the evidence convicts.

Order of operations:

1. **Restart the full stack on current HEAD first** (`start-aa.bat` path — the
   gateway must boot through `scripts/run-gateway.bat`, which now vault-wraps
   credentials). The running gateway predates `d74c44ca`: until restart, every
   voice/STT lane and gateway AI call 501s with NOT_CONFIGURED. Any Wizard
   error observed before the restart is untrustworthy evidence.
2. Reproduce the error on the restarted stack. Capture the exact on-screen
   message plus the failing request (browser network tab, gateway log, backend
   log). If it does not reproduce, report that the stale-gateway 501 was the
   cause — zero code changes, evidence attached, task closed honestly.
3. If it reproduces, root-cause and fix within Wiz's lane only.

Fact map already verified today — do not re-derive:

- Wiz chat endpoint: `/api/local/wiz/chat` (`ConsoleWizardPanel.jsx:57`) — the
  healthy backend persona lane family (Blinky/Dewey verified live on it).
- `/api/local/console/controllers` (fetched by `ConsoleWizard.jsx:151,435`)
  EXISTS: `backend/routers/console.py:158`, mounted at `/api/local/console`
  (`backend/app.py:722`). Not a dropped route.
- Wiz TTS voice id changed in `758a403d`-adjacent work: `tts.py` now maps
  wiz → `JBFqnCBsd6RMkjVDRZzb` (env-overridable).
- Voice input rides `/ws/audio` → gateway `sttAdapter.js`, fixed by `d74c44ca`,
  active only after gateway restart.

## Out of scope (both tasks)

- The full WizSidebar → LED-Blinky-drawer-pattern alignment round (that is a
  planned future round; fix the error only).
- LED Blinky anything, Chuck drawer/AI layer, LoRa launch paths.
- Protected files per CLAUDE.md, `.env`, `package.json` dependencies.

## Invariants

- All AI calls stay on the scoped Supabase proxy lanes (no service-role keys,
  no direct provider keys in cabinet code).
- Every write flows preview → confirm where operator-facing; no cascades.
- Transactional writes with backup + readback for any config file mutation.

## Completion report

Files changed with line counts; every test suite run with pass counts; the
captured Wizard error text and failing request (or proof it vanished after
restart); live evidence for both tasks; deviations; concerns. Commit with a
conventional message (`fix(wiz): ...` / `fix(chuck): ...`), one commit per
task, no push. Claude verifies behind you.
