# DRIVE DECLUTTER PLAN — Professional Layout Without Breakage

Status: v1.0, 2026-07-03 (Claude). Companion to `docs/CLONE_PROTOCOL.md` (this plan feeds SEAL-01/SEAL-05).
Prime directive: **the app must boot from `Arcade Assistant Local\start-aa.bat` after every single tranche.** No tranche proceeds until the previous one passes the Boot Gate.

## Why past cleanups plateaued
Multiple AI agents (Claude, Codex, Gemini/Antigravity, Grok) each left anchor files and scratch trees. Each agent treats its own files as load-bearing and everyone else's as noise, so cleanups only ever removed caches. This plan classifies by OWNER and RUNTIME ROLE, not by tidiness instinct.

## Target end state

### Drive root (what a customer sees when they open the drive)
```
W:\
├─ Arcade Assistant Local\      ← the application (do NOT rename; see Hard Rules)
├─ LaunchBox\   Emulators\   Roms\   Console ROMs\   Bios\
├─ Gun Build\   LEDBlinky\   RocketBlinky\   Playnite\   Tools\   local-ai\
├─ Dewey Images Artwork...\   ThirdScreen-v5.0.12\
└─ (everything else hidden or gone)
```

### Repo root (`Arcade Assistant Local\`) — standard project skeleton
```
backend\  gateway\  frontend\  scripts\  prompts\  docs\  config\  configs\
services\  shared\  emulators\  templates\  supabase\  data-ish trees
start-aa.bat  stop-aa.bat  clean_for_clone.bat  install-cabinet.bat
package.json  README  .env(+templates)  .gitignore
CLAUDE.md  AGENTS.md  GEMINI.md  CODE_STANDARD.md  ROLLING_LOG.md   ← agent anchors, MUST stay at root
dev\        ← ONE folder holding everything that used to be root noise
```

