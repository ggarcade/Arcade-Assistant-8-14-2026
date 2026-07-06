# Cemu Environmental Proof Pack

## 1. Purpose / Stop Condition

This proof pack records the evidence boundary for the Wizard-owned Cemu lane.

Cemu Apply/Restore is now implemented only for dedicated `controllerProfiles/*.xml`
targets through the guarded Wizard controller-profile services. `settings.xml`
remains read-mostly/backup-only unless a separately approved task scopes it as a
write target.

Stop and do not broaden Cemu writes if any required proof is incomplete,
ambiguous, or marked as blocking.

## 2. Current Cemu Lane Status

| Slice / capability | Status | Notes |
|---|---:|---|
| Slice A discovery | Complete | Finds eligible Cemu `controllerProfiles/controller0.xml` through `controller3.xml` and `settings.xml` candidates. |
| Slice B parser/normalizer | Complete | Parses XML text into read-only summaries. |
| Slice C preview | Complete | Reads the chosen candidate and returns a read-only preview payload. |
| Slice D backup | Complete | Creates backup and metadata only under `.aa/backups/cemu/`. |
| Apply | Complete | Applies one backed-up `controllerProfiles/*.xml` target through the dedicated Wizard route and service only. |
| Restore | Complete | Restores one backed-up `controllerProfiles/*.xml` target through the dedicated Wizard route and service only. |
| Routes / frontend exposure | Complete | Console Wizard exposes preview, backup, apply-plan, apply, restore, and backup-list for the Cemu controller-profile lane. |
| Live-write domain expansion | Complete | Cemu is in `LIVE_WRITE_DOMAIN_IDS` for this guarded Wizard controller-profile lane. |

Load-bearing assumptions to verify:

- Cemu should stay scoped and operator-gated like Dolphin.
- Primary write target is `controllerProfiles/*.xml`.
- `settings.xml` should remain read-mostly and backup-only unless proof justifies a separately scoped mutation lane.
- Apply must preserve hardware identifiers, UUID values, unknown XML, declaration, encoding, ordering, and whitespace as much as possible.

## 3. Manual Proof Matrix

### A. Baseline Inventory

Purpose: prove the real portable Cemu file layout and the specific target profile before any write helper is designed.

Steps:

1. Open the real LaunchBox/Cemu install location.
2. Find the Cemu install folder.
3. Find `controllerProfiles`.
4. Find `settings.xml`.
5. Open Cemu input settings and identify the active controller profile.
6. If no profile exists, use Cemu itself to create a native baseline profile.

| Field | Greg records |
|---|---|
| Exact Cemu install path |  |
| Exact `controllerProfiles` path |  |
| Exact `settings.xml` path |  |
| Chosen profile XML path |  |
| Profile name shown by Cemu |  |
| Controller hardware shown by Cemu |  |
| Input API shown by Cemu |  |
| Did Cemu have to be opened to create the baseline profile? | Yes / No |
| Baseline profile SHA-256 |  |
| Baseline `settings.xml` SHA-256 |  |
| Notes |  |

Pass criteria:

- A native Cemu-created profile XML exists.
- The chosen profile is under the configured arcade drive root.
- The chosen profile can be associated with the controller hardware shown by Cemu.

Blocks Apply if:

- No native Cemu-generated baseline profile exists.
- The only usable profile path is outside the arcade drive root.
- The controller hardware identity cannot be found or preserved.

### B. File Locking

Purpose: determine whether Cemu must be closed before any future Apply.

Steps:

1. Confirm Cemu is closed.
2. Probe exclusive-open access for the chosen profile XML and `settings.xml`.
3. Open Cemu but do not open input settings.
4. Probe both files again.
5. Open Cemu input settings.
6. Probe both files again.

| Cemu state | Chosen profile exclusive-open result | `settings.xml` exclusive-open result | Files appear locked? | Notes |
|---|---|---|---|---|
| Cemu closed |  |  | Yes / No |  |
| Cemu open, input UI closed |  |  | Yes / No |  |
| Cemu open, input UI open |  |  | Yes / No |  |

Pass criteria:

- The file lock behavior is known for each Cemu state.

Blocks Apply if:

- Lock behavior is inconsistent or cannot be detected reliably.

Changes Apply design if:

- If Cemu locks either file while open, future Apply must reject while `Cemu.exe` is running.
- If only input settings locks files, future Apply may need to reject when Cemu is open, not just when a game is running.

