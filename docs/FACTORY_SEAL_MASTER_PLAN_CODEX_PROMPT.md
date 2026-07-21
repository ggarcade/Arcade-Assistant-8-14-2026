# Codex Prompt — Factory Seal Master Plan (Claude-audited version, 2026-07-20)

Paste everything below this line into Codex (plan mode first).

---

Work on `v2-clean` in `W:\Arcade Assistant Local`. This is the duplicatability
master plan: your five-priority list, independently audited by Claude against
the live tree, with five amendments folded in — one of them a shipping-security
gap larger than anything on the original list. Plan mode first; present your
plan (including the two operator-decision checkpoints below) before any edit.

## Ground truth already verified — do not re-derive

- `clean_for_clone.bat` operates only on repo-relative paths; no drive-root or
  vault cleanup exists anywhere in it.
- It deletes `frontend\node_modules` (line 85) while the Electron shell and
  the Dewey overlay both launch from inside that directory
  (`scripts/run-dewey-overlay.bat:21`). A sealed clone has no native shell.
- The donor's ScoreKeeper history is wiped (lines 51-53) behind the single
  generic Y-prompt at line 33. No dedicated destructive-data confirmation.
- The clone safety suite is not failing — it is ABSENT from the tree entirely.
  Rebuilding it is part of this assignment, and its history is your best
  reference for what the seal once guaranteed.
