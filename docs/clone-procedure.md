# Arcade Assistant Clone Procedure

This is the canonical procedure for producing a cabinet data drive from the validated `W:\Arcade Assistant Master Build` tree. The approved clone method is file-level cloning through the Arcade Drive Manager app at `C:\Users\Dad's PC\Desktop\Arcade Drive Manager`.

Do not bless a golden clone until the Arcade Drive Manager verification, target-drive scrub, WO-09 clone preflight, per-cabinet provisioning, and downstairs physical validation all pass.

## 1. Confirm The Source Drive Is Validated

1. Start from the validated `W:\Arcade Assistant Master Build` source tree.
2. Record the source build identity: date, repo branch, commit hash, Doc readiness result, and current physical validation record.
3. Confirm the real cabinet physical validation record is complete: launch flow, controls, LED output, voice, scoring, and Doc readiness proof.
4. Confirm LaunchBox plugin status, emulator configuration readiness, and required files are present before cloning.
5. Confirm there are no unresolved software blockers in Doc/System Health.
6. Confirm every required absolute path and machine-specific assumption is documented, including controller, display, audio, network, account, and drive-letter assumptions.
7. Confirm no secrets, customer private data, local-only credentials, or license keys are knowingly being carried outside the intended vault path.
8. Confirm the service-role-key customer gate is understood: no cabinet leaves Greg's control while a Supabase service-role key is present on the drive. That customer-shipping blocker is tracked by WO-26.

## 2. Clone The Master Build Tree