### C. Flush-on-Exit Overwrite

Purpose: determine whether Cemu overwrites external edits when it exits.

Steps:

1. Make a copy or duplicate test profile.
2. With Cemu open, modify a harmless marker or a known test binding in the duplicate profile.
3. Record the edited file hash before closing Cemu.
4. Close Cemu normally.
5. Record the hash and content after exit.
6. Repeat with `settings.xml` only if needed for read-mostly proof. Do not make risky functional edits to production settings.

| Target | Before-close hash | After-exit hash | Did Cemu overwrite external edit? | Evidence / notes |
|---|---|---|---|---|
| Duplicate/test profile XML |  |  | Yes / No |  |
| `settings.xml` if tested |  |  | Yes / No |  |

Pass criteria:

- It is known whether Cemu flushes profile or settings state on exit.

Blocks Apply if:

- Cemu overwrites external profile edits on exit and there is no safe operator workflow.

Changes Apply design if:

- If Cemu overwrites profile edits on exit, future Apply must require Cemu closed before backup/apply.

### D. Hot Reload

Purpose: determine when Cemu notices external profile changes.

Steps:

1. Use a duplicate/test profile.
2. Change one safe binding externally.
3. Check Cemu input UI before restart.
4. Check controller behavior in a launched game before restart.
5. Restart or reopen Cemu input settings as needed.
6. Check Cemu input UI and game behavior again.

| Test point | Result | Notes |
|---|---|---|
| Cemu UI sees edit before restart | Yes / No |  |
| Game behavior changes before restart | Yes / No |  |
| Cemu UI sees edit after input UI reopen | Yes / No |  |
| Game behavior changes after Cemu restart | Yes / No |  |
| Final reload classification | Live reload / UI reopen required / full restart required / no effect |  |

Pass criteria:

- Reload behavior is known and repeatable.

Blocks Apply if:

- External profile edits do not affect behavior.

Changes Apply design if:

- If restart is required, future Apply response must tell the operator Cemu must be restarted.

### E. Encoding / Declaration / BOM / Newline Tolerance

Purpose: determine what byte-level traits must be preserved by future narrow DOM patching.

Record the original file traits before any edit:

| Trait | Chosen profile XML | `settings.xml` |
|---|---|---|
| XML declaration exact text |  |  |
| Declared encoding |  |  |
| Actual readable encoding |  |  |
| BOM present? | Yes / No | Yes / No |
| Newline style | CRLF / LF / Mixed | CRLF / LF / Mixed |
| Indentation style |  |  |
| Root tag |  |  |
| UUID / hardware ID fields present? | Yes / No | Yes / No |

Tolerance tests:

| Test | Target | Result | Blocks Apply? | Notes |
|---|---|---|---|---|
| Preserve all traits, change one safe binding | Duplicate profile | Accepted / Rejected / Rewritten | Yes / No |  |
| Change LF/CRLF only | Duplicate profile | Accepted / Rejected / Rewritten | Yes / No |  |
| Change XML declaration style only | Duplicate profile | Accepted / Rejected / Rewritten | Yes / No |  |
| Change BOM/no-BOM only | Duplicate profile | Accepted / Rejected / Rewritten | Yes / No |  |

Pass criteria:

- Required encoding, declaration, BOM, and newline preservation rules are known.

Blocks Apply if:

- Cemu requires traits that the future patcher cannot preserve.

Changes Apply design if:

- If CRLF matters, preserve CRLF.
- If the XML declaration matters, preserve it exactly.
- If BOM matters, preserve BOM or no-BOM exactly.

### F. LaunchBox Handoff / Override

Purpose: determine whether LaunchBox changes Cemu controller files, selects a different profile, starts a different Cemu root, or invokes scripts/plugins during launch.

Expected launch contract to verify:

- Standard LaunchBox Cemu command is expected to be `Cemu.exe -g "%romfile%" -f`.
- The working directory should be the Cemu root.
- LaunchBox normally passes no controller, profile, or config arguments.
- LaunchBox normally should not modify Cemu `controllerProfiles/*.xml`, `settings.xml`, or `gameProfiles/*.ini`.

#### F1. LaunchBox Expected Launch Contract

Inspect the LaunchBox emulator entry and the tested game before launching.