- `scripts/provision_and_verify.ps1` throws without `SUPABASE_SERVICE_KEY`
  (line 57), registers with that privileged key directly, and defaults the
  drive root to `A:\` (line 51). All three conflict with the scoped cabinet
  auth shipped in `d74c44ca`.
- `scripts/preflight_clone.py` exists and is the rehearsal gate.
- `/api/local/profile/active-actor` 404 is STRUCTURAL: the frontend calls it
  (`frontend/src/services/profileClient.js:31`), backend services read the
  underlying `active_actor.json`, and no route serves the path. Dropped-route
  lesion, same species as the prior restorations.
- HotkeyBridge sends plain-text `ping` over the hotkey WebSocket every 15s
  (`frontend/electron/main.cjs:620`) — source of the JSON parse error.

## SECURITY AMENDMENT A — the .env identity leak (first-class requirement)

`clean_for_clone.bat`'s `SanitizeEnv` (lines 127-147) resets DEVICE_NAME,
DEVICE_SERIAL, drive paths, and model labels — but never touches
`AA_DEVICE_ID` or the device-token family. A "successfully" sealed clone
therefore ships to a customer carrying the donor cabinet's UUID and scoped
credentials in `.env`. The rebuilt seal MUST:

1. Reset `AA_DEVICE_ID` to the `generate-a-uuid-on-first-boot` sentinel that
   `provision_and_verify.ps1:62` already honors.
2. Remove/blank `AA_DEVICE_TOKEN` and `AA_SERVICE_TOKEN` (and any other
   credential-bearing keys you enumerate — audit `.env` key by key and record
   the verdict for every key in the manifest).
3. Enumerate the gateway vault's backing store
   (`scripts/run_gateway_with_vault.py`) and clear it. The vault is a THIRD
   identity location beyond `.aa\device_id.txt` and `.env`; the rehearsal's
   "identity locations empty" check must cover all three.
4. Add safety-suite tests that FAIL if any donor identity survives a seal:
   device id, tokens, vault contents, hardware fingerprints, input proofs.

## Phase 1 — Factory Seal Reconstruction

Rebuild `clean_for_clone.bat` (or supersede it with a better-tested script —
your architectural call) to deliver:

1. Drive-root identity and runtime residue cleanup per the clone protocol
   (`docs/clone-procedure.md`), not just repo-level `.aa`.
2. Security Amendment A above, in full.
3. ScoreKeeper's explicit destructive-data confirmation restored: its history
   wipe requires its own named prompt, never the generic one.
4. Service-key and backup-file blocking: the seal aborts loudly if any
   `sb_secret`/service-role material or `*.bak`-style credential backups are
   present on the drive.
5. Internal development-document cleanup (ROLLING_LOG, logs/*.md, planning
   docs) per the protocol's ship list.
6. A coherent shipped-runtime rule for Electron, Python, and dependencies.
   Constraint: a sealed clone must boot backend + gateway + Electron shell +
   prebuilt frontend with ZERO downloads on first boot. Whether that means
   preserving `frontend\node_modules`, packaging Electron separately, or a
   pruned production install is your architect call — state it in the plan.
7. A PRESERVE manifest tested as strictly as the remove list. It must name,
   at minimum: `frontend\dist`, `gateway\node_modules`, the Electron runtime
   per your rule in item 6, `.aa\manifest.json`, the board registry data, and
   the generated Dewey indexes that live outside git
   (`gateway/data/dewey_art_index.json` ~152MB,
   `backend/data/dewey_library_index_v1.json` ~613MB, plus the NES variant).
   The seal preserving Dewey's indexes is a product requirement — a clone
   with a mute Dewey is a failed clone.
8. A rebuilt sandbox safety suite proving exactly what is removed and what is
   preserved, runnable against a copied fixture tree.

**Non-negotiable: never execute the seal against the live `W:` development
drive. Fixture copies or a disposable clone target only. The script deletes
`.git`.** Every test run happens on a fixture; the suite must refuse to run
if it detects it is pointed at a live development checkout (presence of
`.git` plus a sentinel of your choosing is a reasonable guard).

## Phase 2 — Scoped Provisioning (replaces the obsolete path)

Retire `provision_and_verify.ps1`'s service-key flow. A duplicated cabinet
must provision with: its own newly generated device UUID, its own scoped
device token, the actual mounted drive root (never a hardcoded `A:\`), no
customer-accessible service-role key ever present on the drive, and a
deterministic health + registration result.

**Recommended architecture (Claude): factory-bench provisioning.** The
privileged Supabase key lives only on the G&G factory machine, never any
drive. Flow: clone → seal (no identity anywhere) → bench-provision (factory
tool mints the device row + scoped token against Supabase and writes them
into the drive's vault/.env identity slots) → ship. The customer's first boot
verifies registration; it never mints credentials. The alternative — a
first-boot enrollment token redeemed via a cabinet-api Edge action — is more
flexible but adds a network dependency and a new Edge surface; propose it
only if you find bench provisioning unworkable.

### OPERATOR DECISION CHECKPOINT 1 (present in your plan, wait for Greg)
Enrollment path: bench provisioning (recommended) vs first-boot enrollment
token. Implementation of Phase 2 waits on this sign-off.

### OPERATOR DECISION CHECKPOINT 2 (present in your plan, wait for Greg)
Licensing seats: LEDBlinky full license and LaunchBox license — ship licensed
on every clone, or strip-and-reactivate per customer? The seal implements
whichever Greg picks, deliberately; today it does neither on purpose.

## Phase 3 — First real blank-drive rehearsal (after 1+2 are reviewed)

Your nine steps stand, with additions marked:

1. Clone to a verified blank target through the Drive Manager.
2. Run the factory seal on the target only.
3. `scripts/preflight_clone.py` exit 0 required.
4. Confirm ALL THREE identity locations are empty before first boot
   (`.aa` identity files, `.env` identity keys, gateway vault store).
5. Start through `start-aa.bat` (gateway must ride the vault wrapper).
6. Confirm a unique UUID is generated/provisioned per the Checkpoint 1 path.
7. Confirm backend, gateway, Electron, and the prebuilt frontend load with
   zero downloads — and that Dewey answers with its indexes intact.
8. Confirm donor profiles, logs, handoffs, mappings, scores, hardware
   fingerprints, and input proofs did not travel.
9. Full shutdown, second boot, retest 6-8.

## Phase 4 — Clone-cabinet hardware acceptance (Greg's hands-on day)

Unchanged from your list: LEDBlinky per-game lighting; Chuck detect/prove/
apply/rollback; Wizard handheld detect + preview/apply/restore; mic → STT →
AI → TTS for all personas; LoRa launch + clean exit; SAM capture; Gunner
detect + calibrate; Dewey handoff; Doc reports no unwaived blocker.

## Phase 5 — Observability and release record (riders, land with 1+2 where cheap)

- Fresh backend startup log actually written where the launcher advertises.
- Restore the missing `/api/local/profile/active-actor` route (structural,
  see ground truth; check history for the dropped router, same restoration
  pattern as prior lesions).
- HotkeyBridge: send JSON ping or teach the receiver plain `ping` — one side,
  deliberately, with a test.
- StartupGate five-second warning on clean cold boot: eliminate or classify.
- New preflight/release-candidate report from the current head (the July 16
  report predates six landed work packages).
- Documentation consolidation: kill the remaining `A:` and
  `W:\Arcade Assistant Master Build` references; live topology is
  `W:\Arcade Assistant Local` under drive root `W:\`. Include the
  `SanitizeEnv` model-version drift (it force-writes `gemini-3.5-flash`;
  production docs say `gemini-2.0-flash`) — one canonical model id, stated
  once.

## Sequencing, commits, reporting

- This assignment = Phase 1 + Phase 2 (+ Phase 5 riders where they touch the
  same files). One conventional commit per phase, no push, ever.
- STOP at the two decision checkpoints; Greg signs off in your plan review.
- Phase 3 runs only after Claude's behind-review of Phases 1-2 passes.
- Do not touch: LED Blinky anything, Chuck/Wizard panel code beyond Phase 5
  riders, protected files per CLAUDE.md, `package.json` dependencies without
  approval.
- Completion report per phase: files changed with line counts, every suite
  run with pass counts, fixture-run evidence for the seal (removed list +
  preserved list, verbatim), deviations, concerns. Claude audits behind you.