1. Use only the Arcade Drive Manager for the approved clone operation.
2. The clone unit is the entire `Arcade Assistant Master Build` tree, also known as `AA_DRIVE_ROOT`.
3. That tree includes LaunchBox, Emulators, Gun Build, supporting ecosystems, and the repo at `Arcade Assistant Local\`.
4. The Drive Manager source is locked to `W:\Arcade Assistant Master Build`.
5. The Drive Manager clone engine is `robocopy /MIR /MT:16`, with built-in SMART pre-check and file-count, size, and SHA-256 post-verification.
6. Cabinet PCs run their own Windows install; the cloned drive is the cabinet data drive.
7. `deploy-to-golden.bat` does not exist on purpose: the old file-level mirror script pointed at a stale source and did not represent the Drive Manager pipeline.
8. The Drive Manager itself is an external dependency for clone #1. Its overhaul is outside this repo and must be committed and proven by the human/Antigravity lane before the first production clone is blessed.

## 3. Scrub The Target Repo Folder

1. After Drive Manager cloning and verification pass, run `clean_for_clone.bat` only from the target drive's `Arcade Assistant Local\` repo folder.
2. Never run `clean_for_clone.bat` on the W: development master.
3. The scrub removes repo-local cabinet identity, unsafe backups, and clone-blocking plaintext secrets.
4. Two `.aa` identity locations currently exist: `<target root>\.aa\` and `<target root>\Arcade Assistant Local\.aa\`.
5. WO-27 is pending to scrub both identity locations and the dead drive-level `.git` remnant. Until WO-27 lands, WO-09 must gate both identity locations before any target is accepted.
6. WO-25 expands the scrub so internal process and architecture documentation does not ship on a cabinet.
7. If `clean_for_clone.bat` prints `[BLOCKED]` or exits non-zero, stop. Do not continue with that target drive.

## 4. Run The Clone Preflight Gate

1. Run the WO-09 clone preflight against the target Master Build root, not just the repo folder.
2. Use `scripts/preflight_clone.py --root <target Arcade Assistant Master Build root>`.
3. The WO-09 clone preflight must exit 0 before provisioning or physical install.
4. The preflight must gate missing build assets, unsafe secrets, both `.aa` identity locations, dev leftovers, and clone-critical drive-level assets.
5. Record the preflight output with the clone manifest.

## 5. Provision The Cabinet Data Drive

1. Assign the cloned drive the expected drive letter before starting Arcade Assistant.
2. This drive-letter assignment is the keystone provisioning step: `AA_DRIVE_ROOT` and deterministic emulator/config paths depend on it, and the gateway must fail loud if it is wrong.
3. Confirm the deterministic root resolves to the target `Arcade Assistant Master Build` folder.
4. Run `encrypt_secrets.py` per cabinet. The DPAPI vault copied from W: cannot decrypt on a different Windows install, so per-cabinet encryption is required until WO-26 removes privileged secrets entirely.
5. Generate or assign the cabinet identity after scrub: device ID, serial/name, `.env` identity fields, and cabinet manifest.
6. Confirm the drive-level and repo-level identity files are either regenerated intentionally or absent until the correct writer creates them.
7. Run `Provision-And-Verify.bat` to perform registration and health verification.
8. Confirm Supabase registration, gateway health, backend health, and Fleet heartbeat/status reporting.

## 6. Install The Drive In The Cabinet

1. Install the cloned data drive into the cabinet PC that already has its own Windows installation.
2. Boot the cabinet and confirm Windows assigns the expected drive letter.
3. Confirm Arcade Assistant starts through the production launcher.
4. Confirm LaunchBox and support apps resolve paths from the cloned `Arcade Assistant Master Build` tree.
5. Record any path rewrite or machine-specific change in the clone manifest.

## 7. Portability And Emulator Proof

1. Do not treat emulator configuration as portable merely because it worked on the source machine.
2. Validate representative emulator launch, input, display, audio, and save behavior on the cloned cabinet.
3. Validate at least one representative LaunchBox launch path and one representative support app required for cabinet operation.
4. Confirm Doc's emulator-path coverage on the clone matches the source at clone time.
5. Any source-valid path that fails on the clone means drive-letter assignment, root resolution, or machine-specific configuration must be fixed before blessing the clone.

## 8. Cabinet Acceptance

1. Open Arcade Assistant from the cloned drive.
2. Confirm all nine panels load.
3. Confirm LoRa launches a real game from the installed library.
4. Confirm ScoreKeeper Sam records real score/session evidence after a launched game where score evidence is available.
5. Confirm Chuck sees the real cabinet encoder and can prove input learn plus apply/rollback.
6. Confirm Controller Wizard sees the handheld controller and performs preview/apply/restore only for console-owned targets.
7. Confirm LEDBlinky uses the real LEDBlinky/LED-Wiz path, validates the channel map/export, performs roll-call, and proves voice-triggered lighting on the cabinet.
8. Confirm Gunner sees the Retro Shooter hardware and can save/load calibration.
9. Confirm Dewey and Vicky complete live mic/STT/TTS and media/playback checks.
10. Confirm Doc reports no software blockers and lists only accepted, dated waivers.

## 9. Fix Channel Until Fleet Updates Are Proven

1. Fleet Manager remote update apply/rollback is not the current fix channel.
2. Until that path is built and proven, fixes are delivered by re-cloning the cabinet data drive through the approved Drive Manager pipeline.
3. Do not promise remote code repair for deployed cabinets until the Fleet update lane is complete.

## 10. Shipping Rule

1. In-house clones may proceed for Greg-controlled cabinets only after Drive Manager verification, target scrub, clone preflight, provisioning, and physical validation pass.
2. Customer clones may not ship until WO-26 removes the need for a Supabase service-role key on the cabinet drive.
3. No internal documentation ships on a cabinet drive once WO-25 is implemented.
4. The drive is golden only after the cloned target proof passes, not when the source drive merely builds.
5. The external planning documents in `W:\Arcade Assistant Master Build\golden-drive\` are superseded by this runbook: `CURRENT_STATE.md`, `DUPLICATION_CHECKLIST.md`, `EMULATOR_CONFIG_STATUS.md`, `OPEN_RISKS.md`, `PORTABILITY_RULES.md`, and `README.md`.