| Field | Greg records |
|---|---|
| LaunchBox root |  |
| Cemu emulator entry name |  |
| Cemu executable path |  |
| Cemu working directory |  |
| Command-line params |  |
| Associated platform |  |
| Does command include controller/config/profile args? | Yes / No |
| If yes, exact args |  |
| Cemu path is relative or absolute? | Relative / Absolute |
| Resolved absolute Cemu root |  |
| Tested game title |  |
| Tested game platform |  |
| Tested game Title ID if known |  |
| Notes |  |

Pass criteria:

- LaunchBox points to the same Cemu root the Wizard plans to inspect.
- Command-line params do not include controller, profile, or config overrides.
- Working directory resolves to the Cemu root.

Blocks Apply if:

- LaunchBox starts a different Cemu root than the Wizard targets.
- LaunchBox uses controller/profile/config command-line args.
- A wrapper script hides the real Cemu path.

#### F2. LaunchBox Conflict-Vector Checklist

Inspect each conflict vector before claiming LaunchBox handoff is clean.

| Conflict vector | Present? | Exact location / value | Safe? | Notes |
|---|---|---|---|---|
| AHK script configured on Cemu emulator entry | Yes / No |  | Yes / No |  |
| Running AHK script configured | Yes / No |  | Yes / No |  |
| Additional Applications before launch | Yes / No |  | Yes / No |  |
| Additional Applications after launch | Yes / No |  | Yes / No |  |
| Custom command-line params | Yes / No |  | Yes / No |  |
| Per-game emulator override | Yes / No |  | Yes / No |  |
| Alternate Cemu install path | Yes / No |  | Yes / No |  |
| Plugins in `LaunchBox/Plugins` | Yes / No |  | Yes / No |  |
| Wrapper batch/exe instead of `Cemu.exe` | Yes / No |  | Yes / No |  |
| Portable path resolution concerns | Yes / No |  | Yes / No |  |

Pass criteria:

- No conflict vector can alter controller profile selection or Cemu config files during launch.

Blocks Apply if:

- AHK, Additional Applications, plugins, wrapper scripts, or per-game overrides change controller files or select a different Cemu root/profile.

#### F3. LaunchBox Hash Proof Matrix

Timing rule:

1. Hash before launch while LaunchBox is idle.
2. Launch the game through LaunchBox.
3. Hash after launch while `Cemu.exe` is still running. This isolates LaunchBox handoff.
4. Exit Cemu normally.
5. Hash after Cemu exits. This separately observes Cemu flush-on-exit behavior.

Do not confuse LaunchBox handoff changes with Cemu exit-flush changes.

Cemu "crime scene":

| File/path | Before hash, resting state | After hash, while Cemu is running | After hash, after Cemu exits | Changed? | Likely actor | Notes |
|---|---|---|---|---|---|---|
| `settings.xml` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| `controllerProfiles/*.xml` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| `gameProfiles/[TitleID].ini` or all `gameProfiles/*.ini` if Title ID unknown |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |

LaunchBox "suspects":

| File/path | Before hash, resting state | After hash, while Cemu is running | After hash, after Cemu exits | Changed? | Likely actor | Notes |
|---|---|---|---|---|---|---|
| `Data/Emulators.xml` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| `Data/Platforms/Nintendo Wii U.xml` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| `Data/LaunchBox.xml` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |

Plugins / scripts:

| File/path | Before hash, resting state | After hash, while Cemu is running | After hash, after Cemu exits | Changed? | Likely actor | Notes |
|---|---|---|---|---|---|---|
| `Plugins/**/*.dll` |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| Additional Applications scripts/executables |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |
| AHK script content if stored in XML |  |  |  | Yes / No | LaunchBox / Cemu / plugin / unknown |  |

Pass criteria:

- LaunchBox handoff changes no Cemu controller/config/profile files while `Cemu.exe` is running.
- Any changes after Cemu exits are attributed separately to Cemu flush behavior.

Blocks Apply if:

- LaunchBox changes `controllerProfiles/*.xml` during launch.
- LaunchBox changes `settings.xml` during launch.
- LaunchBox changes `gameProfiles/*.ini` during launch.
- AHK, Additional Applications, plugins, or wrapper scripts swap controller profiles.

#### F4. Profile Authority

Authoritative Cemu profile selection must be proven for the tested game.

Selection order to inspect:

1. `gameProfiles/[TitleID].ini`
2. `settings.xml` slot map
3. SDL2 hardware binding

Meaning:

- `controllerProfiles/*.xml` contains the actual mappings.
- `settings.xml` is the global slot-map fallback.
- `gameProfiles/[TitleID].ini` can override global `settings.xml` profile assignment.
- If a per-game override exists, a global Apply may not affect that game.
- Proof must record whether the tested game has a `gameProfiles` override.

| Field | Greg records |
|---|---|
| Tested game Title ID known? | Yes / No |
| Matching `gameProfiles/[TitleID].ini` exists? | Yes / No |
| If yes, exact `gameProfiles` path |  |
| Does game profile assign controller profile or slot? | Yes / No |
| `settings.xml` global slot profile |  |
| SDL2 hardware binding observed |  |
| Which authority selected the active profile? | gameProfiles / settings.xml / SDL2 / unknown |
| Does this prove global Apply affects this game? | Yes / No |
| Notes |  |

Blocks Apply if:

- A per-game override selects a different profile than Wizard expects and there is no scoped design for that case.

Changes Apply design if:

- If per-game overrides exist, future Apply must track Title ID and `gameProfiles` authority before claiming a global profile edit affects a game.

### F5. Apply / Restore Operator Rule

Apply and Restore must treat Cemu process state as a hard safety gate.

| Rule | Required value | Evidence / notes |
|---|---|---|
| `Cemu.exe` PID before Apply | Fully dead |  |
| `Cemu.exe` PID before Restore | Fully dead |  |
| LaunchBox / BigBox state | May remain open if idle |  |
| Active game session state | None |  |
| Zombie `Cemu.exe` process present? | No |  |

Operator rule:

- Apply must require `Cemu.exe` PID fully dead.
- Restore must wait for `Cemu.exe` PID fully dead.
- LaunchBox/BigBox can remain open if idle.
- "No active game session" is not enough if a `Cemu.exe` zombie process remains.

### G. Controller Behavior Verification

Purpose: prove which XML nodes actually control Cemu behavior.

Steps:

1. Use a duplicate/test profile.
2. Make one known safe binding change.
3. Select that profile in Cemu if needed.
4. Verify the binding in Cemu input UI.
5. Launch a game and verify actual behavior.
6. Record whether `settings.xml` mutation was needed.

| Field | Record |
|---|---|
| Duplicate/test profile path |  |
| Binding changed |  |
| XML node changed |  |
| Cemu UI reflected change? | Yes / No |
| Game reflected change? | Yes / No |
| Was `settings.xml` mutation required? | Yes / No |
| Hardware ID / UUID preserved? | Yes / No |
| Unknown XML preserved? | Yes / No |
| Notes |  |

Pass criteria:

- A profile-only binding edit can be connected to observable behavior, or proof shows what additional scope is required.

Blocks Apply if:

- Profile edits do not affect behavior unless `settings.xml` is mutated and settings mutation has not been separately proven safe.

## 4. Apply Blockers

| Blocker | Observed result | Blocked? | Notes |
|---|---|---|---|
| Cemu overwrites external profile edits on exit |  | Yes / No |  |
| Cemu requires encoding/declaration/newline traits current approach cannot preserve |  | Yes / No |  |
| LaunchBox overwrites or swaps profiles |  | Yes / No |  |
| LaunchBox changes `controllerProfiles/*.xml` during launch |  | Yes / No |  |
| LaunchBox changes `settings.xml` during launch |  | Yes / No |  |
| LaunchBox changes `gameProfiles/*.ini` during launch |  | Yes / No |  |
| AHK / Additional App / plugin swaps controller profiles |  | Yes / No |  |
| Per-game emulator override points to a different Cemu root than Wizard targets |  | Yes / No |  |
| Wrapper script hides actual Cemu path |  | Yes / No |  |
| LaunchBox selects a different profile than Wizard expects |  | Yes / No |  |
| Profile edits do not affect behavior unless `settings.xml` is mutated |  | Yes / No |  |
| No native Cemu-generated baseline profile exists |  | Yes / No |  |
| Hardware IDs / UUID cannot be preserved safely |  | Yes / No |  |
| No safe operator workflow for Cemu open/closed state |  | Yes / No |  |

If any row is blocked, stop Cemu Apply planning until the blocker is resolved or the architecture decision changes explicitly.

## 5. Apply Design Implications

