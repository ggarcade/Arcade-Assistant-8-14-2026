# ARCADE ASSISTANT — CLONE PROTOCOL (Golden Drive Contract)

Status: LIVING DOCUMENT — v1.0, 2026-07-03 (authored by Claude, approved lane: Greg)
Audience: every LLM/agent and human working on this drive — Claude, Codex, Gemini/Antigravity, and successors.
Authority order when instructions conflict: **Greg (owner) → this protocol → CODE_STANDARD.md → repo docs.**

## 0. Mission

This drive (`AA_DRIVE_ROOT`, currently `W:\Arcade Assistant Master Build`) is becoming a **golden image**: it will be cloned byte-for-byte into other cabinets. Development and live bench testing happen ON this drive — that is expected and encouraged. The contract that makes both true at once:

> **Every byte that is cabinet-specific, person-specific, or session-specific must be either (a) regenerated automatically on a clone's first boot, or (b) listed in the Residue Manifest below and destroyed by the Factory Seal before imaging.**

If you (an LLM) add ANY new persistent data path, you MUST add it to the Residue Manifest in the same change. A feature that writes residue the seal doesn't know about is a defect, same severity as a failing test.

## 1. Architecture facts you must not violate (verified 2026-07-03)

- **Drive root is dynamic.** Clones may mount as any letter. Resolve paths ONLY via `AA_DRIVE_ROOT` / `backend/constants/drive_root.py` helpers (`get_drive_root()`, `resolve_runtime_path()`). Hardcoded `W:\`, `A:\`, or `F:\` paths are defects — a real F:-drive clone boot crashed on a hardcoded `A:\` mkdir in `backend/services/gunner_config.py:40` (open bug).
- **Two trees, one repo.** Repo = `<drive>\Arcade Assistant Local\` (FastAPI backend, Node gateway, React/Electron frontend). The repo has its own `.aa\`, AND the drive root has a **separate live `.aa\`** (`<drive>\.aa\`) where runtime logs/state/backups actually land (AA_IDENTITY_ROOT vs AA_DRIVE_ROOT). Cleaning one tree does not clean the other.
- **Canonical ports:** FastAPI backend `127.0.0.1:8000` (readiness = `GET /health` returns `ready: true`; cold boot warmup measured 396s — normal). Gateway `127.0.0.1:8787` (UI's single front door; proxies `/api/local/*` to 8000). **Port 8001 is retired — never start services there.** Never leave ad-hoc background services running as a "fix".
- **Identity is first-boot provisioned.** `start-aa.bat` → `scripts\bootstrap_local_cabinet.py` regenerates `<drive-root identity>\.aa\device_id.txt` when absent; the backend registers the cabinet with Supabase per device id. Clones must boot with NO device_id.txt so they mint their own.
- **Factory truth for controls:** `<drive>\config\mappings\factory-default.json` (verified 2026-07-03: correct Brook Universal Fighting Board 0x0C12:0x0EF8, the earlier PacDrive fiction is fixed). Chuck's factory reset restores `controls.json` from it and regenerates `Emulators\MAME\cfg\default.cfg`.
- **Prompts are served verbatim.** Anything in `prompts\*.prompt` and `prompts\*_knowledge.md` (plus `.aa\state\knowledge_base\*_patch_*.md`) is read into the model at runtime. NEVER leave changelog/meta/trail notes in these files — they leak into AI replies. Trail notes belong in `handoff\` or commit messages.

## 2. Residue Manifest

Legend: **WIPE** = seal deletes · **RESET** = seal restores factory content · **REGEN** = clone's first boot recreates · **SHIPS** = intentionally part of the image.

### Drive root (`<drive>\`) — the gap zone; NOT covered by today's clean_for_clone.bat
| Path | Action | Contents at risk |
|---|---|---|
| `.aa\state\chuck\` | WIPE | Chuck canonical config residue, encoder declarations, proofs, and arcade setup state |
| `.aa\backups\controller_chuck\` | WIPE | Chuck-scoped config backups and rollback residue from arcade config tests |
| `config\mappings\controls.json` | RESET from factory-default.json | learned Chuck inputs, keycodes, board fingerprints, and owner overrides |
| `Emulators\MAME\cfg\default.cfg` | RESET (regenerate from factory controls.json) | learned MAME bindings |
| `Emulators\MAME Gamepad\cfg\default.cfg`, `Emulators\Sega Model 2\EMULATOR.INI`, `Emulators\Super Model\Config\Supermodel.ini` | RESET only through Chuck arcade render paths | Chuck arcade cfg rows generated from controls.json |
| `state\console_wizard\controls_signature.json` | WIPE → REGEN | Wizard's Chuck-sync hash (CW-10). It is a sha256 of the donor cabinet's controls.json; shipping it makes every clone's "in sync with Chuck" claim a lie about someone else's drive. The clone's first Sync from Chuck recreates it. Found stale (2025-11-23) during the 2026-07-06 Chuck clone-readiness audit. |
| `Emulators\MAME\cfg\*.cfg` per-game files (e.g. `puckman.cfg`, `mspacman.cfg`, `sf2.cfg`) | WIPE, keep only `default.cfg` per its RESET row | MAME rewrites these at game exit on the donor cabinet; they carry donor session bindings and NVRAM-adjacent state. Clones regenerate them naturally on first play. |
| Wiz/console configs, including CEMU/Wii U, RetroArch, Dolphin, RPCS3, PPSSPP, Yuzu, and console Flycast | SHIPS/OWNER REVIEW, not Chuck seal cleanup | These are Wiz-owned. Chuck SEAL-01 must not delete, reset, preview, or render them. |
| `.aa\backups\cemu\` | WIPE after owner review | Wizard CEMU rollback metadata and copied `controllerProfiles/*.xml` artifacts from Apply/Restore tests; not clone identity. |
| `.aa\audit\cemu\` | WIPE after owner review | Wizard CEMU apply/restore JSONL audit records with target hashes and operator context. |
| `LaunchBox\Emulators\**\controllerProfiles\*.xml`, `Emulators\**\controllerProfiles\*.xml` where `**` is the CEMU install folder | SHIPS/OWNER REVIEW | Wiz-owned live CEMU controller profile XML. The clone seal must never let Chuck delete, reset, preview, or render these files. |
| `LaunchBox\Emulators\Cemu*\settings.xml`, `Emulators\Cemu*\settings.xml` | SHIPS/OWNER REVIEW | CEMU settings remain read-mostly/backup-only for the Wizard lane unless a separately approved settings mutation task exists. |
| `.aa\logs\` | WIPE | changes.jsonl (device ids + every action), backend/gateway logs (may include voice-transcript text), startup-times.jsonl, scorekeeper_changes.jsonl, frontend_errors.jsonl, remediation.jsonl |
| `.aa\backups\` | WIPE | timestamped copies of controls.json / default.cfg / baseline / scores — full bench history |
| `.aa\state\` | WIPE | user profiles, Chuck encoder declarations (hardware fingerprints), knowledge_base patches, scorekeeper snapshots, controller baseline |
| `.aa\device_id.txt`, `.aa\electron-shell-*.json`/`.marker` | WIPE → REGEN | cabinet identity + shell readiness markers |
| `config\mappings\controls.json` | RESET from factory-default.json | learned inputs, keycodes, board fingerprints, owner overrides |
| `Emulators\MAME\cfg\default.cfg` | RESET (regenerate from factory controls.json) | learned MAME bindings |
| `handoff\` | WIPE | work orders, session notebooks — maximum inside baseball |
| `AA-Recovery-Backups\` | WIPE | session backups of code/config |
| `logs\`, `state\`, `configs\` (drive-root trees) | WIPE contents | runtime leftovers |
| `dewey-copy-log.txt`, `dewey-copy-manifest.json` | WIPE | build-time artifacts |
| Sibling dev copies: `Arcade Assistant Clean Master\`, `ArcadeAssistant\`, `Arcade Assistant\`, drive-root `backend\`/`frontend\` stubs, `golden-drive\`, `fleet-console\`, `_INSTALL\` (review) | DECIDE PER IMAGE — default WIPE dev copies | duplicate repos confuse agents and bloat clones |
| Game/media payload: `LaunchBox\`, `Roms\`, `Console ROMs\`, `Emulators\`, `Bios\`, `Dewey Images...`, `local-ai\` | SHIPS | the product |

### Repo (`<drive>\Arcade Assistant Local\`) — mostly covered by `clean_for_clone.bat` (verified read 2026-07-03)
| Path | Action | Note |
|---|---|---|
| repo `.aa\` (device_id, cabinet_manifest, logs, state) | WIPE | script covers |
| repo `state\{profile,scorekeeper,controller}`, `logs\`, marquee/teknoparrot runtime files | WIPE | script covers |
| `.env` | RESET | script sanitizes DEVICE_NAME/SERIAL, blanks AA_DRIVE_ROOT/AA_IDENTITY_ROOT (recomputed at boot); NEVER add secrets outside .env |
| `.git`, caches (`.venv`, `__pycache__`, `.pytest_cache`, …), `frontend\node_modules` | WIPE | script covers; image ships prebuilt `frontend\dist` + `gateway\node_modules` (SHIPS) |
| `.claude\`, `.codex\`, `codex-tasks\`, `claude\`, `cloud_code\`, `agent-tools\` (agent scratch) | WIPE — **add to script (SEAL-02)** | agent-session residue, not currently in the script |
| `prompts\` | SHIPS — must be trail-note-free (see §1) | audit before imaging |
| `backend\cache\` (launchbox_parser_cache.json) | **SHIPS — deliberately** | warm library cache saves every clone's first boot ~8 min; signature is path-independent since 2026-07-03 (`_compute_signature` hashes names, not paths) so it survives any drive letter. Do NOT "tidy" this out of the image. |

### Never on the drive (no action needed)
- Backend AI chat history: in-memory only, dies with the process.
- Panel conversation/localStorage state: Electron user-data on the machine's C: drive — clones of this drive never inherit it.
- Supabase rows (cabinet registrations, scores): server-side; clones mint new device ids. Old rows are a server-hygiene task, not a drive task.

## 3. Factory Seal procedure (target; run on a COPY first, never the only master)

1. **Snapshot** the drive (image or robocopy) — the seal is destructive by design.
2. **Stop services**: `stop-aa.bat`; verify no listeners on 8000/8787 and no stray `uvicorn`/`node server.js`/electron processes. Beware orphaned uvicorn reload workers holding ports with a dead parent PID (seen 2026-07-02).
3. **Factory-reset controls**: restore `config\mappings\controls.json` from `factory-default.json`, regenerate `Emulators\MAME\cfg\default.cfg` from it (backend `_regenerate_mame_default_config` or Chuck factory reset), restore/clear other rendered emulator configs.
4. **Wipe drive-root residue** per §2 table. `[TO BUILD — SEAL-01: extend clean_for_clone.bat (or new seal script) to cover the drive-root tree; today it only cleans the repo]`
5. **Run repo `clean_for_clone.bat`** (answer Y to backups/preflight). `[TO BUILD — SEAL-02: add agent-scratch dirs; SEAL-03: non-interactive mode]`
6. **Residue scan & report** `[TO BUILD — SEAL-04]`: recursive scan of the whole drive for: device ids seen in `.aa`, profile names, hardware fingerprints, `changes.jsonl`, `*.log`, `*.bak-*`, `backup_*`, dates-in-filenames under `.aa\backups`. Emit `SEAL_REPORT.md` listing everything wiped + anything suspicious that survived. A seal without a report is not a seal (fail loud / don't lie).
7. **Verification boot** on the sealed copy: first boot must provision a fresh device id, reach gateway 8787 + backend `ready:true` (allow ~7 min cold warmup), Chuck shows factory mapping, zero pre-existing log history. Then shut down cleanly and image.

SEAL-01 update: `clean_for_clone.bat` now covers Chuck drive-root residue and factory control reset. Broader whole-drive residue scan/report remains SEAL-04.

## 4. Rules of engagement for every LLM on this project

1. **No hardcoded drive letters or user paths** in code, configs, or tests. Use the drive-root contract.
2. **New persistent path ⇒ same-change update to §2.** No exceptions.
3. Session artifacts (orders, notes, file backups) go ONLY in `handoff\` or `AA-Recovery-Backups\` (both seal-wiped). Never in code trees, never in `prompts\`.
4. **Don't pre-sanitize during development.** Learned mappings, profiles, scores, logs are legitimate test data — the seal owns cleanup. Test live, freely.
5. Ports: backend 8000, gateway 8787, launcher agent 9123, Ollama 11434. Nothing else; no ad-hoc long-lived processes left behind.
6. Never claim clone-readiness from reading scripts — the June 2026 audit and this protocol both exist because scripts and reality diverged. Verify on disk.
7. CODE_STANDARD.md binds: fail loud, don't lie, leave the why.
8. Before imaging, a human (Greg) reviews `SEAL_REPORT.md`. LLMs prepare; the owner blesses.

## 5. Known open defects that block a perfect seal (queued work)
SEAL-01 closure note: Chuck-specific drive-root cleanup is now covered by `clean_for_clone.bat`; this section keeps the remaining non-Chuck blockers.
- Controller baseline poison: stale `state\controller\baseline.json` carries broken `W:\Emulators` overrides + degraded cascade jobs (June audit, WIZ-DUP orders).
- RESOLVED (verified 2026-07-06): `gunner_config.py` hardcoded `A:\` mkdir is gone — it now resolves via `get_drive_root` (:59) with a temp-dir fallback (:35/:44). Kept here as history because it is the canonical example of the drive-letter-assumption bug class; the Boot Gate on a non-W letter exists to catch its siblings.
- LED lane references nonexistent `<drive>\LED\Blinky.exe` (baseline "failed" status on every apply).
- start-aa.bat reuses an already-listening gateway without verifying its FastAPI wiring (task chip open: harden reuse check + capture gateway output).
- Dual `.aa` manifests (repo vs drive root) invite agents to clean/read the wrong one — this protocol is the guard until unified.
- SEAL SCRIPT GAP — RESOLVED 2026-07-06 (clean_for_clone.bat STEP 3.6 `:CleanDriveRootResidue` added, sandbox-verified 7/7). The gap was worse than first noted: FOUR classes, not three. Reading clean_for_clone.bat line-by-line found it cleaned only the repo-relative `.aa` and the Chuck drive-root paths, leaving: (1) **stale drive-root `.aa\device_id.txt` + `cabinet_manifest.json`** — the LIVE identity is the repo `.aa` (rewritten each boot; STEP 1 already clears it), but a STALE drive-root device_id (dated 6/30) survived and would ship into every clone = identity collision. Highest-stakes gap. (2) drive-root `.aa\state\` non-Chuck subdirs (gunner/voice/profile/scorekeeper/system-health). (3) drive-root `state\console_wizard\controls_signature.json` (WIPE→REGEN). (4) per-game `Emulators\MAME[ Gamepad]\cfg\*.cfg` except default.cfg. STEP 3.6 now removes all four; preserves both `default.cfg` files and drive-root `.aa\manifest.json`; touches no Wiz/CEMU/console path. NOTE the dual-`.aa` root cause remains (repo vs drive-root `.aa` both hold a device_id) — unified post-clone; STEP 3.6 is the guard until then.

## 6. Changelog
- v1.4 (2026-07-06, Claude): clean_for_clone.bat STEP 3.6 `:CleanDriveRootResidue` closes the seal gap — removes stale drive-root device_id/cabinet_manifest (identity-collision fix), drive-root `.aa\state` residue, Wizard donor sync hash, and per-game MAME cfgs; preserves both default.cfg + drive-root manifest.json; Wiz/CEMU untouched. Sandbox-verified 7/7 (preservations + deletions). Header echo + STEP 3.6 wired; labels structurally validated.
- v1.3 (2026-07-06, Claude): Chuck clone-readiness audit rows — `state\console_wizard\controls_signature.json` (WIPE→REGEN; donor hash found stale from 2025-11-23) and MAME per-game `*.cfg` files (WIPE; donor session bindings). Verified backend reads DRIVE-ROOT `config\mappings\controls.json` as the single live authority (console_wizard_manager.py:1304, MappingDictionaryService on drive_root); repo and Clean Master copies confirmed non-authoritative and already ruled by existing rows.
- v1.2 (2026-07-04, Codex): Added Wizard-owned CEMU clone-residue rows for `.aa\backups\cemu`, `.aa\audit\cemu`, live `controllerProfiles/*.xml`, and CEMU `settings.xml`; reiterated that Chuck must not touch CEMU paths.
- v1.1 (2026-07-04, Codex): SEAL-01 Chuck residue manifest added for drive-root `.aa\state\chuck`, `.aa\backups\controller_chuck`, factory `controls.json`, MAME default.cfg, and Chuck-only arcade cfg rows. CEMU/Wiz/console ownership exclusion made explicit.
- v1.0 (2026-07-03, Claude): initial protocol from live-verified state: clean_for_clone.bat read, factory-default.json identity verified Brook, port contract verified, residue inventory from live `.aa` inspection.