## Hard rules (violating any of these is how we break a 16-month project)
1. **Never rename or move `Arcade Assistant Local` itself.** `.venv` embeds absolute paths; shortcuts/tasks/agent muscle-memory point at it. Cosmetic renames happen only on a fresh clone, never on the master.
2. **Quarantine, never delete.** Every move goes into a quarantine folder that preserves the original relative path (`dev\_quarantine\<original\path>`), with a `MOVES.jsonl` manifest (from → to, timestamp). Instant, scriptable rollback. Deletions happen only at Factory Seal time, after weeks of clean boots.
3. **One tranche at a time, Boot Gate between.** Boot Gate = `stop-aa.bat` → `start-aa.bat` → gateway 8787 `/healthz` 200 → backend 8000 `/health` `ready:true` → Electron shell ready marker → open Chuck + LoRa panels once. Any failure → restore from manifest, investigate, shrink the tranche.
4. **Agent anchor files stay at repo root:** `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `CODE_STANDARD.md`, `ROLLING_LOG.md`, `.gitignore`, `package.json`, `.env`. Tools auto-load these BY PATH. `codex-tasks\`, `.codex\`, `.claude\`, `cloud_code\` move only after confirming with that agent's owner lane (they are session state for OTHER assistants).
5. **Hidden ≠ moved.** Layer 1 below only sets the Windows hidden attribute — zero path changes, zero risk, fully reversible (`attrib -h`). It changes what a customer SEES, not where anything LIVES.

## Layer 1 — Cosmetic hide pass (zero risk, do immediately)
Set `attrib +h` at the DRIVE ROOT on: `.aa`, `.claude`, `.vscode`, `_INSTALL`, `AA-Recovery-Backups`, `Arcade Assistant`, `Arcade Assistant Clean Master`, `ArcadeAssistant`, `backend`, `frontend`, `fleet-console`, `golden-drive`, `handoff`, `config`, `configs`, `state`, `logs`, `prompts`, `templates`, `launchbox-plugin`, `.gitattributes`, `dewey-copy-log.txt`, `dewey-copy-manifest.json`.
Customer view in Explorer (hidden items off): product + game payload only. Nothing changes for code — Python/Node/batch access hidden paths identically. Reversal: same list with `-h`.

## Layer 2 — Physical relocation tranches (later, daylight, one per session)

### Tranche A — repo-root inert artifacts → `dev\artifacts\` (lowest risk)
AI handoffs & research: `HANDOFF*.md`, `GROK*.md/*`, `RESEARCH_INBOX*`, `ANTIGRAVITY SPEC*`, `A DRIVE MENTAL MODEL`, `PERSONA NOTEBOOKS`, `OPENAI*`, `GLOSSARY`-class notes (KEEP the five anchor files, rule 4).
Outputs & scraps: `frontend-diz-wire*.out/.err/.txt`, `*-chuck.out/.err`, `wiz-console-wizard-live.png`, `Untitled-1`, stray `.out/.err/.log` at root.
Boot Gate after. Expected impact: none — nothing imports documentation.

### Tranche B — repo-root ad-hoc scripts → `dev\scripts-adhoc\`
`test_*.py / test_*.ps1 / test_*.sh` at ROOT (the real suites live in `backend\tests\` and `frontend\src\**\__tests__\` — untouched), `debug_test*`, `check_db`, `dump_py_events`, `schema_audit`, `parse_pylint`, `bench\`, `tmp\`, `opt\`, `plan\`, `projects\`.
Caveats: grep each filename across `scripts\`, `package.json`, `.bat`/`.ps1`, CI configs before moving — anything referenced stays. `ci\` and `.github\` stay until pipelines are checked.

### Tranche C — launcher consolidation (needs Greg's word)
Keep: `start-aa.bat` (canonical), `stop-aa.bat`, `clean_for_clone.bat`, `install-cabinet.bat`. Candidates to `dev\launchers-retired\`: `start-arcade-assistant*.bat` (3 variants), `Start-Arcade-Assistant-8787.bat`, `start-aa-dev.bat`, `start-dev.bat`, `start-gui.bat`, `START_FLEET_MANAGER.bat`, `Install-AutoStart.bat`, `Provision-And-Verify.bat` — AFTER checking Windows autostart/scheduled tasks and desktop shortcuts don't reference them.

### Tranche D — drive-root dev trees (biggest visual win, most care)
To `_dev\` at drive root (or straight to seal deletion list): `Arcade Assistant Clean Master`, `ArcadeAssistant`, `Arcade Assistant` (old state/logs/profiles — verify nothing live writes there first: check newest file mtimes), drive-root `backend\`/`frontend\` stubs, `golden-drive\`, `handoff\` (seal-wiped anyway), `AA-Recovery-Backups\` (seal-wiped anyway).
VERIFY-FIRST flags: `fleet-console\` (fleet manager may be a real product lane), `launchbox-plugin\` (may be deployed into LaunchBox by path), drive-root `templates\`/`prompts\`/`configs\` (grep backend/gateway for references before moving — drive-root `config\` is LIVE: controls.json lives there, NEVER move it).

## What must stay for the app to work (the runtime skeleton)
Drive root: `Arcade Assistant Local\`, `config\` (live controls.json), `.aa\` (live logs/state/backups), `LaunchBox\`, `Emulators\`, `Roms\`, `Console ROMs\`, `Bios\`, `Gun Build\`, `LEDBlinky\`, `local-ai\`, `Dewey Images...\`, plus whatever Tranche D verification proves referenced.
Repo: `backend\ gateway\ frontend\ scripts\ prompts\ services\ shared\ config\ configs\ emulators\ templates\ supabase\ docs\ state\ .aa\ .venv\ node_modules\` + root `package.json`, `.env`, the four `.bat` keepers, agent anchor files. When in doubt: it stays, and it gets a VERIFY flag — this list is edited by evidence, not vibes.

## Boot Gate checklist (run after EVERY tranche)
1. `stop-aa.bat`; confirm 8000/8787 listeners gone.
2. `start-aa.bat`; expect Electron shell; cold backend warmup can take ~7 min.
3. `8787/healthz` 200 · `8000/health` ready:true · `8787/api/health` 200 · `8787/api/local/controller/mapping` 200 (x-scope: state).
4. Open Chuck and LoRa panels; one Chuck chat turn; one game search.
5. Append tranche result to `docs\DECLUTTER_LOG.md` (tranche, files moved, gate result).

## Changelog
- v1.0 (2026-07-03): initial plan; Layer 1 hide list executed same night (see DECLUTTER_LOG).