| Proof finding | Future Apply design decision |
|---|---|
| Cemu locks files while running | Reject while `Cemu.exe` is running. |
| Cemu flushes profile/settings state on exit | Require Cemu closed before backup/apply. |
| CRLF matters | Preserve CRLF exactly. |
| XML declaration matters | Preserve the declaration exactly. |
| BOM matters | Preserve BOM or no-BOM exactly. |
| Settings mutation is unnecessary | Keep `settings.xml` read-mostly and backup-only. |
| Native baseline profile is required | Require an existing Cemu-created profile before Apply. |
| LaunchBox selects a different profile | Add a separate proof and scoped design for profile selection before any mutation. |
| LaunchBox handoff hash proof is clean | Treat LaunchBox as safe for handoff only after the hash proof shows no controller/config/profile mutation while `Cemu.exe` is running. |
| Per-game emulator override exists | Resolve Cemu root from the game's actual emulator metadata, not only platform default. |
| AHK, Additional Apps, plugins, alternate paths, or wrapper scripts exist | Detect and warn before Apply; do not silently assume the default Cemu root/profile. |
| `gameProfiles/[TitleID].ini` exists | Track Title ID and game profile override before claiming global Apply affects that game. |
| LaunchBox points to alternate Cemu root | Target the actual launched Cemu root or refuse with a clear mismatch warning. |
| Hardware IDs / UUID are present | Patch only binding nodes and preserve identity fields exactly. |
| Unknown XML is present | Preserve unknown XML and ordering as much as possible. |

## 6. LIVE_WRITE_DOMAIN_IDS Decision

Cemu is in `LIVE_WRITE_DOMAIN_IDS` only for the dedicated Wizard
controller-profile lane. That authority is limited to guarded
`controllerProfiles/*.xml` Preview -> Backup -> Apply Plan -> Apply -> Restore
flow and does not authorize generic XML writes or `settings.xml` mutation.

Cemu Apply remains scoped and operator-gated like Dolphin. Cemu XML writes have
process-state, LaunchBox handoff, encoding, hardware identity, and restore-risk
concerns that do not fit broad live-write authority.

## 7. Future Helper Scripts

These support scripts are not implemented yet. They are proof tools only, not Apply code.

| Future script | Purpose | Status |
|---|---|---|
| `scripts/cemu_process_probe.py` | Report whether `Cemu.exe` is running. | Not implemented |
| `scripts/cemu_file_lock_probe.py` | Probe exclusive-open behavior for a supplied profile/settings path. | Not implemented |
| `scripts/cemu_hash_snapshot.py` | Capture before/after SHA-256, size, and timestamp. | Not implemented |
| `scripts/cemu_encoding_inspector.py` | Report XML declaration, encoding, BOM, and newline style. | Not implemented |
| `scripts/cemu_xml_roundtrip_probe.py` | Show what a parse/serialize round trip would change on a copy. | Not implemented |

Helper-script constraints:

- Do not mutate Cemu live config files.
- Do not bypass the dedicated controller-profile Apply/Restore services.
- Do not add a `settings.xml` write lane.
- Do not add generic XML routes or frontend exposure.
- Keep proof output plain and auditable.

## 8. Final Go / No-Go Checklist

Fill this before Cemu Apply planning resumes.

| Requirement | Complete? | Evidence / link / notes |
|---|---|---|
| Baseline inventory completed | Yes / No |  |
| Native Cemu-created profile exists | Yes / No |  |
| File lock behavior known | Yes / No |  |
| Flush-on-exit behavior known | Yes / No |  |
| Hot reload behavior known | Yes / No |  |
| Encoding/declaration/BOM/newline requirements known | Yes / No |  |
| LaunchBox handoff behavior known | Yes / No |  |
| Controller behavior verified in UI and game | Yes / No |  |
| Hardware IDs / UUID preservation requirements known | Yes / No |  |
| Unknown XML preservation requirements known | Yes / No |  |
| `settings.xml` mutation proven unnecessary or separately scoped | Yes / No |  |
| Cemu open/closed operator workflow is safe | Yes / No |  |
| All Apply blockers marked No | Yes / No |  |

Final decision:

| Decision field | Value |
|---|---|
| Ready for Cemu Apply planning? | Yes / No |
| Required Apply target | `controllerProfiles/*.xml` / Other |
| Is `settings.xml` an Apply target? | No / Separately scoped |
| Must Cemu be closed for Apply? | Yes / No / Unknown |
| Required newline handling | Preserve CRLF / Preserve LF / Unknown |
| Required XML declaration handling | Preserve exactly / Unknown |
| Required BOM handling | Preserve BOM/no-BOM / Unknown |
| Reviewer / operator initials |  |
| Date completed |  |
