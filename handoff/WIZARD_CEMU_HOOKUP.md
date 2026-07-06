# Wizard CEMU Hook-up Handoff

Date: 2026-07-04
Owner approval: Greg approved Wizard CEMU Hook-up Spec v1.
Scope: Wizard-owned CEMU `controllerProfiles/*.xml` only.

## Scope Boundary

- CEMU remains owned by Console Wizard/Wiz.
- Controller Chuck files and prompts were not part of this task and must remain untouched.
- Apply/Restore use the existing CEMU controller-profile services.
- `settings.xml` remains read-mostly/backup-only unless a separate approved task scopes mutation.
- All live CEMU route drive-root resolution must come from `AA_DRIVE_ROOT` via `get_drive_root()`.

## Backup

Pre-edit backups were copied outside the repo to:

`W:\Arcade Assistant Master Build\AA-Recovery-Backups\wizard-cemu-hookup-20260704-151550`

## Implemented Changes

- Added a CEMU-specific Console Wizard route helper that fails loud when `AA_DRIVE_ROOT` is not configured.
- Moved all dedicated CEMU controller-profile routes to that helper:
  - preview
  - proposed-config
  - backups/list
  - backups/create
  - apply-plan
  - apply
  - restore
- Updated CEMU route tests to set `AA_DRIVE_ROOT` and added a regression proving app-state-only roots are rejected.
- Updated clone protocol CEMU residue rows for `.aa\backups\cemu`, `.aa\audit\cemu`, live `controllerProfiles/*.xml`, and `settings.xml`.
- Updated the CEMU environmental proof pack so it reflects the current guarded XML Apply/Restore lane.

## Verification Results

- [x] Targeted backend CEMU route/service tests passed: 416 passed, 23 existing Pydantic deprecation warnings.
- [x] Targeted frontend Console Wizard CEMU lane tests passed: 3 suites, 65 tests.
- [x] Scoped `git diff --check` passed for Wizard CEMU files.
- [ ] Full `git diff --check` is blocked by pre-existing `AGENTS.md` trailing whitespace outside this task.
- [x] Scoped no-Chuck-touch check passed for modified tracked files.
- [x] NotebookLM session summary uploaded to Cemu Emulator and Master Project Log notebooks.
